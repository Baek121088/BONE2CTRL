# -*- coding: utf-8 -*-
"""Display layers: body controls, FK controls, face controls, bones and meshes of each character.

Only the top node of a control group or skeleton becomes a member. A layer drives the drawOverride of
its members, so adding every curve would take their own colors away.
"""

import functools
import re

from maya import cmds

from . import character
from .math_utils import get_str_attr, is_referenced, leaf_name, nodes_with_attr, undoable, unique_name

KIND, OWNER = "rtLayerKind", "rtLayerOwner"
SUFFIX = {"body": "Body_CTRL", "fk": "FK_CTRL", "face": "Facial_CTRL", "bones": "Bones", "mesh": "Mesh"}
CONTROLS = ("body", "fk", "face")
_OLD_FACE = "rtManagedFacialControls"  # the one shared layer of earlier versions
_BODY_GROUP = re.compile(r"(_RIG_grp|FreeStretch_grp|BallRoll|_roll_grp)", re.IGNORECASE)
_DEPTH = 0


def _long(nodes):
    return cmds.ls(nodes, long=True) or [] if nodes else []


def _under(node, tops):
    return any(node == t or node.startswith(t + "|") for t in tops)


# -- what belongs where --------------------------------------------------------------------
def _linked_joints(node):
    """Bones that `node` and everything below it drives or follows."""
    below = [node] + (cmds.listRelatives(node, allDescendents=True, fullPath=True) or [])
    ties = cmds.listConnections(below, type="constraint") or []
    return set(_long(cmds.listConnections(below + ties, type="joint") or []))


def _control_top(ctrl):
    """(kind, member) of a control outside of the quick rig and the face groups."""
    parts = ctrl.split("|")
    for i in range(2, len(parts) + 1):
        if _BODY_GROUP.search(leaf_name(parts[i - 1])):
            return "body", "|".join(parts[:i])
    top = ctrl
    while top.count("|") > 1:
        up = top.rsplit("|", 1)[0]
        if re.search(r"_grp\d*$", leaf_name(up), re.IGNORECASE) or cmds.nodeType(up) == "joint":
            break
        top = up
    return "fk", top


def _collect(meshes=True):
    """{kind: [top nodes]} of the active character (see character.scope)."""
    from . import facial_rig, organizer

    mine = set(character.scan_joints())
    others = facial_rig._other_joints()
    out = {k: [] for k in SUFFIX}
    out["face"] = [r for r in facial_rig._face_roots() if facial_rig._is_my_root(r)]
    out["body"] = character.rigs_of(mine)
    done = facial_rig._face_roots() + character._rig_groups()
    checked = {}
    for ctrl in organizer.list_all_controllers():
        if _under(ctrl, done):
            continue
        kind, top = _control_top(ctrl)
        if top not in checked:
            checked[top] = bool(_linked_joints(top) & mine)
        if checked[top] and top not in out[kind]:
            out[kind].append(top)
    out["bones"] = [j for j in mine if not any(a in mine for a in _parents(j))]
    controls = done + out["body"] + out["fk"]
    for shape in (cmds.ls(type="mesh", long=True, noIntermediate=True) or []) if meshes else []:
        node = shape.rsplit("|", 1)[0]
        if node not in out["mesh"] and not _under(node, controls) and facial_rig._wearer(node, mine, others):
            out["mesh"].append(node)
    return out


def _parents(node):
    parts = node.split("|")
    return ["|".join(parts[:i]) for i in range(2, len(parts))]


# -- layers -----------------------------------------------------------------------------------
def _ours():
    return [n for n in cmds.ls(type="displayLayer") or [] if not is_referenced(n) and (
        cmds.attributeQuery(KIND, node=n, exists=True) or cmds.attributeQuery(_OLD_FACE, node=n, exists=True))]


def _members(layer):
    return cmds.editDisplayLayerMembers(layer, q=True, fullNames=True) or []


def _find(kind):
    mine = set(character.scan_joints())
    for n in _ours():
        if get_str_attr(n, KIND) == kind:
            owner = _long(cmds.listConnections(n + "." + OWNER, source=True, destination=False) or [])
            if owner and owner[0] in mine:
                return n
    return None


def _make(kind, root):
    name = re.sub(r"\W+", "_", character.label(character.scan_joints()).split(":")[-1]).strip("_")
    if not re.match(r"[A-Za-z_]", name) or not name.isascii():
        name = "Character"
    layer = cmds.createDisplayLayer(name=unique_name("{}_{}".format(name, SUFFIX[kind])), empty=True, makeCurrent=False)
    cmds.addAttr(layer, longName=KIND, dataType="string")
    cmds.setAttr(layer + "." + KIND, kind, type="string")
    cmds.addAttr(layer, longName=OWNER, attributeType="message")
    cmds.connectAttr(root + ".message", layer + "." + OWNER)
    return layer


def _put(kind, nodes):
    """Nodes that the user has put into a layer of their own stay there."""
    ours, layer, free = _ours(), _find(kind), []
    for n in nodes:
        now = cmds.listConnections(n + ".drawOverride", source=True, destination=False, type="displayLayer") or []
        if now and now[0] != "defaultLayer" and (now[0] not in ours or now[0] == layer):
            continue
        if not is_referenced(n):
            free.append(n)
    if free:
        if not layer:
            joints = character.scan_joints()
            layer = _make(kind, min(joints, key=lambda j: (j.count("|"), j)))
        cmds.editDisplayLayerMembers(layer, *free, noRecurse=True)
    return layer


def _drop(layer):
    """Hand the members back to the default layer, visible and selectable, then delete the layer."""
    for a, v in (("visibility", 1), ("displayType", 0)):
        try:
            cmds.setAttr("{}.{}".format(layer, a), v)
        except RuntimeError:
            pass
    nodes = _members(layer)
    if nodes:
        cmds.editDisplayLayerMembers("defaultLayer", *nodes, noRecurse=True)
    cmds.delete(layer)


def _sort_active():
    found = _collect()
    if any(found[k] for k in CONTROLS):
        return {k: layer for k in SUFFIX for layer in [_put(k, found[k])] if layer}
    return {}


def tidy():
    """Delete our empty layers, and those for bones and meshes once the character has no controls."""
    for n in _ours():
        if not _members(n):
            cmds.delete(n)
    left = {}
    for n in _ours():
        if cmds.attributeQuery(OWNER, node=n, exists=True):
            owner = (cmds.listConnections(n + "." + OWNER, source=True, destination=False) or [None])[0]
            left.setdefault(owner, []).append(n)
    for owner, found in left.items():
        if owner is None or not any(get_str_attr(n, KIND) in CONTROLS for n in found):
            for n in found:
                _drop(n)


@undoable
def organize():
    """Sort the meant character into layers, or every one when none is. Returns the layers."""
    people = character.find()
    mine = character.meant(people)
    out = []
    for p in [mine] if mine else people:
        with character.unlimited(), character.scope(p):
            out += _sort_active().values()
    tidy()
    return out


@undoable
def remove_all():
    """Delete the layers of this tool. Nothing in them is deleted or stays hidden."""
    found = _ours()
    for n in found:
        _drop(n)
    return len(found)


def sort_after(fn):
    """Put what a builder made into the layers of its character."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        global _DEPTH
        near = cmds.ls(selection=True, long=True, type="joint") or []
        _DEPTH += 1
        try:
            result = fn(*args, **kwargs)
        finally:
            _DEPTH -= 1
        if _DEPTH == 0:
            keep = cmds.ls(selection=True, long=True) or []
            try:
                given = [a.get("top_root") if isinstance(a, dict) else a for a in list(args) + list(kwargs.values())]
                given += [a for row in given if isinstance(row, (list, tuple)) for a in row[:1]]
                _sort_for([a for a in given if isinstance(a, str)] + near)
            except Exception as exc:
                cmds.warning("Layers: {}".format(exc))
            cmds.select([n for n in keep if cmds.objExists(n)], replace=True)
        return result
    return wrapper


def _sort_for(hints):
    if character.active():
        _sort_active()
    else:
        people = character.find()
        named = {j for h in hints if h and cmds.objExists(h) for j in cmds.ls(h, long=True, type="joint") or []}
        meant = [p for p in people if named & set(p)] or [character.meant(people)]
        meant = people if meant == [None] else meant
        for p in meant:
            with character.scope(p):
                _sort_active()
    tidy()


def toggle_face():
    """Show or hide the face controls of the selected character, else of all. None without a face layer."""
    mine = character.meant()
    found = []
    if mine:
        with character.unlimited(), character.scope(mine):
            found = [n for n in [_find("face")] if n]
    found = found or [n for n in _ours() if get_str_attr(n, KIND) == "face"
                      or cmds.attributeQuery(_OLD_FACE, node=n, exists=True)]
    if not found:
        return None
    show = not any(cmds.getAttr(n + ".visibility") for n in found)
    for n in found:
        cmds.setAttr(n + ".visibility", show)
    return show
