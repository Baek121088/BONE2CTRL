# -*- coding: utf-8 -*-
"""Quick Menu (1-Click Full Character Rig + Auto-Detected Finger Controls) for BONE2CTRL.

Detects and builds an entire character control rig in one click — directly on ANY
imported skeleton (MMD/PMX, VRM, Mixamo, Unreal, Standard Maya, Advanced Skeleton, or
custom) without requiring guide joints:
  - Main root control (square at floor level, works on both MMD root-above-hips
    and VRM/Mixamo hips-as-root skeletons with zero double-transforms)
  - Spine (Spline IK/FK + Hips) + Neck (Circle) + Head (Cube)
  - Left & Right Clavicles / Shoulders (FK controls following Chest)
  - Left & Right Arms (IK/FK)
  - Left & Right Legs (IK/FK + mesh-aware FootRoll)
  - Auto-detected Left & Right Finger Controllers:
      * Individual phalanx-aligned FK rings on every animatable finger joint
      * Optional master Finger Roll / Grip controller layered via offsetParentMatrix
"""

import json

from maya import cmds

from . import bone_sense, character, finger_roll, limb_rig, orient_fk, spine_rig
from .character import bone_name
from .i18n import T
from . import layers
from .layers import sort_after
from .stretch_layer import paused
from .math_utils import (
    in_root_namespace,
    char_unit,
    skeleton_bounds,
    dist,
    dot,
    get_str_attr,
    make_curve,
    mul_s,
    norm,
    parent_of,
    resolve_path_list,
    rot3,
    set_curve_color,
    set_curve_width,
    set_outliner_color,
    short_name,
    sub,
    top_joint_ancestor,
    undoable,
    unique_name,
    vlen,
    world_matrix,
    world_pos,
)

META = "rtQuickRig"
RIG_GRP_NAME = "QuickRig_grp"

_RGB_MAIN = (1.0, 0.88, 0.18)
_RGB_CLAV = {"L": (1.0, 0.42, 0.25), "R": (0.28, 0.62, 1.0)}
_RGB_FINGER = {"L": (1.0, 0.55, 0.22), "R": (0.28, 0.80, 1.0), "C": (1.0, 0.88, 0.18)}

_CLAV_SKIP_TOKENS = (
    "helper", "twist", "cancel",
    "katap", "katac", "肩p", "肩c", "補助", "辅助",
    "claviclep", "claviclec", "scapulap", "scapulac",
    "shoulderp", "shoulderc", "collarp", "collarc",
)
_CLAV_TOKENS = ("clavicle", "collar", "scapula", "shoulder", "kata", "肩", "锁骨", "쇄골")

_UTILITY_TYPES = (
    "multiplyDivide", "plusMinusAverage", "multDoubleLinear", "addDoubleLinear", "multDL", "addDL",
    "clamp", "condition", "reverse", "blendTwoAttr", "distanceBetween",
    "decomposeMatrix", "composeMatrix", "multMatrix", "inverseMatrix", "unitConversion", "setRange",
    "animCurveTL", "animCurveTA", "animCurveTU", "animCurveUU", "animCurveUL", "animCurveUA",
)


def _notify(progress, pct, msg):
    if progress:
        try:
            progress(pct, msg)
        except Exception:
            pass


def _store(node, attr, value):
    if not cmds.attributeQuery(attr, node=node, exists=True):
        cmds.addAttr(node, longName=attr, dataType="string")
    cmds.setAttr("{}.{}".format(node, attr), str(value), type="string")


def _read(node, attr):
    if node and cmds.objExists(node) and cmds.attributeQuery(attr, node=node, exists=True):
        return cmds.getAttr("{}.{}".format(node, attr)) or ""
    return ""


def _local_dir_from_rot3(r_rows, world_vec):
    """Pure-math projection of world direction `world_vec` into a node's local orthonormal frame."""
    u = norm(world_vec)
    if vlen(u) < 1e-6:
        return [1.0, 0.0, 0.0]
    lx = dot(u, r_rows[0])
    ly = dot(u, r_rows[1])
    lz = dot(u, r_rows[2])
    out = norm([lx, ly, lz])
    return out if vlen(out) > 1e-6 else [1.0, 0.0, 0.0]


def _local_dir(joint, world_vec):
    """Project world vector into `joint`'s local rotation frame."""
    return _local_dir_from_rot3(rot3(world_matrix(joint)), world_vec)


def _offset_curve_cvs(ctrl, dx, dy, dz):
    for shp in cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []:
        cmds.move(dx, dy, dz, shp + ".cv[*]", relative=True, objectSpace=True)


def _make_phalanx_circle(name, local_normal, radius, shift_vec, rgb, width=1.6):
    """Create a circle curve normal to `local_normal` with CVs shifted by `shift_vec` (pivot stays at origin)."""
    crv = cmds.circle(
        normal=(local_normal[0], local_normal[1], local_normal[2]),
        radius=max(float(radius), 1e-4),
        sections=8,
        constructionHistory=False,
        name=unique_name(name),
    )[0]
    crv = cmds.ls(crv, long=True)[0]
    if shift_vec and vlen(shift_vec) > 1e-6:
        _offset_curve_cvs(crv, shift_vec[0], shift_vec[1], shift_vec[2])
    set_curve_color(crv, rgb)
    set_curve_width(crv, width)
    return crv


def _animatable_finger_joints(chain):
    """Return animatable phalanx joints from a detected finger chain (excluding tip-only end nubs)."""
    out = []
    n = len(chain)
    for i, j in enumerate(chain):
        if i == n - 1 and n >= 2:
            if finger_roll._is_tip_like(j):
                continue
            # A 4+ joint chain's final leaf is almost always an end nub (e.g. IndexFinger4 / *先 / *End)
            if n >= 4 and not (cmds.listRelatives(j, children=True, type="joint") or []):
                continue
        out.append(j)
    return out or list(chain[:-1] or chain)


def _is_clavicle_skip_name(short_n, namae=""):
    """True for MMD shoulder helper/cancel dummies (肩P, 肩C, ClavicleP/C, ScapulaP/C, etc.)."""
    low = (str(short_n or "") + " " + str(namae or "")).lower()
    return any(sk in low for sk in _CLAV_SKIP_TOKENS)


def _is_clavicle_name(short_n, namae=""):
    """True for real clavicle / scapula / collar / shoulder-root names (excluding helpers & upperarm)."""
    if _is_clavicle_skip_name(short_n, namae):
        return False
    sn_low = str(short_n or "").lower()
    low = (sn_low + " " + str(namae or "")).lower()
    # Advanced Skeleton names the upper arm "Shoulder_L/R" (while clavicle is "Scapula_L/R")!
    if sn_low in ("shoulder_l", "shoulder_r") or "shoulderpart" in sn_low:
        return False
    return any(tok in low for tok in _CLAV_TOKENS)


def _detect_clavicle(chest, arm_start):
    """Find the real clavicle/scapula joint sitting between `chest` and `arm_start` (or None)."""
    if not arm_start or not cmds.objExists(arm_start):
        return None
    chest_long = (cmds.ls(chest, long=True) or [None])[0] if chest and cmds.objExists(chest) else None
    cur = parent_of(arm_start)
    chain_between = []
    for _ in range(6):
        if not cur or cmds.nodeType(cur) != "joint":
            break
        if chest_long and cur == chest_long:
            break
        chain_between.append(cur)
        cur = parent_of(cur)
    if not chain_between:
        return None

    # Filter out MMD 肩P / 肩C / ClavicleP / ClavicleC / ScapulaP / ScapulaC / helper / twist nodes
    clean = [
        j for j in chain_between
        if not _is_clavicle_skip_name(bone_name(j), get_str_attr(j, "namae", ""))
    ]
    candidates = clean or chain_between

    # Prefer explicit real clavicle/scapula/collar token match
    for j in candidates:
        if _is_clavicle_name(bone_name(j), get_str_attr(j, "namae", "")):
            return j
    for j in candidates:
        if bone_sense.part_of(j) == "clavicle":
            return j
    # If there is exactly one clean joint directly between chest and upper arm, that's the clavicle
    if chest_long and len(candidates) == 1 and candidates[0] in clean:
        return candidates[0]
    return None


def _detect_clavicles_fallback(clav_l=None, clav_r=None):
    """Fallback scan for explicit clavicle/scapula joints when an arm or chest wasn't detected."""
    if clav_l and clav_r:
        return clav_l, clav_r
    all_joints = [
        j for j in character.scan_joints()
        if not limb_rig._is_rig_internal_joint(j) and not limb_rig._is_helper_joint(j)
    ]
    for j in all_joints:
        sn = bone_name(j)
        nm = get_str_attr(j, "namae", "")
        if not _is_clavicle_name(sn, nm):
            continue
        side = finger_roll._side_of(j)
        if side == "L" and not clav_l:
            clav_l = j
        elif side == "R" and not clav_r:
            clav_r = j
    return clav_l, clav_r


def _detect_hands_fallback(left_hand=None, right_hand=None):
    """Find Left & Right hand joints directly from finger hierarchies when arms weren't found."""
    if left_hand and right_hand:
        return left_hand, right_hand
    all_joints = [
        j for j in character.scan_joints()
        if not limb_rig._is_rig_internal_joint(j) and not limb_rig._is_helper_joint(j)
    ]
    best = {"L": (0.0, left_hand), "R": (0.0, right_hand)}
    for j in all_joints:
        side = finger_roll._side_of(j)
        if side not in ("L", "R") or best[side][1] is not None and (
            (side == "L" and left_hand) or (side == "R" and right_hand)
        ):
            continue
        roots = finger_roll._finger_roots(j)
        if len(roots) < 2:
            continue
        chains = [c for c in (finger_roll._chain(r) for r in roots) if len(c) >= 2]
        if len(chains) < 2:
            continue
        low = (bone_name(j) + " " + get_str_attr(j, "namae", "")).lower()
        score = len(chains) * 15.0 + sum(len(c) for c in chains) * 2.0
        if any(tok in low for tok in ("hand", "wrist", "tekubi", "手首", "手腕")):
            score += 40.0
        if score > best[side][0]:
            best[side] = (score, j)
    return left_hand or best["L"][1], right_hand or best["R"][1]


def _inspect_hand_fingers(hand):
    """Detect all finger chains + animatable phalanx joints for one hand."""
    if not hand or not cmds.objExists(hand):
        return None
    info = finger_roll.detect_fingers(hand)
    if not info.get("fingers"):
        return None
    anim_map = {}
    total_joints = 0
    for fname, chain in info["fingers"].items():
        aj = _animatable_finger_joints(chain)
        anim_map[fname] = aj
        total_joints += len(aj)
    return {
        "hand": info["hand"],
        "side": info["side"],
        "fingers": info["fingers"],
        "anim_joints": anim_map,
        "finger_count": len(info["fingers"]),
        "joint_count": total_joints,
        "has_roll": bool(finger_roll.find_finger_roll(info["hand"])),
        "info": info,
    }


def _sole_heights(*legs):
    """Ground height below each detected foot, only where a skinned foot mesh was measured."""
    from .motion import detect

    out = []
    for leg in legs:
        if not leg:
            continue
        try:
            info, _ball = detect(leg)
        except Exception:
            continue
        if info.get("from_mesh"):
            out.append(info["ground_y"])
    return out


LOOSE_NAME = "QuickRig_loose_bone"


def _loose_roots(top_root):
    """Bones of this character with mesh on them that are not part of its skeleton, nor moved by anything.

    A sword or a chair in the scene is not meant: the bone shares a mesh or the model's group with the skeleton.
    """
    def skins(j):
        return set(cmds.listConnections(j + ".worldMatrix[0]", s=False, d=True, type="skinCluster") or [])

    def tree(j):
        return [j] + (cmds.listRelatives(j, allDescendents=True, type="joint", fullPath=True) or [])

    own = set().union(*[skins(j) for j in tree(top_root)])
    group = top_root.split("|")[1] if top_root.count("|") > 1 else None
    out = []
    for j in character.scan_joints():
        if j == top_root or j.startswith(top_root + "|") or cmds.listRelatives(j, parent=True, type="joint"):
            continue
        if any(cmds.connectionInfo(j + "." + a, isDestination=True) or cmds.getAttr(j + "." + a, lock=True)
               for a in ("tx", "ty", "tz", "rx", "ry", "rz", "translate", "rotate")):
            continue
        worn = set().union(*[skins(b) for b in tree(j)])
        if worn & own or (worn and j.split("|")[1] == group):
            out.append(j)
    return out


def _measure(top_root, legs, joints):
    """(floor height, character height)"""
    bounds = skeleton_bounds(top_root) if top_root and cmds.objExists(top_root) else None
    if bounds:
        min_y, max_y = bounds[1]
    else:
        ys = [world_pos(j)[1] for j in joints] if joints else [0.0, 160.0]
        min_y, max_y = min(ys), max(ys)
    # The character stands on its soles: hanging cloth, tails or props are not the floor.
    soles = _sole_heights(*legs)
    if soles:
        min_y = min(soles)
    floor_y = 0.0 if abs(min_y) < (max_y - min_y) * 0.08 else min_y
    return floor_y, max(max_y - floor_y, 1e-3)


@character.scoped
def detect_quick_rig(progress=None):
    """Auto-detect Spine, Neck, Head, Clavicles, Arms, Legs, and Left/Right Fingers in one pass.

    With several characters in the scene, the selected one is detected (see character.choose).
    """
    _notify(progress, 12, T("Detecting spine, neck & head…"))
    sp = spine_rig.detect_spine()

    _notify(progress, 32, T("Detecting arms & clavicles…"))
    left_arm = limb_rig.detect_mmd_limb("Left Arm")
    right_arm = limb_rig.detect_mmd_limb("Right Arm")

    _notify(progress, 55, T("Detecting legs & feet…"))
    left_leg = limb_rig.detect_mmd_limb("Left Leg")
    right_leg = limb_rig.detect_mmd_limb("Right Leg")

    chest = sp.get("chest")
    clav_l = _detect_clavicle(chest, left_arm["start"]) if left_arm else None
    clav_r = _detect_clavicle(chest, right_arm["start"]) if right_arm else None
    if not (chest and left_arm and right_arm):
        by_name = _detect_clavicles_fallback(clav_l, clav_r)
        # With the arm known, only a joint above it can be its clavicle
        clav_l, clav_r = [c if not arm or not c or arm["start"].startswith(c + "|") else None
                          for c, arm in zip(by_name, (left_arm, right_arm))]

    _notify(progress, 75, T("Auto-detecting left & right fingers…"))
    lh = left_arm["end"] if left_arm else None
    rh = right_arm["end"] if right_arm else None
    lh, rh = _detect_hands_fallback(lh, rh)
    fing_l = _inspect_hand_fingers(lh) if lh else None
    fing_r = _inspect_hand_fingers(rh) if rh else None

    # Character root, floor height, and total height
    sample_joints = [
        j for j in (
            sp.get("waist"), sp.get("chest"), sp.get("neck"), sp.get("head"),
            left_arm["start"] if left_arm else None,
            right_arm["start"] if right_arm else None,
            left_leg["start"] if left_leg else None,
            left_leg["end"] if left_leg else None,
            left_leg["ball"] if left_leg else None,
            right_leg["end"] if right_leg else None,
            right_leg["ball"] if right_leg else None,
        )
        if j and cmds.objExists(j)
    ]
    top_root = None
    for j in (sp.get("waist"), left_leg["start"] if left_leg else None, left_arm["start"] if left_arm else None):
        if j and cmds.objExists(j):
            top_root = top_joint_ancestor(j)
            if top_root:
                break

    all_char_joints = []
    if top_root and cmds.objExists(top_root):
        all_char_joints = [top_root] + [
            j for j in (cmds.listRelatives(top_root, allDescendents=True, type="joint", fullPath=True) or [])
            if not limb_rig._is_rig_internal_joint(j)
        ]
    else:
        all_char_joints = sample_joints

    floor_y, height = _measure(top_root, (left_leg, right_leg), all_char_joints)

    report = []
    warnings = []
    people = character.find()
    if len(people) > 1:
        report.append(T("Character: {} (1 of {} in the scene)").format(
            character.label(character.scan_joints()), len(people)))
    keyed = character.animated(character.scan_joints())
    if keyed:
        warnings.append(T("{} bones are animated. The rig does not play this motion; it comes back when the rig "
                          "is removed.").format(len(keyed)))

    if top_root:
        mode_note = (
            T("separate root above waist")
            if sp.get("waist") and top_root != sp.get("waist")
            else T("waist is top root")
        )
        report.append(T("Root: {} ({})").format(short_name(top_root), mode_note))
    if sp.get("ok"):
        nh = []
        if sp.get("neck"):
            nh.append(short_name(sp["neck"]))
        if sp.get("head"):
            nh.append(short_name(sp["head"]))
        nh_str = (" · " + " → ".join(nh)) if nh else ""
        report.append(
            T("Spine: {} → {} ({} joints){}").format(
                short_name(sp["waist"]), short_name(sp["chest"]), len(sp["spine"]), nh_str
            )
        )
    else:
        warnings.append(T("Spine not detected."))

    if clav_l or clav_r:
        report.append(
            T("Clavicles: L={} · R={}").format(
                short_name(clav_l) if clav_l else "-",
                short_name(clav_r) if clav_r else "-",
            )
        )

    for label, limb in (("Left Arm", left_arm), ("Right Arm", right_arm), ("Left Leg", left_leg), ("Right Leg", right_leg)):
        if limb:
            ball_s = (" → " + short_name(limb["ball"])) if limb.get("ball") else ""
            report.append(
                "{}: {} → {} → {}{}".format(
                    T(label), short_name(limb["start"]), short_name(limb["mid"]), short_name(limb["end"]), ball_s
                )
            )
        else:
            warnings.append(T("{} not detected.").format(T(label)))

    for label, finfo in (("Left Fingers", fing_l), ("Right Fingers", fing_r)):
        if finfo:
            fnames = ", ".join(finfo["fingers"].keys())
            report.append(
                T("{}: {} fingers ({} joints) [{}]").format(
                    T(label), finfo["finger_count"], finfo["joint_count"], fnames
                )
            )
        else:
            warnings.append(T("{} not detected.").format(T(label)))

    lost = not sp.get("ok") or not (left_arm and right_arm and left_leg and right_leg)
    if bone_sense.by_shape() and (left_arm or right_arm or left_leg or right_leg):
        warnings.append(T("The bone names say nothing, so the body was read from its shape. Check the list above."))
    if lost:
        warnings.append(T("Something is missing? Name the bones first: Bone Names → Auto-suggest names or Copy AI prompt "
                          "(any chatbot). AI Assistance can do it for you with an API key or a CLI."))

    found_any = bool(
        sp.get("ok") or sp.get("neck") or sp.get("head")
        or left_arm or right_arm or left_leg or right_leg or fing_l or fing_r
    )
    _notify(progress, 100, T("Detection complete"))
    return {
        "ok": found_any,
        "animated": len(keyed),
        "top_root": top_root,
        "floor_y": floor_y,
        "height": height,
        "spine": sp,
        "clavicles": {"L": clav_l, "R": clav_r},
        "arms": {"L": left_arm, "R": right_arm},
        "legs": {"L": left_leg, "R": right_leg},
        "fingers": {"L": fing_l, "R": fing_r},
        "report": report,
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Auto-Detected Finger Controllers (FK Rings + Master Finger Roll)
# ---------------------------------------------------------------------------
def _build_one_hand_fingers(
    hand,
    ctrl_size=1.0,
    include_fk=True,
    include_roll=True,
    parent=None,
    cons_grp=None,
    disconnect_existing=False,
):
    """Build phalanx-aligned FK finger rings and/or Finger Roll controller for one hand."""
    finfo = _inspect_hand_fingers(hand)
    if not finfo:
        return {"hand": hand, "side": "C", "fk_ctrls": [], "roll_ctrl": None, "roll_grp": None, "fk_grp": None}

    hand_long = finfo["hand"]
    unit = char_unit(hand_long)
    side = finfo["side"]
    rgb = _RGB_FINGER.get(side, _RGB_FINGER["C"])
    fk_ctrls = []
    fk_grp = None
    own_cons = cons_grp is None

    if include_fk:
        fk_grp = cmds.group(empty=True, name=unique_name("Hand_{}_Fingers_FK_grp".format(side)))
        if parent and cmds.objExists(parent):
            fk_grp = cmds.parent(fk_grp, parent, relative=True)[0]
        fk_grp = cmds.ls(fk_grp, long=True)[0]
        set_outliner_color(fk_grp, rgb)

        if own_cons:
            cons_grp = cmds.group(empty=True, name=unique_name("Hand_{}_Fingers_cons_grp".format(side)), parent=fk_grp)
            cmds.setAttr(cons_grp + ".visibility", 0)
            cons_grp = cmds.ls(cons_grp, long=True)[0]

        hand_space = cmds.group(empty=True, name=unique_name("Hand_{}_fingers_space".format(side)), parent=fk_grp)
        cmds.matchTransform(hand_space, hand_long, position=True, rotation=True)
        hand_space = cmds.ls(hand_space, long=True)[0]
        pc = cmds.parentConstraint(hand_long, hand_space, maintainOffset=True)[0]
        cmds.parent(pc, cons_grp)

        for fname, full_chain in finfo["fingers"].items():
            anim_joints = finfo["anim_joints"].get(fname) or []
            if not anim_joints:
                continue
            par_ctrl = hand_space
            prev_len = None
            for i, j in enumerate(anim_joints):
                existing = orient_fk.find_existing_control_for_joint(j)
                if existing and cmds.objExists(existing):
                    par_ctrl = existing
                    continue

                # Compute exact segment vector along this phalanx
                full_idx = full_chain.index(j) if j in full_chain else i
                p_cur = world_pos(j)
                if full_idx + 1 < len(full_chain):
                    p_nxt = world_pos(full_chain[full_idx + 1])
                    d_w = sub(p_nxt, p_cur)
                    seg_len = vlen(d_w)
                elif full_idx > 0:
                    p_prv = world_pos(full_chain[full_idx - 1])
                    d_w = sub(p_cur, p_prv)
                    seg_len = (prev_len * 0.72) if prev_len else (vlen(d_w) * 0.72)
                else:
                    d_w = [1.0 if side == "L" else -1.0, 0.0, 0.0]
                    seg_len = 2.0 * unit

                if seg_len < 1e-4 * unit:
                    seg_len = prev_len * 0.75 if prev_len else 1.5 * unit
                prev_len = seg_len

                u_local = _local_dir(j, d_w)
                rad = max(seg_len * 0.42, 0.22 * unit) * float(ctrl_size)
                shift = mul_s(u_local, seg_len * 0.35)

                off = cmds.group(empty=True, name=unique_name(short_name(j) + "_ctrl_offset"), parent=par_ctrl)
                cmds.matchTransform(off, j, position=True, rotation=True)
                off = cmds.ls(off, long=True)[0]

                ctrl = _make_phalanx_circle(
                    short_name(j) + "_ctrl",
                    local_normal=u_local,
                    radius=rad,
                    shift_vec=shift,
                    rgb=rgb,
                    width=1.6,
                )
                ctrl = cmds.parent(ctrl, off, relative=True)[0]
                ctrl = cmds.ls(off + "|" + short_name(ctrl), long=True)[0]

                for a in ("translateX", "translateY", "translateZ", "scaleX", "scaleY", "scaleZ", "visibility"):
                    cmds.setAttr("{}.{}".format(ctrl, a), lock=True, keyable=False, channelBox=False)
                _store(ctrl, "rtControlRole", "FK")
                _store(ctrl, "rtDrivenJoint", short_name(j))

                if disconnect_existing:
                    limb_rig._disconnect_transform_drivers(j)
                oc = cmds.orientConstraint(ctrl, j, maintainOffset=True)[0]
                cmds.setAttr(oc + ".interpType", 2)  # Shortest quaternion
                cmds.parent(oc, cons_grp)

                fk_ctrls.append(ctrl)
                par_ctrl = ctrl

    roll_ctrl = None
    roll_grp = None
    if include_roll and not finger_roll.find_finger_roll(hand_long):
        try:
            rres = finger_roll.build_finger_roll(hand_long, size=float(ctrl_size))
            roll_ctrl = rres["ctrl"]
            roll_grp = rres["grp"]
            if parent and cmds.objExists(parent) and roll_grp and cmds.objExists(roll_grp):
                roll_ctrl_sn = short_name(roll_ctrl)
                roll_grp = cmds.ls(cmds.parent(roll_grp, parent)[0], long=True)[0]
                cands = cmds.listRelatives(roll_grp, allDescendents=True, type="transform", fullPath=True) or []
                for c in cands:
                    if short_name(c) == roll_ctrl_sn:
                        roll_ctrl = c
                        break
                if roll_ctrl and cmds.objExists(roll_ctrl):
                    _store(roll_ctrl, "rtFingerGrp", roll_grp)
        except Exception as exc:
            cmds.warning("QuickRig FingerRoll ({}) skipped: {}".format(side, exc))

    return {
        "hand": hand_long,
        "side": side,
        "finger_count": finfo["finger_count"],
        "fk_ctrls": fk_ctrls,
        "fk_grp": fk_grp,
        "roll_ctrl": roll_ctrl,
        "roll_grp": roll_grp,
    }


@undoable
@sort_after
@paused()
@in_root_namespace
def build_auto_finger_controls(
    left_hand=None,
    right_hand=None,
    ctrl_size=1.0,
    include_fk=True,
    include_roll=True,
    disconnect_existing=False,
    progress=None,
):
    """Auto-detect Left & Right hands/fingers and build FK finger rings + Finger Roll controllers."""
    _notify(progress, 15, T("Auto-detecting hands & finger chains…"))
    if not left_hand and not right_hand:
        with character.scope(character.choose()):
            la = limb_rig.detect_mmd_limb("Left Arm")
            ra = limb_rig.detect_mmd_limb("Right Arm")
            left_hand = la["end"] if la else None
            right_hand = ra["end"] if ra else None
            left_hand, right_hand = _detect_hands_fallback(left_hand, right_hand)

    hands = [(s, h) for s, h in (("L", left_hand), ("R", right_hand)) if h and cmds.objExists(h)]
    if not hands:
        raise RuntimeError(T("No hand / finger joints detected in the scene."))

    root_grp = cmds.ls(cmds.group(empty=True, name=unique_name("AutoFingers_RIG_grp")), long=True)[0]
    set_outliner_color(root_grp, (1.0, 0.72, 0.35))
    cons_grp = cmds.ls(
        cmds.group(empty=True, name=unique_name("AutoFingers_constraints_grp"), parent=root_grp), long=True
    )[0]
    cmds.setAttr(cons_grp + ".visibility", 0)

    results = {}
    total_fk = 0
    total_roll = 0
    for idx, (side, h) in enumerate(hands):
        _notify(progress, 35 + idx * 30, T("Building {} hand finger controls…").format(T("Left") if side == "L" else T("Right")))
        r = _build_one_hand_fingers(
            h,
            ctrl_size=ctrl_size,
            include_fk=include_fk,
            include_roll=include_roll,
            parent=root_grp,
            cons_grp=cons_grp,
            disconnect_existing=disconnect_existing,
        )
        results[side] = r
        total_fk += len(r["fk_ctrls"])
        total_roll += int(bool(r["roll_ctrl"]))

    if total_fk == 0 and total_roll == 0:
        cmds.delete(root_grp)
        raise RuntimeError(T("No finger chains (2+ joints) were found on the detected hands."))

    _notify(progress, 100, T("Done"))
    return {
        "root_grp": root_grp,
        "hands": results,
        "fk_count": total_fk,
        "roll_count": total_roll,
    }


# ---------------------------------------------------------------------------
# Clavicle Helper
# ---------------------------------------------------------------------------
def _shoulder_band_points(clav_j, p_c, p_a, side, height, ctrl_size):
    """Closed arched band floating over the shoulder, in the clavicle joint's local space."""
    out = norm([p_a[0] - p_c[0], 0.0, p_a[2] - p_c[2]])
    if vlen(out) < 1e-6:
        out = [1.0 if side == "L" else -1.0, 0.0, 0.0]
    front = [-out[2], 0.0, out[0]]
    half = height * 0.028 * ctrl_size     # along the shoulder line
    depth = height * 0.020 * ctrl_size    # front / back
    rise = height * 0.012 * ctrl_size     # arch
    lift = height * 0.030                 # clearance above the shoulder joint
    shift = height * 0.026                # outward, away from neck and hair
    base_y = max(p_a[1], p_c[1]) + lift
    r_rows = rot3(world_matrix(clav_j))

    def local(t, w):
        wp = [
            p_a[0] + out[0] * (half * t + shift) + front[0] * depth * w,
            base_y + rise * (1.0 - t * t),
            p_a[2] + out[2] * (half * t + shift) + front[2] * depth * w,
        ]
        d = sub(wp, p_c)
        return tuple(dot(d, r_rows[k]) for k in range(3))

    ts = [-1.0 + 0.25 * i for i in range(9)]
    pts = [local(t, 1.0) for t in ts] + [local(t, -1.0) for t in reversed(ts)]
    return pts + pts[:1]


def _build_clavicle_ctrl(
    clav_j, arm_start_j, side, ctrl_size, parent_grp, cons_grp, chest_j=None, disconnect_existing=True,
    height=160.0,
):
    """Build a shoulder/clavicle FK control: an arched band over the shoulder, pivot on the clavicle.

    Sized from the character height: clavicle bones are so short on MMD / VRM models that a
    control sized from the bone disappears inside the shoulder mesh.
    """
    existing = orient_fk.find_existing_control_for_joint(clav_j)
    if existing and cmds.objExists(existing):
        return existing, False

    p_c = world_pos(clav_j)
    p_a = world_pos(arm_start_j) if arm_start_j and cmds.objExists(arm_start_j) else [
        p_c[0] + (0.06 if side == "L" else -0.06) * float(height), p_c[1], p_c[2]
    ]

    off = cmds.group(empty=True, name=unique_name("Clavicle_{}_ctrl_offset".format(side)), parent=parent_grp)
    cmds.matchTransform(off, clav_j, position=True, rotation=True)
    off = cmds.ls(off, long=True)[0]

    # If the immediate parent is an MMD 肩P/ClavicleP dummy, follow Chest directly when available.
    par_j = parent_of(clav_j)
    if par_j and _is_clavicle_skip_name(bone_name(par_j), get_str_attr(par_j, "namae", "")) and chest_j and cmds.objExists(chest_j):
        follow_j = chest_j
    else:
        follow_j = par_j
    if follow_j and cmds.objExists(follow_j):
        pc = cmds.parentConstraint(follow_j, off, maintainOffset=True)[0]
        cmds.parent(pc, cons_grp)

    ctrl = cmds.curve(
        degree=1,
        point=_shoulder_band_points(clav_j, p_c, p_a, side, float(height), float(ctrl_size)),
        name=unique_name("Clavicle_{}_ctrl".format(side)),
    )
    set_curve_color(ctrl, _RGB_CLAV.get(side, _RGB_MAIN))
    set_curve_width(ctrl, 3.0)
    ctrl = cmds.parent(ctrl, off, relative=True)[0]
    ctrl = cmds.ls(off + "|" + short_name(ctrl), long=True)[0]
    for a in ("translateX", "translateY", "translateZ", "scaleX", "scaleY", "scaleZ", "visibility"):
        cmds.setAttr("{}.{}".format(ctrl, a), lock=True, keyable=False, channelBox=False)
    _store(ctrl, "rtControlRole", "FK")
    _store(ctrl, "rtDrivenJoint", short_name(clav_j))

    if disconnect_existing:
        limb_rig._disconnect_transform_drivers(clav_j)
        # Also neutralize any MMD shoulder-cancel helper (肩C / ClavicleC / ScapulaC) sitting between
        # clav_j and arm_start_j so rotating Clavicle_ctrl isn't canceled back out by an MMD expression!
        if arm_start_j and cmds.objExists(arm_start_j):
            mid = parent_of(arm_start_j)
            for _ in range(4):
                if not mid or mid == clav_j or cmds.nodeType(mid) != "joint":
                    break
                if _is_clavicle_skip_name(bone_name(mid), get_str_attr(mid, "namae", "")):
                    limb_rig._disconnect_transform_drivers(mid)
                mid = parent_of(mid)
    oc = cmds.orientConstraint(ctrl, clav_j, maintainOffset=True)[0]
    cmds.setAttr(oc + ".interpType", 2)
    cmds.parent(oc, cons_grp)
    return ctrl, True


# ---------------------------------------------------------------------------
# 1-Click Full Character Rig Build
# ---------------------------------------------------------------------------
def list_quick_rigs():
    return character.having(META)


@undoable
@sort_after
@in_root_namespace
def build_quick_rig(
    detection=None,
    build_main=True,
    build_spine=True,
    build_neck_head=True,
    build_clavicles=True,
    build_left_arm=True,
    build_right_arm=True,
    build_left_leg=True,
    build_right_leg=True,
    build_fingers=True,
    include_finger_fk=True,
    include_finger_roll=True,
    ctrl_size=1.0,
    default_ik_legs=True,
    default_ik_arms=False,
    default_ik_spine=True,
    include_foot_roll=True,
    squash_stretch=False,
    pv_follow=True,
    ik_space="root",
    hands_follow_hips=False,
    feet_follow_hips=False,
    arms_keep_world=False,
    auto_shoulder=False,
    disconnect_existing=True,
    adopt_existing_fk=True,
    reuse_existing_fk=True,
    progress=None,
    build_skirt=False,
):
    """Build Spine, Neck, Head, Clavicles, Arms, Legs (+ FootRoll) and Auto-Detected Fingers in one click."""
    options = dict(locals())
    options.pop("detection")
    _notify(progress, 5, T("1/7 Detecting full character skeleton…"))
    if detection is None:
        detection = detect_quick_rig()
    if not detection.get("ok"):
        raise RuntimeError(T("No character skeleton detected. Import a character or scan bones first."))
    root = detection.get("top_root")
    with character.scope_of(root):
        return _build_quick_rig(detection, **options)


def _refuse_second_rig(detection, spine, limbs):
    """A part can carry one rig: a second one on top would only give dead controls."""
    root = detection.get("top_root")
    if not root:
        return
    mine = [g + "|" for g in character.rigs_of(character.scan_joints())]
    taken = set()
    for rig in mine:
        for attr in ("rtBindJoints", "rtSpineJoints"):
            for n in cmds.ls("*." + attr, "*:*." + attr, objectsOnly=True, long=True) or []:
                if n.startswith(rig):
                    taken.update(resolve_path_list(get_str_attr(n, attr), n))
    wanted = [limb["start"] for limb in limbs if limb] + ([spine["chest"]] if spine and spine.get("chest") else [])
    if taken & set(wanted):
        message = T("This character already has a rig. Remove it first, then build again.")
        if len(character.find()) > 1:
            message += " " + T("To rig another character, click its body or any of its bones first.")
        raise RuntimeError(message)


@paused()
def _build_quick_rig(
    detection,
    build_main,
    build_spine,
    build_neck_head,
    build_clavicles,
    build_left_arm,
    build_right_arm,
    build_left_leg,
    build_right_leg,
    build_fingers,
    include_finger_fk,
    include_finger_roll,
    ctrl_size,
    default_ik_legs,
    default_ik_arms,
    default_ik_spine,
    include_foot_roll,
    squash_stretch,
    pv_follow,
    ik_space,
    hands_follow_hips,
    feet_follow_hips,
    arms_keep_world,
    auto_shoulder,
    disconnect_existing,
    adopt_existing_fk,
    reuse_existing_fk,
    progress,
    build_skirt,
):
    _refuse_second_rig(detection, detection["spine"] if build_spine else None, [
        detection[kind][side] for kind, side, on in (
            ("arms", "L", build_left_arm), ("arms", "R", build_right_arm),
            ("legs", "L", build_left_leg), ("legs", "R", build_right_leg)) if on])
    warnings = []
    if detection.get("top_root") and cmds.objExists(detection["top_root"]):
        character.restore_drivers(detection["top_root"])  # a rig group deleted by hand left them behind
    moved = character.fix_meshes(character.scan_joints())
    if moved:
        warnings.append(T("{} meshes had moved twice as far as their bones. They are back on the bones.").format(len(moved)))
        legs = detection["legs"]
        detection["floor_y"], detection["height"] = _measure(
            detection.get("top_root"), (legs["L"], legs["R"]), character.scan_joints())

    sp = detection["spine"]
    waist = sp.get("waist")
    chest = sp.get("chest")
    neck = sp.get("neck")
    head = sp.get("head")
    top_root = detection.get("top_root")
    floor_y = float(detection.get("floor_y", 0.0))
    height = float(detection.get("height", 160.0))
    waist_is_top = bool(top_root and waist and top_root == waist)

    # Snapshot rest poses of all character joints for clean 1-click removal
    rest_snapshot = {}
    loose = _loose_roots(top_root) if build_main and top_root and cmds.objExists(top_root) else []
    if top_root and cmds.objExists(top_root):
        all_j = [
            j for r in [top_root] + loose
            for j in [r] + (cmds.listRelatives(r, allDescendents=True, type="joint", fullPath=True) or [])
            if j == top_root or not limb_rig._is_rig_internal_joint(j)
        ]
        for j in all_j:
            try:
                rest_snapshot[short_name(j)] = [
                    list(cmds.getAttr(j + "." + a)[0]) for a in ("translate", "rotate", "scale")
                ]
            except Exception:
                pass

    rig_grp = cmds.ls(cmds.group(empty=True, name=unique_name(RIG_GRP_NAME)), long=True)[0]
    set_outliner_color(rig_grp, (0.35, 0.88, 0.65))
    cons_grp = cmds.ls(
        cmds.group(empty=True, name=unique_name("QuickRig_constraints_grp"), parent=rig_grp), long=True
    )[0]
    cmds.setAttr(cons_grp + ".visibility", 0)

    built_parts = []

    # 1. Main Root Control
    _notify(progress, 16, T("2/7 Creating Main root control…"))
    main_ctrl = None
    if build_main and top_root and cmds.objExists(top_root):
        p_top = world_pos(top_root)
        main_pos = [p_top[0], floor_y, p_top[2]]
        main_off = cmds.ls(
            cmds.group(empty=True, name=unique_name("QuickRig_Main_ctrl_offset"), parent=rig_grp), long=True
        )[0]
        cmds.xform(main_off, ws=True, t=main_pos)
        main_ctrl = make_curve("Square", normal="Y", radius=height * 0.24 * float(ctrl_size),
                               name=unique_name("QuickRig_Main_ctrl"))
        main_ctrl = cmds.parent(main_ctrl, main_off, relative=True)[0]
        main_ctrl = cmds.ls(main_off + "|" + short_name(main_ctrl), long=True)[0]
        set_curve_color(main_ctrl, _RGB_MAIN)
        set_curve_width(main_ctrl, 2.6)
        for a in ("scaleX", "scaleY", "scaleZ", "visibility"):
            cmds.setAttr("{}.{}".format(main_ctrl, a), lock=True, keyable=False, channelBox=False)
        _store(main_ctrl, "rtControlRole", "Main")
        if not waist_is_top:
            existing_top = orient_fk.find_existing_control_for_joint(top_root)
            if not existing_top:
                if disconnect_existing:
                    limb_rig._disconnect_transform_drivers(top_root)
                pc = cmds.parentConstraint(main_ctrl, top_root, maintainOffset=True)[0]
                cmds.parent(pc, cons_grp)
        for j in loose:  # they carry mesh but hang on nothing: without this they stay behind
            pc = cmds.parentConstraint(main_ctrl, j, maintainOffset=True, name=unique_name(LOOSE_NAME))[0]
            cmds.parent(pc, cons_grp)
        built_parts.append(T("Main"))

    # When waist IS the top joint and Main exists, drive IK groups & spine root space from Main
    # directly (with ik_space='world' inside limb_rig) so rotating Hips never drags planted feet!
    use_main_space = bool(main_ctrl and waist_is_top)
    ik_from_main = use_main_space and ik_space == "root"
    eff_ik_space = "world" if ik_from_main else ik_space

    # 2. Spine + Neck (Circle) + Head (Cube)
    _notify(progress, 30, T("3/7 Building Spine, Neck & Head…"))
    spine_res = None
    if build_spine and sp.get("ok"):
        try:
            spine_res = spine_rig.build_spine_rig(
                waist=waist,
                chest=chest,
                neck=neck or "",
                head=head or "",
                name="Spine",
                ctrl_size=float(ctrl_size),
                default_ik=bool(default_ik_spine),
                reuse_existing_fk=reuse_existing_fk,
                make_hips_ctrl=True,
                disconnect_existing=disconnect_existing,
                chest_follow_hips=1.0,
                build_neck_head=bool(build_neck_head),
                parent=rig_grp,
            )
            if use_main_space:
                hips_ctrl = spine_res.get("hips_ctrl")
                hips_off = parent_of(hips_ctrl) if hips_ctrl else None
                if hips_off and cmds.objExists(hips_off):
                    pc = cmds.parentConstraint(main_ctrl, hips_off, maintainOffset=True)[0]
                    cmds.parent(pc, cons_grp)
                ws = spine_res.get("world_space")
                if ws and cmds.objExists(ws):
                    pc = cmds.parentConstraint(main_ctrl, ws, maintainOffset=True)[0]
                    cmds.parent(pc, cons_grp)
            if not spine_res.get("pelvis_ctrl"):
                warnings.append(T(spine_rig.NO_PELVIS))
            sp_label = T("Spine")
            if spine_res.get("neck_ctrl") and spine_res.get("head_ctrl"):
                sp_label += " + " + T("Neck (circle)") + " + " + T("Head (cube)")
            elif spine_res.get("neck_ctrl"):
                sp_label += " + " + T("Neck (circle)")
            elif spine_res.get("head_ctrl"):
                sp_label += " + " + T("Head (cube)")
            built_parts.append(sp_label)
        except Exception as exc:
            warnings.append(T("Spine skipped: {}").format(exc))
    elif build_neck_head and (neck or head):
        try:
            nh_res = spine_rig.build_neck_head_rig(
                neck=neck or "",
                head=head or "",
                name="HeadNeck",
                ctrl_size=float(ctrl_size),
                disconnect_existing=disconnect_existing,
                parent=rig_grp,
            )
            built_parts.append(T("Neck (circle)") + " + " + T("Head (cube)"))
            spine_res = nh_res
        except Exception as exc:
            warnings.append(T("Neck/Head skipped: {}").format(exc))

    # 3. Clavicles / Shoulders
    _notify(progress, 46, T("4/7 Building Clavicle controls…"))
    clav_ctrls = []
    if build_clavicles:
        clav_grp = None
        for side, arm_enabled in (("L", build_left_arm), ("R", build_right_arm)):
            clav_j = detection["clavicles"].get(side)
            arm_info = detection["arms"].get(side)
            if not clav_j or not cmds.objExists(clav_j):
                continue
            if clav_grp is None:
                clav_grp = cmds.ls(
                    cmds.group(empty=True, name=unique_name("QuickRig_Clavicles_grp"), parent=rig_grp), long=True
                )[0]
            try:
                c_ctrl, created_new = _build_clavicle_ctrl(
                    clav_j,
                    arm_info["start"] if arm_info else None,
                    side=side,
                    ctrl_size=ctrl_size,
                    parent_grp=clav_grp,
                    cons_grp=cons_grp,
                    chest_j=chest,
                    disconnect_existing=disconnect_existing,
                    height=height,
                )
                if created_new:
                    clav_ctrls.append(c_ctrl)
            except Exception as exc:
                warnings.append("Clavicle_{} skipped: {}".format(side, exc))
        if clav_ctrls:
            built_parts.append(T("{} Clavicles").format(len(clav_ctrls)))

    # 4 & 5. Arms & Legs
    limb_specs = [
        ("LeftArm", "arm", detection["arms"]["L"], build_left_arm, default_ik_arms, False, 58, T("5/7 Building Arms (IK/FK)…")),
        ("RightArm", "arm", detection["arms"]["R"], build_right_arm, default_ik_arms, False, 66, T("5/7 Building Arms (IK/FK)…")),
        ("LeftLeg", "leg", detection["legs"]["L"], build_left_leg, default_ik_legs, include_foot_roll, 75, T("6/7 Building Legs (IK/FK + FootRoll)…")),
        ("RightLeg", "leg", detection["legs"]["R"], build_right_leg, default_ik_legs, include_foot_roll, 83, T("6/7 Building Legs (IK/FK + FootRoll)…")),
    ]
    built_limbs = []
    for lname, kind, linfo, enabled, def_ik, use_roll, pct, pmsg in limb_specs:
        if not enabled or not linfo:
            continue
        _notify(progress, pct, pmsg)
        try:
            lres = limb_rig.build_fkik_limb(
                start_joint=linfo["start"],
                mid_joint=linfo["mid"],
                end_joint=linfo["end"],
                ball_joint=linfo.get("ball") or "",
                limb_name=lname,
                kind=kind,
                ctrl_size=float(ctrl_size),
                include_ball_roll=bool(use_roll and kind == "leg"),
                disconnect_existing=disconnect_existing,
                adopt_existing_fk=adopt_existing_fk,
                reuse_existing_fk=reuse_existing_fk,
                default_ik=bool(def_ik),
                ik_space=eff_ik_space,
                squash_stretch=bool(squash_stretch),
                pv_follow=bool(pv_follow),
                parent=rig_grp,
            )
            if ik_from_main:
                ik_grp = limb_rig._find_ik_ctrls_grp(lres["switch_ctrl"])
                if ik_grp and cmds.objExists(ik_grp):
                    pc = cmds.parentConstraint(main_ctrl, ik_grp, maintainOffset=True)[0]
                    cmds.parent(pc, cons_grp)
            built_limbs.append(lres)
            if waist and cmds.objExists(waist):
                follow = hands_follow_hips if kind == "arm" else feet_follow_hips
                limb_rig.add_hips_follow(lres["switch_ctrl"], waist, default=1.0 if follow else 0.0)
        except Exception as exc:
            warnings.append("{} skipped: {}".format(lname, exc))
    if built_limbs:
        built_parts.append(T("{} Limbs").format(len(built_limbs)))

    # 6. Auto-Detected Fingers (Individual FK Rings + Master Finger Roll)
    _notify(progress, 91, T("7/7 Building auto-detected Finger controls…"))
    finger_fk_total = 0
    finger_roll_total = 0
    if build_fingers and (include_finger_fk or include_finger_roll):
        fingers_grp = None
        for side, enabled in (("L", True), ("R", True)):
            finfo = detection["fingers"].get(side)
            if not enabled or not finfo:
                continue
            if fingers_grp is None:
                fingers_grp = cmds.ls(
                    cmds.group(empty=True, name=unique_name("QuickRig_Fingers_grp"), parent=rig_grp), long=True
                )[0]
            try:
                fres = _build_one_hand_fingers(
                    finfo["hand"],
                    ctrl_size=ctrl_size,
                    include_fk=include_finger_fk,
                    include_roll=include_finger_roll,
                    parent=fingers_grp,
                    cons_grp=cons_grp,
                    disconnect_existing=False,
                )
                finger_fk_total += len(fres["fk_ctrls"])
                finger_roll_total += int(bool(fres["roll_ctrl"]))
            except Exception as exc:
                warnings.append("Fingers_{} skipped: {}".format(side, exc))
        if finger_fk_total or finger_roll_total:
            built_parts.append(T("{} Finger FK / {} Roll").format(finger_fk_total, finger_roll_total))

    if not built_parts:
        cmds.delete(rig_grp)
        raise RuntimeError(T("No rig parts could be built. Check the detection report."))

    # Limbs and spine have done this for their own bones; these are the clavicles and the fingers.
    limb_rig.smooth_append_rotations(_constrained_joints(rig_grp), cons_grp)

    _store(rig_grp, META, "1")
    _store(rig_grp, "rtQuickRigMain", main_ctrl or rig_grp)
    _store(rig_grp, "rtQuickRigRoot", top_root or "")
    if top_root:
        cmds.addAttr(rig_grp, longName="rtQuickRigRootNode", attributeType="message")
        cmds.connectAttr(top_root + ".message", rig_grp + ".rtQuickRigRootNode")
    _store(rig_grp, "rtQuickRigRest", json.dumps(rest_snapshot))

    # After the rest pose is stored: the character may stand in another pose than its bind pose.
    from . import arm_follow
    for lres in built_limbs:
        try:
            missing = arm_follow.add(lres["switch_ctrl"], main_ctrl, keep_world=float(bool(arms_keep_world)),
                                     auto=float(bool(auto_shoulder)))
        except Exception as exc:
            missing = ["Global / AutoShoulder: {}".format(exc)]
        if arms_keep_world or auto_shoulder:
            warnings += missing
    if build_skirt:
        from . import skirt_follow
        try:
            skirt_follow.build(rig=rig_grp)
            built_parts.append(T("Skirt Follow"))
        except Exception as exc:
            warnings.append("Skirt Follow: " + str(exc))

    if main_ctrl and cmds.objExists(main_ctrl):
        cmds.select(main_ctrl, replace=True)
    else:
        cmds.select(rig_grp, replace=True)

    _notify(progress, 100, T("Done"))
    return {
        "rig_grp": rig_grp,
        "main_ctrl": main_ctrl,
        "spine": spine_res,
        "clavicles": clav_ctrls,
        "limbs": built_limbs,
        "finger_fk_count": finger_fk_total,
        "finger_roll_count": finger_roll_total,
        "built_parts": built_parts,
        "warnings": warnings,
    }


def _constrained_joints(rig_grp):
    """Joints of the character that this rig moves."""
    ties = cmds.listRelatives(rig_grp, allDescendents=True, type="constraint", fullPath=True) or []
    joints = cmds.listConnections(ties, source=False, destination=True, type="joint") or [] if ties else []
    return [j for j in cmds.ls(list(set(joints)), long=True) if not j.startswith(rig_grp + "|")]


def _utility_network(dag_nodes):
    seen, todo = set(), list(dag_nodes)
    found = []
    while todo:
        batch, todo = todo[:500], todo[500:]
        for c in set(cmds.listConnections(batch, source=True, destination=True) or []):
            if c in seen:
                continue
            seen.add(c)
            try:
                ntype = cmds.nodeType(c)
            except Exception:
                continue
            if ntype in _UTILITY_TYPES:
                found.append(c)
                todo.append(c)
    return found


@undoable
def remove_quick_rig(rig_grp=None):
    """Remove a Quick Rig cleanly and restore driven skeleton joints to their rest pose."""
    if not rig_grp:
        rigs = list_quick_rigs()
        if not rigs:
            raise RuntimeError(T("No Quick Rig found in the scene."))
        sel = cmds.ls(selection=True, long=True) or []
        picked = [r for r in rigs if any(s == r or s.startswith(r + "|") or r.startswith(s + "|") for s in sel)]
        if not picked and len(rigs) > 1:
            picked = character.rigs_of(character.meant() or [])
        if len(picked) == 1:
            rig_grp = picked[0]
        elif len(rigs) == 1:
            who = character.meant()
            if who and character.rig_root(rigs[0]) and character.rig_root(rigs[0]) not in who:
                raise RuntimeError(T("{} has no Quick Rig.").format(character.label(who)))
            rig_grp = rigs[0]
        else:
            raise RuntimeError(T("Multiple Quick Rigs found. Select the QuickRig group or Main control to remove."))

    from . import skirt_follow, stretch_layer
    stretch_layer.remove_from_rig(rig_grp)
    rig_path = cmds.ls(rig_grp, long=True)[0]
    for ctrl in skirt_follow.controllers():
        if ctrl.startswith(rig_path + "|"):
            skirt_follow.remove(ctrl)
    top_root = character.rig_root(rig_grp)
    try:
        rest = json.loads(_read(rig_grp, "rtQuickRigRest") or "{}")
    except ValueError:
        rest = {}

    from . import arm_follow
    from . import squash_stretch as _ss

    rig_nodes = [rig_grp] + (cmds.listRelatives(rig_grp, allDescendents=True, fullPath=True) or [])
    for n in list(rig_nodes):
        if not cmds.objExists(n):
            continue
        if cmds.attributeQuery(finger_roll.META, node=n, exists=True):
            try:
                finger_roll.remove_finger_roll(n)
            except Exception:
                pass
        elif cmds.attributeQuery("rtFkIkSwitch", node=n, exists=True):
            for undo_part, there in ((arm_follow.remove, True),
                                     (_ss.remove_limb_squash_stretch, _ss.has_limb_squash_stretch(n))):
                try:
                    if there:
                        undo_part(n)
                except Exception:
                    pass

    rig_nodes = [n for n in ([rig_grp] + (cmds.listRelatives(rig_grp, allDescendents=True, fullPath=True) or []))
                 if cmds.objExists(n)]
    orphans = _utility_network(rig_nodes) + limb_rig.append_blends(rig_nodes)
    loose = [j for n in rig_nodes if short_name(n).split(":")[-1].startswith(LOOSE_NAME)
             for j in cmds.ls(cmds.listConnections(n + ".constraintTranslateX", s=False, d=True) or [], long=True)]

    if cmds.objExists(rig_grp):
        cmds.delete(rig_grp)
    leftover = [n for n in orphans if cmds.objExists(n)]
    if leftover:
        try:
            cmds.delete(leftover)
        except Exception:
            pass

    restored = 0
    roots = []
    if top_root and cmds.objExists(top_root):
        roots = [top_root] + loose
    elif rest:
        roots = [j for j in (cmds.ls(type="joint", long=True) or []) if short_name(j) in rest]

    joints = []
    for r in roots:
        if cmds.nodeType(r) == "joint":
            joints.append(r)
        joints += cmds.listRelatives(r, allDescendents=True, type="joint", fullPath=True) or []
    seen_j = set()
    for j in joints:
        if j in seen_j or not cmds.objExists(j):
            continue
        seen_j.add(j)
        vals = rest.get(short_name(j))
        if not vals:
            continue
        for attr, v in zip(("translate", "rotate", "scale"), vals):
            plug = j + "." + attr
            if cmds.listConnections(plug, source=True, destination=False):
                continue
            for axis, value in zip("XYZ", v):
                try:
                    if not cmds.listConnections(plug + axis, source=True, destination=False):
                        cmds.setAttr(plug + axis, value)
                except Exception:
                    pass
        restored += 1
    for root in roots:
        character.restore_drivers(root)
    layers.tidy()
    return restored
