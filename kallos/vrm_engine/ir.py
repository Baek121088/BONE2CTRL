"""Intermediate representation produced by the engine.

Everything here is plain Python data (no Maya types) so the engine can be
tested outside Maya. Converted values (positions, transforms, ...) are already
in the target space chosen by ImportOptions; every object also keeps the
original glTF JSON in ``raw`` so nothing in the source file is lost.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass
class ImportOptions:
    scale: float = 100.0              # glTF meters -> Maya centimeters
    vrm0_face_plus_z: bool = True     # rotate VRM 0.x avatars 180 deg so they face +Z like VRM 1.0
    flip_v: bool = True               # glTF UV origin is top-left, Maya is bottom-left
    weld: str = "shared"              # "none" | "shared" | "full"  (see mesh.py)
    load_animations: bool = True


# ----------------------------------------------------------------- textures
@dataclass
class Image:
    index: int
    name: str
    mime_type: Optional[str]
    uri: Optional[str]
    buffer_view: Optional[int]
    file_name: str                    # unique, filesystem-safe name for extraction
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class TextureRef:
    texture: int
    image: Optional[int]
    tex_coord: int = 0
    scale: float = 1.0                # normalTexture.scale / occlusion strength
    offset: Tuple[float, float] = (0.0, 0.0)   # KHR_texture_transform
    rotation: float = 0.0
    uv_scale: Tuple[float, float] = (1.0, 1.0)
    sampler: Dict[str, Any] = field(default_factory=dict)
    raw: Dict[str, Any] = field(default_factory=dict)


# ----------------------------------------------------------------- materials
@dataclass
class Material:
    index: int
    name: str
    shading: str                      # "mtoon" | "unlit" | "pbr"
    alpha_mode: str = "OPAQUE"
    alpha_cutoff: float = 0.5
    double_sided: bool = False
    base_color_factor: List[float] = field(default_factory=lambda: [1.0, 1.0, 1.0, 1.0])
    base_color_texture: Optional[TextureRef] = None
    metallic_factor: float = 1.0
    roughness_factor: float = 1.0
    metallic_roughness_texture: Optional[TextureRef] = None
    normal_texture: Optional[TextureRef] = None
    occlusion_texture: Optional[TextureRef] = None
    emissive_factor: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    emissive_texture: Optional[TextureRef] = None
    emissive_strength: float = 1.0
    mtoon: Optional[Dict[str, Any]] = None        # MToon 1.0 style parameters
    source: str = "gltf"                          # "gltf" | "vrm0" | "vrm1"
    vrm0_shader: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict)
    vrm0_raw: Optional[Dict[str, Any]] = None


# ----------------------------------------------------------------- meshes
@dataclass
class MorphTarget:
    name: str
    default_weight: float
    position_indices: List[int]       # welded vertex ids with a non-zero delta
    position_deltas: List[float]      # flat xyz, same order as position_indices
    normal_corners: List[int]         # face-vertex (corner) ids with a non-zero delta
    normal_deltas: List[float]
    tangent_corners: List[int]
    tangent_deltas: List[float]


@dataclass
class UvSet:
    index: int                        # TEXCOORD_<index>
    u: List[float]
    v: List[float]
    corner_ids: List[int]             # per corner -> uv id, -1 when the primitive has no such set


@dataclass
class ColorSet:
    index: int                        # COLOR_<index>
    components: int                   # 3 or 4 in the source
    corner_rgba: List[Optional[Tuple[float, float, float, float]]]


@dataclass
class MeshData:
    index: int
    name: str
    points: List[float]               # flat xyz of welded vertices (converted)
    face_counts: List[int]            # vertices per face (always 3)
    face_connects: List[int]          # welded vertex id per corner
    face_material: List[int]          # glTF material index per face, -1 = default
    face_primitive: List[int]         # source primitive index per face
    corner_source: List[Tuple[int, int]]     # per corner -> (primitive, glTF vertex index)
    vertex_source: List[Tuple[int, int]]     # per welded vertex -> representative (primitive, glTF vertex)
    normals: Optional[List[Optional[Tuple[float, float, float]]]]   # per corner
    tangents: Optional[List[Optional[Tuple[float, float, float, float]]]]
    uv_sets: List[UvSet]
    color_sets: List[ColorSet]
    skin_influences: Optional[List[List[Tuple[int, float]]]]   # per welded vertex [(skin joint slot, weight)]
    morph_targets: List[MorphTarget]
    custom_attributes: Dict[str, Any] = field(default_factory=dict)  # "_FOO": per corner tuples
    degenerate_faces: List[int] = field(default_factory=list)       # faces with a repeated vertex
    unsupported_primitives: List[Dict[str, Any]] = field(default_factory=list)
    weld_mode: str = "shared"
    raw: Dict[str, Any] = field(default_factory=dict)

    @property
    def num_vertices(self):
        return len(self.points) // 3

    @property
    def num_faces(self):
        return len(self.face_counts)


# ----------------------------------------------------------------- scene
@dataclass
class Node:
    index: int
    name: str
    safe_name: str                    # unique Maya-legal name
    parent: Optional[int]
    children: List[int]
    translation: List[float]          # converted
    rotation: List[float]             # converted, quaternion xyzw
    scale: List[float]
    matrix: List[float]               # converted local matrix (column-major == Maya row-major)
    has_matrix: bool                  # source used "matrix" instead of TRS
    mesh: Optional[int] = None
    skin: Optional[int] = None
    camera: Optional[int] = None
    light: Optional[int] = None       # KHR_lights_punctual
    weights: Optional[List[float]] = None
    kind: str = "transform"           # "joint" | "transform"
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Skin:
    index: int
    name: str
    joints: List[int]                 # node indices; JOINTS_n values index this list
    inverse_bind_matrices: List[List[float]]   # converted, one per joint
    skeleton: Optional[int]
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class AnimationChannel:
    node: Optional[int]
    path: str                         # translation | rotation | scale | weights | pointer
    interpolation: str                # LINEAR | STEP | CUBICSPLINE
    times: List[float]
    values: List[float]               # flat, converted; CUBICSPLINE keeps in/value/out triplets
    components: int
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Animation:
    index: int
    name: str
    channels: List[AnimationChannel]
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Scene:
    nodes: List[Node]
    roots: List[int]
    meshes: List[MeshData]
    skins: List[Skin]
    materials: List[Material]
    images: List[Image]
    animations: List[Animation]
    cameras: List[Dict[str, Any]]
    lights: List[Dict[str, Any]]
    scene_name: str = ""
