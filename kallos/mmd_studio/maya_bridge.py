# -*- coding: utf-8 -*-
"""Clean-room OpenMaya API 2.0 MMD importer & PMX 2.0 exporter for BONE2CTRL.

Converts between MMD's left-handed Y-up (-Z front) coordinate system and Maya's
right-handed Y-up (+Z front) coordinate system using the reflection S = diag(1, 1, -1).
"""

from __future__ import annotations

import ctypes
import hashlib
import json
import math
import os
import shutil
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma
import maya.cmds as cmds

from . import inherit, maya_textures
from .engine.model import (
    BoneFlags,
    BoneWeight,
    MmdBone,
    MmdMaterial,
    MmdModel,
    MmdMorph,
    MmdTexture,
    MmdVertex,
    MorphType,
    VertexMorphOffset,
    WeightType,
)
from .engine.naming import to_maya_identifier, unique_identifiers
from .engine.pmx import save_pmx
from .logging_utils import safe_print as print
from .textures import Resolver

# Standard Maya place2dTexture -> file UV attribute connections (also used by maya_textures.audit)
UV_CONNECTIONS: Tuple[Tuple[str, str], ...] = (
    ("coverage", "coverage"),
    ("translateFrame", "translateFrame"),
    ("rotateFrame", "rotateFrame"),
    ("mirrorU", "mirrorU"),
    ("mirrorV", "mirrorV"),
    ("stagger", "stagger"),
    ("wrapU", "wrapU"),
    ("wrapV", "wrapV"),
    ("repeatUV", "repeatUV"),
    ("offset", "offset"),
    ("rotateUV", "rotateUV"),
    ("noiseUV", "noiseUV"),
    ("vertexUvOne", "vertexUvOne"),
    ("vertexUvTwo", "vertexUvTwo"),
    ("vertexUvThree", "vertexUvThree"),
    ("vertexCameraOne", "vertexCameraOne"),
    ("outUV", "uv"),
    ("outUvFilterSize", "uvFilterSize"),
)

_SHADER_TYPES = {
    1: ("blinn", "color"),
    2: ("phong", "color"),
    3: ("lambert", "color"),
    4: ("standardSurface", "baseColor"),
}


# ---------------------------------------------------------------------------
# Coordinate & Math Helpers
# ---------------------------------------------------------------------------

def _mobject(name: str) -> om.MObject:
    sel = om.MSelectionList()
    sel.add(name)
    return sel.getDependNode(0)


def _dag_path(name: str) -> om.MDagPath:
    sel = om.MSelectionList()
    sel.add(name)
    return sel.getDagPath(0)


def _normalize3(v: Sequence[float]) -> Optional[Tuple[float, float, float]]:
    length = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if length < 1e-8:
        return None
    return (v[0] / length, v[1] / length, v[2] / length)


def _cross3(a: Sequence[float], b: Sequence[float]) -> Tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _pmx_local_axes_to_maya_rot(
    local_x: Sequence[float], local_z: Sequence[float]
) -> Optional[om.MMatrix]:
    """Convert PMX left-handed local (X, Z) axes into a Maya right-handed 4x4 rotation matrix."""
    xm = _normalize3((local_x[0], local_x[1], -local_x[2]))
    zm_hint = _normalize3((-local_z[0], -local_z[1], local_z[2]))
    if xm is None or zm_hint is None:
        return None
    ym = _normalize3(_cross3(zm_hint, xm))
    if ym is None:
        return None
    zm = _normalize3(_cross3(xm, ym))
    if zm is None:
        return None
    # Maya uses row-major basis rows: row0=X, row1=Y, row2=Z
    return om.MMatrix(
        (
            xm[0], xm[1], xm[2], 0.0,
            ym[0], ym[1], ym[2], 0.0,
            zm[0], zm[1], zm[2], 0.0,
            0.0, 0.0, 0.0, 1.0,
        )
    )


def _maya_joint_world_to_pmx_local_axes(
    joint: str, tol: float = 1e-6
) -> Optional[Tuple[Tuple[float, float, float], Tuple[float, float, float]]]:
    """Inverse of `_pmx_local_axes_to_maya_rot`: Maya world rotation -> PMX (local_x, local_z)."""
    mat = om.MTransformationMatrix(om.MMatrix(cmds.xform(joint, q=True, ws=True, matrix=True))).asRotateMatrix()
    if mat.isEquivalent(om.MMatrix.kIdentity, tol):
        return None
    lx = (mat.getElement(0, 0), mat.getElement(0, 1), -mat.getElement(0, 2))
    lz = (-mat.getElement(2, 0), -mat.getElement(2, 1), mat.getElement(2, 2))
    return lx, lz


def _set_str_attr(node: str, attr: str, value: str) -> None:
    if not cmds.attributeQuery(attr, node=node, exists=True):
        cmds.addAttr(node, longName=attr, dataType="string")
    cmds.setAttr(f"{node}.{attr}", value, type="string")


def _unique_dag_name(base: str) -> str:
    if not cmds.objExists(base):
        return base
    i = 1
    while cmds.objExists(f"{base}_{i}"):
        i += 1
    return f"{base}_{i}"


# ---------------------------------------------------------------------------
# Shader & Texture Creation (Smart Per-Material Alpha + VP2 Depth Peeling)
# ---------------------------------------------------------------------------

_ALPHA_OPAQUE_THRESHOLD = 248


def _read_image_alpha(image_path: str) -> Optional[Tuple[int, int, bytes]]:
    """Return (width, height, alpha_bytes) if image has any pixel with alpha < threshold, else None.

    Returns False-y None when image is fully opaque (RGB or RGBA with all alpha >= 248) or unreadable.
    """
    if not image_path or not os.path.isfile(image_path):
        return None
    try:
        img = om.MImage()
        img.readFromFile(image_path)
        w, h = img.getSize()
        if w <= 0 or h <= 0 or img.depth() < 4:
            return None
        raw = (ctypes.c_ubyte * (w * h * 4)).from_address(int(img.pixels()))
        alphas = bytes(raw)[3::4]
        if min(alphas) >= _ALPHA_OPAQUE_THRESHOLD:
            return None
        return (w, h, alphas)
    except Exception:
        return None


def _material_uv_has_transparency(
    model: MmdModel,
    face_start: int,
    face_count: int,
    alpha_data: Optional[Tuple[int, int, bytes]],
) -> bool:
    """True only if this material's UV island actually samples pixels with alpha < threshold."""
    if alpha_data is None or face_count <= 0:
        return False
    w, h, alphas = alpha_data
    wm1 = w - 1
    hm1 = h - 1
    verts = model.vertices
    n_verts = len(verts)
    end = min(len(model.faces), face_start + face_count)

    def _is_trans(u: float, v: float) -> bool:
        px = int((u % 1.0) * wm1)
        py = int(((1.0 - v) % 1.0) * hm1)
        return alphas[py * w + px] < _ALPHA_OPAQUE_THRESHOLD

    checked_v = set()
    for fi in range(face_start, end):
        a, b, c = model.faces[fi]
        if not (0 <= a < n_verts and 0 <= b < n_verts and 0 <= c < n_verts):
            continue
        ua, va = verts[a].uv
        ub, vb = verts[b].uv
        uc, vc = verts[c].uv
        for vi, (u, v) in ((a, (ua, va)), (b, (ub, vb)), (c, (uc, vc))):
            if vi not in checked_v:
                checked_v.add(vi)
                if _is_trans(u, v):
                    return True
        # Sample centroid & edge midpoints too so large decal quads with opaque corners are caught
        if _is_trans((ua + ub + uc) / 3.0, (va + vb + vc) / 3.0):
            return True
        if _is_trans((ua + ub) * 0.5, (va + vb) * 0.5):
            return True
        if _is_trans((ub + uc) * 0.5, (vb + vc) * 0.5):
            return True
        if _is_trans((uc + ua) * 0.5, (vc + va) * 0.5):
            return True
    return False


def _wire_partial_alpha(fnode: str, shader: str, shader_type: str, factor: float) -> None:
    """Combine texture alpha with PMX material diffuse alpha (0 < factor < 1)."""
    md = cmds.shadingNode("multiplyDivide", asUtility=True, name=f"{shader}_alphaMul")
    cmds.connectAttr(f"{fnode}.outAlpha", f"{md}.input1X", force=True)
    cmds.setAttr(f"{md}.input2X", factor)
    if shader_type == "standardSurface":
        for ch in "RGB":
            cmds.connectAttr(f"{md}.outputX", f"{shader}.opacity{ch}", force=True)
    else:
        rev = cmds.shadingNode("reverse", asUtility=True, name=f"{shader}_alphaRev")
        cmds.connectAttr(f"{md}.outputX", f"{rev}.inputX", force=True)
        for ch in "RGB":
            cmds.connectAttr(f"{rev}.outputX", f"{shader}.transparency{ch}", force=True)


def _create_materials(
    model: MmdModel,
    model_path: str,
    material_mode: int,
    resolver: Resolver,
    texture_options: dict,
) -> Tuple[List[str], bool]:
    """Create one Maya shadingGroup per MMD material. Returns (shading_groups, has_transparent)."""
    if material_mode == 0 or not model.materials:
        return ["initialShadingGroup"] * max(1, len(model.materials)), False

    shader_type, color_attr = _SHADER_TYPES.get(material_mode, ("blinn", "color"))
    roots = texture_options.get("roots", ())
    cache_dir = texture_options.get("cache_dir")
    ascii_cache = bool(texture_options.get("ascii_cache", True))

    # Cache file nodes per (texture_index, rounded_diffuse_tint) and alpha data per texture_index
    tex_file_nodes: Dict[Tuple[int, Tuple[int, int, int]], str] = {}
    tex_alpha_cache: Dict[int, Optional[Tuple[int, int, bytes]]] = {}
    shading_groups: List[str] = []
    has_transparent = False
    mat_names = unique_identifiers(
        [m.name or f"mat_{i}" for i, m in enumerate(model.materials)], fallback="mmdMat"
    )

    face_cursor = 0
    for mi, mat in enumerate(model.materials):
        fc = mat.face_count
        mat_face_start = face_cursor
        face_cursor += fc

        sh_name = _unique_dag_name(f"{mat_names[mi]}_mat")
        shader = cmds.shadingNode(shader_type, asShader=True, name=sh_name)
        sg = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=f"{shader}SG")
        cmds.connectAttr(f"{shader}.outColor", f"{sg}.surfaceShader", force=True)
        _set_str_attr(shader, "namae", mat.name or "")

        dr, dg, db, da = (
            max(0.0, min(1.0, float(mat.diffuse[0]))),
            max(0.0, min(1.0, float(mat.diffuse[1]))),
            max(0.0, min(1.0, float(mat.diffuse[2]))),
            max(0.0, min(1.0, float(mat.diffuse[3]))),
        )
        sr, sg_c, sb = (
            max(0.0, min(1.0, float(mat.specular[0]))),
            max(0.0, min(1.0, float(mat.specular[1]))),
            max(0.0, min(1.0, float(mat.specular[2]))),
        )
        has_spec = max(sr, sg_c, sb) > 1e-4

        # In MMD, untextured materials with diffuse=(0,0,0) rely on ambient for tint (e.g. red gems).
        if not (0 <= mat.texture_index < len(model.textures)) and max(dr, dg, db) < 1e-4:
            ar, ag, ab = (
                max(0.0, min(1.0, float(mat.ambient[0]))),
                max(0.0, min(1.0, float(mat.ambient[1]))),
                max(0.0, min(1.0, float(mat.ambient[2]))),
            )
            if max(ar, ag, ab) > 1e-4:
                dr, dg, db = ar, ag, ab

        if shader_type == "standardSurface":
            cmds.setAttr(f"{shader}.base", 0.8)
            cmds.setAttr(f"{shader}.baseColor", dr, dg, db, type="double3")
            cmds.setAttr(f"{shader}.specular", 0.35 if has_spec else 0.0)
            cmds.setAttr(f"{shader}.specularColor", sr, sg_c, sb, type="double3")
            rough = max(0.15, min(1.0, 1.0 - min(float(mat.specularity or 5.0), 100.0) / 100.0))
            cmds.setAttr(f"{shader}.specularRoughness", rough)
        else:
            cmds.setAttr(f"{shader}.color", dr, dg, db, type="double3")
            cmds.setAttr(f"{shader}.diffuse", 0.8)
            cmds.setAttr(f"{shader}.ambientColor", 0.0, 0.0, 0.0, type="double3")
            if shader_type in ("blinn", "phong"):
                cmds.setAttr(f"{shader}.specularColor", sr, sg_c, sb, type="double3")
                cmds.setAttr(f"{shader}.reflectivity", 0.0)
            if shader_type == "blinn" and not has_spec:
                cmds.setAttr(f"{shader}.specularRollOff", 0.0)
            if shader_type == "phong":
                cmds.setAttr(f"{shader}.cosinePower", max(2.0, min(100.0, float(mat.specularity or 5.0))))

        fnode = None
        ti = mat.texture_index
        if 0 <= ti < len(model.textures):
            tex = model.textures[ti]
            orig = getattr(tex, "source_path", tex.path) or tex.path
            if orig:
                tint_key = (round(dr * 100), round(dg * 100), round(db * 100))
                cache_key = (ti, tint_key)
                fnode = tex_file_nodes.get(cache_key)
                if fnode is None:
                    fnode = cmds.shadingNode("file", asTexture=True, isColorManaged=True, name=f"{shader}_tex")
                    p2d = cmds.shadingNode("place2dTexture", asUtility=True, name=f"{shader}_p2d")
                    for src_a, dst_a in UV_CONNECTIONS:
                        cmds.connectAttr(f"{p2d}.{src_a}", f"{fnode}.{dst_a}", force=True)
                    if not cmds.attributeQuery("mmdModernPlacement", node=fnode, exists=True):
                        cmds.addAttr(fnode, longName="mmdModernPlacement", attributeType="message")
                    cmds.connectAttr(f"{p2d}.message", f"{fnode}.mmdModernPlacement", force=True)
                    maya_textures.prepare_file(
                        fnode,
                        orig,
                        model_path,
                        resolver=resolver,
                        roots=roots,
                        cache_dir=cache_dir,
                        ascii_cache=ascii_cache,
                    )
                    try:
                        cmds.setAttr(f"{fnode}.ignoreColorSpaceFileRules", 1)
                        cmds.setAttr(f"{fnode}.colorSpace", "sRGB", type="string")
                    except Exception:
                        pass
                    if tint_key != (100, 100, 100):
                        cmds.setAttr(f"{fnode}.colorGain", dr, dg, db, type="double3")
                    tex_file_nodes[cache_key] = fnode

                cmds.connectAttr(f"{fnode}.outColor", f"{shader}.{color_attr}", force=True)
                maya_textures.register_binding(fnode, shader, color_attr)

                if ti not in tex_alpha_cache:
                    resolved_fp = cmds.getAttr(f"{fnode}.fileTextureName") or ""
                    tex_alpha_cache[ti] = _read_image_alpha(resolved_fp)

        # --- Accurate per-material alpha handling ---
        # Never connect texture alpha to opaque 32-bit RGBA materials (like Face skin with alpha=254..255),
        # because Maya VP2 disables depth-writes on transparent shaders and causes mouth/eyes/hidden stickers
        # inside the head to bleed through the face!
        tex_has_real_alpha = (
            fnode is not None
            and ti in tex_alpha_cache
            and _material_uv_has_transparency(model, mat_face_start, fc, tex_alpha_cache[ti])
        )

        if da <= 0.005:
            # Hidden by default in PMX (e.g. expression/tear/blush decals toggled by material morphs)
            if shader_type == "standardSurface":
                cmds.setAttr(f"{shader}.opacity", 0.0, 0.0, 0.0, type="double3")
            else:
                cmds.setAttr(f"{shader}.transparency", 1.0, 1.0, 1.0, type="double3")
            _set_str_attr(shader, "mmdModernUseAlpha", "0")
            has_transparent = True
        elif da < 0.995:
            # Semi-transparent material (e.g. hair/eye shadow layers, glass)
            if tex_has_real_alpha:
                _wire_partial_alpha(fnode, shader, shader_type, da)
            else:
                if shader_type == "standardSurface":
                    cmds.setAttr(f"{shader}.opacity", da, da, da, type="double3")
                else:
                    tr = 1.0 - da
                    cmds.setAttr(f"{shader}.transparency", tr, tr, tr, type="double3")
            _set_str_attr(shader, "mmdModernUseAlpha", "0")
            has_transparent = True
        elif tex_has_real_alpha:
            # Opaque material factor with genuine cutout/alpha texture on this material's UV island
            if shader_type == "standardSurface":
                for ch in "RGB":
                    cmds.connectAttr(f"{fnode}.outAlpha", f"{shader}.opacity{ch}", force=True)
            else:
                cmds.connectAttr(f"{fnode}.outTransparency", f"{shader}.transparency", force=True)
            _set_str_attr(shader, "mmdModernUseAlpha", "1")
            has_transparent = True
        else:
            # Solid opaque pass (full Z-buffer write!)
            _set_str_attr(shader, "mmdModernUseAlpha", "0")

        shading_groups.append(sg)

    return shading_groups, has_transparent


# ---------------------------------------------------------------------------
# Mesh Construction
# ---------------------------------------------------------------------------

def _build_mesh_chunk(
    name: str,
    vertices: Sequence[MmdVertex],
    faces: Sequence[Tuple[int, int, int]],
    scale: float,
    parent: Optional[str] = None,
) -> Tuple[str, str, List[int], List[int]]:
    """Build a Maya polygon mesh from MMD vertices and faces.

    Returns (transform_long, shape_long, vmap, kept_face_indices).
    """
    n_verts = len(vertices)
    kept_faces: List[int] = []
    valid_tris: List[Tuple[int, int, int]] = []
    used = [False] * n_verts

    for fi, (a, b, c) in enumerate(faces):
        if a == b or b == c or a == c:
            continue
        if not (0 <= a < n_verts and 0 <= b < n_verts and 0 <= c < n_verts):
            continue
        kept_faces.append(fi)
        # Reverse winding (a, c, b) for left-handed -> right-handed Z reflection
        valid_tris.append((a, c, b))
        used[a] = used[b] = used[c] = True

    vmap = [-1] * n_verts
    points = om.MPointArray()
    u_vals: List[float] = []
    v_vals: List[float] = []
    normals_per_v: List[Tuple[float, float, float]] = []
    nv = 0
    for vi, uflag in enumerate(used):
        if not uflag:
            continue
        vmap[vi] = nv
        nv += 1
        vtx = vertices[vi]
        px, py, pz = vtx.position
        points.append(om.MPoint(px * scale, py * scale, -pz * scale))
        u_vals.append(float(vtx.uv[0]))
        v_vals.append(1.0 - float(vtx.uv[1]))
        nx, ny, nz = vtx.normal
        normals_per_v.append((nx, ny, -nz))

    counts = [3] * len(valid_tris)
    connects = [vmap[v] for tri in valid_tris for v in tri]

    xform_name = _unique_dag_name(name)
    if parent:
        xform = cmds.createNode("transform", name=xform_name, parent=parent)
    else:
        xform = cmds.createNode("transform", name=xform_name)
    xform_long = cmds.ls(xform, long=True)[0]
    parent_mobj = _mobject(xform_long)

    fn = om.MFnMesh()
    shape_obj = fn.create(points, counts, connects, parent=parent_mobj)
    fn = om.MFnMesh(shape_obj)
    shape_long = om.MDagPath.getAPathTo(shape_obj).fullPathName()

    # Assign UVs (1:1 per vertex)
    if nv > 0 and counts:
        fn.setUVs(u_vals, v_vals, "map1")
        fn.assignUVs(counts, connects, "map1")

    # Assign smooth/locked vertex normals
    if nv > 0:
        n_vecs = om.MVectorArray()
        v_ids = []
        for mv, nvec in enumerate(normals_per_v):
            normed = _normalize3(nvec)
            if normed is not None:
                n_vecs.append(om.MVector(*normed))
                v_ids.append(mv)
        if v_ids:
            try:
                fn.setVertexNormals(n_vecs, v_ids)
            except Exception:
                pass

    return xform_long, shape_long, vmap, kept_faces


def _assign_materials_to_mesh(
    shape_long: str,
    model: MmdModel,
    kept_faces: Sequence[int],
    shading_groups: Sequence[str],
) -> None:
    if not kept_faces:
        return
    if not model.materials or len(shading_groups) == 1:
        cmds.sets(shape_long, edit=True, forceElement=shading_groups[0])
        return

    # Map original face index -> Maya face index
    orig_to_maya = {orig_fi: maya_fi for maya_fi, orig_fi in enumerate(kept_faces)}
    face_cursor = 0
    for mat, sg in zip(model.materials, shading_groups):
        fc = mat.face_count
        if fc <= 0:
            continue
        maya_ids = [
            orig_to_maya[fi]
            for fi in range(face_cursor, face_cursor + fc)
            if fi in orig_to_maya
        ]
        face_cursor += fc
        if not maya_ids:
            continue
        # Compress contiguous runs into Maya face ranges for speed
        ranges = []
        start = prev = maya_ids[0]
        for mid in maya_ids[1:]:
            if mid == prev + 1:
                prev = mid
            else:
                ranges.append(f"{shape_long}.f[{start}:{prev}]" if prev > start else f"{shape_long}.f[{start}]")
                start = prev = mid
        ranges.append(f"{shape_long}.f[{start}:{prev}]" if prev > start else f"{shape_long}.f[{start}]")
        cmds.sets(ranges, edit=True, forceElement=sg)


# ---------------------------------------------------------------------------
# Skeleton, Skinning & Morphs
# ---------------------------------------------------------------------------

def _build_joints(model: MmdModel, scale: float, root_group: str) -> List[str]:
    """Create Maya joints in hierarchy order with exact world positions, .namae metadata, and PMX local axes."""
    if not model.bones:
        return []

    raw_names = [b.name or b.name_en or f"bone_{i}" for i, b in enumerate(model.bones)]
    safe_names = unique_identifiers(raw_names, fallback="bone")

    n_bones = len(model.bones)
    world_positions: List[Tuple[float, float, float]] = []
    world_rots: List[om.MMatrix] = []
    for bone in model.bones:
        px, py, pz = bone.position
        world_positions.append((px * scale, py * scale, -pz * scale))
        rot_mat = None
        if (bone.flags & BoneFlags.LOCAL_AXIS) and bone.local_axis_x and bone.local_axis_z:
            rot_mat = _pmx_local_axes_to_maya_rot(bone.local_axis_x, bone.local_axis_z)
        world_rots.append(rot_mat if rot_mat is not None else om.MMatrix.kIdentity)

    # Resolve valid, cycle-free parent index for each bone
    valid_parents: List[int] = [-1] * n_bones
    for i, bone in enumerate(model.bones):
        pi = bone.parent_index
        if not (0 <= pi < n_bones) or pi == i:
            continue
        # Guard against cycles
        cur = pi
        seen = {i}
        cyclic = False
        while 0 <= cur < n_bones:
            if cur in seen:
                cyclic = True
                break
            seen.add(cur)
            cur = model.bones[cur].parent_index
        if not cyclic:
            valid_parents[i] = pi

    # Topological creation order (parent before child) so createNode sets hierarchy directly
    depth_cache: Dict[int, int] = {}

    def _depth(idx: int) -> int:
        if idx in depth_cache:
            return depth_cache[idx]
        pi = valid_parents[idx]
        d = 0 if pi < 0 else (_depth(pi) + 1)
        depth_cache[idx] = d
        return d

    order = sorted(range(n_bones), key=lambda idx: (_depth(idx), idx))
    joint_paths: List[str] = [""] * n_bones
    j_radius = max(0.05, 0.25 * scale)

    for i in order:
        bone = model.bones[i]
        pi = valid_parents[i]
        parent_dag = joint_paths[pi] if pi >= 0 else root_group

        j = cmds.createNode("joint", name=_unique_dag_name(safe_names[i]), parent=parent_dag, skipSelect=True)
        j_long = cmds.ls(j, long=True)[0]
        joint_paths[i] = j_long

        # Compute exact local translate & jointOrient in parent's rotated local space:
        # In Maya row-vector convention: W_i = R(jo_i) * T(t_i) * W_p
        #   world_rot_i = R(jo_i) * R_p   => R(jo_i) = R_i * R_p^-1
        #   world_pos_i = t_i * R_p + p_p => t_i     = (p_i - p_p) * R_p^-1
        if pi >= 0:
            p_pos = world_positions[pi]
            p_rot_inv = world_rots[pi].inverse()
        else:
            p_pos = (0.0, 0.0, 0.0)
            p_rot_inv = om.MMatrix.kIdentity

        delta = om.MVector(
            world_positions[i][0] - p_pos[0],
            world_positions[i][1] - p_pos[1],
            world_positions[i][2] - p_pos[2],
        )
        local_t = delta * p_rot_inv
        local_rot = world_rots[i] * p_rot_inv
        euler = om.MTransformationMatrix(local_rot).rotation(asQuaternion=False)

        cmds.setAttr(f"{j_long}.translate", local_t.x, local_t.y, local_t.z, type="double3")
        cmds.setAttr(
            f"{j_long}.jointOrient",
            math.degrees(euler.x),
            math.degrees(euler.y),
            math.degrees(euler.z),
            type="double3",
        )
        cmds.setAttr(f"{j_long}.radius", j_radius)

        _set_str_attr(j_long, "namae", bone.name or "")
        if bone.name_en:
            _set_str_attr(j_long, "namae_en", bone.name_en)

    # MMD's inherited bones as Maya expressions
    # (recognized natively by BONE2CTRL's bone_renamer & orient_fk cleanup tools)
    def _between(src_i, dst_i):
        """3x3 rows that take a vector from the rest axes of one bone into those of the other (-1: the model)."""
        a, b = (world_rots[k] if k >= 0 else om.MMatrix.kIdentity for k in (src_i, dst_i))
        m = a * b.inverse()
        return [[m.getElement(r, c) for c in range(3)] for r in range(3)]

    for i, bone in enumerate(model.bones):
        src_i = bone.inherit_parent_index
        rate = float(bone.inherit_ratio)
        if not (0 <= src_i < n_bones) or src_i == i or abs(rate) < 1e-6:
            continue
        dst_short = joint_paths[i].rsplit("|", 1)[-1]
        src_short = joint_paths[src_i].rsplit("|", 1)[-1]
        lines = []
        if bone.flags & BoneFlags.INHERIT_ROTATION:
            lines += inherit.rotation_lines(dst_short, src_short, round(rate, 6), _between(src_i, i))
        if bone.flags & BoneFlags.INHERIT_TRANSLATION:
            lines += inherit.translation_lines(
                dst_short, src_short, round(rate, 6), cmds.getAttr(f"{joint_paths[i]}.translate")[0],
                cmds.getAttr(f"{joint_paths[src_i]}.translate")[0], _between(valid_parents[src_i], valid_parents[i]))
        if lines:
            try:
                cmds.expression(name=f"mmdInherit_{dst_short}", string="\n".join(lines))
            except Exception as exc:
                cmds.warning(f"{dst_short}: inherited movement was not set up: {exc}")

    return joint_paths


def _bind_skin(
    model: MmdModel,
    xform_long: str,
    shape_long: str,
    vmap: Sequence[int],
    joint_paths: Sequence[str],
) -> Optional[str]:
    if not joint_paths or not model.vertices:
        return None

    n_joints = len(joint_paths)
    nv_maya = sum(1 for m in vmap if m >= 0)
    if nv_maya == 0:
        return None

    # Collect only joints that actually carry non-zero weights (keeps all skeleton joints
    # intact in the hierarchy while making skinCluster binding & evaluation much faster).
    used_bones = set()
    for orig_v, mv in enumerate(vmap):
        if mv < 0:
            continue
        bw = model.vertices[orig_v].weight
        for bi, w in zip(bw.bones, bw.weights):
            if w > 1e-7 and 0 <= bi < n_joints:
                used_bones.add(bi)
    if not used_bones:
        used_bones.add(0)
    bound_indices = sorted(used_bones)
    bound_joints = [joint_paths[bi] for bi in bound_indices]

    sc = cmds.skinCluster(
        bound_joints,
        xform_long,
        name=_unique_dag_name("mmdSkinCluster"),
        toSelectedBones=True,
        bindMethod=0,
        normalizeWeights=0,
        weightDistribution=0,
        obeyMaxInfluences=False,
        maximumInfluences=1,
        dropoffRate=0.1,
        removeUnusedInfluence=False,
    )[0]

    fn = oma.MFnSkinCluster(_mobject(sc))
    infs = fn.influenceObjects()
    phys_by_path = {p.fullPathName(): idx for idx, p in enumerate(infs)}
    bone_to_phys = [-1] * n_joints
    for bi in bound_indices:
        bone_to_phys[bi] = phys_by_path.get(joint_paths[bi], -1)
    n_inf = len(infs)
    fallback_phys = next((p for p in bone_to_phys if p >= 0), 0)

    # Zero-initialized C++ MDoubleArray in chunks keeps RAM tiny and writes only <=4 non-zero entries/vertex.
    inf_indices = om.MIntArray(list(range(n_inf)))
    mesh_dp = _dag_path(shape_long)
    ordered_orig = [0] * nv_maya
    for orig_v, mv in enumerate(vmap):
        if mv >= 0:
            ordered_orig[mv] = orig_v

    chunk_size = 8192
    for start in range(0, nv_maya, chunk_size):
        end = min(start + chunk_size, nv_maya)
        cnt = end - start
        weights = om.MDoubleArray(cnt * n_inf, 0.0)
        for local_i, mv in enumerate(range(start, end)):
            bw = model.vertices[ordered_orig[mv]].weight
            base = local_i * n_inf
            acc: Dict[int, float] = {}
            total = 0.0
            for bi, w in zip(bw.bones, bw.weights):
                if w <= 1e-7 or not (0 <= bi < n_joints):
                    continue
                phys = bone_to_phys[bi]
                if phys >= 0:
                    acc[phys] = acc.get(phys, 0.0) + float(w)
                    total += float(w)
            if total <= 1e-8:
                weights[base + fallback_phys] = 1.0
            else:
                inv = 1.0 / total if abs(total - 1.0) > 1e-6 else 1.0
                for phys, wval in acc.items():
                    weights[base + phys] = wval * inv

        comp_fn = om.MFnSingleIndexedComponent()
        comp = comp_fn.create(om.MFn.kMeshVertComponent)
        comp_fn.addElements(list(range(start, end)))
        fn.setWeights(mesh_dp, comp, inf_indices, weights, False)

    cmds.setAttr(f"{sc}.normalizeWeights", 1)
    return sc


def _resolve_vertex_morph_deltas(
    model: MmdModel, morph_idx: int, visited: Optional[set] = None
) -> Dict[int, List[float]]:
    """Return accumulated {orig_vertex_index: [dx, dy, dz]} for a Vertex or Group morph."""
    if visited is None:
        visited = set()
    if morph_idx in visited or not (0 <= morph_idx < len(model.morphs)):
        return {}
    visited.add(morph_idx)
    morph = model.morphs[morph_idx]
    acc: Dict[int, List[float]] = {}
    if morph.morph_type == MorphType.VERTEX:
        for off in morph.offsets:
            vi = off.vertex_index
            dx, dy, dz = off.offset
            if vi in acc:
                acc[vi][0] += dx
                acc[vi][1] += dy
                acc[vi][2] += dz
            else:
                acc[vi] = [dx, dy, dz]
    elif morph.morph_type == MorphType.GROUP:
        for off in morph.offsets:
            if abs(off.ratio) < 1e-7:
                continue
            sub = _resolve_vertex_morph_deltas(model, off.morph_index, visited.copy())
            r = float(off.ratio)
            for vi, (dx, dy, dz) in sub.items():
                if vi in acc:
                    acc[vi][0] += dx * r
                    acc[vi][1] += dy * r
                    acc[vi][2] += dz * r
                else:
                    acc[vi] = [dx * r, dy * r, dz * r]
    return acc


def _build_blendshape(
    model: MmdModel, shape_long: str, vmap: Sequence[int], scale: float
) -> Optional[str]:
    """Create a Maya blendShape via direct OpenMaya sparse target injection (zero mesh cloning)."""
    if not model.morphs:
        return None

    resolved: List[Tuple[MmdMorph, Dict[int, List[float]]]] = []
    for mi, morph in enumerate(model.morphs):
        if morph.morph_type not in (MorphType.VERTEX, MorphType.GROUP):
            continue
        deltas = _resolve_vertex_morph_deltas(model, mi)
        # Filter to vertices present on the Maya mesh
        mapped = {vmap[vi]: d for vi, d in deltas.items() if 0 <= vi < len(vmap) and vmap[vi] >= 0}
        if mapped:
            resolved.append((morph, mapped))

    if not resolved:
        return None

    bs = cmds.blendShape(shape_long, name=_unique_dag_name("mmdBlendShape"), origin="local")[0]
    fn = om.MFnDependencyNode(_mobject(bs))
    a_group = fn.attribute("inputTargetGroup")
    a_item = fn.attribute("inputTargetItem")
    a_pts = fn.attribute("inputPointsTarget")
    a_cmp = fn.attribute("inputComponentsTarget")
    it0 = fn.findPlug("inputTarget", False).elementByLogicalIndex(0)

    aliases = unique_identifiers(
        [m.name or m.name_en or f"morph_{i}" for i, (m, _) in enumerate(resolved)],
        fallback="morph",
    )
    morph_info: Dict[str, Dict[str, object]] = {}

    for ti, ((morph, mapped), alias) in enumerate(zip(resolved, aliases)):
        pts = om.MPointArray()
        ids: List[int] = []
        for mv, (dx, dy, dz) in mapped.items():
            ids.append(mv)
            pts.append(om.MPoint(dx * scale, dy * scale, -dz * scale, 1.0))

        comp_fn = om.MFnSingleIndexedComponent()
        comp = comp_fn.create(om.MFn.kMeshVertComponent)
        comp_fn.addElements(ids)
        clist = om.MFnComponentListData()
        cdata = clist.create()
        clist.add(comp)

        item = it0.child(a_group).elementByLogicalIndex(ti).child(a_item).elementByLogicalIndex(6000)
        item.child(a_pts).setMObject(om.MFnPointArrayData().create(pts))
        item.child(a_cmp).setMObject(cdata)

        cmds.setAttr(f"{bs}.weight[{ti}]", 0.0)
        try:
            cmds.aliasAttr(alias, f"{bs}.weight[{ti}]")
        except Exception:
            alias = f"weight_{ti}"
        morph_info[alias] = {"jp": morph.name or morph.name_en or alias, "panel": int(morph.panel or 4)}

    _set_str_attr(bs, "mmdMorphInfo", json.dumps(morph_info, ensure_ascii=False))
    return bs


# ---------------------------------------------------------------------------
# Public Importer Entrypoint
# ---------------------------------------------------------------------------

def import_mmd_to_maya(
    model_path: str,
    model: MmdModel,
    scale: float = 1.0,
    split: bool = False,
    morphs: bool = True,
    joints: bool = True,
    material_mode: int = 1,
    texture_options: Optional[dict] = None,
    progress: Optional[Callable[[int, str], None]] = None,
) -> dict:
    """Build a Maya scene from a parsed MmdModel."""
    notify = progress or (lambda _v, _msg: None)
    tex_opts = texture_options or {}
    resolver = Resolver(model_path, tex_opts.get("roots", ()))

    model_id = to_maya_identifier(model.name or Path(model_path).stem, fallback="MMD_Model")
    root_group = cmds.group(empty=True, name=_unique_dag_name(model_id))
    root_group = cmds.ls(root_group, long=True)[0]
    _set_str_attr(root_group, "namae", model.name or "")

    notify(15, "Materials & textures")
    shading_groups, has_transparent = _create_materials(model, model_path, material_mode, resolver, tex_opts)
    if has_transparent:
        # Depth Peeling orders overlapping transparent layers (eye highlights, hair veils, shadows)
        # accurately inside one mesh instead of Maya's default Object Sorting.
        try:
            cmds.setAttr("hardwareRenderingGlobals.transparencyAlgorithm", 3)
            cmds.setAttr("hardwareRenderingGlobals.transparencyQuality", 1.0)
        except Exception:
            pass

    if split and model.materials:
        notify(35, "Building split meshes")
        face_cursor = 0
        meshes = []
        mat_names = unique_identifiers(
            [m.name or f"part_{i}" for i, m in enumerate(model.materials)], fallback="part"
        )
        for mat, sg, mname in zip(model.materials, shading_groups, mat_names):
            fc = mat.face_count
            chunk_faces = model.faces[face_cursor : face_cursor + fc]
            face_cursor += fc
            if not chunk_faces:
                continue
            xf, sh, _vmap, kept = _build_mesh_chunk(mname, model.vertices, chunk_faces, scale, parent=root_group)
            if kept:
                cmds.sets(sh, edit=True, forceElement=sg)
                meshes.append(xf)
        notify(100, "Import complete")
        return {"root": root_group, "meshes": meshes, "joints": [], "blendshape": None}

    notify(30, "Building geometry")
    mesh_xform, mesh_shape, vmap, kept_faces = _build_mesh_chunk(
        f"{model_id}_mesh", model.vertices, model.faces, scale, parent=root_group
    )
    _assign_materials_to_mesh(mesh_shape, model, kept_faces, shading_groups)

    bs_node = None
    if morphs and model.morphs:
        notify(55, "Building blendShapes")
        bs_node = _build_blendshape(model, mesh_shape, vmap, scale)

    joint_paths: List[str] = []
    skin_node = None
    if joints and model.bones:
        notify(75, "Building skeleton & skin weights")
        joint_paths = _build_joints(model, scale, root_group)
        skin_node = _bind_skin(model, mesh_xform, mesh_shape, vmap, joint_paths)
        if skin_node:
            cmds.setAttr(mesh_xform + ".inheritsTransform", False)  # the bones carry it already

    notify(100, "Import complete")
    return {
        "root": root_group,
        "mesh": mesh_xform,
        "shape": mesh_shape,
        "joints": joint_paths,
        "skin": skin_node,
        "blendshape": bs_node,
    }


# ---------------------------------------------------------------------------
# Clean-Room Maya -> PMX 2.0 Exporter
# ---------------------------------------------------------------------------

def _find_history_node(shape: str, node_type: str) -> Optional[str]:
    hist = cmds.listHistory(shape, pruneDagObjects=True) or []
    for n in hist:
        if cmds.nodeType(n) == node_type:
            return n
    return None


def _safe_copy_texture(src: str, dest_dir: Path, used_names: Dict[str, str]) -> str:
    src_path = Path(src)
    if not src_path.is_file():
        return src
    resolved = str(src_path.resolve())
    if resolved in used_names:
        return used_names[resolved]
    rel_dir = dest_dir / "tex"
    rel_dir.mkdir(parents=True, exist_ok=True)
    stem = src_path.stem
    suffix = src_path.suffix
    cand = rel_dir / (stem + suffix)
    if cand.exists():
        h = hashlib.sha1(resolved.encode("utf-8")).hexdigest()[:6]
        cand = rel_dir / f"{stem}_{h}{suffix}"
    try:
        shutil.copy2(str(src_path), str(cand))
    except OSError:
        return src
    rel = f"tex/{cand.name}"
    used_names[resolved] = rel
    return rel


def _extract_shader_material(
    sg: str,
    tex_index_map: Dict[str, int],
    textures: List[MmdTexture],
    copy_textures: bool,
    out_dir: Path,
    copied_map: Dict[str, str],
) -> MmdMaterial:
    shaders = cmds.listConnections(f"{sg}.surfaceShader", source=True, destination=False) or []
    shader = shaders[0] if shaders else sg
    sh_type = cmds.nodeType(shader) if cmds.objExists(shader) else ""

    name = shader
    if cmds.objExists(shader) and cmds.attributeQuery("namae", node=shader, exists=True):
        name = cmds.getAttr(f"{shader}.namae") or shader

    diffuse = (0.8, 0.8, 0.8, 1.0)
    specular = (0.2, 0.2, 0.2)
    spec_pow = 5.0
    ambient = (0.4, 0.4, 0.4)
    color_attr = "baseColor" if sh_type == "standardSurface" else "color"
    tex_idx = -1

    if cmds.objExists(shader):
        if cmds.attributeQuery(color_attr, node=shader, exists=True):
            c = cmds.getAttr(f"{shader}.{color_attr}")[0]
            alpha = 1.0
            if sh_type == "standardSurface" and cmds.attributeQuery("opacity", node=shader, exists=True):
                op = cmds.getAttr(f"{shader}.opacity")[0]
                alpha = sum(op) / 3.0
            elif cmds.attributeQuery("transparency", node=shader, exists=True):
                tr = cmds.getAttr(f"{shader}.transparency")[0]
                alpha = max(0.0, min(1.0, 1.0 - sum(tr) / 3.0))
            diffuse = (float(c[0]), float(c[1]), float(c[2]), float(alpha))
            f_nodes = cmds.listConnections(f"{shader}.{color_attr}", source=True, destination=False, type="file") or []
            if f_nodes:
                fpath = cmds.getAttr(f"{f_nodes[0]}.fileTextureName") or ""
                if fpath:
                    stored = _safe_copy_texture(fpath, out_dir, copied_map) if copy_textures else fpath
                    if stored not in tex_index_map:
                        tex_index_map[stored] = len(textures)
                        textures.append(MmdTexture(stored))
                    tex_idx = tex_index_map[stored]
        if cmds.attributeQuery("specularColor", node=shader, exists=True):
            sc = cmds.getAttr(f"{shader}.specularColor")[0]
            specular = (float(sc[0]), float(sc[1]), float(sc[2]))
        if cmds.attributeQuery("ambientColor", node=shader, exists=True):
            ac = cmds.getAttr(f"{shader}.ambientColor")[0]
            ambient = (float(ac[0]), float(ac[1]), float(ac[2]))

    return MmdMaterial(
        name=name,
        diffuse=diffuse,
        specular=specular,
        specularity=spec_pow,
        ambient=ambient,
        texture_index=tex_idx,
    )


def export_maya_to_pmx(
    output_path: str,
    scale: float = 1.0,
    include_joints: bool = True,
    include_morphs: bool = True,
    include_materials: bool = True,
    copy_textures: bool = False,
    export_all: bool = False,
) -> str:
    """Export Maya polygon mesh(es) with joints, skin weights, morphs and materials to PMX 2.0."""
    inv_scale = 1.0 / (float(scale) if scale and scale > 0 else 1.0)
    out_path = Path(output_path)

    if export_all:
        shapes = [
            s
            for s in (cmds.ls(type="mesh", long=True) or [])
            if not cmds.getAttr(f"{s}.intermediateObject")
        ]
    else:
        sel = cmds.ls(selection=True, long=True) or []
        shapes = []
        for obj in sel:
            if cmds.nodeType(obj) == "mesh":
                if not cmds.getAttr(f"{obj}.intermediateObject"):
                    shapes.append(obj)
            else:
                desc = cmds.listRelatives(obj, allDescendents=True, fullPath=True, type="mesh") or []
                for s in desc:
                    if not cmds.getAttr(f"{s}.intermediateObject") and s not in shapes:
                        shapes.append(s)

    if not shapes:
        raise RuntimeError("Select at least one polygon mesh (or enable 'Export every mesh in the scene').")

    model = MmdModel(name=out_path.stem, comment="Exported by BONE2CTRL", version=2.0)

    # --- 1. Collect skeleton joints from connected skinClusters -------------------
    joint_list: List[str] = []
    joint_index: Dict[str, int] = {}
    if include_joints:
        raw_joints: List[str] = []
        for sh in shapes:
            sc = _find_history_node(sh, "skinCluster")
            if sc:
                for inf in cmds.skinCluster(sc, q=True, influence=True) or []:
                    lp = cmds.ls(inf, long=True)[0]
                    if cmds.nodeType(lp) == "joint" and lp not in raw_joints:
                        raw_joints.append(lp)
        # Include ancestor joints so hierarchy stays connected
        all_j_set = set(raw_joints)
        for j in list(raw_joints):
            cur = j
            while True:
                pars = cmds.listRelatives(cur, parent=True, fullPath=True, type="joint") or []
                if not pars or pars[0] in all_j_set:
                    break
                all_j_set.add(pars[0])
                cur = pars[0]
        # Sort by DAG depth so parents always come before children
        joint_list = sorted(all_j_set, key=lambda p: (p.count("|"), p))
        for idx, j in enumerate(joint_list):
            joint_index[j] = idx
            pos = cmds.xform(j, q=True, ws=True, t=True)
            pars = cmds.listRelatives(j, parent=True, fullPath=True, type="joint") or []
            pidx = joint_index.get(pars[0], -1) if pars else -1
            nm = j.rsplit("|", 1)[-1]
            if cmds.attributeQuery("namae", node=j, exists=True):
                nm = cmds.getAttr(f"{j}.namae") or nm
            axes = _maya_joint_world_to_pmx_local_axes(j)
            flags = BoneFlags.ROTATABLE | BoneFlags.TRANSLATABLE | BoneFlags.VISIBLE | BoneFlags.ENABLED
            if axes is not None:
                flags |= BoneFlags.LOCAL_AXIS
            model.bones.append(
                MmdBone(
                    name=nm,
                    position=(pos[0] * inv_scale, pos[1] * inv_scale, -pos[2] * inv_scale),
                    parent_index=pidx,
                    flags=flags,
                    local_axis_x=axes[0] if axes else None,
                    local_axis_z=axes[1] if axes else None,
                )
            )

    if not model.bones:
        model.bones.append(
            MmdBone(
                name="センター",
                name_en="center",
                position=(0.0, 0.0, 0.0),
                parent_index=-1,
                flags=BoneFlags.ROTATABLE | BoneFlags.TRANSLATABLE | BoneFlags.VISIBLE | BoneFlags.ENABLED,
            )
        )

    # --- 2. Extract geometry, skin weights, materials & morphs --------------------
    tex_index_map: Dict[str, int] = {}
    copied_map: Dict[str, str] = {}
    mat_buckets: Dict[str, Tuple[MmdMaterial, List[Tuple[int, int, int]]]] = {}
    morph_acc: Dict[str, Tuple[str, int, List[VertexMorphOffset]]] = {}

    for sh in shapes:
        dp = _dag_path(sh)
        fn = om.MFnMesh(dp)
        pts = fn.getPoints(om.MSpace.kWorld)
        n_v = len(pts)

        # Skin weights for this mesh
        v_weights: List[BoneWeight] = [BoneWeight(WeightType.BDEF1, (0,), (1.0,)) for _ in range(n_v)]
        if include_joints:
            sc = _find_history_node(sh, "skinCluster")
            if sc:
                sfn = oma.MFnSkinCluster(_mobject(sc))
                infs = sfn.influenceObjects()
                phys_to_bone = [joint_index.get(p.fullPathName(), 0) for p in infs]
                n_inf = len(infs)
                comp_fn = om.MFnSingleIndexedComponent()
                comp = comp_fn.create(om.MFn.kMeshVertComponent)
                comp_fn.setCompleteData(n_v)
                w_arr = sfn.getWeights(dp, comp, om.MIntArray(list(range(n_inf))))
                for vi in range(n_v):
                    base = vi * n_inf
                    pairs = [
                        (phys_to_bone[k], float(w_arr[base + k]))
                        for k in range(n_inf)
                        if w_arr[base + k] > 1e-5
                    ]
                    pairs.sort(key=lambda x: -x[1])
                    pairs = pairs[:4]
                    if not pairs:
                        continue
                    tot = sum(w for _, w in pairs)
                    pairs = [(bi, w / tot) for bi, w in pairs]
                    if len(pairs) == 1:
                        v_weights[vi] = BoneWeight(WeightType.BDEF1, (pairs[0][0],), (1.0,))
                    elif len(pairs) == 2:
                        v_weights[vi] = BoneWeight(
                            WeightType.BDEF2, (pairs[0][0], pairs[1][0]), (pairs[0][1], pairs[1][1])
                        )
                    else:
                        bs = tuple(p[0] for p in pairs) + (0,) * (4 - len(pairs))
                        ws = tuple(p[1] for p in pairs) + (0.0,) * (4 - len(pairs))
                        v_weights[vi] = BoneWeight(WeightType.BDEF4, bs, ws)

        # Per-vertex average normal & primary UV
        normals = [(0.0, 1.0, 0.0)] * n_v
        uvs = [(0.0, 0.0)] * n_v
        try:
            u_arr, v_arr = fn.getUVs()
            _, uv_ids = fn.getAssignedUVs()
            poly_counts, poly_verts = fn.getVertices()
            for corner_i, vi in enumerate(poly_verts):
                if corner_i < len(uv_ids) and 0 <= uv_ids[corner_i] < len(u_arr):
                    uvs[vi] = (float(u_arr[uv_ids[corner_i]]), 1.0 - float(v_arr[uv_ids[corner_i]]))
        except Exception:
            pass
        for vi in range(n_v):
            try:
                nv = fn.getVertexNormal(vi, True, om.MSpace.kWorld)
                normals[vi] = (float(nv.x), float(nv.y), -float(nv.z))
            except Exception:
                pass

        base_v = len(model.vertices)
        for vi in range(n_v):
            pt = pts[vi]
            model.vertices.append(
                MmdVertex(
                    position=(float(pt.x) * inv_scale, float(pt.y) * inv_scale, -float(pt.z) * inv_scale),
                    normal=normals[vi],
                    uv=uvs[vi],
                    weight=v_weights[vi],
                )
            )

        # Triangles grouped by shader
        tri_counts, tri_verts = fn.getTriangles()
        sgs, face_sg_ids = fn.getConnectedShaders(dp.instanceNumber())
        sg_names = [om.MFnDependencyNode(s).name() for s in sgs] if sgs else ["initialShadingGroup"]

        cursor = 0
        for poly_i, n_tris in enumerate(tri_counts):
            sg_idx = face_sg_ids[poly_i] if poly_i < len(face_sg_ids) else 0
            sg_key = (
                sg_names[sg_idx]
                if (include_materials and 0 <= sg_idx < len(sg_names))
                else "initialShadingGroup"
            )
            if sg_key not in mat_buckets:
                if include_materials and sg_key != "initialShadingGroup":
                    mat_obj = _extract_shader_material(
                        sg_key, tex_index_map, model.textures, copy_textures, out_path.parent, copied_map
                    )
                else:
                    mat_obj = MmdMaterial(name="Default")
                mat_buckets[sg_key] = (mat_obj, [])
            bucket = mat_buckets[sg_key][1]
            for _ in range(n_tris):
                a = base_v + int(tri_verts[cursor])
                b = base_v + int(tri_verts[cursor + 1])
                c = base_v + int(tri_verts[cursor + 2])
                cursor += 3
                # Reverse winding back to left-handed PMX
                bucket.append((a, c, b))

        # BlendShape morphs
        if include_morphs:
            bs = _find_history_node(sh, "blendShape")
            if bs:
                meta = {}
                if cmds.attributeQuery("mmdMorphInfo", node=bs, exists=True):
                    try:
                        meta = json.loads(cmds.getAttr(f"{bs}.mmdMorphInfo") or "{}")
                    except Exception:
                        meta = {}
                bs_fn = om.MFnDependencyNode(_mobject(bs))
                w_plug = bs_fn.findPlug("weight", False)
                it0 = bs_fn.findPlug("inputTarget", False).elementByLogicalIndex(0)
                a_grp = bs_fn.attribute("inputTargetGroup")
                a_item = bs_fn.attribute("inputTargetItem")
                a_pts = bs_fn.attribute("inputPointsTarget")
                a_cmp = bs_fn.attribute("inputComponentsTarget")
                aliases = cmds.aliasAttr(bs, q=True) or []
                idx_to_alias = {}
                for k in range(0, len(aliases), 2):
                    al_name, plug_str = aliases[k], aliases[k + 1]
                    if "[" in plug_str and "]" in plug_str:
                        try:
                            idx_to_alias[int(plug_str.split("[")[1].split("]")[0])] = al_name
                        except ValueError:
                            pass
                for wi in range(w_plug.numElements()):
                    elem = w_plug.elementByPhysicalIndex(wi)
                    logical = elem.logicalIndex()
                    alias = idx_to_alias.get(logical, f"morph_{logical}")
                    info = meta.get(alias, {}) if isinstance(meta, dict) else {}
                    m_jp = str(info.get("jp") or alias)
                    panel = int(info.get("panel") or 4)
                    try:
                        item = (
                            it0.child(a_grp)
                            .elementByLogicalIndex(logical)
                            .child(a_item)
                            .elementByLogicalIndex(6000)
                        )
                        p_obj = item.child(a_pts).asMObject()
                        c_obj = item.child(a_cmp).asMObject()
                        p_arr = om.MFnPointArrayData(p_obj).array()
                        c_list = om.MFnComponentListData(c_obj)
                        comp_ids: List[int] = []
                        for ci in range(c_list.length()):
                            comp_ids.extend(om.MFnSingleIndexedComponent(c_list.get(ci)).getElements())
                        entry = morph_acc.setdefault(alias, (m_jp, panel, []))
                        for vi_local, pt in zip(comp_ids, p_arr):
                            if 0 <= vi_local < n_v and (abs(pt.x) > 1e-6 or abs(pt.y) > 1e-6 or abs(pt.z) > 1e-6):
                                entry[2].append(
                                    VertexMorphOffset(
                                        base_v + int(vi_local),
                                        (float(pt.x) * inv_scale, float(pt.y) * inv_scale, -float(pt.z) * inv_scale),
                                    )
                                )
                    except Exception:
                        continue

    for mat_obj, tris in mat_buckets.values():
        if not tris:
            continue
        mat_obj.face_vertex_count = len(tris) * 3
        model.materials.append(mat_obj)
        model.faces.extend(tris)

    for alias, (m_jp, panel, offs) in morph_acc.items():
        if offs:
            model.morphs.append(MmdMorph(name=m_jp, name_en=alias, panel=panel, morph_type=MorphType.VERTEX, offsets=offs))

    return save_pmx(str(out_path), model)
