# -*- coding: utf-8 -*-
"""Intuitive Control Styler: color swatches, slider line-width, curve scaling, auto side-color."""

from maya import cmds

from . import side_colors
from .math_utils import (
    euler_to_matrix,
    has_token,
    is_referenced,
    make_curve,
    short_name,
    undoable,
)

COLOR_PRESETS = [
    ("Blue (L)", side_colors.LEFT),
    ("Green (R)", side_colors.RIGHT),
    ("Yellow (C)", side_colors.CENTER),
    ("Red", (1.0, 0.22, 0.22)),
    ("Coral", (1.0, 0.45, 0.30)),
    ("Orange", (1.0, 0.60, 0.12)),
    ("Lime", (0.55, 0.92, 0.25)),
    ("Cyan", (0.18, 0.85, 0.92)),
    ("Sky", (0.35, 0.68, 1.0)),
    ("Purple", (0.68, 0.38, 1.0)),
    ("Pink", (1.0, 0.42, 0.78)),
    ("White", (0.96, 0.96, 0.96)),
]


def _collect_curve_transforms(scope="selected"):
    """Return unique transforms owning nurbsCurve shapes for scope ('selected'|'hierarchy'|'all')."""
    transforms = []
    seen = set()

    def _add_transform(node):
        if not cmds.objExists(node):
            return
        nt = cmds.objectType(node)
        if nt == "transform":
            if node not in seen:
                seen.add(node)
                transforms.append(node)
        elif nt == "nurbsCurve":
            parents = cmds.listRelatives(node, parent=True, fullPath=True) or []
            if parents and parents[0] not in seen:
                seen.add(parents[0])
                transforms.append(parents[0])

    if scope in ("selected", "hierarchy"):
        sel = cmds.ls(selection=True, long=True, objectsOnly=True) or []
        if not sel:
            raise RuntimeError("Select controllers first.")
        for node in sel:
            _add_transform(node)
            if scope == "hierarchy":
                desc = (
                    cmds.listRelatives(
                        node, allDescendents=True, type="transform", fullPath=True
                    )
                    or []
                )
                for d in desc:
                    _add_transform(d)
    else:
        shapes = cmds.ls(type="nurbsCurve", long=True) or []
        for s in shapes:
            parents = cmds.listRelatives(s, parent=True, fullPath=True) or []
            if parents and parents[0] not in seen:
                seen.add(parents[0])
                transforms.append(parents[0])

    return transforms


@undoable
def apply_controller_style(
    color_rgb,
    thickness,
    scope="selected",
    apply_color=True,
    apply_width=True,
):
    if not apply_color and not apply_width:
        raise RuntimeError("Enable at least one option (Color / Line Width).")

    transforms = _collect_curve_transforms(scope)
    count = 0
    for t in transforms:
        curve_shapes = (
            cmds.listRelatives(t, shapes=True, type="nurbsCurve", fullPath=True) or []
        )
        if not curve_shapes:
            continue
        changed = False
        for shape in curve_shapes:
            if is_referenced(shape):
                continue
            try:
                if apply_color:
                    cmds.setAttr(shape + ".overrideEnabled", 1)
                    cmds.setAttr(shape + ".overrideRGBColors", 1)
                    cmds.setAttr(
                        shape + ".overrideColorRGB",
                        color_rgb[0],
                        color_rgb[1],
                        color_rgb[2],
                    )
                if apply_width:
                    cmds.setAttr(shape + ".lineWidth", float(thickness))
                changed = True
            except Exception:
                pass
        if changed:
            count += 1

    if count == 0:
        raise RuntimeError(
            "No editable NURBS curve controllers found in the '{}' scope.".format(scope)
        )
    return count


def set_live_line_width(thickness, scope="selected"):
    """Lightweight lineWidth setter for real-time slider dragging (no error spam)."""
    try:
        transforms = _collect_curve_transforms(scope)
    except RuntimeError:
        return 0
    count = 0
    for t in transforms:
        shapes = (
            cmds.listRelatives(t, shapes=True, type="nurbsCurve", fullPath=True) or []
        )
        changed = False
        for s in shapes:
            if is_referenced(s):
                continue
            try:
                cmds.setAttr(s + ".lineWidth", float(thickness))
                changed = True
            except Exception:
                pass
        if changed:
            count += 1
    return count


def _editable_curve_shapes(t):
    return [
        s for s in (cmds.listRelatives(t, shapes=True, type="nurbsCurve", fullPath=True) or [])
        if not is_referenced(s)
    ]


def _cv_count(shape):
    spans = cmds.getAttr(shape + ".spans")
    degree = cmds.getAttr(shape + ".degree")
    # Periodic curves (form 2, e.g. circles) have `spans` unique CVs.
    return spans if cmds.getAttr(shape + ".form") == 2 else spans + degree


def _transform_cvs(scope, fn, empty_msg):
    """Apply fn(local_point) -> new_local_point to every CV, about the control's own pivot
    (object-space origin), so shapes stay centred on the control."""
    transforms = _collect_curve_transforms(scope)
    count = 0
    for t in transforms:
        changed = False
        for s in _editable_curve_shapes(t):
            try:
                for i in range(_cv_count(s)):
                    cv = "{}.cv[{}]".format(s, i)
                    cmds.xform(cv, os=True, t=fn(cmds.xform(cv, q=True, os=True, t=True)))
                changed = True
            except Exception:
                pass
        if changed:
            count += 1
    if count == 0:
        raise RuntimeError(empty_msg)
    return count


@undoable
def scale_controller_cvs(factor, scope="selected"):
    """Uniformly scale CVs of controllers in object space (preserves transform scale=1)."""
    f = float(factor)
    return _transform_cvs(
        scope, lambda p: (p[0] * f, p[1] * f, p[2] * f), "No editable controllers found to scale."
    )


@undoable
def rotate_controller_cvs(axis="X", angle=90.0, scope="selected"):
    """Rotate the curve SHAPE of controllers around their local X/Y/Z axis.

    Only CVs move: the control's transform, channels, and constraints are untouched.
    Works in Object mode or while in CV edit mode (selected CVs -> their whole curves).
    """
    axis = axis.upper()
    rot = euler_to_matrix([angle if a == axis else 0.0 for a in "XYZ"], 0)

    def fn(p):
        return (
            p[0] * rot[0][0] + p[1] * rot[1][0] + p[2] * rot[2][0],
            p[0] * rot[0][1] + p[1] * rot[1][1] + p[2] * rot[2][1],
            p[0] * rot[0][2] + p[1] * rot[1][2] + p[2] * rot[2][2],
        )

    return _transform_cvs(scope, fn, "No editable controllers found to rotate.")


def enter_cv_edit_mode(scope="selected"):
    """One click: switch the selected controllers to component (CV) mode and select ALL CVs.

    Then use Maya's Move / Rotate / Scale tools (W / E / R) to reshape the controls freely.
    """
    transforms = _collect_curve_transforms(scope)
    shapes = [s for t in transforms for s in _editable_curve_shapes(t)]
    if not shapes:
        raise RuntimeError("No editable NURBS curve controllers selected.")
    owners = list(dict.fromkeys(cmds.listRelatives(s, parent=True, fullPath=True)[0] for s in shapes))
    cmds.select(clear=True)
    cmds.selectMode(component=True)
    cmds.selectType(controlVertex=True)
    cmds.hilite(owners, replace=True)
    cmds.select(["{}.cv[*]".format(s) for s in shapes], replace=True)
    return len(owners)


def exit_cv_edit_mode():
    """Return to Object mode and re-select the controllers whose CVs were being edited."""
    objs = cmds.ls(selection=True, objectsOnly=True, long=True) or []
    owners = []
    for o in objs:
        if cmds.nodeType(o) == "nurbsCurve":
            o = (cmds.listRelatives(o, parent=True, fullPath=True) or [o])[0]
        if o not in owners:
            owners.append(o)
    hilited = cmds.ls(hilite=True, long=True) or []
    if hilited:
        cmds.hilite(hilited, unHilite=True)
    cmds.selectMode(object=True)
    if owners:
        cmds.select(owners, replace=True)
    return len(owners)


@undoable
def auto_color_by_side(
    scope="all",
    left_tok="hidari, _L, L_, Left",
    right_tok="migi, _R, R_, Right",
    col_left=side_colors.LEFT,
    col_mid=side_colors.CENTER,
    col_right=side_colors.RIGHT,
):
    """Automatically color controllers based on Left / Right / Center naming tokens."""
    transforms = _collect_curve_transforms(scope)
    from . import orient_fk, part_sense

    place = {}  # FK controls whose name has no side: by where their bones are
    joints = cmds.ls(type="joint", long=True) or []
    for j, side in part_sense.sides(joints).items():
        control = orient_fk.find_existing_control_for_joint(j) if side != "C" else None
        if control:
            place[(cmds.ls(control, long=True) or [control])[0]] = side
    count = 0
    for t in transforms:
        shapes = (
            cmds.listRelatives(t, shapes=True, type="nurbsCurve", fullPath=True) or []
        )
        if not shapes:
            continue
        name = short_name(t)
        side = "L" if has_token(name, left_tok) else "R" if has_token(name, right_tok) else place.get((cmds.ls(t, long=True) or [t])[0])
        if side == "L":
            rgb = col_left
        elif side == "R":
            rgb = col_right
        else:
            rgb = col_mid
        changed = False
        for s in shapes:
            if is_referenced(s):
                continue
            try:
                cmds.setAttr(s + ".overrideEnabled", 1)
                cmds.setAttr(s + ".overrideRGBColors", 1)
                cmds.setAttr(s + ".overrideColorRGB", rgb[0], rgb[1], rgb[2])
                changed = True
            except Exception:
                pass
        if changed:
            count += 1
    if count == 0:
        raise RuntimeError("No editable controllers found.")
    return count


@undoable
def replace_controller_shape(shape_name, normal="X", radius=None, scope="selected"):
    """Replace the NURBS curve shape on selected controllers while keeping transform/constraints."""
    transforms = _collect_curve_transforms(scope)
    count = 0
    for t in transforms:
        old_shapes = (
            cmds.listRelatives(t, shapes=True, type="nurbsCurve", fullPath=True) or []
        )
        if not old_shapes or any(is_referenced(s) for s in old_shapes):
            continue
        # Preserve color, line width, and approximate size
        rgb = None
        lw = 2.0
        try:
            if cmds.getAttr(old_shapes[0] + ".overrideRGBColors"):
                rgb = cmds.getAttr(old_shapes[0] + ".overrideColorRGB")[0]
            lw = cmds.getAttr(old_shapes[0] + ".lineWidth")
        except Exception:
            pass

        if radius is None:
            # Measure only this control's own curve shapes. Measuring the transform
            # would include every child control (whole FK chain) and blow up the size.
            bb = cmds.exactWorldBoundingBox(old_shapes)
            rad = max(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]) * 0.5
            rad = max(rad, 1e-3)
        else:
            rad = radius

        tmp = make_curve(shape_name, normal=normal, radius=rad)
        new_shapes = cmds.listRelatives(tmp, shapes=True, fullPath=True) or []
        cmds.delete(old_shapes)
        for ns in new_shapes:
            parented = cmds.parent(ns, t, shape=True, relative=True)[0]
            parented = cmds.rename(parented, short_name(t) + "Shape")
            try:
                cmds.setAttr(parented + ".lineWidth", lw)
                if rgb is not None:
                    cmds.setAttr(parented + ".overrideEnabled", 1)
                    cmds.setAttr(parented + ".overrideRGBColors", 1)
                    cmds.setAttr(parented + ".overrideColorRGB", rgb[0], rgb[1], rgb[2])
            except Exception:
                pass
        cmds.delete(tmp)
        count += 1

    if count == 0:
        raise RuntimeError("No editable controllers found to replace shape.")
    return count
