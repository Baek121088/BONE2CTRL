"""Non-MMD model formats (FBX / OBJ / USD / ABC / DAE / DXF / MA / MB / any Maya translator).

Two halves:
- Pure-Python texture-reference scanning (safe on a worker thread, no Maya calls), so
  `Inspect model` can diagnose textures BEFORE import with the same Resolver as PMX.
- Main-thread Maya import that tags every newly created `file` node with the same
  metadata as PMX imports, so Check scene / Auto repair / Assign file work unchanged.
"""
import ntpath
import os
from pathlib import Path
import re
import zipfile

from .textures import Resolution, Resolver
from ..i18n import T

MMD_EXTENSIONS = ('.pmx', '.pmd', '.x')

# extension -> (plugin to load, Maya file translator type). None type = special handler.
KNOWN = {
    '.fbx': ('fbxmaya', 'FBX'),
    '.dae': ('fbxmaya', 'DAE_FBX'),
    '.dxf': ('fbxmaya', 'DXF_FBX'),
    '.obj': ('objExport', 'OBJ'),
    '.usd': ('mayaUsdPlugin', 'USD Import'),
    '.usda': ('mayaUsdPlugin', 'USD Import'),
    '.usdc': ('mayaUsdPlugin', 'USD Import'),
    '.usdz': ('mayaUsdPlugin', 'USD Import'),
    '.abc': ('AbcImport', None),
    '.ma': (None, 'mayaAscii'),
    '.mb': (None, 'mayaBinary'),
}

FILE_FILTER = ';;'.join([
    'All supported (*.uemodel *.pmx *.pmd *.x *.vrm *.vrma *.glb *.gltf *.fbx *.obj *.usd *.usda *.usdc *.usdz *.abc *.dae *.dxf *.ma *.mb)',
    'MMD (*.pmx *.pmd *.x)',
    'VRM / glTF (*.vrm *.vrma *.glb *.gltf)',
    'Unreal UEModel (*.uemodel)',
    'FBX (*.fbx)',
    'OBJ (*.obj)',
    'USD (*.usd *.usda *.usdc *.usdz)',
    'Alembic (*.abc)',
    'Collada / DXF (*.dae *.dxf)',
    'Maya (*.ma *.mb)',
    'All files (*.*)',
])

IMAGE_EXT = ('png', 'jpg', 'jpeg', 'bmp', 'tga', 'tif', 'tiff', 'dds', 'exr', 'iff',
             'hdr', 'psd', 'tx', 'gif', 'webp', 'ktx', 'ktx2')
_IMAGE_SUFFIXES = tuple('.' + e for e in IMAGE_EXT)
# Find image extensions first, then walk back over printable path bytes. NUL / quotes /
# @ / <> end a path, which isolates paths in binary FBX (length-prefixed strings),
# USDA (@path@) and quoted ASCII formats (FBX ASCII, .ma).
_EXT_RE = re.compile(rb'\.(?:' + '|'.join(IMAGE_EXT).encode() + rb')(?![A-Za-z0-9])', re.IGNORECASE)
_STOP = frozenset(list(range(0x20)) + [0x7f] + list(b'"\'<>|*?@'))
_MAX_PATH = 400
_DRIVE_RE = re.compile(r'[A-Za-z]:[\\/]')
SCAN_LIMIT = 512 * 1024 * 1024
_CHUNK = 8 * 1024 * 1024
_OVERLAP = 1024


def extension(path):
    return os.path.splitext(str(path))[1].lower()


def is_mmd(path):
    return extension(path) in MMD_EXTENSIONS


VRM_EXTENSIONS = ('.vrm', '.vrma', '.glb', '.gltf')


def is_vrm(path):
    return extension(path) in VRM_EXTENSIONS


def _decode(raw):
    for enc in ('utf-8', 'cp932', 'cp949', 'gbk'):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode('latin1')


def _clean_ref(text):
    text = text.strip().strip('\x00').strip()
    drive = list(_DRIVE_RE.finditer(text))
    if drive and drive[0].start() > 0:
        text = text[drive[-1].start():]
    for prefix in ('file:///', 'file://'):
        if text.lower().startswith(prefix):
            text = text[len(prefix):]
    return text.strip()


# --- texture reference scanners (worker-thread safe) --------------------------------
_MTL_KEYS = ('map_kd', 'map_ka', 'map_ks', 'map_ns', 'map_d', 'map_bump', 'bump', 'disp', 'decal',
             'refl', 'norm', 'map_pr', 'map_pm', 'map_ps', 'map_ke', 'map_tr', 'map_disp')
_MTL_OPTS = {'-blendu': 1, '-blendv': 1, '-boost': 1, '-mm': 2, '-o': 3, '-s': 3, '-t': 3,
             '-texres': 1, '-clamp': 1, '-bm': 1, '-imfchan': 1, '-type': 1, '-cc': 1}


def _mtl_filename(tokens):
    i = 0
    while i < len(tokens) and tokens[i].lower() in _MTL_OPTS:
        count = _MTL_OPTS[tokens[i].lower()]
        i += 1
        taken = 0
        while i < len(tokens) and taken < count:
            if count == 3 and taken > 0 and not re.match(r'^[-+]?[\d.]+(e[-+]?\d+)?$', tokens[i], re.I):
                break
            i += 1
            taken += 1
    return ' '.join(tokens[i:]).strip()


def _obj_refs(path):
    folder = Path(path).parent
    libs = []
    with open(path, 'rb') as stream:
        for line in stream:
            if line[:6].lower() == b'mtllib':
                libs.append(_decode(line[6:]).strip())
    refs = []
    for lib in libs:
        mtl = Path(lib) if ntpath.isabs(lib) else folder / lib
        if not mtl.is_file():
            refs.append(('@mtl', lib))
            continue
        with open(mtl, 'rb') as stream:
            for raw in stream:
                parts = _decode(raw).strip().split()
                if len(parts) >= 2 and parts[0].lower() in _MTL_KEYS:
                    name = _mtl_filename(parts[1:])
                    if name:
                        refs.append(('ref', name))
    return refs


def _byte_refs(path):
    found = []
    seen = set()
    size = os.path.getsize(path)
    with open(path, 'rb') as stream:
        tail = b''
        read = 0
        while read < min(size, SCAN_LIMIT):
            chunk = stream.read(_CHUNK)
            if not chunk:
                break
            read += len(chunk)
            data = tail + chunk
            for m in _EXT_RE.finditer(data):
                if m.end() <= len(tail):
                    continue  # already read with full context in the previous chunk
                start = m.start()
                lo = max(0, start - _MAX_PATH)
                j = start
                while j > lo and data[j - 1] not in _STOP:
                    j -= 1
                if j == start:
                    continue
                ref = _clean_ref(_decode(data[j:m.end()]))
                if ref and ref not in seen:
                    seen.add(ref)
                    found.append(('ref', ref))
            tail = data[-_OVERLAP:]
    if size > SCAN_LIMIT:
        found.append(('@truncated', ''))
    return found


def _usdz_refs(path):
    refs = []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if name.lower().endswith(_IMAGE_SUFFIXES):
                refs.append(('@embedded', name))
    return refs


def texture_refs(path):
    ext = extension(path)
    if ext == '.obj':
        return _obj_refs(path)
    if ext == '.usdz':
        return _usdz_refs(path)
    return _byte_refs(path)


def _rank(res):
    return {'exact': 0, 'recovered': 1, 'embedded': 2}.get(res.status, 3)


def inspect_file(path, roots=()):
    """Return (info, [Resolution]) for a non-MMD model without touching Maya."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError('Model file not found: {}'.format(path))
    resolver = Resolver(path, roots)
    by_name = {}
    notes = []
    for kind, ref in texture_refs(path):
        if kind == '@truncated':
            notes.append(T('The file is large: only the first {} MB were scanned for texture references.').format(SCAN_LIMIT // (1024 * 1024)))
            continue
        if kind == '@mtl':
            res = Resolution(ref, 'missing', reason='MTL material library not found next to OBJ')
        elif kind == '@embedded':
            res = Resolution(ref, 'embedded', path=ref, reason='Packed inside USDZ archive')
        else:
            res = resolver.resolve(ref)
        # FBX stores absolute + relative copies of the same texture: keep the best one.
        key = (kind, ntpath.basename(ref.replace('/', '\\')).casefold())
        if key not in by_name or _rank(res) < _rank(by_name[key]):
            by_name[key] = res
    diagnostics = list(by_name.values())
    info = dict(kind='generic', name=p.stem, format=p.suffix.lstrip('.').upper(),
                size_mb=p.stat().st_size / (1024.0 * 1024.0), textures=len(diagnostics), notes=notes)
    return info, diagnostics


# --- Maya import (main thread only) -------------------------------------------------
def _find_translator(ext):
    from maya import cmds
    pattern = '*' + ext
    for name in cmds.translator(q=True, list=True) or []:
        try:
            if not cmds.translator(name, q=True, readSupport=True):
                continue
            flt = (cmds.translator(name, q=True, filter=True) or '').lower()
        except RuntimeError:
            continue
        if pattern in [f.strip() for f in flt.replace(',', ';').split(';')]:
            return name
    return None


def _load_plugin(name):
    from maya import cmds
    if name and not cmds.pluginInfo(name, q=True, loaded=True):
        try:
            cmds.loadPlugin(name, quiet=True)
        except RuntimeError as exc:
            raise RuntimeError(T('Cannot load the Maya plug-in "{}": {}').format(name, exc))


def import_file(path, scale=1.0, roots=(), cache_dir=None, ascii_cache=True, progress=None):
    """Import any Maya-readable model, then run texture recovery on its new file nodes."""
    from maya import cmds
    from . import maya_textures

    notify = progress or (lambda value, text: None)
    path = str(Path(path).resolve())
    ext = extension(path)
    plugin, ftype = KNOWN.get(ext, (None, None))
    notify(5, T('Checking the {} plug-in…').format(ext.upper().lstrip('.')))
    _load_plugin(plugin)
    if ext == '.abc':
        if not hasattr(cmds, 'AbcImport'):
            raise RuntimeError(T('The Alembic import command (AbcImport) was not found.'))
    else:
        if not ftype or ftype not in (cmds.translator(q=True, list=True) or []):
            ftype = _find_translator(ext)  # any installed plugin that reads this extension
        if not ftype:
            raise RuntimeError(T('No Maya translator (plug-in) can read the "{}" format.').format(ext))

    before_top = set(cmds.ls(assemblies=True, long=True) or [])
    before_files = set(cmds.ls(type='file') or [])
    notify(20, T('Importing model…'))
    if ext == '.abc':
        cmds.AbcImport(path, mode='import')
    else:
        cmds.file(path, i=True, type=ftype, ignoreVersion=True, mergeNamespacesOnClash=True,
                  namespace=':', preserveReferences=True)

    new_top = [n for n in cmds.ls(assemblies=True, long=True) or [] if n not in before_top]
    new_top = [n for n in new_top if not cmds.listRelatives(n, shapes=True, type='camera')]
    if abs(scale - 1.0) > 1e-9:
        notify(55, T('Applying scale…'))
        for node in new_top:
            try:
                cmds.scale(scale, scale, scale, node, relative=True, pivot=(0, 0, 0))
            except RuntimeError as exc:
                cmds.warning('MMD Studio: could not scale {} ({})'.format(node, exc))

    notify(65, T('Checking and repairing textures…'))
    resolver = Resolver(path, roots)
    tagged, udim = [], []
    new_files = [n for n in cmds.ls(type='file') or [] if n not in before_files]
    for node in new_files:
        try:
            if cmds.getAttr(node + '.uvTilingMode'):
                udim.append(node)
                continue
        except (RuntimeError, ValueError):
            pass
        original = cmds.getAttr(node + '.fileTextureName') or ''
        maya_textures.prepare_file(node, original, path, resolver=resolver, roots=roots,
                                   cache_dir=cache_dir, ascii_cache=ascii_cache)
        tagged.append(node)
    notify(100, T('Import done'))
    return dict(top_nodes=new_top, file_nodes=tagged, udim_nodes=udim)
