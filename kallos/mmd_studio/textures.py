"""Filesystem-only, conservative recovery; never edits source assets."""
from dataclasses import dataclass, field
import hashlib
import ntpath
import os
from pathlib import Path
import shutil
import tempfile
import unicodedata

from .. import plain_paths
from ..texture_names import english

SUPPORTED = {'.png', '.jpg', '.jpeg', '.bmp', '.tga', '.tif', '.tiff', '.dds', '.exr', '.iff'}

def key(value):
    return unicodedata.normalize('NFC', str(value).replace('\\', '/')).casefold()

def variants(value):
    """Reversible transcoding; every candidate still requires a real file match."""
    values = {value}
    for source in ('latin1', 'cp1252', 'cp932', 'gbk', 'cp949'):
        for target in ('utf8', 'cp932', 'gbk', 'cp949'):
            try:
                candidate = value.encode(source).decode(target)
                if candidate.encode(target).decode(source) == value:
                    values.add(candidate)
            except (UnicodeError, LookupError):
                pass
    return sorted(values)

def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

@dataclass
class Resolution:
    original: str
    status: str
    path: str = ''
    reason: str = ''
    candidates: list = field(default_factory=list)

class Resolver:
    def __init__(self, model_path, roots=()):
        self.model = Path(model_path).resolve()
        self.roots = list(dict.fromkeys([self.model.parent] + [Path(p).resolve() for p in roots]))
        self._files = None
        self.scan_errors = []

    def files(self):
        if self._files is None:
            paths = set()
            for root in self.roots:
                if root.is_dir():
                    for directory, dirs, names in os.walk(root, followlinks=False, onerror=self.scan_errors.append):
                        dirs[:] = sorted(d for d in dirs if not Path(directory, d).is_symlink())
                        for name in names:
                            p = Path(directory, name)
                            if not p.is_symlink():
                                paths.add(p.resolve())
            self._files = sorted(paths, key=str)
        return self._files

    def resolve(self, raw):
        if not raw or '\x00' in raw:
            return Resolution(raw, 'invalid', reason='Empty path or embedded NUL')
        original = raw
        raw = raw.replace('\\', '/')
        direct = Path(raw) if ntpath.isabs(raw) else self.model.parent / raw
        if direct.is_file():
            return self._result(original, direct.resolve(), 'exact')
        candidates = set()
        names = variants(raw)
        for p in self.files():
            for name in names:
                for root in self.roots:
                    try:
                        relative = p.relative_to(root).as_posix()
                    except ValueError:
                        continue
                    stripped_name = name[2:] if name.startswith('./') else name
                    if key(relative) == key(stripped_name) or key(p) == key(name):
                        candidates.add(p)
        if not candidates:
            basenames = {key(ntpath.basename(v)) for v in names}
            candidates = {p for p in self.files() if key(p.name) in basenames}
        if self.scan_errors:
            return Resolution(original, 'scan_incomplete', reason='Search folder could not be fully read; automatic recovery withheld')
        if len(candidates) > 1 and len({p.stat().st_size for p in candidates}) == 1 and len({digest(p) for p in candidates}) == 1:
            candidates = {min(candidates, key=lambda p: (len(p.parts), str(p)))}  # copies of one picture
        if len(candidates) > 1:
            return Resolution(original, 'ambiguous', reason='Multiple filename matches; manual selection required',
                              candidates=sorted(map(str, candidates)))
        if len(candidates) == 1:
            return self._result(original, candidates.pop(), 'recovered')
        return Resolution(original, 'missing', reason='No verified filename match in model/search folders')

    @staticmethod
    def _result(raw, path, status):
        if path.suffix.lower() not in SUPPORTED:
            return Resolution(raw, 'unsupported', str(path), 'Format requires manual conversion; source preserved')
        try:
            with path.open('rb') as stream:
                if not stream.read(1):
                    return Resolution(raw, 'unreadable', str(path), 'Empty texture')
        except OSError as exc:
            return Resolution(raw, 'unreadable', str(path), str(exc))
        return Resolution(raw, status, str(path), 'Existing path' if status == 'exact' else 'Unique filename match')

def cache_texture(source, cache_dir=None, name=None, model=None):
    """Copy with a plain English path: <folder that stays>/<model>/<name>. Verified, never overwrites another picture.

    `name`: original file name, when `source` itself no longer has it.
    """
    source = Path(source)
    root = Path(cache_dir or plain_paths.folder('textures') or Path(tempfile.gettempdir()) / 'bone2ctrl_textures')
    if not str(root.resolve()).isascii():
        raise ValueError('Choose an ASCII-only cache folder, including parent folders')
    if model:
        root = root / english(Path(str(model).replace('\\', '/')).stem, 'Model')
    root.mkdir(parents=True, exist_ok=True)
    sha = digest(source)
    stem = english(ntpath.splitext(ntpath.basename(name or source.name))[0])
    for ending in ('', '_' + sha[:8], '_' + sha):
        destination = root / (stem + ending + source.suffix.lower())
        if not destination.exists():
            break
        if digest(destination) == sha:
            return str(destination)
    else:
        raise OSError('Damaged texture copy: ' + str(destination))
    fd, temp = tempfile.mkstemp(prefix='copy_', dir=root)
    os.close(fd)
    try:
        shutil.copyfile(source, temp)
        if digest(temp) != sha:
            raise OSError('Texture changed during cache copy')
        os.replace(temp, destination)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return str(destination)

def export_copy(source, folder):
    """Copy without overwriting a different same-name export asset."""
    source, folder = Path(source), Path(folder)
    destination = folder / source.name
    sha = digest(source)
    if destination.exists() and digest(destination) != sha:
        destination = folder / (source.stem + '_' + sha + source.suffix)
    if destination.exists():
        if digest(destination) != sha:
            raise OSError('Export texture hash collision')
    else:
        shutil.copyfile(source, destination)
        if digest(destination) != sha:
            raise OSError('Export copy verification failed')
    return str(destination)
