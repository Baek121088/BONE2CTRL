# -*- coding: utf-8 -*-
"""Complete Advanced Skeleton 5 / 6 Preparation, AI Universal Mapper, FitSkeleton Validator & Wrist Repair.

Solves every PMX / VRM / custom-rig -> Advanced Skeleton wrist & arm deformation failure:
  1. `prepare_for_advanced_skeleton()`:
     - Maps built-in dictionaries (MMD JP/CN/Romaji, Mixamo, VRM/VRoid, UE4/UE5, BONE2CTRL Standard)
       AND optionally merges any user-edited table or AI-generated mapping so ANY character works.
     - Removes unskinned duplicate MMD leg/IK helpers and ALL conflicting MMD expressions.
     - Consolidates multi-segment arm/forearm twist sub-bones (`ElbowPart2..4` -> `ElbowPart1`,
       `ShoulderPart2..4` -> `ShoulderPart1`) with 0% weight loss.
     - Bakes any legacy non-zero bind `rotate` into `jointOrient` (bind-pose safe).
     - Restores `segmentScaleCompensate = 1` and optionally switches skins to Dual Quaternion.
     - Checks whether all critical AS core joints are present (warns to use AI Prompt if any are missing).
     - Generates & installs a scene-matched `MMD_AdvancedSkeleton.txt` preset.
  2. `build_as_prep_ai_prompt()` + `parse_as_prep_ai_json()` + `prepare_for_advanced_skeleton_with_ai_json()`:
     - Works on ANY character regardless of bone naming language/convention (custom indie, CN/KR/JP,
       Blender, Unity, VRChat, game rips, etc.) using a structured XML-delimited, persona-free prompt.
  3. `validate_and_fix_as_fitskeleton()`:
     - Runs AFTER NameMatcher snaps `FitSkeleton`, BEFORE `Build AdvancedSkeleton`.
     - Fixes dead-straight / hyperextended elbows, cleans FitSkeleton Wrist rotate, syncs `twistJoints`.
  4. `repair_built_as_wrist()`:
     - Runs AFTER `Build AdvancedSkeleton` (and NameMatcher Connect).
     - Deletes leftover MMD expressions, sets Shortest Quaternion (`interpType = 2`), connects
       frozen `ElbowPart1`, removes `ElbowPart1 -> Wrist` double-translate, enables Dual Quaternion.
"""

import json
import math
import re

from maya import cmds

from . import character
from . import bone_renamer
from .i18n import T
from .math_utils import (
    add,
    dist,
    dot,
    euler_xyz,
    flat,
    mat_mul,
    mul_s,
    norm,
    parent_of,
    rot3,
    short_name,
    sub,
    transpose3,
    undoable,
    unique_name,
    vlen,
    world_matrix,
    world_pos,
)

_CORE_ARM_TWIST_NAMES = (
    "Scapula_L", "Scapula_R",
    "Shoulder_L", "Shoulder_R",
    "ShoulderPart1_L", "ShoulderPart1_R",
    "Elbow_L", "Elbow_R",
    "ElbowPart1_L", "ElbowPart1_R",
    "Wrist_L", "Wrist_R",
)

_REQUIRED_AS_CORE_SLOTS = (
    "Root_M", "Spine1_M", "Chest_M", "Neck_M", "Head_M",
    "Shoulder_L", "Shoulder_R", "Elbow_L", "Elbow_R", "Wrist_L", "Wrist_R",
    "Hip_L", "Hip_R", "Knee_L", "Knee_R", "Ankle_L", "Ankle_R",
)


def _notify(progress, pct, text):
    if progress is not None:
        try:
            progress(int(pct), str(text))
        except Exception:
            pass


def _find_char_joint(short_target, records=None):
    """Find a non-AS character joint matching `short_target` (prefers NameMatcher:)."""
    recs = records if records is not None else bone_renamer.extract_scene_bones()
    nm_hit = None
    any_hit = None
    for r in recs:
        sn = r.get("short_name") or short_name(r["maya_name"])
        if sn == short_target:
            if r.get("namespace") == bone_renamer.DEFAULT_AS_NAMESPACE:
                nm_hit = r["long"]
            elif any_hit is None:
                any_hit = r["long"]
    return nm_hit or any_hit


def _count_scene_twist_joints(records=None):
    """Return `(shoulder_twists, elbow_twists)` present in the character skeleton."""
    recs = records if records is not None else bone_renamer.extract_scene_bones()
    shorts = {r.get("short_name") or short_name(r["maya_name"]) for r in recs}
    sh_cnt = sum(
        1 for idx in (1, 2, 3, 4)
        if f"ShoulderPart{idx}_L" in shorts or f"ShoulderPart{idx}_R" in shorts
    )
    el_cnt = sum(
        1 for idx in (1, 2, 3, 4)
        if f"ElbowPart{idx}_L" in shorts or f"ElbowPart{idx}_R" in shorts
    )
    return sh_cnt, el_cnt


def _missing_as_core_slots(records):
    shorts = {r.get("short_name") or short_name(r["maya_name"]) for r in records}
    return [slot for slot in _REQUIRED_AS_CORE_SLOTS if slot not in shorts]


def _switch_skins_dual_quaternion():
    """Upgrade Classic Linear (0) skinClusters to Dual Quaternion (1) to preserve wrist volume."""
    changed = 0
    for sc in cmds.ls(type="skinCluster") or []:
        if not any(character.owns(j) for j in character._influences(sc)):
            continue
        try:
            plug = sc + ".skinningMethod"
            if cmds.getAttr(plug, lock=True):
                continue
            if cmds.getAttr(plug) == 0:
                cmds.setAttr(plug, 1)
                changed += 1
        except Exception:
            pass
    return changed


def _restore_segment_scale_compensate(records):
    """Set `segmentScaleCompensate = 1` on character joints (fixes VRM scale leak)."""
    fixed = 0
    for r in records:
        j = r["long"]
        if not cmds.objExists(j):
            continue
        plug = j + ".segmentScaleCompensate"
        try:
            if cmds.attributeQuery("segmentScaleCompensate", node=j, exists=True):
                if not cmds.getAttr(plug, lock=True) and not cmds.listConnections(plug, s=True, d=False):
                    if cmds.getAttr(plug) == 0:
                        cmds.setAttr(plug, 1)
                        fixed += 1
        except Exception:
            pass
    return fixed


# ---------------------------------------------------------------------------
# Universal AI Prompt for Advanced Skeleton Prep (Persona-free · XML · Few-shot)
# ---------------------------------------------------------------------------
def build_as_prep_ai_prompt(
    records=None,
    namespace=bone_renamer.DEFAULT_AS_NAMESPACE,
    include_secondary=False,
    progress=None,
):
    """Build a single-shot modern prompt returning both `rename` and `cleanup` JSON for ANY character."""
    _notify(progress, 10, T("Scanning scene bones & expressions…"))
    if records is None:
        records = bone_renamer.extract_scene_bones(
            progress=(lambda p, m: _notify(progress, 10 + int(p * 0.5), m)) if progress else None
        )
    if not records:
        raise RuntimeError(T("No character joints found in the scene."))

    _notify(progress, 60, T("Building AI prompt…"))
    data = bone_renamer.extract_cleanup_scene_data(
        records,
        expressions_only=False,
        filter_secondary=(not include_secondary),
    )

    ns_clean = bone_renamer._sanitize_namespace(namespace) if namespace else ""
    ns_prefix = (ns_clean + ":") if ns_clean else ""
    ns_rule = (
        f'Prefix EVERY target bone name in `rename` with `{ns_prefix}` (e.g. `"{ns_prefix}Wrist_L"`).'
        if ns_prefix
        else 'Output clean base names without namespace prefix (e.g. `"Wrist_L"`). BONE2CTRL moves joints into `NameMatcher:` on apply.'
    )

    prompt = (
        "<task>\n"
        "Map an arbitrary Maya character skeleton (MMD/PMX, VRM, Mixamo, Unreal, Blender, or custom naming in any language) "
        "to exact Advanced Skeleton `biped.ma` / NameMatcher joint names, and produce a safe cleanup plan that removes "
        "conflicting expressions and consolidates multi-segment arm/wrist twist sub-bones without losing skin weights.\n"
        "</task>\n\n"
        "<rules>\n"
        "1. Output ONLY one valid JSON object matching <output_schema>. No prose, no markdown commentary outside the JSON.\n"
        f"2. {ns_rule}\n"
        "3. Every target value in `rename` must be unique, ASCII `[A-Za-z0-9_]` (plus optional namespace `:`), with no leading digit.\n"
        "4. Determine left/right strictly from world position `pos[0]` AND name cues:\n"
        "   - Character Left (+X, 左, hidari, L) -> suffix `_L`\n"
        "   - Character Right (-X, 右, migi, R) -> suffix `_R`\n"
        "   - Centerline (X ≈ 0) -> suffix `_M`\n"
        "   - Both `_L` and `_R` MUST be mapped completely (Advanced Skeleton FitSkeleton snaps to `_R`).\n"
        "5. Duplicate skinned vs unskinned leg chains (e.g. MMD D-bones `左足D`/`右足D` vs `左足`/`右足`):\n"
        "   - Inspect `skinned` and `weight_sum`. Assign `Hip_L/R`, `Knee_L/R`, `Ankle_L/R`, `Toes_L/R` to the actively skinned chain.\n"
        "   - Rename any unskinned duplicate leg bones to `Hip_MMD_L/R` etc. and list them (plus unskinned leg IK / cancel helpers) in `cleanup.delete_bones`.\n"
        "6. Arm/forearm multi-twist consolidation (prevents wrist mesh collapse under Advanced Skeleton):\n"
        "   - Map primary twist bones (`腕捩`/`upperarm_twist_01` -> `ShoulderPart1_L/R`, `手捩`/`lowerarm_twist_01` -> `ElbowPart1_L/R`).\n"
        "   - If extra sub-twist bones exist (`手捩1..3` / `腕捩1..3` / multiple forearm twist joints), transfer their weights in `cleanup.transfer_weights` onto `ElbowPart1_L/R` (or `Elbow_L/R`) / `ShoulderPart1_L/R` (or `Shoulder_L/R`), reparent any kept child (sleeve/cuff) in `cleanup.reparent`, and put the emptied sub-twist bones in `cleanup.delete_bones`.\n"
        "7. Conflicting expressions (`cleanup.delete_expressions`):\n"
        "   - Include all arm/forearm/wrist twist, elbow/knee/shoulder helper, leg D-bone/cancel, and eye-follow expressions.\n"
        "   - Keep secondary hair/skirt/cloth/breast physics expressions unless they reference a deleted bone.\n"
        "8. HARD SAFETY RULE: NEVER put any bone with `skinned: true` into `cleanup.delete_bones` unless its weights are first moved in `cleanup.transfer_weights`.\n"
        "9. If a bone is unknown or purely secondary (hair/cloth/prop), omit it from `rename` rather than inventing an invalid AS slot.\n"
        "10. In `cleanup`, reference bones by their **NEW** target names from `rename` (or current name if unchanged).\n"
        "</rules>\n\n"
        "<as_target_names>\n"
        f"- Center (_M): {ns_prefix}Root_M (waist/hips), {ns_prefix}Pelvis_M (MMD lower-body branch if separate), "
        f"{ns_prefix}Spine1_M, {ns_prefix}Spine2_M (optional 3rd spine), {ns_prefix}Chest_M, {ns_prefix}Neck_M, {ns_prefix}Head_M, {ns_prefix}Jaw_M\n"
        f"- Eyes: {ns_prefix}Eye_L, {ns_prefix}Eye_R\n"
        f"- Arms: {ns_prefix}Scapula_L/R, {ns_prefix}Shoulder_L/R, {ns_prefix}ShoulderPart1_L/R (if twist exists), "
        f"{ns_prefix}Elbow_L/R, {ns_prefix}ElbowPart1_L/R (if twist exists), {ns_prefix}Wrist_L/R\n"
        f"- Fingers (_L and _R): {ns_prefix}ThumbFinger1..3_L/R, {ns_prefix}IndexFinger1..3_L/R, "
        f"{ns_prefix}MiddleFinger1..3_L/R, {ns_prefix}RingFinger1..3_L/R, {ns_prefix}PinkyFinger1..3_L/R\n"
        f"- Legs (_L and _R): {ns_prefix}Hip_L/R, {ns_prefix}Knee_L/R, {ns_prefix}Ankle_L/R, {ns_prefix}Toes_L/R\n"
        "</as_target_names>\n\n"
        "<output_schema>\n"
        "{\n"
        '  "rename": {"old_maya_name": "Target_AS_Name"},\n'
        '  "cleanup": {\n'
        '    "transfer_weights": {"source_bone": "target_bone"},\n'
        '    "reparent": {"kept_child_bone": "safe_parent_bone"},\n'
        '    "delete_bones": ["unskinned_or_emptied_bone"],\n'
        '    "delete_expressions": ["conflicting_expr_name"],\n'
        '    "reset_rotate_bones": ["freed_joint_name"]\n'
        "  }\n"
        "}\n"
        "</output_schema>\n\n"
        "<examples>\n"
        "<example>\n"
        "<input>\n"
        '{"bones": [\n'
        '  {"name": "b_forearm_l", "orig": "左手捩", "parent": "b_elbow_l", "skinned": false, "pos": [22.0, 125.0, -1.0]},\n'
        '  {"name": "b_forearm_l_1", "orig": "左手捩1", "parent": "b_forearm_l", "skinned": true, "pos": [26.0, 121.0, -0.5]},\n'
        '  {"name": "b_hand_l", "orig": "左手首", "parent": "b_forearm_l", "skinned": true, "pos": [30.0, 117.0, 0.0]}\n'
        '], "expressions": [{"name": "expr_twist_l", "driven_joints": ["b_forearm_l_1"], "source_joints": ["b_forearm_l"]}]}\n'
        "</input>\n"
        "<output>\n"
        "{\n"
        f'  "rename": {{"b_forearm_l": "{ns_prefix}ElbowPart1_L", "b_forearm_l_1": "{ns_prefix}ElbowPart2_L", "b_hand_l": "{ns_prefix}Wrist_L"}},\n'
        '  "cleanup": {\n'
        f'    "transfer_weights": {{"{ns_prefix}ElbowPart2_L": "{ns_prefix}ElbowPart1_L"}},\n'
        '    "reparent": {},\n'
        f'    "delete_bones": ["{ns_prefix}ElbowPart2_L"],\n'
        '    "delete_expressions": ["expr_twist_l"],\n'
        f'    "reset_rotate_bones": ["{ns_prefix}ElbowPart1_L"]\n'
        "  }\n"
        "}\n"
        "</output>\n"
        "</example>\n"
        "</examples>\n\n"
        "<verification>\n"
        "Before emitting JSON, verify:\n"
        "- No duplicate target values in `rename`.\n"
        "- Both `_L` (+X) and `_R` (-X) limbs and fingers are mapped completely without ellipsis (`...`).\n"
        "- Every bone in `cleanup.delete_bones` is either `skinned: false` or listed as a key in `cleanup.transfer_weights`.\n"
        "</verification>\n\n"
        "<input_data>\n"
        + json.dumps({"bones": data["bones"], "expressions": data["expressions"]}, ensure_ascii=False, indent=2)
        + "\n</input_data>"
    )
    _notify(progress, 100, T("Prompt ready"))
    return prompt, data


def parse_as_prep_ai_json(raw_text):
    """Parse either combined `{rename, cleanup}` JSON OR a flat `{old: new}` rename JSON."""
    text = (raw_text or "").strip()
    if not text:
        raise RuntimeError(T("Paste the AI JSON answer first."))

    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]

    data = json.loads(text)
    if not isinstance(data, dict):
        raise RuntimeError(T("JSON must be an object."))

    if "rename" in data or "cleanup" in data:
        ren_raw = data.get("rename") or {}
        if not isinstance(ren_raw, dict):
            ren_raw = {}
        rename_map = bone_renamer.parse_mapping_json(json.dumps(ren_raw)) if ren_raw else {}
        cln_raw = data.get("cleanup")
        cleanup_plan = (
            bone_renamer.parse_cleanup_plan_json(json.dumps(cln_raw))
            if isinstance(cln_raw, dict) and cln_raw
            else None
        )
        return rename_map, cleanup_plan

    # Plain flat {"old_name": "New_AS_Name"} JSON
    rename_map = bone_renamer.parse_mapping_json(json.dumps(data))
    return rename_map, None


def _merge_cleanup_plans(auto_plan, custom_plan):
    """Merge AI/custom cleanup plan with offline safety cleanup (deduplicated)."""
    if not custom_plan:
        return auto_plan
    merged = {
        "mode": custom_plan.get("mode") or auto_plan.get("mode") or bone_renamer.CLEANUP_MODE_KEEP_SKINNED,
        "transfer_weights": dict(auto_plan.get("transfer_weights") or {}),
        "reparent": dict(auto_plan.get("reparent") or {}),
        "delete_bones": list(auto_plan.get("delete_bones") or []),
        "delete_expressions": list(auto_plan.get("delete_expressions") or []),
        "reset_rotate_bones": list(auto_plan.get("reset_rotate_bones") or []),
        "notes": custom_plan.get("notes") or auto_plan.get("notes") or "",
    }
    merged["transfer_weights"].update(custom_plan.get("transfer_weights") or {})
    merged["reparent"].update(custom_plan.get("reparent") or {})
    for key in ("delete_bones", "delete_expressions", "reset_rotate_bones"):
        seen = set(merged[key])
        for item in custom_plan.get(key) or []:
            if item not in seen:
                seen.add(item)
                merged[key].append(item)
    return merged


@undoable
def prepare_for_advanced_skeleton(
    consolidate_twists=True,
    switch_dual_quat=True,
    fix_scale_compensate=True,
    install_preset=True,
    namespace=bone_renamer.DEFAULT_AS_NAMESPACE,
    custom_as_dir=None,
    custom_mapping=None,
    custom_cleanup_plan=None,
    progress=None,
):
    """One-click full preparation of an MMD / VRM / custom skeleton for Advanced Skeleton 5/6."""
    _notify(progress, 5, T("1/6 Scanning scene bones & skin weights…"))
    records = bone_renamer.extract_scene_bones(
        progress=(lambda p, m: _notify(progress, 5 + int(p * 0.22), m)) if progress else None
    )
    if not records:
        raise RuntimeError(T("No character joints found in the scene."))

    # 1. Build mapping (built-in dictionary + optional table/AI overrides)
    _notify(progress, 28, T("2/6 Renaming bones & isolating namespace…"))
    use_ns = bool(namespace)
    mapping = bone_renamer.generate_standard_mapping(
        records,
        preset=bone_renamer.PRESET_ADV_SKEL,
        include_namespace=use_ns,
        namespace=namespace or bone_renamer.DEFAULT_AS_NAMESPACE,
    )
    if custom_mapping:
        custom_vals = set(custom_mapping.values())
        mapping = {k: v for k, v in mapping.items() if v not in custom_vals or k in custom_mapping}
        mapping.update(custom_mapping)

    renamed_joints = 0
    needs_ns_move = use_ns and any(r.get("namespace") != namespace for r in records)
    if mapping or needs_ns_move:
        ren_res = bone_renamer.apply_bone_mapping(
            mapping,
            update_expressions=True,
            rename_matching_controls=True,
            target_namespace=(namespace if use_ns else None),
            move_unmapped_to_namespace=use_ns,
        )
        renamed_joints = ren_res.get("renamed_joints", 0)

    # 2. Safe cleanup: duplicate leg/IK helpers, multi-twist consolidation, conflicting MMD expressions
    _notify(progress, 50, T("3/6 Cleaning D-bones, expressions & wrist sub-twists…"))
    records = bone_renamer.extract_scene_bones()
    auto_plan = bone_renamer.generate_auto_dbone_cleanup_plan(
        records,
        mode=bone_renamer.CLEANUP_MODE_KEEP_SKINNED,
        consolidate_arm_twists=consolidate_twists,
    )
    plan = _merge_cleanup_plans(auto_plan, custom_cleanup_plan)
    clean_res = bone_renamer.apply_dbone_cleanup_plan(plan, allow_delete_skinned=False)

    # 3. Bind-pose-safe rotate zeroing on core arm/twist/wrist joints
    _notify(progress, 70, T("4/6 Fixing bind rotations & scale compensation…"))
    records = bone_renamer.extract_scene_bones()
    baked_arm_rotates = 0
    for sn in _CORE_ARM_TWIST_NAMES:
        j = _find_char_joint(sn, records)
        if j and bone_renamer._reset_joint_rotate_bind_safe(j):
            baked_arm_rotates += 1

    # 4. Restore segmentScaleCompensate = 1 (prevents VRM scale propagation into wrist)
    ssc_fixed = _restore_segment_scale_compensate(records) if fix_scale_compensate else 0

    # 5. Switch Classic Linear skinClusters to Dual Quaternion (prevents PMX SDEF wrist pinching)
    _notify(progress, 84, T("5/6 Applying Dual Quaternion skinning…"))
    dq_skins = _switch_skins_dual_quaternion() if switch_dual_quat else 0

    # 6. Check core coverage, count twist joints & save scene-matched NameMatcher preset
    _notify(progress, 94, T("6/6 Saving dynamic NameMatcher preset…"))
    missing_core = _missing_as_core_slots(records)
    sh_twists, el_twists = _count_scene_twist_joints(records)
    preset_res = {"ok": False, "saved_paths": [], "reason": "skipped"}
    if install_preset:
        preset_res = bone_renamer.install_as_namematcher_preset(
            custom_dir=custom_as_dir or None,
            records=records,
        )

    report = [
        T("Renamed / isolated joints: {}").format(renamed_joints),
        T("Deleted unskinned/duplicate bones: {} · expressions: {} · weight transfers: {}").format(
            clean_res["deleted_bones"], clean_res["deleted_expressions"], clean_res["transferred_skins"]
        ),
        T("Bind-safe rotate cleanups: {} · Dual Quaternion skins: {} · ScaleCompensate fixed: {}").format(
            clean_res["reset_rotates"] + baked_arm_rotates, dq_skins, ssc_fixed
        ),
        T("Detected twist joints -> Shoulder: {} · Elbow/Forearm: {}").format(sh_twists, el_twists),
    ]
    if missing_core:
        report.append(
            T("⚠ Unmapped AS core bones ({}): {} — copy the AI AS Prep prompt below to map custom bone names.").format(
                len(missing_core), ", ".join(missing_core[:8]) + ("…" if len(missing_core) > 8 else "")
            )
        )
    else:
        report.append(T("All 17 required Advanced Skeleton core bones verified."))
    if preset_res.get("ok"):
        report.append(T("NameMatcher preset updated: {}").format(preset_res["saved_paths"][0]))
    elif install_preset:
        report.append(T("NameMatcher preset not auto-saved (select AS folder manually if needed)."))
    report.append(
        T("Next in Advanced Skeleton: NameMatcher -> snap FitSkeleton -> click 'Check / fix FitSkeleton' here -> Build AdvancedSkeleton.")
    )

    _notify(progress, 100, T("Done"))
    return {
        "renamed_joints": renamed_joints,
        "cleanup": clean_res,
        "baked_arm_rotates": baked_arm_rotates,
        "ssc_fixed": ssc_fixed,
        "dq_skins": dq_skins,
        "shoulder_twists": sh_twists,
        "elbow_twists": el_twists,
        "missing_core": missing_core,
        "preset": preset_res,
        "report": report,
    }


@undoable
def prepare_for_advanced_skeleton_with_ai_json(
    raw_json,
    consolidate_twists=True,
    switch_dual_quat=True,
    fix_scale_compensate=True,
    install_preset=True,
    namespace=bone_renamer.DEFAULT_AS_NAMESPACE,
    custom_as_dir=None,
    progress=None,
):
    """Apply pasted AI JSON (`{rename, cleanup}` or flat `{old: new}`) and run full AS prep."""
    rename_map, cleanup_plan = parse_as_prep_ai_json(raw_json)
    return prepare_for_advanced_skeleton(
        consolidate_twists=consolidate_twists,
        switch_dual_quat=switch_dual_quat,
        fix_scale_compensate=fix_scale_compensate,
        install_preset=install_preset,
        namespace=namespace,
        custom_as_dir=custom_as_dir,
        custom_mapping=rename_map,
        custom_cleanup_plan=cleanup_plan,
        progress=progress,
    )


# ---------------------------------------------------------------------------
# FitSkeleton Pre-Build Validator & Fixer (Elbow Bend + Wrist Orient + Twist Sync)
# ---------------------------------------------------------------------------
def _find_fitskeleton_joints():
    """Return `{short_name: long_path}` for all joints inside Advanced Skeleton's `FitSkeleton`."""
    roots = cmds.ls("FitSkeleton", long=True) or cmds.ls("*:FitSkeleton", long=True) or []
    if not roots:
        return {}
    out = {}
    for root in roots:
        desc = cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True) or []
        for j in desc:
            out.setdefault(short_name(j), j)
    return out


def _elbow_bend_info(ps, pe, pw):
    """Return `(angle_deg, backward_signed_cm, target_elbow_pos_for_clean_bend)`."""
    u = sub(pe, ps)
    v = sub(pw, pe)
    lu, lv = vlen(u), vlen(v)
    if lu < 1e-4 or lv < 1e-4:
        return 0.0, 0.0, pe
    c = max(-1.0, min(1.0, dot(norm(u), norm(v))))
    angle_deg = math.degrees(math.acos(c))

    sw = sub(pw, ps)
    arm_len = vlen(sw)
    if arm_len < 1e-4:
        return angle_deg, 0.0, pe
    axis = norm(sw)
    t = max(0.1, min(0.9, dot(sub(pe, ps), axis) / arm_len))
    proj = add(ps, mul_s(axis, t * arm_len))
    perp = sub(pe, proj)
    back_dir = [0.0, 0.0, -1.0]
    back_perp = sub(back_dir, mul_s(axis, dot(back_dir, axis)))
    if vlen(back_perp) < 1e-4:
        back_perp = [0.0, 1.0, 0.0]
    back_perp = norm(back_perp)
    signed_back = dot(perp, back_perp)
    desired_off = max(arm_len * 0.028, 0.4)
    target = add(proj, mul_s(back_perp, desired_off))
    return angle_deg, signed_back, target


@undoable
def validate_and_fix_as_fitskeleton(
    fix_elbow_bend=True,
    align_wrist_orient=True,
    sync_twist_attrs=True,
    progress=None,
):
    """Inspect & fix Advanced Skeleton's `FitSkeleton` before pressing `Build AdvancedSkeleton`."""
    _notify(progress, 20, T("Inspecting FitSkeleton…"))
    fit = _find_fitskeleton_joints()
    if not fit:
        raise RuntimeError(
            T("No 'FitSkeleton' found. Snap the Advanced Skeleton FitSkeleton via NameMatcher first.")
        )

    records = bone_renamer.extract_scene_bones()
    sh_twists, el_twists = _count_scene_twist_joints(records)

    fixed_elbows = []
    fixed_wrists = []
    synced_twists = []
    warnings = []

    sides_present = []
    for s in ("R", "L"):
        if f"Shoulder_{s}" in fit or f"Elbow_{s}" in fit or f"Wrist_{s}" in fit:
            sides_present.append(s)
    if not sides_present and ("Shoulder" in fit or "Elbow" in fit or "Wrist" in fit):
        sides_present.append("")

    _notify(progress, 55, T("Checking elbow bend, wrist orient & twistJoints…"))
    for s in sides_present:
        sfx = f"_{s}" if s else ""
        sh = fit.get("Shoulder" + sfx)
        el = fit.get("Elbow" + sfx)
        wr = fit.get("Wrist" + sfx)

        if fix_elbow_bend and sh and el and wr:
            ps, pe, pw = world_pos(sh), world_pos(el), world_pos(wr)
            ang, signed_back, target = _elbow_bend_info(ps, pe, pw)
            if ang < 4.0 or signed_back <= 0.05:
                kids = [
                    c for c in (cmds.listRelatives(el, children=True, type="transform", fullPath=True) or [])
                    if not cmds.objectType(c, isAType="constraint")
                ]
                kid_mats = [(c, world_matrix(c)) for c in kids]
                try:
                    cmds.xform(el, ws=True, t=target)
                    for c, wm in kid_mats:
                        cmds.xform(c, ws=True, m=flat(wm))
                    fixed_elbows.append(
                        "{} ({:.1f}° -> ~5° -Z)".format(short_name(el), ang)
                    )
                except Exception as exc:
                    warnings.append("Could not adjust {}: {}".format(short_name(el), exc))

        if align_wrist_orient and wr:
            try:
                cur_rot = cmds.getAttr(wr + ".rotate")[0]
                if abs(cur_rot[0]) > 1e-3 or abs(cur_rot[1]) > 1e-3 or abs(cur_rot[2]) > 1e-3:
                    kids = [
                        c for c in (cmds.listRelatives(wr, children=True, type="transform", fullPath=True) or [])
                        if not cmds.objectType(c, isAType="constraint")
                    ]
                    kid_mats = [(c, world_matrix(c)) for c in kids]
                    par = parent_of(wr)
                    r_par = rot3(world_matrix(par)) if par else [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
                    r_w = rot3(world_matrix(wr))
                    jo = euler_xyz(mat_mul(r_w, transpose3(r_par)))
                    cmds.setAttr(wr + ".rotate", 0.0, 0.0, 0.0, type="double3")
                    cmds.setAttr(wr + ".jointOrient", jo[0], jo[1], jo[2], type="double3")
                    for c, wm in kid_mats:
                        cmds.xform(c, ws=True, m=flat(wm))
                    fixed_wrists.append(short_name(wr))
            except Exception as exc:
                warnings.append("Could not clean {} rotate: {}".format(short_name(wr), exc))

        if sync_twist_attrs:
            for fit_j, target_cnt, label in (
                (sh, sh_twists, "Shoulder"),
                (el, el_twists, "Elbow"),
            ):
                if not fit_j:
                    continue
                found_attr = None
                for attr in ("twistJoints", "numTwistJoints"):
                    if cmds.attributeQuery(attr, node=fit_j, exists=True):
                        found_attr = attr
                        break
                if found_attr:
                    plug = f"{fit_j}.{found_attr}"
                    try:
                        cur = int(cmds.getAttr(plug))
                        if cur != target_cnt and not cmds.getAttr(plug, lock=True):
                            cmds.setAttr(plug, target_cnt)
                            synced_twists.append("{} ({}->{})".format(short_name(fit_j), cur, target_cnt))
                    except Exception:
                        pass
                elif target_cnt > 0:
                    warnings.append(
                        T("FitSkeleton {} has no twistJoints attr yet — in AS Body > Edit, set twistJoints = {} if needed.").format(
                            short_name(fit_j), target_cnt
                        )
                    )

    report = []
    if fixed_elbows:
        report.append(T("Fixed elbow bend: {}").format(", ".join(fixed_elbows)))
    else:
        report.append(T("Elbow bend OK (clean backward bend)."))
    if fixed_wrists:
        report.append(T("Cleaned FitSkeleton wrist rotate: {}").format(", ".join(fixed_wrists)))
    else:
        report.append(T("FitSkeleton wrist transforms clean."))
    if synced_twists:
        report.append(T("Synced FitSkeleton twistJoints: {}").format(", ".join(synced_twists)))
    report.append(T("Character twist bones -> Shoulder: {} · Elbow: {}").format(sh_twists, el_twists))
    report.extend(warnings)

    _notify(progress, 100, T("Done"))
    return {
        "fixed_elbows": fixed_elbows,
        "fixed_wrists": fixed_wrists,
        "synced_twists": synced_twists,
        "warnings": warnings,
        "report": report,
    }


# ---------------------------------------------------------------------------
# Post-Build Advanced Skeleton Wrist & Forearm Repair
# ---------------------------------------------------------------------------
def _find_deform_joints():
    """Return `{short_name: long_path}` for all joints inside Advanced Skeleton's `DeformationSystem`."""
    roots = cmds.ls("DeformationSystem", long=True) or cmds.ls("*:DeformationSystem", long=True) or []
    if not roots:
        return {}
    out = {}
    for root in roots:
        desc = cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True) or []
        for j in desc:
            out.setdefault(short_name(j), j)
    return out


def _incoming_constraints(node):
    cons = cmds.listConnections(node, source=True, destination=False, type="constraint") or []
    return list(dict.fromkeys(cmds.ls(cons, long=True) or []))


@undoable
def repair_built_as_wrist(switch_dual_quat=True, progress=None):
    """Repair wrist / forearm twisting, flipping or squashing on an already-built Advanced Skeleton rig."""
    _notify(progress, 15, T("Scanning character joints & constraints…"))
    records = bone_renamer.extract_scene_bones()
    if not records:
        raise RuntimeError(T("No character joints found in the scene."))

    _notify(progress, 35, T("Cleaning leftover MMD expressions…"))
    expr_plan = bone_renamer.generate_auto_dbone_cleanup_plan(
        records,
        mode=bone_renamer.CLEANUP_MODE_EXPRESSIONS_ONLY,
        consolidate_arm_twists=False,
    )
    expr_res = bone_renamer.apply_dbone_cleanup_plan(expr_plan, allow_delete_skinned=False)

    _notify(progress, 65, T("Upgrading arm/wrist constraints & twist drivers…"))
    deform = _find_deform_joints()
    quat_upgraded = 0
    connected_twists = []
    fixed_double_trans = []

    cons_holder = None
    if cmds.objExists("ConstraintSystem"):
        cons_holder = (cmds.ls("ConstraintSystem", long=True) or [None])[0]

    for s in ("L", "R"):
        c_sh = _find_char_joint(f"Shoulder_{s}", records)
        c_shp1 = _find_char_joint(f"ShoulderPart1_{s}", records)
        c_el = _find_char_joint(f"Elbow_{s}", records)
        c_elp1 = _find_char_joint(f"ElbowPart1_{s}", records)
        c_wr = _find_char_joint(f"Wrist_{s}", records)

        for cj in (c_sh, c_shp1, c_el, c_elp1, c_wr):
            if not cj:
                continue
            for con in _incoming_constraints(cj):
                if cmds.attributeQuery("interpType", node=con, exists=True):
                    try:
                        if cmds.getAttr(con + ".interpType") != 2:
                            cmds.setAttr(con + ".interpType", 2)
                            quat_upgraded += 1
                    except Exception:
                        pass

        if c_elp1 and c_wr and parent_of(c_wr) == c_elp1:
            el_cons = _incoming_constraints(c_elp1)
            wr_cons = _incoming_constraints(c_wr)
            if el_cons and wr_cons:
                for con in el_cons:
                    if cmds.nodeType(con) != "parentConstraint":
                        continue
                    targets = cmds.parentConstraint(con, q=True, targetList=True) or []
                    if not targets:
                        continue
                    disconnected_t = False
                    for ax in ("X", "Y", "Z"):
                        dst_plug = f"{c_elp1}.translate{ax}"
                        srcs = cmds.listConnections(dst_plug, s=True, d=False, plugs=True) or []
                        for sp in srcs:
                            if sp.split(".")[0] == short_name(con) or cmds.ls(sp.split(".")[0], long=True) == [con]:
                                try:
                                    cmds.disconnectAttr(sp, dst_plug)
                                    disconnected_t = True
                                except Exception:
                                    pass
                    if disconnected_t:
                        fixed_double_trans.append(short_name(c_elp1))

        if deform:
            for c_tw, def_tw_name, def_a_name, def_b_name in (
                (c_elp1, f"ElbowPart1_{s}", f"Elbow_{s}", f"Wrist_{s}"),
                (c_shp1, f"ShoulderPart1_{s}", f"Shoulder_{s}", f"Elbow_{s}"),
            ):
                if not c_tw or _incoming_constraints(c_tw):
                    continue
                d_tw = deform.get(def_tw_name)
                d_a = deform.get(def_a_name)
                d_b = deform.get(def_b_name)
                try:
                    if d_tw:
                        oc = cmds.orientConstraint(
                            d_tw, c_tw, maintainOffset=True,
                            name=unique_name(short_name(c_tw) + "_asTwist_orientCons"),
                        )[0]
                        cmds.setAttr(oc + ".interpType", 2)
                        if cons_holder:
                            cmds.parent(oc, cons_holder)
                        connected_twists.append("{} <- {}".format(short_name(c_tw), def_tw_name))
                    elif d_a and d_b:
                        oc = cmds.orientConstraint(
                            d_a, d_b, c_tw, maintainOffset=True,
                            name=unique_name(short_name(c_tw) + "_asQuat50_orientCons"),
                        )[0]
                        cmds.setAttr(oc + ".interpType", 2)
                        w_attrs = cmds.orientConstraint(oc, q=True, weightAliasList=True) or []
                        if len(w_attrs) >= 2:
                            cmds.setAttr(f"{oc}.{w_attrs[0]}", 0.5)
                            cmds.setAttr(f"{oc}.{w_attrs[1]}", 0.5)
                        if cons_holder:
                            cmds.parent(oc, cons_holder)
                        connected_twists.append("{} <- 50/50({}, {})".format(short_name(c_tw), def_a_name, def_b_name))
                except Exception:
                    pass

    _notify(progress, 90, T("Updating skinning & scale compensation…"))
    ssc_fixed = _restore_segment_scale_compensate(records)
    dq_skins = _switch_skins_dual_quaternion() if switch_dual_quat else 0

    report = [
        T("Deleted leftover MMD expressions: {} · bind-safe resets: {}").format(
            expr_res["deleted_expressions"], expr_res["reset_rotates"]
        ),
        T("Upgraded constraints to Shortest Quaternion: {}").format(quat_upgraded),
        T("Connected un-driven twist joints: {}").format(
            ", ".join(connected_twists) if connected_twists else "0"
        ),
        T("Removed ElbowPart1->Wrist double-translate: {}").format(
            ", ".join(fixed_double_trans) if fixed_double_trans else "0"
        ),
        T("Dual Quaternion skins: {} · ScaleCompensate fixed: {}").format(dq_skins, ssc_fixed),
    ]
    _notify(progress, 100, T("Done"))
    return {
        "deleted_expressions": expr_res["deleted_expressions"],
        "quat_upgraded": quat_upgraded,
        "connected_twists": connected_twists,
        "fixed_double_trans": fixed_double_trans,
        "dq_skins": dq_skins,
        "ssc_fixed": ssc_fixed,
        "report": report,
    }
