# -*- coding: utf-8 -*-
"""Clean-room PMD 1.0 binary reader converting directly to MmdModel."""

from __future__ import annotations

import math
import struct
from pathlib import Path
from typing import Dict, List, Tuple

from .model import (
    BoneFlags,
    BoneWeight,
    MmdBone,
    MmdFormatError,
    MmdIkLink,
    MmdMaterial,
    MmdModel,
    MmdMorph,
    MmdTexture,
    MmdVertex,
    MorphType,
    VertexMorphOffset,
    WeightType,
)


def _decode_fixed(raw: bytes, encoding: str) -> str:
    nul = raw.find(b"\x00")
    if nul != -1:
        raw = raw[:nul]
    return raw.decode(encoding, errors="replace").strip()


class _PmdCursor:
    __slots__ = ("_buf", "_mv", "_pos", "_end", "encoding")

    def __init__(self, data: bytes, encoding: str) -> None:
        self._buf = data
        self._mv = memoryview(data)
        self._pos = 0
        self._end = len(data)
        self.encoding = encoding

    @property
    def remaining(self) -> int:
        return self._end - self._pos

    def read_bytes(self, n: int) -> bytes:
        if n < 0 or self._pos + n > self._end:
            raise MmdFormatError(f"Unexpected EOF in PMD at offset {self._pos} (need {n} bytes)")
        s = self._pos
        self._pos += n
        return self._buf[s : self._pos]

    def unpack(self, fmt: str):
        sz = struct.calcsize(fmt)
        if self._pos + sz > self._end:
            raise MmdFormatError(f"Unexpected EOF in PMD while unpacking '{fmt}' at offset {self._pos}")
        vals = struct.unpack_from(fmt, self._mv, self._pos)
        self._pos += sz
        return vals

    def fixed_str(self, n: int) -> str:
        return _decode_fixed(self.read_bytes(n), self.encoding)


def load_pmd(path: str, encoding: str = "cp932") -> MmdModel:
    """Parse a PMD 1.0 binary file into an MmdModel."""
    raw = Path(path).read_bytes()
    r = _PmdCursor(raw, encoding)

    magic = r.read_bytes(3)
    if magic != b"Pmd":
        raise MmdFormatError(f"Invalid PMD signature: {magic!r}")
    (version,) = r.unpack("<f")
    if abs(version - 1.0) > 1e-3:
        raise MmdFormatError(f"Unsupported PMD version: {version}")

    name_jp = r.fixed_str(20)
    comment_jp = r.fixed_str(256)

    model = MmdModel(
        name=name_jp or Path(path).stem,
        comment=comment_jp,
        version=1.0,
        source_format="pmd",
    )

    # --- Vertices (38 bytes each) -------------------------------------------------
    (v_count,) = r.unpack("<I")
    verts: List[MmdVertex] = []
    for _ in range(v_count):
        px, py, pz, nx, ny, nz, u, v, b0, b1, w_byte, edge_flag = r.unpack("<8fHHBB")
        w0 = max(0.0, min(1.0, w_byte / 100.0))
        if w_byte >= 100 or b0 == b1:
            bw = BoneWeight(WeightType.BDEF1, (b0,), (1.0,))
        elif w_byte == 0:
            bw = BoneWeight(WeightType.BDEF1, (b1,), (1.0,))
        else:
            bw = BoneWeight(WeightType.BDEF2, (b0, b1), (w0, 1.0 - w0))
        verts.append(MmdVertex((px, py, pz), (nx, ny, nz), (u, v), (), bw, 0.0 if edge_flag else 1.0))
    model.vertices = verts

    # --- Triangle indices ---------------------------------------------------------
    (idx_count,) = r.unpack("<I")
    all_idx = r.unpack(f"<{idx_count}H") if idx_count else ()
    tri_count = idx_count // 3
    model.faces = [(all_idx[i * 3], all_idx[i * 3 + 1], all_idx[i * 3 + 2]) for i in range(tri_count)]

    # --- Materials (70 bytes each) ------------------------------------------------
    (m_count,) = r.unpack("<I")
    tex_map: Dict[str, int] = {}
    textures: List[MmdTexture] = []

    def _intern_tex(tex_path: str) -> int:
        if not tex_path:
            return -1
        if tex_path not in tex_map:
            tex_map[tex_path] = len(textures)
            textures.append(MmdTexture(tex_path))
        return tex_map[tex_path]

    mats: List[MmdMaterial] = []
    for mi in range(m_count):
        dr, dg, db, da, spec_pow, sr, sg, sb, ar, ag, ab, toon_idx, edge_flag, face_vcount = r.unpack(
            "<4ff3f3fbBI"
        )
        tex_raw = r.fixed_str(20)
        tex_name = ""
        sph_name = ""
        sph_mode = 0
        if tex_raw:
            parts = tex_raw.split("*", 1)
            for part in parts:
                part = part.strip()
                if not part:
                    continue
                low = part.lower()
                if low.endswith(".sph"):
                    sph_name, sph_mode = part, 1
                elif low.endswith(".spa"):
                    sph_name, sph_mode = part, 2
                else:
                    tex_name = part

        mats.append(
            MmdMaterial(
                name=f"Material_{mi}",
                diffuse=(dr, dg, db, da),
                specular=(sr, sg, sb),
                specularity=spec_pow,
                ambient=(ar, ag, ab),
                draw_flags=(0x10 if edge_flag else 0),
                texture_index=_intern_tex(tex_name),
                sphere_texture_index=_intern_tex(sph_name),
                sphere_mode=sph_mode,
                shared_toon=True,
                toon_index=toon_idx if toon_idx >= 0 else 0,
                face_vertex_count=face_vcount,
            )
        )
    model.textures = textures
    model.materials = mats

    # --- Bones (39 bytes each) ----------------------------------------------------
    if r.remaining >= 2:
        (b_count,) = r.unpack("<H")
        bones: List[MmdBone] = []
        for _ in range(b_count):
            b_name = r.fixed_str(20)
            parent_idx, tail_idx, btype, ik_parent, px, py, pz = r.unpack("<hhBh3f")
            flags = BoneFlags.ROTATABLE | BoneFlags.VISIBLE | BoneFlags.ENABLED
            if tail_idx >= 0:
                flags |= BoneFlags.TAIL_IS_BONE
            if btype == 1:
                flags |= BoneFlags.TRANSLATABLE
            elif btype == 2:
                flags |= BoneFlags.TRANSLATABLE | BoneFlags.IK
            elif btype == 6 or btype == 7:
                flags &= ~BoneFlags.VISIBLE
            elif btype == 5:
                flags |= BoneFlags.INHERIT_ROTATION
            elif btype == 8:
                flags |= BoneFlags.FIXED_AXIS
            elif btype == 9:
                flags |= BoneFlags.INHERIT_ROTATION
                flags &= ~BoneFlags.VISIBLE

            inherit_parent = -1
            inherit_ratio = 0.0
            if btype == 5 and ik_parent >= 0:
                inherit_parent = ik_parent
                inherit_ratio = 1.0
            elif btype == 9 and tail_idx >= 0:
                inherit_parent = tail_idx
                inherit_ratio = max(0.0, min(1.0, ik_parent / 100.0))

            bones.append(
                MmdBone(
                    name=b_name,
                    position=(px, py, pz),
                    parent_index=parent_idx,
                    flags=flags,
                    tail_index=tail_idx,
                    inherit_parent_index=inherit_parent,
                    inherit_ratio=inherit_ratio,
                )
            )
        model.bones = bones

    # --- IK list ------------------------------------------------------------------
    if r.remaining >= 2:
        (ik_count,) = r.unpack("<H")
        for _ in range(ik_count):
            ik_bone, target_bone, chain_len, iterations, control_weight = r.unpack("<HHBHf")
            link_indices = r.unpack(f"<{chain_len}H") if chain_len else ()
            if 0 <= ik_bone < len(model.bones):
                b = model.bones[ik_bone]
                b.flags |= BoneFlags.IK
                b.ik_target_index = target_bone
                b.ik_loop_count = iterations
                b.ik_limit_rad = control_weight * 4.0
                for li in link_indices:
                    is_knee = (0 <= li < len(model.bones)) and ("ひざ" in model.bones[li].name or "膝" in model.bones[li].name)
                    b.ik_links.append(
                        MmdIkLink(
                            bone_index=li,
                            has_limits=is_knee,
                            limit_min=(-math.pi, 0.0, 0.0) if is_knee else (0.0, 0.0, 0.0),
                            limit_max=(-math.radians(0.5), 0.0, 0.0) if is_knee else (0.0, 0.0, 0.0),
                        )
                    )

    # --- Vertex morphs (PMD skin section) -----------------------------------------
    if r.remaining >= 2:
        (skin_count,) = r.unpack("<H")
        base_indices: List[int] = []
        morphs: List[MmdMorph] = []
        for si in range(skin_count):
            m_name = r.fixed_str(20)
            vcnt, panel = r.unpack("<IB")
            if si == 0 and panel == 0:
                base_indices = []
                for _ in range(vcnt):
                    vi, _dx, _dy, _dz = r.unpack("<I3f")
                    base_indices.append(vi)
            else:
                offsets: List[VertexMorphOffset] = []
                for _ in range(vcnt):
                    bi, dx, dy, dz = r.unpack("<I3f")
                    real_vi = base_indices[bi] if 0 <= bi < len(base_indices) else bi
                    offsets.append(VertexMorphOffset(real_vi, (dx, dy, dz)))
                morphs.append(MmdMorph(name=m_name, panel=panel or 4, morph_type=MorphType.VERTEX, offsets=offsets))
        model.morphs = morphs

    return model
