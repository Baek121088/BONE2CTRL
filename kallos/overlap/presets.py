"""Production presets and JSON user preset manager for ApexOverlap."""

from __future__ import annotations

import json
import os
import re
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Tuple

from .constants import BakeTarget, SolverMode

RAMP_PRESET_POINTS: Dict[str, List[Tuple[float, float]]] = {
    "ease_in": [(0.0, 0.35), (0.35, 0.52), (0.7, 0.80), (1.0, 1.0)],
    "linear_up": [(0.0, 0.3), (1.0, 1.0)],
    "uniform": [(0.0, 1.0), (1.0, 1.0)],
    "s_curve": [(0.0, 0.2), (0.25, 0.3), (0.5, 0.6), (0.75, 0.9), (1.0, 1.0)],
    "bell": [(0.0, 0.3), (0.5, 1.0), (1.0, 0.45)],
    "tip_heavy": [(0.0, 0.15), (0.55, 0.35), (0.85, 0.80), (1.0, 1.0)],
    "root_heavy": [(0.0, 1.0), (0.5, 0.65), (1.0, 0.25)],
}


@dataclass
class OverlapSettings:
    """Complete serializable configuration for any ApexOverlap solve/bake."""

    solver_mode: str = SolverMode.KINETIC.value
    amplitude: float = 1.0
    softness: float = 0.50             # Lag / responsiveness [0.0..0.98]
    stiffness: float = 18.0            # Spring stiffness / Verlet pose matching
    damping: float = 3.8               # Velocity damping
    inertia: float = 0.42              # Overshoot / momentum retention [0..1]
    twist_scale: float = 0.5           # Twist follow-through multiplier [0..1.5]
    stretch: float = 0.0               # Squash & stretch intensity [0..1]
    cone_limit_deg: float = 75.0       # Max swing deflection from keyed pose (deg), 180 = unlimited
    teleport_guard: float = 80.0       # World-units/frame clamp (0 = disabled)
    substeps: int = 4

    overlap_rotation: bool = True
    overlap_translation: bool = False
    skip_root: bool = False
    adaptive_scale: bool = True
    aim_axis_override: str = "auto"    # "auto", "+X", "-X", "+Y", "-Y", "+Z", "-Z"
    axis_scale: List[float] = field(default_factory=lambda: [1.0, 1.0, 1.0])  # Per-axis X/Y/Z multiplier

    # Falloff ramp along chain (u in [0..1] -> multiplier in [0..1])
    ramp_points: List[List[float]] = field(
        default_factory=lambda: [[0.0, 0.35], [0.35, 0.52], [0.7, 0.80], [1.0, 1.0]]
    )

    # Gravity & Wind
    gravity: float = 0.0               # Downward acceleration (m/s^2 scaled)
    wind_strength: float = 0.0
    wind_frequency: float = 1.5
    wind_turbulence: float = 0.35
    wind_direction: List[float] = field(default_factory=lambda: [1.0, 0.0, 0.0])
    wind_rig_node: str = ""

    # Colliders (Verlet mode)
    floor_enabled: bool = False
    floor_height: float = 0.0
    collider_radius: float = 1.0
    collider_friction: float = 0.25

    # Loop / Cycle
    loop_enabled: bool = False
    loop_preroll_passes: int = 2
    loop_blend_frames: int = 4
    lead_in: bool = True               # Play the motion before the range first, so it does not start from rest

    # Baking
    bake_target: str = BakeTarget.NEW_LAYER_OVERRIDE.value
    layer_name: str = ""
    euler_filter: bool = True
    create_selection_set: bool = False
    smart_simplify: bool = False
    simplify_tolerance: float = 0.15

    # Stagger
    stagger_frames: float = 2.0
    stagger_amplitude: float = 1.0
    stagger_loop_wrap: bool = True

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "OverlapSettings":
        valid_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered = {k: v for k, v in data.items() if k in valid_fields}
        return cls(**filtered)

    def normalized_ramp_points(self) -> List[Tuple[float, float]]:
        pts = [(float(p[0]), float(p[1])) for p in self.ramp_points if len(p) >= 2]
        if not pts:
            return [(0.0, 1.0), (1.0, 1.0)]
        pts.sort(key=lambda pair: pair[0])
        return pts


BUILTIN_PRESETS: Dict[str, Dict] = {
    "Hair — Long Silky (긴 생머리)": OverlapSettings(
        solver_mode=SolverMode.VERLET.value,
        amplitude=1.0,
        softness=0.58,
        stiffness=10.0,
        damping=2.8,
        inertia=0.45,
        twist_scale=0.35,
        cone_limit_deg=65.0,
        gravity=4.5,
        wind_strength=1.2,
        wind_frequency=1.4,
        wind_turbulence=0.4,
        ramp_points=[[0.0, 0.08], [0.35, 0.28], [0.7, 0.72], [1.0, 1.0]],
    ).to_dict(),
    "Hair — Short Snappy (단발/스내피)": OverlapSettings(
        solver_mode=SolverMode.KINETIC.value,
        amplitude=0.85,
        softness=0.32,
        stiffness=28.0,
        damping=6.5,
        inertia=0.28,
        twist_scale=0.25,
        cone_limit_deg=45.0,
        ramp_points=[[0.0, 0.15], [0.5, 0.55], [1.0, 1.0]],
    ).to_dict(),
    "Tail — Heavy Feline (묵직한 꼬리)": OverlapSettings(
        solver_mode=SolverMode.SPRING.value,
        amplitude=1.15,
        softness=0.52,
        stiffness=14.0,
        damping=3.2,
        inertia=0.55,
        twist_scale=0.6,
        cone_limit_deg=80.0,
        gravity=2.5,
        ramp_points=[[0.0, 0.15], [0.4, 0.45], [0.8, 0.85], [1.0, 1.0]],
    ).to_dict(),
    "Tail — Light Fluffy (가볍고 탄력있는 꼬리)": OverlapSettings(
        solver_mode=SolverMode.SPRING.value,
        amplitude=1.25,
        softness=0.42,
        stiffness=22.0,
        damping=2.4,
        inertia=0.65,
        twist_scale=0.7,
        stretch=0.15,
        cone_limit_deg=85.0,
        ramp_points=[[0.0, 0.2], [0.5, 0.65], [1.0, 1.0]],
    ).to_dict(),
    "Cape / Cloak (망토 · 천)": OverlapSettings(
        solver_mode=SolverMode.VERLET.value,
        amplitude=1.1,
        softness=0.64,
        stiffness=8.0,
        damping=2.5,
        inertia=0.4,
        twist_scale=0.2,
        cone_limit_deg=70.0,
        gravity=7.5,
        wind_strength=2.2,
        wind_frequency=1.2,
        wind_turbulence=0.5,
        floor_enabled=True,
        ramp_points=[[0.0, 0.05], [0.3, 0.25], [0.65, 0.72], [1.0, 1.0]],
    ).to_dict(),
    "Ears — Floppy (처진 귀)": OverlapSettings(
        solver_mode=SolverMode.SPRING.value,
        amplitude=1.1,
        softness=0.48,
        stiffness=16.0,
        damping=2.6,
        inertia=0.6,
        twist_scale=0.4,
        cone_limit_deg=60.0,
        gravity=3.0,
        ramp_points=[[0.0, 0.25], [0.5, 0.68], [1.0, 1.0]],
    ).to_dict(),
    "Antenna / Springy Prop (안테나 · 탄성 소품)": OverlapSettings(
        solver_mode=SolverMode.SPRING.value,
        amplitude=1.35,
        softness=0.38,
        stiffness=32.0,
        damping=1.6,
        inertia=0.82,
        twist_scale=0.5,
        stretch=0.2,
        cone_limit_deg=95.0,
        ramp_points=[[0.0, 0.12], [0.5, 0.58], [1.0, 1.0]],
    ).to_dict(),
    "Belly / Fat Jiggle (근육 · 지방 지글)": OverlapSettings(
        solver_mode=SolverMode.SPRING.value,
        amplitude=0.75,
        softness=0.3,
        stiffness=42.0,
        damping=3.8,
        inertia=0.7,
        overlap_rotation=True,
        overlap_translation=True,
        skip_root=False,
        stretch=0.25,
        cone_limit_deg=35.0,
        ramp_points=[[0.0, 1.0], [1.0, 1.0]],
    ).to_dict(),
    "Surface Muscle / Cheek Jiggle (표면 근육 · 볼 지글)": OverlapSettings(
        solver_mode=SolverMode.SPRING.value,
        amplitude=0.85,
        softness=0.35,
        stiffness=52.0,
        damping=4.2,
        inertia=0.65,
        overlap_rotation=False,
        overlap_translation=True,
        skip_root=False,
        gravity=1.5,
        stretch=0.0,
        ramp_points=[[0.0, 1.0], [1.0, 1.0]],
    ).to_dict(),
    "Cloth Hem / Sleeve Flutter (옷자락 · 소매 흔들림)": OverlapSettings(
        solver_mode=SolverMode.SPRING.value,
        amplitude=1.0,
        softness=0.55,
        stiffness=22.0,
        damping=2.8,
        inertia=0.55,
        overlap_rotation=True,
        overlap_translation=True,
        skip_root=False,
        gravity=3.0,
        wind_strength=2.0,
        wind_frequency=1.8,
        ramp_points=[[0.0, 0.5], [1.0, 1.0]],
    ).to_dict(),
    "Cartoon Snappy (카툰 고속 액션)": OverlapSettings(
        solver_mode=SolverMode.KINETIC.value,
        amplitude=1.3,
        softness=0.4,
        stiffness=26.0,
        damping=4.0,
        inertia=0.6,
        stretch=0.3,
        teleport_guard=120.0,
        cone_limit_deg=90.0,
        ramp_points=[[0.0, 0.18], [0.45, 0.55], [1.0, 1.0]],
    ).to_dict(),
    "Game Run Cycle Loop (게임 런 사이클)": OverlapSettings(
        solver_mode=SolverMode.KINETIC.value,
        amplitude=1.0,
        softness=0.46,
        stiffness=20.0,
        damping=4.2,
        inertia=0.42,
        loop_enabled=True,
        loop_preroll_passes=3,
        loop_blend_frames=4,
        wind_strength=0.8,
        wind_frequency=1.0,
        ramp_points=[[0.0, 0.12], [0.4, 0.42], [0.75, 0.82], [1.0, 1.0]],
    ).to_dict(),
}


# What a preset changes in the window. Bake target, colliders, wind arrow, floor, axes ... stay as they are.
PRESET_FIELDS = (
    "solver_mode", "amplitude", "softness", "stiffness", "damping", "inertia", "twist_scale", "stretch",
    "cone_limit_deg", "teleport_guard", "overlap_rotation", "overlap_translation", "ramp_points",
    "gravity", "wind_strength", "wind_frequency", "wind_turbulence",
)

_PRESET_NAMES_CJK = {
    "Hair — Long Silky": ("長いストレートヘア", "柔顺长直发"),
    "Hair — Short Snappy": ("短く弾むヘア", "利落短发"),
    "Tail — Heavy Feline": ("重い尻尾", "厚重的尾巴"),
    "Tail — Light Fluffy": ("軽くて弾む尻尾", "轻盈有弹性的尾巴"),
    "Cape / Cloak": ("マント · 布", "披风 · 布料"),
    "Ears — Floppy": ("垂れ耳", "垂耳"),
    "Antenna / Springy Prop": ("アンテナ · 弾む小物", "天线 · 弹性道具"),
    "Belly / Fat Jiggle": ("筋肉 · 脂肪の揺れ", "肌肉 · 脂肪抖动"),
    "Surface Muscle / Cheek Jiggle": ("表面の筋肉 · 頬の揺れ", "表层肌肉 · 脸颊抖动"),
    "Cloth Hem / Sleeve Flutter": ("すそ · 袖の揺れ", "衣摆 · 袖子飘动"),
    "Cartoon Snappy": ("カートゥーン高速アクション", "卡通快速动作"),
    "Game Run Cycle Loop": ("ゲームの走りループ", "游戏跑步循环"),
}


def preset_label(name: str, lang: str) -> str:
    """A built-in preset in the language of the window. User presets keep their name."""
    match = re.match(r"^(.*?) \((.*)\)$", name) if name in BUILTIN_PRESETS else None
    if not match:
        return name
    en, ko = match.groups()
    ja, zh = _PRESET_NAMES_CJK.get(en, (en, en))
    return {"ko": ko, "ja": ja, "zh": zh}.get(lang, en)


class PresetManager:
    """Manages built-in production presets and persistent JSON user presets."""

    def __init__(self, storage_path: Optional[str] = None) -> None:
        if storage_path is None:
            home = os.path.expanduser("~")
            storage_dir = os.path.join(home, ".apex_overlap")
            storage_path = os.path.join(storage_dir, "user_presets.json")
        self.storage_path = storage_path
        self._user_presets: Dict[str, Dict] = {}
        self.reload()

    def reload(self) -> None:
        self._user_presets = {}
        if os.path.isfile(self.storage_path):
            try:
                with open(self.storage_path, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, dict):
                    self._user_presets = data
            except (OSError, ValueError):
                self._user_presets = {}

    def _save_disk(self) -> None:
        os.makedirs(os.path.dirname(self.storage_path), exist_ok=True)
        with open(self.storage_path, "w", encoding="utf-8") as fh:
            json.dump(self._user_presets, fh, indent=2, ensure_ascii=False)

    def list_builtin(self) -> List[str]:
        return list(BUILTIN_PRESETS.keys())

    def list_user(self) -> List[str]:
        return sorted(self._user_presets.keys())

    def list_all(self) -> List[str]:
        return self.list_builtin() + [
            name for name in self.list_user() if name not in BUILTIN_PRESETS
        ]

    def is_builtin(self, name: str) -> bool:
        return name in BUILTIN_PRESETS

    def get(self, name: str) -> Optional[OverlapSettings]:
        if name in self._user_presets:
            return OverlapSettings.from_dict(self._user_presets[name])
        if name in BUILTIN_PRESETS:
            return OverlapSettings.from_dict(BUILTIN_PRESETS[name])
        return None

    def save_user_preset(self, name: str, settings: OverlapSettings) -> None:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Preset name cannot be empty.")
        self._user_presets[clean_name] = settings.to_dict()
        self._save_disk()

    def delete_user_preset(self, name: str) -> bool:
        if name in self._user_presets:
            del self._user_presets[name]
            self._save_disk()
            return True
        return False

    def export_json(self, filepath: str, include_builtin: bool = False) -> int:
        payload: Dict[str, Dict] = {}
        if include_builtin:
            payload.update(BUILTIN_PRESETS)
        payload.update(self._user_presets)
        with open(filepath, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        return len(payload)

    def import_json(self, filepath: str) -> int:
        with open(filepath, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("Invalid preset JSON format: expected an object.")
        imported = 0
        for name, cfg in data.items():
            if isinstance(cfg, dict):
                validated = OverlapSettings.from_dict(cfg)
                self._user_presets[str(name)] = validated.to_dict()
                imported += 1
        self._save_disk()
        return imported
