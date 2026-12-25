"""Small Maya helpers shared by the builders."""

import dataclasses
import json
import re

import maya.api.OpenMaya as om
import maya.cmds as cmds


def path_of(mobj):
    return om.MDagPath.getAPathTo(mobj).fullPathName()


def node_mobject(name):
    sel = om.MSelectionList()
    sel.add(name)
    return sel.getDependNode(0)


def dag_path(name):
    sel = om.MSelectionList()
    sel.add(name)
    return sel.getDagPath(0)


def _json_default(o):
    if dataclasses.is_dataclass(o):
        return dataclasses.asdict(o)
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)


def to_json(obj, indent=None):
    # ASCII-only: Maya writes scene files in the OS locale encoding, so raw
    # Japanese/emoji names would be lost on save. \uXXXX escapes are lossless.
    return json.dumps(obj, ensure_ascii=True, default=_json_default, indent=indent)


def set_string(node, attr, value):
    """Every vrm_* string attribute holds JSON (read back with json.loads)."""
    if not cmds.attributeQuery(attr, node=node, exists=True):
        cmds.addAttr(node, longName=attr, dataType="string")
    cmds.setAttr("%s.%s" % (node, attr), to_json(value), type="string")


def get_json(node, attr):
    return json.loads(cmds.getAttr("%s.%s" % (node, attr)))


def set_int(node, attr, value):
    if not cmds.attributeQuery(attr, node=node, exists=True):
        cmds.addAttr(node, longName=attr, attributeType="long")
    cmds.setAttr("%s.%s" % (node, attr), int(value))


_RESERVED = {"envelope", "weight", "input", "output", "message", "caching", "frozen", "nodeState", "w"}


def safe_attr_names(names, prefix="t_"):
    """Maya-legal, unique attribute names for a list of display names."""
    used = set()
    out = []
    for i, name in enumerate(names):
        s = re.sub(r"[^0-9A-Za-z_]+", "_", name or "").strip("_")
        if not s:
            s = "%s%d" % (prefix, i)
        if s[0].isdigit() or s in _RESERVED:
            s = prefix + s
        base, k = s, 1
        while s in used:
            s = "%s_%d" % (base, k)
            k += 1
        used.add(s)
        out.append(s)
    return out


def face_ranges(shape, faces):
    """['shape.f[0:9]', 'shape.f[12]', ...] for a sorted list of face ids."""
    out = []
    if not faces:
        return out
    start = prev = faces[0]
    for f in faces[1:]:
        if f == prev + 1:
            prev = f
            continue
        out.append("%s.f[%d:%d]" % (shape, start, prev) if prev > start else "%s.f[%d]" % (shape, start))
        start = prev = f
    out.append("%s.f[%d:%d]" % (shape, start, prev) if prev > start else "%s.f[%d]" % (shape, start))
    return out
