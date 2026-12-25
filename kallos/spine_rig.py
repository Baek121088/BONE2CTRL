"""Spine (waist -> chest) FK/IK rig with automatic diagnosis.

Detection engine (no fixed names needed)
  1. Structure: chest = lowest common ancestor of both arms, pelvis = of both legs,
     waist = of chest and pelvis. The spine chain is every joint on the path from the
     waist down to the chest. Works for MMD (腰 > 上半身 > 上半身2, 下半身 beside it),
     Mixamo / standard (Hips > Spine > Spine1 > Spine2) and renamed skeletons.
  2. Names: `.namae` MMD metadata and common chest / pelvis names when arms or legs
     cannot be detected.

Rig
  Hips_ctrl (waist; reuses an existing Orient+FK control when there is one)
  Pelvis_ctrl (turns the buttocks and legs only, the spine stays)
  FK: one control per spine joint (reuses existing Orient+FK controls when all exist)
  IK: spline IK with advanced twist, Chest_IK_ctrl (move + rotate, FollowHips 0..1)
      and Mid_IK_ctrl (move, rides halfway between hips and chest)
  Switch_ctrl.FK_IK_Blend blends the bind joints between FK and IK (rotation only).
"""

import math

from maya import cmds
import maya.api.OpenMaya as om

from . import limb_rig as lr
from .math_utils import (
    add,
    dist,
    dot,
    make_curve,
    mul_s,
    norm,
    parent_of,
    set_curve_color,
    set_curve_width,
    set_outliner_color,
    short_name,
    sub,
    undoable,
    unique_name,
    vlen,
    world_matrix,
    world_pos,
)
from .layers import sort_after
from .i18n import T
from . import character
from .character import bone_name
from .orient_fk import find_existing_control_for_joint
from .stretch_layer import paused

SPINE_META = "rtSpineSwitch"
NO_PELVIS = ("No Pelvis control was made: the legs were not found, or the waist already has a control of its own "
             "(FK controls). Remove that control and build again.")

_CHEST_NAMAE = ("上半身3", "上半身2", "上半身")
_CHEST_NAMES = ("upperchest", "chest", "chest_m", "spine3", "spine2", "spine_03", "spine_02",
                "jouhanshin3", "jouhanshin2", "jouhanshin", "upperbody2", "upperbody")
_PELVIS_NAMAE = ("下半身",)
_PELVIS_NAMES = ("pelvis", "pelvis_m", "hips", "hip", "root_m", "kahanshin", "lowerbody")
_NECK_TOKENS = ("neck", "kubi", "首", "颈", "脖子")
_HEAD_TOKENS = ("head", "atama", "頭", "头")
_HEAD_END_TOKENS = ("headend", "head_end", "headtip", "head_tip", "頭先", "头顶")
_HEAD_SKIP_TOKENS = (
    "eye", "brow", "jaw", "tongue", "teeth", "tooth", "lip", "mouth", "cheek", "nose",
    "hair", "bang", "ahoge", "pony", "twin", "braid", "ear", "hat", "cap", "ribbon",
    "glass", "accessory", "ornament", "目", "眼", "眉", "顎", "あご", "舌", "歯", "齿",
    "口", "髪", "发", "耳", "帽", "眼鏡",
)

_HIPS_RGB = (1.0, 0.78, 0.15)
_PELVIS_RGB = (1.0, 0.48, 0.12)
_FK_RGB = (0.30, 0.80, 1.00)
_IK_RGB = (1.0, 0.35, 0.55)
_MID_RGB = (1.0, 0.62, 0.80)
_SW_RGB = (1.0, 0.90, 0.20)
_NECK_RGB = (0.35, 0.92, 0.78)
_HEAD_RGB = (1.0, 0.85, 0.20)


# ---------------------------------------------------------------------------
# Hierarchy helpers
# ---------------------------------------------------------------------------
def _long(n):
    return (cmds.ls(n, long=True) or [None])[0] if n and cmds.objExists(n) else None


def _is_joint(n):
    return bool(n) and cmds.objExists(n) and cmds.nodeType(n) == "joint"


def _lca(a, b):
    """Deepest joint that is an ancestor of (or equal to) both a and b."""
    a, b = _long(a), _long(b)
    if not a or not b:
        return None
    pa, pb = a.split("|"), b.split("|")
    n = 0
    while n < min(len(pa), len(pb)) and pa[n] == pb[n]:
        n += 1
    parts = pa[:n]
    while len(parts) > 1:
        node = "|".join(parts)
        if _is_joint(node):
            return node
        parts = parts[:-1]
    return None


def _path_joints(ancestor, descendant):
    """Joints strictly below `ancestor` down to `descendant` (inclusive), top first."""
    ancestor, descendant = _long(ancestor), _long(descendant)
    if not ancestor or not descendant or not descendant.startswith(ancestor + "|"):
        return []
    parts = descendant.split("|")
    depth = len(ancestor.split("|"))
    out = []
    for i in range(depth + 1, len(parts) + 1):
        node = "|".join(parts[:i])
        if _is_joint(node) and not lr._is_rig_internal_joint(node):
            out.append(node)
    return out


def _find_by_names(namae_list, name_list):
    """First joint matching `.namae` (in list order), then short name (case-insensitive)."""
    joints = [j for j in character.scan_joints() if not lr._is_rig_internal_joint(j)]
    for nm in namae_list:
        for j in joints:
            if cmds.attributeQuery("namae", node=j, exists=True):
                try:
                    if (cmds.getAttr(j + ".namae") or "").strip() == nm:
                        return j, "namae"
                except Exception:
                    pass
    by_low = {}
    for j in joints:
        by_low.setdefault(bone_name(j).lower(), []).append(j)
    for nm in name_list:
        hits = by_low.get(nm)
        if hits:
            # prefer the joint nearest the character centre line
            return min(hits, key=lambda j: abs(world_pos(j)[0] - character.center_x())), "name"
    return None, None


def _find_neck(chest, arm_starts=()):
    """Child of the chest that leads to the head (not a shoulder branch)."""
    chest = _long(chest)
    if not chest:
        return None
    p_c = world_pos(chest)
    unit = lr.char_unit(chest)  # keep name scores stronger than distance at any import scale
    best, best_score = None, -1e9
    for k in cmds.listRelatives(chest, children=True, type="joint", fullPath=True) or []:
        if lr._is_rig_internal_joint(k):
            continue
        if any(a and (a == k or a.startswith(k + "|")) for a in arm_starts):
            continue
        p = world_pos(k)
        low = bone_name(k).lower()
        nm = ""
        if cmds.attributeQuery("namae", node=k, exists=True):
            try:
                nm = cmds.getAttr(k + ".namae") or ""
            except Exception:
                nm = ""
        score = 0.0
        if any(t in low or t in nm for t in _NECK_TOKENS):
            score += 60.0
        if lr._is_helper_joint(k):
            score -= 40.0
        score += (p[1] - p_c[1]) / unit * 4.0
        score -= abs(p[0] - p_c[0]) / unit * 6.0
        if score > best_score:
            best, best_score = k, score
    return best


def _joint_namae(j):
    if j and cmds.objExists(j) and cmds.attributeQuery("namae", node=j, exists=True):
        try:
            return (cmds.getAttr(j + ".namae") or "").strip()
        except Exception:
            pass
    return ""


def _find_head(neck=None, chest=None):
    """Find the Head joint below `neck` (or `chest`), supporting MMD/VRM/Standard/AS names."""
    anchor = _long(neck) or _long(chest)
    if anchor:
        p_a = world_pos(anchor)
        unit = lr.char_unit(anchor)
        cands = []
        for ch in cmds.listRelatives(anchor, children=True, type="joint", fullPath=True) or []:
            cands.append((1, ch))
            for gch in cmds.listRelatives(ch, children=True, type="joint", fullPath=True) or []:
                cands.append((2, gch))
        best, best_score = None, -1e9
        # A UE center marker (Cm_Head) can sit higher than the skull pivot.
        # Match anatomical names before comparing distances, even after renaming.
        exact = []
        for depth, k in cands:
            if lr._is_rig_internal_joint(k):
                continue
            low = bone_name(k).lower()
            nm = _joint_namae(k)
            combined = (low + " " + nm).lower()
            if low.replace("_", "") in ("cmhead", "headcm"):
                continue
            if any(t in combined for t in _HEAD_END_TOKENS):
                continue
            if any(t in combined for t in _HEAD_SKIP_TOKENS):
                continue
            p = world_pos(k)
            score = 0.0
            if nm in ("頭", "头") or low in ("head", "head_m", "atama", "j_bip_c_head"):
                exact.append((depth, abs(p[0] - p_a[0]), k))
                continue
            elif any(t in low or t in nm for t in _HEAD_TOKENS):
                score += 80.0
            if lr._is_helper_joint(k):
                score -= 40.0
            score -= (depth - 1) * 15.0
            score += (p[1] - p_a[1]) / unit * 4.0
            score -= abs(p[0] - p_a[0]) / unit * 6.0
            if score > best_score:
                best, best_score = k, score
        if exact:
            return min(exact)[2]
        if best and best_score > -10.0:
            return best

    head, _how = _find_by_names(("頭", "头"), ("head", "head_m", "atama", "j_bip_c_head"))
    if head and anchor and head != anchor and not head.startswith(anchor + "|"):
        # Allow if unrelated only when anchor is missing
        if neck:
            return None
    return head


def _find_head_end(head):
    """Optional head-tip child used to size the Head cube nicely."""
    head = _long(head)
    if not head:
        return None
    p_h = world_pos(head)
    unit = lr.char_unit(head)
    best, best_score = None, -1e9
    for k in cmds.listRelatives(head, children=True, type="joint", fullPath=True) or []:
        if lr._is_rig_internal_joint(k):
            continue
        low = bone_name(k).lower()
        nm = _joint_namae(k)
        combined = (low + " " + nm).lower()
        if low.replace("_", "") in ("cmhead", "headcm"):
            continue
        if any(t in combined for t in _HEAD_SKIP_TOKENS):
            continue
        p = world_pos(k)
        dy = (p[1] - p_h[1]) / unit
        if dy <= 0.5:
            continue
        score = dy * 2.0 - abs(p[0] - p_h[0]) / unit * 6.0
        if any(t in combined for t in _HEAD_END_TOKENS):
            score += 80.0
        if score > best_score:
            best, best_score = k, score
    return best


def _driver_summary(joint):
    """Human readable list of what currently drives a joint's transform."""
    found = []
    for attr in ("translate", "rotate", "rotateX", "rotateY", "rotateZ", "translateX", "translateY", "translateZ"):
        plug = "{}.{}".format(joint, attr)
        for src in cmds.listConnections(plug, source=True, destination=False) or []:
            t = cmds.nodeType(src)
            if t not in found:
                found.append(t)
    return found


# ---------------------------------------------------------------------------
# Diagnosis
# ---------------------------------------------------------------------------
@character.scoped
def detect_spine():
    """Find waist / spine chain / chest / neck and explain what was found.

    Returns a dict: ok, waist, pelvis, spine (list), chest, neck, method, report (list of
    str, Korean), warnings (list of str)."""
    report, warnings = [], []
    limbs = {}
    for p in ("Left Leg", "Right Leg", "Left Arm", "Right Arm"):
        try:
            limbs[p] = lr.detect_mmd_limb(p)
        except Exception:
            limbs[p] = None

    def _start(p):
        return (limbs.get(p) or {}).get("start")

    la, ra, ll, rl = _start("Left Arm"), _start("Right Arm"), _start("Left Leg"), _start("Right Leg")
    method = []

    chest = _lca(la, ra) if (la and ra) else None
    if chest:
        method.append(T("chest = common parent of both arms"))
    else:
        chest, how = _find_by_names(_CHEST_NAMAE, _CHEST_NAMES)
        if chest:
            method.append(T("chest = by name ({})").format(how))

    pelvis = _lca(ll, rl) if (ll and rl) else None
    if pelvis:
        method.append(T("pelvis = common parent of both legs"))
    else:
        pelvis, how = _find_by_names(_PELVIS_NAMAE, _PELVIS_NAMES)
        if pelvis:
            method.append(T("pelvis = by name ({})").format(how))

    res = {"ok": False, "waist": None, "pelvis": None, "spine": [], "chest": chest, "neck": None,
           "head": None, "head_end": None,
           "method": " · ".join(method), "report": report, "warnings": warnings}
    if not chest:
        warnings.append(T("Chest joint not found: the arms were not detected and no name matched. "
                          "Pick Waist and Chest yourself."))
        return res

    if pelvis and (pelvis == chest or pelvis.startswith(chest + "|")):
        warnings.append(T("The detected pelvis sits under the chest in the hierarchy; ignoring it."))
        pelvis = None

    if pelvis:
        waist = _lca(chest, pelvis)
    else:
        # no pelvis: walk up from the chest to the first joint above the spine-ish run
        waist = parent_of(chest)
        while waist and not _is_joint(waist):
            waist = parent_of(waist)
        if waist:
            up = parent_of(waist)
            low = bone_name(waist).lower()
            if _is_joint(up) and any(t in low for t in ("spine", "jouhanshin", "上半身")):
                waist = up
    waist = _long(waist)
    if not waist or waist == chest:
        warnings.append(T("Waist joint not found. Pick it yourself."))
        return res

    spine = _path_joints(waist, chest)
    neck = _find_neck(chest, [a for a in (la, ra) if a])
    head = _find_head(neck, chest)
    head_end = _find_head_end(head) if head else None
    res.update({"waist": waist, "pelvis": pelvis if pelvis and pelvis != waist else None,
                "spine": spine, "neck": neck, "head": head, "head_end": head_end})

    # ---- report -----------------------------------------------------------
    report.append(T("Waist: {}").format(short_name(waist)))
    if res["pelvis"]:
        report.append(T("Pelvis (leg parent): {}  ← side branch of the waist (MMD 下半身 type)").format(short_name(pelvis)))
    else:
        report.append(T("Pelvis = waist (legs attach to the waist, standard / Mixamo type)"))
    report.append(T("Spine chain ({}): {}").format(len(spine), " → ".join(short_name(j) for j in spine)))
    report.append(T("Neck: {}").format(short_name(neck) if neck else T("none (end point estimated from the chest)")))
    report.append(T("Head: {}").format(short_name(head) if head else T("none")))
    report.append(T("Detected by: {}").format(res["method"] or "-"))

    p_w, p_c = world_pos(waist), world_pos(chest)
    if p_c[1] <= p_w[1]:
        warnings.append(T("The chest is lower than the waist; detection may be wrong."))
    if len(spine) < 2:
        warnings.append(T("Only {} spine joint(s): the IK curve is simple (mostly FK + chest IK).").format(len(spine)))
    if not (la and ra):
        warnings.append(T("Arms not detected, so the chest was found by name. Please check it."))

    existing = [find_existing_control_for_joint(j) for j in spine]
    n_fk = sum(1 for c in existing if c and not cmds.attributeQuery("rtFkIkMember", node=c, exists=True))
    if n_fk == len(spine) and spine:
        report.append(T("{} existing FK controls found → reused as the FK side").format(n_fk))
    elif n_fk:
        report.append(T("Only {}/{} existing FK controls → new ones are made with their shapes").format(n_fk, len(spine)))
    else:
        report.append(T("No existing FK controls → new ones are made"))
    hips_c = find_existing_control_for_joint(waist)
    if hips_c:
        report.append(T("The waist already has a control ({}) → reused as the Hips control").format(short_name(hips_c)))
    drv = _driver_summary(waist)
    if drv and not hips_c:
        warnings.append(T("The waist is already driven by ({}). Building the Hips control disconnects it.").format(", ".join(drv)))
    for j in spine:
        d = [t for t in _driver_summary(j) if t not in ("parentConstraint", "pairBlend")]
        if d:
            warnings.append(T("{} is driven by ({}) → disconnected when building.").format(short_name(j), ", ".join(d)))
    for sw in list_spine_rigs():
        if chest in lr._get_meta_attr(sw["node"], "rtSpineJoints").split(","):
            warnings.append(T("This spine already has a spine rig ({}).").format(sw["short"]))
            break

    res["ok"] = bool(spine)
    return res


# ---------------------------------------------------------------------------
# Build helpers
# ---------------------------------------------------------------------------
def _axis_info(joint, direction):
    """(forward_axis_index 0..5, up_axis_enum, up_world_vector) for spline advanced twist."""
    m = world_matrix(joint)
    axes = [norm(m[i][:3]) for i in range(3)]
    d = norm(direction)
    dots = [dot(a, d) for a in axes]
    f = max(range(3), key=lambda i: abs(dots[i]))
    fwd_enum = f * 2 + (0 if dots[f] >= 0 else 1)  # +X 0, -X 1, +Y 2, -Y 3, +Z 4, -Z 5
    rest = [i for i in range(3) if i != f]
    u = max(rest, key=lambda i: abs(axes[i][2]))  # local axis closest to world front/back
    up_enum = {1: 0, 2: 3, 0: 6}[u]  # Positive Y 0, Positive Z 3, Positive X 6
    return fwd_enum, up_enum, axes[u], u


def _new_joint(name, pos, parent, orient_like=None):
    cmds.select(clear=True)
    j = cmds.joint(name=unique_name(name), position=pos)
    if orient_like:
        cmds.matchTransform(j, orient_like, rotation=True)
        cmds.makeIdentity(j, apply=True, rotate=True, translate=False, scale=False)
    j = cmds.parent(j, parent)[0]
    return cmds.ls(j, long=True)[0]


def _offset_ctrl(ctrl, pos, parent, rot_like=None, suffix="_offset"):
    off = cmds.group(empty=True, name=short_name(ctrl) + suffix)
    cmds.xform(off, ws=True, t=pos)
    if rot_like:
        cmds.matchTransform(off, rot_like, rotation=True)
    off = cmds.parent(off, parent)[0]
    ctrl = cmds.parent(ctrl, off, relative=True)[0]
    return cmds.ls(off, long=True)[0], cmds.ls(ctrl, long=True)[0]


def _scale_cvs(ctrl, sx, sy, sz):
    for shp in cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []:
        cmds.scale(sx, sy, sz, shp + ".cv[*]", relative=True, objectSpace=True, pivot=(0, 0, 0))


def _move_cvs(ctrl, dx, dy, dz):
    for shp in cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []:
        cmds.move(dx, dy, dz, shp + ".cv[*]", relative=True, objectSpace=True)


def _setup_follow_space(prefix, ctrl, space_grp, attr_name, world_ref, parent_ref, sys_grp, cons_grp, default=1.0):
    """Space switch where `space_grp` orbits cleanly with `parent_ref` (zero socket detachment!).

    An invisible `anchor` group at `space_grp`'s rest position is `parentConstraint`ed to
    `parent_ref` (maintainOffset=True) so it orbits along the exact arc of `parent_ref`'s
    rotation. `space_grp` then tracks `anchor` with zero translation offset, while its
    orientation blends between `world_ref` (0) and `parent_ref` (1) via Shortest Quaternion.
    """
    if not cmds.attributeQuery(attr_name, node=ctrl, exists=True):
        cmds.addAttr(ctrl, longName=attr_name, attributeType="double", minValue=0.0, maxValue=1.0,
                     defaultValue=float(default), keyable=True)
    anchor = cmds.ls(
        cmds.group(empty=True, name=unique_name(prefix + "_socketAnchor"), parent=sys_grp),
        long=True,
    )[0]
    cmds.xform(anchor, ws=True, t=world_pos(space_grp))
    cmds.matchTransform(anchor, space_grp, rotation=True)
    anc_pc = cmds.parentConstraint(parent_ref, anchor, maintainOffset=True)[0]
    cmds.setAttr(anc_pc + ".interpType", 2)
    cmds.parent(anc_pc, cons_grp)

    pc = cmds.pointConstraint(anchor, space_grp, maintainOffset=False)[0]
    cmds.parent(pc, cons_grp)
    # Each target must have the same rest orientation. A single offset on
    # the blended constraint only compensates for the initial 50/50 mix.
    world_anchor = cmds.group(empty=True, name=unique_name(prefix + "_worldAnchor"), parent=sys_grp)
    cmds.matchTransform(world_anchor, space_grp, rotation=True)
    world_oc = cmds.orientConstraint(world_ref, world_anchor, maintainOffset=True)[0]
    cmds.parent(world_oc, cons_grp)
    oc = cmds.orientConstraint(world_anchor, anchor, space_grp, maintainOffset=False)[0]
    cmds.setAttr(oc + ".interpType", 2)
    w = cmds.orientConstraint(oc, q=True, weightAliasList=True)
    rev = cmds.createNode("reverse", name=unique_name(prefix + "_followRev"))
    cmds.connectAttr(ctrl + "." + attr_name, rev + ".inputX", force=True)
    cmds.connectAttr(rev + ".outputX", "{}.{}".format(oc, w[0]), force=True)
    cmds.connectAttr(ctrl + "." + attr_name, "{}.{}".format(oc, w[1]), force=True)
    cmds.parent(oc, cons_grp)
    return anc_pc, pc, oc


def _build_neck_head_controls(
    neck,
    head,
    chest_driver,
    ctrls_grp,
    world_space,
    sys_grp,
    cons_grp,
    base_radius,
    ctrl_size=1.0,
    name="Spine",
    disconnect_existing=True,
):
    """Build Neck (Circle) and Head (Cube) controls with clean Follow space switches.

    - Neck : horizontal Circle (`normal='Y'`) at the Neck joint; `FollowChest` (0..1, default 1).
    - Head : 3D Cube centered visually around the head with pivot strictly on the Head joint;
             `FollowNeck` (0..1, default 1).
    """
    neck = _long(neck) if neck else None
    head = _long(head) if head else None
    if not neck and not head:
        return None, None

    p_neck = world_pos(neck) if neck else None
    p_head = world_pos(head) if head else None
    head_end = _find_head_end(head) if head else None
    p_head_end = world_pos(head_end) if head_end else None

    unit = lr.char_unit(neck or head)
    if p_neck and p_head:
        neck_len = max(dist(p_neck, p_head), base_radius * 0.28)
    else:
        neck_len = max(base_radius * 0.45, 2.0 * unit)

    if p_head and p_head_end:
        head_h = max(dist(p_head, p_head_end), neck_len * 1.4, base_radius * 0.6)
    else:
        head_h = max(neck_len * 2.2, base_radius * 0.85, 5.0 * unit)

    nh_grp = cmds.ls(
        cmds.group(empty=True, name=unique_name(name + "_NeckHead_ctrls_grp"), parent=ctrls_grp),
        long=True,
    )[0]

    # Retire any old standalone Orient+FK controls on neck / head so shapes are strictly Circle / Cube
    old_targets = [j for j in (neck, head) if j]
    if old_targets:
        retired = lr._capture_and_retire_old_fk_controls(old_targets)
        for info in retired.values():
            tmpl = info.get("template", "")
            if tmpl and cmds.objExists(tmpl):
                try:
                    cmds.delete(tmpl)
                except Exception:
                    pass

    neck_ctrl = None
    if neck:
        neck_rad = max(neck_len * 0.72, base_radius * 0.40) * float(ctrl_size)
        neck_space = cmds.ls(
            cmds.group(empty=True, name=unique_name(name + "_Neck_space"), parent=nh_grp),
            long=True,
        )[0]
        cmds.xform(neck_space, ws=True, t=p_neck)
        c = make_curve("Circle", normal="Y", radius=neck_rad, name=unique_name(name + "_Neck_ctrl"))
        set_curve_color(c, _NECK_RGB)
        set_curve_width(c, 2.2)
        _neck_off, neck_ctrl = _offset_ctrl(c, p_neck, neck_space)
        lr._lock_hide(neck_ctrl, ("translateX", "translateY", "translateZ", "scaleX", "scaleY", "scaleZ", "visibility"))
        lr._add_meta_attr(neck_ctrl, "rtControlRole", "FK")
        lr._add_meta_attr(neck_ctrl, "rtDrivenJoint", short_name(neck))
        lr._add_meta_attr(neck_ctrl, "rtFkIkMember", name)

        driver = _long(chest_driver) or parent_of(neck)
        if driver:
            _setup_follow_space(
                name + "_Neck", neck_ctrl, neck_space, "FollowChest",
                world_space, driver, sys_grp, cons_grp, default=1.0,
            )
        if disconnect_existing:
            lr._disconnect_transform_drivers(neck)
        # Rotation-only orientConstraint when neck sits under its parent joint so the neck
        # joint can NEVER stretch or detach from the chest socket at extreme torso bends.
        if driver and neck.startswith(driver + "|"):
            oc = cmds.orientConstraint(neck_ctrl, neck, maintainOffset=True)[0]
            cmds.setAttr(oc + ".interpType", 2)
            cmds.parent(oc, cons_grp)
        else:
            pc = cmds.parentConstraint(neck_ctrl, neck, maintainOffset=True)[0]
            cmds.setAttr(pc + ".interpType", 2)
            cmds.parent(pc, cons_grp)

    head_ctrl = None
    if head:
        # A named crown is above the pivot, while the jaw sits below it.
        # Keep the pivot on the joint and pad only the visible curve.
        tip_name = short_name(head_end).split(":")[-1].lower() if head_end else ""
        crown = any(t in tip_name for t in _HEAD_END_TOKENS)
        head_rad = max(head_h * (0.72 if crown else 0.48), base_radius * 0.42) * float(ctrl_size)
        head_space = cmds.ls(
            cmds.group(empty=True, name=unique_name(name + "_Head_space"), parent=nh_grp),
            long=True,
        )[0]
        cmds.xform(head_space, ws=True, t=p_head)
        c = make_curve("Cube", normal="Y", radius=head_rad, name=unique_name(name + "_Head_ctrl"))
        # Frame the head neatly while keeping the transform pivot strictly on the Head joint
        _scale_cvs(c, 0.92, 1.0, 0.98)
        _move_cvs(c, 0.0, head_h * 0.53 if crown else head_rad * 0.85, 0.0)
        set_curve_color(c, _HEAD_RGB)
        set_curve_width(c, 2.5)
        _head_off, head_ctrl = _offset_ctrl(c, p_head, head_space)
        lr._lock_hide(head_ctrl, ("translateX", "translateY", "translateZ", "scaleX", "scaleY", "scaleZ", "visibility"))
        lr._add_meta_attr(head_ctrl, "rtControlRole", "FK")
        lr._add_meta_attr(head_ctrl, "rtDrivenJoint", short_name(head))
        lr._add_meta_attr(head_ctrl, "rtFkIkMember", name)

        head_driver = neck_ctrl or neck or _long(chest_driver) or parent_of(head)
        if head_driver:
            _setup_follow_space(
                name + "_Head", head_ctrl, head_space, "FollowNeck",
                world_space, head_driver, sys_grp, cons_grp, default=1.0,
            )
        if disconnect_existing:
            lr._disconnect_transform_drivers(head)
        head_anc = neck or _long(chest_driver) or parent_of(head)
        if head_anc and head.startswith(head_anc + "|"):
            oc = cmds.orientConstraint(head_ctrl, head, maintainOffset=True)[0]
            cmds.setAttr(oc + ".interpType", 2)
            cmds.parent(oc, cons_grp)
        else:
            pc = cmds.parentConstraint(head_ctrl, head, maintainOffset=True)[0]
            cmds.setAttr(pc + ".interpType", 2)
            cmds.parent(pc, cons_grp)

    return neck_ctrl, head_ctrl


def _vis_switch(sw, attr_name, prefix, op, term, targets):
    """visibility = (blend <op> term) when AutoHideControls is on, else 1."""
    cond = cmds.createNode("condition", name=unique_name(prefix + "_vis_cond"))
    cmds.setAttr(cond + ".operation", op)
    cmds.setAttr(cond + ".secondTerm", term)
    cmds.setAttr(cond + ".colorIfTrueR", 1.0)
    cmds.setAttr(cond + ".colorIfFalseR", 0.0)
    cmds.connectAttr(sw + "." + attr_name, cond + ".firstTerm", force=True)
    auto = cmds.createNode("condition", name=unique_name(prefix + "_auto_cond"))
    cmds.setAttr(auto + ".operation", 0)
    cmds.setAttr(auto + ".secondTerm", 1.0)
    cmds.setAttr(auto + ".colorIfFalseR", 1.0)
    cmds.connectAttr(sw + ".AutoHideControls", auto + ".firstTerm", force=True)
    cmds.connectAttr(cond + ".outColorR", auto + ".colorIfTrueR", force=True)
    for plug in targets:
        try:
            if not cmds.getAttr(plug, lock=True) and not cmds.listConnections(plug, source=True, destination=False):
                cmds.connectAttr(auto + ".outColorR", plug, force=True)
        except Exception:
            pass


def _snap_target(name, parent, match):
    t = cmds.group(empty=True, name=unique_name(name))
    t = cmds.parent(t, parent)[0]
    cmds.matchTransform(t, match, position=True, rotation=True)
    return cmds.ls(t, long=True)[0]


def _setup_chest_space(name, chest_ctrl, chest_space, space_a, waist, sys_grp, cons_grp):
    """Chest IK space.

    FollowHips 0: the chest follows the hips' POSITION (move the hips down and the chest
                  comes along) but keeps the orientation of the space above the hips
                  (Center/Groove), so rotating the hips leaves the chest where it is.
    FollowHips 1: the chest rides the hips completely (position + rotation).
    Call with the hips at rest: the offsets are captured with maintainOffset.
    """
    pos_space = cmds.ls(cmds.group(empty=True, name=unique_name(name + "_HipsPos_space"), parent=sys_grp),
                        long=True)[0]
    for c in (cmds.pointConstraint(waist, pos_space, maintainOffset=False)[0],
              cmds.orientConstraint(space_a, pos_space, maintainOffset=False)[0]):
        cmds.parent(c, cons_grp)
    sc = cmds.parentConstraint(pos_space, waist, chest_space, maintainOffset=True)[0]
    w = cmds.parentConstraint(sc, q=True, weightAliasList=True)
    rev = cmds.createNode("reverse", name=unique_name(name + "_followHips_rev"))
    cmds.connectAttr(chest_ctrl + ".FollowHips", rev + ".inputX", force=True)
    cmds.connectAttr(rev + ".outputX", "{}.{}".format(sc, w[0]), force=True)
    cmds.connectAttr(chest_ctrl + ".FollowHips", "{}.{}".format(sc, w[1]), force=True)
    cmds.setAttr(sc + ".interpType", 2)
    cmds.parent(sc, cons_grp)
    return pos_space


# ---------------------------------------------------------------------------
# Pelvis: the buttocks without the spine
# ---------------------------------------------------------------------------
def _find_pelvis(waist, chest):
    """(bone that carries both legs, thigh bones). The bone is `waist` itself on most skeletons and a
    bone beside the spine on MMD ones. (None, []) without legs."""
    legs = []
    for part in ("Left Leg", "Right Leg"):
        try:
            legs.append(_long((lr.detect_mmd_limb(part) or {}).get("start")))
        except Exception:
            legs.append(None)
    pelvis = _lca(*legs) if all(legs) else None
    if not pelvis or not (pelvis == waist or pelvis.startswith(waist + "|")):
        return None, []
    if any(pelvis == j or pelvis.startswith(j + "|") for j in _path_joints(waist, chest)):
        return None, []
    return pelvis, legs


def _build_pelvis_ctrl(sw, ctrl_size=1.0, disconnect_existing=True):
    """Pelvis_ctrl of one spine rig: turns the leg-carrying bone and leaves the spine where it is.

    MMD: that bone (\u4e0b\u534a\u8eab) sits beside the spine, so the control simply turns it.
    Others: the waist carries the spine as well. The control sits between Hips_ctrl and the waist and turns
    it around the first spine joint; the spine follows a stand-in that only knows Hips_ctrl.
    Works in any pose. Returns the control, or None when the rig has no place for one."""
    root, waist, hips = (lr._get_meta_attr(sw, k) for k in ("rtRootGrp", "rtSpineWaist", "rtSpineHips"))
    spine = _meta_list(sw, "rtSpineJoints")
    if not hips or not spine or not all(cmds.objExists(n) for n in [root, waist, hips] + spine):
        return None
    root, waist, hips = _long(root), _long(waist), _long(hips)
    pelvis, legs = _find_pelvis(waist, _long(spine[-1]))
    if not pelvis:
        return None
    name = lr._get_meta_attr(sw, "rtLimbName", "Spine")
    shared = pelvis == waist
    if shared and not hips.startswith(root + "|"):
        return None  # somebody else's control holds the waist
    if not shared:
        own = find_existing_control_for_joint(pelvis)
        if own:
            lr._add_meta_attr(sw, "rtSpinePelvis", own)
            return own
    ctrls_grp, sys_grp, cons_grp = (_child_grp(root, k) for k in ("_ctrls_grp", "_SYS_grp", "_constraints_grp"))

    radius = max(dist(world_pos(legs[0]), world_pos(legs[1])) * 1.25, 1e-3) * ctrl_size  # clears the body
    c = make_curve("Circle", normal="Y", radius=radius, name=unique_name(name + "_Pelvis_ctrl"))
    set_curve_color(c, _PELVIS_RGB)
    set_curve_width(c, 2.5)
    off, ctrl = _offset_ctrl(c, world_pos(spine[0] if shared else pelvis), ctrls_grp, rot_like=hips)
    # drawn around the hip joints, higher at the sides, so that it is easy to tell from the Hips circle
    here = om.MMatrix(cmds.xform(ctrl, q=True, ws=True, m=True)).inverse()
    thighs = [om.MPoint(*world_pos(j)) * here for j in legs]
    mid = [(thighs[0][i] + thighs[1][i]) * 0.5 for i in range(3)]
    for shp in cmds.listRelatives(ctrl, shapes=True, fullPath=True):
        for i in range(cmds.getAttr(shp + ".spans")):
            cv = "{}.cv[{}]".format(shp, i)
            x, y, z = cmds.xform(cv, q=True, os=True, t=True)
            cmds.xform(cv, os=True, t=(x + mid[0], y + mid[1] + abs(x) * 0.35 - radius * 0.15, z * 0.8 + mid[2]))

    def tie(source, target):
        cmds.parent(cmds.parentConstraint(source, target, maintainOffset=True)[0], cons_grp)

    if shared:
        stand_in = _new_joint(name + "_Hips_drv", world_pos(waist), sys_grp)
        cmds.matchTransform(stand_in, waist)
        tie(hips, stand_in)
        hands = {}  # hands that follow the hips stay with the upper body
        for limb in lr.list_fkik_switches():
            if limb["kind"] == "arm" and _long(lr._get_meta_attr(limb["node"], lr.HIPS_FOLLOW_META)) == waist:
                hands[lr._ik_grp_constraint(lr._find_ik_ctrls_grp(limb["node"]))] = limb["node"]
        links = cmds.listConnections(waist, source=False, destination=True, plugs=True, connections=True,
                                     type="constraint") or []
        for src, dst in zip(links[::2], links[1::2]):
            node = _long(dst.split(".")[0])
            if (node.startswith(root + "|") or node in hands) and ".target[" in dst:
                cmds.connectAttr(stand_in + "." + src.split(".", 1)[1], dst, force=True)
        for limb in hands.values():
            lr._add_meta_attr(limb, lr.HIPS_FOLLOW_META, stand_in)
        lr._add_meta_attr(sw, "rtSpineHipsBody", stand_in)
        tie(hips, off)
        own = cmds.ls(cmds.listConnections(waist, source=True, destination=False, type="parentConstraint") or [],
                      long=True)
        cmds.delete([n for n in dict.fromkeys(own) if n.startswith(root + "|")])
    else:
        tie(waist, off)
        if disconnect_existing:
            lr._disconnect_transform_drivers(pelvis)
    tie(ctrl, pelvis)
    lr._lock_hide(ctrl, ("translateX", "translateY", "translateZ", "scaleX", "scaleY", "scaleZ", "visibility"))
    lr._add_meta_attr(ctrl, "rtFkIkMember", name)
    lr._add_meta_attr(sw, "rtSpinePelvis", ctrl)
    return ctrl


def hips_for_hands(waist):
    """What a hand follows as "the hips": the waist without the turns of Pelvis_ctrl."""
    for sw in list_spine_rigs():
        body = lr._get_meta_attr(sw["node"], "rtSpineHipsBody")
        if body and cmds.objExists(body) and _long(lr._get_meta_attr(sw["node"], "rtSpineWaist")) == _long(waist):
            return _long(body)
    return waist


def has_pelvis_ctrl(sw):
    ctrl = lr._get_meta_attr(sw, "rtSpinePelvis")
    return bool(ctrl and cmds.objExists(ctrl))


@undoable
@sort_after
@paused()
def add_pelvis_ctrl(sw):
    """Give a finished spine rig its Pelvis_ctrl; pose and keys stay. True when one was added."""
    if has_pelvis_ctrl(sw):
        return False
    waist = lr._get_meta_attr(sw, "rtSpineWaist")
    if not waist or not cmds.objExists(waist):
        raise RuntimeError(T("Spine rig data is incomplete. Please rebuild."))
    keep = cmds.ls(selection=True, long=True) or []
    with character.scope_of(waist):
        upgrade_spine_chest_space(sw)
        made = _build_pelvis_ctrl(sw)
    cmds.select([n for n in keep if cmds.objExists(n)], replace=True)
    if not made:
        raise RuntimeError(T(NO_PELVIS))
    return True


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
@undoable
@sort_after
@paused()
def build_spine_rig(
    waist,
    chest,
    neck="",
    head="",
    name="Spine",
    ctrl_size=1.0,
    default_ik=True,
    reuse_existing_fk=True,
    make_hips_ctrl=True,
    make_pelvis_ctrl=True,
    disconnect_existing=True,
    chest_follow_hips=None,
    build_neck_head=True,
    parent=None,
    space_root=None,
):
    waist, chest = _long(waist), _long(chest)
    if not _is_joint(waist) or not _is_joint(chest):
        raise RuntimeError(T("Waist / Chest joint is not valid. Run Detect first."))
    spine = _path_joints(waist, chest)
    if not spine:
        raise RuntimeError(T("Chest is not below Waist (check the order waist → chest)."))
    for sw in list_spine_rigs():
        if chest in lr._get_meta_attr(sw["node"], "rtSpineJoints").split(","):
            raise RuntimeError(T("This spine already has a spine rig: {}").format(sw["short"]))
    name = name or "Spine"
    neck = _long(neck) if neck else None
    if neck and not neck.startswith(chest + "|"):
        neck = None
    head = _long(head) if head else None
    if not head and build_neck_head:
        head = _find_head(neck, chest)
    if head and not (head.startswith(chest + "|") or (neck and head.startswith(neck + "|"))):
        head = None

    p_w = world_pos(waist)
    p_c = world_pos(chest)
    p_s0 = world_pos(spine[0])
    if neck:
        p_tip = world_pos(neck)
    else:
        prev = world_pos(spine[-2]) if len(spine) > 1 else p_w
        d = sub(p_c, prev)
        d = d if vlen(d) > 1e-3 else [0.0, 1.0, 0.0]
        p_tip = add(p_c, mul_s(norm(d), max(vlen(d) * 0.6, 1e-3)))
    spine_len = max(dist(p_s0, p_tip), dist(p_w, p_c), 1e-3)
    R = spine_len * 0.55 * ctrl_size

    # ---- groups -------------------------------------------------------------
    root_grp = cmds.group(empty=True, name=unique_name(name + "_RIG_grp"))
    if parent and cmds.objExists(parent):
        root_grp = cmds.parent(root_grp, parent, relative=True)[0]
    root_grp = cmds.ls(root_grp, long=True)[0]
    set_outliner_color(root_grp, (1.0, 0.78, 0.35))

    def _grp(n, parent=root_grp, hidden=False):
        g = cmds.ls(cmds.group(empty=True, name=unique_name(name + n), parent=parent), long=True)[0]
        if hidden:
            cmds.setAttr(g + ".visibility", 0)
        return g

    ctrls_grp = _grp("_ctrls_grp")
    fk_grp = _grp("_FK_ctrls_grp", ctrls_grp)
    ik_grp = _grp("_IK_ctrls_grp", ctrls_grp)
    sys_grp = _grp("_SYS_grp", hidden=True)
    cons_grp = _grp("_constraints_grp", hidden=True)
    space_parent = (
        cmds.ls(space_root, long=True)[0]
        if (space_root and cmds.objExists(space_root))
        else parent_of(waist)
    )

    # ---- Hips -----------------------------------------------------------------
    hips_ctrl, hips_reused = None, False
    if make_hips_ctrl:
        existing = find_existing_control_for_joint(waist)
        if existing and not cmds.attributeQuery("rtFkIkMember", node=existing, exists=True):
            hips_ctrl, hips_reused = existing, True
        else:
            c = make_curve("Circle", normal="Y", radius=R * 1.35, name=unique_name(name + "_Hips_ctrl"))
            _scale_cvs(c, 1.0, 1.0, 0.8)
            arrow = make_curve("Four Arrows", normal="Y", radius=R * 0.35)
            for shp in cmds.listRelatives(arrow, shapes=True, fullPath=True) or []:
                cmds.parent(shp, c, relative=True, shape=True)
            cmds.delete(arrow)
            set_curve_color(c, _HIPS_RGB)
            set_curve_width(c, 2.5)
            hips_off, hips_ctrl = _offset_ctrl(c, p_w, ctrls_grp)
            if space_parent:
                pc = cmds.parentConstraint(space_parent, hips_off, maintainOffset=True)[0]
                cmds.parent(pc, cons_grp)
            if disconnect_existing:
                lr._disconnect_transform_drivers(waist)
            pc = cmds.parentConstraint(hips_ctrl, waist, maintainOffset=True)[0]
            cmds.parent(pc, cons_grp)
            lr._lock_hide(hips_ctrl, ("scaleX", "scaleY", "scaleZ", "visibility"))
            lr._add_meta_attr(hips_ctrl, "rtFkIkMember", name)

    # ---- chains ---------------------------------------------------------------
    chains_grp = cmds.ls(cmds.group(empty=True, name=unique_name(name + "_chains_grp"), parent=sys_grp), long=True)[0]
    cmds.xform(chains_grp, ws=True, t=p_w)
    pc = cmds.parentConstraint(waist, chains_grp, maintainOffset=True)[0]
    cmds.parent(pc, cons_grp)
    fk_joints = lr._make_clean_chain(spine, "FK_jnt", chains_grp)
    ik_joints = lr._make_clean_chain(spine, "IK_jnt", chains_grp)
    ik_tip = _new_joint(name + "_IK_tip_jnt", p_tip, ik_joints[-1], orient_like=spine[-1])

    # ---- FK controls ------------------------------------------------------------
    existing = [find_existing_control_for_joint(j) for j in spine]
    existing = [c if c and c != hips_ctrl and not cmds.attributeQuery("rtFkIkMember", node=c, exists=True) else None
                for c in existing]
    reuse_map = {}
    adopted = {}
    if reuse_existing_fk and all(existing) and len(set(existing)) == len(existing):
        reuse_map = dict(zip(spine, existing))
    elif any(existing):
        adopted = lr._capture_and_retire_old_fk_controls(spine)

    fwd_enum, _u, _v, _ui = _axis_info(ik_joints[0], sub(world_pos(ik_joints[1] if len(ik_joints) > 1 else ik_tip),
                                                          world_pos(ik_joints[0])))
    ring_normal = "XYZ"[fwd_enum // 2]
    fk_ctrls = []
    prev = None
    for i, (bj, fj) in enumerate(zip(spine, fk_joints)):
        if bj in reuse_map:
            ctrl = reuse_map[bj]
            lr._remove_control_constraints(ctrl, bj)
            lr._add_meta_attr(ctrl, "rtFkIkMember", name)
        else:
            rad = R * (1.0 + 0.12 * i)
            c = make_curve("Circle", normal=ring_normal, radius=rad,
                           name=unique_name(short_name(bj) + "_FK_ctrl"))
            set_curve_color(c, _FK_RGB)
            set_curve_width(c, 2.0)
            off, ctrl = _offset_ctrl(c, world_pos(fj), prev or fk_grp, rot_like=fj)
            if prev is None:
                pc = cmds.parentConstraint(waist, off, maintainOffset=True)[0]
                cmds.parent(pc, cons_grp)
            if bj in adopted:
                lr._apply_adopted_shape(ctrl, adopted[bj])
            lr._lock_hide(ctrl, ("scaleX", "scaleY", "scaleZ", "visibility"))
            lr._add_meta_attr(ctrl, "rtFkIkMember", name)
        pc = cmds.parentConstraint(ctrl, fj, maintainOffset=True)[0]
        cmds.parent(pc, cons_grp)
        fk_ctrls.append(ctrl)
        prev = ctrl
    for tmpl in adopted.values():
        if cmds.objExists(tmpl.get("template", "")):
            cmds.delete(tmpl["template"])
    if reuse_map:
        lr._detach_non_limb_children(fk_ctrls, spine, reuse_map)

    # ---- IK: chest / mid controls ---------------------------------------------
    world_space = _grp("_worldSpace_grp", sys_grp)
    chest_space = cmds.ls(cmds.group(empty=True, name=unique_name(name + "_Chest_space"), parent=ik_grp), long=True)[0]
    cmds.xform(chest_space, ws=True, t=p_c)
    c = make_curve("Cube", normal="X", radius=R * 0.6, name=unique_name(name + "_Chest_IK_ctrl"))
    _scale_cvs(c, 1.25, 0.35, 0.85)
    set_curve_color(c, _IK_RGB)
    set_curve_width(c, 2.5)
    chest_off, chest_ctrl = _offset_ctrl(c, p_c, chest_space)
    lr._lock_hide(chest_ctrl, ("scaleX", "scaleY", "scaleZ", "visibility"))
    lr._add_meta_attr(chest_ctrl, "rtFkIkMember", name)
    follow_default = chest_follow_hips if chest_follow_hips is not None else 0.0
    cmds.addAttr(chest_ctrl, longName="FollowHips", attributeType="double", minValue=0.0, maxValue=1.0,
                 defaultValue=float(follow_default), keyable=True)
    space_a = space_parent if space_parent else world_space
    _setup_chest_space(name, chest_ctrl, chest_space, space_a, waist, sys_grp, cons_grp)

    base_drv = _new_joint(name + "_IK_base_drv", p_s0, chains_grp)
    chest_drv = _new_joint(name + "_IK_chest_drv", p_c, chest_ctrl)
    chest_orient = _snap_target(name + "_IK_chestOrient", chest_ctrl, spine[-1])
    drivers = [base_drv, chest_drv]

    mid_ctrl = None
    if len(spine) >= 2:
        pts = [p_s0] + [world_pos(j) for j in spine[1:]]
        seg = [dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
        half, acc, p_mid = sum(seg) * 0.5, 0.0, pts[0]
        for i, s in enumerate(seg):
            if acc + s >= half and s > 1e-6:
                p_mid = add(pts[i], mul_s(sub(pts[i + 1], pts[i]), (half - acc) / s))
                break
            acc += s
        c = make_curve("Circle", normal=ring_normal, radius=R * 0.8, name=unique_name(name + "_Mid_IK_ctrl"))
        diamond = make_curve("Diamond", radius=R * 0.12)
        for shp in cmds.listRelatives(diamond, shapes=True, fullPath=True) or []:
            cmds.parent(shp, c, relative=True, shape=True)
        cmds.delete(diamond)
        set_curve_color(c, _MID_RGB)
        set_curve_width(c, 2.0)
        mid_off, mid_ctrl = _offset_ctrl(c, p_mid, ik_grp, rot_like=ik_joints[0])
        mc = cmds.pointConstraint(base_drv, chest_ctrl, mid_off, maintainOffset=True)[0]
        cmds.parent(mc, cons_grp)
        lr._lock_hide(mid_ctrl, ("rotateX", "rotateY", "rotateZ", "scaleX", "scaleY", "scaleZ", "visibility"))
        lr._add_meta_attr(mid_ctrl, "rtFkIkMember", name)
        drivers.insert(1, _new_joint(name + "_IK_mid_drv", p_mid, mid_ctrl))

    # ---- IK: spline -----------------------------------------------------------
    handle, _eff, crv = cmds.ikHandle(
        name=unique_name(name + "_ikSpline"), startJoint=ik_joints[0], endEffector=ik_tip,
        solver="ikSplineSolver", createCurve=True, simplifyCurve=False, parentCurve=False,
        rootOnCurve=True,
    )[:3]
    crv = cmds.rename(crv, unique_name(name + "_IK_crv"))
    handle = cmds.ls(cmds.parent(handle, sys_grp)[0], long=True)[0]
    crv = cmds.ls(cmds.parent(crv, sys_grp)[0], long=True)[0]
    cmds.setAttr(crv + ".inheritsTransform", 0)

    skin = cmds.skinCluster(drivers, crv, toSelectedBones=True, maximumInfluences=len(drivers),
                            name=unique_name(name + "_IK_crv_skin"))[0]
    axis = sub(p_c, p_s0)
    axis_len = max(vlen(axis), 1e-4)
    axis = norm(axis) if vlen(axis) > 1e-4 else [0.0, 1.0, 0.0]
    shp = cmds.listRelatives(crv, shapes=True, fullPath=True)[0]
    n_cv = cmds.getAttr(shp + ".spans") + cmds.getAttr(shp + ".degree")
    for i in range(n_cv):
        p = cmds.xform("{}.cv[{}]".format(crv, i), q=True, ws=True, t=True)
        t = min(max(dot(sub(p, p_s0), axis) / axis_len, 0.0), 1.0)
        if len(drivers) == 3:
            wts = [max(1.0 - 2.0 * t, 0.0), 1.0 - abs(2.0 * t - 1.0), max(2.0 * t - 1.0, 0.0)]
        else:
            wts = [1.0 - t, t]
        cmds.skinPercent(skin, "{}.cv[{}]".format(crv, i), transformValue=list(zip(drivers, wts)))

    fwd_enum, up_enum, up_vec, up_idx = _axis_info(
        ik_joints[0], sub(world_pos(ik_joints[1] if len(ik_joints) > 1 else ik_tip), world_pos(ik_joints[0])))
    up_end = norm(world_matrix(ik_tip)[up_idx][:3])
    cmds.setAttr(handle + ".dTwistControlEnable", 1)
    cmds.setAttr(handle + ".dWorldUpType", 4)  # Object Rotation Up (Start/End)
    cmds.setAttr(handle + ".dForwardAxis", fwd_enum)
    cmds.setAttr(handle + ".dWorldUpAxis", up_enum)
    cmds.setAttr(handle + ".dWorldUpVector", *up_vec, type="double3")
    cmds.setAttr(handle + ".dWorldUpVectorEnd", *up_end, type="double3")
    cmds.connectAttr(base_drv + ".worldMatrix[0]", handle + ".dWorldUpMatrix", force=True)
    cmds.connectAttr(chest_drv + ".worldMatrix[0]", handle + ".dWorldUpMatrixEnd", force=True)
    for n in drivers + [handle]:
        try:
            cmds.setAttr(n + ".visibility", 0)
        except Exception:
            pass

    # ---- switch -----------------------------------------------------------------
    c = make_curve("Cross", normal="Z", radius=R * 0.3, name=unique_name(name + "_Switch_ctrl"))
    set_curve_color(c, _SW_RGB)
    set_curve_width(c, 2.2)
    sw_off, sw = _offset_ctrl(c, [p_c[0] + R * 1.7, p_c[1] + R * 0.3, p_c[2]], root_grp)
    pc = cmds.parentConstraint(chest, sw_off, maintainOffset=True)[0]
    cmds.parent(pc, cons_grp)
    lr._lock_hide(sw, ("translateX", "translateY", "translateZ", "rotateX", "rotateY", "rotateZ",
                       "scaleX", "scaleY", "scaleZ", "visibility"))
    cmds.addAttr(sw, longName="FK_IK_Blend", niceName="FK / IK Blend", attributeType="double",
                 minValue=0.0, maxValue=1.0, defaultValue=1.0 if default_ik else 0.0, keyable=True)
    cmds.addAttr(sw, longName="AutoHideControls", attributeType="bool", defaultValue=True, keyable=True)
    blend_rev = cmds.createNode("reverse", name=unique_name(name + "_fkik_rev"))
    cmds.connectAttr(sw + ".FK_IK_Blend", blend_rev + ".inputX", force=True)

    fk_vis = [fk_grp + ".visibility"]
    for ctrl in reuse_map.values():
        fk_vis += [s + ".visibility" for s in cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []]
    _vis_switch(sw, "FK_IK_Blend", name + "_fk", 4, 0.99, fk_vis)
    _vis_switch(sw, "FK_IK_Blend", name + "_ik", 2, 0.01, [ik_grp + ".visibility"])

    # ---- blend bind joints (rotation only) -------------------------------------
    for i, (bj, fj, ij) in enumerate(zip(spine, fk_joints, ik_joints)):
        if disconnect_existing:
            lr._disconnect_transform_drivers(bj)
        ik_src = chest_orient if i == len(spine) - 1 else ij
        oc = cmds.orientConstraint(fj, ik_src, bj, maintainOffset=True)[0]
        cmds.setAttr(oc + ".interpType", 2)
        w = cmds.orientConstraint(oc, q=True, weightAliasList=True)
        cmds.connectAttr(blend_rev + ".outputX", "{}.{}".format(oc, w[0]), force=True)
        cmds.connectAttr(sw + ".FK_IK_Blend", "{}.{}".format(oc, w[1]), force=True)
        cmds.parent(oc, cons_grp)

    # ---- Neck (Circle) & Head (Cube) controls ----------------------------------
    neck_ctrl, head_ctrl = None, None
    if build_neck_head and (neck or head):
        neck_ctrl, head_ctrl = _build_neck_head_controls(
            neck=neck,
            head=head,
            chest_driver=chest,
            ctrls_grp=ctrls_grp,
            world_space=space_a,
            sys_grp=sys_grp,
            cons_grp=cons_grp,
            base_radius=R / max(float(ctrl_size), 1e-4),
            ctrl_size=ctrl_size,
            name=name,
            disconnect_existing=disconnect_existing,
        )

    # ---- snap targets -----------------------------------------------------------
    fk_snap = []
    for i, ctrl in enumerate(fk_ctrls):
        par = chest_orient if i == len(spine) - 1 else ik_joints[i]
        fk_snap.append(_snap_target(short_name(ctrl) + "_snapIK", par, ctrl))
    chest_snap = _snap_target(name + "_Chest_snapFK", fk_joints[-1], chest_ctrl)
    mid_snap = ""
    if mid_ctrl:
        near = min(range(len(fk_joints)), key=lambda k: dist(world_pos(fk_joints[k]), world_pos(mid_ctrl)))
        mid_snap = _snap_target(name + "_Mid_snapFK", fk_joints[near], mid_ctrl)

    meta = {
        SPINE_META: "1",
        "rtSpineChestSpaceVer": "2",
        "rtLimbName": name,
        "rtKind": "spine",
        "rtRootGrp": root_grp,
        "rtSpineWaist": waist,
        "rtSpineJoints": ",".join(spine),
        "rtSpineFkCtrls": ",".join(fk_ctrls),
        "rtSpineFkSnap": ",".join(fk_snap),
        "rtSpineChestIk": chest_ctrl,
        "rtSpineChestSnap": chest_snap,
        "rtSpineMidIk": mid_ctrl or "",
        "rtSpineMidSnap": mid_snap,
        "rtSpineHips": hips_ctrl or "",
        "rtSpineNeckCtrl": neck_ctrl or "",
        "rtSpineHeadCtrl": head_ctrl or "",
        "rtSpineNeckJoint": neck or "",
        "rtSpineHeadJoint": head or "",
    }
    for k, v in meta.items():
        lr._add_meta_attr(sw, k, v)
    pelvis_ctrl = None
    if make_pelvis_ctrl and hips_ctrl:
        pelvis_ctrl = _build_pelvis_ctrl(sw, ctrl_size, disconnect_existing)
    cmds.select(sw, replace=True)
    return {
        "root_grp": root_grp,
        "switch": sw,
        "spine": spine,
        "pelvis_ctrl": pelvis_ctrl,
        "hips_ctrl": hips_ctrl,
        "hips_reused": hips_reused,
        "fk_reused": len(reuse_map),
        "fk_adopted": len(adopted),
        "chest_ctrl": chest_ctrl,
        "mid_ctrl": mid_ctrl,
        "neck_ctrl": neck_ctrl,
        "head_ctrl": head_ctrl,
        "world_space": world_space,
    }


@undoable
@sort_after
@paused()
def build_neck_head_rig(
    neck="",
    head="",
    name="HeadNeck",
    ctrl_size=1.0,
    disconnect_existing=True,
    parent=None,
):
    """Build standalone Neck (Circle) and Head (Cube) controls on any character skeleton."""
    neck = _long(neck) if neck else None
    head = _long(head) if head else None
    if not neck and not head:
        info = detect_spine()
        neck = info.get("neck")
        head = info.get("head")
    elif neck and not head:
        head = _find_head(neck)
    elif head and not neck:
        par = parent_of(head)
        if par and _is_joint(par):
            low = short_name(par).lower()
            nm = _joint_namae(par)
            if any(t in low or t in nm for t in _NECK_TOKENS):
                neck = par

    if not neck and not head:
        raise RuntimeError(T("No Neck or Head joint found. Pick Neck / Head manually or run Detect first."))

    anchor = neck or head
    chest_par = parent_of(anchor) if anchor else None
    p_a = world_pos(anchor)
    p_h = world_pos(head) if head else p_a
    p_he = world_pos(_find_head_end(head)) if (head and _find_head_end(head)) else None
    base_r = max(
        dist(p_a, p_h) * 1.4 if (neck and head) else 0.0,
        dist(p_h, p_he) * 0.9 if p_he else 0.0,
        8.0 * lr.char_unit(anchor),
    )

    name = name or "HeadNeck"
    root_grp = cmds.group(empty=True, name=unique_name(name + "_RIG_grp"))
    if parent and cmds.objExists(parent):
        root_grp = cmds.parent(root_grp, parent, relative=True)[0]
    root_grp = cmds.ls(root_grp, long=True)[0]
    set_outliner_color(root_grp, (1.0, 0.85, 0.30))
    ctrls_grp = cmds.ls(cmds.group(empty=True, name=unique_name(name + "_ctrls_grp"), parent=root_grp), long=True)[0]
    sys_grp = cmds.ls(cmds.group(empty=True, name=unique_name(name + "_SYS_grp"), parent=root_grp), long=True)[0]
    cons_grp = cmds.ls(cmds.group(empty=True, name=unique_name(name + "_constraints_grp"), parent=root_grp), long=True)[0]
    cmds.setAttr(sys_grp + ".visibility", 0)
    cmds.setAttr(cons_grp + ".visibility", 0)
    world_space = cmds.ls(cmds.group(empty=True, name=unique_name(name + "_worldSpace_grp"), parent=sys_grp), long=True)[0]

    neck_ctrl, head_ctrl = _build_neck_head_controls(
        neck=neck,
        head=head,
        chest_driver=chest_par,
        ctrls_grp=ctrls_grp,
        world_space=world_space,
        sys_grp=sys_grp,
        cons_grp=cons_grp,
        base_radius=base_r,
        ctrl_size=ctrl_size,
        name=name,
        disconnect_existing=disconnect_existing,
    )
    sel = [c for c in (head_ctrl, neck_ctrl) if c]
    if sel:
        cmds.select(sel, replace=True)
    return {
        "root_grp": root_grp,
        "neck_ctrl": neck_ctrl,
        "head_ctrl": head_ctrl,
        "neck_joint": neck,
        "head_joint": head,
    }


# ---------------------------------------------------------------------------
# Switch / snap
# ---------------------------------------------------------------------------
def list_spine_rigs():
    out = []
    for n in cmds.ls(type="transform", long=True) or []:
        if cmds.attributeQuery(SPINE_META, node=n, exists=True):
            out.append({"node": n, "short": short_name(n), "name": lr._get_meta_attr(n, "rtLimbName", short_name(n)),
                        "blend": cmds.getAttr(n + ".FK_IK_Blend") if cmds.attributeQuery("FK_IK_Blend", node=n, exists=True) else 0.0})
    return out


def _meta_list(sw, attr):
    return [x for x in lr._get_meta_attr(sw, attr).split(",") if x]


def set_spine_blend(sw, value):
    cmds.setAttr(sw + ".FK_IK_Blend", float(value))


def _match(ctrl, target, position=False, rotation=True):
    if not ctrl or not target or not cmds.objExists(ctrl) or not cmds.objExists(target):
        return
    try:
        cmds.matchTransform(ctrl, target, position=position, rotation=rotation)
    except Exception as exc:
        cmds.warning("Spine snap: {} -> {}: {}".format(short_name(ctrl), short_name(target), exc))


@undoable
def snap_spine_fk_to_ik(sw, set_blend=True):
    """FK controls take the current IK pose."""
    from . import stretch_layer

    fk = _meta_list(sw, "rtSpineFkCtrls")
    places = stretch_layer.spine_places(sw)  # Free Stretch: a pulled chest is longer than its bones
    for ctrl, tgt in zip(fk, _meta_list(sw, "rtSpineFkSnap")):
        _match(ctrl, tgt, rotation=True)
    for ctrl, (joint, place) in zip(fk, places):
        gap = [a - b for a, b in zip(place, world_pos(joint))]
        if max(abs(v) for v in gap) > 1e-5 and not cmds.getAttr(ctrl + ".translate", lock=True):
            cmds.move(gap[0], gap[1], gap[2], ctrl, relative=True, worldSpace=True)
    if set_blend:
        set_spine_blend(sw, 0.0)


@undoable
def snap_spine_ik_to_fk(sw, set_blend=True):
    """Chest / Mid IK controls take the current FK pose."""
    _match(lr._get_meta_attr(sw, "rtSpineChestIk"), lr._get_meta_attr(sw, "rtSpineChestSnap"),
           position=True, rotation=True)
    _match(lr._get_meta_attr(sw, "rtSpineMidIk"), lr._get_meta_attr(sw, "rtSpineMidSnap"),
           position=True, rotation=False)
    if set_blend:
        set_spine_blend(sw, 1.0)


def spine_controls(sw):
    keys = ("rtSpineHips", "rtSpinePelvis", "rtSpineChestIk", "rtSpineMidIk", "rtSpineNeckCtrl", "rtSpineHeadCtrl")
    out = [lr._get_meta_attr(sw, k) for k in keys] + _meta_list(sw, "rtSpineFkCtrls")
    return [c for c in out if c and cmds.objExists(c)]


def _child_grp(root, suffix):
    for k in cmds.listRelatives(root, children=True, type="transform", fullPath=True) or []:
        if short_name(k).endswith(suffix) or suffix in short_name(k):
            return k
    return root


@undoable
@paused()
def upgrade_spine_chest_space(sw):
    """v3.10.0 rigs: Chest IK did not follow the hips' translation. Rewire in place.
    Returns True when upgraded, False when already current."""
    if lr._get_meta_attr(sw, "rtSpineChestSpaceVer") == "2":
        return False
    chest_ctrl = lr._get_meta_attr(sw, "rtSpineChestIk")
    waist = lr._get_meta_attr(sw, "rtSpineWaist")
    root = lr._get_meta_attr(sw, "rtRootGrp")
    if not (chest_ctrl and waist and root and cmds.objExists(chest_ctrl) and cmds.objExists(waist)):
        raise RuntimeError(T("Spine rig data is incomplete. Please rebuild."))
    chest_space = parent_of(parent_of(chest_ctrl))
    old = [c for c in dict.fromkeys(cmds.listConnections(chest_space, source=True, destination=False,
                                                          type="parentConstraint") or [])]
    if not old:
        raise RuntimeError(T("Chest space constraint not found. Please rebuild."))
    targets = cmds.parentConstraint(old[0], q=True, targetList=True) or []
    space_a = targets[0] if targets else None
    if not space_a or not cmds.objExists(space_a):
        raise RuntimeError(T("Chest space target not found. Please rebuild."))
    space_a = cmds.ls(space_a, long=True)[0]
    sys_grp = _child_grp(root, "_SYS_grp")
    cons_grp = _child_grp(root, "_constraints_grp")

    # Offsets must be captured at rest: zero the hips for a moment (keys are untouched).
    hips = lr._get_meta_attr(sw, "rtSpineHips")
    saved = {}
    if hips and cmds.objExists(hips):
        for a in ("translateX", "translateY", "translateZ", "rotateX", "rotateY", "rotateZ"):
            plug = hips + "." + a
            try:
                if cmds.getAttr(plug, settable=True):
                    saved[plug] = cmds.getAttr(plug)
                    cmds.setAttr(plug, 0.0)
            except Exception:
                pass
    try:
        cmds.xform(chest_space, q=True, ws=True, m=True)  # evaluate before deleting
        for r in cmds.listConnections(chest_ctrl + ".FollowHips", destination=True, source=False,
                                      type="reverse") or []:
            cmds.delete(r)
        cmds.delete(old)
        name = lr._get_meta_attr(sw, "rtLimbName", "Spine")
        _setup_chest_space(name, chest_ctrl, chest_space, space_a, waist, sys_grp, cons_grp)
    finally:
        for plug, v in saved.items():
            try:
                cmds.setAttr(plug, v)
            except Exception:
                pass
    lr._add_meta_attr(sw, "rtSpineChestSpaceVer", "2")
    return True
