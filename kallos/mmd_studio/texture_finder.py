# -*- coding: utf-8 -*-
"""Find texture files that were moved, renamed, translated, converted or left in a .zip. Files only, no Maya.

A name alone is weak evidence: every character has a Face.png. So a file far from the model is taken only when its folder
also has the other missing textures, or the same model, or when the name (or the checksum kept at import) cannot be
anything else. Without that a texture stays missing: a wrong picture is worse than none.
"""
import collections
import difflib
import hashlib
import os
import re
import string
import time
import unicodedata
import urllib.parse
import zipfile

from ..texture_names import _words, english, words_of
from .engine.naming import to_maya_identifier

IMAGES = (".png", ".jpg", ".jpeg", ".tga", ".bmp", ".dds", ".tif", ".tiff", ".exr", ".iff", ".hdr", ".tx", ".psd", ".webp",
          ".sph", ".spa")
MODELS = (".pmx", ".pmd", ".x", ".vrm", ".uemodel", ".fbx", ".glb", ".gltf", ".obj")
SKIP = {"windows", "program files", "program files (x86)", "programdata", "appdata", "$recycle.bin", "node_modules", ".git",
        "system volume information", "site-packages", "__pycache__", ".mayaswatches", "deriveddatacache", "intermediate",
        "winsxs", "msocache", "recovery", "perflogs", "steamapps", ".cache", ".vs"}
# Words that say nothing about whose texture it is.
COMMON = {"face", "hair", "body", "skin", "eye", "eyes", "clothes", "cloth", "skirt", "weapon", "texture", "tex", "color", "base",
          "normal", "diffuse", "albedo", "alpha", "shadow", "head", "hand", "arm", "leg", "foot", "shoes", "hat", "metal",
          "toon", "sphere", "spa", "sph", "image", "material", "default", "map", "mask", "roughness", "specular", "dress",
          "expression", "blush", "mouth", "teeth", "tongue", "down", "up", "ribbon", "model", "new", "old", "other", "all", "bangs", "light", "gem", "iris"}
EXTRA = re.compile(r"(?i)[ _.-]*(noalpha|no_alpha|opaque|copy|new|fix(ed)?|edit(ed)?|upscaled?|low|high|lod\d?|[1248]k|512|"
                   r"1024|2048|4096|resized?|converted|final|backup|bak|old)$")
COPY = re.compile(r"(?i)(\s*\(\d+\)|\s*- ?copy(\s*\(\d+\))?|\s*[-_ ]?(コピー|副本|복사본)(\s*\(\d+\))?)+$")

Found = collections.namedtuple("Found", "path how level member")  # member: name inside a .zip, else ""


class Want(object):
    """One missing texture. `paths`: where it was, best first. `total`: checksum and size kept at import, or None."""

    def __init__(self, key, name, paths=(), model="", total=None):
        self.key, self.model, self.total = key, (model or "").replace("\\", "/"), total
        self.name = (name or (paths[0] if paths else "")).replace("\\", "/")
        self.paths = [p.replace("\\", "/") for p in paths if p]
        names = [self.name] + [n for p in self.paths for n in [p] if not re.search(r"/[0-9a-f]{64}\.\w+$", n)]
        self.names = list(dict.fromkeys(n.split("/")[-1] for n in names if n.split("/")[-1]))
        self.group = self.model.lower() or (os.path.dirname(self.paths[0]).lower() if self.paths else "")


def fold(text):
    return unicodedata.normalize("NFC", text).casefold()


def loose(stem):
    stem = COPY.sub("", unicodedata.normalize("NFKC", stem))
    return re.sub(r"[\s_.-]+", "_", stem).strip("_").casefold() or fold(stem)


def _broken(stem):
    """Names as wrong code pages show them, and back. Only real round trips."""
    out = set()
    for a in ("cp437", "latin1", "cp1252", "cp932", "gbk", "cp949"):
        for b in ("utf8", "cp932", "gbk", "cp949", "big5"):
            try:
                other = stem.encode(a).decode(b)
                if other != stem and other.encode(b) == stem.encode(a):
                    out.add(other)
            except (UnicodeError, LookupError):
                pass
    return out


def _unescaped(stem):
    text = re.sub(r"#U([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), stem)
    try:
        text = urllib.parse.unquote(text, errors="strict")
    except UnicodeDecodeError:
        pass
    return text


def _readings(stem):
    """Names somebody could have typed for it: kao or lian for the character of "face"."""
    if stem.isascii():
        return set()
    out = {loose(to_maya_identifier(stem, "?"))}
    from .. import han_table
    out.add(loose("".join(han_table.reading(c) or c for c in han_table.simplified(stem))))
    return {o for o in out if o.isascii() and "?" not in o and len(o) > 1}


def _english_key(stem):
    return re.sub(r"[_\W]+", "", english(stem, "?")).lower() if not stem.isascii() else re.sub(r"[_\W]+", "", stem).lower()


def _skeleton(stem):
    """The name after a program put "_" or "?" for every letter it did not know."""
    return re.sub(r"[^\x00-\x7f]", "_", stem).replace("?", "_").lower()


def _pieces(stem):
    return re.findall(r"[a-z]+|\d+|[^\x00-\x7f]+", re.sub(r"([a-z])([A-Z])", r"\1_\2", stem).lower())


def _typo(a, b):
    """One long word written a little differently, everything else the same."""
    a, b = _pieces(a), _pieces(b)
    if len(a) != len(b):
        return False
    odd = [(x, y) for x, y in zip(a, b) if x != y]
    return len(odd) == 1 and min(map(len, odd[0])) >= 5 and not odd[0][0].isdigit() \
        and difflib.SequenceMatcher(None, *odd[0]).ratio() >= 0.83 and odd[0][0][-1] == odd[0][1][-1]


class Index(object):
    """Picture files by the ways their names can be written."""

    def __init__(self):
        self.seen, self.files, self.count = set(), {}, 0
        self.by = collections.defaultdict(lambda: collections.defaultdict(list))
        self.sizes, self.models, self.zips = collections.defaultdict(list), collections.defaultdict(list), []

    def add(self, folder, name, size, member=""):
        path = member and (folder, member) or folder + "/" + name
        if path in self.files:
            return
        self.files[path] = size
        self.count += 1
        stem, ext = os.path.splitext(name)
        by = self.by
        by["name"][fold(name)].append(path)
        by["stem"][loose(stem)].append(path)
        if stem.isascii():
            by["english"][_english_key(stem)].append(path)
            if "_" in stem:
                by["skeleton"][stem.lower()].append(path)
            if "#U" in stem or "%" in stem:
                by["stem"][loose(_unescaped(stem))].append(path)
        else:
            by["english"][_english_key(stem)].append(path)
            for word in _readings(stem):
                by["reading"][word].append(path)
            for word in _broken(stem):
                by["broken"][loose(word)].append(path)
        core = EXTRA.sub("", stem)
        if core != stem and len(core) > 1:
            by["core"][loose(core)].append(path)
        self.sizes[size].append(path)

    def candidates(self, want, typos=False):
        """{path: (level, how)}"""
        out = {}

        def take(paths, level, how):
            for p in paths:
                if p not in out or out[p][0] < level:
                    out[p] = (level, how)
        by = self.by
        for name in want.names:
            stem, ext = os.path.splitext(name)
            take(by["name"].get(fold(name), ()), 100, "same name")
            for p in by["stem"].get(loose(stem), ()):
                same = _ext(p) == ext.lower()
                take([p], 95 if same else 90, "same name" if same else "other file type")
            take(by["broken"].get(loose(stem), ()), 93, "broken letters")
            for word in _broken(stem):
                take(by["stem"].get(loose(word), ()), 93, "broken letters")
            key = _english_key(stem)
            if len(key) > 1:
                take(by["english"].get(key, ()), 85, "translated name")
            take(by["reading"].get(loose(stem), ()), 80, "translated name")
            for word in _readings(stem):
                take(by["stem"].get(word, ()), 80, "translated name")
            if not stem.isascii():
                take(by["skeleton"].get(_skeleton(stem), ()), 70, "lost letters")
            core = EXTRA.sub("", stem)
            if len(core) > 1:
                take(by["core"].get(loose(core), ()), 65, "other version")
                if core != stem:
                    take(by["stem"].get(loose(core), ()), 65, "other version")
        if want.total:
            for p in self.sizes.get(want.total[1], ()):
                if isinstance(p, str) and _digest(p) == want.total[0]:
                    take([p], 200, "same picture")
        if typos and not out:
            for name in want.names:
                stem = os.path.splitext(name)[0]
                for other, paths in by["stem"].items():
                    if abs(len(other) - len(stem)) < 3 and _typo(stem, other):
                        take(paths, 60, "similar name")
        return out


_sums = {}


def _digest(path):
    try:
        info = os.stat(path)
        key = (path, info.st_size, info.st_mtime)
        if key not in _sums:
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for part in iter(lambda: f.read(1 << 20), b""):
                    h.update(part)
            _sums[key] = h.hexdigest()
        return _sums[key]
    except OSError:
        return ""


def _file(path):
    return path if isinstance(path, str) else path[0] + "/" + path[1]


def _ext(path):
    return os.path.splitext(_file(path))[1].lower()


def _folder(path):
    return os.path.dirname(_file(path))


def _own_words(want):
    """Words that name the character: from the model file, its folder and the old folders."""
    out = set()
    for path in [want.model] + want.paths:
        for part in path.split("/")[-4:-1] + [os.path.splitext(path.split("/")[-1])[0]] if path == want.model and path \
                else path.split("/")[-4:-1]:
            for word in re.split(r"[\W_]+", part):
                word = fold(word)
                if len(word) > (1 if not word.isascii() else 3) and word not in COMMON and word not in PLACES \
                        and not word.isdigit():
                    out.add(word)
    return out


PLACES = {"users", "downloads", "desktop", "documents", "textures", "models", "animation", "characters", "character", "sourceimages",
          "scenes", "projects", "maya", "assets", "game", "games", "download", "temp", "local", "backup", "materials",
          fold(os.path.basename(os.path.expanduser("~")))}


def distinctive(name):
    """T_HuginDefault_Body01_A_D says whose it is, Face_01 does not."""
    stem = os.path.splitext(name)[0]
    special = [w for part, _known in words_of(stem) for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", part)
               if len(w) > 3 and w.lower() not in COMMON]
    return len(stem) >= 14 and len(special) >= 1 and len(_pieces(stem)) >= 3


def _special(name):
    """A word that is not simply a part of any character: "Chibi" in ChibiBody, nothing in Face_01, mc1 or tex2."""
    stem = os.path.splitext(name)[0]
    return any(len(w) > 3 and w.lower() not in COMMON and w not in _WORD_LIST
               for part, _known in words_of(stem) for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])", part))


_WORD_LIST = {w for v in set(_words().values()) for w in [v] + re.findall(r"[A-Z][a-z]+", v)}


def _tail(a, b):
    """How many folders and names agree from the end of both paths."""
    n = 0
    for x, y in zip(reversed(fold(a).split("/")), reversed(fold(b).split("/"))):
        if x != y:
            break
        n += 1
    return n


def solve(wants, index, near=(), typos=False):
    """({key: Found}, {key: [paths that could be it]})"""
    near = [fold(n.rstrip("/")) + "/" for n in near]
    found, unsure = {}, {}
    groups = collections.defaultdict(list)
    for want in wants:
        groups[want.group].append(want)
    for group in groups.values():
        options = {w.key: index.candidates(w, typos) for w in group}
        cover, special = collections.defaultdict(set), collections.defaultdict(set)
        for w in group:
            for path, (level, _how) in options[w.key].items():
                if level >= 80:
                    folder = _folder(path)
                    cover[folder].add(w.names[0] if w.names else w.key)
                    cover[os.path.dirname(folder)].add(w.names[0] if w.names else w.key)
                    if _special(w.names[0] if w.names else ""):
                        special[folder].add(w.names[0])
                        special[os.path.dirname(folder)].add(w.names[0])
        names = {w.names[0] if w.names else w.key for w in group}
        ranked = []
        for w in group:
            model = fold(w.model.split("/")[-1])
            homes = {fold(d) for d in index.models.get(model, ())} if model else set()
            own = _own_words(w)
            rows = []
            for path, (level, how) in options[w.key].items():
                name = fold(_file(path))
                folder = _folder(path)
                share = max(len(cover[folder]), len(cover[os.path.dirname(folder)]))
                close = any(name.startswith(n) for n in near)
                home = any(fold(folder + "/").startswith(h + "/") for h in homes)
                named = bool(own & {fold(x) for x in re.split(r"[\W_]+", folder)})
                # The same face, hair, body ... exist for hundreds of characters: only names of its own count.
                own_names = max(len(special[folder]), len(special[os.path.dirname(folder)]))
                whole = share >= 3 and share >= len(names) * 0.9 and own_names >= 2
                clear = level >= 90 and distinctive(_file(path).split("/")[-1])
                if not (level == 200 or close or home or whole or clear or (named and level >= 80)):
                    continue
                if level < 80 and not (close or home) and not (whole and share >= 5):
                    continue
                tail = max([_tail(p, _file(path)) for p in w.paths + [w.name]] or [0])
                rows.append(((level, home, tail, share, close, named, isinstance(path, str)), path, how))
            if not rows:
                continue
            rows.sort(key=lambda r: r[0], reverse=True)
            ties = [r for r in rows if r[0][:6] == rows[0][0][:6]]
            if len(ties) > 1:
                files = [r for r in ties if isinstance(r[1], str)]
                if len(files) > 1 and len({index.files[r[1]] for r in files}) == 1 \
                        and len({_digest(r[1]) for r in files}) == 1:
                    ties = files[:1]
            if len(ties) > 1:
                unsure[w.key] = [_file(r[1]) for r in ties[:8]]
                continue
            ranked.append((rows[0][0], w, ties[0][1], ties[0][2]))
        taken = {}
        for rank, w, path, how in sorted(ranked, key=lambda r: r[0], reverse=True):
            name = fold(w.names[0]) if w.names else w.key
            if rank[0] < 80 and taken.get(path, name) != name:
                continue  # another texture fits this file better
            taken.setdefault(path, name)
            found[w.key] = Found(path if isinstance(path, str) else path[0], how, rank[0],
                                 "" if isinstance(path, str) else path[1])
    return found, unsure


def _zip_name(info):
    """Names in a .zip made in Japan or China are not marked with their code page."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        raw = info.filename.encode("cp437")
    except UnicodeError:
        return info.filename
    for code in ("utf8", "cp932", "gbk", "cp949"):
        try:
            return raw.decode(code)
        except UnicodeError:
            pass
    return info.filename


class Search(object):
    """search = Search(wants, near); search.run(progress) -> (found, unsure). `progress(text, share)`: False stops."""

    def __init__(self, wants, near=(), far=True, seconds=60.0, places=None):
        self.wants, self.far, self.seconds, self.places = list(wants), far, seconds, places
        self.near = [n for n in dict.fromkeys(_clean(n) for n in near) if n]
        self.index = Index()
        self.cancelled = False
        self._visited = set()

    def run(self, progress=None):
        self._say, self._end = progress or (lambda text, share: True), time.time() + self.seconds
        roots = list(self.near)
        for want in self.wants:
            for path in [want.model] + want.paths:
                if path and ":" in path[:3] or path.startswith("/"):
                    roots.append(_clean(os.path.dirname(path)))
        roots = [r for r in dict.fromkeys(roots) if r and os.path.isdir(r)]
        for r in roots:
            self._walk(r, 40000)
        close = list(roots)
        for r in roots:  # the folders around them: a model next to its textures, a copy of the character
            up = os.path.dirname(r)
            if len(up) > 3 and not _broad(up):
                self._walk(up, 15000)
        found, unsure = solve(self.wants, self.index, close, typos=True)
        if self.far and self._open(found):
            for place in self.places if self.places is not None else self._far_places():
                if self.cancelled or time.time() > self._end:
                    break
                self._walk(place, 400000)
                found, unsure = solve(self.wants, self.index, close)
                if not self._open(found):
                    break
            if not self._open(found):
                pass
            else:
                found, unsure = solve(self.wants, self.index, close, typos=True)
        if self._open(found) and self.index.zips and not self.cancelled:
            self._zips(close)
            found, unsure = solve(self.wants, self.index, close, typos=True)
        return found, {k: v for k, v in unsure.items() if k not in found}

    def _open(self, found):
        return any(w.key not in found or found[w.key].level < 80 for w in self.wants)

    def _far_places(self):
        out = []
        for want in self.wants:  # up from where it was: most folders are moved a few steps
            for path in [want.model] + want.paths:
                up = os.path.dirname(path)
                while len(up) > 3:
                    up = os.path.dirname(up)
                    if len(up) > 3 and os.path.isdir(up) and not _broad(up):
                        out.append(up)
        home = os.path.expanduser("~").replace("\\", "/")
        out += [home + "/" + d for d in ("Downloads", "Desktop", "Documents")]
        if os.name == "nt":
            import ctypes
            drives = ctypes.windll.kernel32.GetLogicalDrives()
            for i, letter in enumerate(string.ascii_uppercase):
                if drives >> i & 1 and ctypes.windll.kernel32.GetDriveTypeW(letter + ":\\") == 3:  # a fixed disk
                    out.append(letter + ":/")
            system = (os.environ.get("SystemDrive") or "C:") + "/"
            out.sort(key=lambda p: p.lower() == system.lower())  # the system drive last, stable otherwise
        else:
            out.append(home)
        return [p for p in dict.fromkeys(out) if os.path.isdir(p)]

    def _walk(self, root, most):
        queue, start, step = collections.deque([root]), self.index.count, 0
        while queue:
            folder = queue.popleft()
            key = folder.lower()
            if key in self._visited:
                continue
            step += 1
            if step % 40 == 0:
                if not self._say(folder, min(1.0, 1 - max(0.0, self._end - time.time()) / self.seconds)):
                    self.cancelled = True
                if self.cancelled or time.time() > self._end or self.index.count - start > most:
                    return
            self._visited.add(key)
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            for e in entries:
                try:
                    if e.is_dir(follow_symlinks=False):
                        if e.name.lower() not in SKIP and not e.name.startswith("$"):
                            queue.append(folder.rstrip("/") + "/" + e.name)
                        continue
                    ext = os.path.splitext(e.name)[1].lower()
                    if ext in IMAGES:
                        size = e.stat().st_size
                        if size:
                            self.index.add(folder.rstrip("/"), e.name, size)
                    elif ext in MODELS:
                        self.index.models[fold(e.name)].append(folder.rstrip("/"))
                    elif ext == ".zip":
                        self.index.zips.append(folder.rstrip("/") + "/" + e.name)
                except OSError:
                    pass

    def _zips(self, close):
        words = set().union(*[_own_words(w) for w in self.wants]) if self.wants else set()
        near = [fold(c) + "/" for c in close]

        def rank(path):
            return (not any(fold(path).startswith(n) for n in near),
                    not words & {fold(x) for x in re.split(r"[\W_]+", path)})
        for path in sorted(set(self.index.zips), key=rank)[:200]:
            if rank(path) == (True, True) or time.time() > self._end + 10:
                break
            if not self._say(path, 1.0):
                self.cancelled = True
                break
            try:
                with zipfile.ZipFile(path) as z:
                    for info in z.infolist():
                        name = _zip_name(info).replace("\\", "/")
                        if name.lower().endswith(IMAGES) and 0 < info.file_size < 1 << 29:
                            self.index.add(path, name.split("/")[-1], info.file_size, name)
                        elif name.lower().endswith(MODELS):
                            self.index.models[fold(name.split("/")[-1])].append(os.path.dirname(path + "/" + name))
            except (OSError, zipfile.BadZipFile, ValueError, RuntimeError, NotImplementedError):
                pass


def unpack(found, folder):
    """Take one texture out of its .zip. Returns the path of the new file."""
    with zipfile.ZipFile(found.path) as z:
        for info in z.infolist():
            if _zip_name(info).replace("\\", "/") == found.member:
                stem, ext = os.path.splitext(found.member.split("/")[-1])
                data = z.read(info)
                target = os.path.join(folder, english(stem) + ext.lower())
                if os.path.isfile(target) and _digest(target) != hashlib.sha256(data).hexdigest():
                    target = os.path.join(folder, english(stem) + "_" + hashlib.sha256(data).hexdigest()[:8] + ext.lower())
                if not os.path.isfile(target):
                    os.makedirs(folder, exist_ok=True)
                    with open(target, "wb") as f:
                        f.write(data)
                return target
    raise OSError(found.member)


def _clean(folder):
    return (folder or "").replace("\\", "/").rstrip("/")


def _broad(folder):
    """Folders with everything in them: searched last, not as "next to the model"."""
    home = os.path.expanduser("~").replace("\\", "/").lower()
    return len(folder) < 4 or folder.lower() in (home, os.path.dirname(home)) \
        or os.path.basename(folder).lower() in ("downloads", "documents", "desktop", "temp")
