# -*- coding: utf-8 -*-
"""FK/IK Limb Switch + Seamless Snap + Reverse Foot Ball Roll Rig Builder.

Fully integrated with Orient + FK:
- Supports BOTH Traditional Standardized English bone names (`Thigh_L/Calf_L/Foot_L/Toe_L`,
  `UpperArm_L/LowerArm_L/Hand_L`) AND Legacy MMD bone names (`hidariashiD/...`).
- When building FK/IK on joints that ALREADY have standalone FK controls from `Orient + FK`,
  `adopt_existing_fk=True` transfers the user's existing curve shape/color/width onto the
  new FK/IK limb's FK control, preserves any child controls (like fingers), and cleanly
  removes the old standalone FK control & empty groups — ZERO overlapping controls!
"""

import contextlib
import functools
import json
import math
import re

from maya import cmds
import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma

from . import side_colors
from .math_utils import (
    in_root_namespace,
    add,
    char_unit,
    compose,
    cross,
    dist,
    dot,
    ensure_matrix_nodes,
    is_curve_control,
    make_curve,
    mul_s,
    nodes_with_attr,
    node_kind,
    norm,
    parent_of,
    resolve_name,
    resolve_path_list,
    set_curve_color,
    set_curve_width,
    euler_to_matrix,
    euler_xyz,
    flat,
    mat_mul,
    rot3,
    set_outliner_color,
    short_name,
    sub,
    top_joint_ancestor,
    transpose3,
    undoable,
    unique_name,
    vlen,
    world_matrix,
    world_pos,
)
from .layers import sort_after
from . import bone_sense, character
from .character import bone_name
from .mmd_studio import inherit
from .orient_fk import find_existing_control_for_joint
from .stretch_layer import paused

# Standard English names FIRST (after Step 1 Renamer), then MMD D-bones, then legacy MMD
MMD_PRESETS = {
    "Left Leg": {
        "kind": "leg",
        "side": "L",
        "namae_chains": [
            ("左足D", "左ひざD", "左足首D", "左足先EX"),
            ("左足", "左ひざ", "左足首", "左つま先"),
        ],
        "candidates": [
            ("Thigh_MMD_L", "Calf_MMD_L", "Foot_MMD_L", "Toe_MMD_L"),
            ("Thigh_L", "Calf_L", "Foot_L", "Toe_L"),
            ("Thigh_L", "Knee_L", "Foot_L", "Toe_L"),
            ("Thigh_L", "Knee_L", "Ankle_L", "Toe_L"),
            ("Thigh_L", "Knee_L", "Calf_L", "Toe_L"),
            ("Hip_L", "Knee_L", "Ankle_L", "Toes_L"),
            ("UpLeg_L", "Leg_L", "Foot_L", "Toe_L"),
            ("J_Bip_L_UpperLeg", "J_Bip_L_LowerLeg", "J_Bip_L_Foot", "J_Bip_L_ToeBase"),
            ("thigh_l", "calf_l", "foot_l", "ball_l"),
            ("hidariashiD", "hidarihizaD", "hidariashikubiD", "hidariashisakiEX"),
            ("hidariashi", "hidarihiza", "hidariashikubi", "hidaritsumasaki"),
            ("leg_L", "knee_L", "ankle_L", "ball_L"),
            ("LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase"),
        ],
    },
    "Right Leg": {
        "kind": "leg",
        "side": "R",
        "namae_chains": [
            ("右足D", "右ひざD", "右足首D", "右足先EX"),
            ("右足", "右ひざ", "右足首", "右つま先"),
        ],
        "candidates": [
            ("Thigh_MMD_R", "Calf_MMD_R", "Foot_MMD_R", "Toe_MMD_R"),
            ("Thigh_R", "Calf_R", "Foot_R", "Toe_R"),
            ("Thigh_R", "Knee_R", "Foot_R", "Toe_R"),
            ("Thigh_R", "Knee_R", "Ankle_R", "Toe_R"),
            ("Thigh_R", "Knee_R", "Calf_R", "Toe_R"),
            ("Hip_R", "Knee_R", "Ankle_R", "Toes_R"),
            ("UpLeg_R", "Leg_R", "Foot_R", "Toe_R"),
            ("J_Bip_R_UpperLeg", "J_Bip_R_LowerLeg", "J_Bip_R_Foot", "J_Bip_R_ToeBase"),
            ("thigh_r", "calf_r", "foot_r", "ball_r"),
            ("migiashiD", "migihizaD", "migiashikubiD", "migiashisakiEX"),
            ("migiashi", "migihiza", "migiashikubi", "migitsumasaki"),
            ("leg_R", "knee_R", "ankle_R", "ball_R"),
            ("RightUpLeg", "RightLeg", "RightFoot", "RightToeBase"),
        ],
    },
    "Left Arm": {
        "kind": "arm",
        "side": "L",
        "namae_chains": [
            ("左腕", "左ひじ", "左手首", ""),
        ],
        "candidates": [
            ("UpperArm_L", "LowerArm_L", "Hand_L", ""),
            ("UpperArm_L", "Elbow_L", "Hand_L", ""),
            ("Shoulder_L", "Elbow_L", "Wrist_L", ""),
            ("J_Bip_L_UpperArm", "J_Bip_L_LowerArm", "J_Bip_L_Hand", ""),
            ("upperarm_l", "lowerarm_l", "hand_l", ""),
            ("Arm_L", "ForeArm_L", "Hand_L", ""),
            ("hidariude", "hidarihiji", "hidaritekubi", ""),
            ("arm_L", "elbow_L", "wrist_L", ""),
            ("LeftArm", "LeftForeArm", "LeftHand", ""),
        ],
    },
    "Right Arm": {
        "kind": "arm",
        "side": "R",
        "namae_chains": [
            ("右腕", "右ひじ", "右手首", ""),
        ],
        "candidates": [
            ("UpperArm_R", "LowerArm_R", "Hand_R", ""),
            ("UpperArm_R", "Elbow_R", "Hand_R", ""),
            ("Shoulder_R", "Elbow_R", "Wrist_R", ""),
            ("J_Bip_R_UpperArm", "J_Bip_R_LowerArm", "J_Bip_R_Hand", ""),
            ("upperarm_r", "lowerarm_r", "hand_r", ""),
            ("Arm_R", "ForeArm_R", "Hand_R", ""),
            ("migiude", "migihiji", "migitekubi", ""),
            ("arm_R", "elbow_R", "wrist_R", ""),
            ("RightArm", "RightForeArm", "RightHand", ""),
        ],
    },
}

_RIG_INTERNAL_SUFFIXES = ("_fk_jnt", "_ik_jnt", "_ball_jnt", "_toetip_jnt", "_ik_ankle", "_ik_ball", "_ik_toetip")
_HELPER_TOKENS = ("helper", "twist", "cancel", "weight", "deform", "sword", "sheath", "cover", "weapon", "_ik", "ik_")


def _is_rig_internal_joint(j):
    low = short_name(j).lower().rstrip("0123456789")  # a second rig: "..._ik_jnt1"
    return any(low.endswith(sfx) for sfx in _RIG_INTERNAL_SUFFIXES)


def _is_helper_joint(j):
    low = bone_name(j).lower()
    return any(tok in low for tok in _HELPER_TOKENS)


def _get_skinned_joint_set():
    """Return set of long joint paths that carry actual non-zero skin weights."""
    return character.skinned_cache(_read_skinned_joint_set)


def _read_skinned_joint_set():
    from .bone_renamer import _compute_skinned_weights

    weight_sums = _compute_skinned_weights()
    skinned = set()
    for sn, w in weight_sums.items():
        if w > 0.01:
            for jl in cmds.ls(sn, long=True, type="joint") or []:
                skinned.add(jl)
    return skinned


def _match_side(j, side):
    """Check if joint belongs to side ('L' or 'R') by name or world X coordinate."""
    sn = bone_name(j)
    low = sn.lower()
    if side == "L":
        if (
            low.endswith("_l") or low.startswith("l_") or "_l_" in low
            or "left" in low or "hidari" in low
        ):
            return True
        if (
            low.endswith("_r") or low.startswith("r_") or "_r_" in low
            or "right" in low or "migi" in low
        ):
            return False
        return world_pos(j)[0] - character.center_x() > 0.5
    else:
        if (
            low.endswith("_r") or low.startswith("r_") or "_r_" in low
            or "right" in low or "migi" in low
        ):
            return True
        if (
            low.endswith("_l") or low.startswith("l_") or "_l_" in low
            or "left" in low or "hidari" in low
        ):
            return False
        return world_pos(j)[0] - character.center_x() < -0.5


def _joint_distance_to_ancestor(child_joint, ancestor_joint):
    """Return hierarchy distance from child to ancestor, or None when unrelated."""
    child_long = (cmds.ls(child_joint, long=True, type="joint") or [None])[0]
    ancestor_long = (cmds.ls(ancestor_joint, long=True, type="joint") or [None])[0]
    if not child_long or not ancestor_long or child_long == ancestor_long:
        return None
    current = child_long
    distance = 0
    while current:
        # Walk through transforms too; some imported rigs insert groups between joints.
        parents = cmds.listRelatives(current, parent=True, fullPath=True) or []
        if not parents:
            return None
        current = parents[0]
        distance += 1
        if current == ancestor_long:
            return distance
    return None


def _valid_limb_chain(start_joint, mid_joint, end_joint):
    """Require the expected anatomical order in the real joint hierarchy.

    Intermediate helper joints are allowed, but Mid must descend from Start and
    End must descend from Mid. This prevents name-only false-positive mappings.
    """
    if len({start_joint, mid_joint, end_joint}) != 3:
        return False
    return (
        _joint_distance_to_ancestor(mid_joint, start_joint) is not None
        and _joint_distance_to_ancestor(end_joint, mid_joint) is not None
    )


def _find_named_chain(name_map, start_name, mid_name, end_name, side, skinned_set):
    """Resolve duplicate/namespace variants by side and actual parent hierarchy."""
    best = None
    best_score = -1e9
    for start in name_map.get(start_name, []):
        if not _match_side(start, side):
            continue
        for mid in name_map.get(mid_name, []):
            if not _match_side(mid, side):
                continue
            d_mid = _joint_distance_to_ancestor(mid, start)
            if d_mid is None:
                continue
            for end in name_map.get(end_name, []):
                if not _match_side(end, side):
                    continue
                d_end = _joint_distance_to_ancestor(end, mid)
                if d_end is None:
                    continue
                score = 100.0 - (d_mid - 1) * 12.0 - (d_end - 1) * 12.0
                score += sum(18.0 for j in (start, mid, end) if j in skinned_set)
                if score > best_score:
                    best_score = score
                    best = (start, mid, end)
    return best


def _best_descendant_step(parent_j, kind, side, skinned_set, want_keywords, leads_to=()):
    """Pick the best next limb joint under `parent_j` using hierarchy + geometry + keywords.

    leads_to: words of the joint that has to follow. Some skeletons (3ds Max Biped in Wuthering Waves) keep a skinned
    twin of the knee at the same place, without the foot under it.
    """
    # Direct children first; if a twist bone sits in between (like MMD arm twist), search depth<=3
    p_pos = world_pos(parent_j)
    desc = cmds.listRelatives(parent_j, allDescendents=True, type="joint", fullPath=True) or []
    p_depth = parent_j.count("|")
    cands = [
        d for d in desc
        if not _is_rig_internal_joint(d) and (d.count("|") - p_depth) <= 3
    ]
    if not cands:
        return None

    unit = char_unit(parent_j)  # score distances in character-relative cm at any import scale
    best, best_score = None, -1e9
    for d in cands:
        pos = world_pos(d)
        step_dist = dist(p_pos, pos) / unit
        if step_dist < 1.0:
            continue
        low = bone_name(d).lower()
        score = 0.0
        if any(k in low for k in want_keywords):
            score += 40.0
        if _is_helper_joint(d):
            score -= 60.0
        if d in skinned_set:
            score += 12.0
        if leads_to and any(
            x.startswith(d + "|") and not _is_helper_joint(x) and any(k in bone_name(x).lower() for k in leads_to)
            for x in desc
        ):
            score += 40.0
        # Prefer direct child over deeper grandchild (unless twist bone)
        depth_diff = d.count("|") - p_depth
        score -= (depth_diff - 1) * 8.0

        # Has children of its own (limb mid/end usually has toe/hand children)
        kids = cmds.listRelatives(d, children=True, type="joint") or []
        if kids:
            score += 10.0

        if kind == "leg":
            # Legs go downward (-Y)
            dy = (p_pos[1] - pos[1]) / unit
            if dy > 2.0:
                score += min(dy, 50.0) * 0.6
            else:
                score -= 30.0
        else:
            # Arms extend outward along +/-X
            dx = ((pos[0] - p_pos[0]) if side == "L" else (p_pos[0] - pos[0])) / unit
            if dx > 2.0:
                score += min(dx, 40.0) * 0.6
            else:
                score -= 25.0

        if score > best_score:
            best_score = score
            best = d
    return best


def _best_ball_child(ankle_j, skinned_set):
    """Pick the best ball/toe child joint under ankle_j (prefers forward +Z & lower Y)."""
    p_ankle = world_pos(ankle_j)
    kids = cmds.listRelatives(ankle_j, children=True, type="joint", fullPath=True) or []
    kids = [k for k in kids if not _is_rig_internal_joint(k)]
    if not kids:
        return ""
    unit = char_unit(ankle_j)
    best, best_score = "", -1e9
    for k in kids:
        pos = world_pos(k)
        low = bone_name(k).lower()
        score = 0.0
        if any(tok in low for tok in ("toe", "ball", "tsuma", "ashisaki", "foot_end")):
            score += 35.0
        if _is_helper_joint(k):
            score -= 40.0
        if k in skinned_set:
            score += 10.0
        # Toes extend forward (+Z) and slightly down (-Y) from ankle
        dz = (pos[2] - p_ankle[2]) / unit
        score += dz * 2.0
        if pos[1] <= p_ankle[1] + 2.0 * unit:
            score += 8.0
        if score > best_score:
            best_score = score
            best = k
    return best


@character.scoped
def detect_mmd_limb(preset_name):
    """Universal 3-tier limb auto-detector (works across ANY AI rename, MMD, Mixamo, or custom rig).

    Tier 1: `.namae` MMD metadata (100% immune to AI/custom renames!).
    Tier 2: Exact preset candidate names (Standard English / MMD / Mixamo).
    Tier 3: Hierarchy + keyword + side + geometry chain solver (handles partial/weird renames
            like Thigh_L -> Knee_L -> Calf_L -> hidariashisakiEX, or completely custom skeletons!).
    """
    spec = MMD_PRESETS.get(preset_name)
    if not spec:
        return None
    kind = spec["kind"]
    side = spec["side"]

    all_joints = [
        j for j in character.scan_joints()
        if not _is_rig_internal_joint(j)
    ]
    if not all_joints:
        return None

    by_short = {}
    by_namae = {}
    named = set(nodes_with_attr("namae"))
    for j in all_joints:
        by_short.setdefault(bone_name(j), []).append(j)
        if j in named:
            try:
                nm = (cmds.getAttr(j + ".namae") or "").strip()
                if nm:
                    by_namae.setdefault(nm, []).append(j)
            except Exception:
                pass

    skinned_set = _get_skinned_joint_set()

    # --- Tier 1: `.namae` MMD metadata (completely immune to AI renaming!) ---
    # Prefer actively-skinned `.namae` chain first; keep unskinned chain only as fallback
    unskinned_namae_fallback = None
    for s_nm, m_nm, e_nm, b_nm in spec.get("namae_chains", ()):
        chain = _find_named_chain(by_namae, s_nm, m_nm, e_nm, side, skinned_set)
        if chain:
            s_j, m_j, e_j = chain
            b_candidates = by_namae.get(b_nm, []) if b_nm else []
            b_j = next((b for b in b_candidates if _match_side(b, side)
                        and _joint_distance_to_ancestor(b, e_j) is not None), "")
            b_j = b_j or (_best_ball_child(e_j, skinned_set) if kind == "leg" else "")
            result = {"start": s_j, "mid": m_j, "end": e_j, "ball": b_j,
                      "kind": kind, "side": side}
            if (not skinned_set) or any(j in skinned_set for j in (s_j, m_j, e_j)):
                return result
            if unskinned_namae_fallback is None:
                unskinned_namae_fallback = result

    # --- Tier 2: Exact preset candidate names (prefer actively-skinned) ---
    unskinned_cand_fallback = None
    for s, m, e, b in spec.get("candidates", ()):
        chain = _find_named_chain(by_short, s, m, e, side, skinned_set)
        if chain:
            s_j, m_j, e_j = chain
            ball = ""
            if b and b in by_short:
                ball = next((bj for bj in by_short[b] if _match_side(bj, side)
                             and _joint_distance_to_ancestor(bj, e_j) is not None), "")
            ball = ball or (_best_ball_child(e_j, skinned_set) if kind == "leg" else "")
            result = {"start": s_j, "mid": m_j, "end": e_j, "ball": ball,
                      "kind": kind, "side": side}
            if (not skinned_set) or any(j in skinned_set for j in (s_j, m_j, e_j)):
                return result
            if unskinned_cand_fallback is None:
                unskinned_cand_fallback = result

    # --- Tier 3: every other way to name bones, or the shape of the skeleton ---
    found = bone_sense.limb(kind, side)
    if found:
        toe = found[3] or (_best_ball_child(found[2], skinned_set) if kind == "leg" else "")
        return {"start": found[0], "mid": found[1], "end": found[2], "ball": toe, "kind": kind, "side": side}

    # --- Tier 4: Universal Hierarchy + Keyword + 3D Geometry Solver ---
    start_kws = ("thigh", "upleg", "upperleg", "femur", "leg", "ashi") if kind == "leg" else ("upperarm", "arm", "humerus", "ude")
    mid_kws = ("knee", "calf", "shin", "lowerleg", "leg", "hiza") if kind == "leg" else ("lowerarm", "forearm", "elbow", "hiji")
    end_kws = ("foot", "ankle", "calf", "ashikubi") if kind == "leg" else ("hand", "wrist", "tekubi")

    # Find best Start joint on target side
    start_candidates = []
    for j in all_joints:
        if not _match_side(j, side) or _is_helper_joint(j):
            continue
        low = bone_name(j).lower()
        # Exclude obvious mid/end joints from being picked as Start
        if kind == "leg" and any(bad in low for bad in ("lower", "knee", "calf", "foot", "ankle", "toe", "ball", "shin")):
            continue
        if kind == "arm" and any(bad in low for bad in ("lower", "fore", "elbow", "hand", "wrist", "finger", "thumb", "index", "middle", "ring", "pinky", "clavicle", "shoulder")):
            continue
        if any(k in low for k in start_kws):
            score = 30.0 + (15.0 if j in skinned_set else 0.0)
            kids = cmds.listRelatives(j, allDescendents=True, type="joint") or []
            if len(kids) >= 2:
                score += 20.0
            start_candidates.append((score, j))

    # Prefer an exact (possibly unweighted) chain to a geometry-only guess.
    if not start_candidates and (unskinned_namae_fallback or unskinned_cand_fallback):
        return unskinned_namae_fallback or unskinned_cand_fallback

    # Pure geometry fallback if no keyword matched at all
    if not start_candidates:
        ys = [world_pos(j)[1] for j in all_joints]
        y_min, y_max = min(ys), max(ys)
        char_h = max(y_max - y_min, 1e-3)
        for j in all_joints:
            if not _match_side(j, side) or _is_helper_joint(j):
                continue
            name=bone_name(j).lower()
            if kind=="arm" and any(k in name for k in ("thigh","knee","ankle","foot","toe","scapula","clavicle","upleg")):
                continue
            if kind=="leg" and any(k in name for k in ("arm","elbow","wrist","hand","finger","shoulder")):
                continue
            p = world_pos(j)
            rel_y = (p[1] - y_min) / char_h
            kids = cmds.listRelatives(j, allDescendents=True, type="joint") or []
            if len(kids) < 2:
                continue
            if kind == "leg" and 0.40 <= rel_y <= 0.70 and abs(p[0] - character.center_x()) > char_h * 0.006:
                start_candidates.append((20.0 if j in skinned_set else 10.0, j))
            elif kind == "arm" and 0.68 <= rel_y <= 0.90 and abs(p[0] - character.center_x()) > char_h * 0.012:
                start_candidates.append((20.0 if j in skinned_set else 10.0, j))

    start_candidates.sort(key=lambda item: item[0], reverse=True)
    for _sc, s_j in start_candidates:
        m_j = _best_descendant_step(s_j, kind, side, skinned_set, mid_kws,
                                    [k for k in end_kws if k not in mid_kws])
        if not m_j:
            continue
        e_j = _best_descendant_step(m_j, kind, side, skinned_set, end_kws)
        if not e_j or not _valid_limb_chain(s_j, m_j, e_j):
            continue
        b_j = _best_ball_child(e_j, skinned_set) if kind == "leg" else ""
        return {
            "start": s_j,
            "mid": m_j,
            "end": e_j,
            "ball": b_j,
            "kind": kind,
            "side": side,
        }

    return unskinned_namae_fallback or unskinned_cand_fallback


# ---------------------------------------------------------------------------
# Reuse existing Orient+FK controls as the FK side (no duplicate FK controls)
# ---------------------------------------------------------------------------
def _is_descendant(node, ancestor):
    return bool(node and ancestor) and node.startswith(ancestor + "|")


def _fk_control_candidates(bind_joint, index, colocated):
    """Existing FK controls for `bind_joint`, best first, as (ctrl, driven_joint).

    1. a control that drives this exact joint;
    2. a control that drives another joint at the same position. MMD has two
       coincident leg chains (skinned D-bones Thigh_L... and plain Thigh_MMD_L...);
       the user's FK controls often sit on the other chain, which used to make the
       FK/IK builder add a second, overlapping FK set.
    """
    out = []
    bj = cmds.ls(bind_joint, long=True)[0]
    for c in index.joint_to_ctrls.get(bj, []):
        out.append((c, bj))
    for j in colocated.get(bj, []):
        for c in index.joint_to_ctrls.get(j, []):
            out.append((c, j))
    return [(c, j) for c, j in out
            if cmds.objExists(c) and not cmds.attributeQuery("rtFkIkMember", node=c, exists=True)]


def _find_reusable_fk_controls(bind_joints):
    """Return ({bind_joint: ctrl}, {bind_joint: driven_joint}) when Start/Mid/End all
    already have FK controls (on this chain or a coincident one). Controls nested
    parent->child are preferred, but separate per-joint groups (each offset following
    its parent joint, as Orient+FK makes when joints are added one at a time) work too.
    Ball is optional. Two empty dicts otherwise."""
    from .mirror_ctrl import _SceneRigIndex

    index = _SceneRigIndex()
    tol = max((dist(world_pos(bind_joints[0]), world_pos(bind_joints[1]))
               + dist(world_pos(bind_joints[1]), world_pos(bind_joints[2]))) * 0.002, 0.01)
    driven_pos = {j: world_pos(j) for j in index.joint_to_ctrls}
    colocated = {}
    for bj in bind_joints:
        bl = cmds.ls(bj, long=True)[0]
        p = world_pos(bl)
        colocated[bl] = [j for j, q in driven_pos.items() if j != bl and dist(p, q) <= tol]

    chosen, driven = [], []
    prev = None
    for bj in bind_joints[:3]:
        cands = _fk_control_candidates(bj, index, colocated)
        if prev is not None:
            nested = [cj for cj in cands if _is_descendant(cj[0], prev)]
            cands = nested or cands
        cands = [cj for cj in cands if cj[0] not in chosen]
        if not cands:
            return {}, {}
        chosen.append(cands[0][0])
        driven.append(cands[0][1])
        prev = cands[0][0]
    reuse = dict(zip(bind_joints[:3], chosen))
    drv = dict(zip(bind_joints[:3], driven))
    if len(bind_joints) > 3:
        cands = [cj for cj in _fk_control_candidates(bind_joints[3], index, colocated)
                 if cj[0] not in chosen]
        cands = [cj for cj in cands if _is_descendant(cj[0], chosen[2])] or cands
        if cands:
            reuse[bind_joints[3]], drv[bind_joints[3]] = cands[0]
    return reuse, drv


def _remove_control_constraints(ctrl, joint):
    """Delete the old direct constraints from `ctrl` to `joint` (parent / scale)."""
    ctrl_short = short_name(ctrl)
    for ctype in ("parentConstraint", "scaleConstraint", "orientConstraint", "pointConstraint"):
        cons = cmds.listConnections(joint, source=True, destination=False, type=ctype) or []
        for pb in cmds.listConnections(joint, source=True, destination=False, type="pairBlend") or []:
            cons += cmds.listConnections(pb, source=True, destination=False, type=ctype) or []
        for c in dict.fromkeys(cons):
            try:
                targets = getattr(cmds, ctype)(c, q=True, targetList=True) or []
            except Exception:
                targets = []
            if ctrl_short in [short_name(t) for t in targets] and cmds.objExists(c):
                cmds.delete(c)


def _detach_non_limb_children(fk_ctrls, bind_joints, reuse_map):
    """Child controls hanging under a reused limb control (fingers, helpers) must follow
    the BIND joint, otherwise they would stay at the FK pose while the limb is in IK.
    They are moved into a follow group constrained to the bind joint (world pose kept)."""
    for bj, ctrl in zip(bind_joints, fk_ctrls):
        if reuse_map.get(bj) != ctrl or not cmds.objExists(ctrl):
            continue
        offset = parent_of(ctrl)
        home = parent_of(offset) if offset else None
        follow = None
        for kid in cmds.listRelatives(ctrl, children=True, type="transform", fullPath=True) or []:
            if cmds.objectType(kid, isAType="constraint"):
                continue
            if any(c == kid or _is_descendant(c, kid) for c in fk_ctrls):
                continue  # holds the next limb control
            if follow is None:
                follow = cmds.group(empty=True, name=unique_name(short_name(bj) + "_FKchild_follow_grp"))
                if home:
                    follow = cmds.parent(follow, home)[0]
                follow = cmds.ls(follow, long=True)[0]
                cmds.parentConstraint(bj, follow, maintainOffset=True)
            cmds.parent(kid, follow)


# ---------------------------------------------------------------------------
# Adopt & Clean Existing Standalone FK Controls (Zero Overlap Guarantee)
# ---------------------------------------------------------------------------
def _capture_and_retire_old_fk_controls(bind_joints):
    """Find standalone Orient+FK controls on `bind_joints`, snapshot their shapes/styles,
    rescue any child controls (e.g. fingers), and cleanly remove the old overlapping controls.

    Returns dict `{bind_joint_long: {'template_node': temp_curve_copy, 'color': rgb, 'width': lw}}`.
    """
    adopted = {}
    bind_set = set(bind_joints)
    old_ctrl_map = {}

    for bj in bind_joints:
        c = find_existing_control_for_joint(bj)
        if not c or not cmds.objExists(c):
            continue
        # Do not steal controls belonging to an existing FK/IK switch rig
        if cmds.attributeQuery("rtFkIkMember", node=c, exists=True):
            continue
        old_ctrl_map[bj] = c

    if not old_ctrl_map:
        return adopted

    old_ctrl_set = set(old_ctrl_map.values())
    cleanup_parents = set()

    for bj, old_ctrl in old_ctrl_map.items():
        if not cmds.objExists(old_ctrl):
            continue
        # 1. Duplicate visual curve shapes cleanly as a detached template before deleting
        shapes = cmds.listRelatives(old_ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []
        rgb = None
        lw = 2.0
        if shapes:
            try:
                if cmds.getAttr(shapes[0] + ".overrideRGBColors"):
                    rgb = cmds.getAttr(shapes[0] + ".overrideColorRGB")[0]
                lw = cmds.getAttr(shapes[0] + ".lineWidth")
            except Exception:
                pass

        tmpl = cmds.duplicate(old_ctrl, returnRootsOnly=True, inputConnections=False)[0]
        # Delete any duplicated child transforms from template
        t_kids = cmds.listRelatives(tmpl, children=True, type="transform", fullPath=True) or []
        if t_kids:
            cmds.delete(t_kids)
        if parent_of(tmpl):
            tmpl = cmds.parent(tmpl, world=True)[0]
        adopted[bj] = {"template": tmpl, "color": rgb, "width": lw}

        # 2. Rescue any child transforms (like finger control offsets) parented under old_ctrl
        #    that are NOT themselves one of the limb controls being retired!
        kids = cmds.listRelatives(old_ctrl, children=True, type="transform", fullPath=True) or []
        for kid in kids:
            # Check if this child is just an offset for another retired limb control
            kid_children = cmds.listRelatives(kid, children=True, type="transform", fullPath=True) or []
            if any(kc in old_ctrl_set for kc in kid_children):
                continue
            # Otherwise rescue it: move to top-level/existing group and follow bind joint `bj`
            if cmds.objExists(kid):
                rescued = cmds.parent(kid, world=True)[0]
                try:
                    cmds.parentConstraint(bj, rescued, maintainOffset=True)
                except Exception:
                    pass

    # 3. Delete old standalone controls + their *_offset wrappers + empty *_FK_controls_grp
    for bj, old_ctrl in old_ctrl_map.items():
        if not cmds.objExists(old_ctrl):
            continue
        par = parent_of(old_ctrl)
        to_delete = old_ctrl
        if par and short_name(par).endswith("_offset"):
            gp = parent_of(par)
            if gp:
                cleanup_parents.add(gp)
            to_delete = par
        elif par:
            cleanup_parents.add(par)
        try:
            cmds.delete(to_delete)
        except Exception:
            pass

    # Remove now-empty *_FK_controls_grp / *_FK_constraints_grp parents
    for gp in sorted(cleanup_parents, key=lambda n: n.count("|"), reverse=True):
        if cmds.objExists(gp) and not (cmds.listRelatives(gp, children=True) or []):
            low = short_name(gp).lower()
            if "controls_grp" in low or "constraints_grp" in low or "ctrls_grp" in low:
                try:
                    cmds.delete(gp)
                except Exception:
                    pass

    return adopted


def _apply_adopted_shape(target_ctrl, template_info):
    """Replace target_ctrl's curve shapes with the adopted template's exact world-space shapes."""
    tmpl = template_info["template"]
    if not cmds.objExists(tmpl):
        return
    old_shapes = cmds.listRelatives(target_ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []
    # Match template under target_ctrl preserving world shape
    tmpl_world_cvs = []
    t_shapes = cmds.listRelatives(tmpl, shapes=True, type="nurbsCurve", fullPath=True) or []
    for ts in t_shapes:
        spans = cmds.getAttr(ts + ".spans")
        deg = cmds.getAttr(ts + ".degree")
        form = cmds.getAttr(ts + ".form")
        cnt = spans if form == 2 else spans + deg
        cvs = [cmds.xform(f"{ts}.cv[{i}]", q=True, ws=True, t=True) for i in range(cnt)]
        tmpl_world_cvs.append((ts, cvs))

    if old_shapes:
        cmds.delete(old_shapes)

    for ts, cvs in tmpl_world_cvs:
        ns = cmds.parent(ts, target_ctrl, shape=True, relative=True)[0]
        ns = cmds.rename(ns, short_name(target_ctrl) + "Shape")
        for i, pos in enumerate(cvs):
            cmds.xform(f"{ns}.cv[{i}]", ws=True, t=pos)
        if template_info.get("color") is not None:
            rgb = template_info["color"]
            cmds.setAttr(ns + ".overrideEnabled", 1)
            cmds.setAttr(ns + ".overrideRGBColors", 1)
            cmds.setAttr(ns + ".overrideColorRGB", rgb[0], rgb[1], rgb[2])
        if template_info.get("width") is not None:
            try:
                cmds.setAttr(ns + ".lineWidth", float(template_info["width"]))
            except Exception:
                pass

    if cmds.objExists(tmpl):
        cmds.delete(tmpl)


def _disconnect_transform_drivers(joint, only=None, attrs=None):
    """Disconnect what drives a joint's TR. Keys and the like are kept for when the rig goes away."""
    for attr in attrs or (
        "translate", "translateX", "translateY", "translateZ",
        "rotate", "rotateX", "rotateY", "rotateZ",
    ):
        plug = "{}.{}".format(joint, attr)
        if not cmds.objExists(plug):
            continue
        conns = cmds.listConnections(plug, source=True, destination=False, plugs=True) or []
        for src in conns:
            src_node = src.split(".")[0]
            if only and only not in (cmds.listConnections(plug, source=True, destination=False,
                                                          skipConversionNodes=True) or []):
                continue
            character.save_driver(src, joint, attr)
            try:
                cmds.disconnectAttr(src, plug)
            except Exception:
                pass
            if cmds.objExists(src_node) and cmds.objectType(src_node, isAType="constraint"):
                out_c = cmds.listConnections(src_node, source=False, destination=True) or []
                out_c = [n for n in out_c if n != src_node]
                if not out_c:
                    try:
                        cmds.delete(src_node)
                    except Exception:
                        pass


def _make_clean_chain(joints, suffix, parent_grp):
    """Create a clean duplicated joint chain matching world positions and orientations."""
    chain = []
    prev = None
    for j in joints:
        cmds.select(clear=True)
        pos = world_pos(j)
        nj = cmds.joint(name=unique_name("{}_{}".format(short_name(j), suffix)), position=pos)
        cmds.matchTransform(nj, j, position=True, rotation=True)
        cmds.makeIdentity(nj, apply=True, rotate=True, translate=False, scale=False)
        cmds.setAttr(nj + ".radius", max(cmds.getAttr(j + ".radius") * 1.1, 0.5))
        if prev is None:
            nj = cmds.parent(nj, parent_grp)[0]
        else:
            nj = cmds.parent(nj, prev)[0]
        chain.append(cmds.ls(nj, long=True)[0])
        prev = chain[-1]
    return chain


_MIN_REAL_BEND_DEG = 8.0  # below this the modelled bend is noise, not intent


def _limb_bend_angle(p_start, p_mid, p_end):
    u, v = sub(p_mid, p_start), sub(p_end, p_mid)
    if vlen(u) < 1e-6 or vlen(v) < 1e-6:
        return 0.0
    c = max(-1.0, min(1.0, dot(norm(u), norm(v))))
    return math.degrees(math.acos(c))


def _facing(p_start, p_end, kind, side_sign, ball=None, body=None, root_rows=None):
    """Unit direction the character looks in, level with the floor.

    The Z axis of the skeleton root is not enough: an Unreal FBX is imported with that axis pointing up, and
    a pelvis on top of the skeleton can have it sideways. The body itself says roughly where the front is (the
    toes; for an arm or a foot without toes the side the limb is on), the root axis next to it says it exactly.
    """
    def level(v):
        return [v[0], 0.0, v[2]]

    size = max(dist(p_start, p_end), 1e-6)
    hint = None
    if kind == "leg" and ball:
        toes = level(sub(ball, p_end))
        if vlen(toes) > size * 0.03:
            hint = norm(toes)
    if hint is None:
        out = level(sub(p_end, p_start))
        if kind == "leg" or vlen(out) < size * 0.2:
            out = level(sub(p_start, body)) if body else [0.0, 0.0, 0.0]
        if vlen(out) > size * 0.02:
            hint = mul_s(norm(cross(out, [0.0, 1.0, 0.0])), side_sign)
    axes = [norm(level(mul_s(r[:3], s))) for r in root_rows or [] for s in (1.0, -1.0)
            if vlen(level(r[:3])) > 0.8 * vlen(r[:3])]
    if hint is None:
        z = level(root_rows[2][:3]) if root_rows else [0.0, 0.0, 0.0]
        return norm(z) if vlen(z) > 0.8 else [0.0, 0.0, 1.0]
    best = max(axes, key=lambda a: dot(a, hint)) if axes else hint
    return best if dot(best, hint) > 0.7 else hint


def _compute_pole_vector_pos(p_start, p_mid, p_end, kind="leg", forward=None):
    """Pole vector position in the limb's bend plane.

    MMD arms/legs are modelled almost straight, often with a tiny accidental bend
    (down, forward...). Following that noise put the arm pole vector below/in front of
    the elbow. Only a clear bend (>= 8 deg) is trusted; otherwise the anatomical
    direction is used (knee forward +Z, elbow back -Z), projected perpendicular to the
    limb axis so it is valid for T-pose and A-pose alike.
    """
    ac = sub(p_end, p_start)
    limb_len = dist(p_start, p_mid) + dist(p_mid, p_end)
    dist_out = max(limb_len * 0.65, 1e-3)  # same rule as motion.pole
    anatomical = [0.0, 0.0, 1.0] if kind == "leg" else [0.0, 0.0, -1.0]
    if forward is not None:
        anatomical=mul_s(forward,1 if kind=="leg" else -1)
    if dot(ac, ac) < 1e-6:
        return add(p_mid, mul_s(anatomical, dist_out))

    axis = norm(ac)
    if _limb_bend_angle(p_start, p_mid, p_end) >= _MIN_REAL_BEND_DEG:
        ab = sub(p_mid, p_start)
        proj = add(p_start, mul_s(axis, dot(ab, axis)))
        bend = sub(p_mid, proj)
    else:
        bend = sub(anatomical, mul_s(axis, dot(anatomical, axis)))
        if vlen(bend) < 1e-4:  # limb points along Z: fall back to world up/down
            alt = [0.0, -1.0, 0.0] if kind == "leg" else [0.0, 1.0, 0.0]
            bend = sub(alt, mul_s(axis, dot(alt, axis)))
    return add(p_mid, mul_s(norm(bend), dist_out))


def _axis_angle_rows(axis, degrees):
    """Row-vector rotation matrix (v' = v * R) of `degrees` about `axis`."""
    x, y, z = norm(axis)
    a = math.radians(degrees)
    c, s, t = math.cos(a), math.sin(a), 1.0 - math.cos(a)
    col = [
        [t * x * x + c, t * x * y - s * z, t * x * z + s * y],
        [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
        [t * x * z - s * y, t * y * z + s * x, t * z * z + c],
    ]
    return transpose3(col)


def _rotate_joint_world(joint, rot_rows):
    """Rotate a clean (rotateOrder xyz) joint about its own pivot by a world rotation,
    writing the result into its rotate channels (jointOrient untouched)."""
    new_world = mat_mul(rot3(world_matrix(joint)), rot_rows)
    par = parent_of(joint)
    par_rot = rot3(world_matrix(par)) if par else [[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]]
    local = mat_mul(new_world, transpose3(par_rot))
    jo = euler_to_matrix(cmds.getAttr(joint + ".jointOrient")[0], 0)
    ra = euler_to_matrix(cmds.getAttr(joint + ".rotateAxis")[0], 0)
    # joint local rotation = RA * R * JO  ->  R = RA^T * local * JO^T
    r = mat_mul(mat_mul(transpose3(ra), local), transpose3(jo))
    e = euler_xyz(r)
    cmds.setAttr(joint + ".rotate", e[0], e[1], e[2], type="double3")


def _align_ik_chain_to_pv_plane(ik_joints, bind_joints, pv_pos):
    """For nearly-straight limbs (< 8 deg bend, MMD ones often bent the wrong way),
    place `ik_joints[1]` strictly inside the (Start, End, PV) plane BEFORE attaching
    the ikHandle + poleVectorConstraint.

    Without this, `poleVectorConstraint` immediately flips a hyperextended MMD elbow
    across the limb axis (e.g. +0.32 cm -> -0.39 cm = 0.74 cm snap + ~4 deg twist),
    which `maintainOffset=True` then bakes as a permanent crooked offset on the bind joints.

    A bend that already points at the pole vector is KEPT (only its sideways part is
    removed). The bind knee/ankle copy the IK rotations, so the IK chain needs the same
    shape: flattening a 2.7 cm forward knee made the foot float ~5 cm in a squat.
    A straight or wrong-way limb gets a tiny nudge (0.05 cm at most) toward `pv_pos`.
    """
    s, m, e = ik_joints[:3]
    ps, pm, pe = world_pos(s), world_pos(m), world_pos(e)
    if _limb_bend_angle(ps, pm, pe) >= _MIN_REAL_BEND_DEG:
        return False
    ac = sub(pe, ps)
    if vlen(ac) < 1e-4:
        return False
    axis = norm(ac)
    proj = add(ps, mul_s(axis, dot(sub(pm, ps), axis)))
    pv_perp = sub(pv_pos, proj)
    pv_perp = sub(pv_perp, mul_s(axis, dot(pv_perp, axis)))
    if vlen(pv_perp) < 1e-4:
        return False
    side = norm(pv_perp)
    target_mid = add(proj, mul_s(side, max(dot(sub(pm, proj), side), min(0.05, vlen(ac) * 0.0012))))

    # Move ik_joints[1] cleanly while keeping ik_joints[2] (and any ball child) at its exact rest pose
    m_children = cmds.listRelatives(m, children=True, type="transform", fullPath=True) or []
    detached = []
    for ch in m_children:
        detached.append(cmds.parent(ch, world=True)[0])
    try:
        cmds.xform(m, ws=True, t=target_mid)
    finally:
        for ch in detached:
            if cmds.objExists(ch):
                cmds.parent(ch, m)

    # Re-zero rotations onto jointOrient matching bind_joints so IK chain starts at (0,0,0)
    for idx_j, (ij, bj) in enumerate(zip(ik_joints[:3], bind_joints[:3])):
        if cmds.objExists(ij) and cmds.objExists(bj):
            kids = cmds.listRelatives(ij, children=True, type="transform", fullPath=True) or []
            det_k = [cmds.parent(k, world=True)[0] for k in kids]
            try:
                cmds.matchTransform(ij, bj, position=False, rotation=True)
                cmds.makeIdentity(ij, apply=True, rotate=True, translate=False, scale=False)
            finally:
                for k in det_k:
                    if cmds.objExists(k):
                        cmds.parent(k, ij)
    return True


def _upgrade_mmd_mid_helper_expressions(start_j, mid_j, cons_grp):
    """Replace gimbal-flipping MMD Euler*0.5 helper expressions (e.g. Elbow_Back/Front,
    Knee_Back/Front) driven by `mid_j` with Quaternion Shortest (interpType=2) orientConstraints.

    MMD models commonly drive elbow/knee volume helpers via expressions like:
        Elbow_Back_L.rotateX = LowerArm_L.rotateX * 0.5;
        Elbow_Back_L.rotateY = LowerArm_L.rotateY * 0.5;
        Elbow_Back_L.rotateZ = LowerArm_L.rotateZ * 0.5;
    When IK bends the elbow past ~90 deg, `LowerArm_L.rotate` hits Euler gimbal flip
    (e.g. (-142, -96, +90)), and multiplying those flipped Euler angles by 0.5 causes a
    violent ~60+ deg twist pop at the elbow. A Quaternion Shortest 50/50 orientConstraint
    between `start_j` and `mid_j` preserves the exact intended volume with zero gimbal flip.
    """
    mid_short = short_name(mid_j)
    mid_leaf = mid_j.split("|")[-1]
    mid_names = {mid_short, mid_leaf}
    upgraded = []
    for expr in cmds.ls(type="expression") or []:
        try:
            script = cmds.expression(expr, q=True, s=True) or ""
        except Exception:
            continue
        matches = inherit.rotations(script)
        if not matches:
            continue
        # Group assignments by driven helper joint where driver matches mid_j
        helper_weights = {}
        for dst_tok, src_tok, w_val in matches:
            src_short = short_name(src_tok)
            if src_short not in mid_names and src_tok.split("|")[-1] not in mid_names or w_val < 0.0:
                continue
            helper_weights.setdefault(dst_tok, []).append(w_val)

        if not helper_weights:
            continue

        expr_helpers = []
        for dst_tok, ws in helper_weights.items():
            cand = cmds.ls(dst_tok, type="joint", long=True) or []
            if not cand:
                continue
            hj = next((j for j in cand if j.startswith(start_j + "|")), cand[0])
            if hj == mid_j or _is_rig_internal_joint(hj):
                continue
            # Only upgrade helpers under this limb's start joint (and not under mid_j)
            if _joint_distance_to_ancestor(hj, start_j) is None:
                continue
            if _joint_distance_to_ancestor(hj, mid_j) is not None:
                continue
            avg_w = sum(ws) / max(len(ws), 1)
            avg_w = max(0.05, min(0.95, abs(avg_w)))
            expr_helpers.append((hj, avg_w))

        if not expr_helpers:
            continue

        for plug, dst in zip(*[iter(cmds.listConnections(expr, source=False, destination=True, plugs=True,
                                                         connections=True, skipConversionNodes=True,
                                                         type="joint") or [])] * 2):
            _disconnect_transform_drivers(dst.split(".")[0], only=expr)

        for hj, w_mid in expr_helpers:
            for ax in ("rx", "ry", "rz"):
                plug = "{}.{}".format(hj, ax)
                if cmds.objExists(plug) and not cmds.getAttr(plug, lock=True):
                    if not cmds.listConnections(plug, source=True, destination=False):
                        try:
                            cmds.setAttr(plug, 0.0)
                        except Exception:
                            pass
            try:
                oc = cmds.parentConstraint(
                    start_j, mid_j, hj, skipTranslate=("x", "y", "z"), maintainOffset=True,
                    name=unique_name(short_name(hj) + "_quatHelper_orientCons"),
                )[0]
                cmds.setAttr(oc + ".interpType", 2)  # Shortest (quaternion, gimbal-free)
                w_attrs = cmds.parentConstraint(oc, q=True, weightAliasList=True) or []
                if len(w_attrs) >= 2:
                    cmds.setAttr("{}.{}".format(oc, w_attrs[0]), 1.0 - w_mid)
                    cmds.setAttr("{}.{}".format(oc, w_attrs[1]), w_mid)
                    _fade_helper(short_name(hj), start_j, mid_j, w_mid, *["{}.{}".format(oc, w) for w in w_attrs[:2]])
                if cons_grp and cmds.objExists(cons_grp):
                    cmds.parent(oc, cons_grp)
                upgraded.append(short_name(hj))
            except Exception as exc:
                cmds.warning("Could not upgrade helper {}: {}".format(short_name(hj), exc))
    return upgraded


def _fade_helper(name, start_j, mid_j, share, start_weight, mid_weight):
    """share_curve for a helper that a constraint turns: a fully folded limb has one pose for it, not two."""
    ensure_matrix_nodes()
    bend = cmds.createNode("multMatrix", name=unique_name(name + "_quatHelper_bend"), skipSelect=True)
    rest = om.MMatrix(cmds.getAttr(mid_j + ".worldMatrix[0]")) * om.MMatrix(cmds.getAttr(start_j + ".worldInverseMatrix[0]"))
    cmds.setAttr(bend + ".matrixIn[0]", list(rest.inverse()), type="matrix")
    cmds.connectAttr(mid_j + ".worldMatrix[0]", bend + ".matrixIn[1]")
    cmds.connectAttr(start_j + ".worldInverseMatrix[0]", bend + ".matrixIn[2]")
    turn = cmds.createNode("decomposeMatrix", name=unique_name(name + "_quatHelper_turn"), skipSelect=True)
    cmds.connectAttr(bend + ".matrixSum", turn + ".inputMatrix")
    left = cmds.createNode("reverse", name=unique_name(name + "_quatHelper_rest"), skipSelect=True)
    cmds.connectAttr(turn + ".outputQuatW", share_curve(name + "_quatHelper", share, HALF_TURN, mid_weight))
    cmds.connectAttr(mid_weight, left + ".inputX")
    cmds.connectAttr(left + ".outputX", start_weight)


APPEND_BLEND = "rtAppendBlend"
HALF_TURN = inherit.HALF_TURN  # degrees; from here on a helper bone gives back its share, see share_curve


def _append_rotations():
    """{joint: (expression, source joint, ratio)} for the MMD bones that repeat a part of another bone's rotation."""
    out = {}
    for expr in cmds.ls(type="expression") or []:
        try:
            script = cmds.expression(expr, q=True, s=True) or ""
        except Exception:
            continue
        for dst, src, ratio in inherit.rotations(script):
            dst, src = cmds.ls(dst, type="joint", long=True) or [], cmds.ls(src, type="joint", long=True) or []
            if len(dst) == 1 and len(src) == 1 and all(
                    (cmds.listConnections(dst[0] + ".rotate" + a, source=True, destination=False,
                                          skipConversionNodes=True) or [None])[0] == expr for a in "XYZ"):
                out[dst[0]] = (expr, src[0], ratio)
    return out


def _rotation_axes(joint):
    """The axes a joint's rotate channels turn about while the whole skeleton is at zero."""
    def turn(j, attr):
        return om.MEulerRotation([math.radians(v) for v in cmds.getAttr(j + attr)[0]]).asMatrix()

    m, first = om.MMatrix(), True
    while joint and cmds.nodeType(joint) == "joint":
        m = m * (om.MMatrix() if first else turn(joint, ".rotateAxis")) * turn(joint, ".jointOrient")
        joint, first = parent_of(joint), False
    return m


def share_curve(name, share, start, plug, goal=None):
    """Drive `plug`, the weight of a quaternion blend from no turn to a whole one, with `share`; returns the input,
    which takes the W of the whole turn's quaternion.

    A share of a turn has two answers at 180 degrees, half of it to the left or to the right, and the bone jumped
    from one to the other. From `start` degrees on the share goes back to none (or to all of it, for more than
    half), where both sides meet. `goal`: the turn it has at 180 degrees.
    """
    curve = cmds.createNode("animCurveUU", name=unique_name(name + "_shareCurve"), skipSelect=True)
    goal, wide = (0.0 if share <= 0.5 else 180.0) if goal is None else goal, 180.0 - start
    rows = [(0.0, goal / 180.0)]
    for i in range(1, 17):
        t = 1.0 - i / 16.0
        angle = start + wide * t
        turn = (share * start * (2 * t ** 3 - 3 * t ** 2 + 1) + share * wide * (t ** 3 - 2 * t ** 2 + t)
                + goal * (3 * t ** 2 - 2 * t ** 3))
        rows.append((math.cos(math.radians(angle / 2.0)), turn / angle))
    for w, v in sorted([(-w, v) for w, v in rows[1:]] + rows):
        cmds.setKeyframe(curve, float=w, value=v, inTangentType="linear", outTangentType="linear")
    cmds.setAttr(curve + ".preInfinity", 0)
    cmds.setAttr(curve + ".postInfinity", 0)
    cmds.connectAttr(curve + ".output", plug)
    return curve + ".input"


def steady_share(name, share, base, moving, created=None, ends=((0.6, 0.0), (1.0, 1.0))):
    """Plug with the weight of a parentConstraint that blends between `base` and `moving`; `share` is the plug asked for.

    Half of a turn has two answers at 180 degrees, so what hung there by a half jumped from one side to the other. From
    120 degrees between the two on, the share moves towards the one `ends` gives for half a circle: none of it up to
    0.6 and then more, all of it at 1. Below 120 degrees, and at 0 and 1, the share is what was asked for.
    Call with both where the constraint takes its offsets.
    """
    def node(kind, what):
        n = cmds.createNode(kind, name=unique_name("{}_{}".format(name, what)), skipSelect=True)
        if created is not None:
            created.append(n)
        return n

    def curve(what, source, rows):
        n = node("animCurveUU", what)
        for x, v in rows:
            cmds.setKeyframe(n, float=x, value=v, inTangentType="flat", outTangentType="flat")
        cmds.connectAttr(source, n + ".input")
        return n + ".output"

    ensure_matrix_nodes()
    rest = mat_mul(rot3(world_matrix(moving)), transpose3(rot3(world_matrix(base))))
    turn = node("multMatrix", "followTurn")
    cmds.setAttr(turn + ".matrixIn[0]", flat(compose(transpose3(rest), [0.0, 0.0, 0.0])), type="matrix")
    cmds.connectAttr(moving + ".worldMatrix[0]", turn + ".matrixIn[1]")
    cmds.connectAttr(base + ".worldInverseMatrix[0]", turn + ".matrixIn[2]")
    parts = node("decomposeMatrix", "followTurnParts")
    cmds.connectAttr(turn + ".matrixSum", parts + ".inputMatrix")
    near = math.cos(math.radians(60.0))  # W of a turn by 120 degrees
    asked = curve("followNear", parts + ".outputQuatW", ((-near, 1.0), (0.0, 0.0), (near, 1.0)))
    far = curve("followFar", share, ends)
    out = node("blendTwoAttr", "followShare")
    cmds.connectAttr(asked, out + ".attributesBlender")
    cmds.connectAttr(far, out + ".input[0]")
    cmds.connectAttr(share, out + ".input[1]")
    return out + ".output"


def smooth_append_rotations(driven, cons_grp):
    """Let the MMD helper bones (sleeves, wrist, shoulder and hip volume) follow the bones in `driven` cleanly.

    The import writes them as expressions (mmd_studio/inherit.py says how). Older imports multiplied the three
    channels, which jumped or turned the wrong way under IK; nodes do the same as the expressions of today and
    are faster while animating. The translation lines of the expression stay, and the expression comes back with
    the rig's removal.
    """
    links = _append_rotations()
    driven, more = set(cmds.ls(list(driven), long=True) or []), True
    fixed = set(driven)
    while more:  # copies of copies: ankle -> ankleD -> its helper
        found = {d for d, (_e, src, _r) in links.items() if src in driven} - driven
        driven |= found
        more = bool(found)
    done, whole = [], {}
    for dst, (expr, src, ratio) in sorted(links.items()):
        if src not in driven or dst in fixed or _is_rig_internal_joint(dst) or not 0.0 < abs(ratio) <= 1.0:
            continue
        away = _rotation_axes(dst) * _rotation_axes(src).inverse()
        same = away.isEquivalent(om.MMatrix(), 1e-3)
        if ratio == 1.0 and same:
            continue  # an exact copy
        if any(cmds.getAttr("{}.rotate{}".format(dst, a), lock=True) for a in "XYZ"):
            continue
        if not done:
            from .stretch_layer import _need_matrix_nodes
            try:
                _need_matrix_nodes()
            except RuntimeError as exc:
                cmds.warning(str(exc))
                return done
        name = short_name(dst)
        holder = cmds.group(empty=True, name=unique_name(name + "_append"), parent=cons_grp)
        holder = cmds.ls(holder, long=True)[0]
        order = cmds.getAttr(dst + ".rotateOrder")
        cmds.setAttr(holder + ".rotateOrder", order)
        blend = cmds.createNode("pairBlend", name=unique_name(name + "_append_part"), skipSelect=True)
        cmds.addAttr(holder, longName=APPEND_BLEND, attributeType="message")
        cmds.connectAttr(blend + ".message", holder + "." + APPEND_BLEND)
        cmds.setAttr(blend + ".rotInterpolation", 1)  # quaternions
        cmds.connectAttr(src + ".rotateOrder", blend + ".rotateOrder")
        if abs(ratio) == 1.0:
            cmds.setAttr(blend + ".weight", 1.0)
        else:
            if src not in whole:
                full = cmds.createNode("composeMatrix", name=unique_name(short_name(src) + "_append_full"), skipSelect=True)
                cmds.connectAttr(src + ".rotate", full + ".inputRotate")
                cmds.connectAttr(src + ".rotateOrder", full + ".inputRotateOrder")
                whole[src] = cmds.createNode("decomposeMatrix", name=unique_name(short_name(src) + "_append_quat"), skipSelect=True)
                cmds.connectAttr(full + ".outputMatrix", whole[src] + ".inputMatrix")
            cmds.connectAttr(whole[src] + ".outputQuatW", share_curve(name + "_append", abs(ratio), HALF_TURN, blend + ".weight"))
        for a in "XYZ":
            cmds.connectAttr("{}.rotate{}".format(src, a), "{}.inRotate{}2".format(blend, a))
        turn = cmds.createNode("composeMatrix", name=unique_name(name + "_append_turn"), skipSelect=True)
        cmds.connectAttr(blend + ".outRotate", turn + ".inputRotate")
        cmds.connectAttr(src + ".rotateOrder", turn + ".inputRotateOrder")
        plug = turn + ".outputMatrix"
        if ratio < 0.0:
            back = cmds.createNode("inverseMatrix", name=unique_name(name + "_append_back"), skipSelect=True)
            cmds.connectAttr(plug, back + ".inputMatrix")
            plug = back + ".outputMatrix"
        if not same:
            axes = cmds.createNode("multMatrix", name=unique_name(name + "_append_axes"), skipSelect=True)
            cmds.setAttr(axes + ".matrixIn[0]", list(away), type="matrix")
            cmds.connectAttr(plug, axes + ".matrixIn[1]")
            cmds.setAttr(axes + ".matrixIn[2]", list(away.inverse()), type="matrix")
            plug = axes + ".matrixSum"
        out = cmds.createNode("decomposeMatrix", name=unique_name(name + "_append_out"), skipSelect=True)
        cmds.setAttr(out + ".inputRotateOrder", order)
        cmds.connectAttr(plug, out + ".inputMatrix")
        cmds.connectAttr(out + ".outputRotate", holder + ".rotate")
        channels = ["rotate" + a for a in "XYZ"]
        _disconnect_transform_drivers(dst, only=expr, attrs=channels)
        for a in channels:
            cmds.connectAttr("{}.{}".format(holder, a), "{}.{}".format(dst, a))
        done.append(name)
    return done


def append_blends(rig_nodes):
    """The blend nodes of smooth_append_rotations below these rig nodes. They hang between bones and are found only here."""
    plugs = [n + "." + APPEND_BLEND for n in rig_nodes if cmds.attributeQuery(APPEND_BLEND, node=n, exists=True)]
    blends = cmds.listConnections(plugs, source=True, destination=False) or [] if plugs else []
    out, step = list(blends), [b + ".weight" for b in blends]
    while step:  # what drives their weight: curve, quaternion and matrix of the source bone, but not the bone
        step = [n for n in dict.fromkeys(cmds.listConnections(step, source=True, destination=False, skipConversionNodes=True) or [])
                if n not in out and cmds.nodeType(n) in ("animCurveUU", "decomposeMatrix", "composeMatrix")]
        out += step
    return out


def _square_hinge(joint, hinge, along):
    """Make world axis `hinge` the local Z axis `joint` turns about, without moving or turning the joint.

    The RP solver scales the three angles of the elbow or knee together. When the hinge lies between two axes, as on
    MMD bones with world axes, the elbow leaves the plane of the pole vector as it bends: 16 degrees at 90.
    jointOrient holds the hinge frame, rotateAxis takes it back, so the bone keeps the axes everything else expects.
    """
    par = parent_of(joint)
    par_rot = [norm(r) for r in rot3(world_matrix(par))] if par else [[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]]
    now = [norm(r) for r in rot3(world_matrix(joint))]
    z = norm(hinge)
    y = norm(cross(z, along))
    frame = mat_mul([cross(y, z), y, z], transpose3(par_rot))
    orient, axis = euler_xyz(frame), euler_xyz(mat_mul(mat_mul(now, transpose3(par_rot)), transpose3(frame)))
    cmds.setAttr(joint + ".rotate", 0.0, 0.0, 0.0, type="double3")
    cmds.setAttr(joint + ".jointOrient", *orient, type="double3")
    cmds.setAttr(joint + ".rotateAxis", *axis, type="double3")


def _set_ik_preferred_angle(ik_joints, pv_pos, degrees=8.0):
    """Give a (nearly) straight IK chain a preferred angle that bends toward the PV.

    Root cause of the "elbow in the wrong place" bug: the RP solver was created on a
    straight MMD arm with no preferred angle, so it had no bend direction. The pole
    vector only defines the plane; inside it the elbow could bend the wrong way or flip.
    Here the chain is bent slightly toward the pole vector, the preferred angle is
    stored, and the chain is returned to rest.
    """
    s, m, e = ik_joints[:3]
    ps, pm, pe = world_pos(s), world_pos(m), world_pos(e)
    if _limb_bend_angle(ps, pm, pe) >= _MIN_REAL_BEND_DEG:
        _square_hinge(m, cross(sub(pm, ps), sub(pe, pm)), sub(pe, pm))
        cmds.joint(s, edit=True, setPreferredAngles=True, children=True)
        return False
    a = norm(sub(pe, ps))
    d = sub(pv_pos, pm)
    d = sub(d, mul_s(a, dot(d, a)))
    if vlen(d) < 1e-6:
        return False
    n = cross(a, norm(d))  # rotating the limb axis about n by +deg moves it toward the PV
    _square_hinge(m, n, a)
    _rotate_joint_world(s, _axis_angle_rows(n, degrees))
    _rotate_joint_world(m, _axis_angle_rows(n, -2.0 * degrees))
    cmds.joint(s, edit=True, setPreferredAngles=True, children=True)
    for j in (s, m):
        cmds.setAttr(j + ".rotate", 0.0, 0.0, 0.0, type="double3")
    return True


def _add_guide_line(start_node, end_node, name, parent_grp):
    p0 = world_pos(start_node)
    p1 = world_pos(end_node)
    crv = cmds.curve(degree=1, point=[p0, p1], name=unique_name(name))
    shape = cmds.listRelatives(crv, shapes=True, fullPath=True)[0]
    cmds.setAttr(shape + ".overrideEnabled", 1)
    cmds.setAttr(shape + ".overrideDisplayType", 2)
    # The CVs are already placed in world space by the clusters. Without this the
    # curve also inherits its parent group's motion (the IK group follows the root),
    # so the guide line drifted twice as far as the controls.
    cmds.setAttr(crv + ".inheritsTransform", 0)
    c0 = cmds.cluster(crv + ".cv[0]", name=unique_name(name + "_c0"))[1]
    c1 = cmds.cluster(crv + ".cv[1]", name=unique_name(name + "_c1"))[1]
    for cl, tgt in ((c0, start_node), (c1, end_node)):
        cmds.setAttr(cl + ".visibility", 0)
        cmds.parentConstraint(tgt, cl, maintainOffset=False)
        cmds.parent(cl, parent_grp)
    cmds.parent(crv, parent_grp)
    return crv


def _lock_hide(node, attrs):
    for a in attrs:
        plug = "{}.{}".format(node, a)
        if cmds.objExists(plug):
            try:
                cmds.setAttr(plug, lock=True, keyable=False, channelBox=False)
            except Exception:
                pass


def _add_meta_attr(node, attr_name, value):
    if not cmds.attributeQuery(attr_name, node=node, exists=True):
        cmds.addAttr(node, longName=attr_name, dataType="string")
    cmds.setAttr("{}.{}".format(node, attr_name), str(value), type="string")


def _get_meta_attr(node, attr_name, default=""):
    """Stored metadata; DAG long paths are re-resolved so a re-parented rig keeps working."""
    if node and cmds.objExists(node) and cmds.attributeQuery(attr_name, node=node, exists=True):
        val = cmds.getAttr("{}.{}".format(node, attr_name)) or default
        if isinstance(val, str) and val.startswith("|"):
            val = ",".join(resolve_path_list(val, node))
        if attr_name in _NODE_LISTS:  # nodes without a path: they keep their name when the rig is moved, not in a reference
            val = ",".join(resolve_name(n, node) for n in val.split(",") if n)
        return val
    return default


HIPS_FOLLOW_META = "rtHipsFollow"  # hips joint blended in by <IK ctrl>.FollowHips
_NODE_LISTS = ("rtHipsFollowNodes", "rtPvFollowNodes", "rtToeContactNodes", "rtRollLimitStretch", "rtCustomRoll")

IK_SPACES = (
    ("root", "Character Root (recommended · feet do not follow pelvis rotation)"),
    ("parent", "Limb Parent (Hips/Pelvis · v3.4-3.5 behaviour)"),
    ("world", "World (fixed)"),
)


def resolve_ik_space_target(start_joint, space="root"):
    """Return the node the IK controls should follow for `space`, or None for world.

    - root  : top-most joint of the skeleton (MMD 全ての親 / Root). Moving the whole
              character carries the feet, but rotating the pelvis does not swing them.
    - parent: the limb's own parent joint (Hips/Pelvis). Matches v3.4/v3.5 behaviour.
    - world : no follow.
    """
    if space == "world":
        return None
    parent = parent_of(start_joint)
    if space == "parent":
        return parent
    top = top_joint_ancestor(start_joint)
    return top or parent


# ---------------------------------------------------------------------------
# Ball Roll (Reverse Foot) DG Graph & Hierarchy
# ---------------------------------------------------------------------------
def _wire_ball_roll_dg(
    foot_ctrl,
    heel_piv,
    toe_tip_piv,
    bank_in_piv,
    bank_out_piv,
    ball_roll_piv,
    toe_wiggle_piv,
    side_sign=1.0,
    prefix="Foot",
    default_break_angle=35.0,
    default_straight_angle=70.0,
):
    """Wire smooth reverse-foot DG graph with ToeStraightAngle unroll.

    FootRoll behavior (for any F):
      - F < 0                 : Heel pivots back by F (lifts forefoot cleanly above sole_y)
      - 0 <= F <= B           : Ball pivots by F, ToeTip = 0 (toes stay 100% glued to floor)
      - B < F <= S            : Ball smoothly unrolls B -> 0 while ToeTip ramps 0 -> S
                                (total ankle pitch = Ball + ToeTip == F identically!)
      - F > S                 : Ball = 0, ToeTip = F (clean tiptoe)
    When `default_break_angle == 0.0` (unskinned-toe rigid foot), F > 0 rolls cleanly around
    ToeTip immediately so rigid toes never dip through the floor.
    """
    if not cmds.attributeQuery("footRollSettings", node=foot_ctrl, exists=True):
        cmds.addAttr(
            foot_ctrl,
            longName="footRollSettings",
            niceName="--- Foot Roll ---",
            attributeType="enum",
            enumName="--------",
            keyable=True,
        )
        cmds.setAttr(foot_ctrl + ".footRollSettings", lock=True)

    attrs = [
        ("FootRoll", 0.0, -90.0, 120.0),
        ("RollBreakAngle", float(default_break_angle), 0.0, 85.0),
        ("ToeStraightAngle", float(default_straight_angle), 10.0, 120.0),
        ("BallRoll", 0.0, -90.0, 90.0),
        ("ToeRoll", 0.0, -90.0, 90.0),
        ("ToeWiggle", 0.0, -90.0, 90.0),
        ("HeelRoll", 0.0, -90.0, 90.0),
        ("HeelTwist", 0.0, -90.0, 90.0),
        ("ToeTwist", 0.0, -90.0, 90.0),
        ("FootBank", 0.0, -90.0, 90.0),
    ]
    for aname, default, mn, mx in attrs:
        if not cmds.attributeQuery(aname, node=foot_ctrl, exists=True):
            cmds.addAttr(
                foot_ctrl,
                longName=aname,
                attributeType="double",
                defaultValue=default,
                minValue=mn,
                maxValue=mx,
                keyable=True,
            )

    # 1. Heel rock (F < 0)
    heel_clamp = cmds.createNode("clamp", name=unique_name(prefix + "_heelClamp"))
    cmds.setAttr(heel_clamp + ".minR", -180.0)
    cmds.setAttr(heel_clamp + ".maxR", 0.0)
    cmds.connectAttr(foot_ctrl + ".FootRoll", heel_clamp + ".inputR", force=True)

    heel_sum = cmds.createNode("plusMinusAverage", name=unique_name(prefix + "_heelSum"))
    cmds.connectAttr(heel_clamp + ".outputR", heel_sum + ".input1D[0]", force=True)
    cmds.connectAttr(foot_ctrl + ".HeelRoll", heel_sum + ".input1D[1]", force=True)
    cmds.connectAttr(heel_sum + ".output1D", heel_piv + ".rotateX", force=True)

    # 2. Positive FootRoll F+ = clamp(F, 0, 180)
    pos_roll = cmds.createNode("clamp", name=unique_name(prefix + "_posRollClamp"))
    cmds.setAttr(pos_roll + ".minR", 0.0)
    cmds.setAttr(pos_roll + ".maxR", 180.0)
    cmds.connectAttr(foot_ctrl + ".FootRoll", pos_roll + ".inputR", force=True)

    # Phase 1: b_up = clamp(F, 0, RollBreakAngle)
    ball_clamp = cmds.createNode("clamp", name=unique_name(prefix + "_ballClamp"))
    cmds.setAttr(ball_clamp + ".minR", 0.0)
    cmds.connectAttr(foot_ctrl + ".RollBreakAngle", ball_clamp + ".maxR", force=True)
    cmds.connectAttr(foot_ctrl + ".FootRoll", ball_clamp + ".inputR", force=True)

    # Phase 2 unroll ratio: u = clamp((F - B) / max(S - B, 1.0), 0, 1)
    toe_diff = cmds.createNode("plusMinusAverage", name=unique_name(prefix + "_toeDiff"))
    cmds.setAttr(toe_diff + ".operation", 2)
    cmds.connectAttr(foot_ctrl + ".FootRoll", toe_diff + ".input1D[0]", force=True)
    cmds.connectAttr(foot_ctrl + ".RollBreakAngle", toe_diff + ".input1D[1]", force=True)

    span_sub = cmds.createNode("plusMinusAverage", name=unique_name(prefix + "_rollSpan"))
    cmds.setAttr(span_sub + ".operation", 2)
    cmds.connectAttr(foot_ctrl + ".ToeStraightAngle", span_sub + ".input1D[0]", force=True)
    cmds.connectAttr(foot_ctrl + ".RollBreakAngle", span_sub + ".input1D[1]", force=True)

    span_safe = cmds.createNode("clamp", name=unique_name(prefix + "_rollSpanSafe"))
    cmds.setAttr(span_safe + ".minR", 1.0)
    cmds.setAttr(span_safe + ".maxR", 180.0)
    cmds.connectAttr(span_sub + ".output1D", span_safe + ".inputR", force=True)

    u_div = cmds.createNode("multiplyDivide", name=unique_name(prefix + "_unrollRatio"))
    cmds.setAttr(u_div + ".operation", 2)  # divide
    cmds.connectAttr(toe_diff + ".output1D", u_div + ".input1X", force=True)
    cmds.connectAttr(span_safe + ".outputR", u_div + ".input2X", force=True)

    u_clamp = cmds.createNode("clamp", name=unique_name(prefix + "_unrollClamp"))
    cmds.setAttr(u_clamp + ".minR", 0.0)
    cmds.setAttr(u_clamp + ".maxR", 1.0)
    cmds.connectAttr(u_div + ".outputX", u_clamp + ".inputR", force=True)

    u_rev = cmds.createNode("reverse", name=unique_name(prefix + "_unrollRev"))
    from .motion import roll_curve
    cmds.connectAttr(roll_curve(foot_ctrl, u_clamp + ".outputR", prefix), u_rev + ".inputX", force=True)

    # ball_from_roll = b_up * (1 - u)
    ball_roll_md = cmds.createNode("multiplyDivide", name=unique_name(prefix + "_ballUnrollMul"))
    cmds.setAttr(ball_roll_md + ".operation", 1)
    cmds.connectAttr(ball_clamp + ".outputR", ball_roll_md + ".input1X", force=True)
    cmds.connectAttr(u_rev + ".outputX", ball_roll_md + ".input2X", force=True)

    ball_sum = cmds.createNode("plusMinusAverage", name=unique_name(prefix + "_ballSum"))
    cmds.connectAttr(ball_roll_md + ".outputX", ball_sum + ".input1D[0]", force=True)
    cmds.connectAttr(foot_ctrl + ".BallRoll", ball_sum + ".input1D[1]", force=True)
    cmds.connectAttr(ball_sum + ".output1D", ball_roll_piv + ".rotateX", force=True)

    # toe_from_roll = F+ - ball_from_roll  (exact identity: toe + ball == F+ for all F >= 0!)
    toe_from_roll = cmds.createNode("plusMinusAverage", name=unique_name(prefix + "_toeFromRoll"))
    cmds.setAttr(toe_from_roll + ".operation", 2)
    cmds.connectAttr(pos_roll + ".outputR", toe_from_roll + ".input1D[0]", force=True)
    cmds.connectAttr(ball_roll_md + ".outputX", toe_from_roll + ".input1D[1]", force=True)

    toe_sum = cmds.createNode("plusMinusAverage", name=unique_name(prefix + "_toeSum"))
    cmds.connectAttr(toe_from_roll + ".output1D", toe_sum + ".input1D[0]", force=True)
    cmds.connectAttr(foot_ctrl + ".ToeRoll", toe_sum + ".input1D[1]", force=True)
    cmds.connectAttr(toe_sum + ".output1D", toe_tip_piv + ".rotateX", force=True)

    cmds.connectAttr(foot_ctrl + ".ToeWiggle", toe_wiggle_piv + ".rotateX", force=True)
    cmds.connectAttr(foot_ctrl + ".HeelTwist", heel_piv + ".rotateY", force=True)
    cmds.connectAttr(foot_ctrl + ".ToeTwist", toe_tip_piv + ".rotateY", force=True)

    bank_out_clamp = cmds.createNode("clamp", name=unique_name(prefix + "_bankOutClamp"))
    cmds.setAttr(bank_out_clamp + ".minR", 0.0)
    cmds.setAttr(bank_out_clamp + ".maxR", 90.0)
    cmds.connectAttr(foot_ctrl + ".FootBank", bank_out_clamp + ".inputR", force=True)

    bank_in_clamp = cmds.createNode("clamp", name=unique_name(prefix + "_bankInClamp"))
    cmds.setAttr(bank_in_clamp + ".minR", -90.0)
    cmds.setAttr(bank_in_clamp + ".maxR", 0.0)
    cmds.connectAttr(foot_ctrl + ".FootBank", bank_in_clamp + ".inputR", force=True)

    bank_mult = cmds.createNode("multiplyDivide", name=unique_name(prefix + "_bankSign"))
    sign_z = -1.0 if side_sign >= 0 else 1.0
    cmds.setAttr(bank_mult + ".input2X", sign_z)
    cmds.setAttr(bank_mult + ".input2Y", sign_z)
    cmds.connectAttr(bank_out_clamp + ".outputR", bank_mult + ".input1X", force=True)
    cmds.connectAttr(bank_in_clamp + ".outputR", bank_mult + ".input1Y", force=True)
    cmds.connectAttr(bank_mult + ".outputX", bank_out_piv + ".rotateZ", force=True)
    cmds.connectAttr(bank_mult + ".outputY", bank_in_piv + ".rotateZ", force=True)


def _detect_foot_contact_points(ankle_j, ball_j, p_ankle, p_ball, p_toe, side_sign=1.0):
    """Measure exact sole height, heel back, toe front and inner/outer sole edges from the
    character's skinned foot mesh (with clean geometric fallback when unskinned).

    Also detects whether `ball_j` carries real skin weights (`ball_skinned`).
    """
    unit = char_unit(ankle_j)
    foot_len = max(dist([p_ankle[0], 0.0, p_ankle[2]], [p_ball[0], 0.0, p_ball[2]]), 4.0 * unit)
    p_ref = p_toe if dist([p_ankle[0], 0.0, p_ankle[2]], [p_toe[0], 0.0, p_toe[2]]) > 1e-3 else p_ball
    fwd, side, yaw = _foot_frame(p_ankle, p_ref)

    ball_fwd = dot([p_ball[0] - p_ankle[0], 0.0, p_ball[2] - p_ankle[2]], fwd)
    toe_est_fwd = dot([p_toe[0] - p_ankle[0], 0.0, p_toe[2] - p_ankle[2]], fwd)

    ground_y = min(p_toe[1], p_ball[1], 0.0)
    if abs(ground_y) < foot_len * 0.6:
        ground_y = 0.0
    heel_fwd = -foot_len * 0.45
    toe_fwd = max(toe_est_fwd, ball_fwd + foot_len * 0.35)
    bank_in_off = foot_len * 0.35
    bank_out_off = foot_len * 0.35
    ball_skinned = True
    from_mesh = False
    foot_pts = []

    ankle_set = set()
    ball_set = set()
    if ankle_j and cmds.objExists(ankle_j):
        ankle_set.add((cmds.ls(ankle_j, long=True) or [ankle_j])[0])
    if ball_j and cmds.objExists(ball_j):
        bl = (cmds.ls(ball_j, long=True) or [ball_j])[0]
        ball_set.add(bl)
        for d in cmds.listRelatives(bl, allDescendents=True, type="joint", fullPath=True) or []:
            ball_set.add(d)
    foot_set = ankle_set | ball_set

    if foot_set:
        ankle_w_sum = 0.0
        ball_w_sum = 0.0
        max_xz_r = max(foot_len * 2.8, abs(p_ankle[1]) * 3.0, 12.0 * unit)
        max_y = p_ankle[1] + foot_len * 0.35

        hidden_pts = []  # used only when no visible mesh covers the foot
        for sc in cmds.ls(type="skinCluster") or []:
            try:
                sel = om.MSelectionList()
                sel.add(sc)
                fn_skin = oma.MFnSkinCluster(sel.getDependNode(0))
                infs = fn_skin.influenceObjects()
                a_idxs = []
                b_idxs = []
                for i, inf in enumerate(infs):
                    fp = inf.fullPathName()
                    if fp in ankle_set:
                        a_idxs.append(i)
                    elif fp in ball_set:
                        b_idxs.append(i)
                if not a_idxs and not b_idxs:
                    continue
                geos = fn_skin.getOutputGeometry()
                if not geos:
                    continue
                mesh_dag = om.MDagPath.getAPathTo(geos[0])
                if not mesh_dag.hasFn(om.MFn.kMesh):
                    continue
                fn_mesh = om.MFnMesh(mesh_dag)
                n_vtx = fn_mesh.numVertices
                if n_vtx <= 0:
                    continue
                comp_fn = om.MFnSingleIndexedComponent()
                vcomp = comp_fn.create(om.MFn.kMeshVertComponent)
                comp_fn.setCompleteData(n_vtx)
                weights, num_infs = fn_skin.getWeights(mesh_dag, vcomp)
                pts = fn_mesh.getPoints(om.MSpace.kWorld)
                target = foot_pts if mesh_dag.isVisible() else hidden_pts
                for v in range(n_vtx):
                    base = v * num_infs
                    wa = sum(weights[base + idx] for idx in a_idxs)
                    wb = sum(weights[base + idx] for idx in b_idxs)
                    if wa > 1e-4:
                        ankle_w_sum += wa
                    if wb > 1e-4:
                        ball_w_sum += wb
                    if wa + wb >= 0.25:
                        pt = pts[v]
                        if pt.y <= max_y:
                            dx = pt.x - p_ankle[0]
                            dz = pt.z - p_ankle[2]
                            if dx * dx + dz * dz <= max_xz_r * max_xz_r:
                                target.append((pt.x, pt.y, pt.z, wa / (wa + wb)))
            except Exception:
                continue

        if len(foot_pts) < 6:
            foot_pts = hidden_pts

        if ankle_w_sum + ball_w_sum > 0.1:
            ball_skinned = (ball_w_sum > 0.05)

        if len(foot_pts) >= 6:
            from_mesh = True
            ys = sorted(p[1] for p in foot_pts)
            p2 = ys[min(len(ys) - 1, max(1, len(ys) // 50))]
            sole_y = ys[0] if (p2 - ys[0]) <= foot_len * 0.45 else p2
            ground_y = sole_y

            foot_h = max(p_ankle[1] - ground_y, foot_len * 0.25)
            sole_band = max(foot_h * 0.22, foot_len * 0.10)
            sole_pts = [p for p in foot_pts if p[1] <= ground_y + sole_band]
            if len(sole_pts) < 4:
                sole_pts = foot_pts
            low_pts = [p for p in foot_pts if p[1] <= ground_y + max(foot_h * 0.48, foot_len * 0.25)]
            if len(low_pts) < 4:
                low_pts = foot_pts

            sole_fwds = [dot([p[0] - p_ankle[0], 0.0, p[2] - p_ankle[2]], fwd) for p in sole_pts]
            low_fwds = [dot([p[0] - p_ankle[0], 0.0, p[2] - p_ankle[2]], fwd) for p in low_pts]
            heel_fwd = max(-foot_len * 1.20, min(min(sole_fwds), -foot_len * 0.12))
            toe_fwd = max(ball_fwd + foot_len * 0.08, min(max(low_fwds), foot_len * 2.50))

            s_dir = 1.0 if side_sign >= 0 else -1.0
            signed_sides = [
                dot([p[0] - p_ball[0], 0.0, p[2] - p_ball[2]], side) * s_dir
                for p in sole_pts
            ]
            bank_out_off = max(foot_len * 0.15, min(max(signed_sides), foot_len * 0.90))
            bank_in_off = max(foot_len * 0.15, min(-min(signed_sides), foot_len * 0.90))

    p_heel = [p_ankle[0] + fwd[0] * heel_fwd, ground_y, p_ankle[2] + fwd[2] * heel_fwd]
    p_toe_piv = [p_ankle[0] + fwd[0] * toe_fwd, ground_y, p_ankle[2] + fwd[2] * toe_fwd]
    p_bank_in = add([p_ball[0], ground_y, p_ball[2]], mul_s(side, -side_sign * bank_in_off))
    p_bank_out = add([p_ball[0], ground_y, p_ball[2]], mul_s(side, side_sign * bank_out_off))
    return {
        "ground_y": ground_y,
        "foot_len": foot_len,
        "fwd": fwd,
        "side": side,
        "yaw": yaw,
        "p_heel": p_heel,
        "p_toe_piv": p_toe_piv,
        "p_bank_in": p_bank_in,
        "p_bank_out": p_bank_out,
        "ball_skinned": ball_skinned,
        "from_mesh": from_mesh,
        "foot_pts": foot_pts,
    }


# ---------------------------------------------------------------------------
# Foot ground contact
# ---------------------------------------------------------------------------
# A shoe is rounded, upturned and narrower at the heel, so no fixed pivot keeps it on the
# floor. The foot's own vertices are measured once instead. How far the sole reaches below a
# reference point depends only on the direction the foot is tipped to (azimuth and tilt) and on
# the ball angle. That "reach" is stored in lookup curves (no expressions), and a group below the
# last pivot moves the foot vertically so the lowest vertex stays on the floor. Every mix of
# heel, toe, bank and twist goes through the same table, and the pivots themselves never move.
TOE_PROFILE_META = "rtToeProfile"  # "v4|ground|x,y,z,ankle_weight;..." in the foot control's space
TOE_CONTACT_META = "rtToeContactNodes"
CONTACT_GROUP_META = "rtFootContact"
ROLL_SOURCES_META = "rtRollSources"  # "ToeTip=plug;..." what drives a pivot without the reach limit
ROLL_LIMIT_META = "rtRollLimitInfo"  # "hip reference|ankle target|leg length (unscaled)"
ROLL_LIMIT_NODE_META = "rtRollLimitStretch"
ROLL_LIMIT_OFF_META = "rtRollLimitOff"  # pivots whose limit was given up for a contact lock
_PIVOT_AXIS = {"Heel": "X", "ToeTip": "X", "Ball": "X", "BankIn": "Z", "BankOut": "Z"}
_TILTS = ([i * 0.5 for i in range(10)] + [5.0 + i * 1.25 for i in range(20)] + [30.0 + i * 2.5 for i in range(37)]
          + [130.0, 145.0, 160.0, 180.0])
_TILTS_COARSE = [0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.5, 15.0, 17.5, 20.0, 22.5, 25.0,
                 27.5, 30.0, 33.0, 36.0, 40.0, 45.0, 50.0, 55.0, 60.0, 67.5, 75.0, 82.5, 90.0, 105.0, 120.0, 180.0]
_BALL_ANGLES = [0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 7.5, 10.0, 12.5, 15.0, 17.5, 20.0, 25.0, 30.0,
                35.0, 40.0, 47.5, 55.0, 62.5, 70.0, 80.0, 90.0]
_SIDE_BALL_STOPS = 6      # ball angles kept for directions to the sides ...
_REAR_BALL_STOPS = 12     # ... and towards the heel, where the bent ball takes over from the heel
_DIRECTION_STEP = 2.5     # candidates for the stored directions, in degrees ...
_DIRECTION_STOPS = 24     # ... of which this many are kept
_AZIMUTH_WRAP = 47.3      # an azimuth that no plain roll or bank ever reaches


def _lowest_hull(points):
    """Points (forward, up, ...) that can touch the floor when tipping forward."""
    pts = sorted(points, key=lambda q: (q[0], q[1]))

    def chain(ordered):
        hull = []
        for p in ordered:
            while len(hull) > 1 and ((hull[-1][0] - hull[-2][0]) * (p[1] - hull[-2][1])
                                     - (hull[-1][1] - hull[-2][1]) * (p[0] - hull[-2][0])) <= 0.0:
                hull.pop()
            hull.append(p)
        return hull

    return chain(pts) + chain(pts[::-1])  # past 90 deg the upper front takes over


def _ball_bent(points, ball, deg):
    """The foot after the ankle rolled `deg` around the ball (linear skinning)."""
    a = math.radians(deg)
    s, c = math.sin(a), math.cos(a)
    out = []
    for p in points:
        dy, dz, w = p[1] - ball[1], p[2] - ball[2], p[3]
        out.append((p[0], p[1] + w * (dy * c - dz * s - dy), p[2] + w * (dz * c + dy * s - dz)))
    return out


def _sole_reach(bent, centre, azimuth, tilts):
    """How far the foot reaches below `centre` when tipped by each tilt towards `azimuth`."""
    s, c = math.sin(math.radians(azimuth)), math.cos(math.radians(azimuth))
    hull = _lowest_hull([((x - centre[0]) * s + (z - centre[2]) * c, y - centre[1]) for x, y, z in bent])
    angles = [(math.sin(math.radians(t)), math.cos(math.radians(t))) for t in tilts]
    return [max(r * st - y * ct for r, y in hull) for st, ct in angles]


def _pick_stops(xs, rows, start, limit, tolerance, weights=None):
    """Fewest indices of `xs` whose linear blend reproduces all rows."""
    stops = sorted(start)
    while len(stops) < limit:
        worst, pick = tolerance, None
        for lo, hi in zip(stops, stops[1:]):
            for i in range(lo + 1, hi):
                f = (xs[i] - xs[lo]) / (xs[hi] - xs[lo])
                err = max(abs(v - (x + (y - x) * f)) for v, x, y in zip(rows[i], rows[lo], rows[hi]))
                err *= weights[i] if weights else 1.0
                if err > worst:
                    worst, pick = err, i
        if pick is None:
            break
        stops = sorted(stops + [pick])
    return stops


def _pick_directions(points, ball, centre, tolerance):
    """Azimuths (0 = forward, clockwise) at which the reach has to be stored.

    Between two of them the blend is exact as long as the same corner touches the floor."""
    grid = [i * _DIRECTION_STEP for i in range(int(360 / _DIRECTION_STEP))]
    count = len(grid)
    tilts = (3.0, 6.0, 12.0, 20.0, 30.0, 45.0, 65.0)
    importance = (1.0, 1.0, 1.0, 1.0, 0.5, 0.5, 0.5)
    bent = [_ball_bent(points, ball, deg) for deg in (0.0, 15.0, 35.0)]
    rows = []
    for az in grid:
        row = []
        for i, b in enumerate(bent):
            row += _sole_reach(b, centre, az, tilts)
        rows.append(row)
    stops = [grid.index(a) for a in (0.0, 90.0, 180.0, 270.0)]
    while len(stops) < _DIRECTION_STOPS:
        worst, pick = tolerance, None
        for lo, hi in zip(stops, stops[1:] + [stops[0] + count]):
            whole = math.sin(math.radians((hi - lo) * _DIRECTION_STEP))
            for i in range(lo + 1, hi):
                u = math.sin(math.radians((hi - i) * _DIRECTION_STEP)) / whole
                v = math.sin(math.radians((i - lo) * _DIRECTION_STEP)) / whole
                err = max(abs(m - (a * u + b * v)) * importance[j % len(tilts)]
                          for j, (m, a, b) in enumerate(zip(rows[i], rows[lo], rows[hi % count])))
                if err > worst:
                    worst, pick = err, i
        if pick is None:
            break
        stops = sorted(stops + [pick])
    return [grid[i] for i in stops]


def _to_local(foot_ctrl, point):
    p = om.MPoint(*point) * om.MMatrix(cmds.getAttr(foot_ctrl + ".worldInverseMatrix[0]"))
    return (p.x, p.y, p.z)


def _store_toe_profile(foot_ctrl, contact, p_ball):
    """Keep the few vertices that can ever touch the floor."""
    if not contact.get("from_mesh") or len(contact.get("foot_pts") or []) < 6:
        return False
    pts = [_to_local(foot_ctrl, p[:3]) + (p[3],) for p in contact["foot_pts"]]
    ball = _to_local(foot_ctrl, p_ball)
    fwd = contact["fwd"]
    turn = math.atan2(fwd[0], fwd[2])
    c, s = math.cos(turn), math.sin(turn)
    flat = [(p[0] * c - p[2] * s, p[1], p[0] * s + p[2] * c, p[3]) for p in pts]  # z = forward
    ball = (ball[0] * c - ball[2] * s, ball[1], ball[0] * s + ball[2] * c)
    keep = set()
    r = 0.12 * float(contact["foot_len"])  # the ball guide may be moved later
    coarse, between = (0.0, 8.0, 15.0, 25.0, 35.0, 50.0, 70.0, 90.0), (0.25, 0.5, 1.0, 2.0, 4.0, 11.0, 20.0, 30.0, 42.0, 60.0, 80.0)
    moved = [(oz, oy, 90, (15.0, 35.0, 70.0)) for oz, oy in ((r, 0.0), (-r, 0.0), (0.0, r), (0.0, -r))]
    for oz, oy, step, bends in [(0.0, 0.0, 15, coarse), (0.0, 0.0, 45, between)] + moved:
        for deg in bends:
            bent = _ball_bent(flat, (ball[0], ball[1] + oy, ball[2] + oz), deg)
            for az in range(0, 360, step):
                sa, ca = math.sin(math.radians(az)), math.cos(math.radians(az))
                keep.update(p[2] for p in _lowest_hull([(x * sa + z * ca, y, i) for i, (x, y, z) in enumerate(bent)]))
    p = world_pos(foot_ctrl)
    ground = _to_local(foot_ctrl, (p[0], contact["ground_y"], p[2]))[1]
    _add_meta_attr(foot_ctrl, TOE_PROFILE_META, "|".join([
        "v4", "{:.5f}".format(ground), ";".join("{:.4f},{:.4f},{:.4f},{:.3f}".format(*pts[i]) for i in sorted(keep))]))
    return True


def set_contact_ground(foot_ctrl, world_y):
    """Move the stored floor height (a foot guide was placed on another height)."""
    parts = _get_meta_attr(foot_ctrl, TOE_PROFILE_META).split("|")
    index = {"v4": 1, "v2": 2}.get(parts[0], 1)
    if len(parts) > index:
        p = world_pos(foot_ctrl)
        parts[index] = "{:.5f}".format(_to_local(foot_ctrl, (p[0], world_y, p[2]))[1])
        _add_meta_attr(foot_ctrl, TOE_PROFILE_META, "|".join(parts))


def _read_toe_profile(foot_ctrl, ball, half_width):
    """(ground, [(x, y, z, ankle weight)]) in the foot control's space, or None.

    `ball` and `half_width` complete the side-view-only profiles of older v0.0.2 rigs."""
    parts = _get_meta_attr(foot_ctrl, TOE_PROFILE_META).split("|")

    def points(text):
        return [tuple(float(v) for v in p.split(",")) for p in text.split(";") if p]

    if parts[0] == "v4" and len(parts) == 3:
        return float(parts[1]), points(parts[2])
    if len(parts) != 4:
        return None
    if parts[0] == "v2":
        yaw, ground, side = math.radians(float(parts[1])), float(parts[2]), points(parts[3])
    else:
        yaw, ground, side = math.radians(float(parts[0])), float(parts[1]), points(parts[2] + ";" + parts[3])
    s, c = math.sin(yaw), math.cos(yaw)
    ball_z, ball_x = ball[0] * s + ball[2] * c, ball[0] * c - ball[2] * s
    out = []
    for p in side:
        weight = p[2] if len(p) > 2 else (0.0 if p[0] >= ball_z else 1.0)
        for x in (ball_x - half_width, ball_x + half_width):
            out.append((x * c + p[0] * s, p[1], p[0] * c - x * s, weight))
    return ground, out


def _roll_sources(foot_ctrl, pivs):
    """{pivot: plug} driving each pivot's rotation, without the reach limit."""
    stored = dict(p.split("=", 1) for p in _get_meta_attr(foot_ctrl, ROLL_SOURCES_META).split(";") if "=" in p)
    stored = {k: resolve_name(plug, foot_ctrl) for k, plug in stored.items()}
    legacy = _get_meta_attr(foot_ctrl, "rtToeRollSource")
    if legacy:
        stored.setdefault("ToeTip", legacy)
    out = {}
    for key, piv in pivs.items():
        src = stored.get(key, "")
        if not (src and cmds.objExists(src)):
            found = cmds.listConnections(piv + ".rotate" + _PIVOT_AXIS[key], source=True, destination=False,
                                         plugs=True, skipConversionNodes=True) or []
            src = found[0] if found else ""
        if src:
            out[key] = src
    return out


def rest_matrix(node, ancestor, moving):
    """Matrix of `node` in the space of `ancestor` with every roll and bank at zero."""
    m = om.MMatrix()
    node = cmds.ls(node, long=True)[0]
    while node and node != ancestor:
        if node not in moving:
            m = m * om.MMatrix(cmds.getAttr(node + ".matrix"))
        node = parent_of(node)
    return m


def contact_group(foot_ctrl, create=False):
    """The group between BankOut and Ball / ToeWiggle that keeps the sole on the floor."""
    ctrls = {_get_meta_attr(c, "rtFootPivot"): cmds.ls(c, long=True)[0] for c in foot_pivot_controls(foot_ctrl)}
    bank = ctrls.get("BankOut")
    if not bank:
        return None
    children = cmds.listRelatives(bank, children=True, type="transform", fullPath=True) or []
    for n in children:
        if cmds.attributeQuery(CONTACT_GROUP_META, node=n, exists=True):
            return n
    if not create:
        return None
    grp = cmds.group(empty=True, name=unique_name(short_name(bank).replace("_BankOut_ctrl", "") + "_contact"), parent=bank)
    grp = cmds.ls(grp, long=True)[0]
    _add_meta_attr(grp, CONTACT_GROUP_META, "1")
    for n in children:
        cmds.parent(n, grp, relative=True)
    return grp


def refresh_toe_contact(foot_ctrl):
    """(Re)build the ground-contact and leg-reach nodes, e.g. after the pivots were moved.

    Returns False when the foot has no measured profile (unskinned foot or an older rig).
    """
    foot_ctrl = cmds.ls(foot_ctrl, long=True)[0]
    ctrls = {_get_meta_attr(c, "rtFootPivot"): cmds.ls(c, long=True)[0] for c in foot_pivot_controls(foot_ctrl)}
    if any(k not in ctrls for k in _PIVOT_AXIS):
        return False
    if not _get_meta_attr(foot_ctrl, TOE_PROFILE_META):
        return False
    group = contact_group(foot_ctrl, create=True)
    ctrls = {_get_meta_attr(c, "rtFootPivot"): cmds.ls(c, long=True)[0] for c in foot_pivot_controls(foot_ctrl)}
    pivs = {k: parent_of(ctrls[k]) for k in _PIVOT_AXIS}
    moving = set(ctrls.values()) | {parent_of(c) for c in ctrls.values()} | {group}
    space = rest_matrix(ctrls["BankOut"], foot_ctrl, moving)

    def in_foot(node):  # position inside the foot: x across, y up, z forward
        p = om.MPoint(0, 0, 0) * rest_matrix(node, foot_ctrl, moving) * space.inverse()
        return (p.x, p.y, p.z)

    at = {k: in_foot(ctrls[k]) for k in _PIVOT_AXIS}
    ball_foot = om.MPoint(0, 0, 0) * rest_matrix(ctrls["Ball"], foot_ctrl, moving)
    stored = _read_toe_profile(foot_ctrl, (ball_foot.x, ball_foot.y, ball_foot.z),
                               abs(at["BankOut"][0] - at["BankIn"][0]) * 0.5)
    raw = _roll_sources(foot_ctrl, pivs)
    if not stored or "ToeTip" not in raw:
        return False
    # Restore the direct connections first: deleting nodes must never take the roll graph along.
    for key, src in raw.items():
        dst = pivs[key] + ".rotate" + _PIVOT_AXIS[key]
        if not cmds.isConnected(src, dst, ignoreUnitConversion=True):
            cmds.connectAttr(src, dst, force=True)
    old = [n for n in _get_meta_attr(foot_ctrl, TOE_CONTACT_META).split(",") if n and cmds.objExists(n)]
    if old:
        cmds.delete(old)
    for piv in pivs.values():
        cmds.setAttr(piv + ".translateY", 0.0)  # moved by older v0.0.2 rigs
    if not cmds.attributeQuery("ToeGroundContact", node=foot_ctrl, exists=True):
        cmds.addAttr(foot_ctrl, longName="ToeGroundContact", attributeType="double",
                     defaultValue=1.0, minValue=0.0, maxValue=1.0, keyable=True)

    ground, points = stored
    to_space = space.inverse()
    points = [tuple(om.MPoint(*p[:3]) * to_space)[:3] + (p[3],) for p in points]
    floor = (om.MPoint(0.0, ground, 0.0) * to_space).y
    low = min(p[1] for p in points)
    centre = tuple((min(p[i] for p in points) + max(p[i] for p in points)) * 0.5 if i != 1 else low for i in range(3))
    size = max(p[2] for p in points) - min(p[2] for p in points)
    ball = at["Ball"]
    # The neutral pose stays as modelled; the foot's own gap to the floor fades out with the roll.
    gap = low - floor

    def gap_left(tilt):
        return gap * max(math.cos(math.radians(min(tilt, 90.0))), 0.0)

    def lowest_shift(key, sign, bends=(0.0,)):
        """Deepest contact correction while this pivot turns alone."""
        across, axis = (2, -1.0) if _PIVOT_AXIS[key] == "X" else (0, 1.0)
        shifts = [0.0]
        for deg in bends:
            bent = _ball_bent(points, ball, deg)
            for tilt in range(0, 95, 5):
                a = math.radians(tilt * sign)
                y = min(at[key][1] + (p[1] - at[key][1]) * math.cos(a)
                        + (p[across] - at[key][across]) * math.sin(a) * axis for p in bent)
                shifts.append(floor + gap_left(tilt + deg) - y)
        return min(shifts)

    def shift_when_pitched(sign, pitch):
        """Deepest correction while banking to one side with the foot already pitched."""
        a, key = math.radians(pitch), "ToeTip" if pitch > 0 else "Heel"
        s, c = math.sin(a), math.cos(a)
        shifts = []
        for tilt in range(0, 95, 5):
            t = math.radians(tilt * sign)
            pivot = at["BankOut" if sign == -outward else "BankIn"]
            y = min(at[key][1] + (pivot[1] + (p[1] - pivot[1]) * math.cos(t) + (p[0] - pivot[0]) * math.sin(t) - at[key][1]) * c
                    - (p[2] - at[key][2]) * s for p in points)
            shifts.append(floor + gap_left(max(tilt, abs(pitch))) - y)
        return min(shifts + [0.0])

    outward = 1.0 if _foot_shape_info(foot_ctrl, list(ctrls.values()))[3] >= 0 else -1.0
    net = _FootNet(short_name(ctrls["ToeTip"]).replace("_ToeTip_ctrl", ""))
    reach = None
    if _get_meta_attr(foot_ctrl, ROLL_LIMIT_META):
        reach = _ReachLimit(foot_ctrl, net, lambda n: rest_matrix(n, foot_ctrl, moving), pivs["Ball"])
    off = _get_meta_attr(foot_ctrl, ROLL_LIMIT_OFF_META).split(",")

    def limit(key, direction, lowest, ball_angle=None):
        """Limit what drives a pivot to what the leg can reach."""
        plug = raw.get(key)
        if plug and reach and reach.ok and key not in off and "1" not in off:
            space_node = parent_of(pivs["ToeTip" if key == "Ball" else key])
            plug = reach.limit(key, space_node, pivs[key], direction, plug, ctrls[key] + ".rotate" + _PIVOT_AXIS[key],
                               lowest, ball_angle)
            cmds.connectAttr(plug, pivs[key] + ".rotate" + _PIVOT_AXIS[key], force=True)
        return plug

    ball_plug = limit("Ball", 1.0, lowest_shift("ToeTip", 1.0, (0.0, 35.0, 70.0)))
    ball_angle = net.total(([ball_plug] if ball_plug else []) + [ctrls["Ball"] + ".rotateX"], "contactBallAngle")
    heel_plug = limit("Heel", -1.0, lowest_shift("Heel", -1.0))
    toe_plug = limit("ToeTip", 1.0, lowest_shift("ToeTip", 1.0, (0.0, 15.0, 35.0)), ball_angle)
    if reach and reach.ok:
        pitch = net.total([p for p in (heel_plug, toe_plug) if p] + [ctrls["Heel"] + ".rotateX", ctrls["ToeTip"] + ".rotateX"],
                          "limitPitch")
        for key, sign in (("BankOut", -outward), ("BankIn", outward)):
            shifts = [(p, shift_when_pitched(sign, p)) for p in range(-90, 125, 5)]
            typical = -shift_when_pitched(sign, -20.0)
            limit(key, sign, [net.curve(pitch, [(p, v * math.cos(math.radians(p)) * -1.0) for p, v in shifts], "limitShiftUp"),
                              net.curve(pitch, [(p, v * math.sin(math.radians(p))) for p, v in shifts], "limitShiftAlong"),
                              typical])

    # Direction the foot is tipped to: the control's up axis seen from inside the foot.
    chain, node = net.node("multMatrix", "contactChain"), ctrls["BankOut"]
    parts, still = [], om.MMatrix()
    while node != foot_ctrl:
        if node in moving:
            if still != om.MMatrix():
                parts.append(still)
                still = om.MMatrix()
            parts.append(node + ".matrix")
        else:
            still = still * om.MMatrix(cmds.getAttr(node + ".matrix"))
        node = parent_of(node)
    for i, part in enumerate(parts + [still]):
        if isinstance(part, om.MMatrix):
            cmds.setAttr(chain + ".matrixIn[%d]" % i, *list(part), type="matrix")
        else:
            cmds.connectAttr(part, chain + ".matrixIn[%d]" % i)
    height = net.node("pointMatrixMult", "contactCentre")
    cmds.setAttr(height + ".inPoint", *centre, type="double3")
    cmds.connectAttr(chain + ".matrixSum", height + ".inMatrix")
    # The y component of each of the foot's axes; the tiny tilt keeps the azimuth defined at rest.
    up = {}
    for axis, vector in (("X", (1.0, 0.0, 0.0)), ("Y", (0.0, 1.0, 0.0)), ("Z", (0.0, -1.0e-7, 1.0))):
        n = net.node("pointMatrixMult", "contactUp" + axis)
        cmds.setAttr(n + ".vectorMultiply", True)
        cmds.setAttr(n + ".inPoint", *vector, type="double3")
        cmds.connectAttr(chain + ".matrixSum", n + ".inMatrix")
        up[axis] = n + ".outputY"
    tilted = net.node("angleBetween", "contactTilt")
    cmds.setAttr(tilted + ".vector1", 0.0, 1.0, 0.0, type="double3")
    for axis in "XYZ":
        cmds.connectAttr(up[axis], tilted + ".vector2" + axis)
    tilt = tilted + ".angle"
    wrap = math.radians(_AZIMUTH_WRAP)
    turn = net.node("angleBetween", "contactAzimuth")
    cmds.setAttr(turn + ".vector1", 0.0, -math.cos(wrap), -math.sin(wrap), type="double3")
    cmds.setAttr(turn + ".vector2X", 0.0)
    cmds.connectAttr(up["Z"], turn + ".vector2Y")
    cmds.connectAttr(up["X"], turn + ".vector2Z")
    azimuth = turn + ".eulerX"  # minus _AZIMUTH_WRAP

    tolerance = size * 1.5e-3
    directions = _pick_directions(points, ball, centre, tolerance)
    bent = [_ball_bent(points, ball, deg) for deg in _BALL_ANGLES]
    last, forced = len(_BALL_ANGLES) - 1, _BALL_ANGLES.index(35.0)
    ahead = [_sole_reach(b, centre, 0.0, _TILTS) for b in bent]
    ahead_stops = _pick_stops(_BALL_ANGLES, ahead, [0, last], 24, size * 1.0e-4)
    side = [a for a in directions if a and not 125.0 < a < 235.0]
    rows = [[v for a in side for v in _sole_reach(b, centre, a, (0.0, 3.0, 8.0, 15.0, 30.0))] for b in bent]
    side_stops = _pick_stops(_BALL_ANGLES, rows, [0, forced, last], _SIDE_BALL_STOPS, tolerance,
                             [1.0 if a <= 45.0 else 0.3 for a in _BALL_ANGLES])
    behind = [_sole_reach(b, centre, 180.0, _TILTS) for b in bent]
    behind_stops = _pick_stops(_BALL_ANGLES, behind, [0, last], 24, size * 5.0e-4,
                               [1.0 if a <= 62.5 else 0.3 for a in _BALL_ANGLES])
    rear = [a for a in directions if a != 180.0 and 125.0 < a < 235.0]
    rows = [[v for a in rear for v in _sole_reach(b, centre, a, (0.0, 3.0, 8.0, 15.0, 30.0, 45.0))] for b in bent]
    rear_stops = _pick_stops(_BALL_ANGLES, rows, [0, forced, last], _REAR_BALL_STOPS, tolerance,
                             [1.0 if a <= 45.0 else 0.3 for a in _BALL_ANGLES]) if rear else [0]
    ball_weights = {}

    def ball_weight(stops, k):
        key = (_BALL_ANGLES[stops[k]],) + tuple(_BALL_ANGLES[stops[j]] for j in (k - 1, k + 1) if 0 <= j < len(stops))
        if key not in ball_weights:
            tent = [(_BALL_ANGLES[stops[j]], 1.0 if j == k else 0.0) for j in (k - 1, k, k + 1) if 0 <= j < len(stops)]
            ball_weights[key] = net.curve(ball_angle, tent, "contactBall")
        return ball_weights[key]

    total = [(height + ".outputY", -1.0), ((om.MPoint(0.0, floor, 0.0) * space).y, 1.0)]
    for i, az in enumerate(directions):
        stops = (ahead_stops if az == 0.0 else behind_stops if az == 180.0
                 else rear_stops if 125.0 < az < 235.0 else side_stops)
        tilts = _TILTS if az % 90.0 == 0.0 else _TILTS_COARSE
        items = []
        for k, q in enumerate(stops):
            values = ahead[q] if az == 0.0 else behind[q] if az == 180.0 else _sole_reach(bent[q], centre, az, tilts)
            keys = [(t, v + gap_left(t + _BALL_ANGLES[q])) for t, v in zip(tilts, values)]
            items.append((net.curve(tilt, keys, "contactReach"), ball_weight(stops, k) if len(stops) > 1 else 1.0))
        before, after = directions[i - 1] - (360.0 if i == 0 else 0.0), (directions + [360.0])[i + 1]
        share = []
        for lo, hi, end in ((before, az, before), (az, after, after)):
            whole, count = math.sin(math.radians(hi - lo)), int(math.ceil((hi - lo) / 2.5))
            for j in range(count + 1):
                x = lo + (hi - lo) * j / float(count)
                share.append((x, math.sin(math.radians(abs(end - x))) / whole))
        # the curve's input runs from -180 to 180
        shifted = {}
        for x, v in share:
            for around in (-360.0, 0.0, 360.0):
                shifted[round(x - _AZIMUTH_WRAP + around, 6)] = v
        keys = sorted(shifted.items())
        inside = [(x, v) for x, v in keys if -180.0 < x < 180.0]
        edge = 0.0
        for (x0, v0), (x1, v1) in zip(keys, keys[1:]):
            if x0 <= 180.0 <= x1 and x1 - x0 <= 2.6:
                edge = v0 + (v1 - v0) * (180.0 - x0) / (x1 - x0)
        inside = [(-180.0, edge)] + inside + [(180.0, edge)]
        total.append((items[0][0] if len(items) == 1 else net.blend(items, "contactDirection"),
                      net.curve(azimuth, inside, "contactShare")))
    lift = net.math(1, net.blend(total, "contactSum"), foot_ctrl + ".ToeGroundContact", "contactAmount")
    for axis in "XYZ":  # straight up, seen from below the pivots
        cmds.connectAttr(net.math(1, lift, up[axis], "contactLift" + axis), group + ".translate" + axis, force=True)
    _add_meta_attr(foot_ctrl, ROLL_SOURCES_META, ";".join("{}={}".format(k, v) for k, v in sorted(raw.items())))
    _add_meta_attr(foot_ctrl, TOE_CONTACT_META, ",".join(net.nodes))
    return True


class _FootNet(object):
    """Creates and remembers the small utility nodes of one foot."""

    def __init__(self, prefix):
        self.prefix, self.nodes, self.numbers = prefix, [], {}

    def node(self, kind, label):
        n = cmds.createNode(node_kind(kind), name=unique_name(self.prefix + "_" + label), skipSelect=True)
        self.nodes.append(n)
        return n

    def curve(self, source, keys, label):
        n = self.node("animCurveUU", label)
        for x, y in keys:
            cmds.setKeyframe(n, float=x, value=y, inTangentType="linear", outTangentType="linear")
        # An angle needs a conversion. Maya would add one for each of the 200 curves that read the same angle.
        cmds.connectAttr(self.numbers.get(source, source), n + ".input", force=True)
        if source not in self.numbers:
            self.numbers[source] = cmds.connectionInfo(n + ".input", sourceFromDestination=True)
        return n + ".output"

    def total(self, items, label):
        """Sum of plugs and numbers."""
        n = self.node("plusMinusAverage", label)
        for i, v in enumerate(items):
            dst = n + ".input1D[%d]" % i
            if isinstance(v, (int, float)):
                cmds.setAttr(dst, v)
            else:
                cmds.connectAttr(v, dst, force=True)
        return n + ".output1D"

    def blend(self, items, label):
        """Sum of value * weight; both may be plugs or numbers."""
        n = self.node("blendWeighted", label)
        for i, pair in enumerate(items):
            for dst, v in zip((n + ".input[%d]" % i, n + ".weight[%d]" % i), pair):
                if isinstance(v, (int, float)):
                    cmds.setAttr(dst, v)
                else:
                    cmds.connectAttr(v, dst, force=True)
        return n + ".output"

    def math(self, op, x, y, label):
        """op: 1 multiply, 2 divide, 3 power"""
        n = self.node("multiplyDivide", label)
        cmds.setAttr(n + ".operation", op)
        for dst, v in ((n + ".input1X", x), (n + ".input2X", y)):
            if isinstance(v, (int, float)):
                cmds.setAttr(dst, v)
            else:
                cmds.connectAttr(v, dst, force=True)
        return n + ".outputX"

    def clamp(self, plug, lo, hi, label):
        n = self.node("clamp", label)
        cmds.setAttr(n + ".minR", lo)
        cmds.setAttr(n + ".maxR", hi)
        cmds.connectAttr(plug, n + ".inputR")
        return n + ".outputR"


def _store_roll_limit(foot_ctrl, ik_ankle, ankle_target):
    """Remember the leg so a roll can stop where it is fully stretched (see _ReachLimit)."""
    knee = parent_of(ik_ankle)
    hip = parent_of(knee) if knee and cmds.nodeType(knee) == "joint" else None
    if not hip or cmds.nodeType(hip) != "joint" or not parent_of(hip):
        return
    # The IK joint itself is moved by the solver; a static transform avoids a cycle.
    ref = cmds.group(empty=True, name=unique_name(short_name(foot_ctrl) + "_rollLimitHip"))
    ref = cmds.parent(ref, parent_of(hip))[0]
    cmds.xform(ref, ws=True, t=world_pos(hip))
    length = dist(world_pos(hip), world_pos(knee)) + dist(world_pos(knee), world_pos(ik_ankle))
    length /= max(vlen(world_matrix(ref)[0][:3]), 1.0e-6)  # the rig may be scaled later
    _add_meta_attr(foot_ctrl, ROLL_LIMIT_META, "{}|{}|{:.6f}".format(short_name(ref), short_name(ankle_target), length))


class _ReachLimit(object):
    """Stops a foot roll where the leg is straight.

    Tipping the foot far over carries the ankle further from the hip than the leg is long.
    The IK then drags the whole foot off the floor. The ankle moves on a circle around the
    pivot, so the last reachable angle has a closed form (law of cosines). It follows the hip:
    lower the pelvis and the full roll is available again. A lifted foot is never limited.
    """

    def __init__(self, foot_ctrl, net, rest, ball_piv):
        """`rest(node)` -> its matrix below the foot control with every roll at zero"""
        self.rest, self.ball = rest, ball_piv
        ref, target, length = _get_meta_attr(foot_ctrl, ROLL_LIMIT_META).split("|")
        ref, target = resolve_name(ref, foot_ctrl), resolve_name(target, foot_ctrl)
        self.ok = cmds.objExists(ref) and cmds.objExists(target)
        self.net, self.target = net, target
        if not self.ok:
            return
        self.leg = float(length) * vlen(world_matrix(ref)[0][:3]) * (1.0 - 2.0e-4)
        if not cmds.attributeQuery("RollReachLimit", node=foot_ctrl, exists=True):
            cmds.addAttr(foot_ctrl, longName="RollReachLimit", attributeType="double",
                         defaultValue=1.0, minValue=0.0, maxValue=1.0, keyable=True)
        world = net.node("pointMatrixMult", "limitHipWorld")
        cmds.connectAttr(ref + ".worldMatrix[0]", world + ".inMatrix")
        self.hip = world + ".output"
        # off for a lifted foot, and with IK auto stretch (the leg reaches by itself)
        fade = max((om.MPoint(0, 0, 0) * rest(target)).y, 1.0e-3)
        grounded = net.curve(foot_ctrl + ".translateY", [(0.0, 1.0), (fade, 0.0)], "limitGrounded")
        stretch = net.node("multDoubleLinear", "limitStretch")
        cmds.connectAttr(foot_ctrl + ".RollReachLimit", stretch + ".input1")
        cmds.setAttr(stretch + ".input2", 1.0)
        _add_meta_attr(foot_ctrl, ROLL_LIMIT_NODE_META, stretch)
        link_roll_limit_stretch(foot_ctrl, nodes_out=net.node)
        self.amount = net.math(1, grounded, stretch + ".output", "limitAmount")

    def limit(self, key, space, piv, direction, raw, own_rotation, lowest, ball_angle=None):
        """-> plug: `raw`, cut so that raw + own_rotation stays reachable in `direction`.

        `lowest`: how far the contact correction moves the foot down. For a pivot whose space is
        already pitched: [plug up, plug along the axis (both negated), typical distance].
        `space` is a transform upstream of the pivot whose axes match the pivot's. With
        `ball_angle` the ankle also orbits the ball before this pivot is applied."""
        net, name = self.net, "limit" + key
        inv = om.MMatrix(cmds.getAttr(space + ".worldInverseMatrix[0]"))
        rest_inv = self.rest(space).inverse()

        def local(n):
            p = om.MPoint(0, 0, 0) * self.rest(n) * rest_inv
            return (p.x, p.y, p.z)

        centre, ankle = local(piv), local(self.target)
        leg = self.leg * (om.MVector(1.0, 0.0, 0.0) * inv).length()
        hip = net.node("pointMatrixMult", name + "Hip")
        cmds.connectAttr(self.hip, hip + ".inPoint")
        cmds.connectAttr(space + ".worldInverseMatrix[0]", hip + ".inMatrix")
        # Side view of the turn: u = up, v = where a growing angle carries it, w = along the axis
        if _PIVOT_AXIS[key] == "X":
            flip, vi, wi = direction, 2, 0
        else:
            flip, vi, wi = -direction, 0, 2
        out = (".outputX", ".outputY", ".outputZ")
        moved = isinstance(lowest, list)
        hu = net.total([hip + out[1]] + ([-centre[1], lowest[0]] if moved else [-centre[1] - lowest]), name + "U")
        hv = net.total([hip + out[vi], -centre[vi]], name + "V")
        if flip < 0:
            hv = net.math(1, hv, -1.0, name + "Vflip")
        hw = net.total([hip + out[wi], -ankle[wi]] + (lowest[1:2] if moved else []), name + "W")
        hip_sq = net.total([net.math(3, hu, 2.0, name + "UU"), net.math(3, hv, 2.0, name + "VV")], name + "HipSq")
        hip_len = net.math(3, hip_sq, 0.5, name + "HipLen")

        def polar(point):
            u, v = point[1] - centre[1], (point[vi] - centre[vi]) * flip
            return max(math.hypot(u, v), 1.0e-4), math.degrees(math.atan2(v, u))

        radius, angle = polar(ankle)
        if ball_angle:
            ball = local(self.ball)
            rad, ang, last = [], [], None
            for i in range(37):
                a = math.radians(i * 2.5)
                dy, dz = ankle[1] - ball[1], ankle[2] - ball[2]
                r, v = polar((ankle[0], ball[1] + dy * math.cos(a) - dz * math.sin(a),
                              ball[2] + dy * math.sin(a) + dz * math.cos(a)))
                if last is not None:
                    v += 360.0 * round((last - v) / 360.0)
                last = v
                rad.append((i * 2.5, r))
                ang.append((i * 2.5, -v))
            ankle_len = net.curve(ball_angle, rad, name + "AnkleLen")
            ankle_ang = net.curve(ball_angle, ang, name + "AnkleAngle")
            ankle_sq = net.math(3, ankle_len, 2.0, name + "AnkleSq")
        else:
            ankle_len, ankle_ang, ankle_sq = radius, -angle, radius * radius
        spare = radius / max(lowest[2], 1.0e-3) if moved else 0.0
        top = net.total([hip_sq, ankle_sq, net.math(3, hw, 2.0, name + "WW"), -leg * leg], name + "Top")
        bottom = net.math(1, net.math(1, hip_len, ankle_len, name + "LenMul"), 2.0, name + "Bottom")
        ratio = net.math(2, top, bottom, name + "CosRaw")
        cosine = net.clamp(ratio, -1.0, 1.0, name + "Cos")
        sin_sq = net.total([net.math(1, net.math(3, cosine, 2.0, name + "CosSq"), -1.0, name + "CosNeg"), 1.0], name + "SinSq")
        sine = net.math(3, net.clamp(sin_sq, 0.0, 1.0, name + "SinSafe"), 0.5, name + "Sin")
        acos = net.node("angleBetween", name + "Acos")
        cmds.setAttr(acos + ".vector1", 1.0, 0.0, 0.0, type="double3")
        cmds.setAttr(acos + ".vector2", 1.0, 0.0, 0.0, type="double3")
        cmds.connectAttr(cosine, acos + ".vector2X")
        cmds.connectAttr(sine, acos + ".vector2Y")
        hip_ang = net.node("angleBetween", name + "HipAngle")
        cmds.setAttr(hip_ang + ".vector1", 0.0, 1.0, 0.0, type="double3")
        cmds.setAttr(hip_ang + ".vector2", 0.0, 1.0, 0.0, type="double3")
        cmds.connectAttr(hu, hip_ang + ".vector2Y")
        cmds.connectAttr(hv, hip_ang + ".vector2Z")
        last_angle = net.clamp(net.total([hip_ang + ".eulerX", ankle_ang, acos + ".angle"], name + "Angle"),
                               0.0, 360.0, name + "Safe")
        if moved:
            # Banking lowers the foot more the further it tips. Where the deepest correction is out
            # of reach only a small bank is left, and none where the leg is straight already.
            room = net.clamp(net.total([1.0 + spare, net.math(1, ratio, -spare, name + "RoomScale")], name + "Room"),
                             0.0, 1.0, name + "RoomSafe")
            last_angle = net.math(1, last_angle, room, name + "Reachable")
        wanted = net.total([raw, own_rotation], name + "Wanted")
        if direction < 0:
            wanted = net.math(1, wanted, -1.0, name + "WantedFlip")
        over = net.total([wanted, net.math(1, last_angle, -1.0, name + "Neg")], name + "Over")
        cut = net.math(1, net.clamp(over, 0.0, 360.0, name + "Cut"), self.amount, name + "CutAmount")
        return net.total([raw, net.math(1, cut, -direction, name + "CutSigned")], name + "Result")


def link_roll_limit_stretch(foot_ctrl, nodes_out=None):
    """AutoStretch = 1 lets the leg reach, so it replaces the roll limit. Call after the
    Squash & Stretch attributes were added or removed. Returns a created node or None."""
    stretch = _get_meta_attr(foot_ctrl, ROLL_LIMIT_NODE_META)
    if not stretch or not cmds.objExists(stretch):
        return None
    if not cmds.attributeQuery("AutoStretch", node=foot_ctrl, exists=True):
        for src in cmds.listConnections(stretch + ".input2", s=True, d=False, plugs=True) or []:
            cmds.disconnectAttr(src, stretch + ".input2")
            if cmds.objExists(src.split(".")[0]) and cmds.nodeType(src) == "reverse":
                cmds.delete(src.split(".")[0])
        cmds.setAttr(stretch + ".input2", 1.0)
        return None
    rev = nodes_out("reverse", "limitNoStretch") if nodes_out else cmds.createNode(
        "reverse", name=unique_name(short_name(foot_ctrl) + "_limitNoStretch"), skipSelect=True)
    cmds.connectAttr(foot_ctrl + ".AutoStretch", rev + ".inputX", force=True)
    cmds.connectAttr(rev + ".outputX", stretch + ".input2", force=True)
    return rev


_LOCK_DEPENDS = {"Heel": ("Heel",), "ToeTip": ("Heel", "Ball", "ToeTip"), "Ball": tuple(_PIVOT_AXIS)}


def disable_roll_limit(foot_ctrl, lock):
    """A contact lock derives the control's position from the rolls up to that pivot, and the
    limit derives those rolls from the position: only one of them can be active.
    Returns the roll attributes that were changed to keep the pose."""
    if not _get_meta_attr(foot_ctrl, ROLL_LIMIT_NODE_META):
        return []
    off = [k for k in _get_meta_attr(foot_ctrl, ROLL_LIMIT_OFF_META).split(",") if k]
    ctrls = {_get_meta_attr(c, "rtFootPivot"): cmds.ls(c, long=True)[0] for c in foot_pivot_controls(foot_ctrl)}
    pivs = {k: parent_of(ctrls[k]) for k in _PIVOT_AXIS if k in ctrls}
    raw = _roll_sources(foot_ctrl, pivs)
    held = {}
    for key in _LOCK_DEPENDS[lock]:
        if key in off or key not in raw:
            continue
        off.append(key)
        limited = cmds.listConnections(pivs[key] + ".rotate" + _PIVOT_AXIS[key], s=True, d=False, plugs=True,
                                       skipConversionNodes=True)
        if limited and limited[0] != raw[key]:
            held[key] = (cmds.getAttr(limited[0]), limited[0])
    for key, (_value, plug) in held.items():
        for other in cmds.listConnections(plug, s=False, d=True, plugs=True, skipConversionNodes=True) or []:
            cmds.connectAttr(raw[key], other, force=True)
    _add_meta_attr(foot_ctrl, ROLL_LIMIT_OFF_META, ",".join(off))

    # Keep the pose: what was held back comes off the attribute that asked for it.
    changed = []
    for key, (value, _plug) in held.items():
        cut = cmds.getAttr(raw[key]) - value
        if abs(cut) < 1.0e-4:
            continue
        own = {"Heel": "HeelRoll", "ToeTip": "ToeRoll", "Ball": "BallRoll"}.get(key)
        if own is None:
            tries = [("FootBank", math.copysign(cut, cmds.getAttr(foot_ctrl + ".FootBank")))]
        elif abs(cmds.getAttr(foot_ctrl + "." + own)) >= abs(cut):
            tries = [(own, cut)]
        else:
            tries = [("FootRoll", cut), (own, cut)]
        others = {k: cmds.getAttr(raw[k]) for k in held if k != key}
        for attr, amount in tries:
            plug = foot_ctrl + "." + attr
            if not cmds.getAttr(plug, settable=True):
                continue
            before = cmds.getAttr(plug)
            cmds.setAttr(plug, before - amount)
            same = all(abs(cmds.getAttr(raw[k]) - v) < 0.01 for k, v in others.items())
            if abs(cmds.getAttr(raw[key]) - value) < 0.01 and (same or attr == tries[-1][0]):
                changed.append(attr)
                break
            cmds.setAttr(plug, before)
    return changed


def restore_roll_limit(foot_ctrl):
    """Bring the reach limit back once no contact lock needs it any more."""
    if _get_meta_attr(foot_ctrl, ROLL_LIMIT_OFF_META):
        _add_meta_attr(foot_ctrl, ROLL_LIMIT_OFF_META, "")
        refresh_toe_contact(foot_ctrl)


def _estimate_toe_tip(p_ankle, p_ball, foot_len, ball_joint=""):
    """Toe-tip position: the ball joint's own forward child when there is one, else the
    ball pushed forward along the (ground-projected) ankle -> ball direction."""
    fwd = [p_ball[0] - p_ankle[0], 0.0, p_ball[2] - p_ankle[2]]
    fwd = norm(fwd) if vlen(fwd) > 1e-4 else [0.0, 0.0, 1.0]
    if ball_joint and cmds.objExists(ball_joint):
        best = None
        for k in cmds.listRelatives(ball_joint, children=True, type="joint", fullPath=True) or []:
            pk = world_pos(k)
            d = sub(pk, p_ball)
            ahead = dot([d[0], 0.0, d[2]], fwd)
            if ahead > foot_len * 0.1 and (best is None or ahead > best[0]):
                best = (ahead, pk)
        if best:
            return best[1]
    return [p_ball[0] + fwd[0] * foot_len * 0.55, 0.0, p_ball[2] + fwd[2] * foot_len * 0.55]


# Visible reverse-foot pivot controls: key -> (rgb, line width)
FOOT_PIVOT_KEYS = ("Heel", "ToeTip", "BankIn", "BankOut", "Ball", "ToeWiggle")
_FOOT_PIVOT_STYLE = {
    "Heel": ((1.0, 0.80, 0.20), 2.0),
    "ToeTip": ((1.0, 0.80, 0.20), 2.0),
    "BankIn": ((0.72, 0.56, 1.0), 2.0),
    "BankOut": ((0.72, 0.56, 1.0), 2.0),
    "Ball": ((1.0, 0.50, 0.15), 2.5),
    "ToeWiggle": ((0.95, 0.45, 0.85), 2.0),
}
FOOT_PIVOT_META = "rtFootPivotCtrls"
FOOT_BOX_META = "rtFootBoxInfo"  # "ankle_height,ctrl_size"
FOOT_SHAPE_META = "rtFootShapeInfo"  # "foot_len,ball_height,ball_to_toe,side_sign"


def _arc_arrow_2d(cu, cv, r, t0, t1, head, seg=16, heads=(True, True)):
    """Polyline arc (degrees t0 -> t1) around (cu, cv) with V arrowheads at its ends."""
    arc = []
    for i in range(seg + 1):
        t = math.radians(t0 + (t1 - t0) * float(i) / seg)
        arc.append((cu + r * math.cos(t), cv + r * math.sin(t)))

    def _head(tip, toward):
        tu, tv = toward[0] - tip[0], toward[1] - tip[1]
        ln = math.hypot(tu, tv) or 1.0
        tu, tv = tu / ln, tv / ln
        nu, nv = -tv, tu
        w = head * 0.6
        return (
            (tip[0] + tu * head + nu * w, tip[1] + tv * head + nv * w),
            (tip[0] + tu * head - nu * w, tip[1] + tv * head - nv * w),
        )

    pts = []
    if heads[0]:
        a, b = _head(arc[0], arc[1])
        pts += [a, arc[0], b, arc[0]]
    pts += arc[1:] if heads[0] else arc
    if heads[1]:
        a, b = _head(arc[-1], arc[-2])
        pts += [a, arc[-1], b]
    return pts


def _foot_pivot_shape_points(key, foot_len, ball_h, ball_to_toe, side_sign=1.0):
    """Local-space points (X = foot side, Y = up, Z = forward) for one pivot control.

    Each shape shows the axis the pivot rotates around, so they no longer read as a pile
    of identical circles: roll arrows wrap the heel / toe tip / ball in the side view,
    bank arrows curl on each side, the toe wiggle is a flat cap over the toes.
    """
    L = float(foot_len)
    H = min(max(float(ball_h), L * 0.12), L * 0.8)
    T = max(float(ball_to_toe), L * 0.3)

    def yz(pts, lift=0.0):  # roll arrows (rotateX): drawn in the side plane
        return [(0.0, v + lift, u) for u, v in pts]

    def xy(pts):  # bank arrows (rotateZ): drawn in the front plane
        return [(u, v, 0.0) for u, v in pts]

    if key == "Heel":
        return yz(_arc_arrow_2d(0.0, 0.0, L * 0.22, 95.0, 190.0, L * 0.07), lift=L * 0.02)
    if key == "ToeTip":
        return yz(_arc_arrow_2d(0.0, 0.0, L * 0.20, 85.0, -10.0, L * 0.065), lift=L * 0.02)
    if key == "Ball":
        r = min(max(H * 0.75 + L * 0.14, L * 0.25), L * 0.65)
        return yz(_arc_arrow_2d(0.0, 0.0, r, 58.0, 122.0, L * 0.075, seg=12))
    if key in ("BankIn", "BankOut"):
        out = (-side_sign if key == "BankIn" else side_sign) or 1.0
        pts = _arc_arrow_2d(0.0, 0.0, L * 0.17, 10.0, 80.0, L * 0.06, seg=10)
        return xy([(u * out, v) for u, v in pts])
    if key == "ToeWiggle":
        # Flat "D" cap over the toes, sitting neatly on top of the toe box (pivot is at p_ball).
        w = L * 0.24
        z0 = T * 0.12
        zc = T * 0.62
        lift = min(max(H * 0.45, L * 0.08), L * 0.35)
        # straight back edge, straight sides, round front
        pts = [(-w, z0), (w, z0), (w, zc)]
        for i in range(1, 12):
            t = math.radians(180.0 * i / 12.0)
            pts.append((w * math.cos(t), zc + (T * 0.98 - zc) * math.sin(t)))
        pts += [(-w, zc), (-w, z0)]
        return [(u, lift, v) for u, v in pts]
    raise ValueError("Unknown foot pivot key: {}".format(key))


def _make_foot_pivot_curve(key, foot_len, ball_h, ball_to_toe, side_sign=1.0, name=None):
    pts = _foot_pivot_shape_points(key, foot_len, ball_h, ball_to_toe, side_sign)
    node = cmds.curve(degree=1, point=pts)
    if name:
        node = cmds.rename(node, name)
    return node


def _style_foot_pivot_shapes(ctrl, key, foot_ctrl=None, vis_attr="PivotControls"):
    rgb, width = _FOOT_PIVOT_STYLE[key]
    set_curve_color(ctrl, rgb)
    set_curve_width(ctrl, width)
    shapes = cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []
    for i, shp in enumerate(shapes):
        try:
            cmds.rename(shp, short_name(ctrl) + ("Shape" if i == 0 else "Shape{}".format(i)))
        except Exception:
            pass
    if foot_ctrl and cmds.attributeQuery(vis_attr, node=foot_ctrl, exists=True):
        for shp in cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []:
            cmds.connectAttr(foot_ctrl + "." + vis_attr, shp + ".visibility", force=True)


def _foot_shape_info(foot_ctrl, ctrls=None):
    """(foot_len, ball_h, ball_to_toe, side_sign) stored at build time, or estimated."""
    raw = _get_meta_attr(foot_ctrl, FOOT_SHAPE_META)
    try:
        vals = [float(v) for v in raw.split(",")]
        if len(vals) == 4 and vals[0] > 0.0:
            return tuple(vals)
    except Exception:
        pass
    ctrls = ctrls if ctrls is not None else foot_pivot_controls(foot_ctrl)
    by_key = {_get_meta_attr(c, "rtFootPivot"): c for c in ctrls}
    L = 8.0
    if by_key.get("Heel") and by_key.get("ToeTip"):
        # heel (ankle - 0.45L) -> toe tip (~ankle + 1.55L) is roughly 2 foot lengths
        L = max(dist(world_pos(by_key["Heel"]), world_pos(by_key["ToeTip"])) / 2.0, 1e-3)
    side_sign = 1.0 if world_pos(foot_ctrl)[0] >= 0.0 else -1.0
    return L, L * 0.3, L * 0.55, side_sign


def _make_foot_box(p_ankle, contact, ctrl_size=1.0, name=None):
    """Foot IK control: a simple trapezoid box around the shoe.

    Points are relative to the ground position below the ankle (the control's pivot) and
    turned with the foot, so the control's transform itself stays world-aligned.
    """
    fwd, side, gy = contact["fwd"], contact["side"], contact["ground_y"]

    def along(p, axis):
        return (p[0] - p_ankle[0]) * axis[0] + (p[2] - p_ankle[2]) * axis[2]

    z0, z1 = sorted((along(contact["p_heel"], fwd), along(contact["p_toe_piv"], fwd)))
    x0, x1 = sorted((along(contact["p_bank_in"], side), along(contact["p_bank_out"], side)))
    ankle_h = max(p_ankle[1] - gy, (z1 - z0) * 0.25)
    node = _foot_box_curve(z0, z1, x0, x1, ankle_h, fwd, side, ctrl_size, name)
    _add_meta_attr(node, FOOT_BOX_META, "{:.4f},{:.4f}".format(ankle_h, float(ctrl_size)))
    return node


def _foot_box_curve(z0, z1, x0, x1, h, fwd, side, ctrl_size=1.0, name=None):
    length, width = z1 - z0, x1 - x0
    zc, xc = (z0 + z1) * 0.5, (x0 + x1) * 0.5
    hz = length * 0.5 * 1.16 * ctrl_size
    hx = width * 0.5 * 1.45 * ctrl_size
    top = h * 1.05 * ctrl_size

    def P(x, y, z):
        return tuple(side[k] * x + fwd[k] * z + (y if k == 1 else 0.0) for k in range(3))

    b = [P(xc - hx, 0, zc - hz), P(xc + hx, 0, zc - hz), P(xc + hx, 0, zc + hz), P(xc - hx, 0, zc + hz)]
    # narrower on top and cut back over the toes
    tx, tb, tf = hx * 0.80, zc - hz * 0.94, zc + hz * 0.45
    t = [P(xc - tx, top, tb), P(xc + tx, top, tb), P(xc + tx, top, tf), P(xc - tx, top, tf)]
    pts = [b[0], b[1], b[2], b[3], b[0], t[0], t[1], b[1], t[1], t[2], b[2], t[2], t[3], b[3], t[3], t[0]]
    node = cmds.curve(degree=1, point=pts)
    return cmds.rename(node, name) if name else node


def _foot_box_from_pivots(foot_ctrl, ctrls, L, H):
    """Same box for an already built foot, measured from the pivot offsets.

    Only the static offset groups are read, so a posed / animated foot gives the same box.
    """
    offs = {_get_meta_attr(c, "rtFootPivot"): parent_of(parent_of(c)) for c in ctrls}
    try:
        ankle_h, ctrl_size = [float(v) for v in _get_meta_attr(foot_ctrl, FOOT_BOX_META).split(",")]
    except ValueError:
        ankle_h, ctrl_size = max(H * 1.6, L * 0.7), 1.0  # built before the box shape existed
    if not all(offs.get(k) for k in ("Heel", "ToeTip", "BankIn", "BankOut")):
        return _foot_box_curve(-L * 0.45, L * 1.45, -L * 0.35, L * 0.35, ankle_h,
                               [0.0, 0.0, 1.0], [1.0, 0.0, 0.0], ctrl_size)
    yaw = math.radians(cmds.getAttr(offs["Heel"] + ".rotateY"))
    fwd, side = [math.sin(yaw), 0.0, math.cos(yaw)], [math.cos(yaw), 0.0, -math.sin(yaw)]
    t = cmds.getAttr(offs["Heel"] + ".translate")[0]
    x, z = dot(t, side), dot(t, fwd)
    pos = {"Heel": (x, z)}
    for key in ("ToeTip", "BankIn", "BankOut"):  # each pivot is nested under the previous one
        t = cmds.getAttr(offs[key] + ".translate")[0]
        x, z = x + t[0], z + t[2]
        pos[key] = (x, z)
    z0, z1 = sorted((pos["Heel"][1], pos["ToeTip"][1]))
    x0, x1 = sorted((pos["BankIn"][0], pos["BankOut"][0]))
    return _foot_box_curve(z0, z1, x0, x1, ankle_h, fwd, side, ctrl_size)


@undoable
def restyle_foot_pivot_controls(foot_ctrl, restyle_foot=True):
    """Swap the curve shapes of an existing foot rig for the clean v3.9.1 set.
    Keeps transforms, animation, connections and metadata; only shape nodes change."""
    if not foot_ctrl or not cmds.objExists(foot_ctrl):
        raise RuntimeError("No FootRoll controller found.")
    foot_ctrl = cmds.ls(foot_ctrl, long=True)[0]
    ctrls = foot_pivot_controls(foot_ctrl)
    if not ctrls:
        raise RuntimeError("This foot has no pivot controls (built before v3.9). Rebuild the limb to get them.")
    L, H, T, side_sign = _foot_shape_info(foot_ctrl, ctrls)
    done = 0
    for ctrl in ctrls:
        key = _get_meta_attr(ctrl, "rtFootPivot")
        if key not in _FOOT_PIVOT_STYLE:
            continue
        tmp = _make_foot_pivot_curve(key, L, H, T, side_sign)
        _swap_curve_shapes(ctrl, tmp)
        _style_foot_pivot_shapes(ctrl, key, foot_ctrl)
        done += 1
    if restyle_foot:
        old = cmds.listRelatives(foot_ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []
        rgb = cmds.getAttr(old[0] + ".overrideColorRGB")[0] if old else side_colors.LEFT
        tmp = _foot_box_from_pivots(foot_ctrl, ctrls, L, H)
        _swap_curve_shapes(foot_ctrl, tmp)
        set_curve_color(foot_ctrl, rgb)
        set_curve_width(foot_ctrl, 2.5)
    return done


def _swap_curve_shapes(ctrl, src_curve):
    """Replace ctrl's nurbsCurve shapes with those of src_curve (deleted afterwards)."""
    old = cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []
    for shp in cmds.listRelatives(src_curve, shapes=True, fullPath=True) or []:
        cmds.parent(shp, ctrl, relative=True, shape=True)
    cmds.delete(src_curve)
    if old:
        cmds.delete(old)
    shapes = cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []
    for i, shp in enumerate(shapes):
        try:
            cmds.rename(shp, short_name(ctrl) + ("Shape" if i == 0 else "Shape{}".format(i)))
        except Exception:
            pass


def _foot_frame(p_ankle, p_toe):
    """Ground-projected forward / side vectors and yaw (deg) of the foot."""
    fwd = [p_toe[0] - p_ankle[0], 0.0, p_toe[2] - p_ankle[2]]
    fwd = norm(fwd) if vlen(fwd) > 1e-4 else [0.0, 0.0, 1.0]
    side = [fwd[2], 0.0, -fwd[0]]  # cross(up, fwd): +X for a +Z facing foot
    yaw = math.degrees(math.atan2(fwd[0], fwd[2]))
    return fwd, side, yaw


def foot_pivot_controls(foot_ctrl):
    raw = _get_meta_attr(foot_ctrl, FOOT_PIVOT_META) if foot_ctrl and cmds.objExists(foot_ctrl) else ""
    return [c for c in raw.split(",") if c and cmds.objExists(c)]


def _attach_ik_handle_no_flip(prefix, ik_handle, target_parent, safe_parent=None, cons_grp=None):
    """Attach an ikRPsolver handle to `target_parent` by translation only.

    Keeping the ikHandle under the startJoint's parent space (`chains_grp`) ensures
    poleVectorConstraint's parentInverseMatrix matches ikRPsolver's evaluation space,
    preventing 180-degree knee/elbow flips when the foot/hand rotates past +/-90 deg.
    """
    if safe_parent is None:
        start_j = cmds.ikHandle(ik_handle, q=True, startJoint=True)
        safe_parent = parent_of(start_j) if start_j else None

    p_ikh = world_pos(ik_handle)

    ikh_target = cmds.group(empty=True, name=unique_name(prefix + "_ikh_target"))
    cmds.xform(ikh_target, ws=True, t=p_ikh)
    ikh_target = cmds.ls(cmds.parent(ikh_target, target_parent)[0], long=True)[0]

    ikh_pos_grp = cmds.group(empty=True, name=unique_name(prefix + "_ikh_pos_grp"))
    if safe_parent and cmds.objExists(safe_parent):
        ikh_pos_grp = cmds.ls(cmds.parent(ikh_pos_grp, safe_parent)[0], long=True)[0]
    cmds.xform(ikh_pos_grp, ws=True, t=p_ikh)
    cmds.setAttr(ikh_pos_grp + ".rotate", 0.0, 0.0, 0.0, type="double3")

    ik_handle = cmds.ls(cmds.parent(ik_handle, ikh_pos_grp)[0], long=True)[0]
    pc = cmds.pointConstraint(ikh_target, ikh_pos_grp, maintainOffset=False)[0]
    if cons_grp and cmds.objExists(cons_grp):
        cmds.parent(pc, cons_grp)
    return ik_handle


def _setup_reverse_foot(
    prefix,
    foot_ctrl,
    leg_ik_handle,
    ik_ankle,
    ik_ball,
    ik_toe_tip,
    side_sign=1.0,
    ik_handle_parent=None,
    cons_grp=None,
    bind_ankle="",
    bind_ball="",
    contact=None,
):
    """Reverse foot whose every pivot has a visible controller at its exact kinematic position.

    Key v0.0.2 guarantees (eliminates floor penetration & forward ball sliding on every rig):
      - Sole height, heel rear, toe front, and inner/outer bank edges are measured directly
        from the skinned foot geometry (with clean fallback when unskinned).
      - `Ball` and `ToeWiggle` pivot at the exact 3D `ik_ball` joint position `p_ball`
        (NOT `ground(p_ball)`), and `ball_ik` is parented under `bank_out_ctrl` (NOT
        `ball_ctrl`). During 0..RollBreakAngle, `ik_ball` and the forefoot stay at 0.000 cm
        slide and 0.000 cm drop regardless of shoe sole / heel height!
      - Past RollBreakAngle, `Ball` smoothly unrolls to 0 at `ToeStraightAngle` while
        `ToeTip` pivots cleanly on the exact front tip of the shoe sole.
      - If the foot is skinned but `ball_joint` carries zero skin weight (rigid-shoe MMD),
        `RollBreakAngle` defaults to 0 so `FootRoll > 0` rolls around the shoe tip without
        dipping the toes through the floor.
    """
    p_ankle = world_pos(ik_ankle)
    p_ball = world_pos(ik_ball)
    p_toe = world_pos(ik_toe_tip)

    info = contact or _detect_foot_contact_points(
        bind_ankle, bind_ball, p_ankle, p_ball, p_toe, side_sign=side_sign
    )
    foot_len = info["foot_len"]
    ground_y = info["ground_y"]
    yaw = info["yaw"]
    p_heel = info["p_heel"]
    p_toe_piv = info["p_toe_piv"]
    p_bank_in = info["p_bank_in"]
    p_bank_out = info["p_bank_out"]
    ball_skinned = info["ball_skinned"]

    ball_to_toe = max(dist([p_ball[0], ground_y, p_ball[2]], p_toe_piv), foot_len * 0.25)
    ball_h = max(p_ball[1] - ground_y, 0.0)
    _add_meta_attr(foot_ctrl, FOOT_SHAPE_META, "{:.4f},{:.4f},{:.4f},{:.1f}".format(
        foot_len, ball_h, ball_to_toe, side_sign))

    vis_attr = "PivotControls"
    if not cmds.attributeQuery(vis_attr, node=foot_ctrl, exists=True):
        cmds.addAttr(foot_ctrl, longName=vis_attr, niceName="Pivot Controls", attributeType="bool",
                     defaultValue=True, keyable=False)
        cmds.setAttr(foot_ctrl + "." + vis_attr, channelBox=True)
    member = _get_meta_attr(foot_ctrl, "rtFkIkMember") or prefix

    def _pivot(key, pos, par):
        off = cmds.group(empty=True, name=unique_name("{}_{}_offset".format(prefix, key)))
        cmds.xform(off, ws=True, t=pos, ro=(0.0, yaw, 0.0))
        off = cmds.parent(off, par)[0]
        piv = cmds.group(empty=True, name=unique_name("{}_{}_piv".format(prefix, key)), parent=off)
        ctrl = _make_foot_pivot_curve(key, foot_len, ball_h, ball_to_toe, side_sign,
                                      name=unique_name("{}_{}_ctrl".format(prefix, key)))
        ctrl = cmds.parent(ctrl, piv, relative=True)[0]
        ctrl = cmds.ls(ctrl, long=True)[0]
        _style_foot_pivot_shapes(ctrl, key, foot_ctrl, vis_attr)
        _lock_hide(ctrl, ("translateX", "translateY", "translateZ", "scaleX", "scaleY", "scaleZ", "visibility"))
        _add_meta_attr(ctrl, "rtFkIkMember", member)
        _add_meta_attr(ctrl, "rtFootPivot", key)
        return cmds.ls(piv, long=True)[0], ctrl

    heel_piv, heel_ctrl = _pivot("Heel", p_heel, foot_ctrl)
    toe_tip_piv, toe_tip_ctrl = _pivot("ToeTip", p_toe_piv, heel_ctrl)
    bank_in_piv, bank_in_ctrl = _pivot("BankIn", p_bank_in, toe_tip_ctrl)
    bank_out_piv, bank_out_ctrl = _pivot("BankOut", p_bank_out, bank_in_ctrl)
    # Pivot Ball & ToeWiggle at the exact 3D ik_ball joint (p_ball) so rotating Ball
    # lifts the ankle on a rigid arc around ik_ball with ZERO forward slide or floor drop!
    ball_roll_piv, ball_ctrl = _pivot("Ball", info.get("guideBall",p_ball), bank_out_ctrl)
    toe_wiggle_piv, toe_wiggle_ctrl = _pivot("ToeWiggle", info.get("guideBall",p_ball), bank_out_ctrl)

    ball_ik = cmds.ikHandle(
        name=unique_name(prefix + "_ball_ikHandle"),
        startJoint=ik_ankle,
        endEffector=ik_ball,
        solver="ikSCsolver",
    )[0]
    toe_ik = cmds.ikHandle(
        name=unique_name(prefix + "_toe_ikHandle"),
        startJoint=ik_ball,
        endEffector=ik_toe_tip,
        solver="ikSCsolver",
    )[0]
    for h in (ball_ik, toe_ik):
        cmds.setAttr(h + ".visibility", 0)

    if cmds.nodeType(leg_ik_handle) == "ikHandle":
        leg_ik_handle = _attach_ik_handle_no_flip(
            prefix,
            leg_ik_handle,
            target_parent=ball_ctrl,
            safe_parent=ik_handle_parent,
            cons_grp=cons_grp,
        )
    else:
        cmds.parent(leg_ik_handle, ball_ctrl)
    # Parent ball_ik under bank_out_ctrl (NOT ball_ctrl) so ik_ball stays 100% stationary
    # during ball roll while leg_ik_handle orbits p_ball cleanly!
    cmds.parent(ball_ik, bank_out_ctrl)
    cmds.parent(toe_ik, toe_wiggle_ctrl)

    _wire_ball_roll_dg(
        foot_ctrl=foot_ctrl,
        heel_piv=heel_piv,
        toe_tip_piv=toe_tip_piv,
        bank_in_piv=bank_in_piv,
        bank_out_piv=bank_out_piv,
        ball_roll_piv=ball_roll_piv,
        toe_wiggle_piv=toe_wiggle_piv,
        side_sign=side_sign,
        prefix=prefix,
        default_break_angle=35.0 if ball_skinned else 0.0,
        default_straight_angle=70.0,
    )
    ctrls = [heel_ctrl, toe_tip_ctrl, bank_in_ctrl, bank_out_ctrl, ball_ctrl, toe_wiggle_ctrl]
    _add_meta_attr(foot_ctrl, FOOT_PIVOT_META, ",".join(ctrls))
    if _store_toe_profile(foot_ctrl, info, info.get("guideBall", p_ball)):
        targets = [k for k in cmds.listRelatives(ball_ctrl, children=True, type="transform", fullPath=True) or []
                   if "_ikh_target" in short_name(k)]
        if targets:
            _store_roll_limit(foot_ctrl, ik_ankle, targets[0])
        refresh_toe_contact(foot_ctrl)
    return {
        "heel_piv": heel_piv,
        "toe_tip_piv": toe_tip_piv,
        "bank_in_piv": bank_in_piv,
        "bank_out_piv": bank_out_piv,
        "ball_roll_piv": ball_roll_piv,
        "toe_wiggle_piv": toe_wiggle_piv,
        "ball_ik": ball_ik,
        "toe_ik": toe_ik,
        "leg_ik_handle": leg_ik_handle,
        "ctrls": dict(zip(FOOT_PIVOT_KEYS, ctrls)),
        "contact": info,
    }


@undoable
@sort_after
@paused()
@in_root_namespace
def build_standalone_ball_roll(
    ankle_joint,
    ball_joint="",
    leg_ik_handle="",
    prefix="",
    ctrl_size=1.0,
    disconnect_existing=True,
    adopt_existing_fk=True,
):
    if not ankle_joint or not cmds.objExists(ankle_joint):
        raise RuntimeError("Specify a valid Ankle joint.")

    ankle_long = cmds.ls(ankle_joint, long=True)[0]
    p_ankle = world_pos(ankle_long)
    side_sign = character.side_sign(ankle_long)
    character.fix_meshes(character.bones_of(ankle_long))
    if not prefix:
        prefix = short_name(ankle_long) + "_FootRoll"

    ball_long = ""
    if ball_joint and cmds.objExists(ball_joint):
        ball_long = cmds.ls(ball_joint, long=True)[0]
    else:
        kids = cmds.listRelatives(ankle_long, c=True, type="joint", fullPath=True) or []
        if kids:
            ball_long = kids[0]

    if adopt_existing_fk:
        targets = [ankle_long] + ([ball_long] if ball_long else [])
        retired = _capture_and_retire_old_fk_controls(targets)
        for info in retired.values():
            if cmds.objExists(info["template"]):
                cmds.delete(info["template"])

    root_grp = cmds.group(empty=True, name=unique_name(prefix + "_BallRoll_grp"))
    sys_grp = cmds.group(empty=True, name=unique_name(prefix + "_sys_grp"), parent=root_grp)
    ctrl_grp = cmds.group(empty=True, name=unique_name(prefix + "_ctrl_grp"), parent=root_grp)
    set_outliner_color(root_grp, (0.35, 0.85, 0.65))

    # Standalone reverse-foot rigs need the same character-space behavior as the
    # full FK/IK builder: both the IK ankle system and its foot controls follow
    # the bind ankle's parent joint when Hips/COG/root is moved.
    driver_parent = parent_of(ankle_long)
    if driver_parent:
        cmds.parentConstraint(driver_parent, sys_grp, maintainOffset=True)
        cmds.parentConstraint(driver_parent, ctrl_grp, maintainOffset=True)

    unit = char_unit(ankle_long)
    p_ball = (
        world_pos(ball_long)
        if ball_long
        else [p_ankle[0], max(p_ankle[1] * 0.4, 2.0 * unit), p_ankle[2] + 9.0 * unit]
    )
    foot_len = max(dist([p_ankle[0], 0.0, p_ankle[2]], [p_ball[0], 0.0, p_ball[2]]), 5.0 * unit)
    p_toe_est = _estimate_toe_tip(p_ankle, p_ball, foot_len, ball_long)
    foot_contact = _detect_foot_contact_points(
        ankle_long, ball_long, p_ankle, p_ball, p_toe_est, side_sign=side_sign
    )
    from .motion import delete_guides, guide_contact
    guide_contact(ankle_long,foot_contact)
    p_toe = (
        [foot_contact["p_toe_piv"][0], p_ball[1], foot_contact["p_toe_piv"][2]]
        if foot_contact["from_mesh"]
        else p_toe_est
    )

    cmds.select(clear=True)
    ik_ankle = cmds.joint(name=unique_name(prefix + "_IK_ankle"), position=p_ankle)
    ik_ball = cmds.joint(name=unique_name(prefix + "_IK_ball"), position=p_ball)
    ik_toe = cmds.joint(name=unique_name(prefix + "_IK_toeTip"), position=p_toe)
    ik_ankle = cmds.parent(ik_ankle, sys_grp)[0]
    cmds.setAttr(sys_grp + ".visibility", 0)

    foot_ctrl = _make_foot_box(p_ankle, foot_contact, ctrl_size, unique_name(prefix + "_IK_ctrl"))
    rgb = side_colors.LEFT if side_sign >= 0 else side_colors.RIGHT
    set_curve_color(foot_ctrl, rgb)
    set_curve_width(foot_ctrl, 2.5)
    foot_off = cmds.group(empty=True, name=foot_ctrl + "_offset", parent=ctrl_grp)
    cmds.xform(foot_off, ws=True, t=[p_ankle[0], foot_contact["ground_y"], p_ankle[2]])
    foot_ctrl = cmds.parent(foot_ctrl, foot_off, relative=True)[0]
    _lock_hide(foot_ctrl, ("scaleX", "scaleY", "scaleZ", "visibility"))

    if not leg_ik_handle or not cmds.objExists(leg_ik_handle):
        leg_ik_handle = cmds.spaceLocator(name=unique_name(prefix + "_ankleTarget_loc"))[0]
        cmds.xform(leg_ik_handle, ws=True, t=p_ankle)
        cmds.setAttr(leg_ik_handle + ".visibility", 0)
        cmds.pointConstraint(leg_ik_handle, ik_ankle, maintainOffset=False)

    pivs = _setup_reverse_foot(
        prefix=prefix,
        foot_ctrl=foot_ctrl,
        leg_ik_handle=leg_ik_handle,
        ik_ankle=ik_ankle,
        ik_ball=ik_ball,
        ik_toe_tip=ik_toe,
        side_sign=side_sign,
        bind_ankle=ankle_long,
        bind_ball=ball_long,
        contact=foot_contact,
    )
    delete_guides(ankle_long)

    if disconnect_existing:
        _disconnect_transform_drivers(ankle_long)
        if ball_long:
            _disconnect_transform_drivers(ball_long)

    cmds.orientConstraint(ik_ankle, ankle_long, maintainOffset=True)
    if ball_long:
        cmds.orientConstraint(ik_ball, ball_long, maintainOffset=True)

    _add_meta_attr(foot_ctrl, "rtBallRollRig", "1")
    _add_meta_attr(foot_ctrl, "rtLimbName", prefix)
    _add_meta_attr(foot_ctrl, "rtRootFollow", "1" if driver_parent else "0")
    _add_meta_attr(foot_ctrl, "rtBallRollBindJoint", ankle_long)
    cmds.select(foot_ctrl, replace=True)
    return {"root_grp": root_grp, "foot_ctrl": foot_ctrl, "pivots": pivs}


# ---------------------------------------------------------------------------
# Pole Vector Follow (knee / elbow follows the foot / hand)
# ---------------------------------------------------------------------------
PV_FOLLOW_META = "rtPvFollowNodes"


def has_pv_follow(switch_ctrl):
    pv = _get_meta_attr(switch_ctrl, "rtPvCtrl")
    return bool(pv and cmds.objExists(pv) and _get_meta_attr(pv, PV_FOLLOW_META))


def _setup_pv_follow(limb_name, kind, pv_ctrl, ik_ctrl, chains_grp, cons_grp, p_start, p_end, default=None):
    """Insert <limb>_PV_space above the PV offset and blend it between the IK space
    (Follow 0) and an aim frame hip -> IK ctrl (Follow 1).

    The aim frame is the rest frame swung the short way onto the limb's direction. An aim constraint with an up
    axis did this before, and turned over when the limb came near that axis: a leg lifted sideways, an arm held
    forward. A swing only does so when the limb points the opposite way of its rest pose.
    Leg: turning the foot carries the knee with it. Arm: the wrist does not turn the elbow.
    """
    pv_off = parent_of(pv_ctrl)
    if not pv_off:
        raise RuntimeError("PV control has no offset group.")
    space_parent = parent_of(pv_off)
    created = []

    # World-aligned helpers (rotation identity at build -> no pop).
    static = cmds.group(empty=True, name=unique_name(limb_name + "_PV_static"))
    if space_parent:
        static = cmds.parent(static, space_parent)[0]
    cmds.xform(static, ws=True, t=p_start, ro=(0, 0, 0))
    static = cmds.ls(static, long=True)[0]
    created.append(static)

    space = cmds.group(empty=True, name=unique_name(limb_name + "_PV_space"))
    if space_parent:
        space = cmds.parent(space, space_parent)[0]
    cmds.xform(space, ws=True, t=p_start, ro=(0, 0, 0))
    space = cmds.ls(space, long=True)[0]
    pv_off = cmds.parent(pv_off, space)[0]
    pv_ctrl = cmds.ls(pv_off + "|" + short_name(pv_ctrl), long=True)[0]

    aim = cmds.group(empty=True, name=unique_name(limb_name + "_PV_aim"))
    if chains_grp:
        aim = cmds.parent(aim, chains_grp)[0]
    cmds.xform(aim, ws=True, t=p_start, ro=(0, 0, 0))
    aim = cmds.ls(aim, long=True)[0]
    created.append(aim)

    root = aim
    aim = swing_frame(limb_name + "_PV", aim, ik_ctrl, p_end, kind == "leg", created)
    if kind == "leg" and chains_grp:
        _guard_knee(limb_name, pv_ctrl, root, aim, cmds.ls(chains_grp, long=True)[0], p_end, created)

    pc = cmds.parentConstraint(static, aim, space, maintainOffset=True,
                               name=unique_name(limb_name + "_PV_followCons"))[0]
    cmds.setAttr(pc + ".interpType", 2)
    if cons_grp:
        pc = cmds.parent(pc, cons_grp)[0]
    pc = cmds.ls(pc, long=True)[0]
    created.append(pc)
    w_static, w_aim = cmds.parentConstraint(pc, q=True, weightAliasList=True)

    if default is None:
        default = 1.0 if kind == "leg" else 0.0
    if not cmds.attributeQuery("Follow", node=pv_ctrl, exists=True):
        cmds.addAttr(pv_ctrl, longName="Follow", niceName="Follow (Foot/Hand)", attributeType="double",
                     minValue=0.0, maxValue=1.0, defaultValue=float(default), keyable=True)
    rev = cmds.createNode("reverse", name=unique_name(limb_name + "_PV_followRev"))
    created.append(rev)
    cmds.connectAttr(pv_ctrl + ".Follow", rev + ".inputX", force=True)
    cmds.connectAttr(rev + ".outputX", "{}.{}".format(pc, w_static), force=True)
    cmds.connectAttr(pv_ctrl + ".Follow", "{}.{}".format(pc, w_aim), force=True)

    _add_meta_attr(pv_ctrl, PV_FOLLOW_META, ",".join(created + [space]))
    return pv_ctrl


BONE_TWISTS = ("UpperTwist", "LowerTwist")  # on the pole control: upper arm / thigh, forearm / shin
BONE_TWIST_META = "rtBoneTwist"


def _add_bone_twists(limb_name, kind, pv_ctrl, bind_joints, fk_joints, ik_joints, constraints):
    """Channels that turn the two long bones about themselves in IK, 0 by default.

    The solver bends a knee in one plane only. A knee turned to the side or bent backward in FK has the same three
    points in IK, and all that is missing is a turn of each bone about its own line. FK to IK writes it here. The
    turn goes into the offset of the constraint, so the IK joints stay as they are. Returns the metadata.
    """
    ensure_matrix_nodes()
    data = []
    names = ("Thigh Twist", "Shin Twist") if kind == "leg" else ("Upper Arm Twist", "Forearm Twist")
    for i, (attr, nice) in enumerate(zip(BONE_TWISTS, names)):
        plug = "{}.targetOffsetRotate".format("{}.target[1]".format(constraints[i]))
        offset = euler_to_matrix(cmds.getAttr(plug)[0])
        bone = rot3(world_matrix(bind_joints[i]))
        along = norm(sub(world_pos(bind_joints[i + 1]), world_pos(bind_joints[i])))
        target = mat_mul(transpose3(offset), bone)  # the IK joint as the constraint sees it
        x = [dot(along, r) for r in target]
        z = norm(cross(x, [0.0, 1.0, 0.0] if abs(x[1]) < 0.8 else [0.0, 0.0, 1.0]))
        frame = [x, cross(z, x), z]
        cmds.addAttr(pv_ctrl, longName=attr, niceName=nice, attributeType="doubleAngle", defaultValue=0.0, keyable=True)
        made = [cmds.createNode(k, name=unique_name("{}_{}{}".format(limb_name, attr, what)), skipSelect=True)
                for k, what in (("composeMatrix", ""), ("multMatrix", "Offset"), ("decomposeMatrix", "Parts"))]
        cmds.connectAttr("{}.{}".format(pv_ctrl, attr), made[0] + ".inputRotateX")
        zero = [0.0, 0.0, 0.0]
        cmds.setAttr(made[1] + ".matrixIn[0]", flat(compose(mat_mul(offset, transpose3(frame)), zero)), type="matrix")
        cmds.connectAttr(made[0] + ".outputMatrix", made[1] + ".matrixIn[1]")
        cmds.setAttr(made[1] + ".matrixIn[2]", flat(compose(frame, zero)), type="matrix")
        cmds.connectAttr(made[1] + ".matrixSum", made[2] + ".inputMatrix")
        cmds.connectAttr(made[2] + ".outputRotate", plug)
        rest = [rot3(world_matrix(j)) for j in (fk_joints[i], ik_joints[i])]
        data.append({"axis": along, "fk": rest[0], "ik": rest[1]})
    return json.dumps(data)


def _bone_twist_data(switch_ctrl):
    text = _get_meta_attr(switch_ctrl, BONE_TWIST_META)
    pv = _get_meta_attr(switch_ctrl, "rtPvCtrl")
    if not text or not all(cmds.objExists("{}.{}".format(pv, a)) for a in BONE_TWISTS):
        return pv, []
    return pv, json.loads(text)


def ik_bone_rows(switch_ctrl, ik_joints):
    """World rotations the FK joints need to put the bones where the IK side has them."""
    out = [rot3(world_matrix(j)) for j in ik_joints]
    pv, data = _bone_twist_data(switch_ctrl)
    for i, d in enumerate(data):
        turn = _axis_angle_rows(d["axis"], cmds.getAttr("{}.{}".format(pv, BONE_TWISTS[i])))
        out[i] = mat_mul(mat_mul(mat_mul(d["fk"], turn), transpose3(d["ik"])), out[i])
    return out


def _match_bone_twists(switch_ctrl, fk_joints, ik_joints):
    """Turn the two long bones of the IK side about themselves until they lie like the FK bones."""
    pv, data = _bone_twist_data(switch_ctrl)
    for i, d in enumerate(data):
        now = [rot3(world_matrix(j)) for j in (fk_joints[i], ik_joints[i])]
        turn = mat_mul(mat_mul(transpose3(d["fk"]), now[0]), mat_mul(transpose3(now[1]), d["ik"]))
        q = om.MTransformationMatrix(om.MMatrix(flat(compose(turn, [0.0, 0.0, 0.0])))).rotation(asQuaternion=True)
        angle = math.degrees(2.0 * math.atan2(dot([q.x, q.y, q.z], d["axis"]), q.w))
        angle = (angle + 180.0) % 360.0 - 180.0
        plug = "{}.{}".format(pv, BONE_TWISTS[i])
        if cmds.getAttr(plug, settable=True):
            cmds.setAttr(plug, 0.0 if abs(angle) < 1e-3 else angle)


KNEE_GUARD = "KneeGuard"


def _pole_wires(source):
    """[(source plug, constraint plug)] between a pole control, or its stand-in, and the pole vector constraint."""
    pairs = cmds.listConnections(source, source=False, destination=True, plugs=True, connections=True,
                                 type="poleVectorConstraint") or []
    return [(s, d) for s, d in zip(pairs[::2], pairs[1::2]) if ".target[" in d]


def knee_stand_in(pv_ctrl):
    """What the IK aims at: the stand-in of _guard_knee, or the pole control itself."""
    if not cmds.objExists(pv_ctrl + "." + KNEE_GUARD):
        return pv_ctrl
    plug = pv_ctrl + "." + KNEE_GUARD
    for kind, out in (("multiplyDivide", ".outputX"), ("multiplyDivide", ".outputX"), ("multiplyDivide", ".output"),
                      ("plusMinusAverage", ".output3D"), ("transform", "")):  # amount, held, push, goal, stand-in
        found = cmds.listConnections(plug, source=False, destination=True, type=kind)
        if not found:
            return pv_ctrl
        plug = found[0] + out
    return cmds.ls(plug, long=True)[0]


def link_knee_guard_pin(pv_ctrl):
    """A pinned knee is exactly at its control: the guard fades out with Pin."""
    plug = pv_ctrl + "." + KNEE_GUARD
    for amount in cmds.listConnections(plug, source=False, destination=True, type="multiplyDivide") or [] \
            if cmds.objExists(plug) else []:
        for held in cmds.listConnections(amount + ".outputX", source=False, destination=True) or []:
            for n in cmds.listConnections(held + ".input2X", source=True, destination=False, type="reverse") or []:
                if not cmds.objExists(pv_ctrl + ".Pin"):
                    cmds.setAttr(n + ".inputX", 0.0)
                elif not cmds.isConnected(pv_ctrl + ".Pin", n + ".inputX"):
                    cmds.connectAttr(pv_ctrl + ".Pin", n + ".inputX", force=True)


def _link_guard_end(there, handle):
    """Tell the knee guard where the IK handle is, without reading the handle. Returns the nodes it had to make.

    The guard moves the pole vector of that same handle. Read from the handle itself, Maya's parallel and serial
    evaluation see one ring of nodes (cycleCheck does not) and may solve the knee with the place the foot had in the
    frame before. The group above the handle has the same place and is no part of the ring. Soft IK slides the handle
    towards the hip; the guard only needs the direction from the hip, and that stays the same.
    """
    seat = parent_of(handle)
    ends = [n for n in cmds.listRelatives(seat, children=True, type="transform", fullPath=True) or []
            if "_ikStretch_end" in short_name(n)]  # with Soft IK the handle is not at its own place now
    at = cmds.getAttr((ends[0] if ends else handle) + ".translate")[0]
    made = []
    if vlen(at) > 1e-4:
        seat = cmds.group(empty=True, name=unique_name(short_name(there).replace("_there", "_at")), parent=seat)
        seat = cmds.ls(seat, long=True)[0]
        cmds.setAttr(seat + ".translate", *at, type="double3")
        made.append(seat)
    cmds.connectAttr(seat + ".worldMatrix[0]", there + ".matrixIn[0]", force=True)
    return made


def _guard_knee(limb_name, pv_ctrl, root, frame, space, p_end, created):
    """Keep the knee from turning over when the leg swings past a pole control that stays in place (Follow 0).

    The IK aims at a stand-in for the control. It is the control itself, as long as that is on the knee's side of
    the leg; from there on it is held a little in front of the leg, so the knee can turn 90 degrees to either
    side but not to the back. `frame` swings with the leg and knows where the front is.
    """
    def node(kind, what):
        n = cmds.createNode(kind, name=unique_name("{}_knee_{}".format(limb_name, what)), skipSelect=True)
        created.append(n)
        return n

    wires = _pole_wires(pv_ctrl)
    start = world_pos(root)
    along = norm(sub(p_end, start))
    out = sub(world_pos(pv_ctrl), start)
    out = sub(out, mul_s(along, dot(out, along)))
    length = dist(p_end, start)
    handle = cmds.ls(cmds.listConnections([d.split(".")[0] for _s, d in wires], source=False, destination=True,
                                          type="ikHandle") or [], long=True) if wires else []
    if not handle or length < 1e-4 or vlen(out) < 0.05 * length:
        return None
    ensure_matrix_nodes()
    out = norm(out)
    turn = node("multMatrix", "frame")
    cmds.connectAttr(frame + ".worldMatrix[0]", turn + ".matrixIn[0]")
    cmds.connectAttr(space + ".worldInverseMatrix[0]", turn + ".matrixIn[1]")
    front = node("vectorProduct", "front")
    cmds.setAttr(front + ".operation", 3)
    cmds.setAttr(front + ".normalizeOutput", 1)
    cmds.setAttr(front + ".input1", *[dot(out, norm(r)) for r in rot3(world_matrix(frame))], type="double3")
    cmds.connectAttr(turn + ".matrixSum", front + ".matrix")
    here, place = node("multMatrix", "here"), node("decomposeMatrix", "place")
    cmds.connectAttr(pv_ctrl + ".worldMatrix[0]", here + ".matrixIn[0]")
    cmds.connectAttr(space + ".worldInverseMatrix[0]", here + ".matrixIn[1]")
    cmds.connectAttr(here + ".matrixSum", place + ".inputMatrix")
    way, ahead = node("plusMinusAverage", "way"), node("vectorProduct", "ahead")
    cmds.setAttr(way + ".operation", 2)
    cmds.connectAttr(place + ".outputTranslate", way + ".input3D[0]")
    cmds.connectAttr(root + ".translate", way + ".input3D[1]")
    cmds.connectAttr(way + ".output3D", ahead + ".input1")
    # The front, square to the line the IK bends about: from the hip to the ankle, not to the foot control
    there, end = node("multMatrix", "there"), node("decomposeMatrix", "end")
    created += _link_guard_end(there, handle[0])
    cmds.connectAttr(space + ".worldInverseMatrix[0]", there + ".matrixIn[1]")
    cmds.connectAttr(there + ".matrixSum", end + ".inputMatrix")
    reach, line, lean = node("plusMinusAverage", "reach"), node("vectorProduct", "line"), node("vectorProduct", "lean")
    cmds.setAttr(reach + ".operation", 2)
    cmds.connectAttr(end + ".outputTranslate", reach + ".input3D[0]")
    cmds.connectAttr(root + ".translate", reach + ".input3D[1]")
    cmds.setAttr(line + ".operation", 0)
    cmds.setAttr(line + ".normalizeOutput", 1)
    cmds.connectAttr(reach + ".output3D", line + ".input1")
    cmds.connectAttr(front + ".output", lean + ".input1")
    cmds.connectAttr(line + ".output", lean + ".input2")
    part, rest, square = node("multiplyDivide", "part"), node("plusMinusAverage", "rest"), node("vectorProduct", "square")
    cmds.connectAttr(line + ".output", part + ".input1")
    for x in "XYZ":
        cmds.connectAttr(lean + ".outputX", part + ".input2" + x)
    cmds.setAttr(rest + ".operation", 2)
    cmds.connectAttr(front + ".output", rest + ".input3D[0]")
    cmds.connectAttr(part + ".output", rest + ".input3D[1]")
    cmds.setAttr(square + ".operation", 0)
    cmds.setAttr(square + ".normalizeOutput", 1)
    cmds.connectAttr(rest + ".output3D", square + ".input1")
    cmds.connectAttr(square + ".output", ahead + ".input2")
    # how much is missing: nothing from `least` * 2 in front of the leg, everything up to `least` behind it
    least = 0.12 * length
    lack = node("animCurveUU", "lack")
    for i in range(13):
        s = 2.0 * least * i / 12.0
        cmds.setKeyframe(lack, float=s, value=(2.0 * least - s) ** 2 / (4.0 * least), inTangentType="spline", outTangentType="spline")
    cmds.setKeyframe(lack, float=-10.0 * length, value=least + 10.0 * length, inTangentType="linear", outTangentType="linear")
    cmds.keyTangent(lack, edit=True, float=(0.0, 0.0), inTangentType="linear")
    cmds.keyTangent(lack, edit=True, float=(2.0 * least, 2.0 * least), inTangentType="flat", outTangentType="flat")
    cmds.setAttr(lack + ".preInfinity", 1)
    cmds.setAttr(lack + ".postInfinity", 0)
    cmds.connectAttr(ahead + ".outputX", lack + ".input")
    if not cmds.attributeQuery(KNEE_GUARD, node=pv_ctrl, exists=True):
        cmds.addAttr(pv_ctrl, longName=KNEE_GUARD, niceName="Knee Guard", attributeType="double", minValue=0.0,
                     maxValue=1.0, defaultValue=1.0, keyable=True)
    amount, push, goal = node("multiplyDivide", "amount"), node("multiplyDivide", "push"), node("plusMinusAverage", "goal")
    cmds.connectAttr(lack + ".output", amount + ".input1X")
    cmds.connectAttr(pv_ctrl + "." + KNEE_GUARD, amount + ".input2X")
    free, held = node("reverse", "free"), node("multiplyDivide", "held")
    cmds.connectAttr(amount + ".outputX", held + ".input1X")
    cmds.connectAttr(free + ".outputX", held + ".input2X")
    link_knee_guard_pin(pv_ctrl)
    cmds.connectAttr(square + ".output", push + ".input1")
    for x in "XYZ":
        cmds.connectAttr(held + ".outputX", push + ".input2" + x)
    cmds.connectAttr(place + ".outputTranslate", goal + ".input3D[0]")
    cmds.connectAttr(push + ".output", goal + ".input3D[1]")
    stand_in = cmds.group(empty=True, name=unique_name(limb_name + "_PV_goal"), parent=space)
    stand_in = cmds.ls(stand_in, long=True)[0]
    created.append(stand_in)
    cmds.connectAttr(goal + ".output3D", stand_in + ".translate")
    for source, plug in wires:
        cmds.connectAttr(stand_in + "." + source.split(".", 1)[1], plug, force=True)
    return stand_in


def swing_frame(prefix, aim, target, p_end, with_turn=False, created=None):
    """Rotate group `aim` with the direction to `target`; returns the transform that carries the frame.

    `with_turn`: the turn of `target` about the limb's rest direction is added. It is read from the quaternion, so
    pitching or tilting the foot does not count as turning it.
    """
    def node(kind, what):
        n = cmds.createNode(kind, name=unique_name("{}_{}".format(prefix, what)), skipSelect=True)
        if created is not None:
            created.append(n)
        return n

    def matrix(what, *items):
        n = node("multMatrix", what)
        for i, item in enumerate(items):
            if isinstance(item, str):
                cmds.connectAttr(item, "{}.matrixIn[{}]".format(n, i))
            else:
                cmds.setAttr("{}.matrixIn[{}]".format(n, i), item, type="matrix")
        out = node("decomposeMatrix", what + "Parts")
        cmds.connectAttr(n + ".matrixSum", out + ".inputMatrix")
        return out

    ensure_matrix_nodes()
    start, goal = world_pos(aim), world_pos(target)
    if dist(goal, start) < 1e-4:
        goal = p_end
    here = matrix("place", target + ".worldMatrix[0]", aim + ".parentInverseMatrix[0]")
    way = node("plusMinusAverage", "way")
    cmds.setAttr(way + ".operation", 2)
    cmds.connectAttr(here + ".outputTranslate", way + ".input3D[0]")
    cmds.connectAttr(aim + ".translate", way + ".input3D[1]")
    parent = parent_of(aim)
    parent_rows = rot3(world_matrix(parent)) if parent else [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    along = [dot(norm(sub(goal, start)), r) for r in parent_rows]  # the limb at rest, in the space of the parent
    swing = node("angleBetween", "swing")
    cmds.setAttr(swing + ".vector1", *along, type="double3")
    cmds.connectAttr(way + ".output3D", swing + ".vector2")

    # `bone` has its Y axis along the limb, `turn` turns about it.
    z = norm(cross([1.0, 0.0, 0.0] if abs(along[0]) < 0.8 else [0.0, 0.0, 1.0], along))
    bone_rows = [norm(cross(along, z)), along, z]
    bone = cmds.group(empty=True, name=unique_name(prefix + "_bone"), parent=aim)
    cmds.setAttr(bone + ".rotate", *euler_xyz(bone_rows), type="double3")
    bone = cmds.ls(bone, long=True)[0]
    turn = cmds.group(empty=True, name=unique_name(prefix + "_turnFrame"), parent=bone)
    turn = cmds.ls(turn, long=True)[0]
    cmds.connectAttr(swing + ".euler", aim + ".rotate")
    if not with_turn:
        return turn

    zero = [0.0, 0.0, 0.0]
    now = mat_mul(rot3(world_matrix(target)), transpose3(parent_rows))
    turned = matrix("turnFrom", flat(compose(mat_mul(bone_rows, transpose3(now)), zero)), target + ".worldMatrix[0]",
                    aim + ".parentInverseMatrix[0]", flat(compose(transpose3(bone_rows), zero)))
    # Quaternion (y, w) -> cosine and sine of the turn: w2 - y2 and 2wy. No arc functions, so no jump anywhere.
    parts = node("multiplyDivide", "turnParts")
    for axis, a, b in (("X", "W", "W"), ("Y", "Y", "Y"), ("Z", "W", "Y")):
        cmds.connectAttr(turned + ".outputQuat" + a, parts + ".input1" + axis)
        cmds.connectAttr(turned + ".outputQuat" + b, parts + ".input2" + axis)
    rows = node("plusMinusAverage", "turnRows")  # x: w2 - y2, z: 2wy
    minus = node("multiplyDivide", "turnMinus")
    cmds.connectAttr(parts + ".outputY", minus + ".input1X")
    cmds.setAttr(minus + ".input2X", -1.0)
    cmds.connectAttr(parts + ".outputX", rows + ".input3D[0].input3Dx")
    cmds.connectAttr(minus + ".outputX", rows + ".input3D[1].input3Dx")
    for i in (0, 1):
        cmds.connectAttr(parts + ".outputZ", rows + ".input3D[{}].input3Dz".format(i))
    back = node("multiplyDivide", "turnBack")
    cmds.connectAttr(rows + ".output3Dz", back + ".input1X")
    cmds.setAttr(back + ".input2X", -1.0)
    frame = node("fourByFourMatrix", "turnMatrix")
    for slot, plug in (("in00", rows + ".output3Dx"), ("in02", back + ".outputX"),
                       ("in20", rows + ".output3Dz"), ("in22", rows + ".output3Dx")):
        cmds.connectAttr(plug, frame + "." + slot)
    out = node("decomposeMatrix", "turn")
    cmds.connectAttr(frame + ".output", out + ".inputMatrix")
    cmds.connectAttr(out + ".outputRotate", turn + ".rotate")
    return turn


@undoable
@paused()
def add_pv_follow(switch_ctrl, default=None):
    """Add pole-vector Follow to an existing FK/IK limb rig (no-op if present)."""
    if not switch_ctrl or not cmds.objExists(switch_ctrl + ".rtFkIkSwitch"):
        raise RuntimeError("Select an FK/IK switch controller.")
    if has_pv_follow(switch_ctrl):
        return False
    pv = _get_meta_attr(switch_ctrl, "rtPvCtrl")
    ik_ctrl = _get_meta_attr(switch_ctrl, "rtIkCtrl")
    ik_joints = [j for j in _get_meta_attr(switch_ctrl, "rtIkJoints").split(",") if j and cmds.objExists(j)]
    if not (pv and cmds.objExists(pv) and ik_ctrl and cmds.objExists(ik_ctrl) and len(ik_joints) >= 3):
        raise RuntimeError("Switch metadata is incomplete (PV / IK ctrl / IK joints).")
    chains = _get_meta_attr(switch_ctrl, "rtChainsGrp")
    chains = chains if chains and cmds.objExists(chains) else parent_of(ik_joints[0])
    root = _get_meta_attr(switch_ctrl, "rtRootGrp")
    cons_grp = None
    if root and cmds.objExists(root):
        kids = cmds.listRelatives(root, children=True, type="transform", fullPath=True) or []
        cons = [k for k in kids if short_name(k).endswith("_constraints_grp") or "_constraints_grp" in short_name(k)]
        cons_grp = cons[0] if cons else None
    kind = _get_meta_attr(switch_ctrl, "rtKind", "leg")
    limb = _get_meta_attr(switch_ctrl, "rtLimbName") or short_name(switch_ctrl)
    new_pv = _setup_pv_follow(limb, kind, pv, ik_ctrl, chains, cons_grp,
                              world_pos(ik_joints[0]), world_pos(ik_joints[2]), default=default)
    _add_meta_attr(switch_ctrl, "rtPvCtrl", new_pv)
    return True


@undoable
@paused()
def remove_pv_follow(switch_ctrl):
    pv = _get_meta_attr(switch_ctrl, "rtPvCtrl")
    if not has_pv_follow(switch_ctrl):
        return False
    nodes = [n for n in _get_meta_attr(pv, PV_FOLLOW_META).split(",") if n and cmds.objExists(n)]
    space = nodes[-1] if nodes and "_PV_space" in short_name(nodes[-1]) else None
    keep = world_pos(pv)
    for goal in [n for n in nodes if "_PV_goal" in short_name(n)]:
        for source, plug in _pole_wires(goal):
            cmds.connectAttr(pv + "." + source.split(".", 1)[1], plug, force=True)
    pv_off = parent_of(pv)
    if space and pv_off and parent_of(space):
        pv_off = cmds.parent(pv_off, parent_of(space))[0]
        pv = cmds.ls(pv_off + "|" + short_name(pv), long=True)[0]
    cmds.delete([n for n in nodes if cmds.objExists(n)])
    for a in ("Follow", KNEE_GUARD, PV_FOLLOW_META):
        if cmds.attributeQuery(a, node=pv, exists=True):
            cmds.deleteAttr(pv, attribute=a)
    cmds.xform(pv, ws=True, t=keep)
    _add_meta_attr(switch_ctrl, "rtPvCtrl", pv)
    return True


# ---------------------------------------------------------------------------
# Full FK/IK Limb Switch Builder (Seamless Adoption of Orient+FK Controls)
# ---------------------------------------------------------------------------
@undoable
@sort_after
@paused()
@in_root_namespace
def build_fkik_limb(
    start_joint,
    mid_joint,
    end_joint,
    ball_joint="",
    limb_name="",
    kind="leg",
    ctrl_size=1.0,
    include_ball_roll=True,
    disconnect_existing=True,
    adopt_existing_fk=True,
    default_ik=True,
    reuse_existing_fk=True,
    ik_follow_parent=True,
    ik_space="root",
    squash_stretch=False,
    auto_stretch_default=1.0,
    pv_follow=True,
    parent=None,
):
    """Build a complete FK/IK switching limb rig integrated with Orient+FK controls.

    `ik_space` decides what the IK foot/hand + pole-vector group follows:
      'root' (default) the skeleton root, 'parent' the limb parent (Hips), 'world' nothing.
    `ik_follow_parent=False` is kept for backward compatibility and forces 'world'.
    `squash_stretch=True` adds IK auto-stretch, FK Length and volume preservation.
    `parent` creates the rig group under that transform (e.g. a biped Main control).
    `pv_follow=True` lets the pole vector follow the foot (leg, Follow=1) / arm direction
    (arm, Follow=0 by default) through a blendable `Follow` attribute on the PV control.
    """
    if not ik_follow_parent:
        ik_space = "world"
    for label, j in (("Start", start_joint), ("Mid", mid_joint), ("End", end_joint)):
        if not j or not cmds.objExists(j) or cmds.nodeType(j) != "joint":
            raise RuntimeError("Invalid {} joint: '{}'".format(label, j))

    s_j = cmds.ls(start_joint, long=True)[0]
    m_j = cmds.ls(mid_joint, long=True)[0]
    e_j = cmds.ls(end_joint, long=True)[0]
    b_j = cmds.ls(ball_joint, long=True)[0] if (ball_joint and cmds.objExists(ball_joint)) else ""
    if not _valid_limb_chain(s_j, m_j, e_j):
        raise RuntimeError(
            "Invalid limb hierarchy. Expected Mid to be a descendant of Start and "
            "End to be a descendant of Mid. Check the selected joint order."
        )
    if b_j and _joint_distance_to_ancestor(b_j, e_j) is None:
        raise RuntimeError("Ball/Toe joint must be a descendant of the End (Foot/Hand) joint.")
    bind_joints = [s_j, m_j, e_j] + ([b_j] if b_j else [])

    # Step 0: Existing Orient+FK controls.
    #  - reuse (default): the user's own FK controls become the rig's FK side as-is;
    #    no new FK controls are created.
    #  - adopt (fallback when they can't be reused): retire them and rebuild with their shapes.
    reuse_map, reuse_driven = _find_reusable_fk_controls(bind_joints) if reuse_existing_fk else ({}, {})
    adopted_shapes = {}
    if not reuse_map and adopt_existing_fk:
        adopted_shapes = _capture_and_retire_old_fk_controls(bind_joints)

    p_start = world_pos(s_j)
    p_mid = world_pos(m_j)
    p_end = world_pos(e_j)
    side_sign = character.side_sign(s_j)
    if kind == "leg":
        character.fix_meshes(character.bones_of(e_j))  # the shoe is measured from the mesh

    if not limb_name:
        limb_name = short_name(s_j) + "_FKIK"

    side_rgb = side_colors.LEFT if side_sign >= 0 else side_colors.RIGHT
    fk_rgb = side_colors.SOFT["L" if side_sign >= 0 else "R"]
    sw_rgb = (1.0, 0.90, 0.20)

    limb_len = max(dist(p_start, p_mid) + dist(p_mid, p_end), 1e-3)
    base_rad = limb_len * 0.11 * ctrl_size
    unit = char_unit(e_j)

    root_grp = cmds.group(empty=True, name=unique_name(limb_name + "_RIG_grp"))
    if parent and cmds.objExists(parent):
        # Build in place: every long path stored in the switch metadata stays valid.
        root_grp = cmds.parent(root_grp, parent, relative=True)[0]
    root_grp = cmds.ls(root_grp, long=True)[0]
    fk_grp = cmds.group(empty=True, name=unique_name(limb_name + "_FK_ctrls_grp"), parent=root_grp)
    ik_grp = cmds.group(empty=True, name=unique_name(limb_name + "_IK_ctrls_grp"), parent=root_grp)
    sys_grp = cmds.group(empty=True, name=unique_name(limb_name + "_SYS_grp"), parent=root_grp)
    cons_grp = cmds.group(empty=True, name=unique_name(limb_name + "_constraints_grp"), parent=root_grp)
    cmds.setAttr(sys_grp + ".visibility", 0)
    cmds.setAttr(cons_grp + ".visibility", 0)
    set_outliner_color(root_grp, (0.35, 0.78, 1.0))

    driver_parent = parent_of(s_j)

    # The IK controls follow a character space so moving the character carries the
    # feet/hands. Default is the skeleton root: following the limb parent (Hips)
    # made the planted IK feet swing whenever the pelvis was rotated.
    ik_root_follow_constraint = None
    ik_space_target = resolve_ik_space_target(s_j, ik_space)
    if ik_space_target:
        ik_root_follow_constraint = cmds.parentConstraint(
            ik_space_target, ik_grp, maintainOffset=True
        )[0]

    chains_grp = cmds.group(empty=True, name=unique_name(limb_name + "_chains_grp"), parent=sys_grp)
    cmds.xform(chains_grp, ws=True, t=p_start)
    if driver_parent:
        c = cmds.parentConstraint(driver_parent, chains_grp, maintainOffset=True)[0]
        cmds.parent(c, cons_grp)

    fk_joints = _make_clean_chain(bind_joints, "FK_jnt", chains_grp)
    ik_joints = _make_clean_chain(bind_joints, "IK_jnt", chains_grp)

    use_ball_roll = (kind == "leg") and bool(include_ball_roll)
    ik_ball_jnt = None
    ik_toe_tip = None
    foot_contact = None
    if use_ball_roll:
        if len(ik_joints) >= 4:
            ik_ball_jnt = ik_joints[3]
            p_ball = world_pos(ik_ball_jnt)
        else:
            p_ball = [p_end[0], max(p_end[1] * 0.4, 2.0 * unit), p_end[2] + max(limb_len * 0.12, 6.0 * unit)]
            cmds.select(clear=True)
            ik_ball_jnt = cmds.joint(name=unique_name(limb_name + "_IK_ball_jnt"), position=p_ball)
            ik_ball_jnt = cmds.parent(ik_ball_jnt, ik_joints[2])[0]
            ik_ball_jnt = cmds.ls(ik_ball_jnt, long=True)[0]

        foot_len = max(dist([p_end[0], 0.0, p_end[2]], [p_ball[0], 0.0, p_ball[2]]), 5.0 * unit)
        p_toe_est = _estimate_toe_tip(p_end, p_ball, foot_len, b_j)
        foot_contact = _detect_foot_contact_points(
            e_j, b_j, p_end, p_ball, p_toe_est, side_sign=side_sign
        )
        from .motion import guide_contact
        guide_contact(e_j, foot_contact)
        p_toe = (
            [foot_contact["p_toe_piv"][0], p_ball[1], foot_contact["p_toe_piv"][2]]
            if foot_contact["from_mesh"]
            else p_toe_est
        )
        cmds.select(clear=True)
        ik_toe_tip = cmds.joint(name=unique_name(limb_name + "_IK_toeTip_jnt"), position=p_toe)
        ik_toe_tip = cmds.parent(ik_toe_tip, ik_ball_jnt)[0]
        ik_toe_tip = cmds.ls(ik_toe_tip, long=True)[0]

    # 1. FK Controls Hierarchy (adopting user's existing Orient+FK shapes when present!)
    fk_ctrls = []
    prev_fk_ctrl = None
    for idx_j, (bj, fj) in enumerate(zip(bind_joints, fk_joints)):
        if bj in reuse_map:
            # Reuse the existing control: it now drives the FK joint instead of the
            # bind joint (the bind joint is blended FK/IK below).
            ctrl_long = reuse_map[bj]
            _remove_control_constraints(ctrl_long, reuse_driven[bj])
            _add_meta_attr(ctrl_long, "rtFkIkMember", limb_name)
            pc = cmds.parentConstraint(ctrl_long, fj, maintainOffset=True)[0]
            cmds.parent(pc, cons_grp)
            fk_ctrls.append(ctrl_long)
            prev_fk_ctrl = ctrl_long
            continue
        rad = base_rad * (0.75 if idx_j >= 2 else 1.0)
        normal = "Y" if kind == "leg" else "X"
        c_name = unique_name(short_name(bj) + "_FK_ctrl")
        ctrl = make_curve("Circle", normal=normal, radius=rad, name=c_name)
        set_curve_color(ctrl, fk_rgb)
        set_curve_width(ctrl, 2.0)
        off = cmds.group(empty=True, name=c_name + "_offset")
        cmds.matchTransform(off, fj, position=True, rotation=True)
        ctrl = cmds.parent(ctrl, off, relative=True)[0]
        dest = prev_fk_ctrl if prev_fk_ctrl else fk_grp
        off = cmds.parent(off, dest)[0]
        if prev_fk_ctrl is None and driver_parent:
            pc = cmds.parentConstraint(driver_parent, off, maintainOffset=True)[0]
            cmds.parent(pc, cons_grp)
        ctrl_long = cmds.ls(off + "|" + short_name(ctrl), long=True)[0]

        if bj in adopted_shapes:
            _apply_adopted_shape(ctrl_long, adopted_shapes[bj])

        _add_meta_attr(ctrl_long, "rtFkIkMember", limb_name)
        pc = cmds.parentConstraint(ctrl_long, fj, maintainOffset=True)[0]
        cmds.parent(pc, cons_grp)
        _lock_hide(ctrl_long, ("scaleX", "scaleY", "scaleZ", "visibility"))
        fk_ctrls.append(ctrl_long)
        prev_fk_ctrl = ctrl_long

    if reuse_map:
        _detach_non_limb_children(fk_ctrls, bind_joints, reuse_map)

    # 2. IK Handle + Pole Vector + IK Control
    root_space = resolve_ik_space_target(s_j, "root")
    front = _facing(p_start, p_end, kind, side_sign, ball=world_pos(b_j) if b_j else None,
                    body=world_pos(driver_parent) if driver_parent else None,
                    root_rows=rot3(world_matrix(root_space)) if root_space else None)
    pv_pos = _compute_pole_vector_pos(p_start, p_mid, p_end, kind=kind, forward=front)
    _align_ik_chain_to_pv_plane(ik_joints, bind_joints, pv_pos)
    _set_ik_preferred_angle(ik_joints, pv_pos)
    ik_handle = cmds.ikHandle(
        name=unique_name(limb_name + "_ikHandle"),
        startJoint=ik_joints[0],
        endEffector=ik_joints[2],
        solver="ikRPsolver",
    )[0]
    cmds.setAttr(ik_handle + ".visibility", 0)

    pv_ctrl = make_curve(
        "Diamond", normal="Z", radius=base_rad * 0.45, name=unique_name(limb_name + "_PV_ctrl")
    )
    set_curve_color(pv_ctrl, side_rgb)
    set_curve_width(pv_ctrl, 2.0)
    pv_off = cmds.group(empty=True, name=short_name(pv_ctrl) + "_offset", parent=ik_grp)
    cmds.xform(pv_off, ws=True, t=pv_pos)
    pv_ctrl = cmds.parent(pv_ctrl, pv_off, relative=True)[0]
    pv_ctrl_long = cmds.ls(pv_ctrl, long=True)[0]
    _add_meta_attr(pv_ctrl_long, "rtFkIkMember", limb_name)
    _lock_hide(
        pv_ctrl_long,
        ("rotateX", "rotateY", "rotateZ", "scaleX", "scaleY", "scaleZ", "visibility"),
    )
    cmds.addAttr(pv_ctrl_long, ln="PoleDistance", at="double", min=.05, max=10, dv=1)
    cmds.setAttr(pv_ctrl_long+".PoleDistance", channelBox=True)
    cmds.addAttr(pv_ctrl_long, ln="PoleTwist", at="doubleAngle", k=True)
    cmds.connectAttr(pv_ctrl_long+".PoleTwist",ik_handle+".twist")
    pvc = cmds.poleVectorConstraint(pv_ctrl_long, ik_handle)[0]
    cmds.parent(pvc, cons_grp)
    _add_guide_line(pv_ctrl_long, ik_joints[1], limb_name + "_PV_guide", ik_grp)

    if use_ball_roll:
        p_ball = world_pos(ik_ball_jnt)
        foot_len = foot_contact["foot_len"] if foot_contact else max(
            dist([p_end[0], 0.0, p_end[2]], [p_ball[0], 0.0, p_ball[2]]), 5.0 * unit
        )
        ground_y = foot_contact["ground_y"] if foot_contact else 0.0
        ik_ctrl = _make_foot_box(p_end, foot_contact, ctrl_size, unique_name(limb_name + "_IK_ctrl"))
        ik_off = cmds.group(empty=True, name=short_name(ik_ctrl) + "_offset", parent=ik_grp)
        cmds.xform(ik_off, ws=True, t=[p_end[0], ground_y, p_end[2]])
        ik_ctrl = cmds.parent(ik_ctrl, ik_off, relative=True)[0]
        ik_ctrl_long = cmds.ls(ik_ctrl, long=True)[0]
        set_curve_color(ik_ctrl_long, side_rgb)
        set_curve_width(ik_ctrl_long, 2.5)
        _add_meta_attr(ik_ctrl_long, "rtFkIkMember", limb_name)
        _lock_hide(ik_ctrl_long, ("scaleX", "scaleY", "scaleZ", "visibility"))

        rf = _setup_reverse_foot(
            prefix=limb_name,
            foot_ctrl=ik_ctrl_long,
            leg_ik_handle=ik_handle,
            ik_ankle=ik_joints[2],
            ik_ball=ik_ball_jnt,
            ik_toe_tip=ik_toe_tip,
            side_sign=side_sign,
            ik_handle_parent=chains_grp,
            cons_grp=cons_grp,
            bind_ankle=e_j,
            bind_ball=b_j,
            contact=foot_contact,
        )
        ik_handle = rf["leg_ik_handle"]
        from .motion import delete_guides
        delete_guides(e_j)
    else:
        ik_ctrl = make_curve(
            "Cube",
            normal="X",
            radius=base_rad * 0.75,
            name=unique_name(limb_name + "_IK_ctrl"),
        )
        ik_off = cmds.group(empty=True, name=short_name(ik_ctrl) + "_offset", parent=ik_grp)
        cmds.matchTransform(ik_off, ik_joints[2], position=True, rotation=True)
        ik_ctrl = cmds.parent(ik_ctrl, ik_off, relative=True)[0]
        ik_ctrl_long = cmds.ls(ik_ctrl, long=True)[0]
        set_curve_color(ik_ctrl_long, side_rgb)
        set_curve_width(ik_ctrl_long, 2.5)
        _add_meta_attr(ik_ctrl_long, "rtFkIkMember", limb_name)
        _lock_hide(ik_ctrl_long, ("scaleX", "scaleY", "scaleZ", "visibility"))
        ik_handle = _attach_ik_handle_no_flip(
            limb_name,
            ik_handle,
            target_parent=ik_ctrl_long,
            safe_parent=chains_grp,
            cons_grp=cons_grp,
        )
        oc = cmds.orientConstraint(ik_ctrl_long, ik_joints[2], maintainOffset=True)[0]
        cmds.parent(oc, cons_grp)

    # 3. FK/IK Switch Controller
    sw_ctrl = make_curve(
        "Cross", normal="Z", radius=base_rad * 0.45, name=unique_name(limb_name + "_Switch_ctrl")
    )
    set_curve_color(sw_ctrl, sw_rgb)
    set_curve_width(sw_ctrl, 2.2)
    sw_off = cmds.group(empty=True, name=short_name(sw_ctrl) + "_offset", parent=root_grp)
    sw_pos = [p_end[0] + side_sign * base_rad * 1.4, p_end[1] + base_rad * 0.5, p_end[2]]
    cmds.xform(sw_off, ws=True, t=sw_pos)
    sw_ctrl = cmds.parent(sw_ctrl, sw_off, relative=True)[0]
    sw_ctrl_long = cmds.ls(sw_ctrl, long=True)[0]
    _lock_hide(
        sw_ctrl_long,
        (
            "translateX", "translateY", "translateZ",
            "rotateX", "rotateY", "rotateZ",
            "scaleX", "scaleY", "scaleZ", "visibility",
        ),
    )
    sw_pc = cmds.parentConstraint(e_j, sw_off, maintainOffset=True)[0]
    cmds.parent(sw_pc, cons_grp)

    cmds.addAttr(
        sw_ctrl_long,
        longName="FK_IK_Blend",
        niceName="FK / IK Blend",
        attributeType="double",
        minValue=0.0,
        maxValue=1.0,
        defaultValue=1.0 if default_ik else 0.0,
        keyable=True,
    )
    cmds.addAttr(
        sw_ctrl_long,
        longName="AutoHideControls",
        attributeType="bool",
        defaultValue=True,
        keyable=True,
    )

    rev = cmds.createNode("reverse", name=unique_name(limb_name + "_fkik_rev"))
    cmds.connectAttr(sw_ctrl_long + ".FK_IK_Blend", rev + ".inputX", force=True)

    fk_cond = cmds.createNode("condition", name=unique_name(limb_name + "_fkVis_cond"))
    cmds.setAttr(fk_cond + ".operation", 4)
    cmds.setAttr(fk_cond + ".secondTerm", 0.99)
    cmds.setAttr(fk_cond + ".colorIfTrueR", 1.0)
    cmds.setAttr(fk_cond + ".colorIfFalseR", 0.0)
    cmds.connectAttr(sw_ctrl_long + ".FK_IK_Blend", fk_cond + ".firstTerm", force=True)

    fk_auto = cmds.createNode("condition", name=unique_name(limb_name + "_fkAuto_cond"))
    cmds.setAttr(fk_auto + ".operation", 0)
    cmds.setAttr(fk_auto + ".secondTerm", 1.0)
    cmds.setAttr(fk_auto + ".colorIfFalseR", 1.0)
    cmds.connectAttr(sw_ctrl_long + ".AutoHideControls", fk_auto + ".firstTerm", force=True)
    cmds.connectAttr(fk_cond + ".outColorR", fk_auto + ".colorIfTrueR", force=True)
    cmds.connectAttr(fk_auto + ".outColorR", fk_grp + ".visibility", force=True)
    # Reused FK controls live outside fk_grp: auto-hide their curve shapes instead
    # (their transform visibility is locked by Orient+FK).
    for ctrl in reuse_map.values():
        for shp in cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", fullPath=True) or []:
            plug = shp + ".visibility"
            try:
                if not cmds.getAttr(plug, lock=True) and not cmds.listConnections(plug, source=True, destination=False):
                    cmds.connectAttr(fk_auto + ".outColorR", plug, force=True)
            except Exception:
                pass

    ik_cond = cmds.createNode("condition", name=unique_name(limb_name + "_ikVis_cond"))
    cmds.setAttr(ik_cond + ".operation", 2)
    cmds.setAttr(ik_cond + ".secondTerm", 0.01)
    cmds.setAttr(ik_cond + ".colorIfTrueR", 1.0)
    cmds.setAttr(ik_cond + ".colorIfFalseR", 0.0)
    cmds.connectAttr(sw_ctrl_long + ".FK_IK_Blend", ik_cond + ".firstTerm", force=True)

    ik_auto = cmds.createNode("condition", name=unique_name(limb_name + "_ikAuto_cond"))
    cmds.setAttr(ik_auto + ".operation", 0)
    cmds.setAttr(ik_auto + ".secondTerm", 1.0)
    cmds.setAttr(ik_auto + ".colorIfFalseR", 1.0)
    cmds.connectAttr(sw_ctrl_long + ".AutoHideControls", ik_auto + ".firstTerm", force=True)
    cmds.connectAttr(ik_cond + ".outColorR", ik_auto + ".colorIfTrueR", force=True)
    cmds.connectAttr(ik_auto + ".outColorR", ik_grp + ".visibility", force=True)

    # 4. Blend-Constrain Bind Joints to (FK, IK) chains
    # Use parentConstraint on Start and End (or all joints when squash_stretch is enabled),
    # and orientConstraint on Mid/Ball when not stretching so intermediate twist/elbow/knee
    # sockets NEVER detach or shrink from tiny rest-pose IK-plane differences.
    # End (ankle/wrist) also follows position so it stays exactly on the IK control even
    # when the IK knee had to be nudged (straight / hyperextended limbs).
    bone_cons = []
    for idx_j, (bj, fj, ij) in enumerate(zip(bind_joints, fk_joints, ik_joints)):
        if disconnect_existing:
            _disconnect_transform_drivers(bj)
        pin_end = idx_j == 2 and all(
            cmds.getAttr("{}.translate{}".format(bj, a), settable=True) for a in "XYZ")
        if idx_j == 0 or pin_end or squash_stretch:
            pc = cmds.parentConstraint(fj, ij, bj, maintainOffset=True)[0]
        else:
            pc = cmds.parentConstraint(fj, ij, bj, skipTranslate=("x", "y", "z"), maintainOffset=True)[0]
        cmds.setAttr(pc + ".interpType", 2)
        w_attrs = cmds.parentConstraint(pc, q=True, weightAliasList=True)
        cmds.connectAttr(rev + ".outputX", "{}.{}".format(pc, w_attrs[0]), force=True)
        cmds.connectAttr(sw_ctrl_long + ".FK_IK_Blend", "{}.{}".format(pc, w_attrs[1]), force=True)
        bone_cons.append(cmds.ls(cmds.parent(pc, cons_grp), long=True)[0])
    bone_twists = _add_bone_twists(limb_name, kind, pv_ctrl_long, bind_joints, fk_joints, ik_joints, bone_cons)

    # 4b. Upgrade any gimbal-flipping MMD Elbow/Knee helper Euler expressions to Quaternion Shortest
    _upgrade_mmd_mid_helper_expressions(s_j, m_j, cons_grp)
    smooth_append_rotations(bind_joints, cons_grp)

    # A reused control that drove a coincident joint (e.g. Thigh_MMD_L) no longer drives
    # it; that joint now follows the blended bind joint so anything hanging off the
    # other chain stays with the visible leg in both FK and IK.
    for bj, cj in reuse_driven.items():
        if cj == bj or not cmds.objExists(cj):
            continue
        if _is_descendant(bj, cj) or _is_descendant(cj, bj):
            continue  # constraining would create a cycle
        try:
            if disconnect_existing:
                _disconnect_transform_drivers(cj)
            fc = cmds.parentConstraint(bj, cj, maintainOffset=True)[0]
            cmds.parent(fc, cons_grp)
        except Exception as exc:
            cmds.warning("FK reuse: could not attach {} to {}: {}".format(short_name(cj), short_name(bj), exc))

    if pv_follow:
        try:
            pv_ctrl_long = _setup_pv_follow(
                limb_name, kind, pv_ctrl_long, ik_ctrl_long, cmds.ls(chains_grp, long=True)[0],
                cmds.ls(cons_grp, long=True)[0], p_start, p_end,
            )
        except Exception as exc:
            cmds.warning("PV Follow skipped on {}: {}".format(limb_name, exc))

    # Save full metadata on Switch Controller (including rtBindJoints so Orient+FK skips them!)
    _add_meta_attr(sw_ctrl_long, "rtFkIkSwitch", "1")
    _add_meta_attr(sw_ctrl_long, "rtLimbName", limb_name)
    _add_meta_attr(sw_ctrl_long, "rtKind", kind)
    _add_meta_attr(sw_ctrl_long, "rtRootGrp", root_grp)
    _add_meta_attr(sw_ctrl_long, "rtBindJoints", ",".join(bind_joints))
    _add_meta_attr(sw_ctrl_long, "rtFkCtrls", ",".join(fk_ctrls))
    _add_meta_attr(sw_ctrl_long, "rtFkJoints", ",".join(fk_joints))
    _add_meta_attr(sw_ctrl_long, "rtIkJoints", ",".join(ik_joints))
    _add_meta_attr(sw_ctrl_long, "rtIkCtrl", ik_ctrl_long)
    _add_meta_attr(sw_ctrl_long, "rtPvCtrl", pv_ctrl_long)
    _add_meta_attr(sw_ctrl_long, BONE_TWIST_META, bone_twists)
    _add_meta_attr(sw_ctrl_long, "rtHasBallRoll", "1" if use_ball_roll else "0")
    _add_meta_attr(sw_ctrl_long, "rtIKRootFollow", "1" if ik_root_follow_constraint else "0")
    _add_meta_attr(sw_ctrl_long, "rtIkSpace", ik_space if ik_space_target else "world")
    _add_meta_attr(sw_ctrl_long, "rtIkHandle", cmds.ls(ik_handle, long=True)[0])
    _add_meta_attr(sw_ctrl_long, "rtChainsGrp", cmds.ls(chains_grp, long=True)[0])
    _add_meta_attr(sw_ctrl_long, "rtIkGrp", cmds.ls(ik_grp, long=True)[0])

    stretch_info = None
    if squash_stretch:
        from . import squash_stretch as _ss

        stretch_info = _ss.add_limb_squash_stretch(
            sw_ctrl_long, auto_stretch_default=auto_stretch_default
        )

    cmds.select(sw_ctrl_long, replace=True)
    return {
        "root_grp": root_grp,
        "switch_ctrl": sw_ctrl_long,
        "fk_ctrls": fk_ctrls,
        "ik_ctrl": ik_ctrl_long,
        "pv_ctrl": pv_ctrl_long,
        "fk_joints": fk_joints,
        "ik_joints": ik_joints,
        "has_ball_roll": use_ball_roll,
        "ik_follows_parent": bool(ik_root_follow_constraint),
        "ik_space": ik_space if ik_space_target else "world",
        "adopted_fk_count": len(adopted_shapes),
        "reused_fk_count": len(reuse_map),
        "squash_stretch": stretch_info,
    }


# ---------------------------------------------------------------------------
# Discovery, Live Blend, and Seamless FK <-> IK Matching (Snap)
# ---------------------------------------------------------------------------
def _find_ik_ctrls_grp(sw):
    ik_grp = _get_meta_attr(sw, "rtIkGrp")
    if ik_grp and cmds.objExists(ik_grp):
        return cmds.ls(ik_grp, long=True)[0]
    root_grp = _get_meta_attr(sw, "rtRootGrp")
    if not root_grp or not cmds.objExists(root_grp):
        return None
    children = cmds.listRelatives(root_grp, children=True, type="transform", fullPath=True) or []
    ik_groups = [g for g in children if "_IK_ctrls_grp" in short_name(g)]
    return ik_groups[0] if len(ik_groups) == 1 else None


def find_hips_joint():
    """The waist / hips joint of the character (the one Hips_ctrl drives), or None."""
    from . import spine_rig

    waist = spine_rig.detect_spine().get("waist")
    return waist if waist and cmds.objExists(waist) else None


def _ik_grp_constraint(ik_grp):
    found = cmds.listConnections(ik_grp, source=True, destination=False, type="parentConstraint") or []
    return cmds.ls(found[0], long=True)[0] if found else None


@undoable
@paused()
def add_hips_follow(switch_ctrl, hips_joint=None, default=0.0):
    """Add a keyable FollowHips attribute (0..1) to one hand / foot IK control.

    0 = the IK space chosen at build time (Main / root / world), 1 = rides the hips. The pole
    vector lives in the same space, so it goes along. Returns the IK control, or None when
    the limb already has the attribute or already follows the hips anyway.
    """
    ik_grp = _find_ik_ctrls_grp(switch_ctrl)
    ik_ctrl = _get_meta_attr(switch_ctrl, "rtIkCtrl")
    hips = hips_joint or find_hips_joint()
    if not ik_grp or not ik_ctrl or not cmds.objExists(ik_ctrl):
        raise RuntimeError("Missing rig metadata on {}".format(short_name(switch_ctrl)))
    if not hips or not cmds.objExists(hips):
        raise RuntimeError("Hips joint not found.")
    if _get_meta_attr(switch_ctrl, HIPS_FOLLOW_META):
        return None
    if _get_meta_attr(switch_ctrl, "rtKind") == "arm":
        from . import spine_rig
        hips = spine_rig.hips_for_hands(hips)
    hips = cmds.ls(hips, long=True)[0]
    prefix = _get_meta_attr(switch_ctrl, "rtLimbName", short_name(switch_ctrl))

    created = []
    cons = _ik_grp_constraint(ik_grp)
    if cons:
        targets = cmds.ls(cmds.parentConstraint(cons, q=True, targetList=True) or [], long=True)
        if hips in targets:
            return None
    else:  # fixed in the world: a still group is the "0" side of the blend
        static = cmds.group(empty=True, name=unique_name(prefix + "_IK_static"), parent=parent_of(ik_grp))
        cmds.matchTransform(static, ik_grp, position=True, rotation=True)
        created.append(cmds.ls(static, long=True)[0])
        cons = cmds.parentConstraint(static, ik_grp, maintainOffset=True)[0]
        created.append(cmds.ls(cons, long=True)[0])
    cmds.parentConstraint(hips, ik_grp, maintainOffset=True)
    cons = _ik_grp_constraint(ik_grp)
    cmds.setAttr(cons + ".interpType", 2)
    w_base, w_hips = cmds.parentConstraint(cons, q=True, weightAliasList=True)

    if not cmds.attributeQuery("FollowHips", node=ik_ctrl, exists=True):
        cmds.addAttr(ik_ctrl, longName="FollowHips", niceName="Follow Hips", attributeType="double",
                     minValue=0.0, maxValue=1.0, defaultValue=float(default), keyable=True)
    rev = cmds.createNode("reverse", name=unique_name(prefix + "_IK_followHips_rev"))
    created.append(rev)
    base = cmds.ls(cmds.parentConstraint(cons, q=True, targetList=True)[0], long=True)[0]
    share = steady_share(prefix + "_IK", ik_ctrl + ".FollowHips", base, hips, created)
    cmds.connectAttr(share, rev + ".inputX", force=True)
    cmds.connectAttr(rev + ".outputX", "{}.{}".format(cons, w_base), force=True)
    cmds.connectAttr(share, "{}.{}".format(cons, w_hips), force=True)
    _add_meta_attr(switch_ctrl, HIPS_FOLLOW_META, hips)
    _add_meta_attr(switch_ctrl, HIPS_FOLLOW_META + "Nodes", ",".join(created))
    return ik_ctrl


def _hips_follow_base(switch_ctrl, ik_grp):
    """What the IK controls follow at FollowHips 0, or None when they are fixed in the world."""
    cons = _ik_grp_constraint(ik_grp)
    targets = cmds.parentConstraint(cons, q=True, targetList=True) if cons else None
    base = cmds.ls(targets[0], long=True)[0] if targets else None
    still = cmds.ls([n for n in _get_meta_attr(switch_ctrl, HIPS_FOLLOW_META + "Nodes").split(",") if n], long=True)
    return None if base in still else base


def _detach_hips_follow(switch_ctrl):
    """Take the hips out of the IK space again, keeping the FollowHips attribute and its keys.
    Returns the hips joint, or "" when the limb had no hips follow."""
    hips = _get_meta_attr(switch_ctrl, HIPS_FOLLOW_META)
    if not hips:
        return ""
    ik_grp = _find_ik_ctrls_grp(switch_ctrl)
    cons = _ik_grp_constraint(ik_grp) if ik_grp else None
    nodes = [n for n in _get_meta_attr(switch_ctrl, HIPS_FOLLOW_META + "Nodes").split(",")
             if n and cmds.objExists(n)]
    if nodes:
        cmds.delete(nodes)
    if cons and cmds.objExists(cons):
        base = cmds.parentConstraint(cons, q=True, weightAliasList=True)[0]
        if cmds.objExists(hips):
            cmds.parentConstraint(hips, ik_grp, edit=True, remove=True)
        cmds.setAttr("{}.{}".format(cons, base), 1.0)
    _add_meta_attr(switch_ctrl, HIPS_FOLLOW_META, "")
    return hips


@undoable
def add_hips_follow_all(arms=False, legs=False):
    """Give every FK/IK limb a FollowHips switch and set hands / feet to the requested state."""
    hips = find_hips_joint()
    if not hips:
        raise RuntimeError("Hips joint not found.")
    done, skipped = 0, []
    for sw in list_fkik_switches():
        try:
            add_hips_follow(sw["node"], hips)
            plug = _get_meta_attr(sw["node"], "rtIkCtrl") + ".FollowHips"
            if not cmds.objExists(plug):
                skipped.append(sw["short"])
                continue
            cmds.setAttr(plug, 1.0 if (arms if sw["kind"] == "arm" else legs) else 0.0)
            done += 1
        except Exception as exc:
            skipped.append("{}: {}".format(sw["short"], exc))
    return done, skipped


@contextlib.contextmanager
def _controls_at_rest(held):
    """Move the controls to 0 for the block, then put the values back and `held` controls where they were.

    A space measured in a pose would keep that pose as its zero: zeroing the controls later would not
    bring the rest pose back. Animated controls cannot be moved, so there the pose is measured as it is.
    """
    from . import organizer

    values, keyed = {}, False
    for ctrl in organizer.list_all_controllers():
        for attr in ("tx", "ty", "tz", "rx", "ry", "rz"):
            plug = "{}.{}".format(ctrl, attr)
            if cmds.listConnections(plug, source=True, destination=False, type="animCurve"):
                keyed = True
            elif cmds.getAttr(plug, settable=True) and abs(cmds.getAttr(plug)) > 1e-9:
                values[plug] = cmds.getAttr(plug)
    if keyed or not values:
        yield
        return
    where = [(c, cmds.xform(c, q=True, ws=True, t=True), cmds.xform(c, q=True, ws=True, ro=True),
              [(h, om.MMatrix(cmds.getAttr(h + ".worldMatrix[0]"))) for h in cmds.listRelatives(
                  c, allDescendents=True, type="transform", fullPath=True) or [] if "_ikh_target" in short_name(h)]) for c in held]
    for plug in values:
        cmds.setAttr(plug, 0.0)
    try:
        yield
    finally:
        for plug, value in values.items():
            cmds.setAttr(plug, value)
        for ctrl, pos, rot, goal in where:
            cmds.xform(ctrl, ws=True, t=pos)
            if not all(cmds.getAttr("{}.{}".format(ctrl, a), settable=True) for a in ("rx", "ry", "rz")):
                continue
            cmds.xform(ctrl, ws=True, ro=rot)
            # FootRoll turns the foot about the floor of the space, and that floor may be tilted now.
            for ankle, want in goal:
                for _ in range(12):
                    now = om.MMatrix(cmds.getAttr(ankle + ".worldMatrix[0]"))
                    if now.isEquivalent(want, 1e-5):
                        break
                    put = om.MMatrix(cmds.getAttr(ctrl + ".worldMatrix[0]")) * now.inverse() * want
                    turn = om.MTransformationMatrix(put).rotation(asQuaternion=True).asEulerRotation()
                    turn.reorderIt(cmds.getAttr(ctrl + ".rotateOrder"))
                    cmds.xform(ctrl, ws=True, t=[put[12], put[13], put[14]])
                    cmds.xform(ctrl, ws=True, ro=[math.degrees(v) for v in turn])


@undoable
@paused()
def repair_ik_root_follow(switch_ctrl=None, space="root", replace_existing=False):
    """Set (or repair) which space the IK controls of existing FK/IK rigs follow.

    Adds a maintain-offset parentConstraint from the space target (see
    `resolve_ik_space_target`) to the rig's *_IK_ctrls_grp. The current pose is
    kept, zeroed controls still give the rest pose, and the bind skeleton is not touched.
    With `replace_existing=True` an existing follow constraint is swapped for the
    requested space (e.g. move v3.5 rigs from Hips-follow to Root-follow).
    """
    if switch_ctrl:
        switches = [switch_ctrl] if cmds.objExists(switch_ctrl) else []
    else:
        switches = character.having("rtFkIkSwitch")

    report = {"repaired": [], "already_ok": [], "skipped": [], "errors": []}
    held = [n for sw in switches for n in (_get_meta_attr(sw, "rtIkCtrl"), _get_meta_attr(sw, "rtPvCtrl"))
            if n and cmds.objExists(n)]
    with _controls_at_rest(held):
        for sw in switches:
            hips, place = "", None
            try:
                bind_joints = [
                    j for j in _get_meta_attr(sw, "rtBindJoints").split(",")
                    if j and cmds.objExists(j)
                ]
                if not bind_joints:
                    report["skipped"].append((short_name(sw), "Missing rig metadata"))
                    continue
                ik_grp = _find_ik_ctrls_grp(sw)
                if not ik_grp:
                    report["skipped"].append((short_name(sw), "Could not identify unique IK controls group"))
                    continue

                target = resolve_ik_space_target(bind_joints[0], space)
                if space == "parent":
                    from .arm_follow import make_way
                    if not make_way(sw):  # the hand steers the shoulder, so it cannot hang on it
                        report["skipped"].append((short_name(sw), "AutoShoulder is in use on this arm"))
                        continue
                if _get_meta_attr(sw, HIPS_FOLLOW_META):
                    if _hips_follow_base(sw, ik_grp) == (cmds.ls(target, long=True)[0] if target else None):
                        report["already_ok"].append(short_name(sw))
                        _add_meta_attr(sw, "rtIkSpace", space)
                        continue
                    # FollowHips may hold the controls somewhere else than the old space alone would.
                    place = cmds.xform(ik_grp, query=True, worldSpace=True, matrix=True)
                hips = _detach_hips_follow(sw)  # put back below, on top of the new space
                if not hips and cmds.objExists(_get_meta_attr(sw, "rtIkCtrl") + ".FollowHips"):
                    hips = _get_meta_attr(sw, HIPS_FOLLOW_META + "Paused")  # the last space was the hips themselves
                constraints = list(dict.fromkeys(cmds.listConnections(
                    ik_grp, source=True, destination=False, type="parentConstraint"
                ) or []))

                already = False
                for c in constraints:
                    try:
                        targets = cmds.parentConstraint(c, query=True, targetList=True) or []
                    except Exception:
                        targets = []
                    if target and short_name(target) in [short_name(t) for t in targets]:
                        already = True
                        break
                if already or (target is None and not constraints):
                    report["already_ok"].append(short_name(sw))
                    _add_meta_attr(sw, "rtIkSpace", space)
                    continue
                if constraints and not replace_existing:
                    report["skipped"].append(
                        (short_name(sw), "IK group already follows another space (use replace)")
                    )
                    continue

                for c in constraints:
                    if cmds.objExists(c):
                        cmds.delete(c)
                if place:
                    cmds.xform(ik_grp, worldSpace=True, matrix=place)
                if target:
                    cmds.parentConstraint(target, ik_grp, maintainOffset=True)
                _add_meta_attr(sw, "rtIKRootFollow", "1" if target else "0")
                _add_meta_attr(sw, "rtIkSpace", space if target else "world")
                report["repaired"].append(short_name(sw))
            except Exception as exc:
                report["errors"].append((short_name(sw), str(exc)))
            finally:
                if hips and cmds.objExists(hips):
                    # None: the new space is the hips, so there is nothing to blend until it changes again.
                    followed = add_hips_follow(sw, hips)
                    _add_meta_attr(sw, HIPS_FOLLOW_META + "Paused", "" if followed else hips)
    return report


def list_fkik_switches():
    out = []
    for n in character.having("rtFkIkSwitch"):
        blend = 0.0
        if cmds.attributeQuery("FK_IK_Blend", node=n, exists=True):
            blend = cmds.getAttr(n + ".FK_IK_Blend")
        out.append(
            {
                "node": n,
                "short": short_name(n),
                "limb_name": _get_meta_attr(n, "rtLimbName", short_name(n)),
                "kind": _get_meta_attr(n, "rtKind", "leg"),
                "blend": blend,
                "ik_ctrl": _get_meta_attr(n, "rtIkCtrl", ""),
                "has_ball_roll": _get_meta_attr(n, "rtHasBallRoll", "0") == "1",
            }
        )
    return out


def list_ball_roll_controls():
    return [{"node": n, "short": short_name(n)} for n in character.having("FootRoll")]


def set_fkik_blend(switch_ctrl, value):
    if not cmds.objExists(switch_ctrl + ".FK_IK_Blend"):
        raise RuntimeError("Switch controller does not exist.")
    cmds.setAttr(switch_ctrl + ".FK_IK_Blend", max(0.0, min(1.0, float(value))))


def _shoulder_held(snap):
    """An automatic shoulder must not move while the arm is matched."""
    @functools.wraps(snap)
    def run(switch_ctrl, *args, **kwargs):
        from .arm_follow import shoulder_held
        if not cmds.objExists(switch_ctrl):
            return snap(switch_ctrl, *args, **kwargs)
        with shoulder_held(switch_ctrl):
            return snap(switch_ctrl, *args, **kwargs)
    return run


def _set_ctrl_world_rotation(ctrl, rot_rows):
    loc = cmds.spaceLocator(name=unique_name("rtSnap_tmp_loc"))[0]
    try:
        cmds.xform(loc, ws=True, m=flat(compose(rot_rows, world_pos(ctrl))))
        cmds.matchTransform(ctrl, loc, position=False, rotation=True)
    finally:
        cmds.delete(loc)


def _match_fk_ctrl_rotation(ctrl, fk_joint, ik_joint, goal=None):
    # The FK joint follows its control with a constant offset (maintainOffset), so
    # C = Rel * F with Rel = C * F^T. Target C' = Rel * IK. This is exact for any
    # control orientation, including reused user-made Orient+FK controls.
    rel = mat_mul(rot3(world_matrix(ctrl)), transpose3(rot3(world_matrix(fk_joint))))
    _set_ctrl_world_rotation(ctrl, mat_mul(rel, goal or rot3(world_matrix(ik_joint))))


def _end_follows_position(switch_ctrl):
    """True when the bind ankle / wrist sits on the IK end joint (not rotation-only)."""
    bind = [j for j in _get_meta_attr(switch_ctrl, "rtBindJoints").split(",") if j and cmds.objExists(j)]
    return len(bind) >= 3 and bool(
        cmds.listConnections(bind[2] + ".translateX", source=True, destination=False))


def _reach_fk_end_to_ik(fk_ctrls, fk_joints, ik_joints):
    """Put the FK ankle / wrist exactly where the IK one is.

    A knee modelled straight or bent backward is nudged on the IK chain, so copying
    rotations leaves the FK end slightly off. Re-bend the FK knee until the hip-ankle
    distance matches, then swing the hip onto the target.
    """
    target = world_pos(ik_joints[2])
    hip, knee, end = fk_joints[:3]
    for _ in range(4):
        h, k, a = world_pos(hip), world_pos(knee), world_pos(end)
        if dist(a, target) < 1e-4:
            break
        upper, lower = sub(k, h), sub(a, k)
        l1, l2 = vlen(upper), vlen(lower)
        if l1 < 1e-6 or l2 < 1e-6:
            return
        axis = cross(norm(upper), norm(lower))
        if vlen(axis) < 1e-6:  # FK limb dead straight: bend the way the IK limb does
            p = [world_pos(j) for j in ik_joints[:3]]
            axis = cross(norm(sub(p[1], p[0])), norm(sub(p[2], p[1])))
        if vlen(axis) > 1e-7:
            d = dist(h, target)
            c = max(-1.0, min(1.0, (d * d - l1 * l1 - l2 * l2) / (2.0 * l1 * l2)))
            turn = math.degrees(math.acos(c)) - _limb_bend_angle(h, k, a)
            _set_ctrl_world_rotation(
                fk_ctrls[1], mat_mul(rot3(world_matrix(fk_ctrls[1])), _axis_angle_rows(axis, turn)))
        h, a = world_pos(hip), world_pos(end)
        now, goal = norm(sub(a, h)), norm(sub(target, h))
        swing = cross(now, goal)
        if vlen(swing) > 1e-7:
            turn = math.degrees(math.atan2(vlen(swing), dot(now, goal)))
            _set_ctrl_world_rotation(
                fk_ctrls[0], mat_mul(rot3(world_matrix(fk_ctrls[0])), _axis_angle_rows(swing, turn)))
    # Hand / foot (and toe) keep the IK orientation
    for ctrl, fj, ij in list(zip(fk_ctrls, fk_joints, ik_joints))[2:]:
        _match_fk_ctrl_rotation(ctrl, fj, ij)


@undoable
@_shoulder_held
def snap_fk_to_ik(switch_ctrl, set_blend_to_fk=True):
    if not cmds.objExists(switch_ctrl):
        raise RuntimeError("Switch controller not found.")
    fk_ctrls = [c for c in _get_meta_attr(switch_ctrl, "rtFkCtrls").split(",") if c and cmds.objExists(c)]
    ik_joints = [j for j in _get_meta_attr(switch_ctrl, "rtIkJoints").split(",") if j and cmds.objExists(j)]
    if len(fk_ctrls) < 3 or len(ik_joints) < 3:
        raise RuntimeError("Missing FK controls or IK joints metadata on switch.")

    # Match FK Length to the current IK stretch first (squash & stretch rigs), so the
    # FK chain has the same segment lengths before the rotations are matched.
    try:
        from . import squash_stretch as _ss

        _ss.match_fk_length_to_ik(switch_ctrl)
    except Exception:
        pass
    fk_joints = [j for j in _get_meta_attr(switch_ctrl, "rtFkJoints").split(",") if j and cmds.objExists(j)]
    if len(fk_joints) != len(fk_ctrls):
        fk_joints = []
    goals = ik_bone_rows(switch_ctrl, ik_joints)
    for i, (ctrl, ij) in enumerate(zip(fk_ctrls, ik_joints)):
        if not fk_joints:
            cmds.matchTransform(ctrl, ij, position=False, rotation=True)
            continue
        _match_fk_ctrl_rotation(ctrl, fk_joints[i], ij, goals[i])
    blend = switch_ctrl + ".FK_IK_Blend"
    before = cmds.getAttr(blend)
    if set_blend_to_fk:
        cmds.setAttr(blend, 0.0)
    if fk_joints and _end_follows_position(switch_ctrl):
        # Separate reused FK controls follow the bind joints, so measure in FK mode.
        if not set_blend_to_fk:
            cmds.setAttr(blend, 0.0)
        _reach_fk_end_to_ik(fk_ctrls, fk_joints, ik_joints)
        if not set_blend_to_fk:
            cmds.setAttr(blend, before)
    return len(fk_ctrls)


@undoable
@_shoulder_held
def snap_ik_to_fk(switch_ctrl, set_blend_to_ik=True):
    if not cmds.objExists(switch_ctrl):
        raise RuntimeError("Switch controller not found.")
    fk_joints = [j for j in _get_meta_attr(switch_ctrl, "rtFkJoints").split(",") if j and cmds.objExists(j)]
    ik_ctrl = _get_meta_attr(switch_ctrl, "rtIkCtrl")
    pv_ctrl = _get_meta_attr(switch_ctrl, "rtPvCtrl")
    has_br = _get_meta_attr(switch_ctrl, "rtHasBallRoll", "0") == "1"

    if len(fk_joints) < 3 or not cmds.objExists(ik_ctrl) or not cmds.objExists(pv_ctrl):
        raise RuntimeError("Missing FK joints or IK/PV controls metadata on switch.")

    if has_br:
        for a in ("FootRoll", "BallRoll", "ToeRoll", "ToeWiggle", "HeelRoll", "HeelTwist", "ToeTwist", "FootBank"):
            if cmds.attributeQuery(a, node=ik_ctrl, exists=True):
                try:
                    cmds.setAttr("{}.{}".format(ik_ctrl, a), 0.0)
                except Exception:
                    pass
        for pc in foot_pivot_controls(ik_ctrl):
            for a in ("rotateX", "rotateY", "rotateZ"):
                try:
                    cmds.setAttr("{}.{}".format(pc, a), 0.0)
                except Exception:
                    pass
        ik_joints =[j for j in _get_meta_attr(switch_ctrl, "rtIkJoints").split(",") if j and cmds.objExists(j)]
        if len(ik_joints) >= 3:
            # Rotation: with all roll attrs at 0 the IK ankle is rigid relative to the
            # foot control (A = Rel * C). Solve C so the IK ankle matches the FK ankle.
            # Previously only the position was matched, so the foot popped on switch.
            # The ankle points at the ball. While the control is out of the leg's reach it does so from the wrong
            # place and Rel is not the real one, so the rotation is measured again after each move.
            for _ in range(5):
                try:
                    a_cur = rot3(world_matrix(ik_joints[2]))
                    c_cur = rot3(world_matrix(ik_ctrl))
                    goal = rot3(world_matrix(fk_joints[2]))
                    if _ and max(abs(x - y) for r, g in zip(a_cur, goal) for x, y in zip(r, g)) < 1e-5:
                        break
                    rel = mat_mul(a_cur, transpose3(c_cur))
                    c_new = mat_mul(transpose3(rel), goal)
                    # Set rotation only (scale channels are locked on the IK control).
                    cmds.xform(ik_ctrl, ws=True, rotation=euler_xyz(c_new))
                except Exception:
                    pass
                # Position: the pivot sits on the ground, so translate by the ankle error.
                # Measure the IK target first: on a heel raised high the leg is stretched straight
                # for a moment, and the solved ankle would hide most of the distance.
                handle = _get_meta_attr(switch_ctrl, "rtIkHandle")
                if handle and cmds.objExists(handle):
                    delta = sub(world_pos(fk_joints[2]), world_pos(handle))
                    cmds.xform(ik_ctrl, ws=True, t=add(world_pos(ik_ctrl), delta))
                # A few passes absorb the small re-solve of the IK chain (soft IK, stretch).
                for _pass in range(8):
                    delta = sub(world_pos(fk_joints[2]), world_pos(ik_joints[2]))
                    if vlen(delta) < 1e-5:
                        break
                    cmds.xform(ik_ctrl, ws=True, t=add(world_pos(ik_ctrl), delta))
        else:
            cmds.matchTransform(ik_ctrl, fk_joints[2], position=True, rotation=False)
    else:
        cmds.matchTransform(ik_ctrl, fk_joints[2], position=True, rotation=True)

    from . import motion
    if cmds.objExists(pv_ctrl + ".PoleTwist"):
        cmds.setAttr(pv_ctrl + ".PoleTwist",0)
    pv_pos = motion.pole(switch_ctrl,[world_pos(j) for j in fk_joints[:3]])
    cmds.xform(pv_ctrl, ws=True, t=pv_pos)
    guard = cmds.getAttr(pv_ctrl + "." + KNEE_GUARD) if cmds.objExists(pv_ctrl + "." + KNEE_GUARD) else 0.0
    if guard and cmds.getAttr(pv_ctrl + "." + KNEE_GUARD, settable=True):
        # A pose with the knee to the back is kept as it is: there the guard would turn it.
        ik_knee = _get_meta_attr(switch_ctrl, "rtIkJoints").split(",")[1]
        cmds.setAttr(pv_ctrl + "." + KNEE_GUARD, 0.0)
        free = world_pos(ik_knee)
        cmds.setAttr(pv_ctrl + "." + KNEE_GUARD, guard)
        if dist(world_pos(ik_knee), free) > 1e-4 * max(dist(world_pos(fk_joints[0]), world_pos(fk_joints[2])), 1e-3):
            cmds.setAttr(pv_ctrl + "." + KNEE_GUARD, 0.0)
    _match_bone_twists(switch_ctrl, fk_joints, [j for j in _get_meta_attr(switch_ctrl, "rtIkJoints").split(",") if j])
    if has_br:
        motion.solve_toe(ik_ctrl,fk_joints,ik_joints)

    if set_blend_to_ik:
        cmds.setAttr(switch_ctrl + ".FK_IK_Blend", 1.0)
    return True
