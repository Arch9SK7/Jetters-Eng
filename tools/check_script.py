#!/usr/bin/env python3
import glob
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import project_paths  # noqa: E402  (which TBL the script files use)
TOKEN = re.compile(r'<\$[0-9A-Fa-f]{2}>|<[^<>]+>|.')
BREAKS = re.compile(r'<(?:LINE|HALF|WAIT|NEXT|END|PAUSE|CLOSE|E01F_CLEAR)>')


def load_table(path):
    tbl = {}
    for raw in open(path, encoding='utf-8-sig', errors='replace'):
        line = raw.rstrip('\r\n')
        if line.startswith('/'):
            line = line[1:]
        if '=' not in line:
            continue
        k, v = line.split('=', 1)
        if k and len(k) % 2 == 0 and all(c in '0123456789ABCDEFabcdef' for c in k):
            tbl.setdefault(v, len(k) // 2)
    return tbl


def load_widths(path, table=None):
    """{character: width in px}. Widths come from WidthTable in Font.asm by the
    character's code in the TBL, so new letters added to the table are measured too."""
    allw = load_all_widths(path)
    if allw is not None:
        codes = load_codes(table or project_paths.script_table())
        return {c: allw[k] for c, k in codes.items() if len(c) == 1}
    widths = {}
    try:
        txt = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        return widths
    rows = re.findall(r'^\.db ([\d, ]+)', txt, re.M)
    vals = [int(x) for r in rows[:6] for x in r.split(',') if x.strip()]
    for i, v in enumerate(vals):
        widths[chr(0x20 + i)] = v
    return widths


def scan(path, tbl, widths):
    size = 0
    jmp = None
    unknown = {}
    lines = []
    for ln, raw in enumerate(open(path, encoding='utf-8', errors='replace'), 1):
        line = raw.rstrip('\r\n')
        m = re.match(r'\s*#JMP\(\$([0-9A-Fa-f]+)', line)
        if m:
            if jmp is None:
                jmp = int(m.group(1), 16)
            else:
                print('  note: %s:%d has a second #JMP - only the first is checked' % (os.path.basename(path), ln))
            continue
        if line.startswith('//') or line.lstrip().startswith('#') or not line.strip():
            continue
        for tok in TOKEN.findall(line):
            if tok.startswith('<$'):
                size += 1
            elif tok.startswith('<') and len(tok) > 1:
                if tok in tbl:
                    size += tbl[tok]
                else:
                    unknown[tok] = unknown.get(tok, 0) + 1
                    size += 1
            else:
                if tok not in tbl:
                    unknown[tok] = unknown.get(tok, 0) + 1
                size += tbl.get(tok, 1)
        for seg in BREAKS.split(line):
            plain = re.sub(r'<[^<>]+>', '', seg)
            if plain.strip():
                lines.append((sum(widths.get(c, 8) for c in plain), ln, plain))
    return jmp, size, unknown, lines


# --- text box tile budget ----------------------------------------------------
# The story text box has 46 8x8 tiles for one page (both lines plus the down
# arrow). The VWF starts each line on a new tile; if a page needs more than 46
# tiles the tile counter wraps round and the first letters of the page get
# overwritten (the start of the text disappears). Checked for the dialogue
# blocks only; name cards, menus etc. use other boxes.
PAGE_TILES = 46
PAGE_FILES = ('jetters_001.txt', 'jetters_004.txt', 'jetters_005.txt', 'jetters_006.txt',
              'jetters_007.txt', 'jetters_010.txt')
PAGE_ENDS = {'<WAIT>', '<END>', '<NEXT>', '<CLOSE>', '<E01F_CLEAR>', '<PAUSE>', '<JUMP>',
             '<PROMPT_YES>', '<PROMPT_NO>', '<PROMPT_3>', '<PROMPT_SWAP_YES>', '<PROMPT_SWAP_NO>'}
LINE_BREAKS = {'<LINE>', '<HALF>'}
VAR_WIDTH = {'<NAME>': 60, '<NUMBER0>': 24, '<NUMBER1>': 24, '<NUMBER2>': 24,
             '<PLACE>': 80, '<WORLD>': 60, '<PLANET>': 60}


def load_all_widths(path):
    """All 256 entries of WidthTable in Font.asm, by byte value."""
    vals = []
    try:
        txt = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        return None
    if 'WidthTable:' not in txt:
        return None
    for line in txt[txt.index('WidthTable:'):].splitlines():
        line = line.split(';')[0].strip()
        m = re.match(r'\.fill\s+(\d+)\s*,\s*(\d+)', line)
        if m:
            vals += [int(m.group(2))] * int(m.group(1))
        m = re.match(r'\.db\s+(.*)', line)
        if m:
            vals += [int(x) for x in m.group(1).split(',') if x.strip()]
        if len(vals) >= 256:
            break
    return vals[:256] if len(vals) >= 256 else None


def load_codes(path):
    codes = {}
    for raw in open(path, encoding='utf-8-sig', errors='replace'):
        line = raw.rstrip('\r\n').lstrip('/')
        if '=' in line:
            k, v = line.split('=', 1)
            if len(k) == 2 and all(c in '0123456789ABCDEFabcdef' for c in k):
                codes.setdefault(v, int(k, 16))
    return codes


def page_tiles(tokens, widths, codes):
    tile, ov = 0, 0
    for t in tokens:
        if t in LINE_BREAKS:
            tile, ov = tile + 1, 0
            continue
        if len(t) == 1:
            w = widths[codes[t]] if t in codes else 8
        else:
            w = VAR_WIDTH.get(t, 0)
        if not w:
            continue
        if ov + w > 8:
            tile, ov = tile + 1, ov + w - 8
        else:
            ov += w
    return tile + 1


def check_pages(files):
    widths = load_all_widths(os.path.join(ROOT, 'asm', 'Font.asm'))
    if widths is None:
        return []
    codes = load_codes(project_paths.script_table())
    over = []
    for f in files:
        if os.path.basename(f) not in PAGE_FILES:
            continue
        page, start, skip = [], None, 0
        for ln, raw in enumerate(open(f, encoding='utf-8', errors='replace'), 1):
            line = raw.rstrip('\r\n')
            if line.startswith('//') or line.lstrip().startswith('#') or not line.strip():
                continue
            for t in TOKEN.findall(line):
                if start is None:
                    start = ln
                if t in PAGE_ENDS:
                    n = page_tiles(page + ['\u25bc'], widths, codes)  # down arrow at the end
                    if n > PAGE_TILES:
                        over.append((os.path.basename(f), start, n))
                    page, start = [], None
                elif t.startswith('<$'):
                    if skip == 'next':
                        skip = int(t[2:4], 16)
                elif t == '<NAME_CARD_RAW>':
                    skip = 'next'   # speaker name: <$len> then that many characters
                elif isinstance(skip, int) and skip > 0:
                    skip -= 1
                else:
                    page.append(t)
    return over


def main_args(args):
    rom = None
    width = None
    if '--rom' in args:
        rom = args[args.index('--rom') + 1]
    if '--width' in args:
        width = int(args[args.index('--width') + 1])
    tbl = load_table(project_paths.script_table())
    widths = load_widths(os.path.join(ROOT, 'asm', 'Font.asm'))
    files = sorted(glob.glob(os.path.join(ROOT, 'script', 'jetters_*.txt')))
    info = []
    for f in files:
        jmp, size, unknown, lines = scan(f, tbl, widths)
        if jmp is None:
            print('ERROR %s has no #JMP' % os.path.basename(f))
            return 1
        info.append((jmp, size, os.path.basename(f), unknown, lines))
    info.sort()
    ok = True
    print('Script blocks (sizes are close estimates of what Atlas writes):')
    for i, (jmp, size, name, unknown, _) in enumerate(info):
        end = jmp + size
        nxt = info[i + 1][0] if i + 1 < len(info) else None
        room = (nxt - jmp) if nxt is not None else None
        flag = ''
        if nxt is not None and end > nxt:
            flag = '  <-- OVERLAPS %s by %d bytes!' % (info[i + 1][2], end - nxt)
            ok = False
        elif room is not None and size > room * 0.9:
            flag = '  (over 90%% full)'
        print('  %-18s 0x%06X-0x%06X  %6d bytes%s%s' % (
            name, jmp, end, size, '  free %6d' % (room - size) if room is not None and room >= size else '', flag))
        if unknown:
            print('     characters/tags not in the table: %s' % ', '.join('%r x%d' % kv for kv in sorted(unknown.items())))
    if rom:
        path = rom if os.path.isabs(rom) else os.path.join(ROOT, rom)
        data = open(path, 'rb').read()
        for jmp, size, name, _, _ in info:
            area = data[jmp:jmp + size + 16]
            if any(b not in (0x00, 0xFF) for b in area):
                first = next(k for k, b in enumerate(area) if b not in (0x00, 0xFF))
                print('ERROR %s: ROM already has data at 0x%06X (inside this text block) - '
                      'armips put something there; move the #JMP' % (name, jmp + first))
                ok = False
    allines = sorted((w, n, ln, p) for _, _, n, _, ls in info for (w, ln, p) in ls)
    if width:
        wide = [x for x in allines if x[0] > width]
        print('\n%d line(s) wider than %d px:' % (len(wide), width))
        for w, n, ln, p in reversed(wide):
            print('  %3d px  %s:%d  %s' % (w, n, ln, p.strip()))
    else:
        print('\nWidest lines (use --width N to list all over N px):')
        for w, n, ln, p in reversed(allines[-5:]):
            print('  %3d px  %s:%d  %s' % (w, n, ln, p.strip()))
    over = check_pages(files)
    if over:
        print('\nWARNING: %d text box page(s) need more than %d tiles - the start of the page will get'
              ' overwritten. Shorten or re-wrap these pages:' % (len(over), PAGE_TILES))
        for name, ln, n in over:
            print('  %s:%d  %d tiles' % (name, ln, n))
    if not ok:
        print('\nScript check FAILED - fix the #JMP addresses above so no block overlaps the next.')
        return 1
    print('\nScript check OK.')
    return 0


def main():
    return main_args(sys.argv[1:])


if __name__ == '__main__':
    sys.exit(main())
