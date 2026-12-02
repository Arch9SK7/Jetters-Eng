#!/usr/bin/env python3

import os
import struct
import sys

try:
    from PIL import Image
except ImportError:
    sys.exit('Pillow is required: pip install pillow')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHEET = os.path.join(ROOT, 'assets', 'BonusGolf.bmp')
TEXT = os.path.join(ROOT, 'assets', 'BonusGolf.txt')
FONT = os.path.join(ROOT, 'assets', 'FontBattle.bmp')
OUT_A = os.path.join(ROOT, 'build', 'BonusGolfA_Tiles.bin')
OUT_B = os.path.join(ROOT, 'build', 'BonusGolfB_Tiles.bin')
OUT_ASM = os.path.join(ROOT, 'build', 'bonus_golf.asm')

SHEET_A_ROM = 0x1A8FF0        # original LZ77 sheets
SHEET_B_ROM = 0x1AA1B4
B_START = 128                 # sheet B starts at this tile of BonusGolf.bmp
SHEET_TILES = 640             # BonusGolf.bmp = A 0-127 + B 0-511
FIRST = 104                   # first letter tile in the sheet
SLOTS = 66                    # tiles 104-169; 170 onwards is the box frame
PTR_TABLE = 0x08272DB8        # 3 message pointers
MESSAGES = ['msg1', 'msg2', 'msg3']
LINE_MAX = 26                 # text columns inside the box
LAST_LINE_MAX = 25            # last line before a page break (arrow sits in column 26)
STRING_BASE = 0x087C6000      # free space for the strings
STRING_END = 0x087C6400

# palette 3 of the minigame BG (only used for the .bmp, the game has its own)
PALETTE = [0x7C00, 0x0000, 0x2108, 0x39CE, 0x5294, 0x6B5A, 0x03FF, 0x7E93,
           0x760E, 0x692A, 0x0015, 0x281F, 0x449F, 0x613F, 0x7DDF, 0x7FFF]
BG, INK = 1, 15

TAGS = {'<PAGE>': 0xF1, '<CHOICE>': 0xF8, '<END>': 0xFF}


def rgb_palette():
    pal = []
    for c in PALETTE:
        pal += [(c & 31) << 3, ((c >> 5) & 31) << 3, ((c >> 10) & 31) << 3]
    return pal + [0] * (768 - len(pal))


def find_original_rom():
    for n in os.listdir(ROOT):
        if n.lower() == 'jetters.gba':
            return os.path.join(ROOT, n)
    sys.exit('original jetters.gba not found in %s' % ROOT)


def lz77_decompress(d, a):
    if d[a] != 0x10:
        sys.exit('no LZ77 data at 0x%X' % a)
    size = d[a + 1] | (d[a + 2] << 8) | (d[a + 3] << 16)
    out = bytearray()
    i = a + 4
    while len(out) < size:
        flags = d[i]
        i += 1
        for b in range(8):
            if len(out) >= size:
                break
            if flags & (0x80 >> b):
                x = (d[i] << 8) | d[i + 1]
                i += 2
                n, disp = (x >> 12) + 3, (x & 0xFFF) + 1
                for _ in range(n):
                    out.append(out[-disp])
            else:
                out.append(d[i])
                i += 1
    return bytes(out)


def load_sheet():
    if not os.path.exists(SHEET):
        sys.exit('missing %s - run: python tools/bonus_text.py init' % os.path.relpath(SHEET, ROOT))
    im = Image.open(SHEET)
    if im.mode != 'P':
        sys.exit('%s must be an indexed (16 colour) image' % os.path.relpath(SHEET, ROOT))
    if im.size != (128, 320):
        sys.exit('%s must be 128x320 (16x40 tiles), it is %dx%d' % ((os.path.relpath(SHEET, ROOT),) + im.size))
    im.load()
    return im.copy()


def save_sheet(im):
    im.putpalette(rgb_palette())
    im.save(SHEET)


def tile_xy(t):
    return (t % 16) * 8, (t // 16) * 8


def sheet_to_4bpp(im, first, count):
    px = im.load()
    out = bytearray()
    for t in range(first, first + count):
        x0, y0 = tile_xy(t)
        for y in range(8):
            for x in range(0, 8, 2):
                lo, hi = px[x0 + x, y0 + y] & 15, px[x0 + x + 1, y0 + y] & 15
                out.append(lo | (hi << 4))
    return bytes(out)


def font_glyph(font, ch):
    """8x8 glyph from FontBattle.bmp (tile number = ASCII code) as BG/INK."""
    c = ord(ch)
    if not 0x21 <= c <= 0x7E:
        sys.exit('no FontBattle letter for %r - draw it into %s by hand and add it to the glyphs: line'
                 % (ch, os.path.relpath(SHEET, ROOT)))
    fpx = font.load()
    x0, y0 = (c % 16) * 8, (c // 16) * 8
    return [[INK if fpx[x0 + x, y0 + y] == 4 else BG for x in range(8)] for y in range(8)]


def put_glyph(im, slot, rows):
    px = im.load()
    x0, y0 = tile_xy(FIRST + slot)
    for y in range(8):
        for x in range(8):
            px[x0 + x, y0 + y] = rows[y][x]


def clear_slot(im, slot):
    put_glyph(im, slot, [[BG] * 8 for _ in range(8)])


def read_text():
    if not os.path.exists(TEXT):
        sys.exit('missing %s' % os.path.relpath(TEXT, ROOT))
    raw = open(TEXT, 'rb').read().decode('utf-8')
    lines = raw.splitlines()
    glyphs = None
    body = []
    for n, ln in enumerate(lines, 1):
        s = ln.rstrip('\r\n')
        if s.startswith('#') or (not s.strip() and not body):
            continue
        if s.startswith('glyphs:'):
            v = s[len('glyphs:'):].strip()
            glyphs = list(v[1:-1]) if v.startswith('"') and v.endswith('"') else list(v)
            continue
        body.append((n, s))
    if glyphs is None:
        glyphs = []
    return lines, glyphs, body


def write_glyph_line(lines, glyphs):
    q = '"%s"' % ''.join(glyphs)
    out, done = [], False
    for ln in lines:
        if ln.startswith('glyphs:') and not done:
            out.append('glyphs: ' + q)
            done = True
        else:
            out.append(ln)
    if not done:
        out.insert(0, 'glyphs: ' + q)
    with open(TEXT, 'w', encoding='utf-8', newline='\r\n') as f:
        f.write('\n'.join(out) + '\n')


def parse_messages(body):
    """-> list of items: ('label', name) | ('text', lineno, str) | ('tag', lineno, byte)."""
    items = []
    for n, s in body:
        st = s.strip()
        if not st:
            continue
        if st.startswith('@'):
            items.append(('label', st[1:].strip()))
        elif st.upper() in TAGS:
            items.append(('tag', n, TAGS[st.upper()]))
        else:
            items.append(('text', n, s.rstrip()))
    return items


def used_chars(items):
    seen = []
    for it in items:
        if it[0] == 'text':
            for ch in it[2]:
                if ch != ' ' and ch not in seen:
                    seen.append(ch)
    return seen


def encode(items, glyphs):
    out = bytearray()
    labels = {}
    errors = []
    for i, it in enumerate(items):
        if it[0] == 'label':
            labels[it[1]] = len(out)
            continue
        if it[0] == 'tag':
            out.append(it[2])
            continue
        n, s = it[1], it[2]
        nxt = items[i + 1] if i + 1 < len(items) else None
        limit = LAST_LINE_MAX if (nxt and nxt[0] == 'tag' and nxt[2] == 0xF1) else LINE_MAX
        if len(s) > limit:
            errors.append('line %d is %d characters, the most that fits here is %d:\n    %s' % (n, len(s), limit, s))
        for ch in s:
            out.append(0x80 if ch == ' ' else glyphs.index(ch))
        if nxt and nxt[0] == 'text':
            out.append(0xF0)
    if errors:
        sys.exit('\n'.join(errors))
    for m in MESSAGES:
        if m not in labels:
            sys.exit('%s: missing "@%s" label' % (os.path.relpath(TEXT, ROOT), m))
    if not out or out[-1] not in (0xFF, 0xF8):
        sys.exit('%s: the last message must end with <END>' % os.path.relpath(TEXT, ROOT))
    return bytes(out), labels


def add_missing(im, glyphs, chars):
    font = Image.open(FONT)
    added = []
    for ch in chars:
        if ch in glyphs:
            continue
        if len(glyphs) >= SLOTS:
            sys.exit('the text needs more than %d different characters (only tiles %d-%d are free for letters)'
                     % (SLOTS, FIRST, FIRST + SLOTS - 1))
        put_glyph(im, len(glyphs), font_glyph(font, ch))
        glyphs.append(ch)
        added.append(ch)
    return added


def cmd_glyphs():
    lines, _, body = read_text()
    items = parse_messages(body)
    im = load_sheet()
    for s in range(SLOTS):
        clear_slot(im, s)
    glyphs = []
    add_missing(im, glyphs, used_chars(items))
    save_sheet(im)
    write_glyph_line(lines, glyphs)
    print('bonus_text: redrew %d letter tiles from FontBattle.bmp (%d slots free)' % (len(glyphs), SLOTS - len(glyphs)))


def cmd_init():
    rom = open(find_original_rom(), 'rb').read()
    a = lz77_decompress(rom, SHEET_A_ROM)
    b = lz77_decompress(rom, SHEET_B_ROM)
    data = a[:B_START * 32] + b
    im = Image.new('P', (128, 320))
    px = im.load()
    for t in range(SHEET_TILES):
        x0, y0 = tile_xy(t)
        for y in range(8):
            for x in range(8):
                b = data[t * 32 + y * 4 + x // 2]
                px[x0 + x, y0 + y] = (b >> (4 * (x & 1))) & 15
    save_sheet(im)
    print('bonus_text: wrote %s from the original ROM' % os.path.relpath(SHEET, ROOT))
    cmd_glyphs()


def cmd_build():
    lines, glyphs, body = read_text()
    items = parse_messages(body)
    im = load_sheet()
    added = add_missing(im, glyphs, used_chars(items))
    if added:
        save_sheet(im)
        write_glyph_line(lines, glyphs)
        print('bonus_text: added letter tiles for %s from FontBattle.bmp' % ' '.join(added))
    data, labels = encode(items, glyphs)
    if STRING_BASE + len(data) > STRING_END:
        sys.exit('bonus text is %d bytes, more than its 0x%X byte slot' % (len(data), STRING_END - STRING_BASE))
    os.makedirs(os.path.dirname(OUT_A), exist_ok=True)
    with open(OUT_A, 'wb') as f:
        f.write(sheet_to_4bpp(im, 0, 512))
    with open(OUT_B, 'wb') as f:
        f.write(sheet_to_4bpp(im, B_START, 512))
    asm = ['; generated by tools/bonus_text.py from assets/BonusGolf.txt - do not edit',
           '.org 0x%08X' % STRING_BASE, 'BonusGolfText:']
    for k in range(0, len(data), 16):
        asm.append('  .byte ' + ', '.join('0x%02X' % b for b in data[k:k + 16]))
    asm.append('.if org() > 0x%08X\n  .error "bonus golf text overflowed its slot"\n.endif' % STRING_END)
    asm.append('.org 0x%08X' % PTR_TABLE)
    for m in MESSAGES:
        asm.append('  .word BonusGolfText + 0x%X ; %s' % (labels[m], m))
    with open(OUT_ASM, 'w', newline='\n') as f:
        f.write('\n'.join(asm) + '\n')
    print('bonus_text: %d bytes of text, %d of %d letter tiles used' % (len(data), len(glyphs), SLOTS))


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'build'
    {'build': cmd_build, 'glyphs': cmd_glyphs, 'init': cmd_init}.get(
        cmd, lambda: sys.exit('usage: bonus_text.py [build|glyphs|init]'))()
