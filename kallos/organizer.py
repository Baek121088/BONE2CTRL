# -*- coding: utf-8 -*-
"""Controller Organizer: group scattered controls/constraints into one clean hierarchy."""

from maya import cmds

from . import character
from .math_utils import (
    is_curve_control,
    is_referenced,
    leaf_name,
    parent_of,
    set_outliner_color,
    short_name,
    undoable,
)

_DEFAULT_CAMERAS = {"persp", "top", "front", "side"}


def _contains_type(node, node_type):
    if cmds.listRelatives(node, shapes=True, type=node_type):
        return True
    desc = cmds.listRelatives(node, allDescendents=True, type=node_type) or []
    return bool(desc)


def _is_constraint_group(node):
    """True if node is a group containing only constraints (or named *_constraints_grp)."""
    ln = leaf_name(node).lower()
    if "constraints_grp" in ln or ln.endswith("_cons_grp"):
        return True
    children = cmds.listRelatives(node, children=True, fullPath=True) or []
    if not children:
        return False
    return all(cmds.objectType(c, isAType="constraint") for c in children)


def _is_control_group(node):
    """True if top-level transform is a rig control group (not camera, mesh, or pure skeleton)."""
    ln = leaf_name(node)
    if ln in _DEFAULT_CAMERAS:
        return False
    if cmds.nodeType(node) != "transform":
        return False
    # Never swallow mesh geometry or skeleton root assemblies
    if _contains_type(node, "mesh") or _contains_type(node, "camera"):
        return False
    if _contains_type(node, "nurbsCurve"):
        return True
    low = ln.lower()
    if any(k in low for k in ("controls_grp", "ctrls_grp", "_rig_grp", "ballroll_grp", "facial_")):
        return True
    return False


def _is_empty_rig_group(node):
    ln = leaf_name(node)
    if ln in _DEFAULT_CAMERAS or cmds.nodeType(node) != "transform":
        return False
    if cmds.listRelatives(node, children=True):
        return False
    low = ln.lower()
    return any(
        k in low
        for k in ("controls_grp", "constraints_grp", "ctrls_grp", "rig_grp", "facial_", "phys_grp")
    )


def scan_rig_organization(master_name="RIG_MASTER_grp"):
    """Inspect top-level scene assemblies and classify rig control / constraint / empty groups."""
    assemblies = cmds.ls(assemblies=True, long=True) or []
    ctrl_groups = []
    cons_groups = []
    facial_groups = []
    physics_groups = []
    empty_groups = []
    standalone_ctrls = []

    for node in assemblies:
        ln = leaf_name(node)
        if ln in _DEFAULT_CAMERAS or ln == master_name:
            continue
        if cmds.nodeType(node) != "transform" or is_referenced(node):
            continue
        if _contains_type(node, "mesh") or _contains_type(node, "camera"):
            continue

        low = ln.lower()
        if _is_empty_rig_group(node):
            empty_groups.append(node)
        elif _is_constraint_group(node):
            cons_groups.append(node)
        elif low.startswith("facial_"):
            facial_groups.append(node)
        elif "spring" in low or "phys" in low or "nhair" in low or "collider" in low:
            physics_groups.append(node)
        elif is_curve_control(node):
            standalone_ctrls.append(node)
        elif _is_control_group(node):
            ctrl_groups.append(node)

    all_curves = list_all_controllers()
    return {
        "master_exists": cmds.objExists(master_name),
        "ctrl_groups": ctrl_groups,
        "cons_groups": cons_groups,
        "facial_groups": facial_groups,
        "physics_groups": physics_groups,
        "standalone_ctrls": standalone_ctrls,
        "empty_groups": empty_groups,
        "total_controllers": len(all_curves),
    }


def list_all_controllers():
    """Return all unique editable transform nodes that own a NURBS curve shape."""
    shapes = cmds.ls(type="nurbsCurve", long=True) or []
    out, seen = [], set()
    for s in shapes:
        if is_referenced(s):
            continue
        pars = cmds.listRelatives(s, parent=True, fullPath=True) or []
        if pars and pars[0] not in seen:
            # Skip non-selectable reference guide lines
            try:
                if (
                    cmds.getAttr(s + ".overrideEnabled")
                    and cmds.getAttr(s + ".overrideDisplayType") == 2
                ):
                    continue
            except Exception:
                pass
            seen.add(pars[0])
            out.append(pars[0])
    return out


def character_controllers():
    """Controls of the character that is selected or chosen in the window, else all of them."""
    from . import layers

    who = character.meant()
    if not who:
        return list_all_controllers()
    with character.unlimited(), character.scope(who):
        found = layers._collect(meshes=False)
    tops = [n for k in layers.CONTROLS for n in found[k]]
    return [n for n in list_all_controllers() if layers._under(n, tops)]


def _ensure_group(name, parent=None, color=None):
    if parent:
        path = "{}|{}".format(parent, name)
        if cmds.objExists(path):
            return cmds.ls(path, long=True)[0]
        g = cmds.group(empty=True, name=name, parent=parent)
    else:
        if cmds.objExists(name):
            g = cmds.ls(name, long=True)[0]
        else:
            g = cmds.group(empty=True, name=name)
    g = cmds.ls(g, long=True)[0]
    if color:
        set_outliner_color(g, color)
    return g


@undoable
def group_all_controllers(
    master_name="RIG_MASTER_grp",
    controls_grp_name="Controls_grp",
    constraints_grp_name="Constraints_grp",
    separate_constraints=True,
    hide_constraints=True,
    delete_empty=True,
    color_outliner=True,
):
    """Organize all scattered top-level controller & constraint groups under one master group.

    Preserves all world positions, parentConstraints, offsets, and FK/IK hierarchies.
    Never modifies meshes, joints, cameras, or skin weights.
    """
    master_name = (master_name or "RIG_MASTER_grp").strip()
    controls_grp_name = (controls_grp_name or "Controls_grp").strip()
    constraints_grp_name = (constraints_grp_name or "Constraints_grp").strip()

    scan = scan_rig_organization(master_name)
    total_work = (
        len(scan["ctrl_groups"])
        + len(scan["cons_groups"])
        + len(scan["facial_groups"])
        + len(scan["physics_groups"])
        + len(scan["standalone_ctrls"])
        + (len(scan["empty_groups"]) if delete_empty else 0)
    )
    if total_work == 0:
        raise RuntimeError(
            "No scattered top-level control or constraint groups found to organize."
        )

    master = _ensure_group(
        master_name, color=(0.35, 0.78, 1.0) if color_outliner else None
    )
    ctrl_bucket = _ensure_group(
        controls_grp_name,
        parent=master,
        color=(1.0, 0.85, 0.25) if color_outliner else None,
    )

    moved_ctrls = 0
    for node in scan["ctrl_groups"] + scan["standalone_ctrls"]:
        if cmds.objExists(node):
            cmds.parent(node, ctrl_bucket)
            moved_ctrls += 1

    moved_facial = 0
    if scan["facial_groups"]:
        fac_bucket = _ensure_group(
            "Facial_grp",
            parent=master,
            color=(1.0, 0.55, 0.82) if color_outliner else None,
        )
        for node in scan["facial_groups"]:
            if cmds.objExists(node):
                cmds.parent(node, fac_bucket)
                moved_facial += 1

    moved_phys = 0
    if scan["physics_groups"]:
        phys_bucket = _ensure_group(
            "Physics_grp",
            parent=master,
            color=(0.45, 0.90, 0.65) if color_outliner else None,
        )
        for node in scan["physics_groups"]:
            if cmds.objExists(node):
                cmds.parent(node, phys_bucket)
                moved_phys += 1

    moved_cons = 0
    if scan["cons_groups"]:
        dest_cons = (
            _ensure_group(
                constraints_grp_name,
                parent=master,
                color=(0.65, 0.65, 0.72) if color_outliner else None,
            )
            if separate_constraints
            else ctrl_bucket
        )
        for node in scan["cons_groups"]:
            if cmds.objExists(node):
                cmds.parent(node, dest_cons)
                moved_cons += 1
        if separate_constraints and hide_constraints:
            try:
                cmds.setAttr(dest_cons + ".visibility", 0)
            except Exception:
                pass

    deleted_empty = 0
    if delete_empty:
        for node in scan["empty_groups"]:
            if cmds.objExists(node) and not (cmds.listRelatives(node, children=True) or []):
                cmds.delete(node)
                deleted_empty += 1

    cmds.select(master, replace=True)
    return {
        "master": master,
        "moved_controls": moved_ctrls,
        "moved_constraints": moved_cons,
        "moved_facial": moved_facial,
        "moved_physics": moved_phys,
        "deleted_empty": deleted_empty,
    }


@undoable
def group_selected_controllers(
    group_name="Custom_Controls_grp",
    move_offset_parent=True,
    parent_under_master=True,
    master_name="RIG_MASTER_grp",
):
    """Group selected controllers (or their _offset parents) into a single named group."""
    sel = cmds.ls(selection=True, long=True, transforms=True) or []
    if not sel:
        raise RuntimeError("Select controllers or control groups first.")

    group_name = (group_name or "Custom_Controls_grp").strip()

    # Resolve targets: if user selected a *_ctrl whose parent is *_offset, move the offset
    # so the controller keeps its zeroed local transform!
    targets = []
    seen = set()
    for node in sel:
        target = node
        if move_offset_parent:
            par = parent_of(node)
            if par and short_name(par).endswith("_offset"):
                # Only move offset if its parent is NOT another selected curve control
                gp = parent_of(par)
                if not (gp and is_curve_control(gp)):
                    target = par
        if target not in seen:
            seen.add(target)
            targets.append(target)

    # Filter out descendants if an ancestor is already in targets
    filtered = []
    for t in targets:
        if any(t != other and t.startswith(other + "|") for other in targets):
            continue
        filtered.append(t)

    parent_dest = None
    if parent_under_master and cmds.objExists(master_name):
        ctrl_path = "{}|Controls_grp".format(master_name)
        parent_dest = ctrl_path if cmds.objExists(ctrl_path) else master_name

    grp = _ensure_group(group_name, parent=parent_dest, color=(0.95, 0.80, 0.30))
    moved = 0
    for t in filtered:
        if cmds.objExists(t) and t != grp and not grp.startswith(t + "|"):
            try:
                cmds.parent(t, grp)
                moved += 1
            except Exception:
                pass

    cmds.select(grp, replace=True)
    return {"group": grp, "moved": moved}


@undoable
def cleanup_empty_groups():
    """Delete all empty rig control/constraint groups in the scene."""
    transforms = cmds.ls(type="transform", long=True) or []
    # Sort deepest first so nested empty groups collapse cleanly
    transforms.sort(key=lambda n: n.count("|"), reverse=True)
    deleted = 0
    for node in transforms:
        if not cmds.objExists(node) or is_referenced(node):
            continue
        if _is_empty_rig_group(node):
            try:
                cmds.delete(node)
                deleted += 1
            except Exception:
                pass
    return deleted


def select_all_controllers():
    ctrls = character_controllers()
    if not ctrls:
        raise RuntimeError("No editable controllers found in the scene.")
    cmds.select(ctrls, replace=True)
    return len(ctrls)


@undoable
def zero_controllers(scope="selected"):
    """Reset unlocked Translate/Rotate (and FootRoll/BallRoll) to 0, Scale to 1."""
    if scope == "selected":
        nodes = cmds.ls(selection=True, long=True, transforms=True) or []
        if not nodes:
            raise RuntimeError("Select controllers to reset.")
    else:
        nodes = character_controllers()
        if not nodes:
            raise RuntimeError("No controllers found in the scene.")

    reset_attrs = (
        ("translateX", 0.0), ("translateY", 0.0), ("translateZ", 0.0),
        ("rotateX", 0.0), ("rotateY", 0.0), ("rotateZ", 0.0),
        ("scaleX", 1.0), ("scaleY", 1.0), ("scaleZ", 1.0),
        ("FootRoll", 0.0), ("BallRoll", 0.0), ("ToeRoll", 0.0),
        ("ToeWiggle", 0.0), ("HeelRoll", 0.0), ("HeelTwist", 0.0),
        ("ToeTwist", 0.0), ("FootBank", 0.0),
        # Squash & Stretch pose attrs (settings such as AutoStretch / VolumeKeep are kept)
        ("Length", 1.0), ("SquashStretch", 1.0),
        ("UpperLength", 1.0), ("LowerLength", 1.0), ("Slide", 0.0), ("Pin", 0.0),
    )
    count = 0
    for n in nodes:
        changed = False
        for attr, val in reset_attrs:
            plug = "{}.{}".format(n, attr)
            if not cmds.attributeQuery(attr, node=n, exists=True):
                continue
            try:
                if not cmds.getAttr(plug, lock=True) and not cmds.listConnections(
                    plug, source=True, destination=False
                ):
                    cmds.setAttr(plug, val)
                    changed = True
            except Exception:
                pass
        if changed:
            count += 1
    return count


@undoable
def set_controls_visibility(visible):
    ctrls = character_controllers()
    flag = bool(visible)
    count = 0
    for c in ctrls:
        shapes = cmds.listRelatives(c, shapes=True, type="nurbsCurve", fullPath=True) or []
        for s in shapes:
            try:
                cmds.setAttr(s + ".visibility", flag)
                count += 1
            except Exception:
                pass
    return count


@undoable
def set_channels_lock(mode="lock_scale_vis"):
    """Lock/hide or unlock standard channels on selected controllers."""
    sel = cmds.ls(selection=True, long=True, transforms=True) or []
    if not sel:
        raise RuntimeError("Select controllers first.")

    if mode == "lock_scale_vis":
        attrs = ("scaleX", "scaleY", "scaleZ", "visibility")
        lock, keyable = True, False
    elif mode == "lock_trs_fk":
        attrs = ("translateX", "translateY", "translateZ", "scaleX", "scaleY", "scaleZ", "visibility")
        lock, keyable = True, False
    elif mode == "unlock_all":
        attrs = (
            "translateX", "translateY", "translateZ",
            "rotateX", "rotateY", "rotateZ",
            "scaleX", "scaleY", "scaleZ", "visibility",
        )
        lock, keyable = False, True
    else:
        raise ValueError("Unknown channel lock mode: {}".format(mode))

    for n in sel:
        for a in attrs:
            plug = "{}.{}".format(n, a)
            if cmds.objExists(plug):
                try:
                    cmds.setAttr(plug, lock=lock, keyable=keyable, channelBox=False)
                except Exception:
                    pass
    return len(sel)
