# -*- coding: utf-8 -*-
"""Custom NURBS Control Shape Library (Grid Preset Manager) for BONE2CTRL.

Features:
- 18 built-in studio control shapes (Body, Limbs, Face, Icons) ready out of the box.
- Captures ANY selected Maya NURBS curve transform (including multi-shape compound
  controllers) into a normalized persistent JSON library in Maya's user prefs folder
  so custom presets survive BONE2CTRL updates and Maya restarts.
- 1-click Replace Shape on selected control(s) (preserving constraints, attributes,
  hierarchy, and existing radius) OR 1-click Create New Control (at origin or on
  selected joint(s) with offset group + optional parentConstraint + side coloring).
- Export / Import `.json` preset packs for team sharing.
- Pure-math 2D vector projection helper for crisp Qt QPainter grid thumbnails.
"""

import json
import math
import os
import re
import time

from maya import cmds

from . import side_colors
from .i18n import T
from .math_utils import (
    char_unit,
    bone_length,
    has_token,
    is_curve_control,
    set_curve_color,
    set_curve_width,
    short_name,
    undoable,
    unique_name,
    world_pos,
)

CATEGORIES = ("All", "Custom", "Body", "Limbs", "Face", "Icons")
SAVE_CATEGORIES = ("Custom", "Body", "Limbs", "Face", "Icons")


# ---------------------------------------------------------------------------
# Pure-Math Curve Generators for Built-In Studio Presets (unit radius ~ 1.0)
# ---------------------------------------------------------------------------
def _circle_cvs(radius=1.0, plane="XZ", sides=24, cx=0.0, cy=0.0, cz=0.0):
    pts = []
    for i in range(sides + 1):
        a = 2.0 * math.pi * i / float(sides)
        c, s = math.cos(a) * radius, math.sin(a) * radius
        if plane == "XZ":
            pts.append([round(cx + c, 4), round(cy, 4), round(cz + s, 4)])
        elif plane == "XY":
            pts.append([round(cx + c, 4), round(cy + s, 4), round(cz, 4)])
        else:  # YZ
            pts.append([round(cx, 4), round(cy + c, 4), round(cz + s, 4)])
    return pts


def _shape(cvs, degree=1, form=0):
    return {"degree": int(degree), "form": int(form), "cvs": cvs}


def _build_builtin_presets():
    """Return 18 studio-ready NURBS control shape presets normalized to unit radius."""
    presets = []

    def _add(pid, name, category, color, shapes, line_width=2.0, view="auto"):
        presets.append({
            "id": pid,
            "name": name,
            "category": category,
            "builtin": True,
            "color": list(color),
            "line_width": float(line_width),
            "view": view,
            "shapes": shapes,
        })

    # 1. Circle (XZ horizontal)
    _add("builtin_circle", "Circle", "Body", (1.0, 0.85, 0.18),
         [_shape(_circle_cvs(1.0, "XZ", 28))], view="top")

    # 2. Double Circle (COG / Hips)
    _add("builtin_double_circle", "Double Circle", "Body", (1.0, 0.78, 0.15),
         [_shape(_circle_cvs(1.0, "XZ", 28)), _shape(_circle_cvs(0.74, "XZ", 24))], view="top")

    # 3. Square
    _add("builtin_square", "Square", "Body", (0.35, 0.82, 1.0),
         [_shape([[-1, 0, -1], [1, 0, -1], [1, 0, 1], [-1, 0, 1], [-1, 0, -1]])], view="top")

    # 4. Cube (3D)
    s = 0.72
    _add("builtin_cube", "Cube", "Body", (1.0, 0.85, 0.18), [
        _shape([
            [-s, -s, -s], [s, -s, -s], [s, -s, s], [-s, -s, s], [-s, -s, -s],
            [-s, s, -s], [s, s, -s], [s, -s, -s], [s, s, -s], [s, s, s],
            [s, -s, s], [s, s, s], [-s, s, s], [-s, -s, s], [-s, s, s], [-s, s, -s],
        ])
    ], view="iso")

    # 5. Sphere (3 orthogonal rings)
    _add("builtin_sphere", "Sphere", "Limbs", (1.0, 0.40, 0.28), [
        _shape(_circle_cvs(0.95, "XY", 24)),
        _shape(_circle_cvs(0.95, "XZ", 24)),
        _shape(_circle_cvs(0.95, "YZ", 24)),
    ], view="iso")

    # 6. Diamond (3D octahedron)
    _add("builtin_diamond", "Diamond", "Limbs", (0.35, 0.92, 0.78), [
        _shape([[0, 1, 0], [0.7, 0, 0], [0, -1, 0], [-0.7, 0, 0], [0, 1, 0],
                [0, 0, 0.7], [0, -1, 0], [0, 0, -0.7], [0, 1, 0]]),
        _shape([[0.7, 0, 0], [0, 0, 0.7], [-0.7, 0, 0], [0, 0, -0.7], [0.7, 0, 0]]),
    ], view="iso")

    # 7. Four Arrows (Master / Root)
    _add("builtin_four_arrows", "Four Arrows", "Body", (1.0, 0.88, 0.18), [_shape([
        [0, 0, 1.0], [0.28, 0, 0.62], [0.12, 0, 0.62], [0.12, 0, 0.12],
        [0.62, 0, 0.12], [0.62, 0, 0.28], [1.0, 0, 0], [0.62, 0, -0.28],
        [0.62, 0, -0.12], [0.12, 0, -0.12], [0.12, 0, -0.62], [0.28, 0, -0.62],
        [0, 0, -1.0], [-0.28, 0, -0.62], [-0.12, 0, -0.62], [-0.12, 0, -0.12],
        [-0.62, 0, -0.12], [-0.62, 0, -0.28], [-1.0, 0, 0], [-0.62, 0, 0.28],
        [-0.62, 0, 0.12], [-0.12, 0, 0.12], [-0.12, 0, 0.62], [-0.28, 0, 0.62],
        [0, 0, 1.0],
    ])], view="top")

    # 8. Foot Sole (IK Foot)
    _add("builtin_foot", "Foot", "Limbs", (1.0, 0.30, 0.30), [_shape([
        [-0.36, 0, -0.72], [0.36, 0, -0.72], [0.46, 0, -0.10], [0.54, 0, 0.58],
        [0.34, 0, 0.96], [0.0, 0, 1.04], [-0.34, 0, 0.96], [-0.54, 0, 0.58],
        [-0.46, 0, -0.10], [-0.36, 0, -0.72],
    ])], view="top")

    # 9. Clavicle Arc (3D curved shoulder bar)
    _add("builtin_clavicle", "Clavicle Arc", "Body", (1.0, 0.55, 0.22), [_shape([
        [0.0, 0.10, -0.22], [0.35, 0.52, -0.24], [0.85, 0.56, -0.18], [1.0, 0.22, 0.0],
        [0.85, 0.56, 0.18], [0.35, 0.52, 0.24], [0.0, 0.10, 0.22], [0.0, 0.10, -0.22],
    ])], view="iso")

    # 10. Pin / Lollipop (Finger / Switch)
    _add("builtin_pin", "Pin", "Limbs", (1.0, 0.85, 0.22), [
        _shape([[0, 0, 0], [0, 0.62, 0]]),
        _shape(_circle_cvs(0.32, "XY", 18, 0.0, 0.94, 0.0)),
        _shape(_circle_cvs(0.32, "YZ", 18, 0.0, 0.94, 0.0)),
    ], view="front")

    # 11. Single Arrow
    _add("builtin_arrow", "Arrow", "Icons", (0.42, 0.88, 1.0), [_shape([
        [0, 0, 1.0], [0.48, 0, 0.22], [0.20, 0, 0.22], [0.20, 0, -0.95],
        [-0.20, 0, -0.95], [-0.20, 0, 0.22], [-0.48, 0, 0.22], [0, 0, 1.0],
    ])], view="top")

    # 12. Curved Double Arrow (Rotation icon)
    arc_out, arc_in = [], []
    for i in range(13):
        a = math.radians(-120.0 + 240.0 * (i / 12.0))
        arc_out.append([round(math.cos(a) * 0.95, 4), 0.0, round(math.sin(a) * 0.95, 4)])
        arc_in.append([round(math.cos(a) * 0.68, 4), 0.0, round(math.sin(a) * 0.68, 4)])
    _add("builtin_curved_arrow", "Curved Arrow", "Icons", (0.52, 0.92, 0.66), [_shape(
        arc_out
        + [[-0.65, 0, 0.98], [-0.72, 0, 0.45], [-0.30, 0, 0.52]]
        + list(reversed(arc_in))
        + [[-0.30, 0, -0.52], [-0.72, 0, -0.45], [-0.65, 0, -0.98], arc_out[0]]
    )], view="top")

    # 13. Cross / Plus (Switch)
    _add("builtin_cross", "Cross", "Icons", (1.0, 0.90, 0.22), [_shape([
        [-0.25, 0.95, 0], [0.25, 0.95, 0], [0.25, 0.25, 0], [0.95, 0.25, 0],
        [0.95, -0.25, 0], [0.25, -0.25, 0], [0.25, -0.95, 0], [-0.25, -0.95, 0],
        [-0.25, -0.25, 0], [-0.95, -0.25, 0], [-0.95, 0.25, 0], [-0.25, 0.25, 0],
        [-0.25, 0.95, 0],
    ])], view="front")

    # 14. Gear / Cog (Settings / Switch)
    gear = []
    teeth = 8
    for i in range(teeth * 4):
        a = 2.0 * math.pi * i / float(teeth * 4)
        r = 0.98 if (i % 4) in (1, 2) else 0.72
        gear.append([round(math.cos(a) * r, 4), round(math.sin(a) * r, 4), 0.0])
    gear.append(gear[0])
    _add("builtin_gear", "Gear", "Icons", (0.78, 0.84, 0.96), [
        _shape(gear), _shape(_circle_cvs(0.36, "XY", 16))
    ], view="front")

    # 15. Eye Icon (Almond eye + iris!)
    upper_lid = [[-1.0, 0.0, 0], [-0.65, 0.38, 0], [-0.20, 0.54, 0], [0.20, 0.54, 0], [0.65, 0.38, 0], [1.0, 0.0, 0]]
    lower_lid = [[1.0, 0.0, 0], [0.62, -0.34, 0], [0.18, -0.46, 0], [-0.18, -0.46, 0], [-0.62, -0.34, 0], [-1.0, 0.0, 0]]
    _add("builtin_eye", "Eye Icon", "Face", (0.35, 0.80, 1.0), [
        _shape(upper_lid + lower_lid[1:]),
        _shape(_circle_cvs(0.34, "XY", 18)),
        _shape(_circle_cvs(0.12, "XY", 10)),
    ], view="front")

    # 16. Eyebrow Arch
    _add("builtin_brow", "Eyebrow", "Face", (0.35, 0.92, 0.66), [_shape([
        [-0.98, -0.18, 0], [-0.60, 0.24, 0], [0.05, 0.38, 0], [0.65, 0.20, 0], [0.98, -0.12, 0],
        [0.62, 0.02, 0], [0.02, 0.14, 0], [-0.58, 0.04, 0], [-0.98, -0.18, 0],
    ])], view="front")

    # 17. Lips Icon (Cupid's bow upper lip + full lower lip + parting line!)
    _add("builtin_lips", "Lips", "Face", (1.0, 0.45, 0.62), [
        _shape([
            [-1.0, 0.0, 0], [-0.55, 0.32, 0], [-0.22, 0.42, 0], [0.0, 0.26, 0],
            [0.22, 0.42, 0], [0.55, 0.32, 0], [1.0, 0.0, 0],
            [0.58, -0.36, 0], [0.22, -0.50, 0], [-0.22, -0.50, 0], [-0.58, -0.36, 0], [-1.0, 0.0, 0],
        ]),
        _shape([[-0.92, 0.0, 0], [-0.35, -0.05, 0], [0.0, -0.02, 0], [0.35, -0.05, 0], [0.92, 0.0, 0]]),
    ], view="front")

    # 18. Hand Mitten (Finger Roll / Hand icon)
    _add("builtin_hand", "Hand", "Limbs", (1.0, 0.68, 0.32), [
        _shape([
            [-0.45, -0.82, 0], [0.45, -0.82, 0], [0.55, -0.15, 0], [0.50, 0.32, 0],
            [-0.50, 0.32, 0], [-0.55, -0.15, 0], [-0.45, -0.82, 0],
        ]),
        _shape([[-0.36, 0.38, 0], [-0.36, 0.80, 0]]),
        _shape([[-0.12, 0.38, 0], [-0.12, 0.94, 0]]),
        _shape([[0.12, 0.38, 0], [0.12, 0.90, 0]]),
        _shape([[0.36, 0.38, 0], [0.36, 0.72, 0]]),
        _shape([[-0.60, -0.18, 0], [-0.95, 0.16, 0]]),
    ], view="front")

    return presets


BUILTIN_PRESETS = _build_builtin_presets()


# ---------------------------------------------------------------------------
# Persistent User Library Storage
# ---------------------------------------------------------------------------
def library_file_path():
    """Return persistent JSON file path inside Maya's user prefs directory."""
    try:
        pref_dir = cmds.internalVar(userPrefDir=True)
        if pref_dir and os.path.isdir(pref_dir):
            return os.path.join(pref_dir, "kallos_ctrl_library.json")
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), ".kallos_ctrl_library.json")


def load_user_presets(path=None):
    fp = path or library_file_path()
    if not os.path.isfile(fp):
        return []
    try:
        with open(fp, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        items = data.get("presets", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
        out = []
        for p in items:
            if isinstance(p, dict) and p.get("name") and p.get("shapes"):
                entry = dict(p)
                entry["builtin"] = False
                entry.setdefault("category", "Custom")
                entry.setdefault("color", [1.0, 0.85, 0.18])
                entry.setdefault("line_width", 2.0)
                entry.setdefault("view", "auto")
                entry.setdefault("id", _make_preset_id(entry["name"]))
                out.append(entry)
        return out
    except Exception:
        return []


def save_user_presets(presets, path=None):
    fp = path or library_file_path()
    os.makedirs(os.path.dirname(fp) or ".", exist_ok=True)
    clean = [dict(p, builtin=False) for p in presets if not p.get("builtin")]
    payload = {"format": "kallos_ctrl_library_v1", "presets": clean}
    with open(fp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2)
    return fp


def list_all_presets(category="All", search="", path=None):
    """Return user presets (first!) + built-in presets filtered by category & search query."""
    user = load_user_presets(path=path)
    combined = list(user) + list(BUILTIN_PRESETS)
    q = (search or "").strip().lower()
    out = []
    for p in combined:
        if category and category != "All":
            if category == "Custom":
                if p.get("builtin"):
                    continue
            elif p.get("category") != category:
                continue
        if q and q not in p.get("name", "").lower() and q not in p.get("category", "").lower():
            continue
        out.append(p)
    return out


def _make_preset_id(name):
    slug = re.sub(r"[^a-z0-9]+", "_", (name or "ctrl").lower()).strip("_") or "ctrl"
    return "usr_{}_{}".format(slug, int(time.time() * 1000) % 1000000)


# ---------------------------------------------------------------------------
# Pure-Math Normalization & 2D Thumbnail Projection (offline-testable!)
# ---------------------------------------------------------------------------
def normalize_shapes(shapes):
    """Center and scale extracted curve shapes to fit cleanly inside unit radius `1.0`."""
    all_pts = [pt for sh in shapes for pt in (sh.get("cvs") or [])]
    if not all_pts:
        return shapes
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    zs = [p[2] for p in all_pts]
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    cz = (min(zs) + max(zs)) * 0.5
    max_r = max(math.sqrt((p[0] - cx) ** 2 + (p[1] - cy) ** 2 + (p[2] - cz) ** 2) for p in all_pts)
    inv_r = (1.0 / max_r) if max_r > 1e-6 else 1.0

    norm_list = []
    for sh in shapes:
        new_cvs = [
            [round((p[0] - cx) * inv_r, 5), round((p[1] - cy) * inv_r, 5), round((p[2] - cz) * inv_r, 5)]
            for p in (sh.get("cvs") or [])
        ]
        item = {"degree": int(sh.get("degree", 1)), "form": int(sh.get("form", 0)), "cvs": new_cvs}
        if sh.get("knots"):
            item["knots"] = list(sh["knots"])
        norm_list.append(item)
    return norm_list


def project_preset_2d(preset, size=84, pad=11):
    """Project a preset's 3D curve shapes into 2D pixel polylines inside `(size, size)`."""
    shapes = preset.get("shapes") or []
    all_pts = [pt for sh in shapes for pt in (sh.get("cvs") or [])]
    if not all_pts:
        return []

    view = preset.get("view", "auto")
    if view == "auto":
        rx = max(p[0] for p in all_pts) - min(p[0] for p in all_pts)
        ry = max(p[1] for p in all_pts) - min(p[1] for p in all_pts)
        rz = max(p[2] for p in all_pts) - min(p[2] for p in all_pts)
        if ry < max(rx, rz) * 0.15:
            view = "top"
        elif rz < max(rx, ry) * 0.15:
            view = "front"
        else:
            view = "iso"

    def _proj(p):
        x, y, z = float(p[0]), float(p[1]), float(p[2])
        if view == "top":
            return (x, -z)
        if view == "front":
            return (x, -y)
        # Clean studio 3/4 isometric projection
        ax = math.radians(32.0)
        ay = math.radians(24.0)
        x1 = x * math.cos(ax) - z * math.sin(ax)
        z1 = x * math.sin(ax) + z * math.cos(ax)
        y2 = y * math.cos(ay) - z1 * math.sin(ay)
        return (x1, -y2)

    raw_lines = []
    p2_all = []
    for sh in shapes:
        cvs = sh.get("cvs") or []
        if len(cvs) < 2:
            continue
        pts = [_proj(p) for p in cvs]
        if sh.get("form") in (1, 2) and pts[0] != pts[-1]:
            pts.append(pts[0])
        raw_lines.append(pts)
        p2_all.extend(pts)

    if not p2_all:
        return []
    min_x = min(p[0] for p in p2_all)
    max_x = max(p[0] for p in p2_all)
    min_y = min(p[1] for p in p2_all)
    max_y = max(p[1] for p in p2_all)
    span = max(max_x - min_x, max_y - min_y, 1e-4)
    avail = max(float(size - 2 * pad), 8.0)
    scale = avail / span
    cx = (min_x + max_x) * 0.5
    cy = (min_y + max_y) * 0.5
    half = size * 0.5

    return [
        [(half + (x - cx) * scale, half + (y - cy) * scale) for x, y in line]
        for line in raw_lines
    ]


# ---------------------------------------------------------------------------
# Maya Capture & Apply
# ---------------------------------------------------------------------------
def _read_curve_color_and_width(xform, shapes):
    rgb = [1.0, 0.85, 0.18]
    width = 2.0
    for node in list(shapes) + [xform]:
        try:
            if cmds.getAttr(node + ".overrideEnabled"):
                if cmds.getAttr(node + ".overrideRGBColors"):
                    c = cmds.getAttr(node + ".overrideColorRGB")[0]
                    if any(v > 1e-3 for v in c):
                        rgb = [round(float(v), 3) for v in c]
                        break
        except Exception:
            pass
    for shp in shapes:
        try:
            w = float(cmds.getAttr(shp + ".lineWidth"))
            if w > 0:
                width = round(w, 2)
                break
        except Exception:
            pass
    return rgb, width


def capture_selected_preset(name, category="Custom", path=None):
    """Capture the selected Maya NURBS curve controller (all shapes) and save it as a preset."""
    name = (name or "").strip()
    if not name:
        raise RuntimeError(T("Enter a name for the preset first."))
    sel = cmds.ls(selection=True, long=True, transforms=True) or []
    if not sel:
        raise RuntimeError(T("Select a NURBS curve controller in Maya first."))
    xform = sel[0]
    shape_nodes = cmds.listRelatives(xform, shapes=True, type="nurbsCurve", noIntermediate=True, fullPath=True) or []
    if not shape_nodes:
        raise RuntimeError(T("Selected object '{}' has no NURBS curve shapes.").format(short_name(xform)))

    extracted = []
    for shp in shape_nodes:
        deg = int(cmds.getAttr(shp + ".degree"))
        spans = int(cmds.getAttr(shp + ".spans"))
        form = int(cmds.getAttr(shp + ".form"))
        num_cvs = spans + deg if form != 2 else spans
        cvs = []
        for i in range(num_cvs):
            pt = cmds.xform("{}.cv[{}]".format(shp, i), q=True, objectSpace=True, t=True)
            cvs.append([float(pt[0]), float(pt[1]), float(pt[2])])
        if form == 2 and len(cvs) >= deg:
            cvs = cvs + cvs[:deg]
        if len(cvs) >= 2:
            extracted.append({"degree": deg, "form": form, "cvs": cvs})

    if not extracted:
        raise RuntimeError(T("Could not extract any valid CVs from '{}'.").format(short_name(xform)))

    rgb, width = _read_curve_color_and_width(xform, shape_nodes)
    norm_shapes = normalize_shapes(extracted)

    preset = {
        "id": _make_preset_id(name),
        "name": name,
        "category": category if category in SAVE_CATEGORIES else "Custom",
        "builtin": False,
        "color": rgb,
        "line_width": width,
        "view": "auto",
        "shapes": norm_shapes,
    }
    existing = load_user_presets(path=path)
    # Overwrite if same custom name already exists
    replaced = False
    for idx, p in enumerate(existing):
        if p.get("name", "").lower() == name.lower():
            preset["id"] = p["id"]
            existing[idx] = preset
            replaced = True
            break
    if not replaced:
        existing.insert(0, preset)
    save_user_presets(existing, path=path)
    return preset, replaced


def delete_user_preset(preset_id, path=None):
    existing = load_user_presets(path=path)
    kept = [p for p in existing if p.get("id") != preset_id]
    if len(kept) == len(existing):
        raise RuntimeError(T("Built-in presets cannot be deleted."))
    save_user_presets(kept, path=path)
    return True


def rename_user_preset(preset_id, new_name, path=None):
    new_name = (new_name or "").strip()
    if not new_name:
        raise RuntimeError(T("Enter a valid preset name."))
    existing = load_user_presets(path=path)
    for p in existing:
        if p.get("id") == preset_id:
            p["name"] = new_name
            save_user_presets(existing, path=path)
            return p
    raise RuntimeError(T("Built-in presets cannot be renamed."))


def export_user_presets(dst_path, path=None):
    user = load_user_presets(path=path)
    if not user:
        raise RuntimeError(T("No custom presets saved yet."))
    save_user_presets(user, path=dst_path)
    return len(user)


def import_user_presets(src_path, path=None):
    incoming = load_user_presets(path=src_path)
    if not incoming:
        raise RuntimeError(T("No valid control presets found in that JSON file."))
    existing = load_user_presets(path=path)
    by_name = {p["name"].lower(): i for i, p in enumerate(existing)}
    added = 0
    for item in incoming:
        k = item["name"].lower()
        if k in by_name:
            existing[by_name[k]] = item
        else:
            existing.insert(0, item)
        added += 1
    save_user_presets(existing, path=path)
    return added


def _rotate_cv_for_normal(pt, normal):
    x, y, z = pt
    if normal == "X":
        return (y, -x, z)
    if normal == "Z":
        return (x, -z, y)
    return (x, y, z)


def _create_preset_transform(preset, name, scale=1.0, normal="Y"):
    """Instantiate a Maya transform containing all NURBS curve shapes of `preset`."""
    xform = cmds.ls(cmds.group(empty=True, name=unique_name(name)), long=True)[0]
    sc = max(float(scale), 0.01)
    for idx, sh in enumerate(preset.get("shapes") or []):
        cvs = sh.get("cvs") or []
        if len(cvs) < 2:
            continue
        pts = [_rotate_cv_for_normal((p[0] * sc, p[1] * sc, p[2] * sc), normal) for p in cvs]
        deg = max(1, min(3, int(sh.get("degree", 1))))
        if len(pts) <= deg:
            deg = 1
        form = int(sh.get("form", 0))
        if form == 2 and len(pts) >= deg + 2:
            try:
                tmp = cmds.curve(degree=deg, periodic=True, point=pts)
            except Exception:
                tmp = cmds.curve(degree=deg, point=pts)
        else:
            tmp = cmds.curve(degree=deg, point=pts)
        for shp in cmds.listRelatives(tmp, shapes=True, fullPath=True) or []:
            cmds.parent(shp, xform, shape=True, relative=True)
        cmds.delete(tmp)
    for i, shp in enumerate(cmds.listRelatives(xform, shapes=True, type="nurbsCurve", fullPath=True) or []):
        cmds.rename(shp, short_name(xform) + "Shape" + ("" if i == 0 else str(i)))
    return xform


def _existing_control_radius(ctrl):
    shapes = cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", noIntermediate=True, fullPath=True) or []
    max_r = 0.0
    for shp in shapes:
        deg = cmds.getAttr(shp + ".degree")
        spans = cmds.getAttr(shp + ".spans")
        for i in range(spans + deg):
            try:
                p = cmds.xform("{}.cv[{}]".format(shp, i), q=True, objectSpace=True, t=True)
                max_r = max(max_r, math.sqrt(p[0] * p[0] + p[1] * p[1] + p[2] * p[2]))
            except Exception:
                break
    return max_r if max_r > 1e-4 else 2.5


@undoable
def apply_preset_replace(preset, scale=1.0, normal="Y", apply_color=False, apply_width=False):
    """Replace the NURBS shape(s) on every selected control curve cleanly (preserves rig & constraints)."""
    sel = [n for n in (cmds.ls(selection=True, long=True, transforms=True) or []) if is_curve_control(n)]
    if not sel:
        raise RuntimeError(T("Select one or more NURBS curve controllers to replace their shape."))
    updated = 0
    for ctrl in sel:
        old_shapes = cmds.listRelatives(ctrl, shapes=True, type="nurbsCurve", noIntermediate=True, fullPath=True) or []
        old_rgb, old_width = _read_curve_color_and_width(ctrl, old_shapes)
        rad = _existing_control_radius(ctrl) * float(scale)

        tmp = _create_preset_transform(preset, "__tmp_shape__", scale=rad, normal=normal)
        new_shapes = cmds.listRelatives(tmp, shapes=True, type="nurbsCurve", fullPath=True) or []
        if old_shapes:
            cmds.delete(old_shapes)
        for i, shp in enumerate(new_shapes):
            parented = cmds.parent(shp, ctrl, shape=True, relative=True)[0]
            cmds.rename(parented, short_name(ctrl) + "Shape" + ("" if i == 0 else str(i)))
        cmds.delete(tmp)

        set_curve_color(ctrl, preset.get("color", old_rgb) if apply_color else old_rgb)
        set_curve_width(ctrl, preset.get("line_width", old_width) if apply_width else old_width)
        updated += 1
    cmds.select(sel, replace=True)
    return updated


@undoable
def apply_preset_create(
    preset,
    scale=1.0,
    normal="Y",
    constrain_joint=True,
    use_side_color=True,
    left_tok="_L, L_, hidari",
    right_tok="_R, R_, migi",
    col_left=side_colors.LEFT,
    col_mid=side_colors.CENTER,
    col_right=side_colors.RIGHT,
):
    """Create new controller(s) from `preset` at selected joint(s)/transform(s), or at origin if none selected."""
    sel = cmds.ls(selection=True, long=True, transforms=True) or []
    created = []
    if not sel:
        base = re.sub(r"[^A-Za-z0-9_]", "_", preset.get("name", "Ctrl")).strip("_") or "Ctrl"
        ctrl = _create_preset_transform(preset, base + "_ctrl", scale=max(float(scale) * 5.0, 0.5), normal=normal)
        set_curve_color(ctrl, preset.get("color", col_mid))
        set_curve_width(ctrl, preset.get("line_width", 2.0))
        cmds.select(ctrl, replace=True)
        return [ctrl]

    for target in sel:
        sn = short_name(target)
        is_j = (cmds.nodeType(target) == "joint")
        rad = (max(bone_length(target) * 0.45, 1.2 * char_unit(target)) if is_j else 4.0) * float(scale)
        off = cmds.ls(cmds.group(empty=True, name=unique_name(sn + "_ctrl_offset")), long=True)[0]
        cmds.matchTransform(off, target, position=True, rotation=True)
        ctrl = _create_preset_transform(preset, sn + "_ctrl", scale=rad, normal=normal)
        ctrl = cmds.parent(ctrl, off, relative=True)[0]
        ctrl = cmds.ls(off + "|" + short_name(ctrl), long=True)[0]

        if use_side_color:
            if has_token(sn, left_tok):
                rgb = col_left
            elif has_token(sn, right_tok):
                rgb = col_right
            else:
                rgb = preset.get("color", col_mid)
        else:
            rgb = preset.get("color", col_mid)
        set_curve_color(ctrl, rgb)
        set_curve_width(ctrl, preset.get("line_width", 2.0))

        if is_j and constrain_joint:
            cmds.addAttr(ctrl, longName="rtControlRole", dataType="string")
            cmds.setAttr(ctrl + ".rtControlRole", "FK", type="string")
            cmds.addAttr(ctrl, longName="rtDrivenJoint", dataType="string")
            cmds.setAttr(ctrl + ".rtDrivenJoint", sn, type="string")
            pc = cmds.parentConstraint(ctrl, target, maintainOffset=True)[0]
            cmds.setAttr(pc + ".interpType", 2)
        created.append(ctrl)

    cmds.select(created, replace=True)
    return created
