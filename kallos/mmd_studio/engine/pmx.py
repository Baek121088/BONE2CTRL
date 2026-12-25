# -*- coding: utf-8 -*-
"""Clean-room PMX 2.0 / 2.1 binary reader and PMX 2.0 writer."""

from __future__ import annotations

import struct
from pathlib import Path
from typing import List, Tuple

from .model import (
    BoneFlags,
    BoneMorphOffset,
    BoneWeight,
    GroupMorphOffset,
    MmdBone,
    MmdDisplayFrame,
    MmdFormatError,
    MmdIkLink,
    MmdMaterial,
    MmdModel,
    MmdMorph,
    MmdTexture,
    MmdVertex,
    MorphType,
    UvMorphOffset,
    VertexMorphOffset,
    WeightType,
)

_VERTEX_INDEX_FMT = {1: "<B", 2: "<H", 4: "<i"}
_SIGNED_INDEX_FMT = {1: "<b", 2: "<h", 4: "<i"}


class _BinaryReader:
    """Fast bounds-checked little-endian cursor over an in-memory bytes buffer."""

    __slots__ = ("_buf", "_mv", "_pos", "_end", "encoding")

    def __init__(self, data: bytes) -> None:
        self._buf = data
        self._mv = memoryview(data)
        self._pos = 0
        self._end = len(data)
        self.encoding = "utf-16-le"

    @property
    def remaining(self) -> int:
        return self._end - self._pos

    def read_bytes(self, n: int) -> bytes:
        if n < 0 or self._pos + n > self._end:
            raise MmdFormatError(f"Unexpected EOF while reading {n} bytes at offset {self._pos}")
        start = self._pos
        self._pos += n
        return self._buf[start : self._pos]

    def unpack(self, fmt: str):
        size = struct.calcsize(fmt)
        if self._pos + size > self._end:
            raise MmdFormatError(f"Unexpected EOF while unpacking '{fmt}' at offset {self._pos}")
        vals = struct.unpack_from(fmt, self._mv, self._pos)
        self._pos += size
        return vals

    def u8(self) -> int:
        return self.unpack("<B")[0]

    def i32(self) -> int:
        return self.unpack("<i")[0]

    def f32(self) -> float:
        return self.unpack("<f")[0]

    def vec2(self) -> Tuple[float, float]:
        return self.unpack("<2f")

    def vec3(self) -> Tuple[float, float, float]:
        return self.unpack("<3f")

    def vec4(self) -> Tuple[float, float, float, float]:
        return self.unpack("<4f")

    def text(self) -> str:
        length = self.i32()
        if length <= 0:
            return ""
        raw = self.read_bytes(length)
        return raw.decode(self.encoding, errors="replace")

    def index(self, size: int, *, unsigned_vertex: bool = False) -> int:
        table = _VERTEX_INDEX_FMT if unsigned_vertex else _SIGNED_INDEX_FMT
        fmt = table.get(size)
        if fmt is None:
            raise MmdFormatError(f"Unsupported PMX index byte size: {size}")
        return self.unpack(fmt)[0]


def load_pmx(path: str) -> MmdModel:
    """Parse a PMX 2.0 or 2.1 binary file into an MmdModel."""
    raw = Path(path).read_bytes()
    r = _BinaryReader(raw)

    magic = r.read_bytes(4)
    if magic != b"PMX ":
        raise MmdFormatError(f"Invalid PMX signature: {magic!r}")
    version = round(r.f32(), 2)
    if version not in (2.0, 2.1):
        raise MmdFormatError(f"Unsupported PMX version: {version}")

    gcount = r.u8()
    gbytes = r.read_bytes(gcount)
    if len(gbytes) < 8:
        raise MmdFormatError(f"PMX globals header too short ({len(gbytes)} bytes)")

    r.encoding = "utf-16-le" if gbytes[0] == 0 else "utf-8"
    extra_uv_count = int(gbytes[1])
    v_sz, tex_sz, mat_sz, bone_sz, morph_sz, rigid_sz = (
        int(gbytes[2]),
        int(gbytes[3]),
        int(gbytes[4]),
        int(gbytes[5]),
        int(gbytes[6]),
        int(gbytes[7]),
    )

    name_jp = r.text()
    name_en = r.text()
    comment_jp = r.text()
    comment_en = r.text()

    model = MmdModel(
        name=name_jp or name_en or Path(path).stem,
        name_en=name_en,
        comment=comment_jp,
        comment_en=comment_en,
        version=version,
        source_format="pmx",
        extra_uv_count=extra_uv_count,
    )

    # --- Vertices -----------------------------------------------------------------
    v_count = r.i32()
    if v_count < 0:
        raise MmdFormatError(f"Invalid PMX vertex count: {v_count}")
    bone_fmt = _SIGNED_INDEX_FMT[bone_sz]
    bdef1_fmt = bone_fmt
    bdef2_fmt = "<" + bone_fmt[1] * 2 + "f"
    bdef4_fmt = "<" + bone_fmt[1] * 4 + "4f"
    sdef_fmt = "<" + bone_fmt[1] * 2 + "10f"

    verts: List[MmdVertex] = []
    for _ in range(v_count):
        px, py, pz, nx, ny, nz, u, v = r.unpack("<8f")
        extra_uvs = tuple(r.vec4() for _ in range(extra_uv_count)) if extra_uv_count else ()
        wtype = r.u8()
        if wtype == WeightType.BDEF1:
            (b0,) = r.unpack(bdef1_fmt)
            bw = BoneWeight(WeightType.BDEF1, (b0,), (1.0,))
        elif wtype == WeightType.BDEF2:
            b0, b1, w0 = r.unpack(bdef2_fmt)
            bw = BoneWeight(WeightType.BDEF2, (b0, b1), (w0, 1.0 - w0))
        elif wtype in (WeightType.BDEF4, WeightType.QDEF):
            b0, b1, b2, b3, w0, w1, w2, w3 = r.unpack(bdef4_fmt)
            bw = BoneWeight(wtype, (b0, b1, b2, b3), (w0, w1, w2, w3))
        elif wtype == WeightType.SDEF:
            b0, b1, w0, cx, cy, cz, r0x, r0y, r0z, r1x, r1y, r1z = r.unpack(sdef_fmt)
            bw = BoneWeight(
                WeightType.SDEF,
                (b0, b1),
                (w0, 1.0 - w0),
                sdef_c=(cx, cy, cz),
                sdef_r0=(r0x, r0y, r0z),
                sdef_r1=(r1x, r1y, r1z),
            )
        else:
            raise MmdFormatError(f"Unknown PMX skinning weight type: {wtype}")
        edge = r.f32()
        verts.append(MmdVertex((px, py, pz), (nx, ny, nz), (u, v), extra_uvs, bw, edge))
    model.vertices = verts

    # --- Surfaces (triangle indices) ----------------------------------------------
    idx_count = r.i32()
    if idx_count < 0:
        raise MmdFormatError(f"Invalid PMX surface index count: {idx_count}")
    v_char = _VERTEX_INDEX_FMT[v_sz][1]
    all_idx = r.unpack(f"<{idx_count}{v_char}") if idx_count else ()
    tri_count = idx_count // 3
    model.faces = [(all_idx[i * 3], all_idx[i * 3 + 1], all_idx[i * 3 + 2]) for i in range(tri_count)]

    # --- Textures -----------------------------------------------------------------
    t_count = r.i32()
    model.textures = [MmdTexture(r.text()) for _ in range(max(0, t_count))]

    # --- Materials ----------------------------------------------------------------
    m_count = r.i32()
    mats: List[MmdMaterial] = []
    for _ in range(max(0, m_count)):
        m_jp = r.text()
        m_en = r.text()
        dr, dg, db, da = r.vec4()
        sr, sg, sb = r.vec3()
        spec_pow = r.f32()
        ar, ag, ab = r.vec3()
        draw_flags = r.u8()
        er, eg, eb, ea = r.vec4()
        edge_size = r.f32()
        tex_idx = r.index(tex_sz)
        sph_idx = r.index(tex_sz)
        sph_mode = r.u8()
        shared_toon = bool(r.u8())
        toon_idx = r.u8() if shared_toon else r.index(tex_sz)
        memo = r.text()
        face_vert_count = r.i32()
        mats.append(
            MmdMaterial(
                name=m_jp,
                name_en=m_en,
                diffuse=(dr, dg, db, da),
                specular=(sr, sg, sb),
                specularity=spec_pow,
                ambient=(ar, ag, ab),
                draw_flags=draw_flags,
                edge_color=(er, eg, eb, ea),
                edge_size=edge_size,
                texture_index=tex_idx,
                sphere_texture_index=sph_idx,
                sphere_mode=sph_mode,
                shared_toon=shared_toon,
                toon_index=toon_idx,
                memo=memo,
                face_vertex_count=face_vert_count,
            )
        )
    model.materials = mats

    # --- Bones --------------------------------------------------------------------
    if r.remaining >= 4:
        b_count = r.i32()
        bones: List[MmdBone] = []
        for _ in range(max(0, b_count)):
            b_jp = r.text()
            b_en = r.text()
            pos = r.vec3()
            parent_idx = r.index(bone_sz)
            layer = r.i32()
            (flags,) = r.unpack("<H")

            tail_idx = -1
            tail_offset = (0.0, 0.0, 0.0)
            if flags & BoneFlags.TAIL_IS_BONE:
                tail_idx = r.index(bone_sz)
            else:
                tail_offset = r.vec3()

            inherit_parent = -1
            inherit_ratio = 0.0
            if flags & (BoneFlags.INHERIT_ROTATION | BoneFlags.INHERIT_TRANSLATION):
                inherit_parent = r.index(bone_sz)
                inherit_ratio = r.f32()

            fixed_axis = r.vec3() if (flags & BoneFlags.FIXED_AXIS) else None
            local_x, local_z = (r.vec3(), r.vec3()) if (flags & BoneFlags.LOCAL_AXIS) else (None, None)
            ext_parent = r.i32() if (flags & BoneFlags.EXTERNAL_PARENT) else None

            ik_target = -1
            ik_loops = 0
            ik_limit = 0.0
            ik_links: List[MmdIkLink] = []
            if flags & BoneFlags.IK:
                ik_target = r.index(bone_sz)
                ik_loops = r.i32()
                ik_limit = r.f32()
                link_count = r.i32()
                for _ in range(max(0, link_count)):
                    link_bone = r.index(bone_sz)
                    has_lim = bool(r.u8())
                    lim_min = r.vec3() if has_lim else (0.0, 0.0, 0.0)
                    lim_max = r.vec3() if has_lim else (0.0, 0.0, 0.0)
                    ik_links.append(MmdIkLink(link_bone, has_lim, lim_min, lim_max))

            bones.append(
                MmdBone(
                    name=b_jp,
                    name_en=b_en,
                    position=pos,
                    parent_index=parent_idx,
                    layer=layer,
                    flags=flags,
                    tail_index=tail_idx,
                    tail_offset=tail_offset,
                    inherit_parent_index=inherit_parent,
                    inherit_ratio=inherit_ratio,
                    fixed_axis=fixed_axis,
                    local_axis_x=local_x,
                    local_axis_z=local_z,
                    external_parent_key=ext_parent,
                    ik_target_index=ik_target,
                    ik_loop_count=ik_loops,
                    ik_limit_rad=ik_limit,
                    ik_links=ik_links,
                )
            )
        model.bones = bones

    # --- Morphs -------------------------------------------------------------------
    if r.remaining >= 4:
        morph_count = r.i32()
        morphs: List[MmdMorph] = []
        for _ in range(max(0, morph_count)):
            mo_jp = r.text()
            mo_en = r.text()
            panel = r.u8()
            mtype = r.u8()
            ocount = r.i32()
            offsets = []
            if mtype in (MorphType.GROUP, MorphType.FLIP):
                for _ in range(max(0, ocount)):
                    offsets.append(GroupMorphOffset(r.index(morph_sz), r.f32()))
            elif mtype == MorphType.VERTEX:
                v_fmt = _VERTEX_INDEX_FMT[v_sz]
                entry_fmt = "<" + v_fmt[1] + "3f"
                for _ in range(max(0, ocount)):
                    vi, dx, dy, dz = r.unpack(entry_fmt)
                    offsets.append(VertexMorphOffset(vi, (dx, dy, dz)))
            elif mtype == MorphType.BONE:
                b_fmt = _SIGNED_INDEX_FMT[bone_sz]
                entry_fmt = "<" + b_fmt[1] + "7f"
                for _ in range(max(0, ocount)):
                    bi, tx, ty, tz, qx, qy, qz, qw = r.unpack(entry_fmt)
                    offsets.append(BoneMorphOffset(bi, (tx, ty, tz), (qx, qy, qz, qw)))
            elif MorphType.UV <= mtype <= MorphType.EXTRA_UV4:
                v_fmt = _VERTEX_INDEX_FMT[v_sz]
                entry_fmt = "<" + v_fmt[1] + "4f"
                for _ in range(max(0, ocount)):
                    vi, du, dv, dw, dz = r.unpack(entry_fmt)
                    offsets.append(UvMorphOffset(vi, (du, dv, dw, dz)))
            elif mtype == MorphType.MATERIAL:
                # 1 + (4 + 3 + 1 + 3 + 4 + 1 + 4 + 4 + 4) * 4 = 113 bytes after material index
                for _ in range(max(0, ocount)):
                    r.index(mat_sz)
                    r.read_bytes(113)
            elif mtype == MorphType.IMPULSE:
                for _ in range(max(0, ocount)):
                    r.index(rigid_sz)
                    r.read_bytes(1 + 24)
            else:
                raise MmdFormatError(f"Unsupported PMX morph type: {mtype}")
            morphs.append(MmdMorph(mo_jp, mo_en, panel, mtype, offsets))
        model.morphs = morphs

    # --- Display frames (optional) ------------------------------------------------
    if r.remaining >= 4:
        try:
            f_count = r.i32()
            frames: List[MmdDisplayFrame] = []
            for _ in range(max(0, f_count)):
                f_jp = r.text()
                f_en = r.text()
                special = bool(r.u8())
                ecount = r.i32()
                items = []
                for _ in range(max(0, ecount)):
                    etype = r.u8()
                    eidx = r.index(bone_sz) if etype == 0 else r.index(morph_sz)
                    items.append((etype, eidx))
                frames.append(MmdDisplayFrame(f_jp, f_en, special, items))
            model.display_frames = frames
        except MmdFormatError:
            pass

    return model


def _pick_vertex_index_size(count: int) -> int:
    if count <= 0xFF:
        return 1
    if count <= 0xFFFF:
        return 2
    return 4


def _pick_signed_index_size(count: int) -> int:
    if count <= 127:
        return 1
    if count <= 32767:
        return 2
    return 4


def _pack_text(out: bytearray, value: str) -> None:
    encoded = (value or "").encode("utf-16-le")
    out.extend(struct.pack("<i", len(encoded)))
    out.extend(encoded)


def save_pmx(path: str, model: MmdModel) -> str:
    """Serialize an MmdModel to a valid PMX 2.0 UTF-16LE binary file."""
    out = bytearray()
    v_sz = _pick_vertex_index_size(len(model.vertices))
    tex_sz = _pick_signed_index_size(len(model.textures))
    mat_sz = _pick_signed_index_size(len(model.materials))
    bone_sz = _pick_signed_index_size(len(model.bones))
    morph_sz = _pick_signed_index_size(len(model.morphs))
    rigid_sz = 1

    v_fmt = _VERTEX_INDEX_FMT[v_sz]
    tex_fmt = _SIGNED_INDEX_FMT[tex_sz]
    bone_fmt = _SIGNED_INDEX_FMT[bone_sz]
    morph_fmt = _SIGNED_INDEX_FMT[morph_sz]

    # Header + 8 globals
    out.extend(b"PMX ")
    out.extend(struct.pack("<f", 2.0))
    out.extend(struct.pack("<9B", 8, 0, model.extra_uv_count, v_sz, tex_sz, mat_sz, bone_sz, morph_sz, rigid_sz))

    _pack_text(out, model.name)
    _pack_text(out, model.name_en)
    _pack_text(out, model.comment)
    _pack_text(out, model.comment_en)

    # Vertices
    out.extend(struct.pack("<i", len(model.vertices)))
    bdef1_fmt = bone_fmt
    bdef2_fmt = "<" + bone_fmt[1] * 2 + "f"
    bdef4_fmt = "<" + bone_fmt[1] * 4 + "4f"
    sdef_fmt = "<" + bone_fmt[1] * 2 + "10f"
    for vtx in model.vertices:
        out.extend(struct.pack("<8f", *vtx.position, *vtx.normal, *vtx.uv))
        for k in range(model.extra_uv_count):
            uv4 = vtx.extra_uvs[k] if k < len(vtx.extra_uvs) else (0.0, 0.0, 0.0, 0.0)
            out.extend(struct.pack("<4f", *uv4))
        bw = vtx.weight
        wtype = bw.weight_type
        if wtype == WeightType.BDEF1:
            b0 = bw.bones[0] if bw.bones else 0
            out.extend(struct.pack("<B", WeightType.BDEF1))
            out.extend(struct.pack(bdef1_fmt, b0))
        elif wtype == WeightType.BDEF2:
            b0 = bw.bones[0] if len(bw.bones) > 0 else 0
            b1 = bw.bones[1] if len(bw.bones) > 1 else 0
            w0 = bw.weights[0] if bw.weights else 1.0
            out.extend(struct.pack("<B", WeightType.BDEF2))
            out.extend(struct.pack(bdef2_fmt, b0, b1, w0))
        elif wtype == WeightType.SDEF and bw.sdef_c and bw.sdef_r0 and bw.sdef_r1:
            b0 = bw.bones[0] if len(bw.bones) > 0 else 0
            b1 = bw.bones[1] if len(bw.bones) > 1 else 0
            w0 = bw.weights[0] if bw.weights else 1.0
            out.extend(struct.pack("<B", WeightType.SDEF))
            out.extend(struct.pack(sdef_fmt, b0, b1, w0, *bw.sdef_c, *bw.sdef_r0, *bw.sdef_r1))
        else:
            bs = list(bw.bones[:4]) + [0] * max(0, 4 - len(bw.bones))
            ws = list(bw.weights[:4]) + [0.0] * max(0, 4 - len(bw.weights))
            out.extend(struct.pack("<B", WeightType.BDEF4))
            out.extend(struct.pack(bdef4_fmt, bs[0], bs[1], bs[2], bs[3], ws[0], ws[1], ws[2], ws[3]))
        out.extend(struct.pack("<f", vtx.edge_scale))

    # Surfaces
    out.extend(struct.pack("<i", len(model.faces) * 3))
    v_char = v_fmt[1]
    if model.faces:
        flat_faces = [idx for tri in model.faces for idx in tri]
        out.extend(struct.pack(f"<{len(flat_faces)}{v_char}", *flat_faces))

    # Textures
    out.extend(struct.pack("<i", len(model.textures)))
    for tex in model.textures:
        _pack_text(out, tex.path)

    # Materials
    out.extend(struct.pack("<i", len(model.materials)))
    for mat in model.materials:
        _pack_text(out, mat.name)
        _pack_text(out, mat.name_en)
        out.extend(struct.pack("<4f3ff3f", *mat.diffuse, *mat.specular, mat.specularity, *mat.ambient))
        out.extend(struct.pack("<B4ff", mat.draw_flags, *mat.edge_color, mat.edge_size))
        out.extend(struct.pack(tex_fmt, mat.texture_index))
        out.extend(struct.pack(tex_fmt, mat.sphere_texture_index))
        out.extend(struct.pack("<BB", mat.sphere_mode, 1 if mat.shared_toon else 0))
        if mat.shared_toon:
            out.extend(struct.pack("<B", max(0, min(255, int(mat.toon_index)))))
        else:
            out.extend(struct.pack(tex_fmt, mat.toon_index))
        _pack_text(out, mat.memo)
        out.extend(struct.pack("<i", mat.face_vertex_count))

    # Bones
    out.extend(struct.pack("<i", len(model.bones)))
    for bone in model.bones:
        _pack_text(out, bone.name)
        _pack_text(out, bone.name_en)
        out.extend(struct.pack("<3f", *bone.position))
        out.extend(struct.pack(bone_fmt, bone.parent_index))
        flags = int(bone.flags)
        if bone.local_axis_x is not None and bone.local_axis_z is not None:
            flags |= BoneFlags.LOCAL_AXIS
        else:
            flags &= ~BoneFlags.LOCAL_AXIS
        if bone.fixed_axis is not None:
            flags |= BoneFlags.FIXED_AXIS
        else:
            flags &= ~BoneFlags.FIXED_AXIS
        out.extend(struct.pack("<iH", bone.layer, flags))
        if flags & BoneFlags.TAIL_IS_BONE:
            out.extend(struct.pack(bone_fmt, bone.tail_index))
        else:
            out.extend(struct.pack("<3f", *bone.tail_offset))
        if flags & (BoneFlags.INHERIT_ROTATION | BoneFlags.INHERIT_TRANSLATION):
            out.extend(struct.pack(bone_fmt, bone.inherit_parent_index))
            out.extend(struct.pack("<f", bone.inherit_ratio))
        if flags & BoneFlags.FIXED_AXIS:
            out.extend(struct.pack("<3f", *bone.fixed_axis))
        if flags & BoneFlags.LOCAL_AXIS:
            out.extend(struct.pack("<6f", *bone.local_axis_x, *bone.local_axis_z))
        if flags & BoneFlags.EXTERNAL_PARENT:
            out.extend(struct.pack("<i", bone.external_parent_key or 0))
        if flags & BoneFlags.IK:
            out.extend(struct.pack(bone_fmt, bone.ik_target_index))
            out.extend(struct.pack("<ifi", bone.ik_loop_count, bone.ik_limit_rad, len(bone.ik_links)))
            for link in bone.ik_links:
                out.extend(struct.pack(bone_fmt, link.bone_index))
                out.extend(struct.pack("<B", 1 if link.has_limits else 0))
                if link.has_limits:
                    out.extend(struct.pack("<6f", *link.limit_min, *link.limit_max))

    # Morphs (write Vertex and Group morphs cleanly)
    writable_morphs = [m for m in model.morphs if m.morph_type in (MorphType.VERTEX, MorphType.GROUP)]
    out.extend(struct.pack("<i", len(writable_morphs)))
    for morph in writable_morphs:
        _pack_text(out, morph.name)
        _pack_text(out, morph.name_en)
        out.extend(struct.pack("<BBi", morph.panel, morph.morph_type, len(morph.offsets)))
        if morph.morph_type == MorphType.VERTEX:
            entry_fmt = "<" + v_char + "3f"
            for off in morph.offsets:
                out.extend(struct.pack(entry_fmt, off.vertex_index, *off.offset))
        elif morph.morph_type == MorphType.GROUP:
            entry_fmt = "<" + morph_fmt[1] + "f"
            for off in morph.offsets:
                out.extend(struct.pack(entry_fmt, off.morph_index, off.ratio))

    # Display frames (Root + Expressions minimal standard frames if none provided)
    frames = list(model.display_frames)
    if not frames:
        root_items = [(0, 0)] if model.bones else []
        exp_items = [(1, i) for i in range(len(writable_morphs))]
        frames = [
            MmdDisplayFrame("Root", "Root", True, root_items),
            MmdDisplayFrame("表情", "Exp", True, exp_items),
        ]
    out.extend(struct.pack("<i", len(frames)))
    for fr in frames:
        _pack_text(out, fr.name)
        _pack_text(out, fr.name_en)
        out.extend(struct.pack("<Bi", 1 if fr.is_special else 0, len(fr.items)))
        for etype, eidx in fr.items:
            out.extend(struct.pack("<B", etype))
            out.extend(struct.pack(bone_fmt if etype == 0 else morph_fmt, eidx))

    # Rigid bodies (0) & Joints (0)
    out.extend(struct.pack("<ii", 0, 0))

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(bytes(out))
    return str(target)
