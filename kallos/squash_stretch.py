# -*- coding: utf-8 -*-
"""Squash & Stretch for Rigging Toolbox (Maya 2025).

Two independent tools, both fully removable:

1. Limb Squash & Stretch (FK/IK switch rigs from limb_rig.py) - "rubber hose"
   - IK Auto Stretch : IK foot/hand pulled beyond the limb length stretches the
                       thigh/calf (upper/lower arm). IK ctrl attrs: AutoStretch, StretchMax.
   - Soft IK         : Softness removes the knee/elbow pop near full extension.
   - Auto Squash     : pushing the IK ctrl closer shortens the limb instead of bending.
   - Segment Length  : UpperLength / LowerLength / Slide, Pin (knee/elbow to PV).
   - FK Length       : each FK upper/lower control gets a `Length` attribute
                       (>1 stretch, <1 squash).
   - Volume Keep     : bind joints get thinner when stretched and thicker when
                       squashed (scale = length^-0.5). Switch attr: VolumeKeep.
   Stretch is applied by scaling the *translate vector* of the child joints, so it
   works with any joint orientation (MMD joints are usually world-oriented).

2. Control Squash & Stretch (any FK control / joint, e.g. Head, Chest, Spine, Tail)
   - Control attrs: SquashStretch (1 = rest), VolumeKeep (0..1).
   - Scales the driven joint along its bone axis and the other two axes for volume.
   - Child controls are carried along so the chain stays connected.

Every created DG node is recorded on the host control so Remove restores the rig.
"""

import json

from maya import cmds

from .math_utils import (
    node_kind,
    dist,
    dot,
    ensure_matrix_nodes,
    get_str_attr,
    is_curve_control,
    joint_children,
    norm,
    parent_of,
    resolve_name,
    resolve_path,
    rot3,
    set_str_attr,
    short_name,
    sub,
    undoable,
    unique_name,
    vlen,
    world_matrix,
    world_pos,
)
from .stretch_layer import owns, paused

_AXES = "XYZ"

# Limb metadata (stored on the FK/IK switch control)
_LIMB_NODES = "rtStretchNodes"
_LIMB_REST = "rtStretchRest"
_LIMB_REST_LEN = "rtStretchRestLen"
_LIMB_VERSION = "rtStretchVersion"

# Attributes the limb S&S adds, per host (used by rebuild / remove).
_IK_CTRL_ATTRS = (
    "stretchSettings", "AutoStretch", "StretchMax", "Softness", "AutoSquash",
    "SquashMin", "UpperLength", "LowerLength", "Slide",
)
_PV_ATTRS = ("pinSettings", "Pin")
_SW_ATTRS = ("VolumeKeep",)
_FK_ATTRS = ("Length",)

# Control metadata (stored on the control or joint that owns the attributes)
_CTRL_NODES = "rtSquashNodes"
_CTRL_REST = "rtSquashRest"
_CTRL_JOINT = "rtSquashJoint"
_CTRL_AXIS = "rtSquashAxis"

# Attributes a duplicated (mirrored) control must not inherit unconnected.
TOOL_ATTRS = (
    "squashSettings", "SquashStretch", "VolumeKeep", "Length",
    _CTRL_NODES, _CTRL_REST, _CTRL_JOINT, _CTRL_AXIS,
)


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _add_double(node, name, default, mn=None, mx=None, nice=None):
    if cmds.attributeQuery(name, node=node, exists=True):
        return
    kwargs = {"longName": name, "attributeType": "double", "defaultValue": default, "keyable": True}
    if mn is not None:
        kwargs["minValue"] = mn
    if mx is not None:
        kwargs["maxValue"] = mx
    if nice:
        kwargs["niceName"] = nice
    cmds.addAttr(node, **kwargs)


def _add_separator(node, name, nice):
    if cmds.attributeQuery(name, node=node, exists=True):
        return
    cmds.addAttr(node, longName=name, niceName=nice, attributeType="enum", enumName="--------", keyable=True)
    cmds.setAttr("{}.{}".format(node, name), lock=True)


def _delete_attr(node, name):
    if node and cmds.objExists(node) and cmds.attributeQuery(name, node=node, exists=True):
        try:
            cmds.setAttr("{}.{}".format(node, name), lock=False)
        except Exception:
            pass
        try:
            cmds.deleteAttr(node, attribute=name)
        except Exception:
            pass


def _plug_free(node, attr):
    """True when node.attr (and its X/Y/Z children for compounds) is unlocked and undriven."""
    plugs = ["{}.{}".format(node, attr)]
    if attr in ("translate", "rotate", "scale"):
        plugs += ["{}.{}{}".format(node, attr, a) for a in _AXES]
    for plug in plugs:
        if not cmds.objExists(plug):
            return False
        try:
            if cmds.getAttr(plug, lock=True):
                return False
            if cmds.listConnections(plug, source=True, destination=False):
                return False
        except Exception:
            return False
    return True


def _node(ntype, name, created):
    n = cmds.createNode(node_kind(ntype), name=unique_name(name))
    created.append(n)
    return n


def _scale_vector_node(rest_vec, plug_per_axis, name, created):
    """multiplyDivide: output = rest_vec * (plugX, plugY, plugZ)."""
    md = _node("multiplyDivide", name, created)
    cmds.setAttr(md + ".operation", 1)
    cmds.setAttr(md + ".input1", rest_vec[0], rest_vec[1], rest_vec[2], type="double3")
    for a, plug in zip(_AXES, plug_per_axis):
        cmds.connectAttr(plug, "{}.input2{}".format(md, a), force=True)
    return md


def _volume_exponent(volume_plug, name, created):
    """multDoubleLinear: VolumeKeep * -0.5  (scale = length ^ exponent)."""
    mdl = _node("multDoubleLinear", name, created)
    cmds.connectAttr(volume_plug, mdl + ".input1", force=True)
    cmds.setAttr(mdl + ".input2", -0.5)
    return mdl + ".output"


def _power(base_plug, exp_plug, name, created):
    pw = _node("multiplyDivide", name, created)
    cmds.setAttr(pw + ".operation", 3)
    cmds.connectAttr(base_plug, pw + ".input1X", force=True)
    cmds.connectAttr(exp_plug, pw + ".input2X", force=True)
    return pw + ".outputX"


def bone_axis_alignment(joint, toward_pos):
    """(axis_index, alignment 0..1) of the joint-local axis closest to the bone direction."""
    m = world_matrix(joint)
    r = rot3(m)
    d = norm(sub(toward_pos, m[3][:3]))
    comps = [dot(d, r[i]) for i in range(3)]
    i = max(range(3), key=lambda k: abs(comps[k]))
    return i, abs(comps[i])


def _split(raw, owner=None):
    """Comma list -> items; stale DAG long paths are re-resolved (re-parented rigs)."""
    return [resolve_path(x, owner) if x.startswith("|") else resolve_name(x, owner) for x in (raw or "").split(",") if x]


def _meta_path(node, attr):
    return resolve_path(get_str_attr(node, attr), node)


# ---------------------------------------------------------------------------
# 1. Limb Squash & Stretch
# ---------------------------------------------------------------------------
def _limb_parts(switch_ctrl):
    if not switch_ctrl or not cmds.objExists(switch_ctrl):
        raise RuntimeError("FK/IK switch controller not found.")
    if not cmds.attributeQuery("rtFkIkSwitch", node=switch_ctrl, exists=True):
        raise RuntimeError("'{}' is not an FK/IK switch controller.".format(short_name(switch_ctrl)))

    def existing(raw):
        return [n for n in _split(raw, switch_ctrl) if cmds.objExists(n)]

    bind = existing(get_str_attr(switch_ctrl, "rtBindJoints"))
    fk_ctrls = existing(get_str_attr(switch_ctrl, "rtFkCtrls"))
    fk_joints = existing(get_str_attr(switch_ctrl, "rtFkJoints"))
    ik_joints = existing(get_str_attr(switch_ctrl, "rtIkJoints"))
    ik_ctrl = _meta_path(switch_ctrl, "rtIkCtrl")
    if len(bind) < 3 or len(fk_ctrls) < 3 or len(ik_joints) < 3 or not cmds.objExists(ik_ctrl):
        raise RuntimeError("Switch metadata is incomplete (bind / FK / IK chain missing).")

    ik_handle = _meta_path(switch_ctrl, "rtIkHandle")
    if not ik_handle or not cmds.objExists(ik_handle):
        ik_handle = None
        for h in cmds.listConnections(ik_joints[0], source=False, destination=True, type="ikHandle") or []:
            try:
                start = cmds.ikHandle(h, q=True, startJoint=True)
            except Exception:
                start = None
            if start and short_name(start) == short_name(ik_joints[0]):
                ik_handle = h
                break
    if not ik_handle:
        raise RuntimeError("Could not find the limb IK handle.")

    chains_grp = _meta_path(switch_ctrl, "rtChainsGrp")
    if not chains_grp or not cmds.objExists(chains_grp):
        chains_grp = parent_of(ik_joints[0])
    limb = get_str_attr(switch_ctrl, "rtLimbName") or short_name(switch_ctrl)
    pv_ctrl = _meta_path(switch_ctrl, "rtPvCtrl")
    if not pv_ctrl or not cmds.objExists(pv_ctrl):
        pv_ctrl = None
    return {
        "pv_ctrl": pv_ctrl,
        "bind": bind,
        "fk_ctrls": fk_ctrls,
        "fk_joints": fk_joints,
        "ik_joints": ik_joints,
        "ik_ctrl": ik_ctrl,
        "ik_handle": ik_handle,
        "chains_grp": chains_grp,
        "limb": limb,
    }


def has_limb_squash_stretch(switch_ctrl):
    return bool(get_str_attr(switch_ctrl, _LIMB_NODES))


def limb_squash_stretch_version(switch_ctrl):
    """0 = none, 1 = legacy (hard stretch measured on the ikHandle), 2 = rubber-hose network."""
    if not has_limb_squash_stretch(switch_ctrl):
        return 0
    try:
        return int(get_str_attr(switch_ctrl, _LIMB_VERSION) or 1)
    except ValueError:
        return 1


class _Net(object):
    """Tiny DG math builder. Every operand is a plug ("node.attr") or a number."""

    def __init__(self, prefix, created):
        self.prefix = prefix
        self.created = created

    def _n(self, ntype, tag):
        return _node(ntype, "{}_{}".format(self.prefix, tag), self.created)

    @staticmethod
    def _set(plug, value):
        if isinstance(value, (int, float)):
            cmds.setAttr(plug, float(value))
        else:
            cmds.connectAttr(value, plug, force=True)

    def add(self, a, b, tag):
        n = self._n("plusMinusAverage", tag)
        self._set(n + ".input1D[0]", a)
        self._set(n + ".input1D[1]", b)
        return n + ".output1D"

    def sub(self, a, b, tag):
        n = self._n("plusMinusAverage", tag)
        cmds.setAttr(n + ".operation", 2)
        self._set(n + ".input1D[0]", a)
        self._set(n + ".input1D[1]", b)
        return n + ".output1D"

    def mul(self, a, b, tag):
        n = self._n("multDoubleLinear", tag)
        self._set(n + ".input1", a)
        self._set(n + ".input2", b)
        return n + ".output"

    def div(self, a, b, tag):
        n = self._n("multiplyDivide", tag)
        cmds.setAttr(n + ".operation", 2)
        self._set(n + ".input1X", a)
        self._set(n + ".input2X", b)
        return n + ".outputX"

    def pow(self, a, b, tag):
        n = self._n("multiplyDivide", tag)
        cmds.setAttr(n + ".operation", 3)
        self._set(n + ".input1X", a)
        self._set(n + ".input2X", b)
        return n + ".outputX"

    def clamp(self, v, mn, mx, tag):
        n = self._n("clamp", tag)
        self._set(n + ".minR", mn)
        self._set(n + ".maxR", mx)
        self._set(n + ".inputR", v)
        return n + ".outputR"

    def lerp(self, a, b, w, tag):
        n = self._n("blendTwoAttr", tag)
        self._set(n + ".input[0]", a)
        self._set(n + ".input[1]", b)
        self._set(n + ".attributesBlender", w)
        return n + ".output"

    def distance(self, node_a, node_b, tag):
        n = self._n("distanceBetween", tag)
        cmds.connectAttr(node_a + ".worldMatrix[0]", n + ".inMatrix1", force=True)
        cmds.connectAttr(node_b + ".worldMatrix[0]", n + ".inMatrix2", force=True)
        return n + ".distance"


_BIG = 1.0e9
_INV_E = 0.36787944117144233  # e^-1 ; pow(_INV_E, z) == exp(-z)


def _capture_limb_values(p, switch_ctrl):
    vals = {}
    hosts = [(p["ik_ctrl"], _IK_CTRL_ATTRS), (switch_ctrl, _SW_ATTRS)]
    if p.get("pv_ctrl"):
        hosts.append((p["pv_ctrl"], _PV_ATTRS))
    for c in p["fk_ctrls"][:2]:
        hosts.append((c, _FK_ATTRS))
    for node, attrs in hosts:
        for a in attrs:
            plug = "{}.{}".format(node, a)
            if cmds.objExists(plug) and cmds.getAttr(plug, type=True) in ("double", "float", "doubleLinear"):
                vals[plug] = cmds.getAttr(plug)
    return vals


def _blend_constraint(joint, fk, ik):
    """The rotation-only parentConstraint (fk, ik) of a bone, when it remembers the rest offsets."""
    for con in dict.fromkeys(cmds.listConnections(joint + ".rotateX", source=True, destination=False,
                                                  type="parentConstraint") or []):
        targets = cmds.ls(cmds.parentConstraint(con, q=True, targetList=True) or [], long=True)
        if targets != cmds.ls([fk, ik], long=True) or len(targets) != 2:
            continue
        if cmds.listConnections(con + ".constraintTranslate", source=False, destination=True) or any(
                cmds.listConnections(con + ".constraintTranslate" + a, source=False, destination=True) for a in _AXES):
            continue
        # The offsets must place the joint on itself: compare where both chains are now.
        reach = max(vlen(cmds.getAttr("{}.target[{}].targetOffsetTranslate".format(con, i))[0]) for i in range(2))
        if reach <= 0.05 * max(vlen(cmds.getAttr(joint + ".translate")[0]), 1e-6):
            return con
    return None


@undoable
@paused()
def add_limb_squash_stretch(
    switch_ctrl,
    auto_stretch_default=1.0,
    stretch_max=10.0,
    volume=True,
    softness=None,
    rebuild=True,
):
    """Rubber-hose Squash & Stretch for an FK/IK limb rig.

    IK ctrl   : AutoStretch, StretchMax, Softness (soft IK, no pop / no jitter near
                full extension), AutoSquash + SquashMin (limb shortens instead of
                bending), UpperLength / LowerLength / Slide (per-segment length).
    PV ctrl   : Pin (knee / elbow locks onto the pole vector control).
    Switch    : VolumeKeep (thinner when stretched, fatter when squashed).
    FK ctrls  : Length.

    The stretch distance is measured to a dedicated end locator (never to the
    ikHandle itself, whose worldMatrix is read before the IK solve and made the
    stretch lag one evaluation behind -> knee wobble when shrinking back).
    `rebuild=True` upgrades an existing (legacy) setup in place, keeping values.
    """
    kept = {}
    if has_limb_squash_stretch(switch_ctrl):
        if not rebuild:
            raise RuntimeError("This limb already has Squash & Stretch. Remove it first to rebuild.")
        try:
            kept = _capture_limb_values(_limb_parts(switch_ctrl), switch_ctrl)
        except RuntimeError:
            kept = {}
        remove_limb_squash_stretch(switch_ctrl)

    p = _limb_parts(switch_ctrl)
    ensure_matrix_nodes()
    limb, ik_ctrl, pv_ctrl = p["limb"], p["ik_ctrl"], p.get("pv_ctrl")
    ik0, ik1, ik2 = p["ik_joints"][:3]
    handle = p["ik_handle"]
    created, warnings = [], []
    rest = {"translate": {}, "scale": {}}
    net = _Net(limb + "_ss", created)

    t1 = list(cmds.getAttr(ik1 + ".translate")[0])
    t2 = list(cmds.getAttr(ik2 + ".translate")[0])
    l1, l2 = vlen(t1), vlen(t2)
    L = l1 + l2
    if L < 1e-4 or l2 < 1e-6:
        raise RuntimeError("IK chain has zero length.")

    # --- Measurement transforms ---------------------------------------------
    # start: static transform at the chain root (the IK root joint itself would be
    # a cycle). end: locator riding with the ikHandle's parent (foot roll / IK ctrl).
    start = cmds.group(empty=True, name=unique_name(limb + "_ikStretch_start"))
    if p["chains_grp"]:
        start = cmds.parent(start, p["chains_grp"])[0]
    start = cmds.ls(start, long=True)[0]
    cmds.xform(start, ws=True, t=world_pos(ik0))
    created.append(start)

    handle_parent = parent_of(handle)
    end = cmds.group(empty=True, name=unique_name(limb + "_ikStretch_end"))
    if handle_parent:
        end = cmds.parent(end, handle_parent)[0]
    end = cmds.ls(end, long=True)[0]
    cmds.xform(end, ws=True, t=world_pos(handle))
    created.append(end)

    gm_rows = world_matrix(p["chains_grp"]) if p["chains_grp"] else None
    gscale0 = vlen(gm_rows[0][:3]) if gm_rows else 1.0
    d0 = dist(world_pos(ik0), world_pos(handle)) / max(gscale0, 1e-6)
    rest_ratio = min(max(d0 / L, 1e-3), 1.0)
    if softness is None:
        # Largest softness that leaves the bind pose untouched (capped at 10 %).
        softness = max(0.0, min(0.1, (1.0 - rest_ratio) * 0.95))
        softness = float(int(softness * 10000)) / 10000.0

    # --- Attributes -----------------------------------------------------------
    _add_separator(ik_ctrl, "stretchSettings", "--- Stretch ---")
    _add_double(ik_ctrl, "AutoStretch", float(auto_stretch_default), 0.0, 1.0, "Auto Stretch")
    _add_double(ik_ctrl, "StretchMax", float(stretch_max), 1.0, 100.0, "Stretch Max")
    _add_double(ik_ctrl, "Softness", float(softness), 0.0, 0.5, "Softness (Anti-Pop)")
    _add_double(ik_ctrl, "AutoSquash", 0.0, 0.0, 1.0, "Auto Squash")
    _add_double(ik_ctrl, "SquashMin", 0.3, 0.05, 1.0, "Squash Min")
    _add_double(ik_ctrl, "UpperLength", 1.0, 0.05, 20.0, "Upper Length")
    _add_double(ik_ctrl, "LowerLength", 1.0, 0.05, 20.0, "Lower Length")
    _add_double(ik_ctrl, "Slide", 0.0, -0.95, 0.95)
    _add_double(switch_ctrl, "VolumeKeep", 1.0 if volume else 0.0, 0.0, 1.0, "Volume Keep")
    if pv_ctrl:
        _add_separator(pv_ctrl, "pinSettings", "--- Pin ---")
        _add_double(pv_ctrl, "Pin", 0.0, 0.0, 1.0)
        from .limb_rig import link_knee_guard_pin

        link_knee_guard_pin(pv_ctrl)
    for c in p["fk_ctrls"][:2]:
        _add_double(c, "Length", 1.0, 0.05, 20.0)

    # --- Rig scale (so scaling the whole character never fakes a stretch) ------
    gscale = 1.0
    if p["chains_grp"]:
        try:
            dm = _node("decomposeMatrix", limb + "_ss_rigScale", created)
            cmds.connectAttr(p["chains_grp"] + ".worldMatrix[0]", dm + ".inputMatrix", force=True)
            gscale = dm + ".outputScaleX"
        except Exception:
            warnings.append("decomposeMatrix unavailable: global rig scale is not compensated.")

    dn = net.clamp(net.div(net.distance(start, end, "dist"), gscale, "distN"), 1e-4, _BIG, "distSafe")

    # --- Segment lengths (rubber hose) -------------------------------------------
    up_slide = net.clamp(net.add(1.0, ik_ctrl + ".Slide", "slideUp"), 0.05, _BIG, "slideUpC")
    lo_slide = net.clamp(
        net.add(1.0, net.mul(ik_ctrl + ".Slide", -l1 / l2, "slideLoK"), "slideLo"), 0.05, _BIG, "slideLoC"
    )
    m1 = net.mul(ik_ctrl + ".UpperLength", up_slide, "m1")
    m2 = net.mul(ik_ctrl + ".LowerLength", lo_slide, "m2")
    lc = net.add(net.mul(m1, l1, "len1"), net.mul(m2, l2, "len2"), "chainLen")

    # --- Soft IK ------------------------------------------------------------------
    s = net.clamp(net.mul(ik_ctrl + ".Softness", lc, "soft"), L * 1e-5, _BIG, "softSafe")
    da = net.sub(lc, s, "softStart")
    z = net.div(net.clamp(net.sub(dn, da, "softX"), 0.0, _BIG, "softXpos"), s, "softZ")
    ez = net.pow(_INV_E, z, "softExp")
    soft = net.add(
        net.clamp(dn, -_BIG, da, "softBase"), net.mul(s, net.sub(1.0, ez, "softOneMinus"), "softTail"), "softDist"
    )

    # --- Stretch / squash factor ------------------------------------------------------
    ratio = net.div(dn, soft, "ratio")
    f_st = net.clamp(net.lerp(1.0, ratio, ik_ctrl + ".AutoStretch", "stretchOn"), 1.0, ik_ctrl + ".StretchMax",
                     "stretchClamp")
    ref = net.mul(lc, rest_ratio, "squashRef")
    q = net.clamp(net.div(dn, ref, "squashRatio"), ik_ctrl + ".SquashMin", 1.0, "squashClamp")
    f_sq = net.lerp(1.0, q, ik_ctrl + ".AutoSquash", "squashOn")
    f = net.mul(f_st, f_sq, "factor")
    seg = [net.mul(m1, f, "seg1"), net.mul(m2, f, "seg2")]

    # --- Pin (knee / elbow to the pole vector) -------------------------------------------
    pin = pv_ctrl + ".Pin" if pv_ctrl else None
    if pin:
        d1 = net.div(net.distance(start, pv_ctrl, "pinDist1"), gscale, "pinDist1N")
        d2 = net.div(net.distance(pv_ctrl, end, "pinDist2"), gscale, "pinDist2N")
        seg = [
            net.lerp(seg[0], net.div(d1, l1, "pinSeg1"), pin, "pin1"),
            net.lerp(seg[1], net.div(d2, l2, "pinSeg2"), pin, "pin2"),
        ]

    for ij, t, sp in ((ik1, t1, seg[0]), (ik2, t2, seg[1])):
        if not _plug_free(ij, "translate"):
            warnings.append("{}: translate is locked/connected, IK stretch skipped.".format(short_name(ij)))
            continue
        md = _scale_vector_node(t, [sp] * 3, limb + "_ikStretch_" + short_name(ij), created)
        cmds.connectAttr(md + ".output", ij + ".translate", force=True)
        rest["translate"][ij] = t

    # If the limb's Mid/End bind joints were built with orientConstraint only (anti-detachment
    # default when squash_stretch=False), attach blended pointConstraints so stretch carries them.
    bind_list = p.get("bind") or []
    fk_jnts = p.get("fk_joints") or []
    ik_jnts = p.get("ik_joints") or []
    if len(bind_list) >= 3 and len(fk_jnts) >= 3 and len(ik_jnts) >= 3:
        ss_rev = None
        for idx_b in range(1, min(len(bind_list), len(fk_jnts), len(ik_jnts))):
            bj = bind_list[idx_b]
            if not _plug_free(bj, "translate"):
                continue
            rest["translate"][bj] = list(cmds.getAttr(bj + ".translate")[0])
            own = _blend_constraint(bj, fk_jnts[idx_b], ik_jnts[idx_b])
            if own:
                # The constraint that turns the bone knows its exact place on both chains (an IK
                # elbow of a straight arm never sits exactly on the modelled one).
                for a in _AXES:
                    cmds.connectAttr("{}.constraintTranslate{}".format(own, a), "{}.translate{}".format(bj, a))
                rest.setdefault("joined", []).append(bj)
                continue
            ptc = cmds.pointConstraint(
                fk_jnts[idx_b], ik_jnts[idx_b], bj, maintainOffset=True,
                name=unique_name(limb + "_ss_" + short_name(bj) + "_pointCons"),
            )[0]
            created.append(cmds.ls(ptc, long=True)[0])
            w_attrs = cmds.pointConstraint(ptc, q=True, weightAliasList=True) or []
            if len(w_attrs) >= 2:
                if ss_rev is None:
                    ss_rev = _node("reverse", limb + "_ss_fkikRev", created)
                    cmds.connectAttr(switch_ctrl + ".FK_IK_Blend", ss_rev + ".inputX", force=True)
                cmds.connectAttr(ss_rev + ".outputX", "{}.{}".format(ptc, w_attrs[0]), force=True)
                cmds.connectAttr(switch_ctrl + ".FK_IK_Blend", "{}.{}".format(ptc, w_attrs[1]), force=True)

    # --- IK handle on the soft position ------------------------------------------------------
    # handle distance = soft * stretch  (== target when fully stretching, never past
    # the chain length -> the solver never sits exactly on the straight singularity)
    if _plug_free(handle, "translate"):
        r = net.clamp(net.div(net.mul(soft, f_st, "handleDist"), dn, "handleRatio"), 0.0, 1.0, "handleRatioC")
        if pin:
            r = net.lerp(r, 1.0, pin, "handlePin")
        rest["translate"][handle] = list(cmds.getAttr(handle + ".translate")[0])
        pc = cmds.pointConstraint(start, end, handle, maintainOffset=False,
                                  name=unique_name(limb + "_ikStretch_softPC"))[0]
        created.append(cmds.ls(pc, long=True)[0])
        w_start, w_end = cmds.pointConstraint(pc, q=True, weightAliasList=True)
        inv = _node("reverse", limb + "_ss_handleRatioInv", created)
        cmds.connectAttr(r, inv + ".inputX", force=True)
        cmds.connectAttr(r, "{}.{}".format(pc, w_end), force=True)
        cmds.connectAttr(inv + ".outputX", "{}.{}".format(pc, w_start), force=True)
    else:
        warnings.append("{}: ikHandle translate is locked/connected, Soft IK disabled.".format(short_name(handle)))

    # --- FK Length -------------------------------------------------------------------------------
    fk_len_plugs = []
    for i in range(2):
        c = p["fk_ctrls"][i]
        fk_len_plugs.append(c + ".Length")
        child_off = parent_of(p["fk_ctrls"][i + 1])
        if not child_off or not _plug_free(child_off, "translate"):
            warnings.append("{}: child offset not free, FK Length skipped.".format(short_name(c)))
            continue
        t = list(cmds.getAttr(child_off + ".translate")[0])
        md = _scale_vector_node(t, [c + ".Length"] * 3, limb + "_fkLength_" + short_name(c), created)
        cmds.connectAttr(md + ".output", child_off + ".translate", force=True)
        rest["translate"][child_off] = t

    # --- Volume preservation on the bind joints ----------------------------------------------------
    if volume:
        exp_plug = _volume_exponent(switch_ctrl + ".VolumeKeep", limb + "_volume_exp", created)
        for i in range(2):
            bj, nxt = p["bind"][i], p["bind"][i + 1]
            axis, align = bone_axis_alignment(bj, world_pos(nxt))
            if align < 0.8:
                warnings.append(
                    "{}: no local axis points down the bone (alignment {:.2f}). Run "
                    "Orient Joints first for volume preservation.".format(short_name(bj), align)
                )
                continue
            perp = [a for k, a in enumerate(_AXES) if k != axis]
            if not all(_plug_free(bj, "scale" + a) for a in perp):
                warnings.append("{}: scale is locked/connected, volume skipped.".format(short_name(bj)))
                continue
            seg_len = net.lerp(fk_len_plugs[i], seg[i], switch_ctrl + ".FK_IK_Blend", "segLen" + str(i + 1))
            vol = net.clamp(_power(seg_len, exp_plug, limb + "_volume_" + short_name(bj), created),
                            0.05, 20.0, "volume" + str(i + 1))
            rest["scale"][bj] = list(cmds.getAttr(bj + ".scale")[0])
            for a in perp:
                cmds.connectAttr(vol, "{}.scale{}".format(bj, a), force=True)

    for n in (start, end):
        cmds.setAttr(n + ".visibility", 0)

    set_str_attr(switch_ctrl, _LIMB_NODES, ",".join(created))
    set_str_attr(switch_ctrl, _LIMB_REST, json.dumps(rest))
    set_str_attr(switch_ctrl, _LIMB_REST_LEN, "{},{}".format(l1, l2))
    set_str_attr(switch_ctrl, _LIMB_VERSION, "2")

    for plug, v in kept.items():
        if cmds.objExists(plug):
            try:
                cmds.setAttr(plug, v)
            except Exception:
                pass
    from .limb_rig import link_roll_limit_stretch

    link_roll_limit_stretch(ik_ctrl)
    for w in warnings:
        cmds.warning("Squash & Stretch: " + w)
    return {"switch": switch_ctrl, "nodes": len(created), "warnings": warnings,
            "softness": softness, "upgraded": bool(kept)}


@undoable
@paused()
def remove_limb_squash_stretch(switch_ctrl):
    """Delete the limb stretch network and restore rest translates / scales."""
    if not has_limb_squash_stretch(switch_ctrl):
        raise RuntimeError("This limb has no Squash & Stretch to remove.")
    nodes = [n for n in _split(get_str_attr(switch_ctrl, _LIMB_NODES), switch_ctrl) if cmds.objExists(n)]
    try:
        rest = json.loads(get_str_attr(switch_ctrl, _LIMB_REST) or "{}")
    except ValueError:
        rest = {}
    if nodes:
        cmds.delete(nodes)
    for bj in _split(",".join(rest.get("joined") or []), switch_ctrl):
        for a in _AXES:
            plug = "{}.translate{}".format(bj, a)
            for src in cmds.listConnections(plug, source=True, destination=False, plugs=True,
                                            type="parentConstraint") or []:
                cmds.disconnectAttr(src, plug)
    _restore_rest(rest, switch_ctrl)

    try:
        p = _limb_parts(switch_ctrl)
        for a in _IK_CTRL_ATTRS:
            _delete_attr(p["ik_ctrl"], a)
        from .limb_rig import link_knee_guard_pin, link_roll_limit_stretch

        link_roll_limit_stretch(p["ik_ctrl"])
        if p.get("pv_ctrl"):
            for a in _PV_ATTRS:
                _delete_attr(p["pv_ctrl"], a)
            link_knee_guard_pin(p["pv_ctrl"])
        for c in p["fk_ctrls"]:
            for a in _FK_ATTRS:
                _delete_attr(c, a)
    except RuntimeError:
        pass
    for a in _SW_ATTRS + (_LIMB_NODES, _LIMB_REST, _LIMB_REST_LEN, _LIMB_VERSION):
        _delete_attr(switch_ctrl, a)
    return len(nodes)


def match_fk_length_to_ik(switch_ctrl):
    """Set FK `Length` attrs to the current IK segment stretch (used by Snap FK -> IK)."""
    raw = get_str_attr(switch_ctrl, _LIMB_REST_LEN)
    if not raw:
        return 0
    rest_lens = [float(x) for x in raw.split(",")]
    p = _limb_parts(switch_ctrl)
    gm = world_matrix(p["chains_grp"]) if p["chains_grp"] else None
    gscale = vlen(gm[0][:3]) if gm else 1.0
    count = 0
    for i in range(2):
        plug = p["fk_ctrls"][i] + ".Length"
        if not cmds.objExists(plug) or not _plug_free(p["fk_ctrls"][i], "Length"):
            continue
        cur = dist(world_pos(p["ik_joints"][i]), world_pos(p["ik_joints"][i + 1]))
        val = cur / max(rest_lens[i] * gscale, 1e-6)
        cmds.setAttr(plug, max(0.05, min(5.0, val)))
        count += 1
    return count


def _restore_rest(rest, owner=None):
    for node, t in (rest.get("translate") or {}).items():
        node = resolve_path(node, owner) if node.startswith("|") else node
        if cmds.objExists(node) and _plug_free(node, "translate"):
            try:
                cmds.setAttr(node + ".translate", t[0], t[1], t[2], type="double3")
            except Exception:
                pass
    for node, s in (rest.get("scale") or {}).items():
        node = resolve_path(node, owner) if node.startswith("|") else node
        if not cmds.objExists(node):
            continue
        for a, v in zip(_AXES, s):
            if _plug_free(node, "scale" + a):
                try:
                    cmds.setAttr("{}.scale{}".format(node, a), v)
                except Exception:
                    pass


# ---------------------------------------------------------------------------
# 2. Control Squash & Stretch (Head / Chest / Spine / Tail / props ...)
# ---------------------------------------------------------------------------
def _resolve_joint_from_constraint(cons):
    for attr in ("constraintRotateX", "constraintTranslateX"):
        for dn in cmds.listConnections(cons + "." + attr, source=False, destination=True) or []:
            if cmds.nodeType(dn) == "pairBlend":
                for pb_dst in cmds.listConnections(dn + ".outRotateX", source=False, destination=True) or []:
                    if cmds.nodeType(pb_dst) == "joint":
                        return cmds.ls(pb_dst, long=True)[0]
            elif cmds.nodeType(dn) == "joint":
                return cmds.ls(dn, long=True)[0]
    return None


def driven_joint_of_control(ctrl):
    """Joint driven by `ctrl` through a parentConstraint (or rtDrivenJoint metadata)."""
    for cons in dict.fromkeys(
        cmds.listConnections(ctrl, source=False, destination=True, type="parentConstraint") or []
    ):
        try:
            targets = cmds.parentConstraint(cons, q=True, targetList=True) or []
        except Exception:
            targets = []
        if short_name(ctrl) not in [short_name(t) for t in targets]:
            continue
        j = _resolve_joint_from_constraint(cons)
        if j:
            return j
    name = get_str_attr(ctrl, "rtDrivenJoint")
    if name:
        cands = cmds.ls(name, long=True, type="joint") or []
        if len(cands) == 1:
            return cands[0]
    return None


def _auto_axis(joint, fallback="Y"):
    helpers = ("twist", "helper", "weight", "deform", "mojiri", "cancel")
    kids = sorted(
        joint_children(joint),
        key=lambda k: 1 if any(h in short_name(k).lower() for h in helpers) else 0,
    )
    for k in kids:
        t = cmds.getAttr(k + ".translate")[0]
        if vlen(t) > 1e-4:
            return max(range(3), key=lambda i: abs(t[i]))
    return _AXES.index(fallback)


def _control_for_joint(joint):
    from .orient_fk import find_existing_control_for_joint

    return find_existing_control_for_joint(joint)


@undoable
@paused()
def add_squash_stretch(nodes=None, axis="auto", volume=1.0, propagate_children=True):
    """Add SquashStretch / VolumeKeep attrs to selected controls (or joints).

    axis: 'auto' (bone direction from the first child joint), or 'X' / 'Y' / 'Z'.
    """
    sel = nodes or cmds.ls(selection=True, long=True, transforms=True) or []
    if not sel:
        raise RuntimeError("Select FK controls (or joints) to add Squash & Stretch.")

    report = {"added": [], "skipped": [], "warnings": []}
    for n in sel:
        n = (cmds.ls(n, long=True) or [n])[0]
        if cmds.nodeType(n) == "joint" and not is_curve_control(n):
            joint = n
            ctrl = _control_for_joint(n)
        elif is_curve_control(n):
            ctrl = n
            joint = driven_joint_of_control(n)
            if not joint:
                report["skipped"].append((short_name(n), "no driven joint found"))
                continue
        else:
            report["skipped"].append((short_name(n), "not a control or joint"))
            continue
        host = ctrl or joint

        if cmds.attributeQuery("rtFkIkMember", node=host, exists=True):
            report["skipped"].append((short_name(host), "FK/IK limb control: use Limb Squash & Stretch"))
            continue
        if get_str_attr(host, _CTRL_NODES):
            report["skipped"].append((short_name(host), "already has Squash & Stretch"))
            continue
        if owns(joint):
            report["skipped"].append((short_name(host), "this part already stretches (Squash & Stretch page)"))
            continue
        if not _plug_free(joint, "scale"):
            report["skipped"].append(
                (short_name(joint), "joint scale is locked/connected (scale constraint?)")
            )
            continue

        ax = _auto_axis(joint) if axis == "auto" else _AXES.index(axis.upper())
        created = []
        rest = {"translate": {}, "scale": {joint: list(cmds.getAttr(joint + ".scale")[0])}}

        _add_separator(host, "squashSettings", "--- Squash & Stretch ---")
        _add_double(host, "SquashStretch", 1.0, 0.05, 10.0, "Squash Stretch")
        _add_double(host, "VolumeKeep", float(volume), 0.0, 1.0, "Volume Keep")

        base = short_name(joint)
        length_plug = host + ".SquashStretch"
        exp_plug = _volume_exponent(host + ".VolumeKeep", base + "_squash_exp", created)
        vol_plug = _power(length_plug, exp_plug, base + "_squash_vol", created)
        per_axis = [length_plug if k == ax else vol_plug for k in range(3)]
        for a, plug in zip(_AXES, per_axis):
            cmds.connectAttr(plug, "{}.scale{}".format(joint, a), force=True)

        # Carry child controls along. Their offsets live in the control's space, which
        # matches the joint's space for controls made by this toolbox.
        if ctrl and propagate_children:
            rc, rj = rot3(world_matrix(ctrl)), rot3(world_matrix(joint))
            if all(dot(rc[i], rj[i]) > 0.98 for i in range(3)):
                for child in cmds.listRelatives(ctrl, children=True, type="transform", fullPath=True) or []:
                    grand = cmds.listRelatives(child, children=True, type="transform", fullPath=True) or []
                    if not any(is_curve_control(g) for g in grand):
                        continue
                    if not _plug_free(child, "translate"):
                        continue
                    t = list(cmds.getAttr(child + ".translate")[0])
                    md = _scale_vector_node(t, per_axis, base + "_squash_child", created)
                    cmds.connectAttr(md + ".output", child + ".translate", force=True)
                    rest["translate"][child] = t
            else:
                report["warnings"].append(
                    "{}: control axes differ from the joint, child controls not carried.".format(
                        short_name(ctrl)
                    )
                )

        set_str_attr(host, _CTRL_NODES, ",".join(created))
        set_str_attr(host, _CTRL_REST, json.dumps(rest))
        set_str_attr(host, _CTRL_JOINT, joint)
        set_str_attr(host, _CTRL_AXIS, _AXES[ax])
        report["added"].append((short_name(host), _AXES[ax]))

    if not report["added"]:
        reasons = "; ".join("{} ({})".format(a, b) for a, b in report["skipped"][:5])
        raise RuntimeError("No Squash & Stretch added. " + reasons)
    for w in report["warnings"]:
        cmds.warning("Squash & Stretch: " + w)
    return report


@undoable
@paused()
def remove_squash_stretch(nodes=None):
    """Remove control Squash & Stretch from selected controls (or their joints)."""
    sel = nodes or cmds.ls(selection=True, long=True, transforms=True) or []
    if not sel:
        raise RuntimeError("Select controls with Squash & Stretch.")
    removed = 0
    for n in sel:
        host = n
        if not get_str_attr(host, _CTRL_NODES) and cmds.nodeType(n) == "joint":
            host = _control_for_joint(n) or n
        if not get_str_attr(host, _CTRL_NODES):
            continue
        nodes_ = [x for x in _split(get_str_attr(host, _CTRL_NODES), host) if cmds.objExists(x)]
        try:
            rest = json.loads(get_str_attr(host, _CTRL_REST) or "{}")
        except ValueError:
            rest = {}
        if nodes_:
            cmds.delete(nodes_)
        _restore_rest(rest, host)
        for a in TOOL_ATTRS:
            if a != "Length":
                _delete_attr(host, a)
        removed += 1
    if not removed:
        raise RuntimeError("None of the selected nodes have control Squash & Stretch.")
    return removed


def control_squash_settings(node):
    """Return (axis, volume) if node carries control Squash & Stretch, else None."""
    if not get_str_attr(node, _CTRL_NODES):
        return None
    vol = 1.0
    if cmds.attributeQuery("VolumeKeep", node=node, exists=True):
        try:
            vol = float(cmds.getAttr(node + ".VolumeKeep"))
        except Exception:
            pass
    return get_str_attr(node, _CTRL_AXIS, "auto") or "auto", vol
