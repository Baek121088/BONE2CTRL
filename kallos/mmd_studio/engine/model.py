# -*- coding: utf-8 -*-
"""Clean-room MMD intermediate representation (PMX 2.0/2.1, PMD 1.0, DirectX .x).

Pure Python with zero external dependencies and zero Maya imports so the parser
and writer can be tested standalone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple


class MmdFormatError(ValueError):
    """Raised when an MMD file is malformed or uses an unsupported format."""


class WeightType:
    BDEF1 = 0
    BDEF2 = 1
    BDEF4 = 2
    SDEF = 3
    QDEF = 4


class BoneFlags:
    TAIL_IS_BONE = 0x0001
    ROTATABLE = 0x0002
    TRANSLATABLE = 0x0004
    VISIBLE = 0x0008
    ENABLED = 0x0010
    IK = 0x0020
    INHERIT_LOCAL = 0x0080
    INHERIT_ROTATION = 0x0100
    INHERIT_TRANSLATION = 0x0200
    FIXED_AXIS = 0x0400
    LOCAL_AXIS = 0x0800
    AFTER_PHYSICS = 0x1000
    EXTERNAL_PARENT = 0x2000


class MorphType:
    GROUP = 0
    VERTEX = 1
    BONE = 2
    UV = 3
    EXTRA_UV1 = 4
    EXTRA_UV2 = 5
    EXTRA_UV3 = 6
    EXTRA_UV4 = 7
    MATERIAL = 8
    FLIP = 9
    IMPULSE = 10


@dataclass
class BoneWeight:
    weight_type: int = WeightType.BDEF1
    bones: Tuple[int, ...] = (0,)
    weights: Tuple[float, ...] = (1.0,)
    sdef_c: Optional[Tuple[float, float, float]] = None
    sdef_r0: Optional[Tuple[float, float, float]] = None
    sdef_r1: Optional[Tuple[float, float, float]] = None


@dataclass
class MmdVertex:
    position: Tuple[float, float, float]
    normal: Tuple[float, float, float] = (0.0, 1.0, 0.0)
    uv: Tuple[float, float] = (0.0, 0.0)
    extra_uvs: Tuple[Tuple[float, float, float, float], ...] = ()
    weight: BoneWeight = field(default_factory=BoneWeight)
    edge_scale: float = 1.0


@dataclass
class MmdTexture:
    path: str
    source_path: str = ""

    def __post_init__(self) -> None:
        if not self.source_path:
            self.source_path = self.path


@dataclass
class MmdMaterial:
    name: str
    name_en: str = ""
    diffuse: Tuple[float, float, float, float] = (1.0, 1.0, 1.0, 1.0)
    specular: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    specularity: float = 5.0
    ambient: Tuple[float, float, float] = (0.5, 0.5, 0.5)
    draw_flags: int = 0
    edge_color: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0)
    edge_size: float = 1.0
    texture_index: int = -1
    sphere_texture_index: int = -1
    sphere_mode: int = 0
    shared_toon: bool = True
    toon_index: int = 0
    memo: str = ""
    face_vertex_count: int = 0

    @property
    def face_count(self) -> int:
        return self.face_vertex_count // 3


@dataclass
class MmdIkLink:
    bone_index: int
    has_limits: bool = False
    limit_min: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    limit_max: Tuple[float, float, float] = (0.0, 0.0, 0.0)


@dataclass
class MmdBone:
    name: str
    name_en: str = ""
    position: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    parent_index: int = -1
    layer: int = 0
    flags: int = BoneFlags.ROTATABLE | BoneFlags.VISIBLE | BoneFlags.ENABLED
    tail_index: int = -1
    tail_offset: Tuple[float, float, float] = (0.0, 0.0, 0.0)
    inherit_parent_index: int = -1
    inherit_ratio: float = 0.0
    fixed_axis: Optional[Tuple[float, float, float]] = None
    local_axis_x: Optional[Tuple[float, float, float]] = None
    local_axis_z: Optional[Tuple[float, float, float]] = None
    external_parent_key: Optional[int] = None
    ik_target_index: int = -1
    ik_loop_count: int = 0
    ik_limit_rad: float = 0.0
    ik_links: List[MmdIkLink] = field(default_factory=list)


@dataclass
class VertexMorphOffset:
    vertex_index: int
    offset: Tuple[float, float, float]


@dataclass
class GroupMorphOffset:
    morph_index: int
    ratio: float


@dataclass
class UvMorphOffset:
    vertex_index: int
    offset: Tuple[float, float, float, float]


@dataclass
class BoneMorphOffset:
    bone_index: int
    translation: Tuple[float, float, float]
    rotation: Tuple[float, float, float, float]


@dataclass
class MmdMorph:
    name: str
    name_en: str = ""
    panel: int = 4  # 1=Brow, 2=Eye, 3=Mouth, 4=Other
    morph_type: int = MorphType.VERTEX
    offsets: List[Any] = field(default_factory=list)


@dataclass
class MmdDisplayFrame:
    name: str
    name_en: str = ""
    is_special: bool = False
    items: List[Tuple[int, int]] = field(default_factory=list)  # (0=bone|1=morph, index)


@dataclass
class MmdModel:
    name: str = "MMD_Model"
    name_en: str = ""
    comment: str = ""
    comment_en: str = ""
    version: float = 2.0
    source_format: str = "pmx"
    extra_uv_count: int = 0
    vertices: List[MmdVertex] = field(default_factory=list)
    faces: List[Tuple[int, int, int]] = field(default_factory=list)
    textures: List[MmdTexture] = field(default_factory=list)
    materials: List[MmdMaterial] = field(default_factory=list)
    bones: List[MmdBone] = field(default_factory=list)
    morphs: List[MmdMorph] = field(default_factory=list)
    display_frames: List[MmdDisplayFrame] = field(default_factory=list)
