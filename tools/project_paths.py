#!/usr/bin/env python3
"""Where the project's clean ROM and character table (TBL) are.

Shared by the Sprite Editor (spriteframes_gui.py), spriteframes.py and
check_script.py, so they all agree.

* Target ROM - the untouched Japanese ROM. Normally jetters.gba in the project
  folder; a different file can be picked in the editor's Settings (saved in
  sprites/editor_settings.json, which is per computer and not in git).
* TBL file - the table the script files use. The script files name it
  themselves (#ADDTBL("script/jetters_eng.tbl", Table)), and Atlas reads that
  line when building, so that line is the one setting. Changing the TBL in the
  editor rewrites it in every script file.
"""
import json
import os
import re
import zlib

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
SETTINGS = os.path.join(ROOT, 'sprites', 'editor_settings.json')
SCRIPT_DIR = os.path.join(ROOT, 'script')
DEFAULT_TBL = 'script/jetters_eng.tbl'
ROM_NAMES = ('jetters.gba', 'Jetters.gba', 'JETTERS.GBA')

GAME_TITLE = 'Bomberman Jetters - Densetsu no Bomberman (Japan)'
GAME_CODE = b'AJZJ'          # header 0xAC
ROM_SIZE = 8 * 1024 * 1024
CLEAN_CRC32 = 0x70C423B8      # untouched Japanese ROM

SCRIPT_RE = re.compile(r'^jetters_\d+\.txt$')
ADDTBL_RE = re.compile(r'^(\s*#ADDTBL\(\s*")([^"]*)(".*)$')


# ------------------------------------------------------------------ settings
def load_settings():
    try:
        with open(SETTINGS, encoding='utf-8') as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(s):
    os.makedirs(os.path.dirname(SETTINGS), exist_ok=True)
    with open(SETTINGS, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(s, f, indent=2, ensure_ascii=False)


def abspath(p):
    """A path from the user or a settings file -> absolute (relative = from the project folder)."""
    p = os.path.expanduser(str(p).strip().strip('"'))
    return os.path.normpath(p if os.path.isabs(p) else os.path.join(ROOT, p))


def shortpath(p):
    """Absolute path -> project-relative with / if it is inside the project, else unchanged."""
    p = os.path.normpath(p)
    try:
        rel = os.path.relpath(p, ROOT)
    except ValueError:          # other drive on Windows
        return p
    if rel == '..' or rel.startswith('..' + os.sep):
        return p
    return rel.replace(os.sep, '/')


# ------------------------------------------------------------------ ROM
def check_rom(path):
    """-> (problem, warning). problem is None if the file can be used."""
    if not os.path.isfile(path):
        return 'file not found: %s' % path, None
    size = os.path.getsize(path)
    if size < 0x200:
        return 'not a GBA ROM (file is only %d bytes)' % size, None
    with open(path, 'rb') as f:
        data = f.read()
    if data[0xB2] != 0x96:      # fixed byte in every GBA header
        return 'not a GBA ROM: %s' % os.path.basename(path), None
    code = data[0xAC:0xB0]
    if code != GAME_CODE:
        return ('this is not %s: its game code is %r, expected %r'
                % (GAME_TITLE, code.decode('latin-1'), GAME_CODE.decode())), None
    crc = zlib.crc32(data) & 0xFFFFFFFF
    if size != ROM_SIZE or crc != CLEAN_CRC32:
        return None, ('this is Bomberman Jetters but not the untouched ROM (CRC32 %08X, expected %08X). '
                      'If it is already patched (for example jetters_eng.gba), the build and the patches '
                      'made from it will be wrong.' % (crc, CLEAN_CRC32))
    return None, None


def rom_setting():
    return (load_settings().get('rom') or '').strip()


def find_clean_rom(extra=None):
    """Path of the clean ROM, or None. Order: Settings > Target ROM, then
    sprites.json's "rom", then jetters.gba in the project folder."""
    cands = []
    s = rom_setting()
    if s:
        cands.append(abspath(s))
    if extra:
        cands.append(abspath(extra))
    cands += [os.path.join(ROOT, n) for n in ROM_NAMES]
    for p in cands:
        if os.path.isfile(p):
            return p
    for n in os.listdir(ROOT):
        if n.lower() == 'jetters.gba':
            return os.path.join(ROOT, n)
    return None


def project_rom():
    """jetters.gba in the project folder (what build.asm and flips use), or None."""
    for n in os.listdir(ROOT):
        if n.lower() == 'jetters.gba' and os.path.isfile(os.path.join(ROOT, n)):
            return os.path.join(ROOT, n)
    return None


# ------------------------------------------------------------------ TBL
def script_files():
    if not os.path.isdir(SCRIPT_DIR):
        return []
    return [os.path.join(SCRIPT_DIR, n) for n in sorted(os.listdir(SCRIPT_DIR)) if SCRIPT_RE.match(n)]


def addtbl_of(path):
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            m = ADDTBL_RE.match(line.rstrip('\r\n'))
            if m:
                return m.group(2)
    return None


def script_tables():
    """{table path as written: [script file names]}"""
    out = {}
    for p in script_files():
        t = addtbl_of(p)
        if t:
            out.setdefault(t, []).append(os.path.basename(p))
    return out


def script_table():
    """Absolute path of the TBL the script files use (the first #ADDTBL found)."""
    for p in script_files():
        t = addtbl_of(p)
        if t:
            return abspath(t)
    return abspath(DEFAULT_TBL)


def read_table(path):
    """-> {code: value} for every 'HEX=value' line (codes of 1 or more bytes)."""
    out = {}
    with open(path, encoding='utf-8-sig', errors='replace') as f:
        for raw in f:
            line = raw.rstrip('\r\n')
            if line.startswith('/'):
                line = line[1:]
            if '=' not in line:
                continue
            k, v = line.split('=', 1)
            if k and len(k) % 2 == 0 and all(c in '0123456789ABCDEFabcdef' for c in k):
                out[int(k, 16) if len(k) == 2 else k.upper()] = v
    return out


def set_script_table(path):
    """Point #ADDTBL in every script file at path. Returns the files changed.
    Only that line changes; line endings and everything else stay as they are."""
    p = abspath(path)
    if not os.path.isfile(p):
        raise ValueError('TBL file not found: %s' % path)
    tbl = read_table(p)
    if not any(isinstance(k, int) for k in tbl):
        raise ValueError('%s has no "XX=character" lines - is it a table file?' % path)
    new = shortpath(p)
    changed = []
    for sp in script_files():
        raw = open(sp, 'rb').read()
        text = raw.decode('utf-8', 'surrogateescape')
        lines = text.split('\n')
        hit = False
        for i, line in enumerate(lines):
            cr = '\r' if line.endswith('\r') else ''
            m = ADDTBL_RE.match(line.rstrip('\r'))
            if m and m.group(2) != new:
                lines[i] = m.group(1) + new + m.group(3) + cr
                hit = True
        if hit:
            with open(sp, 'wb') as f:
                f.write('\n'.join(lines).encode('utf-8', 'surrogateescape'))
            changed.append(os.path.basename(sp))
    return changed
