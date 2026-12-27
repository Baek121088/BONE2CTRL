# -*- coding: utf-8 -*-
"""Which textures of the scene have lost their file, and one step that finds them again."""
import glob
import json
import os
import re

from maya import cmds

from .. import plain_paths
from . import maya_textures, texture_finder
from .textures import cache_texture

listener = None  # called when textures were connected or a character came in, for the warning in the window
_TOKEN = re.compile(r"<(udim|uvtile|f|frame\w*|u|v)>|(?<=\.)#+(?=\.)|(?<=u)<u>_v<v>", re.I)


def _expand(path):
    path = os.path.expandvars(path or "").replace("\\", "/")
    if path and not (path.startswith("/") or path[1:2] == ":"):
        path = (cmds.workspace(expandName=path) or path).replace("\\", "/")
    return path


def _there(path):
    if not _TOKEN.search(path):
        return os.path.isfile(path)
    pattern, at = "", 0
    for m in _TOKEN.finditer(path):
        pattern += glob.escape(path[at:m.start()]) + "*"
        at = m.end()
    return bool(glob.glob(pattern + glob.escape(path[at:])))


def _json(node, attr):
    if not cmds.attributeQuery(attr, node=node, exists=True):
        return ""
    try:
        return json.loads(cmds.getAttr(node + "." + attr) or '""') or ""
    except ValueError:
        return ""


def tell():
    if listener is not None:
        listener()


def _used(node):
    """A file node that feeds nothing cannot be missed."""
    for other in cmds.listConnections(node, source=False, destination=True) or []:
        if cmds.nodeType(other) not in ("defaultTextureList", "materialInfo", "nodeGraphEditorInfo", "hyperLayout",
                                        "colorManagementGlobals", "defaultRenderUtilityList"):
            return True
    return False


def missing():
    """[(node, path as stored)] of the textures whose file is not there."""
    out, known = [], {}
    for node in cmds.ls(type="file") or []:
        stored = cmds.getAttr(node + ".fileTextureName") or ""
        if not stored and not _json(node, "mmdModernOriginal"):
            continue  # made without a picture on purpose
        path = _expand(stored)
        if path not in known:
            known[path] = bool(path) and _there(path)
        if not known[path] and _used(node):
            out.append((node, stored))
    return out


def _want(node, stored):
    model, original = _json(node, "mmdModernModel"), _json(node, "mmdModernOriginal")
    total = _json(node, "b2cTextureSum")
    paths = [_expand(stored)] if stored else []
    override = _json(node, "mmdModernOverride")
    if override:
        paths.append(override)
    if original:
        full = original.replace("\\", "/")
        if not (full.startswith("/") or full[1:2] == ":") and model:
            full = os.path.dirname(model.replace("\\", "/")) + "/" + full
        paths.append(full)
    paths = [_TOKEN.sub("1001", p) for p in paths]
    old = re.match(r"([0-9a-f]{64})\.\w+$", os.path.basename(stored))
    if not total and old:  # names of older copies are the checksum of the picture; the size is not known
        for folder in maya_textures.TEMP_FOLDERS:
            other = os.path.join(os.path.dirname(os.path.dirname(_expand(stored))), folder, os.path.basename(stored))
            if os.path.isfile(other):
                total = [old.group(1), os.path.getsize(other)]
                paths.insert(0, other)
    return texture_finder.Want(node, original or (paths[0] if paths else ""), paths, model, tuple(total) if total else None)


def _near():
    """Folders this scene already works with."""
    out = []
    scene = cmds.file(query=True, sceneName=True)
    if scene:
        out.append(os.path.dirname(scene))
    root = cmds.workspace(query=True, rootDirectory=True) or ""
    rule = cmds.workspace(fileRuleEntry="sourceImages") or "sourceimages"
    out.append(rule if os.path.isabs(rule) else os.path.join(root, rule))
    return out


def recover(roots=(), far=True, seconds=60.0, progress=None, nodes=None):
    """Find and connect. {"fixed": [(node, path, how)], "left": [(node, name)], "unsure": {node: [paths]}, "locked": [..]}

    `roots`: folders the user pointed at. `progress(text, share)`: False stops the search.
    """
    lost = [(n, s) for n, s in missing() if nodes is None or n in nodes]
    report = {"fixed": [], "left": [], "unsure": {}, "locked": [], "cancelled": False}
    if not lost:
        return report
    wants = [_want(n, s) for n, s in lost]
    search = texture_finder.Search(wants, list(roots) + _near(), far=far, seconds=seconds)
    found, unsure = search.run(progress)
    report["cancelled"] = search.cancelled
    cmds.undoInfo(openChunk=True, chunkName="BONE2CTRL Recover textures")
    try:
        for (node, stored), want in zip(lost, wants):
            hit = found.get(node)
            plug = node + ".fileTextureName"
            if hit is None:
                report["left"].append((node, want.names[0] if want.names else node))
                if node in unsure:
                    report["unsure"][node] = unsure[node]
                continue
            if cmds.getAttr(plug, lock=True):
                report["locked"].append(node)
                continue
            try:
                path = _use(node, want, hit, stored)
            except (OSError, ValueError, RuntimeError, NotImplementedError) as exc:
                cmds.warning("BONE2CTRL: {} ({})".format(node, exc))
                report["left"].append((node, want.names[0] if want.names else node))
                continue
            report["fixed"].append((node, path, hit.how))
        if report["fixed"]:
            from .. import char_light
            char_light.refresh()
    finally:
        cmds.undoInfo(closeChunk=True)
    for node, path, how in report["fixed"]:
        print("BONE2CTRL texture: {} -> {} ({})".format(node, path, how))
    for node, files in report["unsure"].items():
        print("BONE2CTRL texture: {} could be any of: {}".format(node, ", ".join(files)))
    return report


def _use(node, want, hit, stored):
    path = hit.path
    if hit.member:
        name = texture_finder.english(os.path.splitext(os.path.basename(want.model or hit.path))[0], "Model")
        folder = plain_paths.folder("textures")
        if not folder:
            raise OSError("No folder for textures")
        path = texture_finder.unpack(hit, os.path.join(folder, name))
    source = path.replace("\\", "/")
    if not source.isascii() or source.split("/")[-2].lower() in maya_textures.TEMP_FOLDERS:
        path = cache_texture(source, name=want.names[0] if want.names else None, model=want.model or None)
    path = path.replace("\\", "/")
    token = _TOKEN.search(os.path.basename(stored))
    if token and "1001" in os.path.basename(path):
        path = os.path.dirname(path) + "/" + os.path.basename(path).replace("1001", token.group(0))
    plug, space = node + ".fileTextureName", cmds.getAttr(node + ".colorSpace")
    cmds.setAttr(plug, path, type="string")
    if cmds.getAttr(node + ".colorSpace") != space:
        cmds.setAttr(node + ".colorSpace", space, type="string")
    if want.model and not cmds.referenceQuery(node, isNodeReferenced=True) \
            and cmds.attributeQuery("mmdModernOriginal", node=node, exists=True):
        maya_textures.metadata(node, "mmdModernOverride", json.dumps(source, ensure_ascii=True))
        maya_textures.metadata(node, "mmdModernStatus", "recovered")
        maya_textures.metadata(node, "mmdModernReason", "Found: " + hit.how)
        maya_textures.remember(node, source)
    return path
