#!/usr/bin/env python3
import contextlib
import hashlib
import io
import json
import mimetypes
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spriteframes as sf  # noqa: E402
import check_script as cs  # noqa: E402
import project_paths as pp  # noqa: E402

try:
    from PIL import Image
except ImportError:
    sys.exit('Pillow is required: pip install pillow')

UI_DIR = os.path.join(HERE, 'editor_ui')
LOCK = threading.Lock()


# --------------------------------------------------------------- helpers
def run_cmd(fn, args):
    buf = io.StringIO()
    ok = True
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            r = fn(args)
            if r is False or (isinstance(r, int) and not isinstance(r, bool) and r != 0):
                ok = False
        except SystemExit as e:
            if e.code not in (None, 0):
                print(e.code)
                ok = False
        except Exception as e:
            print('ERROR: %r' % e)
            ok = False
    return ok, buf.getvalue()


def safe_path(rel):
    p = os.path.normpath(os.path.join(sf.ROOT, rel))
    if not (p == sf.ROOT or p.startswith(sf.ROOT + os.sep)):
        raise ValueError('path outside the project: %s' % rel)
    return p


def png_of(rel):
    """Indexed BMP -> RGBA PNG with colour 0 transparent (1-bit fonts: white glyphs)."""
    im = Image.open(safe_path(rel))
    if im.mode == '1':
        a = im.convert('L')
        rgba = Image.new('RGBA', im.size, (255, 255, 255, 0))
        rgba.putalpha(a)
    else:
        rgba = im.convert('RGBA')
        if im.mode == 'P':
            idx = Image.frombytes('L', im.size, im.tobytes())
            rgba.putalpha(idx.point(lambda v: 0 if v == 0 else 255))
    buf = io.BytesIO()
    rgba.save(buf, 'PNG')
    return buf.getvalue()


def sheet_info(rel):
    full = safe_path(rel)
    if not os.path.exists(full):
        return dict(sheetOk=False, sheetW=256, sheetH=8, nonempty=[], sheetMtime=0)
    tiles, im = sf.load_sheet(rel)
    return dict(sheetOk=True, sheetW=im.size[0], sheetH=im.size[1], sheetMtime=os.path.getmtime(full),
                nonempty=[i for i, t in enumerate(tiles) if any(t)])


load_settings = pp.load_settings
save_settings = pp.save_settings


def project_status():
    """What the Settings window shows: which ROM and TBL are in use and any problems."""
    s = load_settings()
    rom = pp.find_clean_rom(sf.load_config().get('rom'))
    problem = warning = None
    if rom:
        problem, warning = pp.check_rom(rom)
    elif s.get('rom'):
        problem = 'Target ROM not found: %s' % s['rom']
    else:
        problem = 'No ROM found. Put the untouched Japanese ROM in the project folder as jetters.gba, or pick it here.'
    tables = pp.script_tables()
    return dict(rom=pp.shortpath(rom) if rom else '', romProblem=problem, romWarning=warning,
                projectRom=bool(pp.project_rom()),
                tbl=pp.shortpath(pp.script_table()),
                tblMixed=['%s (%s)' % (t, ', '.join(f)) for t, f in tables.items()] if len(tables) > 1 else [])


def apply_settings(body):
    """Save Settings. Returns log lines. Raises ValueError (nothing saved) on a bad ROM/TBL."""
    s = load_settings()
    out = []
    if 'emulator' in body:
        s['emulator'] = body['emulator'].strip().strip('"')
    if 'armorFix' in body:
        s['armorFix'] = bool(body['armorFix'])
    if 'rom' in body:
        r = body['rom'].strip().strip('"')
        if r:
            full = pp.abspath(r)
            problem, warning = pp.check_rom(full)
            if problem:
                raise ValueError('Target ROM: ' + problem)
            if warning:
                out.append('WARNING: ' + warning)
            s['rom'] = pp.shortpath(full)
            if not pp.project_rom():
                # build.asm, Atlas and flips all read jetters.gba from the project folder
                if warning:
                    out.append('not copied into the project folder as jetters.gba, because it is not the untouched ROM')
                else:
                    shutil.copyfile(full, os.path.join(sf.ROOT, 'jetters.gba'))
                    out.append('copied %s to the project folder as jetters.gba (build.bat uses that name)'
                               % os.path.basename(full))
            elif os.path.normcase(pp.project_rom()) != os.path.normcase(full):
                out.append('note: the project folder already has %s; build.bat keeps using that one'
                           % os.path.basename(pp.project_rom()))
        else:
            s.pop('rom', None)
    if body.get('tbl', '').strip():
        t = body['tbl'].strip().strip('"')
        if os.path.normcase(pp.abspath(t)) != os.path.normcase(pp.script_table()) or len(pp.script_tables()) > 1:
            changed = pp.set_script_table(t)
            out.append('TBL: %s - #ADDTBL updated in %d script file(s)' % (pp.shortpath(pp.abspath(t)), len(changed)))
    save_settings(s)
    out.append('settings saved')
    return out


def browse(kind, current=''):
    """Native file picker (tkinter) so players can point at their own files."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        raise ValueError('The Browse button needs tkinter (it comes with the normal Python installer). '
                         'Type or paste the path instead.')
    kinds = {
        'rom': ('Pick the untouched Japanese Bomberman Jetters ROM', [('GBA ROM', '*.gba'), ('All files', '*.*')]),
        'tbl': ('Pick the character table (TBL) for the script', [('Table file', '*.tbl'), ('All files', '*.*')]),
        'emulator': ('Pick your emulator', [('Programs', '*.exe'), ('All files', '*.*')] if os.name == 'nt'
                     else [('All files', '*')]),
    }
    title, types = kinds[kind]
    start = pp.abspath(current) if current else sf.ROOT
    if not os.path.isdir(start):
        start = os.path.dirname(start)
    if not os.path.isdir(start):
        start = sf.ROOT
    root = tk.Tk()
    root.withdraw()
    root.attributes('-topmost', True)
    try:
        p = filedialog.askopenfilename(parent=root, title=title, initialdir=start, filetypes=types)
    finally:
        root.destroy()
    if not p:
        return ''
    return p if kind == 'emulator' else pp.shortpath(os.path.abspath(p))


def font_report(font, codes):
    """Codes in the table whose cell in the font image is empty (the letter would be invisible),
    and free codes in the printable range that new letters can use."""
    empty = []
    try:
        im = Image.open(safe_path(font)).convert('L')
        if im.size[0] >= 128 and im.size[1] >= 128:
            bg = max(im.getcolors(im.size[0] * im.size[1]))[1]   # most common colour, like font1bpp.py
            for ch, code in codes.items():
                if ch.strip() == '' or code < 0x20:
                    continue
                cell = im.crop(((code % 16) * 8, (code // 16) * 8, (code % 16) * 8 + 8, (code // 16) * 8 + 8))
                if all(v == bg for v in cell.tobytes()):
                    empty.append(ch)
    except (OSError, ValueError):
        pass
    used = set(codes.values())
    free = [c for c in range(0x80, 0xD0) if c not in used]
    return empty, free


def piece_dict(p):
    return dict(x=p.x, y=p.y, w=p.w, h=p.h, tile=p.tile, pal=p.pal, prio=p.prio, flag=p.flag,
                hflip=p.hflip, vflip=p.vflip, a0x=p.a0x, a1x=p.a1x)


def dict_piece(d):
    return sf.Piece(x=int(d['x']), y=int(d['y']), w=int(d['w']), h=int(d['h']), tile=int(d['tile']),
                    pal=int(d.get('pal', 0)), prio=int(d.get('prio', 0)), flag=int(d.get('flag', 0xFF)),
                    hflip=bool(d.get('hflip')), vflip=bool(d.get('vflip')),
                    a0x=int(d.get('a0x', 0)), a1x=int(d.get('a1x', 0)))


def sprite_sheet_path(sc):
    out = sc.get('sheet_out')
    if out and os.path.exists(os.path.join(sf.ROOT, out)):
        return out
    return sc['sheet']


def sprite_payload(name, table):
    cfg = sf.load_config()
    rom = sf.find_rom(cfg)
    name, sc = sf.sprite_cfg(cfg, name)
    tables = sf.tables_of(sc)
    if table is None or table not in tables:
        table = tables[0]
    sp = sprite_sheet_path(sc)
    info = sheet_info(sp)
    tiles = sf.load_sheet(sp)[0] if info['sheetOk'] else None
    rom_frames = [sf.decode_frame(rom.frame_bytes(f)) for f in rom.frame_table(table)]
    fp = sf.frames_path(name, table)
    generated = False
    if os.path.exists(fp):
        with open(fp) as f:
            text = f.read()
        generated = 'GENERATED by' in text
        _, fd = sf.parse_frames_text(text, tiles, fp)
        frames = [fd.get(i, rom_frames[i]) for i in range(len(rom_frames))]
        source = os.path.relpath(fp, sf.ROOT)
    else:
        frames = rom_frames
        source = 'ROM (no frames file yet - saving creates one)'
    d = dict(name=name, table=table, tables=['0x%08X' % t for t in tables], note=sc.get('note', ''),
             source=source, generated=generated,
             frames=[[piece_dict(p) for p in ps] for ps in frames],
             romFrames=[[piece_dict(p) for p in ps] for ps in rom_frames],
             anims=sf.parse_anims(rom, table), sheet=sp,
             words=sc.get('words', []), hasSheetOut=bool(sc.get('sheet_out')))
    d.update(info)
    variants = []
    for v in sc.get('variants', []):
        vp = v.get('sheet_out') if v.get('sheet_out') and os.path.exists(safe_path(v['sheet_out'])) else v['sheet']
        vi = sheet_info(vp)
        vi.update(name=v['name'], sheet=vp)
        variants.append(vi)
    d['variants'] = variants
    return d


def save_frames(name, table, frames):
    cfg = sf.load_config()
    rom = sf.find_rom(cfg)
    name, sc = sf.sprite_cfg(cfg, name)
    n = len(rom.frame_table(table))
    if len(frames) != n:
        raise ValueError('frame count must stay %d' % n)
    pieces = []
    for i, fr in enumerate(frames):
        ps = [dict_piece(d) for d in fr]
        try:
            sf.encode_frame(ps)
        except ValueError as e:
            raise ValueError('frame %d: %s' % (i, e))
        pieces.append(ps)
    os.makedirs(sf.FRAMES_DIR, exist_ok=True)
    fp = sf.frames_path(name, table)
    note = (sc.get('note', '') + '\nSaved by the editor.').strip()
    with open(fp, 'w', newline='\n') as f:
        f.write(sf.frames_to_text(name, table, pieces, note))
    return os.path.relpath(fp, sf.ROOT)


def add_sprite(body):
    cfg = sf.load_config()
    name = body['name'].strip()
    if not name or not name.replace('_', '').isalnum():
        raise ValueError('name must be letters, digits or _')
    if any(k.lower() == name.lower() for k in cfg['sprites']):
        raise ValueError('a sprite called %s already exists' % name)
    table = sf.parse_int(body['table'])
    sheet = body.get('sheet', '').strip().replace('\\', '/')
    msg = ''
    if body.get('extract'):
        rom = sf.find_rom(cfg)
        ent = [e for e in sf.bank_entries(rom) if e['table'] == table and 'gfx' in e]
        if not ent:
            raise ValueError('no known graphics for that table; give a sheet path instead')
        sheet = sheet or 'sprites/%s/%s_jp.bmp' % (name, name)
        n = sf.extract_sheet(rom, ent[0]['gfx'], ent[0]['pal'], safe_path(sheet))
        msg = 'extracted %d tiles from 0x%08X to %s' % (n, ent[0]['gfx'], sheet)
    if not sheet or not os.path.exists(safe_path(sheet)):
        raise ValueError('sheet not found: %s' % sheet)
    cfg['sprites'][name] = dict(note=body.get('note', ''), tables=['0x%08X' % table], sheet=sheet)
    with open(sf.CONFIG, 'w', newline='\n') as f:
        json.dump(cfg, f, indent=2)
    return name, msg


def map_cfg(name):
    cfg = sf.load_maps_config()
    for k, v in cfg.get('maps', {}).items():
        if k.lower() == name.lower():
            return cfg, k, v
    raise ValueError('unknown map %s' % name)


def map_payload(name):
    cfg, name, mc = map_cfg(name)
    w, h = int(mc['width']), int(mc['height'])
    n = w * h
    rom_entries = None
    if mc.get('rom'):
        rom = sf.find_rom(sf.load_config())
        a = sf.parse_int(mc['rom']) & 0x1FFFFFF
        rom_entries = list(struct.unpack_from('<%dH' % n, rom.data, a))
    fpath = safe_path(mc['file']) if mc.get('file') else None
    if fpath and os.path.exists(fpath):
        data = open(fpath, 'rb').read()
        if len(data) < n * 2:
            data += b'\0' * (n * 2 - len(data))
        entries = list(struct.unpack_from('<%dH' % n, data, 0))
        source = mc['file']
    elif rom_entries is not None:
        entries = list(rom_entries)
        source = 'ROM 0x%08X (saving writes %s)' % (sf.parse_int(mc['rom']), mc.get('file'))
    else:
        raise ValueError('map %s has no file and no ROM address' % name)
    d = dict(name=name, width=w, height=h, base=int(mc.get('base', 0)), note=mc.get('note', ''),
             sheet=mc['sheet'], file=mc.get('file'), rom=mc.get('rom'), entries=entries,
             romEntries=rom_entries, source=source)
    d.update(sheet_info(mc['sheet']))
    return d


def save_map(name, entries):
    cfg, name, mc = map_cfg(name)
    n = int(mc['width']) * int(mc['height'])
    if len(entries) != n:
        raise ValueError('map must have %d entries' % n)
    if not mc.get('file'):
        raise ValueError('map has no "file" to save to')
    p = safe_path(mc['file'])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'wb') as f:
        f.write(struct.pack('<%dH' % n, *[int(e) & 0xFFFF for e in entries]))
    return mc['file']


def add_map(body):
    cfg = sf.load_maps_config()
    name = body['name'].strip()
    if not name or not name.replace('_', '').isalnum():
        raise ValueError('name must be letters, digits or _')
    if any(k.lower() == name.lower() for k in cfg.get('maps', {})):
        raise ValueError('a map called %s already exists' % name)
    sheet = body['sheet'].strip().replace('\\', '/')
    if not os.path.exists(safe_path(sheet)):
        raise ValueError('sheet not found: %s' % sheet)
    w, h = int(body['width']), int(body['height'])
    if not (1 <= w <= 64 and 1 <= h <= 64):
        raise ValueError('width/height must be 1..64 tiles')
    f = body.get('file', '').strip().replace('\\', '/') or 'sprites/maps/%s_m.bin' % name
    rom = body.get('rom', '').strip()
    if not rom and not os.path.exists(safe_path(f)):
        raise ValueError('give a ROM address or an existing .bin map file')
    mc = dict(note=body.get('note', ''), sheet=sheet, width=w, height=h, base=int(body.get('base') or 0), file=f)
    if rom:
        mc['rom'] = '0x%08X' % (sf.parse_int(rom) | 0x08000000)
    cfg.setdefault('maps', {})[name] = mc
    sf.save_maps_config(cfg)
    return name


def set_map_base(name, base):
    cfg, name, mc = map_cfg(name)
    mc['base'] = int(base)
    sf.save_maps_config(cfg)


SCRIPT_DIR = os.path.join(sf.ROOT, 'script')
WRITE_RE = re.compile(r'^\s*#WRITE\(\s*\w+\s*,\s*\$([0-9A-Fa-f]+)\s*\)')


def script_file_path(name):
    if not re.match(r'^jetters_\d+\.txt$', name):
        raise ValueError('bad script name')
    return os.path.join(SCRIPT_DIR, name)


def read_lines(path):
    raw = open(path, 'rb').read()
    text = raw.decode('utf-8', 'surrogateescape')
    crlf = '\r\n' in text
    return text.split('\n'), crlf


def script_blocks(lines):
    writes = [i for i, l in enumerate(lines) if WRITE_RE.match(l)]
    blocks = []
    for k, i in enumerate(writes):
        start = i + 1
        end = writes[k + 1] if k + 1 < len(writes) else len(lines)
        while end > start:
            s = lines[end - 1].strip()
            if s == '' or s.startswith('//') or s.startswith('#'):
                end -= 1
            else:
                break
        ptr = int(WRITE_RE.match(lines[i]).group(1), 16)
        text = '\n'.join(l.rstrip('\r') for l in lines[start:end])
        blocks.append(dict(i=k, ptr=ptr, line=i + 1, start=start, end=end, text=text,
                           hash=hashlib.md5(text.encode('utf-8', 'surrogateescape')).hexdigest()))
    return blocks


def script_files():
    tbl_path = pp.script_table()
    tbl = cs.load_table(tbl_path)
    widths = cs.load_widths(os.path.join(sf.ROOT, 'asm', 'Font.asm'), tbl_path)
    out = []
    for f in sorted(os.listdir(SCRIPT_DIR)):
        if not re.match(r'^jetters_\d+\.txt$', f):
            continue
        jmp, size, unknown, _ = cs.scan(os.path.join(SCRIPT_DIR, f), tbl, widths)
        lines, _ = read_lines(os.path.join(SCRIPT_DIR, f))
        title = ''
        for l in lines[:6]:
            m = re.match(r'//BLOCK #\d+ NAME:\s*(.*)', l.strip())
            if m:
                title = m.group(1).strip()
        out.append(dict(name=f, title=title, jmp=jmp, size=size, unknown=sorted(unknown),
                        strings=len(script_blocks(lines))))
    jmps = sorted(x['jmp'] for x in out if x['jmp'] is not None)
    for x in out:
        nxt = [j for j in jmps if x['jmp'] is not None and j > x['jmp']]
        x['room'] = (nxt[0] - x['jmp']) if nxt else None
        x['overlap'] = bool(nxt) and x['jmp'] + x['size'] > nxt[0]
    return out


def width_table():
    """All 256 widths from asm/Font.asm (WidthTable)."""
    vals = []
    try:
        txt = open(os.path.join(sf.ROOT, 'asm', 'Font.asm'), encoding='utf-8', errors='replace').read()
    except OSError:
        return [8] * 256
    m = re.search(r'WidthTable:(.*?)\.endautoregion', txt, re.S)
    body = m.group(1) if m else ''
    for line in body.splitlines():
        line = line.split(';', 1)[0].strip()
        mf = re.match(r'\.fill\s+(\w+)\s*,\s*(\w+)', line)
        md = re.match(r'\.db\s+(.*)', line)
        if mf:
            vals += [int(mf.group(2), 0)] * int(mf.group(1), 0)
        elif md:
            vals += [int(v, 0) for v in md.group(1).split(',') if v.strip()]
    vals = (vals + [8] * 256)[:256]
    return vals


def script_meta():
    tbl_chars, tbl_tags = {}, {}
    tbl_path = pp.script_table()
    if not os.path.isfile(tbl_path):
        raise ValueError('TBL file not found: %s (pick one in Settings)' % pp.shortpath(tbl_path))
    for raw in open(tbl_path, encoding='utf-8-sig', errors='replace'):
        line = raw.rstrip('\r\n').lstrip('/')
        if '=' not in line:
            continue
        k, v = line.split('=', 1)
        if len(k) == 2 and all(c in '0123456789ABCDEFabcdef' for c in k):
            is_tag = len(v) > 2 and v.startswith('<') and v.endswith('>')
            (tbl_tags if is_tag else tbl_chars).setdefault(v, int(k, 16))
    names = {}
    p11 = os.path.join(SCRIPT_DIR, 'jetters_011.txt')
    if os.path.exists(p11):
        lines, _ = read_lines(p11)
        for b in script_blocks(lines):
            idx = (b['ptr'] - 0x1D2EA8) // 4
            if 0 <= idx < 256 and (b['ptr'] - 0x1D2EA8) % 4 == 0:
                t = '\n'.join(l for l in b['text'].split('\n') if not l.strip().startswith('//'))
                names[idx] = re.sub(r'<[^<>]*>', '', t).strip()
    font = 'assets/Font.bmp'
    empty, free = font_report(font, tbl_chars)
    # dialogue box from the game's own textbox settings (0x081D5C9C): text area 23 x 3 tiles
    return dict(chars=tbl_chars, tags=tbl_tags, widths=width_table(), names=names,
                table=pp.shortpath(tbl_path), emptyGlyphs=empty, freeCodes=free,
                font=font, fontOk=os.path.exists(safe_path(font)),
                box=dict(width=184, rows=3, lineStep=16, halfStep=8))


def script_file(name):
    lines, crlf = read_lines(script_file_path(name))
    return dict(name=name, crlf=crlf, blocks=[{k: b[k] for k in ('i', 'ptr', 'line', 'text', 'hash')}
                                              for b in script_blocks(lines)])


def save_script(name, edits):
    path = script_file_path(name)
    lines, crlf = read_lines(path)
    blocks = script_blocks(lines)
    eol = '\r' if crlf else ''
    for e in sorted(edits, key=lambda e: -blocks[int(e['i'])]['start']):
        b = blocks[int(e['i'])]
        if b['hash'] != e['hash']:
            raise ValueError('%s changed on disk (string #%d) - reload the file first' % (name, b['i']))
        new = [l + eol for l in e['text'].replace('\r\n', '\n').split('\n')]
        lines[b['start']:b['end']] = new
    data = '\n'.join(lines).encode('utf-8', 'surrogateescape')
    with open(path, 'wb') as f:
        f.write(data)
    return len(edits)


def title_version_last():
    import title_version
    return title_version.last_version() or ''


def run_build_bat(version=None):
    if os.name != 'nt':
        return False, 'build.bat can only run on Windows.'
    import title_version
    version = (version or title_version.last_version() or '').strip().lstrip('vV')
    if not title_version.VERSION_RE.match(version):
        raise ValueError('"%s" is not a version like 1.0.7 (0.0.0 to 99.99.99)' % version)
    # build.bat asks "apply the armor mitigation fix? Y/N" with choice, which beeps at every
    # key that isn't Y or N - so answer it on the command line from Settings instead.
    armor = 'Y' if load_settings().get('armorFix') else 'N'
    r = subprocess.run(['cmd', '/c', 'build.bat', armor, version], cwd=sf.ROOT, input=b'\r\n' * 30,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=1800)
    out = r.stdout.decode('utf-8', 'replace')
    return r.returncode == 0 and 'Build Complete' in out, out


def launch_rom():
    rom = os.path.join(sf.ROOT, 'jetters_eng.gba')
    if not os.path.exists(rom):
        raise ValueError('jetters_eng.gba not found - build first')
    emu = load_settings().get('emulator', '').strip()
    if emu:
        if not os.path.exists(emu):
            raise ValueError('emulator not found: %s (fix it in Settings)' % emu)
        subprocess.Popen([emu, rom], cwd=os.path.dirname(emu) or None)
        return 'started %s' % os.path.basename(emu)
    open_path('jetters_eng.gba')
    return 'opened jetters_eng.gba with your default program'


def open_path(rel):
    p = safe_path(rel)
    if not os.path.exists(p):
        raise ValueError('not found: %s' % rel)
    if os.name == 'nt':
        os.startfile(p)  # noqa
    elif sys.platform == 'darwin':
        subprocess.Popen(['open', p])
    else:
        subprocess.Popen(['xdg-open', p])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype='application/json'):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == '/' or u.path.startswith('/ui/'):
                rel = 'index.html' if u.path == '/' else u.path[4:]
                p = os.path.normpath(os.path.join(UI_DIR, rel))
                if not p.startswith(UI_DIR) or not os.path.isfile(p):
                    return self.send(404, {'error': 'not found'})
                ctype = mimetypes.guess_type(p)[0] or 'application/octet-stream'
                if ctype.startswith('text/') or ctype.endswith('javascript'):
                    ctype += '; charset=utf-8'
                return self.send(200, open(p, 'rb').read(), ctype)
            with LOCK:
                if u.path == '/api/state':
                    cfg = sf.load_config()
                    return self.send(200, dict(
                        root=sf.ROOT, windows=os.name == 'nt', settings=load_settings(), project=project_status(),
                        version=title_version_last(),
                        sprites=[dict(name=k, tables=v['tables'], note=v.get('note', ''), words=bool(v.get('words')))
                                 for k, v in cfg['sprites'].items()],
                        maps=[dict(name=k, note=v.get('note', '')) for k, v in sf.load_maps_config().get('maps', {}).items()]))
                if u.path == '/api/sprite':
                    t = sf.parse_int(q['table']) if q.get('table') else None
                    return self.send(200, sprite_payload(q['name'], t))
                if u.path == '/api/png':
                    return self.send(200, png_of(q['path']), 'image/png')
                if u.path == '/api/banks':
                    rom = sf.find_rom(sf.load_config())
                    return self.send(200, [dict(e, table='0x%08X' % e['table'], anims='0x%08X' % e['anims'],
                                                gfx='0x%08X' % e['gfx'] if 'gfx' in e else None, pal=None)
                                           for e in sf.bank_entries(rom)])
                if u.path == '/api/map':
                    return self.send(200, map_payload(q['name']))
                if u.path == '/api/script/files':
                    return self.send(200, script_files())
                if u.path == '/api/script/meta':
                    return self.send(200, script_meta())
                if u.path == '/api/script/file':
                    return self.send(200, script_file(q['name']))
            self.send(404, {'error': 'not found'})
        except SystemExit as e:
            self.send(500, {'error': str(e.code)})
        except Exception as e:
            self.send(500, {'error': '%s: %s' % (type(e).__name__, e)})

    def do_POST(self):
        u = urlparse(self.path)
        n = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(n) or b'{}')
        try:
            if u.path == '/api/browse':
                return self.send(200, {'path': browse(body.get('kind', 'rom'), body.get('current', ''))})
            with LOCK:
                p = u.path
                if p == '/api/save':
                    fp = save_frames(body['name'], sf.parse_int(body['table']), body['frames'])
                    return self.send(200, {'ok': True, 'log': 'saved %s' % fp, 'file': fp})
                if p == '/api/revert':
                    cfg = sf.load_config()
                    name, sc = sf.sprite_cfg(cfg, body['name'])
                    fp = sf.frames_path(name, sf.parse_int(body['table']))
                    if os.path.exists(fp):
                        os.replace(fp, fp + '.bak')
                    return self.send(200, {'ok': True, 'log': 'frames file moved to %s.bak' % os.path.relpath(fp, sf.ROOT)})
                if p == '/api/build':
                    ok, log = run_cmd(sf.cmd_build, [])
                    return self.send(200, {'ok': ok, 'log': log})
                if p == '/api/buildbat':
                    ok, log = run_build_bat(body.get('version'))
                    return self.send(200, {'ok': ok, 'log': log})
                if p == '/api/buildtest':
                    ok, log = run_build_bat(body.get('version'))
                    if ok:
                        log += '\n' + launch_rom()
                    return self.send(200, {'ok': ok, 'log': log})
                if p == '/api/launch':
                    return self.send(200, {'ok': True, 'log': launch_rom()})
                if p == '/api/settings':
                    lines = apply_settings(body)
                    return self.send(200, {'ok': not any(l.startswith('WARNING') for l in lines), 'log': '\n'.join(lines),
                                           'settings': load_settings(), 'project': project_status()})
                if p == '/api/words':
                    ok, log = run_cmd(sf.cmd_words, [body['name']] + (['--force'] if body.get('force') else []))
                    return self.send(200, {'ok': ok, 'log': log})
                if p == '/api/relayout':
                    ok, log = run_cmd(sf.cmd_relayout, [body['name']])
                    return self.send(200, {'ok': ok, 'log': log})
                if p == '/api/open':
                    open_path(body['path'])
                    return self.send(200, {'ok': True, 'log': 'opened %s' % body['path']})
                if p == '/api/addsprite':
                    name, msg = add_sprite(body)
                    return self.send(200, {'ok': True, 'name': name, 'log': ('added sprite %s. %s' % (name, msg)).strip()})
                if p == '/api/map/save':
                    f = save_map(body['name'], body['entries'])
                    return self.send(200, {'ok': True, 'log': 'saved %s' % f})
                if p == '/api/map/add':
                    name = add_map(body)
                    return self.send(200, {'ok': True, 'name': name, 'log': 'added map %s' % name})
                if p == '/api/map/base':
                    set_map_base(body['name'], body['base'])
                    return self.send(200, {'ok': True, 'log': 'tile offset saved'})
                if p == '/api/script/save':
                    n = save_script(body['name'], body['edits'])
                    ok, log = run_cmd(cs.main_args, [])
                    return self.send(200, {'ok': True, 'log': 'saved %d string(s) in %s\n%s' % (n, body['name'], log), 'checkOk': ok})
                if p == '/api/script/check':
                    ok, log = run_cmd(cs.main_args, body.get('args', []))
                    return self.send(200, {'ok': ok, 'log': log})
            self.send(404, {'error': 'not found'})
        except SystemExit as e:
            self.send(400, {'error': str(e.code)})
        except Exception as e:
            self.send(400, {'error': '%s' % e})


def main():
    port = 0
    for a in sys.argv[1:]:
        if a.isdigit():
            port = int(a)
    srv = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    url = 'http://127.0.0.1:%d/' % srv.server_address[1]
    print('Jetters editor running at %s  (close this window to stop it)' % url)
    if '--no-browser' not in sys.argv:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
