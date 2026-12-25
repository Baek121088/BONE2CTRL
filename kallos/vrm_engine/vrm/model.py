"""Unified VRM model. VRM 0.x, 1.0-beta and 1.0 all load into these types,
using VRM 1.0 naming and units. Each object keeps its source JSON in ``raw``.

Lengths/positions are converted to the target space (see space.py); angles in
look-at range maps stay in degrees as in the spec.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Humanoid:
    bones: Dict[str, int] = field(default_factory=dict)          # VRM 1.0 bone name -> node index
    source_names: Dict[str, str] = field(default_factory=dict)   # VRM 1.0 name -> name used in the file
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class MorphBind:
    node: Optional[int]
    mesh: Optional[int]
    index: int
    weight: float                     # 0..1


@dataclass
class MaterialColorBind:
    material: int
    type: str                         # color | emissionColor | shadeColor | matcapColor | rimColor | outlineColor
    target_value: List[float]


@dataclass
class TextureTransformBind:
    material: int
    scale: List[float]
    offset: List[float]


@dataclass
class Expression:
    name: str
    preset: Optional[str]             # VRM 1.0 preset name, None for custom
    is_binary: bool = False
    morph_binds: List[MorphBind] = field(default_factory=list)
    material_color_binds: List[MaterialColorBind] = field(default_factory=list)
    texture_transform_binds: List[TextureTransformBind] = field(default_factory=list)
    override_blink: str = "none"
    override_look_at: str = "none"
    override_mouth: str = "none"
    unsupported_material_values: List[Dict[str, Any]] = field(default_factory=list)
    source_name: Optional[str] = None  # name / presetName as written in the file
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class FirstPersonAnnotation:
    node: int
    type: str                         # auto | both | thirdPersonOnly | firstPersonOnly


@dataclass
class FirstPerson:
    annotations: List[FirstPersonAnnotation] = field(default_factory=list)
    first_person_bone: Optional[int] = None    # VRM 0.x only
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class RangeMap:
    input_max_value: float = 90.0
    output_scale: float = 10.0
    curve: Optional[List[float]] = None   # VRM 0.x curve (kept as-is)


@dataclass
class LookAt:
    type: str = "bone"                # bone | expression
    offset_from_head_bone: List[float] = field(default_factory=lambda: [0.0, 0.0, 0.0])
    horizontal_inner: RangeMap = field(default_factory=RangeMap)
    horizontal_outer: RangeMap = field(default_factory=RangeMap)
    vertical_down: RangeMap = field(default_factory=RangeMap)
    vertical_up: RangeMap = field(default_factory=RangeMap)
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Collider:
    node: int
    shape: str                        # sphere | capsule | plane
    offset: List[float]
    radius: float = 0.0
    tail: Optional[List[float]] = None
    normal: Optional[List[float]] = None
    inside: bool = False
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ColliderGroup:
    name: str
    colliders: List[int]
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class SpringJoint:
    node: int
    hit_radius: float = 0.0
    stiffness: float = 1.0
    gravity_power: float = 0.0
    gravity_dir: List[float] = field(default_factory=lambda: [0.0, -1.0, 0.0])
    drag_force: float = 0.5
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Spring:
    name: str
    joints: List[SpringJoint]
    collider_groups: List[int] = field(default_factory=list)
    center: Optional[int] = None
    vrm0_virtual_tail: bool = False   # VRM 0.x simulates a 7cm virtual tail after the last joint
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class NodeConstraint:
    node: int
    type: str                         # roll | aim | rotation
    source: int
    axis: Optional[str] = None        # rollAxis / aimAxis
    weight: float = 1.0
    raw: Dict[str, Any] = field(default_factory=dict)


@dataclass
class VrmModel:
    kind: str                         # vrm0 | vrm1 | vrma | gltf
    spec_version: Optional[str] = None
    exporter: Optional[str] = None
    is_beta: bool = False
    meta: Dict[str, Any] = field(default_factory=dict)          # VRM 1.0 meta keys
    meta_raw: Dict[str, Any] = field(default_factory=dict)
    humanoid: Humanoid = field(default_factory=Humanoid)
    expressions: List[Expression] = field(default_factory=list)
    first_person: FirstPerson = field(default_factory=FirstPerson)
    look_at: LookAt = field(default_factory=LookAt)
    colliders: List[Collider] = field(default_factory=list)
    collider_groups: List[ColliderGroup] = field(default_factory=list)
    springs: List[Spring] = field(default_factory=list)
    constraints: List[NodeConstraint] = field(default_factory=list)
    animation: Dict[str, Any] = field(default_factory=dict)     # VRMC_vrm_animation mapping
    raw_extensions: Dict[str, Any] = field(default_factory=dict)

    def joint_nodes(self):
        out = set(self.humanoid.bones.values())
        for s in self.springs:
            out.update(j.node for j in s.joints)
        out.update(c.node for c in self.colliders)
        out.update(self.animation.get("humanoid", {}).values())
        return out
