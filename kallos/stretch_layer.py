# -*- coding: utf-8 -*-
"""Free stretch: squash & stretch on every part of a rigged character, as Rigify does it.

One rule for all parts: a bone turns toward the next point of its chain, becomes as long as the
distance and thinner by the same amount (width = length ^ -0.5). The points are small controls
that can be pulled, plus the ordinary controls (chest, head, fingers ...), which may be moved now.

How it sits on a rig
* The stretch lives only in the bones' offsetParentMatrix. Keys, constraints, skin weights and
  the list of bones stay as they are, and removing the layer puts every input back.
* `base` is where the ordinary rig wants a bone. It is computed from the bone's own inputs, so the
  stretch never feeds back into it. The constraints that drive a stretched bone work in the base
  space of its parent, otherwise they would cancel the stretch.
* Rig parts that follow a stretched bone (the neck control follows the chest ...) read a rigid
  "socket" instead of the bone: no shear reaches a control, and nothing depends on itself.

Everything is made of native nodes (Maya 2022+). The record of what was changed is kept on a
`network` node, so it survives a rig group that is deleted by hand.
"""

import contextlib
import json
import math

import maya.api.OpenMaya as om
from maya import cmds

from . import character
from .i18n import T
from .layers import sort_after
from .math_utils import (
    node_kind,
    get_str_attr,
    is_curve_control,
    nodes_with_attr,
    parent_of,
    resolve_path,
    resolve_path_list,
    set_curve_width,
    set_outliner_color,
    short_name,
    undoable,
    unique_name,
    world_pos,
)

STORE = "rtStretchLayer"
POINT = "rtStretchPoint"
_AXES = "XYZ"
_I = om.MMatrix()
_MIN_RATIO = 0.05        # a bone never gets shorter than this share of its rest length
_HANGING = 1.25          # a side chain longer than this share of its bone is cloth or a prop
_COLORS = {"L": (1.0, 0.42, 0.62), "R": (0.40, 0.72, 1.0), "C": (0.62, 1.0, 0.42)}
KINDS = ("spine", "neck", "shoulder", "arm", "leg", "finger", "chain")


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _long(node):
    hit = cmds.ls(node, long=True) or []
    return hit[0] if hit else None


def _mat(plug):
    return om.MMatrix(cmds.getAttr(plug))


def _shift(x, y, z):
    m = om.MMatrix()
    m[12], m[13], m[14] = x, y, z
    return m


def _source(plug):
    """Plug that drives `plug`, or None."""
    hit = cmds.connectionInfo(plug, sourceFromDestination=True)
    return hit or None


def _same(a, b, tol):
    return all(abs(a[k] - b[k]) <= tol * (100.0 if k >= 12 else 1.0) for k in range(16))


def _ancestors(node):
    parts = node.split("|")
    return ["|".join(parts[:k]) for k in range(len(parts) - 1, 1, -1)]


# ---------------------------------------------------------------------------
# Parts of a rigged character
# ---------------------------------------------------------------------------
class Unit(object):
    """One chain of bones that stretches together."""

    def __init__(self, kind, side, label, joints, ctrls=None, points=None, switch=None, tip=None, link=None):
        self.kind, self.side, self.label = kind, side, label
        self.joints = joints                 # long names, first to last
        self.ctrls = ctrls or {}             # {joint: control whose position the joint takes}
        self.points = points or []           # names of the points, one per joint
        self.switch = switch                 # FK/IK switch of a limb or a spine
        self.tip = tip                       # joint at the end of the last bone, when there is one
        self.link = link                     # first joint of the part the last bone points at
        self.fk = {}                         # spine: {joint: FK joint}
        self.reach = None                    # spine: node the chest has to reach
        self.reach_ctrl = None

    @property
    def key(self):
        return self.kind, self.joints[0]

    def __repr__(self):
        return "<{} {} {}>".format(self.kind, self.side, [short_name(j) for j in self.joints])


def _side(joint):
    s = character.side_sign(joint)
    return "L" if s > 0 else "R"


def _control_map(joints):
    """{joint: curve control that drives it through a constraint}"""
    out = {}
    pairs = cmds.listConnections(joints, source=True, destination=False, type="constraint",
                                 connections=True, plugs=False) or []
    seen = set()
    for plug, con in zip(pairs[::2], pairs[1::2]):
        j = _long(plug.split(".")[0])
        if (j, con) in seen or j in out:
            continue
        seen.add((j, con))
        kind = cmds.nodeType(con)
        if kind not in ("parentConstraint", "orientConstraint", "pointConstraint"):
            continue
        targets = cmds.ls(getattr(cmds, kind)(con, q=True, targetList=True) or [], long=True)
        if len(targets) == 1 and is_curve_control(targets[0]):
            out[j] = targets[0]
    return out


def _bind_list(node, attr):
    return [_long(j) for j in resolve_path_list(get_str_attr(node, attr), node) if cmds.objExists(j)]


def _meta(node, attr):
    path = resolve_path(get_str_attr(node, attr), node)
    return _long(path) if path and cmds.objExists(path) else None


def scan(joints=None):
    """All parts of the character that can stretch, from the rigs that are built on it."""
    joints = joints or character.choose()
    with character.unlimited(), character.scope(joints):
        return _scan(joints)


def _scan(joints):
    mine = set(joints)
    if not mine:
        return []
    controls = _control_map(list(joints))
    units, taken = [], set()

    for sw in nodes_with_attr(_spine_meta()):
        waist = _meta(sw, "rtSpineWaist")
        spine = _bind_list(sw, "rtSpineJoints")
        if waist in mine and spine:
            names = ["Hips"] + ["Spine" + (str(k + 1) if len(spine) > 2 else "") for k in range(len(spine) - 1)]
            u = Unit("spine", "C", "Spine", [waist] + spine, points=names + ["Chest"], switch=sw)
            for j in spine:
                cons = cmds.listConnections(j, source=True, destination=False, type="orientConstraint") or []
                tgt = cmds.ls(cmds.orientConstraint(cons[0], q=True, targetList=True) or [], long=True) if cons else []
                if len(tgt) == 2:
                    u.fk[j] = tgt[0]
                    if j == spine[-1]:
                        u.reach, u.reach_ctrl = tgt[1], _meta(sw, "rtSpineChestIk")
            units.append(u)
            taken.update(u.joints)

    neck = head = None
    for j, c in controls.items():
        if cmds.attributeQuery("FollowChest", node=c, exists=True):
            neck = j
        elif cmds.attributeQuery("FollowNeck", node=c, exists=True):
            head = j
    chain = [j for j in (neck, head) if j]
    if chain:
        if neck and head and not head.startswith(neck + "|"):
            chain = [head]
        names = {neck: "Neck", head: "Head"}
        units.append(Unit("neck", "C", "Neck", chain, {j: controls[j] for j in chain}, [names[j] for j in chain]))
        taken.update(chain)

    arms = []
    for sw in nodes_with_attr("rtFkIkSwitch"):
        bind = _bind_list(sw, "rtBindJoints")
        if len(bind) < 3 or bind[0] not in mine:
            continue
        kind = "arm" if get_str_attr(sw, "rtKind") == "arm" else "leg"
        side = _side(bind[0])
        names = ["Shoulder", "Elbow", "Hand"] if kind == "arm" else ["Hip", "Knee", "Ankle", "Toe"]
        label = ("Left" if side == "L" else "Right") + ("Arm" if kind == "arm" else "Leg")
        u = Unit(kind, side, label, bind[:3] if kind == "arm" else bind[:4], points=names, switch=sw)
        units.append(u)
        taken.update(u.joints)
        if kind == "arm":
            arms.append(u)

    for arm in arms:
        best = None
        for up in _ancestors(arm.joints[0])[:5]:
            if up in taken or up not in mine:
                break
            c = controls.get(up)
            if c and not cmds.attributeQuery("rtFkIkMember", node=c, exists=True):
                # helper bones sit on the arm (length 0): the real one reaches from the chest to the arm
                reach = (om.MVector(*world_pos(up)) - om.MVector(*world_pos(arm.joints[0]))).length()
                if best is None or reach > best[0] * 1.05 + 1e-4:
                    best = (reach, up, c)
        if best:
            _reach, up, c = best
            units.append(Unit("shoulder", arm.side, ("Left" if arm.side == "L" else "Right") + "Clavicle",
                              [up], {up: c}, ["Clavicle"], link=arm.joints[0]))
            taken.add(up)
    hands = [(a.joints[2], a.side) for a in arms]
    from . import quick_rig

    for hand, side in hands:
        try:
            info = quick_rig._inspect_hand_fingers(hand)
        except Exception:
            info = None
        for name, full in ((info or {}).get("fingers") or {}).items():
            full = [_long(j) for j in full]
            use = [_long(j) for j in info["anim_joints"].get(name) or []]
            use = [j for j in use if j not in taken]
            if not use:
                continue
            after = full.index(use[-1]) + 1
            units.append(Unit("finger", side, "{}{}".format("Left" if side == "L" else "Right", name), use,
                              {j: controls[j] for j in use if j in controls},
                              ["%d" % (k + 1) for k in range(len(use))],
                              tip=full[after] if after < len(full) else None))
            taken.update(use)
    order = {k: i for i, k in enumerate(KINDS)}
    units.sort(key=lambda u: (order[u.kind], u.side, u.joints[0].count("|")))
    _link(units)
    return units


def _spine_meta():
    from .spine_rig import SPINE_META
    return SPINE_META


def _link(units):
    """The chest points at the neck, a shoulder at its arm."""
    for u in units:
        if u.kind == "spine":
            for v in units:
                if v.kind == "neck" and v.joints[0].startswith(u.joints[-1] + "|"):
                    u.link = v.joints[0]


def chain_unit(nodes, units, joints):
    """A chain picked by hand: FK controls or bones that no other part owns (tail, hair, ears ...)."""
    controls = _control_map(list(joints))
    back = {c: j for j, c in controls.items()}
    owned = {j for u in units for j in u.joints}
    picked = []
    for n in nodes:
        j = n if n in joints else back.get(n)
        # a bone that carries the body (centre, shoulder parent) is no chain of its own
        if j and j not in owned and j not in picked and not any(o.startswith(j + "|") for o in owned):
            picked.append(j)
    chains = []
    picked.sort(key=lambda j: j.count("|"))
    while picked:
        chain = [picked.pop(0)]
        for j in list(picked):
            if j.startswith(chain[-1] + "|"):
                chain.append(j)
                picked.remove(j)
        if len(chain) == 1:  # only the root was picked: go down as long as there is one way
            while True:
                kids = [k for k in cmds.listRelatives(chain[-1], children=True, type="joint", fullPath=True) or []
                        if k not in owned and cmds.listRelatives(k, children=True, type="joint")]
                if len(kids) != 1:
                    break
                chain.append(kids[0])
        ends = cmds.listRelatives(chain[-1], children=True, type="joint", fullPath=True) or []
        if len(chain) > 1 or ends:
            side = "C"
            low = character.bone_name(chain[0]).lower()
            if any(t in low for t in ("_l", "left", "hidari")) or any(t in low for t in ("_r", "right", "migi")):
                side = _side(chain[0])
            chains.append(Unit("chain", side, short_name(chain[0]), chain,
                               {j: controls[j] for j in chain if j in controls},
                               ["%d" % (k + 1) for k in range(len(chain))], tip=ends[0] if ends else None))
    return chains


# ---------------------------------------------------------------------------
# Rest pose: lengths and directions, independent of the current pose
# ---------------------------------------------------------------------------
class _Rest(object):
    def __init__(self, joints):
        self.snap = {}
        for rig in character.rigs_of(joints):
            try:
                self.snap.update(json.loads(get_str_attr(rig, "rtQuickRigRest") or "{}"))
            except ValueError:
                pass
        self.limb = {}
        for sw in nodes_with_attr("rtStretchRest"):
            try:
                kept = json.loads(get_str_attr(sw, "rtStretchRest") or "{}").get("translate", {})
                self.limb.update({resolve_path(j, sw): t for j, t in kept.items()})
            except ValueError:
                pass
        self._bind = {}

    def bind(self, j):
        if j not in self._bind:
            self._bind[j] = None
            for dst in cmds.listConnections(j + ".worldMatrix[0]", source=False, destination=True, plugs=True,
                                            type="skinCluster") or []:
                if ".matrix[" in dst:
                    self._bind[j] = _mat(dst.replace(".matrix[", ".bindPreMatrix[")).inverse()
                    break
        return self._bind[j]

    @staticmethod
    def driven(j, channel):
        return any(_source("{}.{}{}".format(j, channel, a)) for a in ("",) + tuple(_AXES))

    def translate(self, j):
        if not self.driven(j, "translate"):
            return om.MVector(*cmds.getAttr(j + ".translate")[0])
        saved = self.limb.get(j)
        if not saved and short_name(j) in self.snap:
            saved = self.snap[short_name(j)][0]
        if saved:
            return om.MVector(*saved)
        up = parent_of(j)
        if up and self.bind(j) is not None and self.bind(up) is not None:
            m = self.bind(j) * self.bind(up).inverse()
            return om.MVector(m[12], m[13], m[14])
        return om.MVector(*cmds.getAttr(j + ".translate")[0])

    def local(self, j):
        """Rest matrix of a joint between two chain joints."""
        up = parent_of(j)
        if self.driven(j, "rotate") and self.bind(j) is not None and up and self.bind(up) is not None:
            return self.bind(j) * self.bind(up).inverse()
        return _mat(j + ".matrix")

    def vector(self, a, b):
        """Rest position of joint b in the local space of joint a (an ancestor)."""
        p = om.MPoint(self.translate(b))
        up = parent_of(b)
        while up and up != a:
            p = p * self.local(up)
            up = parent_of(up)
        return om.MVector(p)


# ---------------------------------------------------------------------------
# Node builder that remembers what it changes
# ---------------------------------------------------------------------------
def _need_matrix_nodes():
    from .math_utils import ensure_matrix_nodes
    ensure_matrix_nodes()
    probe = cmds.createNode("inverseMatrix", skipSelect=True)
    known = cmds.nodeType(probe) != "unknown"
    cmds.delete(probe)
    if not known:
        raise RuntimeError(T("Maya's matrixNodes plug-in is switched off. Turn it on in Windows > "
                             "Settings/Preferences > Plug-in Manager, then try again."))


class _Net(object):
    def __init__(self):
        self.nodes, self.log = [], []
        self._cache = {}

    def node(self, kind, tag):
        n = cmds.createNode(node_kind(kind), name="b2cStretch_{}#".format(tag), skipSelect=True)
        self.nodes.append(n)
        return n

    @staticmethod
    def put(value, plug):
        if isinstance(value, str):
            cmds.connectAttr(value, plug, force=True)
        elif isinstance(value, om.MMatrix):
            cmds.setAttr(plug, *list(value), type="matrix")
        else:
            cmds.setAttr(plug, value)

    def product(self, items, tag):
        """Matrix plug (or constant) of items[0] * items[1] * ...; constants next to each other are merged."""
        flat = []
        for it in items:
            if it is None:
                continue
            if isinstance(it, om.MMatrix):
                if flat and isinstance(flat[-1], om.MMatrix):
                    flat[-1] = flat[-1] * it
                    continue
            flat.append(it)
        flat = [it for it in flat if not (isinstance(it, om.MMatrix) and it.isEquivalent(_I, 0.0))]
        if not flat:
            return om.MMatrix()
        if len(flat) == 1:
            return flat[0]
        n = self.node("multMatrix", tag)
        for i, it in enumerate(flat):
            self.put(it, "{}.matrixIn[{}]".format(n, i))
        return n + ".matrixSum"

    def inverse(self, plug, tag):
        if plug is None or isinstance(plug, om.MMatrix):
            return plug.inverse() if plug else om.MMatrix()
        if plug not in self._cache:
            n = self.node("inverseMatrix", tag)
            cmds.connectAttr(plug, n + ".inputMatrix")
            self._cache[plug] = n + ".outputMatrix"
        return self._cache[plug]

    def compose(self, tag, translate=None, rotate=None, scale=None, order=0):
        n = self.node("composeMatrix", tag)
        for name, value in (("Translate", translate), ("Rotate", rotate), ("Scale", scale)):
            if value is None:
                continue
            if isinstance(value, str):
                cmds.connectAttr(value, "{}.input{}".format(n, name))
                continue
            for a, v in zip(_AXES, value):
                if v is not None:
                    self.put(v, "{}.input{}{}".format(n, name, a))
        if order:
            cmds.setAttr(n + ".inputRotateOrder", order)
        return n + ".outputMatrix"

    def translation(self, plug, tag):
        """Pure translation matrix at the origin of `plug`."""
        d = self.node("decomposeMatrix", tag)
        cmds.connectAttr(plug, d + ".inputMatrix")
        return self.compose(tag, translate=d + ".outputTranslate")

    def move_to(self, plug, place, tag):
        """`plug` with its position replaced by the position of `place`."""
        p = self.node("pickMatrix", tag)
        cmds.connectAttr(plug, p + ".inputMatrix")
        cmds.setAttr(p + ".useTranslate", 0)
        return self.product([p + ".outputMatrix", self.translation(place, tag)], tag)

    def blend(self, pairs, tag):
        """Weighted sum of matrices. pairs: [(plug or constant, weight plug or number)]"""
        n = self.node("wtAddMatrix", tag)
        for i, (m, w) in enumerate(pairs):
            self.put(m, "{}.wtMatrix[{}].matrixIn".format(n, i))
            self.put(w, "{}.wtMatrix[{}].weightIn".format(n, i))
        return n + ".matrixSum"

    def mul(self, a, b, tag):
        n = self.node("multDoubleLinear", tag)
        self.put(a, n + ".input1")
        self.put(b, n + ".input2")
        return n + ".output"

    def rewire(self, dst, new):
        """Connect (or set) dst and remember what was there."""
        old = _source(dst)
        kind = cmds.getAttr(dst, type=True)
        value = None
        if not old:
            value = cmds.getAttr(dst)
            if isinstance(value, list) and len(value) == 1 and isinstance(value[0], tuple):
                value = list(value[0])
        self.log.append((dst, old, value, kind))
        if isinstance(new, str):
            cmds.connectAttr(new, dst, force=True)
            return
        if old:
            cmds.disconnectAttr(old, dst)
        _set_plug(dst, new, kind)


def _set_plug(plug, value, kind):
    if kind == "matrix":
        cmds.setAttr(plug, *list(value), type="matrix")
    elif isinstance(value, (list, tuple)):
        cmds.setAttr(plug, *value, type="double3")
    elif value is not None:
        cmds.setAttr(plug, value)


# ---------------------------------------------------------------------------
# The record of a layer
# ---------------------------------------------------------------------------
def _refs_add(store, attr, node):
    """Index of `node` in a message list of the store: follows renames and re-parenting."""
    for i in cmds.getAttr("{}.{}".format(store, attr), multiIndices=True) or []:
        hit = cmds.listConnections("{}.{}[{}]".format(store, attr, i), source=True, destination=False) or []
        if hit and _long(hit[0]) == _long(node):
            return i
    used = cmds.getAttr("{}.{}".format(store, attr), multiIndices=True) or []
    i = max(used) + 1 if used else 0
    cmds.connectAttr(node + ".message", "{}.{}[{}]".format(store, attr, i))
    return i


def _refs(store, attr):
    out = {}
    pairs = cmds.listConnections("{}.{}".format(store, attr), source=True, destination=False, connections=True) or []
    for plug, node in zip(pairs[::2], pairs[1::2]):
        out[int(plug[plug.rindex("[") + 1:-1])] = _long(node) or node
    return out


class Layer(object):
    """The stretch layer of one character."""

    def __init__(self, store):
        self.store = store

    # -- data -----------------------------------------------------------------
    @classmethod
    def create(cls, root):
        s = cmds.createNode("network", name=unique_name("BONE2CTRL_stretch"), skipSelect=True)
        cmds.addAttr(s, longName=STORE, attributeType="message")
        cmds.addAttr(s, longName="layerGroup", attributeType="message")
        for multi in ("keep", "refs", "made"):
            cmds.addAttr(s, longName=multi, attributeType="message", multi=True)
        for text in ("state", "log"):
            cmds.addAttr(s, longName=text, dataType="string")
        cmds.connectAttr(root + ".message", s + "." + STORE)
        return cls(s)

    @property
    def root(self):
        hit = cmds.listConnections(self.store + "." + STORE, source=True, destination=False) or []
        return _long(hit[0]) if hit else None

    @property
    def group(self):
        hit = cmds.listConnections(self.store + ".layerGroup", source=True, destination=False) or []
        return _long(hit[0]) if hit else None

    @property
    def state(self):
        try:
            data = json.loads(cmds.getAttr(self.store + ".state") or "{}")
        except ValueError:
            data = {}
        for k in ("units", "free", "limbs", "attrs"):
            data.setdefault(k, [])
        return data

    @state.setter
    def state(self, data):
        cmds.setAttr(self.store + ".state", json.dumps(data), type="string")

    @property
    def built(self):
        return bool(cmds.getAttr(self.store + ".log"))

    def units(self, known):
        """Units of `known` (a scan) that are part of the layer, chains included."""
        refs = _refs(self.store, "keep")
        out = []
        for e in self.state["units"]:
            joints = [refs.get(i) for i in e["joints"]]
            if not joints[0]:
                continue
            u = next((u for u in known if u.kind == e["kind"] and u.joints[0] == joints[0]), None)
            if u is None and e["kind"] == "chain" and all(joints):
                tip = refs.get(e.get("tip", -1))
                controls = _control_map(joints)
                u = Unit("chain", e["side"], e["label"], joints, controls,
                         ["%d" % (k + 1) for k in range(len(joints))], tip=tip)
            if u is not None and u not in out:
                out.append(u)
        return out

    def tweaks(self):
        """{(first joint of the unit, point name): control}"""
        out = {}
        grp = self.group
        for c in cmds.listRelatives(grp, children=True, type="transform", fullPath=True) or [] if grp else []:
            if cmds.attributeQuery(POINT, node=c, exists=True):
                j = cmds.listConnections(c + ".rtStretchJoint", source=True, destination=False) or []
                if j:
                    out[(_long(j[0]), get_str_attr(c, POINT))] = c
        return out

    # -- taking the network away -------------------------------------------------
    def teardown(self, orphan=False):
        """Give every input back and delete the nodes. The controls and their keys stay.

        orphan: the rig is gone, so its volume nodes must not get hold of the bones again."""
        if not self.built:
            return
        try:
            log = json.loads(cmds.getAttr(self.store + ".log") or "[]")
        except ValueError:
            log = []
        refs = _refs(self.store, "refs")
        made = {n for n in _refs(self.store, "made").values() if cmds.objExists(n)}
        for d, attr, s, src, value, kind in reversed(log):
            node = refs.get(d)
            if not node or not cmds.objExists(node + "." + attr):
                continue
            dst = node + "." + attr
            now = _source(dst)
            if now and _long(now.split(".")[0]) not in made:
                continue  # something else was connected in the meantime: it wins
            source = refs.get(s)
            lost = orphan and attr.startswith("scale") and s >= 0
            if source and not lost and cmds.objExists(source + "." + src):
                cmds.connectAttr(source + "." + src, dst, force=True)
                continue
            if now:
                cmds.disconnectAttr(now, dst)
            if lost:
                value = 1.0
            if value is not None:
                _set_plug(dst, value, kind)
            elif kind == "matrix":
                _set_plug(dst, _I, kind)
        gone = [n for n in made if cmds.objExists(n)]
        if gone:
            cmds.delete(gone)
        for multi in ("refs", "made"):
            for i in cmds.getAttr("{}.{}".format(self.store, multi), multiIndices=True) or []:
                cmds.removeMultiInstance("{}.{}[{}]".format(self.store, multi, i), b=True)
        cmds.setAttr(self.store + ".log", "", type="string")

    def save(self, net):
        index = {}

        def ref(node):
            node = _long(node) or node
            if node not in index:
                index[node] = len(index)
                cmds.connectAttr(node + ".message", "{}.refs[{}]".format(self.store, index[node]))
            return index[node]

        log = []
        for dst, old, value, kind in net.log:
            d, attr = dst.split(".", 1)
            s, src = old.split(".", 1) if old else (None, "")
            log.append([ref(d), attr, ref(s) if s else -1, src, value, kind])
        for i, n in enumerate(net.nodes):
            cmds.connectAttr(n + ".message", "{}.made[{}]".format(self.store, i))
        cmds.setAttr(self.store + ".log", json.dumps(log), type="string")

    def build(self, known=None):
        joints = character.bones_of(self.root)
        known = known if known is not None else scan(joints)
        units = self.units(known)
        if not units:
            return []
        _need_matrix_nodes()
        net = _Net()
        try:
            _Builder(self, net, units, known, joints).run()
        finally:
            self.save(net)
        for j in joints:
            # a constraint that was never evaluated leaves a wrong value behind when it is deleted
            cmds.getAttr(j + ".worldMatrix[0]")
        return units


# ---------------------------------------------------------------------------
# Building the network
# ---------------------------------------------------------------------------
class _Builder(object):
    def __init__(self, layer, net, units, known, joints):
        self.layer, self.net, self.units, self.known = layer, net, units, known
        self.rest = _Rest(joints)
        self.tweaks = layer.tweaks()
        self.group = layer.group
        self.unit_size = _unit_size(joints)
        self.owner = {j: u for u in units for j in u.joints}
        self.own, self.full = {}, {}          # joint: its channels / channels * former offset
        self.raw, self.base = {}, {}          # joint: base world without / with moved controls
        self.carry = {}                       # joint: rigid frame its followers ride on
        self.ride = {}                        # spine joint: the same for legs, shoulders and clothes
        self.place = {}                       # joint of a picked chain: its base on the stretched body
        self.helper, self.sewn = {}, set()
        self.stretched = {}                   # joint: final world matrix, only where it is not rigid
        self.stiff = {}                       # joint: the same place and direction without the stretch
        self.frame, self.home, self.to_seg, self.length = {}, {}, {}, {}
        self.ctrl = {}                        # (joint or (joint, "tip"/"mid")): stretch control
        self.sockets = {}
        self._space = {}
        self.gate = self.identity = None
        # the spine carries the neck without its handles, everything else follows them
        back = [u for u in known if u.kind in ("spine", "neck")]
        self.trunk = {j for u in back for j in u.joints}
        self.trunk |= {a for j in self.trunk for a in _ancestors(j)}
        self.trunk_rig = [r + "|" for r in {_meta(u.switch, "rtRootGrp") for u in back if u.switch} if r]

    # -- the channels of a joint as a matrix --------------------------------------
    def channels(self, j):
        """Matrix of the joint's own channels. Driven channels are read at their source, so the
        joint itself stays an end point: nothing upstream has to wait for it."""
        if j in self.own:
            return self.own[j]
        live = j + ".matrix"
        self.own[j] = live
        if cmds.nodeType(j) != "joint" or not self.rest.driven(j, "rotate"):
            return live
        parts = {}
        for ch in ("rotate", "translate"):
            whole = _source(j + "." + ch)
            parts[ch] = whole or [_source(j + "." + ch + a) or cmds.getAttr(j + "." + ch + a) for a in _AXES]
        for ch in ("rotate", "translate"):
            src = parts[ch] if isinstance(parts[ch], str) else " ".join(p for p in parts[ch] if isinstance(p, str))
            if short_name(j) in [short_name(p.split(".")[0]) for p in src.split()]:
                return live
        before = self._turn(cmds.getAttr(j + ".rotateAxis")[0], scale=cmds.getAttr(j + ".scale")[0])
        if any(_source(j + ".scale" + a) for a in ("",) + tuple(_AXES)):
            return live
        orient = self._turn(cmds.getAttr(j + ".jointOrient")[0])
        if cmds.getAttr(j + ".segmentScaleCompensate"):
            if _source(j + ".inverseScale") and any(
                    _source(_source(j + ".inverseScale") + a) for a in ("",) + tuple(_AXES)):
                return live
            inv = om.MTransformationMatrix()
            inv.setScale(cmds.getAttr(j + ".inverseScale")[0], 4)
            orient = orient * inv.asMatrix()
        name = "own"
        turn = self.net.compose(name, rotate=parts["rotate"], order=cmds.getAttr(j + ".rotateOrder"))
        if isinstance(parts["translate"], str) or any(isinstance(p, str) for p in parts["translate"]):
            shift = self.net.compose(name, translate=parts["translate"])
        else:
            shift = _shift(*parts["translate"])
        plug = self.net.product([before, turn, orient, shift], name)
        if _same(_mat(plug), _mat(live), 1e-7):
            self.own[j] = plug
        return self.own[j]

    @staticmethod
    def _turn(euler, scale=None):
        m = om.MEulerRotation(*[math.radians(v) for v in euler]).asMatrix()
        if scale and any(abs(v - 1.0) > 1e-9 for v in scale):
            s = om.MTransformationMatrix()
            s.setScale(scale, 4)
            m = s.asMatrix() * m
        return m

    def local(self, j):
        if j not in self.full:
            op = j + ".offsetParentMatrix"
            former = _source(op) or _mat(op)
            self.full[j] = self.net.product([self.channels(j), former], "local")
        return self.full[j]

    # -- where the ordinary rig puts things ------------------------------------------
    def space(self, node, trunk=False):
        """World matrix of a parent without any stretch above it. Whatever hangs from the spine rides
        on its handles; the spine itself and the neck (`trunk`) do not."""
        if not node:
            return None
        if node in self.ride and not trunk:
            return self.ride[node]
        if node in self.carry:
            return self.carry[node]
        if node in self.base:
            return self.base[node]
        if node not in self._space:
            if any(a in self.owner for a in _ancestors(node)):
                self._space[node] = self.net.product([self.local(node), self.above(node)], "space")
            else:
                self._space[node] = node + ".worldMatrix[0]"
        return self._space[node]

    def above(self, node):
        """The space `node` lives in."""
        return self.space(parent_of(node), node in self.trunk)

    def raw_of(self, j, first):
        """Base of a spine joint as a rigid chain below `first`, without the reach of the chest."""
        up = parent_of(j)
        path = [self.local(j)]
        while up and up not in self.raw:
            path.append(self.local(up))
            up = parent_of(up)
        return self.net.product(path + [self.raw[up]], "raw")

    def bases(self, u):
        for j in u.joints:
            self.base[j] = self.net.product([self.local(j), self.above(j)], "base")
            c = u.ctrls.get(j)
            if u.kind != "spine" and c and not self.rest.driven(j, "translate") and self.at_pivot(j, c):
                self.base[j] = self.net.move_to(self.base[j], c + ".worldMatrix[0]", "ctrlPos")
        if u.kind == "spine" and u.reach and len(u.fk) == len(u.joints) - 1:
            self.reach(u)
        if u.kind == "chain":
            self.settle(u)

    def settle(self, u):
        """A picked chain starts on the stretched body, not where its parent would be without it."""
        first = u.joints[0]
        up = parent_of(first)
        stiff = self.stiff_world(up)
        if stiff is None:
            return
        now = self.seat(first, up + ".worldMatrix[0]", stiff) if stiff else up + ".worldMatrix[0]"
        there = self.net.product([self.net.inverse(self.above(first), "spaceInv"), now], "settle")
        for j in u.joints:
            self.place[j] = self.net.product([self.base[j], there], "place")

    def stiff_world(self, node):
        """`node` turned like the body but without its stretch. False: its world matrix is that already.
        None: nothing above it stretches."""
        path = []
        while node:
            if node in self.stretched:
                if node in self.ride:
                    frame = self.ride[node]
                elif node in self.stiff:
                    frame = self.net.product([self.to_seg[node], self.stiff[node]], "stiff")
                else:
                    frame = self.net.product(self.helper[node], "stiff")
                return self.net.product(path + [frame], "stiff")
            if node in self.owner or node in self.solid or node in self.sewn:
                return False
            path.append(self.local(node))
            node = parent_of(node)
        return None

    def seat(self, k, live, stiff):
        """Parent space for joint `k`: turned like `stiff`, on the spot of `live` the joint starts at."""
        at = self.rest.translate(k)
        here, back = _shift(at.x, at.y, at.z), _shift(-at.x, -at.y, -at.z)
        ride = self.net.move_to(self.net.product([here, stiff], "ride"),
                                self.net.product([here, live], "sewn"), "ride")
        return self.net.product([back, ride], "seat")

    def at_pivot(self, j, c):
        """The control's pivot is the joint (true for the controls this tool builds)."""
        off = parent_of(c)
        return bool(off) and _on_joint(self.rest, j, c)

    def reach(self, u):
        """The spine is as long as the controls ask for: the chest arrives at its control (IK),
        every joint at its own control (FK)."""
        waist, chain = u.joints[0], u.joints[1:]
        self.raw[waist] = self.base[waist]
        for j in chain:
            self.raw[j] = self.raw_of(j, waist)
        lengths = [self.rest.vector(a, b).length() for a, b in zip(chain, chain[1:])]
        total = sum(lengths) or 1.0
        blend = u.switch + ".FK_IK_Blend"
        rev = self.net.node("reverse", "spineFk")
        cmds.connectAttr(blend, rev + ".inputX")
        auto = self.net.mul(blend, u.reach_ctrl + ".AutoStretch", "spineReach")
        done = 0.0
        for k, j in enumerate(chain):
            share = done / total if len(chain) > 1 else 1.0
            pairs = [(self.raw[j], blend), (u.fk[j] + ".worldMatrix[0]", rev + ".outputX")]
            if share > 0.0:
                w = self.net.mul(auto, share, "spineShare")
                pairs += [(u.reach + ".worldMatrix[0]", w),
                          (self.raw[chain[-1]], self.net.mul(w, -1.0, "spineShareNeg"))]
            self.base[j] = self.net.move_to(self.raw[j], self.net.blend(pairs, "spinePos"), "spine")
            done += lengths[k] if k < len(lengths) else 0.0

    # -- points ------------------------------------------------------------------------
    def points(self, u):
        n = len(u.joints)
        for i, j in enumerate(u.joints):
            nxt = u.joints[i + 1] if i + 1 < n else (u.tip or u.link)
            v = self.rest.vector(j, nxt) if nxt else None
            rigid = i == n - 1 and u.kind in ("arm", "leg")
            if v is None and i == n - 1:
                v = self.guess_tip(u, j)
            scale = om.MTransformationMatrix()
            scale.setScale(cmds.getAttr(j + ".scale")[0], 4)
            scale = scale.asMatrix()
            v = om.MVector(om.MPoint(v) * scale) if v else om.MVector(0, 1, 0)
            length = v.length()
            y = v.normal() if length > 1e-6 else om.MVector(0, 1, 0)
            turn = om.MQuaternion(om.MVector(0, 1, 0), y).asMatrix()
            self.to_seg[j] = scale * turn.transpose()
            self.length[j] = 0.0 if rigid else length
            self.home[j] = self.net.product([self.to_seg[j].inverse(), self.place.get(j) or self.base[j]], "home")
            self.frame[j] = self.home[j]
            if self.has_tweak(u, i):
                c = self.tweak(u, j, u.points[i], self.home[j], "end" if rigid else "joint", length)
                self.ctrl[j] = c
                self.frame[j] = self.posed(c, self.home[j])
            if rigid or i == n - 1 and u.kind == "neck":
                self.carry[j] = self.net.product([self.to_seg[j], self.frame[j]], "carry")
            if u.kind == "spine":
                self.ride[j] = self.net.product([self.to_seg[j], self.frame[j]], "carry")
        size = self.net.node("decomposeMatrix", "size")
        cmds.connectAttr(self.home[u.joints[0]], size + ".inputMatrix")
        u.size = size + ".outputScaleX"

    @staticmethod
    def has_tweak(u, i):
        if u.kind == "finger":
            return u.joints[i] not in u.ctrls
        if u.kind == "neck":
            return u.points[i] == "Neck"
        return True

    def posed(self, c, home):
        """World frame of a stretch control without its scale."""
        own = self.net.compose("tweak", translate=c + ".translate", rotate=[None, c + ".rotateY", None])
        return self.net.product([own, home], "tweak")

    def guess_tip(self, u, j):
        if u.kind == "neck":
            return _head_top(self.rest, j)
        up = u.joints[-2] if len(u.joints) > 1 else parent_of(j)
        if up:
            # as long as three quarters of the bone before it, in the same direction
            v = self.rest.vector(up, j)
            here = self.rest.local(j)
            here[12] = here[13] = here[14] = 0.0
            return om.MVector(om.MPoint(v * 0.75) * here.inverse())
        return None

    def tweak(self, u, j, name, home, role, length):
        key = (u.joints[0], name)
        c = self.tweaks.get(key)
        if c is None:
            c = _make_tweak(self.group, u, name, role, length, self.unit_size)
            self.tweaks[key] = c
        self.net.rewire(c + ".offsetParentMatrix", home)
        return c

    # -- bones -----------------------------------------------------------------------------
    def goal(self, u):
        """Frame the last bone of a unit points at, or None when it is rigid."""
        j = u.joints[-1]
        if self.length[j] <= 1e-6 * self.unit_size:
            return None
        if u.link and u.link in self.owner:
            return self.frame[u.link]
        shift = _shift(0.0, self.length[j], 0.0)
        if u.link:
            return self.net.product([shift, self.home[j]], "end")
        home = self.net.product([shift, self.frame[j]], "end")
        name = "HeadTop" if u.kind == "neck" else "Tip"
        c = self.tweak(u, j, name, home, "tip", self.length[j])
        self.ctrl[(j, "tip")] = c
        return self.posed(c, home)

    def segment(self, u, start, goal, length, owner, tag):
        """-> matrix that maps the rest bone (along Y, from the origin) onto start -> goal"""
        net = self.net
        gap = net.node("distanceBetween", tag + "Gap")
        cmds.connectAttr(start, gap + ".inMatrix1")
        cmds.connectAttr(goal, gap + ".inMatrix2")
        ratio = net.node("multiplyDivide", tag + "Ratio")
        cmds.setAttr(ratio + ".operation", 2)
        cmds.connectAttr(gap + ".distance", ratio + ".input1X")
        cmds.connectAttr(net.mul(u.size, length, tag + "Rest"), ratio + ".input2X")
        safe = net.node("clamp", tag + "Safe")
        cmds.setAttr(safe + ".minR", _MIN_RATIO)
        cmds.setAttr(safe + ".maxR", 1.0e6)
        cmds.connectAttr(ratio + ".outputX", safe + ".inputR")
        power = net.node("multiplyDivide", tag + "Width")
        cmds.setAttr(power + ".operation", 3)
        cmds.connectAttr(safe + ".outputR", power + ".input1X")
        keep = owner + ".VolumeKeep" if owner else 1.0
        if u.kind in ("arm", "leg") and cmds.attributeQuery("VolumeKeep", node=u.switch, exists=True):
            keep = net.mul(keep, u.switch + ".VolumeKeep", tag + "Keep")
        net.put(net.mul(keep, -0.5, tag + "Exp"), power + ".input2X")
        wide = [power + ".outputX"] * 2
        if owner and self.scales(u, owner):
            fat = net.node("multiplyDivide", tag + "Fat")
            for a in "XZ":
                cmds.connectAttr(power + ".outputX", fat + ".input1" + a)
                cmds.connectAttr(owner + ".scale" + a, fat + ".input2" + a)
            wide = [fat + ".outputX", fat + ".outputZ"]
        aim = net.node("aimMatrix", tag + "Aim")
        cmds.setAttr(aim + ".primaryInputAxis", 0, 1, 0, type="double3")
        cmds.setAttr(aim + ".primaryMode", 1)
        cmds.setAttr(aim + ".secondaryMode", 0)
        cmds.connectAttr(start, aim + ".inputMatrix")
        cmds.connectAttr(goal, aim + ".primaryTargetMatrix")
        shape = net.compose(tag + "Shape", scale=[wide[0], safe + ".outputR", wide[1]])
        return net.product([shape, aim + ".outputMatrix"], tag), aim + ".outputMatrix", safe + ".outputR"

    @staticmethod
    def scales(u, owner):
        return not cmds.getAttr(owner + ".scaleX", lock=True)

    def bones(self, u):
        n = len(u.joints)
        last = self.goal(u)
        tip = self.ctrl.get((u.joints[-1], "tip"))
        for i, j in enumerate(u.joints):
            goal = self.frame[u.joints[i + 1]] if i + 1 < n else last
            if goal is None or self.length[j] < 1e-3 * self.unit_size:
                self.finish(j, self.carry.get(j) or self.net.product([self.to_seg[j], self.frame[j]], "rigid"), rigid=True)
                continue
            owner = self.ctrl.get(j) or tip
            bends = []
            if u.kind in ("arm", "leg") and i + 1 < n and i < 2:
                bends = _bend_joints(j, u.joints[i + 1], self.rest)
            if not bends:
                m, aim, _r = self.segment(u, self.frame[j], goal, self.length[j], owner, u.kind)
                self.finish(j, self.net.product([self.to_seg[j], m], "bone"))
                self.stiff[j] = aim
                continue
            self.bend(u, i, j, goal, owner, bends)

    def bend(self, u, i, j, goal, owner, bends):
        """Two halves with a point between them; twist and helper bones follow the half they sit on."""
        net, half = self.net, 0.5 * self.length[j]
        _m, straight, ratio = self.segment(u, self.frame[j], goal, self.length[j], owner, "span")
        home = net.product([net.compose("mid", translate=[None, net.mul(ratio, half, "midAlong"), None]), straight], "mid")
        name = {"arm": ("UpperArm", "Forearm"), "leg": ("Thigh", "Calf")}[u.kind][i]
        c = self.tweak(u, j, name, home, "mid", self.length[j])
        self.ctrl[(j, "mid")] = c
        mid = self.posed(c, home)
        near, aim, _r = self.segment(u, self.frame[j], mid, half, owner, "near")
        far, turn, _r = self.segment(u, mid, goal, half, c, "far")
        far = net.product([_shift(0.0, -half, 0.0), far], "far")
        self.finish(j, net.product([self.to_seg[j], near], "bone"))
        self.stiff[j] = aim
        for k, w in bends:
            if k in self.owner:
                continue  # picked as a chain of its own
            m = far if w >= 0.995 else net.blend([(near, 1.0 - w), (far, w)], "bend")
            path, up = [self.local(k)], parent_of(k)
            while up != j:
                path.append(self.local(up))
                up = parent_of(up)
            self.finish(k, net.product(path + [self.to_seg[j], m], "helper"))
            self.helper[k] = path + [self.to_seg[j], turn if w >= 0.5 else aim]

    def offset(self, j, items):
        """Drive offsetParentMatrix through a gate that falls back to the former value by itself when
        the layer's group is deleted by hand (condition.firstTerm resets, everything else would hold)."""
        net, plug = self.net, j + ".offsetParentMatrix"
        if not self.gate:
            self.gate = net.node("condition", "gate")
            cmds.setAttr(self.gate + ".secondTerm", 1.0)
            cmds.setAttr(self.gate + ".colorIfTrueR", 1.0)
            cmds.setAttr(self.gate + ".colorIfFalseR", 0.0)
            cmds.connectAttr(self.group + ".active", self.gate + ".firstTerm")
        former = _source(plug)
        if not former:
            value = _mat(plug)
            if value.isEquivalent(_I, 1e-12):
                self.identity = self.identity or net.node("multMatrix", "identity") + ".matrixSum"
                former = self.identity
            else:
                former = net.node("multMatrix", "former")
                net.put(value, former + ".matrixIn[0]")
                former += ".matrixSum"
        pick = net.node("choice", "offsetGate")
        cmds.connectAttr(former, pick + ".input[0]")
        cmds.connectAttr(net.product(items, "offset"), pick + ".input[1]")
        cmds.connectAttr(self.gate + ".outColorR", pick + ".selector")
        net.rewire(plug, pick + ".output")

    def finish(self, j, world, rigid=False):
        """Send a bone to `world`."""
        up = parent_of(j)
        own = self.channels(j)
        back = j + ".inverseMatrix" if own == j + ".matrix" else self.net.inverse(own, "ownInv")
        self.offset(j, [back, world, up + ".worldInverseMatrix[0]" if up else None])
        self.local_space(j)
        if not rigid:
            self.stretched[j] = world

    # -- the rest of the rig ------------------------------------------------------------------
    def local_space(self, node):
        """Constraints on `node` work below the unstretched parent."""
        space = None
        # asked from the parent matrix, not from the channels: a constraint that shares a bone with keys
        # or an older driver sits behind a pairBlend
        for con in dict.fromkeys(cmds.listConnections(node + ".parentInverseMatrix", source=False, destination=True,
                                                      type="constraint") or []):
            plug = con + ".constraintParentInverseMatrix"
            if not cmds.objExists(plug):
                continue
            now = _source(plug)
            if not now or _long(now.split(".")[0]) != node:
                continue
            if space is None:
                up = parent_of(node)
                # a spine bone's own direction decides how far the chest has to reach: without the
                # reach the space turns the same way and does not depend on the bone itself
                space = self.net.inverse(self.raw[up] if node in self.raw and up in self.raw else self.above(node), "spaceInv")
            self.net.rewire(plug, space)

    def keep_rigid(self):
        """Parts that are not in the layer must not inherit the shear of a stretched parent."""
        for u in self.known:
            j = u.joints[0]
            if j in self.owner or any(k in self.owner for k in u.joints):
                continue
            up = next((a for a in _ancestors(j) if a in self.owner), None)
            if not up or up not in self.stretched:
                continue
            op = j + ".offsetParentMatrix"
            parent = parent_of(j)
            self.offset(j, [_source(op) or _mat(op), self.above(j), parent + ".worldInverseMatrix[0]"])
            self.solid.add(j)

    def hang(self):
        """Skirts, capes and props keep their own size. They ride on the spot where they are sewn on
        instead of growing as long as the bone above them. Small side bones and all that sits on the
        head still take the stretch with them."""
        body = {j for j, u in self.owner.items() if u.kind != "chain"} | self.solid | set(self.stretched)
        above = {a for j in body for a in _ancestors(j)}

        def side(p, limit):
            """Chains that start at `p`, when one of them is long; the bones between body parts."""
            free = [k for k in _child_joints(p) if k not in body]
            chains = {k: _reach(k) for k in free if k not in above}
            hanging = [k for k in chains if chains[k]] if max(chains.values() or [0.0]) > limit else []
            return hanging, [k for k in free if k in above]

        def wanted(p, limit):
            hanging, between = side(p, limit)
            return bool(hanging) or any(wanted(k, limit) for k in between)

        for j, aim in self.stiff.items():
            limit = _HANGING * self.length[j]
            if j in self.carry or not wanted(j, limit):
                continue
            stiff = self.ride.get(j) or self.net.product([self.to_seg[j], aim], "stiff")
            todo = [(j, self.stretched[j], stiff)]
            while todo:
                p, live, stiff = todo.pop()
                hanging, between = side(p, limit)
                for k in between:
                    if wanted(k, limit):
                        there = self.net.product([self.local(k), live], "between")
                        todo.append((k, there, self.net.move_to(
                            self.net.product([self.local(k), stiff], "between"), there, "between")))
                for k in hanging:
                    if k in self.owner:
                        continue  # picked as a chain of its own
                    self.local(k)  # reads the former offset before it is replaced
                    op = k + ".offsetParentMatrix"
                    self.offset(k, [_source(op) or _mat(op), self.seat(k, live, stiff), p + ".worldInverseMatrix[0]"])
                    self.sewn.add(k)

    def followers(self):
        """Nodes below stretched bones that take the stretch with them (hair, sleeves, eyes ...)."""
        stop = set(self.owner) | self.solid | set(self.stretched)
        out = []
        for j in self.stretched:
            todo = cmds.listRelatives(j, children=True, type="transform", fullPath=True) or []
            while todo:
                k = todo.pop()
                if k in stop or cmds.objectType(k, isAType="constraint"):
                    continue
                out.append(k)
                todo += cmds.listRelatives(k, children=True, type="transform", fullPath=True) or []
        return out

    def socket(self, j, reader):
        trunk = j in self.ride and _long(reader).startswith(tuple(self.trunk_rig))
        key = (j, trunk)
        if key not in self.sockets:
            s = cmds.createNode("transform", name="b2cStretch_socket#", parent=self.group, skipSelect=True)
            s = _long(s)
            cmds.setAttr(s + ".visibility", 0)
            self.net.nodes.append(s)
            self.net.put(self.space(j, trunk), s + ".offsetParentMatrix")
            self.sockets[key] = s
        return self.sockets[key]

    def redirect(self, joints):
        """Rig parts that read a stretched bone read its rigid socket."""
        made = set(self.net.nodes)
        for start in range(0, len(joints), 200):
            some = joints[start:start + 200]
            pairs = cmds.listConnections(some, source=False, destination=True, plugs=True, connections=True) or []
            for src, dst in zip(pairs[::2], pairs[1::2]):
                node, attr = src.split(".", 1)
                to, slot = dst.split(".", 1)
                if to in made:
                    continue
                if cmds.objectType(to, isAType="constraint"):
                    if not slot.startswith("target[") or _moves_a_prop(to):
                        continue
                    j = _long(node)
                    if attr == "jointOrient":
                        self.net.rewire(dst, [0.0, 0.0, 0.0])
                    elif attr == "segmentScaleCompensate":
                        self.net.rewire(dst, False)
                    elif attr == "inverseScale":
                        self.net.rewire(dst, [1.0, 1.0, 1.0])
                    elif cmds.objExists("{}.{}".format(self.socket(j, to), attr)):
                        self.net.rewire(dst, "{}.{}".format(self.socket(j, to), attr))
                elif attr.startswith(("worldMatrix", "worldInverseMatrix")):
                    if cmds.nodeType(to) in ("skinCluster", "dagPose", "network") or cmds.objectType(to, isAType="shape"):
                        continue
                    self.net.rewire(dst, "{}.{}".format(self.socket(_long(node), to), attr))

    def run(self):
        self.solid = set()
        for u in self.units:
            if u.kind in ("arm", "leg"):
                self.quiet_volume(u)
        order = sorted(self.units, key=lambda u: u.joints[0].count("|"))
        body = [u for u in order if u.kind != "chain"]
        for u in body:
            self.bases(u)
            self.points(u)
        for u in body:
            self.bones(u)
        self.keep_rigid()
        self.hang()
        for u in order:
            if u.kind == "chain":
                self.bases(u)
                self.points(u)
                self.bones(u)
        below = self.followers()
        for k in below:
            self.local_space(k)
        self.redirect([j for j in self.stretched] + below)
        _allow_scale(self.net, list(self.stretched))

    def quiet_volume(self, u):
        """The number-based limb stretch thins the bones by itself: that is this layer's job now."""
        for j in u.joints[:2]:
            for a in _AXES:
                if _source(j + ".scale" + a):
                    self.net.rewire(j + ".scale" + a, 1.0)


# ---------------------------------------------------------------------------
# Pieces the builder uses
# ---------------------------------------------------------------------------
def _unit_size(joints):
    from .math_utils import char_unit

    return char_unit(joints[0]) if joints else 1.0


def _child_joints(j):
    return cmds.listRelatives(j, children=True, type="joint", fullPath=True) or []


def _reach(j):
    """Length of the longest chain below a joint."""
    return max([om.MVector(*cmds.getAttr(k + ".translate")[0]).length() + _reach(k) for k in _child_joints(j)] or [0.0])


def _on_joint(rest, j, c):
    """Does the control sit exactly on its joint?"""
    if om.MVector(*cmds.getAttr(c + ".translate")[0]).length() > 1e-6:
        return True  # moved on purpose: only possible while the layer is on
    gap = (om.MVector(*world_pos(j)) - om.MVector(*world_pos(c))).length()
    return gap < 1e-3 * max(1.0, rest.translate(j).length())


def _moves_a_prop(con):
    """A constraint that hangs a mesh, light or camera on a bone: it should follow the visible bone."""
    out = []
    for a in ("constraintTranslateX", "constraintRotateX", "constraintScaleX"):
        if cmds.attributeQuery(a, node=con, exists=True):
            out += cmds.listConnections(con + "." + a, source=False, destination=True, skipConversionNodes=True) or []
    for n in out:
        if cmds.nodeType(n) == "pairBlend":
            return False
        shapes = cmds.listRelatives(n, allDescendents=True, fullPath=True, type="shape") or []
        kinds = {cmds.nodeType(s) for s in shapes}
        return bool(kinds) and "nurbsCurve" not in kinds and not cmds.listRelatives(n, allDescendents=True, type="joint")
    return False


def _allow_scale(net, joints):
    """Dual quaternion skins ignore bone scale unless they are told to support it."""
    done = set()
    for sc in cmds.listConnections(joints, source=False, destination=True, type="skinCluster") or []:
        if sc in done:
            continue
        done.add(sc)
        if cmds.getAttr(sc + ".skinningMethod") and cmds.attributeQuery("dqsSupportNonRigid", node=sc, exists=True) \
                and not cmds.getAttr(sc + ".dqsSupportNonRigid"):
            net.rewire(sc + ".dqsSupportNonRigid", True)


def _skin_points(joints):
    """For each skinned mesh: (joint names, vertices per sample, world bind points, weights [point][joint])"""
    import maya.api.OpenMayaAnim as oma

    for sc in dict.fromkeys(cmds.listConnections(joints, source=False, destination=True, type="skinCluster") or []):
        try:
            fn = oma.MFnSkinCluster(om.MSelectionList().add(sc).getDependNode(0))
            paths = [p.fullPathName() for p in fn.influenceObjects()]
            index = [paths.index(j) for j in joints if j in paths]
            if not index:
                continue
            dag = om.MSelectionList().add(cmds.skinCluster(sc, q=True, geometry=True)[0]).getDagPath(0)
            pts = om.MFnMesh(fn.getInputGeometry()[0]).getPoints()
            to_world = _mat(sc + ".geomMatrix")
            step = max(1, len(pts) // 12000)
            ids = list(range(0, len(pts), step))
            comp = om.MFnSingleIndexedComponent().create(om.MFn.kMeshVertComponent)
            om.MFnSingleIndexedComponent(comp).addElements(ids)
            weights = fn.getWeights(dag, comp, om.MIntArray(index))
        except Exception:
            continue  # not a mesh, or a cluster that cannot be read: the bones alone decide
        n = len(index)
        yield ([paths[i] for i in index], step, [om.MVector(pts[i] * to_world) for i in ids],
               [weights[r * n:r * n + n] for r in range(len(ids))])


def _head_top(rest, head):
    """Top of the head in the space of the head joint, straight above it in the bind pose."""
    bind = rest.bind(head) or _mat(head + ".worldMatrix[0]")
    origin, up = om.MVector(bind[12], bind[13], bind[14]), om.MVector(0, 1, 0)
    size = om.MVector(bind[0], bind[1], bind[2]).length() or 1.0
    high = sorted((p - origin) * up for _n, _s, pts, weights in _skin_points([head])
                  for p, w in zip(pts, weights) if w[0] > 0.5)
    top = high[int(0.98 * (len(high) - 1))] if len(high) > 20 else 0.0
    neck = rest.translate(head).length() * size
    if top < 0.8 * neck:
        kids = cmds.listRelatives(head, children=True, type="joint", fullPath=True) or []
        top = max([(om.MPoint(rest.vector(head, k)) * bind).y - origin.y for k in kids] + [2.0 * neck])
    return om.MVector(om.MPoint(origin + up * top) * bind.inverse())


def _skin_centers(joints, a, b):
    """{joint: (weight, mean position along a -> b as 0..1)} measured in the bind pose."""
    line = b - a
    square = line * line
    if square < 1e-10:
        return {}
    total = {j: [0.0, 0.0] for j in joints}
    for names, step, pts, weights in _skin_points(joints):
        for p, row in zip(pts, weights):
            if max(row) < 1e-3:
                continue
            t = ((p - a) * line) / square
            for name, w in zip(names, row):
                if w > 1e-3:
                    total[name][0] += step * w
                    total[name][1] += step * w * t
    return {j: (w, s / w) for j, (w, s) in total.items() if w > 0.0}


def _bend_joints(a, b, rest):
    """[(joint, share)] for the bones between a and b that carry skin past the first half of the bone.

    share 0 = moves with the first half, 1 = with the second. Empty when nothing would show it."""
    kids, todo = [], [(k, 1) for k in cmds.listRelatives(a, children=True, type="joint", fullPath=True) or []]
    while todo:
        k, depth = todo.pop(0)
        if k == b:
            continue
        kids.append(k)
        if depth < 3:
            todo += [(c, depth + 1) for c in cmds.listRelatives(k, children=True, type="joint", fullPath=True) or []]
    if not kids or len(kids) > 60:
        kids = [k for k in kids if b.startswith(k + "|")] or kids[:60]
    if not kids:
        return []
    v = rest.vector(a, b)
    square = v * v
    bind_a, bind_b = rest.bind(a), rest.bind(b)
    pa = om.MVector(bind_a[12], bind_a[13], bind_a[14]) if bind_a is not None else None
    pb = om.MVector(bind_b[12], bind_b[13], bind_b[14]) if bind_b is not None else None
    if pa is None or pb is None:
        return []
    skin = _skin_centers([a] + kids, pa, pb)
    share = {a: 0.0}
    out = []
    past = 0.0
    for k in kids:  # parents come before their children
        place = skin[k][1] if k in skin else (rest.vector(a, k) * v) / square
        t = min(max((place - 0.25) / 0.5, 0.0), 1.0)
        w = t * t * (3.0 - 2.0 * t)
        up = share.get(parent_of(k), 0.0)
        if abs(w - up) < 0.12:
            w = up
        else:
            out.append((k, w))
        share[k] = w
        if k in skin:
            past += w * skin[k][0]
    whole = sum(w for w, _c in skin.values())
    return out if past > 0.08 * whole and any(w > 0.35 for _k, w in out) else []


def _ball_points(radius):
    """One polyline that draws a small ball."""
    pts = []
    for a, b in ((0, 1), (1, 2), (0, 2)):
        for k in range(13):
            t = 2.0 * math.pi * k / 12.0
            p = [0.0, 0.0, 0.0]
            p[a], p[b] = radius * math.cos(t), radius * math.sin(t)
            pts.append(tuple(p))
        if (a, b) == (0, 1):
            pts += [tuple(p) for p in ([radius * 0.7071, radius * 0.7071, 0.0], [0.0, radius, 0.0])]
    return pts


def _make_tweak(group, u, name, role, length, unit):
    small = u.kind == "finger"
    radius = min(max(0.075 * length, 0.55 * unit), 2.4 * unit)
    if role == "mid":
        radius *= 0.75
    if small:
        radius = min(max(0.22 * length, 0.25 * unit), 0.6 * unit)
    c = cmds.curve(degree=1, point=_ball_points(radius),
                   name=unique_name("{}_{}_stretch_ctrl".format(u.label, name)))
    c = _long(cmds.parent(c, group, relative=True)[0])
    rgb = _COLORS.get(u.side, _COLORS["C"])
    for s in cmds.listRelatives(c, shapes=True, fullPath=True) or []:
        cmds.setAttr(s + ".overrideEnabled", 1)
        cmds.setAttr(s + ".overrideRGBColors", 1)
        cmds.setAttr(s + ".overrideColorRGB", *rgb)
        if cmds.attributeQuery("alwaysDrawOnTop", node=s, exists=True):
            cmds.setAttr(s + ".alwaysDrawOnTop", 1)
    set_curve_width(c, 2.0)
    free = ["translateX", "translateY", "translateZ"]
    if role in ("joint", "mid"):
        free += ["rotateY", "scaleX", "scaleZ"]
    elif role == "tip" and not small:
        free += ["scaleX", "scaleZ"]
    for ch in ("translate", "rotate", "scale"):
        for a in _AXES:
            if ch + a not in free:
                cmds.setAttr("{}.{}{}".format(c, ch, a), lock=True, keyable=False, channelBox=False)
    cmds.setAttr(c + ".visibility", lock=True, keyable=False, channelBox=False)
    for a in ("scaleX", "scaleZ"):
        if a in free:
            cmds.transformLimits(c, **{"s" + a[-1].lower(): (0.05, 1.0), "es" + a[-1].lower(): (True, False)})
    if role != "end":
        # Rigify keeps the width of fingers; everything else holds its volume.
        cmds.addAttr(c, longName="VolumeKeep", niceName="Volume Keep", attributeType="double", minValue=0.0,
                     maxValue=2.0, defaultValue=0.0 if small else 1.0, keyable=True)
    cmds.addAttr(c, longName=POINT, dataType="string")
    cmds.setAttr(c + "." + POINT, name, type="string")
    cmds.addAttr(c, longName="rtStretchJoint", attributeType="message")
    cmds.connectAttr(u.joints[0] + ".message", c + ".rtStretchJoint")
    return c


# ---------------------------------------------------------------------------
# Layers in the scene
# ---------------------------------------------------------------------------
def layers():
    """All layers whose controls still exist. Leftovers of a deleted rig are cleaned up on the way."""
    out = []
    for s in cmds.ls("*." + STORE, objectsOnly=True, recursive=True) or []:
        if cmds.nodeType(s) != "network":
            continue
        layer = Layer(s)
        if layer.group and layer.root:
            out.append(layer)
        elif not _foreign(s):
            layer.teardown(orphan=True)
            cmds.delete(s)
    return out


def layer_of(joints):
    mine = set(joints)
    return next((la for la in layers() if la.root in mine), None)


def owns(joint):
    """True when the free stretch moves this bone."""
    joint = _long(joint)
    for s in cmds.ls("*." + STORE, objectsOnly=True, recursive=True) or []:
        if cmds.nodeType(s) == "network" and joint in _refs(s, "keep").values():
            refs, state = _refs(s, "keep"), Layer(s).state
            if any(refs.get(i) == joint for e in state["units"] for i in e["joints"]):
                return True
    return False


def spine_places(switch):
    """[(FK joint, world position the spine bone has now without its handle)], top bone last.

    Empty when the spine does not stretch. Used to keep a pulled chest when IK becomes FK."""
    for la in layers():
        if not la.built:
            continue
        u = next((u for u in la.units(scan(character.bones_of(la.root))) if u.switch == _long(switch)), None)
        if u is None or u.kind != "spine" or len(u.fk) != len(u.joints) - 1:
            continue
        handles = la.tweaks()
        out = []
        for j, name in zip(u.joints[1:], u.points[1:]):
            c = handles.get((u.joints[0], name))
            if c is None:
                return []
            m = _mat(c + ".offsetParentMatrix")
            out.append((u.fk[j], (m[12], m[13], m[14])))
        return out
    return []


# ---------------------------------------------------------------------------
# What the window offers
# ---------------------------------------------------------------------------
def _moved_in(joints):
    """A rig that was imported or referenced under new names: the paths it remembers lead nowhere,
    or to the rig of another character."""
    rigs = character.rigs_of(joints)
    for mark in ("rtFkIkSwitch", _spine_meta()):
        for sw in nodes_with_attr(mark):
            sw = _long(sw)
            if any(sw.startswith(r + "|") for r in rigs):
                root = _meta(sw, "rtRootGrp")
                if not root or not sw.startswith(root + "|"):
                    return True
    return False


def _foreign(node):
    """Part of a referenced file: it can be posed here, not rebuilt."""
    return bool(node) and cmds.referenceQuery(node, isNodeReferenced=True)


def _need_own_file(layer):
    if _foreign(layer.store):
        raise RuntimeError(T("{} is locked by a referenced file. Change it in the rig file itself.")
                           .format(short_name(layer.group)))


def _need_own_rig(joints):
    """Parts can only be added to or taken from a rig in the file it was built in."""
    if _moved_in(joints):
        if handles(joints=joints):
            raise RuntimeError(T("This rig comes from another file. You can pull its balls here. "
                                 "To add or remove parts, open the rig file itself."))
        raise RuntimeError(T("This rig was brought in from another file, so its parts cannot be found. "
                             "Open the rig file itself and add Squash & Stretch there."))


def parts(joints=None):
    """[(part, does it stretch already)] of the character. Hand-picked chains come last."""
    joints = joints or character.choose()
    _need_own_rig(joints)
    known = scan(joints)
    layer = layer_of(joints)
    have = layer.units(known) if layer else []
    on = {u.key for u in have}
    return [(u, u.key in on) for u in known] + [(u, True) for u in have if u.kind == "chain"]


def _node_parts(node, units, joints):
    """Parts one selected node stands for. None = the whole character."""
    if cmds.objectType(node, isAType="shape"):
        node = cmds.listRelatives(node, parent=True, fullPath=True)[0]
    if cmds.attributeQuery(POINT, node=node, exists=True):
        first = cmds.listConnections(node + ".rtStretchJoint", source=True, destination=False) or []
        return [u for u in units if first and u.joints[0] == _long(first[0])]
    hit = [u for u in units if node in u.joints or node in u.ctrls.values() or node == u.switch]
    if hit:
        return hit
    hand = _meta(node, "rtFingerHand")
    if hand:
        return [u for u in units if u.kind == "finger" and u.joints[0].startswith(hand + "|")]
    for u in units:
        root = _meta(u.switch, "rtRootGrp") if u.switch else None
        if root and node.startswith(root + "|"):
            return [u]
    if get_str_attr(node, "rtControlRole") == "Main" or node in character.rigs_of(joints):
        return None
    if cmds.listRelatives(node, shapes=True, noIntermediate=True, type="mesh"):
        return None
    if any(j.startswith(node + "|") for j in joints) and cmds.nodeType(node) != "joint":
        return None
    return []


def picked(nodes=None, joints=None):
    """Parts the selection stands for; free chains (tail, hair, ears ...) become parts of their own."""
    joints = joints or character.choose()
    units = [u for u, _on in parts(joints)]
    nodes = nodes if nodes is not None else cmds.ls(selection=True, long=True, objectsOnly=True) or []
    out, rest = [], []
    for n in nodes:
        if not cmds.objectType(n, isAType="dagNode"):
            continue
        found = _node_parts(n, units, joints)
        if found is None:
            return [u for u in units]
        out += [u for u in found if u not in out]
        if not found:
            rest.append(n)
    return out + (chain_unit(rest, units, joints) if rest else [])


def handles(selected=False, joints=None):
    """The stretch handles of the character, or only the selected ones."""
    joints = joints or character.choose()
    layer = layer_of(joints)
    mine = sorted(layer.tweaks().values()) if layer else []
    if selected:
        now = set(cmds.ls(selection=True, long=True, objectsOnly=True) or [])
        now |= {parent_of(n) for n in now if cmds.objectType(n, isAType="shape")}
        mine = [c for c in mine if c in now]
    return mine


@undoable
def reset_handles(nodes):
    """Handles back to where they do nothing."""
    for c in nodes:
        for a in ("translateX", "translateY", "translateZ", "rotateY", "scaleX", "scaleZ"):
            plug = c + "." + a
            if not cmds.getAttr(plug, lock=True):
                try:
                    cmds.setAttr(plug, 1.0 if a.startswith("scale") else 0.0)
                except RuntimeError:
                    pass  # driven by something the user connected
    return len(nodes)


@undoable
def show_handles(on, joints=None):
    layer = layer_of(joints or character.choose())
    if layer:
        cmds.setAttr(layer.group + ".visibility", bool(on))


def handles_shown(joints=None):
    layer = layer_of(joints or character.choose())
    return bool(layer and cmds.getAttr(layer.group + ".visibility"))


@undoable
def size_handles(nodes, factor):
    """Bigger or smaller handles; only the drawing changes."""
    for c in nodes:
        for s in cmds.listRelatives(c, shapes=True, fullPath=True, type="nurbsCurve") or []:
            for i in range(len(cmds.getAttr(s + ".controlPoints", multiIndices=True) or [])
                           or cmds.getAttr(s + ".spans") + 1):
                p = cmds.xform("{}.cv[{}]".format(s, i), q=True, objectSpace=True, translation=True)
                cmds.xform("{}.cv[{}]".format(s, i), objectSpace=True, translation=[v * factor for v in p])
    return len(nodes)


@undoable
def set_volume(nodes, value):
    """0 = keeps its width, 1 = keeps its volume (as Rigify), more = exaggerated."""
    done = 0
    for c in nodes:
        if cmds.attributeQuery("VolumeKeep", node=c, exists=True):
            cmds.setAttr(c + ".VolumeKeep", float(value))
            done += 1
    return done


_BUSY = False


@contextlib.contextmanager
def _busy():
    global _BUSY
    outer, _BUSY = _BUSY, True
    try:
        yield
    finally:
        _BUSY = outer


@contextlib.contextmanager
def paused():
    """Tools that build, measure or remove rig parts work on the ordinary rig.

    The stretch is taken off before and put back afterwards. Its controls, their keys and the
    settings stay. Parts whose rig is gone by then are dropped.
    """
    if _BUSY:
        yield
        return
    with _busy():
        found = [la for la in layers() if la.built and not _foreign(la.store)
                 and not _moved_in(character.bones_of(la.root))]
        for la in found:
            la.teardown()
        try:
            yield
        finally:
            for la in found:
                if cmds.objExists(la.store):
                    refresh(la)


def remove_from_rig(rig_grp):
    """The rig group is about to be deleted: take the whole layer of its character away first."""
    rig = _long(rig_grp)
    root = character.rig_root(rig)
    for la in layers():
        if la.group.startswith(rig + "|") or (root and la.root == root):
            _need_own_file(la)
            with _busy():
                _remove(None, la)


def refresh(layer):
    """Put a layer back after the rig below it may have changed."""
    if not (layer.group and layer.root):
        layer.teardown(orphan=True)
        cmds.delete(layer.store)
        return
    known = scan(character.bones_of(layer.root))
    have = {(u.kind, u.joints[0]) for u in layer.units(known)}
    refs, state = _refs(layer.store, "keep"), layer.state
    lost = [e for e in state["units"] if (e["kind"], refs.get(e["joints"][0])) not in have]
    if lost:
        first = {refs.get(e["joints"][0]) for e in lost}
        dead = [c for (j, _p), c in layer.tweaks().items() if j in first or j is None]
        if dead:
            cmds.delete(dead)
        state["units"] = [e for e in state["units"] if e not in lost]
        for k in ("free", "attrs"):
            state[k] = [i for i in state[k] if refs.get(i[0])]
        state["limbs"] = [i for i in state["limbs"] if refs.get(i)]
        layer.state = state
    if state["units"]:
        layer.build(known)
    else:
        _drop(layer)


def _group_for(joints):
    rigs = character.rigs_of(joints)
    g = cmds.createNode("transform", name=unique_name("FreeStretch_grp"), skipSelect=True,
                        **({"parent": rigs[0]} if rigs else {}))
    g = _long(g)
    cmds.setAttr(g + ".inheritsTransform", 0)
    for a in ("translate", "rotate", "scale"):
        for x in _AXES:
            cmds.setAttr("{}.{}{}".format(g, a, x), lock=True, keyable=False, channelBox=False)
    cmds.addAttr(g, longName="active", attributeType="long", defaultValue=1)
    cmds.setAttr(g + ".active", lock=True)
    set_outliner_color(g, _COLORS["C"])
    return g


# ---------------------------------------------------------------------------
# Adding and removing parts
# ---------------------------------------------------------------------------
_MOVES = ("translateX", "translateY", "translateZ")


def _prepare(layer, u, state):
    """What a part needs besides the network: a limb that reaches, controls that may be moved."""
    from . import squash_stretch as ss

    for j in u.joints:
        c = u.ctrls.get(j) or j
        for host in (c, j):
            if get_str_attr(host, ss._CTRL_NODES):
                raise RuntimeError(T("{} already has the Squash & stretch of the FK Controls page. Remove that first, then try again.")
                                   .format(short_name(host)))

    def keep(node):
        return _refs_add(layer.store, "keep", node)

    entry = {"kind": u.kind, "side": u.side, "label": u.label, "joints": [keep(j) for j in u.joints]}
    if u.tip:
        entry["tip"] = keep(u.tip)
    if u.kind in ("arm", "leg") and not ss.has_limb_squash_stretch(u.switch):
        # softness 0: a limb that is not pulled past its length bends exactly as before
        ss.add_limb_squash_stretch(u.switch, auto_stretch_default=1.0, softness=0.0, volume=False)
        cmds.addAttr(u.switch + ".VolumeKeep", edit=True, defaultValue=1.0)
        cmds.setAttr(u.switch + ".VolumeKeep", 1.0)
        state["limbs"].append(keep(u.switch))
    for c in u.ctrls.values():
        for a in _MOVES:
            plug = c + "." + a
            if cmds.getAttr(plug, lock=True):
                try:
                    cmds.setAttr(plug, lock=False, keyable=True)
                except RuntimeError:
                    raise RuntimeError(T("{} is locked by a referenced file. Change it in the rig file itself.")
                                       .format(short_name(c)))
                state["free"].append([keep(c), a])
    if u.kind == "spine" and u.reach_ctrl and not cmds.attributeQuery("AutoStretch", node=u.reach_ctrl, exists=True):
        cmds.addAttr(u.reach_ctrl, longName="AutoStretch", niceName="Auto Stretch", attributeType="double",
                     minValue=0.0, maxValue=1.0, defaultValue=1.0, keyable=True)
        state["attrs"].append([keep(u.reach_ctrl), "AutoStretch"])
    state["units"].append(entry)


def _forget(layer, u, state):
    """Undo _prepare for one part and delete its stretch controls."""
    from . import squash_stretch as ss

    refs = _refs(layer.store, "keep")
    mine = set(u.ctrls.values())
    for item in list(state["free"]):
        c = refs.get(item[0])
        if c not in mine and c is not None:
            continue
        if c:
            plug = c + "." + item[1]
            keys = [n for n in cmds.listConnections(plug, source=True, destination=False) or []]
            if keys:
                cmds.delete([n for n in keys if cmds.objectType(n, isAType="animCurve")])
            if not _source(plug):
                cmds.setAttr(plug, 0.0)
            cmds.setAttr(plug, lock=True, keyable=False, channelBox=False)
        state["free"].remove(item)
    for i in list(state["limbs"]):
        if refs.get(i) == u.switch:
            state["limbs"].remove(i)
            if ss.has_limb_squash_stretch(u.switch):
                ss.remove_limb_squash_stretch(u.switch)
    for item in list(state["attrs"]):
        if u.kind == "spine" and refs.get(item[0]) == u.reach_ctrl:
            cmds.deleteAttr("{}.{}".format(u.reach_ctrl, item[1]))
            state["attrs"].remove(item)
    dead = [c for (j, _p), c in layer.tweaks().items() if j == u.joints[0]]
    if dead:
        cmds.delete(dead)
    state["units"] = [e for e in state["units"]
                      if not (e["kind"] == u.kind and refs.get(e["joints"][0]) == u.joints[0])]


@undoable
@sort_after
def apply(units, joints=None):
    """Add parts to the layer of their character. Returns the layer."""
    from .math_utils import ensure_matrix_nodes

    ensure_matrix_nodes()
    joints = joints or character.choose()
    _need_own_rig(joints)
    with _busy():
        return _apply(units, joints)


def _apply(units, joints):
    known = scan(joints)
    top = next(iter(character._roots(joints)))
    layer = layer_of(joints)
    fresh = layer is None
    if fresh:
        layer = Layer.create(top)
        g = _group_for(joints)
        cmds.connectAttr(g + ".message", layer.store + ".layerGroup")
    have = {u.key for u in layer.units(known)}
    new = [u for u in units if u.key not in have]
    try:
        layer.teardown()
        state = layer.state
        for u in new:
            _prepare(layer, u, state)
            layer.state = state
        layer.build(None if any(u.kind in ("arm", "leg") for u in new) else known)
        loop = _own_loop(layer)
        if loop:
            raise RuntimeError(T("{} is tied to other parts by constraints that would run in a circle. "
                                 "Nothing was changed.").format(loop))
    except Exception:
        layer.teardown()
        state = layer.state
        for u in new:
            _forget(layer, u, state)
        layer.state = state
        if state["units"]:
            layer.build()
        elif fresh:
            _drop(layer)
        raise
    return layer


def _own_loop(layer):
    """Name of a node when the new network closed a loop with something the user built, else None."""
    made = {short_name(n) for n in _refs(layer.store, "made").values()}
    loop = {short_name(p.split(".")[0]) for p in cmds.cycleCheck(all=True, list=True) or []}
    if not loop & made:
        return None
    rest = sorted(n for n in loop - made if cmds.objectType(n, isAType="transform")
                  and not cmds.objectType(n, isAType="constraint"))
    return rest[0] if rest else sorted(loop)[0]


def _drop(layer):
    g = layer.group
    if cmds.objExists(layer.store):
        cmds.delete(layer.store)
    if g and cmds.objExists(g):
        cmds.delete(g)


@undoable
def remove(units=None, layer=None, joints=None):
    """Take parts (all without `units`) out of the layer. Returns how many were removed."""
    layer = layer or layer_of(joints or character.choose())
    if layer is None:
        return 0
    _need_own_file(layer)
    _need_own_rig(character.bones_of(layer.root))
    with _busy():
        return _remove(units, layer)


def _remove(units, layer):
    known = scan(character.bones_of(layer.root))
    have = layer.units(known)
    keys = None if units is None else {u.key for u in units}
    out = [u for u in have if keys is None or u.key in keys]
    layer.teardown()
    state = layer.state
    for u in out:
        _forget(layer, u, state)
    layer.state = state
    if units is None or not state["units"]:
        _drop(layer)
    else:
        layer.build()
    return len(out)
