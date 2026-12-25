# -*- coding: utf-8 -*-
"""Clean-room DirectX ASCII .x mesh reader converting to MmdModel."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Tuple

from .model import MmdFormatError, MmdMaterial, MmdModel, MmdTexture, MmdVertex

_COMMENT_RE = re.compile(r"(?://|#).*$", re.MULTILINE)
_NUMBER_RE = re.compile(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?")
_STRING_RE = re.compile(r'"([^"]*)"')


def _read_text_auto(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:4] == b"xof " and b"bin" in raw[:16].lower():
        raise MmdFormatError("Binary DirectX .x files are not supported; please export as ASCII .x or PMX.")
    for enc in ("utf-8", "cp932", "cp949", "gbk", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _find_blocks(text: str, keyword: str) -> List[Tuple[str, str]]:
    """Extract top-level or nested `Keyword [name] { ... }` bodies with balanced braces."""
    pat = re.compile(rf"\b{re.escape(keyword)}\b\s*([A-Za-z0-9_]*)\s*\{{")
    results: List[Tuple[str, str]] = []
    pos = 0
    n = len(text)
    while pos < n:
        m = pat.search(text, pos)
        if not m:
            break
        name = m.group(1) or ""
        brace_start = m.end() - 1
        depth = 0
        i = brace_start
        while i < n:
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    results.append((name, text[brace_start + 1 : i]))
                    pos = i + 1
                    break
            i += 1
        else:
            break
    return results


def _strip_nested_blocks(body: str) -> str:
    """Keep only data outside nested `{ ... }` sub-blocks."""
    out: List[str] = []
    depth = 0
    for ch in body:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
    return "".join(out)


def _parse_material_block(name: str, body: str) -> Tuple[MmdMaterial, str]:
    header_text = _strip_nested_blocks(body)
    nums = [float(x) for x in _NUMBER_RE.findall(header_text)]
    dr, dg, db, da = (nums[0], nums[1], nums[2], nums[3]) if len(nums) >= 4 else (1.0, 1.0, 1.0, 1.0)
    spec_pow = nums[4] if len(nums) >= 5 else 5.0
    sr, sg, sb = (nums[5], nums[6], nums[7]) if len(nums) >= 8 else (0.0, 0.0, 0.0)
    ar, ag, ab = (nums[8], nums[9], nums[10]) if len(nums) >= 11 else (0.5, 0.5, 0.5)

    tex_path = ""
    tex_blocks = _find_blocks(body, "TextureFilename")
    if tex_blocks:
        m = _STRING_RE.search(tex_blocks[0][1])
        if m:
            tex_path = m.group(1).replace("\\\\", "\\")

    mat = MmdMaterial(
        name=name or "Material",
        diffuse=(dr, dg, db, da),
        specular=(sr, sg, sb),
        specularity=spec_pow,
        ambient=(ar, ag, ab),
    )
    return mat, tex_path


def load_x(path: str) -> MmdModel:
    """Parse an ASCII DirectX .x file into an MmdModel."""
    p = Path(path)
    text = _COMMENT_RE.sub("", _read_text_auto(p))
    mesh_blocks = _find_blocks(text, "Mesh")
    if not mesh_blocks:
        raise MmdFormatError("No Mesh section found in DirectX .x file.")

    # Parse top-level named Material definitions in case MeshMaterialList references them.
    global_mats: Dict[str, Tuple[MmdMaterial, str]] = {}
    for mname, mbody in _find_blocks(text, "Material"):
        if mname:
            global_mats[mname] = _parse_material_block(mname, mbody)

    model = MmdModel(name=p.stem, source_format="x")
    tex_map: Dict[str, int] = {}

    def _intern_tex(tp: str) -> int:
        if not tp:
            return -1
        if tp not in tex_map:
            tex_map[tp] = len(model.textures)
            model.textures.append(MmdTexture(tp))
        return tex_map[tp]

    all_verts: List[MmdVertex] = []
    # Group triangles by material so material face ranges are contiguous.
    mat_tris: List[Tuple[MmdMaterial, List[Tuple[int, int, int]]]] = []

    for mesh_idx, (_mname, mbody) in enumerate(mesh_blocks):
        header_data = _strip_nested_blocks(mbody)
        nums = _NUMBER_RE.findall(header_data)
        if not nums:
            continue
        cursor = 0
        v_count = int(float(nums[cursor]))
        cursor += 1
        if cursor + v_count * 3 > len(nums):
            raise MmdFormatError("Truncated vertex array in .x Mesh section.")

        base_v = len(all_verts)
        positions = [
            (float(nums[cursor + i * 3]), float(nums[cursor + i * 3 + 1]), float(nums[cursor + i * 3 + 2]))
            for i in range(v_count)
        ]
        cursor += v_count * 3

        uvs: List[Tuple[float, float]] = [(0.0, 0.0)] * v_count
        uv_blocks = _find_blocks(mbody, "MeshTextureCoords")
        if uv_blocks:
            uv_nums = _NUMBER_RE.findall(uv_blocks[0][1])
            if uv_nums:
                uv_n = min(v_count, int(float(uv_nums[0])))
                for i in range(uv_n):
                    if 1 + i * 2 + 1 < len(uv_nums):
                        uvs[i] = (float(uv_nums[1 + i * 2]), float(uv_nums[1 + i * 2 + 1]))

        normals: List[Tuple[float, float, float]] = [(0.0, 1.0, 0.0)] * v_count
        n_blocks = _find_blocks(mbody, "MeshNormals")
        if n_blocks:
            n_nums = _NUMBER_RE.findall(n_blocks[0][1])
            if n_nums:
                n_cnt = min(v_count, int(float(n_nums[0])))
                for i in range(n_cnt):
                    if 1 + i * 3 + 2 < len(n_nums):
                        normals[i] = (
                            float(n_nums[1 + i * 3]),
                            float(n_nums[1 + i * 3 + 1]),
                            float(n_nums[1 + i * 3 + 2]),
                        )

        for i in range(v_count):
            all_verts.append(MmdVertex(positions[i], normals[i], uvs[i]))

        # Parse polygons and fan-triangulate
        f_count = int(float(nums[cursor])) if cursor < len(nums) else 0
        cursor += 1
        poly_tris: List[List[Tuple[int, int, int]]] = []
        for _ in range(f_count):
            if cursor >= len(nums):
                break
            n_corners = int(float(nums[cursor]))
            cursor += 1
            corners = [base_v + int(float(nums[cursor + k])) for k in range(n_corners) if cursor + k < len(nums)]
            cursor += n_corners
            tris = [(corners[0], corners[k], corners[k + 1]) for k in range(1, len(corners) - 1)]
            poly_tris.append(tris)

        # Materials per polygon
        mlist_blocks = _find_blocks(mbody, "MeshMaterialList")
        if mlist_blocks:
            ml_body = mlist_blocks[0][1]
            ml_nums = [int(float(x)) for x in _NUMBER_RE.findall(_strip_nested_blocks(ml_body))]
            n_mats = ml_nums[0] if len(ml_nums) >= 1 else 1
            n_fidx = ml_nums[1] if len(ml_nums) >= 2 else 0
            face_mat_ids = ml_nums[2 : 2 + n_fidx]

            local_mats: List[MmdMaterial] = []
            for mi, (mn, mb) in enumerate(_find_blocks(ml_body, "Material")):
                mat, tp = _parse_material_block(mn or f"Mat_{mesh_idx}_{mi}", mb)
                mat.texture_index = _intern_tex(tp)
                local_mats.append(mat)
            # Check `{ MaterialName }` references if fewer inline materials than declared
            if len(local_mats) < n_mats:
                for ref in re.findall(r"\{\s*([A-Za-z0-9_]+)\s*\}", ml_body):
                    if ref in global_mats:
                        gmat, tp = global_mats[ref]
                        copied = MmdMaterial(
                            name=gmat.name,
                            diffuse=gmat.diffuse,
                            specular=gmat.specular,
                            specularity=gmat.specularity,
                            ambient=gmat.ambient,
                            texture_index=_intern_tex(tp),
                        )
                        local_mats.append(copied)
            if not local_mats:
                local_mats = [MmdMaterial(name=f"Material_{mesh_idx}")]

            buckets: List[List[Tuple[int, int, int]]] = [[] for _ in local_mats]
            for pi, tris in enumerate(poly_tris):
                mid = face_mat_ids[pi] if pi < len(face_mat_ids) else 0
                if not (0 <= mid < len(local_mats)):
                    mid = 0
                buckets[mid].extend(tris)
            for mat, tris in zip(local_mats, buckets):
                if tris:
                    mat_tris.append((mat, tris))
        else:
            flat_tris = [t for tris in poly_tris for t in tris]
            if flat_tris:
                mat_tris.append((MmdMaterial(name=f"Material_{mesh_idx}"), flat_tris))

    model.vertices = all_verts
    for mat, tris in mat_tris:
        mat.face_vertex_count = len(tris) * 3
        model.materials.append(mat)
        model.faces.extend(tris)

    return model
