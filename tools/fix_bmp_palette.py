#!/usr/bin/env python3
"""Pad 8-bit BMP palettes to the full 256 entries.

tools\\g4 expects an 8-bit BMP's pixels to start right after a 256-colour
palette (offset 1078). Photoshop and some other editors save only the colours
the image uses (for example 16), so the pixels start earlier; g4 then reads the
picture 4 rows too low and fills the top rows with junk - on the title screen
that showed up as a red line across the top.

This rewrites such files in place with the palette padded to 256 entries. The
pixel indices and colours are not changed, so the picture is identical.

  python tools/fix_bmp_palette.py --build build.bat  (every .bmp build.bat feeds to tools\g4)
  python tools/fix_bmp_palette.py a.bmp b.bmp ...

Only use it on images that go through tools\g4. tools\g4custom reads short
palettes correctly, so its images are left as they are.
"""
import os
import struct
import sys


def fix(path):
    if not os.path.isfile(path):
        return False
    data = open(path, 'rb').read()
    if data[:2] != b'BM' or len(data) < 54:
        return False
    off = struct.unpack_from('<I', data, 10)[0]
    dib = struct.unpack_from('<I', data, 14)[0]
    bits = struct.unpack_from('<H', data, 28)[0]
    comp = struct.unpack_from('<I', data, 30)[0]
    if bits != 8 or comp != 0 or dib < 40:
        return False
    pal_start = 14 + dib
    entries = (off - pal_start) // 4
    if entries >= 256 or entries <= 0:
        return False
    w = struct.unpack_from('<i', data, 18)[0]
    h = abs(struct.unpack_from('<i', data, 22)[0])
    stride = (w + 3) & ~3
    pixels = data[off:off + stride * h]
    if len(pixels) != stride * h:
        sys.exit('%s: pixel data is shorter than the header says' % path)
    header = bytearray(data[:pal_start])
    palette = data[pal_start:pal_start + entries * 4] + b'\0' * ((256 - entries) * 4)
    new_off = pal_start + 1024
    struct.pack_into('<I', header, 2, new_off + len(pixels))   # file size
    struct.pack_into('<I', header, 10, new_off)                # pixel data offset
    struct.pack_into('<I', header, 34, len(pixels))            # image size
    struct.pack_into('<I', header, 46, 0)                      # colours used: 0 = all 256
    with open(path, 'wb') as f:
        f.write(bytes(header) + palette + pixels)
    return entries


def g4_inputs(bat):
    files = []
    for line in open(bat, encoding='utf-8', errors='replace'):
        parts = line.split()
        if len(parts) > 2 and parts[0].lower() == 'tools\\g4':
            files += [p.replace('\\', os.sep) for p in parts[2:] if p.lower().endswith('.bmp')]
    return files


def main(args):
    files = []
    if args[:1] == ['--build']:
        files = g4_inputs(args[1] if len(args) > 1 else 'build.bat')
        args = []
    for a in args:
        if os.path.isdir(a):
            files += [os.path.join(a, n) for n in sorted(os.listdir(a)) if n.lower().endswith('.bmp')]
        else:
            files.append(a)
    for p in files:
        n = fix(p)
        if n:
            print('fix_bmp_palette: %s had a %d-colour palette, padded to 256' % (p, n))


if __name__ == '__main__':
    main(sys.argv[1:])
