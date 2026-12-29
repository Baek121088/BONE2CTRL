# -*- coding: utf-8 -*-
"""Joint Orientation (Skin-Safe & Connection-Safe) and FK Control Creation.

Key safety guarantees:
- Skin-Safe Orient: Automatically updates connected `skinCluster.bindPreMatrix`
  and `dagPose` bind matrices using `B_new = B_old * W_old * inv(W_new)` so
  already-skinned MMD meshes stay 100% undeformed (`max vertex delta == 0`)
  when joint axes are re-oriented!
- Connection-Safe Orient: Automatically skips joints whose rotate/jointOrient
  channels are locked or driven by expressions/constraints (e.g. MMD twist
  bones like `LowerArmTwist_01_L`) and compensates unlocked translate/orient
  cleanly without ever throwing `setAttr locked or connected` errors!
- Anti-Overlap FK Creation: Automatically skips joints already driven by FK/IK
  rigs or existing standalone controls.
"""

from maya import cmds
import maya.api.OpenMaya as om

from . import side_colors
from .math_utils import (
    EPS,
    IDENT3,
    IDENT4,
    bone_length,
    build_orient,
    collect_joints,
    compose,
    euler_to_matrix,
    euler_xyz,
    flat,
    get_str_attr,
    has_token,
    inv4,
    is_curve_control,
    joint_children,
    make_curve,
    mat_mul,
    nodes_with_attr,
    parent_of,
    resolve_path_list,
    rot3,
    rows,
    rx,
    ry,
    rz,
    selected_joints,
    set_curve_color,
    set_curve_width,
    short_name,
    sub,
    transpose3,
    undoable,
    unique_name,
    vlen,
    world_matrix,
)
from .layers import sort_after
from .stretch_layer import paused


# ---------------------------------------------------------------------------
# Connection & Skin-Safe Helpers
# ---------------------------------------------------------------------------
def _is_plug_writable(node, attr):
    plug = "{}.{}".format(node, attr)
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


def _is_joint_orientable(j):
    """True if jointOrient and rotate channels can be safely modified."""
    for ax in "XYZ":
        if not _is_plug_writable(j, "jointOrient" + ax):
            return False
        if not _is_plug_writable(j, "rotate" + ax):
            return False
    return True


def _collect_skin_bindings(joints):
    """Snapshot `(skinCluster, logical_index, B_old_4x4, W_old_4x4)` for all affected joints."""
    snapshots = []
    seen = set()
    # Include affected joints AND all their descendant joints (in case a child shifts slightly)
    check_joints = set(joints)
    for j in joints:
        for d in cmds.listRelatives(j, allDescendents=True, type="joint", fullPath=True) or []:
            check_joints.add(d)

    for j in check_joints:
        conns = (
            cmds.listConnections(
                j + ".worldMatrix[0]",
                source=False,
                destination=True,
                plugs=True,
                type="skinCluster",
            )
            or []
        )
        if not conns:
            continue
        w_old = world_matrix(j)
        for dst_plug in conns:
            # dst_plug looks like "skin_character.matrix[42]"
            if ".matrix[" not in dst_plug:
                continue
            sc = dst_plug.split(".")[0]
            try:
                idx = int(dst_plug.split(".matrix[")[1].split("]")[0])
            except Exception:
                continue
            key = (sc, idx)
            if key in seen:
                continue
            seen.add(key)
            bpm_plug = "{}.bindPreMatrix[{}]".format(sc, idx)
            # Skip if bindPreMatrix is externally driven by a connection
            if cmds.listConnections(bpm_plug, source=True, destination=False):
                continue
            try:
                b_old = rows(cmds.getAttr(bpm_plug))
                snapshots.append((j, sc, idx, bpm_plug, b_old, w_old))
            except Exception:
                pass
    return snapshots


def _restore_skin_bindings(snapshots):
    """Update skinCluster.bindPreMatrix so `B_new * W_new == B_old * W_old` (zero mesh deformation!)."""
    updated = 0
    for j, sc, idx, bpm_plug, b_old, w_old in snapshots:
        if not cmds.objExists(j) or not cmds.objExists(bpm_plug):
            continue
        w_new = world_matrix(j)
        # B_new = B_old * W_old * inv(W_new)  (Maya row-vector convention)
        b_new = mat_mul(mat_mul(b_old, w_old), inv4(w_new))
        try:
            cmds.setAttr(bpm_plug, flat(b_new), type="matrix")
            updated += 1
        except Exception:
            pass

        # Keep the joint's stored bind matrix consistent with the new bindPreMatrix.
        # (`joint.bindPose` feeds dagPose.worldMatrix; it equals inverse(bindPreMatrix).)
        try:
            bp_plug = j + ".bindPose"
            if cmds.objExists(bp_plug) and not cmds.getAttr(bp_plug, lock=True):
                cmds.setAttr(bp_plug, flat(inv4(b_new)), type="matrix")
        except Exception:
            pass
    return updated


def _set_joint_local(j, local, strict_rotate=True):
    """Write local matrix as translate + jointOrient (skips any locked/connected attrs safely).

    Joint local rotation is RO * R * JO (row-vector). In strict mode RO and R are zeroed so
    JO = L. When rotate is driven (expression/constraint twist bones) we keep the current
    RO and R and solve JO = inv(RO * R) * L, so the joint's world pose is preserved exactly
    instead of receiving the driven rotation twice.
    """
    t = local[3][:3]
    rl = rot3(local)
    if not strict_rotate:
        try:
            r_cur = euler_to_matrix(
                cmds.getAttr(j + ".rotate")[0], cmds.getAttr(j + ".rotateOrder")
            )
            ra_cur = euler_to_matrix(cmds.getAttr(j + ".rotateAxis")[0], 0)
            pre = mat_mul(ra_cur, r_cur)
            rl = mat_mul(transpose3(pre), rl)
        except Exception:
            pass
    e = euler_xyz(rl)
    for ax, v in zip("XYZ", t):
        if _is_plug_writable(j, "translate" + ax):
            cmds.setAttr("{}.translate{}".format(j, ax), v)
    if strict_rotate:
        for ax in "XYZ":
            if _is_plug_writable(j, "rotate" + ax):
                cmds.setAttr("{}.rotate{}".format(j, ax), 0.0)
            if _is_plug_writable(j, "rotateAxis" + ax):
                cmds.setAttr("{}.rotateAxis{}".format(j, ax), 0.0)
    for ax, v in zip("XYZ", e):
        if _is_plug_writable(j, "jointOrient" + ax):
            cmds.setAttr("{}.jointOrient{}".format(j, ax), v)


def _apply_world(targets, snap, rots, keep):
    """Apply new world rotations (positions kept), safely restore out-of-scope children."""
    for j in targets:
        par = parent_of(j)
        pw = world_matrix(par) if par else IDENT4
        _set_joint_local(j, mat_mul(compose(rots[j], snap[j][3][:3]), inv4(pw)), strict_rotate=True)
    for c, w in keep.items():
        par = parent_of(c)
        pw = world_matrix(par) if par else IDENT4
        if cmds.objectType(c) == "joint":
            # For expression-driven twist children, only compensate translate & jointOrient
            # without touching connected rotate channels!
            _set_joint_local(c, mat_mul(w, inv4(pw)), strict_rotate=_is_joint_orientable(c))
        else:
            try:
                if all(_is_plug_writable(c, a) for a in ("translateX", "rotateX")):
                    cmds.xform(c, ws=True, m=flat(w))
            except Exception:
                pass


def _reorient(all_targets, compute, preserve_skin=True):
    """Reorient writable joints safely while skipping locked/connected joints and preserving skinning."""
    targets = []
    skipped = []
    for j in all_targets:
        if _is_joint_orientable(j):
            targets.append(j)
        else:
            skipped.append(j)

    if not targets:
        raise RuntimeError(
            "All selected joints have locked or connected rotate/jointOrient channels "
            "(e.g. driven by constraints or expressions)."
        )

    skin_snaps = _collect_skin_bindings(targets) if preserve_skin else []

    tset = set(targets)
    snap = {j: world_matrix(j) for j in targets}
    keep = {}
    for j in targets:
        for c in (
            cmds.listRelatives(j, children=True, type="transform", fullPath=True) or []
        ):
            if c not in tset and not cmds.objectType(c, isAType="constraint"):
                keep[c] = world_matrix(c)

    rots = compute(targets, snap)
    _apply_world(targets, snap, rots, keep)

    skin_updated = _restore_skin_bindings(skin_snaps) if preserve_skin else 0
    return {
        "oriented": len(targets),
        "skipped": len(skipped),
        "skin_updated": skin_updated,
    }


def _parent_rot(j, rots):
    par = parent_of(j)
    if par is None:
        return None
    return rots[par] if par in rots else rot3(world_matrix(par))


def _aim_vector(j, snap):
    pos = snap[j][3][:3]
    # Prefer non-helper direct child joint with significant length
    children = joint_children(j)
    # Sort so main limb child (not twist/helper) is picked first when multiple children exist
    def _child_priority(k):
        low = short_name(k).lower()
        is_helper = any(t in low for t in ("twist", "helper", "weight", "deform", "mojiri"))
        kp = (snap[k] if k in snap else world_matrix(k))[3][:3]
        return (1 if is_helper else 0, -vlen(sub(kp, pos)))

    children.sort(key=_child_priority)
    for k in children:
        kp = (snap[k] if k in snap else world_matrix(k))[3][:3]
        d = sub(kp, pos)
        if vlen(d) > EPS:
            return d
    return None


@undoable
@paused()
def orient_joints(primary, secondary, up, hierarchy=True, preserve_skin=True):
    """primary / secondary / up = ('X'|'Y'|'Z', +1|-1)."""
    ax = {"X": 0, "Y": 1, "Z": 2}
    pi, si = ax[primary[0]], ax[secondary[0]]
    if pi == si:
        raise RuntimeError("Primary and Secondary axes must differ.")
    up_vec = [0.0, 0.0, 0.0]
    up_vec[ax[up[0]]] = float(up[1])
    prim, sec = (pi, primary[1]), (si, secondary[1])
    stat = {"fallback": 0}

    def compute(targets, snap):
        rots, ups = {}, {}
        for j in targets:
            aim = _aim_vector(j, snap)
            if aim is None:
                pr = _parent_rot(j, rots)
                rots[j] = pr if pr is not None else rot3(snap[j])
                continue
            fb = ups.get(parent_of(j))
            rots[j], ups[j], fell = build_orient(aim, prim, sec, up_vec, fb)
            stat["fallback"] += int(fell)
        return rots

    targets = collect_joints(selected_joints(), hierarchy)
    res = _reorient(targets, compute, preserve_skin=preserve_skin)
    if stat["fallback"]:
        cmds.warning(
            "{} joints parallel to the Up axis used the parent Up direction.".format(
                stat["fallback"]
            )
        )
    return res


@undoable
@paused()
def orient_to_world(hierarchy=True, preserve_skin=True):
    targets = collect_joints(selected_joints(), hierarchy)
    return _reorient(
        targets,
        lambda ts, snap: {j: [r[:] for r in IDENT3] for j in ts},
        preserve_skin=preserve_skin,
    )


@undoable
@paused()
def tweak(rx_deg, ry_deg, rz_deg, sign=1, preserve_skin=True):
    """Rotate local axes of selected joints (children, world pose, and skinning preserved)."""
    if not (rx_deg or ry_deg or rz_deg):
        raise RuntimeError("Tweak values are all zero.")
    rt = mat_mul(mat_mul(rx(sign * rx_deg), ry(sign * ry_deg)), rz(sign * rz_deg))
    targets = collect_joints(selected_joints(), False)
    return _reorient(
        targets,
        lambda ts, snap: {j: mat_mul(rt, rot3(snap[j])) for j in ts},
        preserve_skin=preserve_skin,
    )


@undoable
def set_axis_display(state, hierarchy=True):
    targets = collect_joints(selected_joints(), hierarchy)
    for j in targets:
        cmds.setAttr(j + ".displayLocalAxis", bool(state))
    return len(targets)


# ---------------------------------------------------------------------------
# Rig-Aware Overlap Detection Helpers (shared with limb_rig.py)
# ---------------------------------------------------------------------------
def get_fkik_driven_joints():
    """Return set of long joint paths currently driven by any RiggingToolbox FK/IK switch (limbs and spine)."""
    driven = set()
    for mark, attr in (("rtFkIkSwitch", "rtBindJoints"), ("rtSpineSwitch", "rtSpineJoints")):
        for n in nodes_with_attr(mark):
            for j in resolve_path_list(get_str_attr(n, attr), n):
                if cmds.objExists(j):
                    for jl in cmds.ls(j, long=True) or []:
                        driven.add(jl)
    return driven


def find_existing_control_for_joint(joint):
    """Return existing curve control driving `joint` via parentConstraint or orientConstraint (or None)."""
    conns = []
    for ctype in ("parentConstraint", "orientConstraint"):
        conns += cmds.listConnections(joint, source=True, destination=False, type=ctype) or []
    pbs = cmds.listConnections(joint, source=True, destination=False, type="pairBlend") or []
    for pb in pbs:
        for ctype in ("parentConstraint", "orientConstraint"):
            conns += cmds.listConnections(pb, source=True, destination=False, type=ctype) or []

    for cons in dict.fromkeys(conns):
        try:
            ctype = cmds.nodeType(cons)
            if ctype == "orientConstraint":
                targets = cmds.orientConstraint(cons, q=True, targetList=True) or []
            else:
                targets = cmds.parentConstraint(cons, q=True, targetList=True) or []
        except Exception:
            targets = []
        for t in targets:
            for tl in cmds.ls(t, long=True) or []:
                if is_curve_control(tl):
                    return tl
    return None


# connections that only store or show a joint
_IDLE_TYPES = ("dagPose", "objectSet", "displayLayer", "nodeGraphEditorInfo", "hyperLayout", "hyperGraphInfo")


def _weighted_joints(clusters):
    """Joints that really move points of these skinClusters. A cluster that cannot be read counts with all its joints."""
    import maya.api.OpenMayaAnim as oma

    found = set()
    for sc in clusters:
        paths = cmds.ls(cmds.skinCluster(sc, q=True, influence=True) or [], long=True)
        try:
            fn = oma.MFnSkinCluster(om.MSelectionList().add(sc).getDependNode(0))
            paths = [p.fullPathName() for p in fn.influenceObjects()]
            moved = set()
            for shape in cmds.skinCluster(sc, q=True, geometry=True):
                dag = om.MSelectionList().add(shape).getDagPath(0)
                comp = om.MFnSingleIndexedComponent().create(om.MFn.kMeshVertComponent)
                om.MFnSingleIndexedComponent(comp).setCompleteData(om.MFnMesh(dag).numVertices)
                weights, count = fn.getWeights(dag, comp)
                weights = list(weights)
                moved.update(p for i, p in enumerate(paths) if max(weights[i::count] or [0.0]) > 1e-4)
        except Exception:
            moved = paths  # not a mesh
        found.update(moved)
    return found


def _drives_something(j):
    """True if another node follows the joint: a constraint, an IK handle, an expression ..."""
    pairs = cmds.listConnections(j, source=False, destination=True, plugs=True, connections=True) or []
    for src, dst in zip(pairs[::2], pairs[1::2]):
        node, attr = dst.split(".", 1)
        kind = cmds.nodeType(node)
        if src.endswith(".message") or kind in _IDLE_TYPES or kind == "skinCluster" or attr == "inverseScale":
            continue
        if cmds.objectType(node, isAType="constraint") and not attr.startswith("target["):
            continue  # it drives the joint, not the other way round
        return True
    return False


def joints_without_effect(joints):
    """Those of `joints` that move nothing, neither themselves nor through the joints below them: the last joint of a
    hair or skirt chain often only marks where the bone ends. Empty for a skeleton without skinning."""
    tree = set(joints)
    for j in joints:
        tree.update(cmds.listRelatives(j, allDescendents=True, type="joint", fullPath=True) or [])
    roots = {"|".join(j.split("|")[:2]) for j in tree}
    skeleton = set(tree)
    for r in roots:
        skeleton.update(cmds.listRelatives(r, allDescendents=True, type="joint", fullPath=True) or [])
    clusters = cmds.listConnections(sorted(skeleton), source=False, destination=True, type="skinCluster") or []
    live = _weighted_joints(dict.fromkeys(clusters)) & skeleton
    if not live:
        return set()
    live &= tree
    for j in tree - live:
        kids = cmds.listRelatives(j, children=True, type="transform", fullPath=True) or []
        kids = [k for k in kids if cmds.nodeType(k) == "transform"]
        if kids and cmds.listRelatives(kids, allDescendents=True, type="shape") or _drives_something(j):
            live.add(j)
    useful = set()
    for j in live:
        while j and j not in useful:
            useful.add(j)
            j = j.rpartition("|")[0]
    return set(joints) - useful


def _parent_offset(joint):
    """The plug that drives the offset parent matrix of a joint, or ""."""
    plug = joint + ".offsetParentMatrix"
    if not cmds.objExists(plug):
        return ""
    return (cmds.listConnections(plug, source=True, destination=False, plugs=True, skipConversionNodes=True) or [""])[0]


def _swing_group(joint, parent, swing, dest, name, follow, cons_grp):
    """A group that turns as the joint would: the control then rides on Skirt Follow instead of cancelling it.

    A joint is local * offset matrix * parent. The first group is the parent, the second one adds the offset matrix.
    """
    space = cmds.ls(cmds.group(empty=True, name=unique_name(name + "_space"), parent=dest), long=True)[0]
    if parent is not None:
        cmds.matchTransform(space, parent, position=True, rotation=True)
        if follow:
            cons = cmds.parentConstraint(parent, space, maintainOffset=False)[0]
            cmds.parent(cons, cons_grp)
    turn = cmds.ls(cmds.group(empty=True, name=unique_name(name + "_swing"), parent=space), long=True)[0]
    cmds.connectAttr(swing, turn + ".offsetParentMatrix")
    return turn


def is_fk_driven(joint, plug):
    """True if this channel follows an FK control that create_controls made."""
    source = cmds.listConnections(plug, source=True, destination=False) or []
    if not source or cmds.nodeType(source[0]) not in ("parentConstraint", "scaleConstraint"):
        return False
    ctrl = find_existing_control_for_joint(joint)
    return bool(ctrl) and get_str_attr(ctrl, "rtControlRole", "") == "FK"


def ride_on(joint, swing):
    """The FK control of this joint now turns with `swing`, the plug that drives the offset matrix of the joint."""
    ctrl = find_existing_control_for_joint(joint)
    if not ctrl or get_str_attr(ctrl, "rtControlRole", "") != "FK":
        return
    off, pj = ctrl.rpartition("|")[0], parent_of(joint)
    if not off.endswith("_offset") or not cmds.objExists(off):
        return
    dest = off.rpartition("|")[0]
    if dest.endswith("_swing"):  # from an earlier build that was removed
        cmds.connectAttr(swing, dest + ".offsetParentMatrix", force=True)
        return
    old = [n for n in cmds.listConnections(off, source=True, destination=False, type="parentConstraint") or []]
    group = (cmds.listRelatives(old[0], parent=True, fullPath=True) or [None])[0] if old else None
    space = pj if pj is not None else dest
    here = om.MMatrix(cmds.getAttr(off + ".worldMatrix[0]")) * om.MMatrix(cmds.getAttr(space + ".worldInverseMatrix[0]"))
    if old:
        cmds.delete(list(dict.fromkeys(old)))
    turn = _swing_group(joint, pj, swing, dest, short_name(ctrl), bool(old), group)
    off = cmds.ls(cmds.parent(off, turn)[0], long=True)[0]
    cmds.xform(off, matrix=list(here), objectSpace=True)


@undoable
@sort_after
@paused()
def create_controls(
    shape="Circle",
    normal="X",
    size=1.0,
    left_tok="_L, L_, hidari",
    right_tok="_R, R_, migi",
    col_left=side_colors.LEFT,
    col_mid=side_colors.CENTER,
    col_right=side_colors.RIGHT,
    hierarchy=True,
    follow_parent=True,
    scale_constraint=False,
    line_width=2.0,
    skip_fkik=True,
    skip_existing=True,
    skip_idle=False,
    joints=None,
):
    """Create FK controls for selected joints, safely skipping FK/IK or already-controlled joints.

    `skip_idle`: also leave out joints that move nothing, unless only such joints are selected.
    `joints`: work on these (long names) instead of the selection."""
    chosen = list(joints) if joints is not None else selected_joints()
    all_targets = collect_joints(chosen, hierarchy)
    idle = joints_without_effect(all_targets) if skip_idle else set()
    if idle.issuperset(chosen):
        idle = set()
    fkik_joints = get_fkik_driven_joints() if skip_fkik else set()

    from . import part_sense

    sides = part_sense.sides(all_targets)
    targets = []
    skipped_fkik = 0
    skipped_existing = 0
    skipped_idle = 0
    for j in all_targets:
        if skip_fkik and j in fkik_joints:
            skipped_fkik += 1
            continue
        if skip_existing and find_existing_control_for_joint(j) is not None:
            skipped_existing += 1
            continue
        if j in idle:
            skipped_idle += 1
            continue
        targets.append(j)

    if not targets:
        raise RuntimeError(
            "No eligible joints left to create FK controls (skipped {} FK/IK, {} existing, {} that move nothing).".format(
                skipped_fkik, skipped_existing, skipped_idle
            )
        )

    root = short_name(targets[0])
    ctrl_grp = cmds.ls(
        cmds.group(empty=True, name=unique_name(root + "_FK_controls_grp")), long=True
    )[0]
    cons_grp = cmds.ls(
        cmds.group(empty=True, name=unique_name(root + "_FK_constraints_grp")), long=True
    )[0]
    cmds.setAttr(cons_grp + ".visibility", 0)
    ctrl_of, made = {}, []
    swings = {j: _parent_offset(j) for j in targets}  # Skirt Follow turns a bone through its offset matrix

    for j in targets:
        short = short_name(j)
        radius = max(bone_length(j) * 0.35, 1e-3) * size
        cname = unique_name(short + "_ctrl")
        ctrl = cmds.rename(make_curve(shape, normal, radius), cname)
        off = cmds.ls(
            cmds.group(empty=True, name=unique_name(cname + "_offset")), long=True
        )[0]
        cmds.matchTransform(off, j, position=True, rotation=True)
        ctrl = cmds.ls(cmds.parent(ctrl, off, relative=True)[0], long=True)[0]
        pj = parent_of(j)
        dest = ctrl_of[pj] if pj in ctrl_of else ctrl_grp
        if swings[j]:
            dest = _swing_group(j, pj, swings[j], dest, cname, pj not in ctrl_of, cons_grp)
        off = cmds.ls(cmds.parent(off, dest)[0], long=True)[0]
        ctrl = off + "|" + ctrl.split("|")[-1]
        ctrl_of[j] = ctrl
        made.append((j, ctrl, off, pj))

        if has_token(short, left_tok) or not has_token(short, right_tok) and sides.get(j) == "L":
            rgb = col_left
        elif has_token(short, right_tok) or sides.get(j) == "R":
            rgb = col_right
        else:
            rgb = col_mid
        set_curve_color(ctrl, rgb)
        if line_width and line_width > 0:
            set_curve_width(ctrl, line_width)

        cmds.addAttr(ctrl, longName="rtControlRole", dataType="string")
        cmds.setAttr(ctrl + ".rtControlRole", "FK", type="string")
        cmds.addAttr(ctrl, longName="rtDrivenJoint", dataType="string")
        cmds.setAttr(ctrl + ".rtDrivenJoint", short, type="string")

        cmds.setAttr(ctrl + ".visibility", lock=True, keyable=False, channelBox=False)

    for j, ctrl, off, pj in made:
        nodes = [cmds.parentConstraint(ctrl, j, maintainOffset=True)[0]]
        if scale_constraint:
            nodes.append(cmds.scaleConstraint(ctrl, j, maintainOffset=True)[0])
        if follow_parent and pj is not None and pj not in ctrl_of and not swings[j]:
            nodes.append(cmds.parentConstraint(pj, off, maintainOffset=True)[0])
        for n in nodes:
            cmds.parent(n, cons_grp)

    cmds.select([c for _, c, _, _ in made], replace=True)
    return {
        "created": len(made),
        "skipped_fkik": skipped_fkik,
        "skipped_existing": skipped_existing,
        "skipped_idle": skipped_idle,
        "controls_grp": ctrl_grp,
    }


@undoable
def change_controls_color(rgb):
    sel = cmds.ls(selection=True, long=True, transforms=True) or []
    if not sel:
        raise RuntimeError("Select controls to recolor.")
    for n in sel:
        set_curve_color(n, rgb)
    return len(sel)
