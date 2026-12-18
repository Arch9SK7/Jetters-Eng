#!/usr/bin/env python3
"""Draw the patch version (e.g. v1.0.6) into the title screen graphic.

    python tools/title_version.py            asks for the version (Enter keeps the last one)
    python tools/title_version.py 1.0.7      no question

Reads assets/245144.bmp (the copyright line layer of the title screen), clears
the version row and draws "v" + the version in the same outlined style as the
copyright text, then writes build/245144_title.bmp for tools\\g4. The asset itself
is never changed. The last version used is kept in assets/title_version.txt.

Versions run from 0.0.0 to 99.99.99.
"""
import os
import re
import sys

try:
    from PIL import Image
except ImportError:
    sys.exit('Pillow is required: pip install pillow')

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SRC = os.path.join(ROOT, 'assets', '245144.bmp')
DST = os.path.join(ROOT, 'build', '245144_title.bmp')
LAST = os.path.join(ROOT, 'assets', 'title_version.txt')
VERSION_RE = re.compile(r'^\d{1,2}\.\d{1,2}\.\d{1,2}$')

X0, Y0 = 8, 144            # top-left of the version (tile row 18, one tile in)
ROW = (0, 144, 240, 152)   # cleared before drawing: holds only the version

# '.' transparent, '#' white, '+' grey, 'o' black outline (palette 0..3)
GLYPHS = {
    'v': ["ooo..ooo", "o#o..o#o", "o#o..o#o", "o#o..o#o", "o+#oo#+o", ".o#oo#o.", ".oo##oo.", "..o##o.."],
    '.': ["........", "........", "........", "........", "........", ".oooo...", ".o##o...", ".oooo..."],
    '0': [".oooooo.", "oo####oo", "o#+oo+#o", "o#oooo#o", "o#o..o#o", "o#oooo#o", "o#+oo+#o", "oo####oo"],
    '1': ["...ooo..", "..oo#o..", ".oo##o..", ".o#+#o..", ".ooo#o..", "...o#o..", ".ooo#ooo", ".o#####o"],
    '2': [".oooooo.", "oo####oo", "o#+oo+#o", "o#oooo#o", "oooo+#oo", ".oo##oo.", "oo#+oooo", "o######o"],
    '5': ["oooooooo", "o######o", "o#oooooo", "o#####oo", "oooooo#o", "oooooo#o", "o#+oo+#o", "oo####oo"],
    '6': [".oooooo.", "oo####o.", "o#+oooo.", "o#oooooo", "o######o", "o#oooo#o", "o#+oo+#o", "oo####oo"],
}
# the rest: white/grey strokes only; the black outline is added around them below
STROKES = {
    '3': ["........", "..####..", ".#+..+#.", "......#.", "...###..", "......#.", ".#+..+#.", "..####.."],
    '4': ["........", "....##..", "...#.#..", "..#..#..", ".#+..#..", ".######.", ".....#..", ".....#.."],
    '7': ["........", ".######.", "......#.", ".....#..", "....#...", "...+#...", "...#....", "...#...."],
    '8': ["........", "..####..", ".#+..+#.", ".#+..+#.", "..####..", ".#+..+#.", ".#+..+#.", "..####.."],
    '9': ["........", "..####..", ".#+..+#.", ".#....#.", "..#####.", "......#.", ".+...+#.", "..####.."],
}


def outlined(rows):
    out = []
    for y in range(8):
        line = ''
        for x in range(8):
            c = rows[y][x]
            if c in '#+':
                line += c
            elif any(0 <= y + dy < 8 and 0 <= x + dx < 8 and rows[y + dy][x + dx] in '#+'
                     for dy in (-1, 0, 1) for dx in (-1, 0, 1)):
                line += 'o'
            else:
                line += '.'
        out.append(line)
    return out


for _k, _v in STROKES.items():
    GLYPHS[_k] = outlined(_v)

COLOUR = {'.': 0, '#': 1, '+': 2, 'o': 3}


def last_version():
    try:
        v = open(LAST, encoding='utf-8').read().strip()
        return v if VERSION_RE.match(v) else None
    except OSError:
        return None


def ask():
    last = last_version()
    while True:
        try:
            v = input('Patch version for the title screen (0.0.0 to 99.99.99)%s: '
                      % (' [Enter = %s]' % last if last else '')).strip()
        except EOFError:
            v = ''
        if not v and last:
            return last
        v = v.lstrip('vV')
        if VERSION_RE.match(v):
            return v
        print('  "%s" is not a version like 1.0.7 - three numbers of 0 to 99 with dots between them.' % v)
        if not sys.stdin.isatty() and not last:
            sys.exit('no version given')


def draw(version, src=SRC, dst=DST):
    im = Image.open(src)
    if im.mode != 'P':
        sys.exit('%s must be an indexed (palette) image' % src)
    im.load()
    im = im.copy()
    px = im.load()
    for y in range(ROW[1], ROW[3]):
        for x in range(ROW[0], ROW[2]):
            px[x, y] = 0
    for i, ch in enumerate('v' + version):
        g = GLYPHS[ch]
        for y in range(8):
            for x in range(8):
                c = COLOUR[g[y][x]]
                if c:
                    px[X0 + i * 8 + x, Y0 + y] = c
    pal = im.getpalette()
    im.putpalette((pal + [0] * 768)[:768])   # full 256-colour palette: tools\g4 needs it
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    im.save(dst)


def main(args):
    v = args[0].strip().lstrip('vV') if args and args[0].strip() else None
    if v is None:
        v = ask()
    elif not VERSION_RE.match(v):
        sys.exit('title_version: "%s" is not a version like 1.0.7 (0.0.0 to 99.99.99)' % args[0])
    draw(v)
    with open(LAST, 'w', encoding='utf-8', newline='\n') as f:
        f.write(v + '\n')
    print('Title screen version: v%s' % v)


if __name__ == '__main__':
    main(sys.argv[1:])
