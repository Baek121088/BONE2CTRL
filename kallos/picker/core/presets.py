"""Extensible Preset Registry for Arugs with Body/Hands/Foot tabs and Per-Limb IK/FK switching."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from kallos.picker.core import layout
from kallos.picker.core.models import (
    BackgroundLayer,
    PickerButtonData,
    PickerDocument,
    PresetDefinition,
    PresetPageData,
    PresetSlotDefinition,
    SectionDefinition,
)

# Maya-inspired anatomical color palette
COLOR_CENTER = "#E5B94E"     # Warm gold for spine / head / COG
COLOR_COG = "#EFA13C"        # Orange gold: the control that carries the whole body
COLOR_ROOT = "#8BC34A"       # Green for root / global control
COLOR_LEFT = "#4E9AE5"       # Character Left (viewer right) - Blue
COLOR_RIGHT = "#45B05A"      # Character Right (viewer left) - Green, as in 3ds Max
COLOR_LEFT_PV = "#56C7D9"    # Left Pole Vector - Cyan
COLOR_RIGHT_PV = "#A3D65C"   # Right Pole Vector - Lime
COLOR_SWITCH = "#A57CE5"     # IK/FK Switch - Purple
COLOR_LEFT_FINGER = "#5CA4EC"
COLOR_RIGHT_FINGER = "#5BC470"
COLOR_LEFT_PALM = "#3B82CC"
COLOR_RIGHT_PALM = "#2F9145"

# Standard limb groups supporting independent IK/FK display switching
LIMB_GROUPS: List[Tuple[str, str]] = [
    ("arm_r", "R Arm"),
    ("arm_l", "L Arm"),
    ("leg_r", "R Leg"),
    ("leg_l", "L Leg"),
]

# 1) Body section: aspect 0.80 -> centered A-pose silhouette fills the viewport cleanly
BODY_SECTION_ASPECT = 0.80
_BODY_H = 0.970
_BODY_W = round((_BODY_H * (682.0 / 1024.0)) / BODY_SECTION_ASPECT, 4)  # ~0.8075
_BODY_CX = 0.500
_BODY_CY = 0.500

# 2) Hands section: aspect 1.38 -> spacious side-by-side Right & Left hands
HANDS_SECTION_ASPECT = 1.38
_HAND_H = 0.860
_HAND_W = round((_HAND_H * (682.0 / 1024.0)) / HANDS_SECTION_ASPECT, 4)  # ~0.4151
_HAND_R_CX = 0.255  # Screen left -> Character Right Hand (flip_x=True, thumb points inward)
_HAND_L_CX = 0.745  # Screen right -> Character Left Hand (flip_x=False, thumb points inward)
_HAND_CY = 0.485

# 3) Foot section: like the hands, but taller. Both feet seen from above with the big toes inward
FEET_SECTION_ASPECT = 1.02
_FOOT_PX = (500.0, 1050.0)  # foot_silhouette.png, as drawn for the character's left foot
_FOOT_AT = (92.0, -26.0)  # its upper left corner: the places below were measured on the uncut picture
_FOOT_H = 0.870
_FOOT_W = round((_FOOT_H * (_FOOT_PX[0] / _FOOT_PX[1])) / FEET_SECTION_ASPECT, 4)
_FOOT_R_CX, _FOOT_L_CX, _FOOT_CY = _HAND_R_CX, _HAND_L_CX, 0.480


def _body_xy(bx: float, by: float) -> Tuple[float, float]:
    """Convert body_apose.png local (0..1) coords to Body section normalized coords."""
    return (
        round(_BODY_CX + (bx - 0.5) * _BODY_W, 4),
        round(_BODY_CY + (by - 0.5) * _BODY_H, 4),
    )


def _hand_xy(hx: float, hy: float, side: str) -> Tuple[float, float]:
    """Convert hand_silhouette.png local (0..1) coords to Hands section normalized coords."""
    if side == "right":
        mx = 1.0 - hx
        cx = _HAND_R_CX
    else:
        mx = hx
        cx = _HAND_L_CX
    return (
        round(cx + (mx - 0.5) * _HAND_W, 4),
        round(_HAND_CY + (hy - 0.5) * _HAND_H, 4),
    )


def _foot_xy(px: float, py: float, side: str) -> Tuple[float, float]:
    """Convert pixels of foot_silhouette.png to Foot section normalized coords."""
    fx, fy = (px - _FOOT_AT[0]) / _FOOT_PX[0], (py - _FOOT_AT[1]) / _FOOT_PX[1]
    fx, cx = (1.0 - fx, _FOOT_R_CX) if side == "right" else (fx, _FOOT_L_CX)
    return (
        round(cx + (fx - 0.5) * _FOOT_W, 4),
        round(_FOOT_CY + (fy - 0.5) * _FOOT_H, 4),
    )


def _foot_size(w: float, h: float) -> Tuple[float, float]:
    """Convert a size in pixels of foot_silhouette.png to Foot section normalized units."""
    return round(w / _FOOT_PX[0] * _FOOT_W, 4), round(h / _FOOT_PX[1] * _FOOT_H, 4)


def _biped_sections() -> List[SectionDefinition]:
    return [
        SectionDefinition(section_id="body", label="Body", canvas_aspect=BODY_SECTION_ASPECT),
        SectionDefinition(section_id="hands", label="Hands", canvas_aspect=HANDS_SECTION_ASPECT),
        SectionDefinition(section_id=layout.FEET, label="Foot", canvas_aspect=FEET_SECTION_ASPECT),
    ]


def _biped_background_layers() -> List[BackgroundLayer]:
    return [
        BackgroundLayer(
            image="body_apose.png",
            x=_BODY_CX,
            y=_BODY_CY,
            width=_BODY_W,
            height=_BODY_H,
            flip_x=False,
            opacity=0.92,
            label="",
            section="body",
        ),
        BackgroundLayer(
            image="hand_silhouette.png",
            x=_HAND_R_CX,
            y=_HAND_CY,
            width=_HAND_W,
            height=_HAND_H,
            flip_x=True,
            opacity=0.90,
            label="RIGHT HAND",
            section="hands",
        ),
        BackgroundLayer(
            image="hand_silhouette.png",
            x=_HAND_L_CX,
            y=_HAND_CY,
            width=_HAND_W,
            height=_HAND_H,
            flip_x=False,
            opacity=0.90,
            label="LEFT HAND",
            section="hands",
        ),
        BackgroundLayer(
            image="foot_silhouette.png",
            x=_FOOT_R_CX,
            y=_FOOT_CY,
            width=_FOOT_W,
            height=_FOOT_H,
            flip_x=True,
            opacity=0.90,
            label="RIGHT FOOT",
            section=layout.FEET,
        ),
        BackgroundLayer(
            image="foot_silhouette.png",
            x=_FOOT_L_CX,
            y=_FOOT_CY,
            width=_FOOT_W,
            height=_FOOT_H,
            flip_x=False,
            opacity=0.90,
            label="LEFT FOOT",
            section=layout.FEET,
        ),
    ]


def _dual_hand_finger_slots() -> List[PresetSlotDefinition]:
    """Spacious 3-phalanx finger slots + palm master on the dedicated 'hands' tab."""
    finger_specs = [
        ("thumb", "T", [(0.265, 0.565, -36.0), (0.190, 0.472, -33.0), (0.125, 0.392, -28.0)]),
        ("index", "I", [(0.372, 0.345, -11.0), (0.345, 0.242, -10.0), (0.324, 0.142, -8.0)]),
        ("middle", "M", [(0.520, 0.315, 0.0), (0.518, 0.205, 0.0), (0.518, 0.095, 0.0)]),
        ("ring", "R", [(0.664, 0.345, 10.0), (0.684, 0.242, 10.0), (0.704, 0.142, 9.0)]),
        ("pinky", "P", [(0.790, 0.415, 22.0), (0.838, 0.330, 21.0), (0.878, 0.248, 19.0)]),
    ]

    slots: List[PresetSlotDefinition] = []
    for side in ("right", "left"):
        s_short = "r" if side == "right" else "l"
        s_cap = "R" if side == "right" else "L"
        s_word = "Right" if side == "right" else "Left"
        f_color = COLOR_RIGHT_FINGER if side == "right" else COLOR_LEFT_FINGER
        p_color = COLOR_RIGHT_PALM if side == "right" else COLOR_LEFT_PALM

        px, py = _hand_xy(0.530, 0.640, side)
        slots.append(
            PresetSlotDefinition(
                slot_id=f"palm_{s_short}",
                label=f"{s_cap} Palm",
                description=f"Character {s_word} hand palm / cup / all-fingers master controller",
                x=px,
                y=py,
                width=0.110,
                height=0.088,
                color=p_color,
                shape="palm_core",
                rotation=0.0,
                side=side,
                category="finger",
                section="hands",
                hints=[
                    f"{s_short}_palm",
                    f"palm_{s_short}",
                    f"{s_short}_fingers",
                    f"fingers_{s_short}",
                    f"{s_short}_cup",
                ],
            )
        )

        for finger_name, tag, joints in finger_specs:
            for j_idx, (hx, hy, rot) in enumerate(joints, start=1):
                fx, fy = _hand_xy(hx, hy, side)
                final_rot = -rot if side == "right" else rot
                w = 0.038 if j_idx < 3 else 0.035
                h = 0.062 if j_idx < 3 else 0.054
                slots.append(
                    PresetSlotDefinition(
                        slot_id=f"{finger_name}_{j_idx:02d}_{s_short}",
                        label=f"{tag}{j_idx}",
                        description=f"Character {s_word} {finger_name} finger joint {j_idx} controller",
                        x=fx,
                        y=fy,
                        width=w,
                        height=h,
                        color=f_color,
                        shape="finger_joint",
                        rotation=final_rot,
                        side=side,
                        category="finger",
                        section="hands",
                        hints=[
                            f"{s_short}_{finger_name}_0{j_idx}",
                            f"{finger_name}_0{j_idx}_{s_short}",
                            f"{s_short}_{finger_name}{j_idx}",
                            f"fk{finger_name}{j_idx}_{s_short}",
                        ],
                    )
                )
    return slots


def _shared_torso_head_slots() -> List[PresetSlotDefinition]:
    """Core spine, neck, head, clavicles, hip, COG, and root (visible in both IK and FK).

    How many neck and spine controls a character has differs a lot: layout.arrange() spreads the ones that are there."""
    hx, hy = _body_xy(0.500, 0.088)
    nx, ny = _body_xy(0.500, 0.162)
    crx, cry = _body_xy(0.398, 0.205)
    clx, cly = _body_xy(0.602, 0.205)
    chx, chy = _body_xy(0.500, 0.264)
    s2x, s2y = _body_xy(0.500, 0.322)
    s1x, s1y = _body_xy(0.500, 0.367)
    cgx, cgy = _body_xy(0.500, 0.413)
    hpx, hpy = _body_xy(0.500, 0.468)
    rtx, rty = _body_xy(0.500, 0.968)

    return [
        PresetSlotDefinition(
            slot_id="head",
            label="Head",
            description="Main head controller",
            x=hx, y=hy, width=0.088, height=0.078,
            color=COLOR_CENTER, shape="head_oval", rotation=0.0,
            side="center", category="core", section="body",
            hints=["head", "head_ctrl", "ctrl_head"],
        ),
        PresetSlotDefinition(
            slot_id="neck",
            label="Neck",
            description="Main neck controller",
            x=nx, y=ny, width=0.074, height=0.032,
            color=COLOR_CENTER, shape="neck_collar", rotation=0.0,
            side="center", category="core", section="body",
            hints=["neck", "neck_ctrl", "neck_01"],
        ),
        PresetSlotDefinition(
            slot_id="neck_02",
            label="Neck 2",
            description="Upper neck controller of a character with two",
            x=nx, y=ny, width=0.068, height=0.026,
            color=COLOR_CENTER, shape="neck_collar", rotation=0.0,
            side="center", category="core", section="body",
            hints=["neck_02", "neck2", "neck_mid", "neck_up"], optional=True,
        ),
        PresetSlotDefinition(
            slot_id="clavicle_r",
            label="R Clav",
            description="Character Right clavicle / shoulder girdle controller",
            x=crx, y=cry, width=0.100, height=0.028,
            color=COLOR_RIGHT, shape="clavicle_r", rotation=0.0,
            side="right", category="core", section="body",
            hints=["clavicle_r", "r_clavicle", "clav_r", "r_clav", "shoulder_r"],
        ),
        PresetSlotDefinition(
            slot_id="clavicle_l",
            label="L Clav",
            description="Character Left clavicle / shoulder girdle controller",
            x=clx, y=cly, width=0.100, height=0.028,
            color=COLOR_LEFT, shape="clavicle_l", rotation=0.0,
            side="left", category="core", section="body",
            hints=["clavicle_l", "l_clavicle", "clav_l", "l_clav", "shoulder_l"],
        ),
        PresetSlotDefinition(
            slot_id="chest",
            label="Chest",
            description="Upper torso / chest controller",
            x=chx, y=chy, width=0.128, height=0.056,
            color=COLOR_CENTER, shape="chest_shield", rotation=0.0,
            side="center", category="core", section="body",
            hints=["chest", "upper_chest", "spine3", "spine_03", "torso_upper"],
        ),
        PresetSlotDefinition(
            slot_id="spine_top",
            label="Spine 4",
            description="Upper spine controller of a character with many",
            x=s2x, y=s2y, width=0.116, height=0.026,
            color=COLOR_CENTER, shape="spine_band", rotation=0.0,
            side="center", category="core", section="body",
            hints=["spine4", "spine_04", "spine_d"], optional=True,
        ),
        PresetSlotDefinition(
            slot_id="spine_up",
            label="Spine 3",
            description="Upper spine controller of a character with three or more",
            x=s2x, y=s2y, width=0.114, height=0.026,
            color=COLOR_CENTER, shape="spine_band", rotation=0.0,
            side="center", category="core", section="body",
            hints=["spine3", "spine_03", "spine_up", "spine_c"], optional=True,
        ),
        PresetSlotDefinition(
            slot_id="spine_mid",
            label="Spine 2",
            description="Mid spine / torso controller",
            x=s2x, y=s2y, width=0.112, height=0.032,
            color=COLOR_CENTER, shape="spine_band", rotation=0.0,
            side="center", category="core", section="body",
            hints=["spine2", "spine_02", "spine_mid", "mid_spine", "spine_b"],
        ),
        PresetSlotDefinition(
            slot_id="spine_low",
            label="Spine 1",
            description="Lower spine / waist controller",
            x=s1x, y=s1y, width=0.106, height=0.032,
            color=COLOR_CENTER, shape="spine_band", rotation=0.0,
            side="center", category="core", section="body",
            hints=["spine1", "spine_01", "spine_low", "waist", "spine_a"],
        ),
        PresetSlotDefinition(
            slot_id="cog",
            label="COG",
            description="Center of gravity: moves the whole body",
            x=cgx, y=cgy, width=0.176, height=0.032,
            color=COLOR_COG, shape="cog_belt", rotation=0.0,
            side="center", category="core", section="body",
            hints=["cog", "body_ctrl", "root_x", "torso_root"],
        ),
        PresetSlotDefinition(
            slot_id="hip",
            label="Hip",
            description="Hip / pelvis controller: turns the hips, the upper body stays",
            x=hpx, y=hpy, width=0.144, height=0.048,
            color=COLOR_CENTER, shape="pelvis_basin", rotation=0.0,
            side="center", category="core", section="body",
            hints=["hip", "hips", "pelvis", "hip_swinger"],
        ),
        PresetSlotDefinition(
            slot_id="root",
            label="ROOT",
            description="Character global / master root controller",
            x=rtx, y=rty, width=0.300, height=0.036,
            color=COLOR_ROOT, shape="root_platform", rotation=0.0,
            side="center", category="core", section="body",
            hints=["root", "main", "master", "global", "world", "placement"],
        ),
    ]


def _limb_switch_slots() -> List[PresetSlotDefinition]:
    """Per-limb IK/FK switch badges always visible regardless of limb IK/FK mode."""
    arm_sw_rx, arm_sw_ry = _body_xy(0.225, 0.210)
    arm_sw_lx, arm_sw_ly = _body_xy(0.775, 0.210)
    leg_sw_rx, leg_sw_ry = _body_xy(0.255, 0.568)
    leg_sw_lx, leg_sw_ly = _body_xy(0.745, 0.568)

    return [
        PresetSlotDefinition(
            slot_id="arm_switch_r",
            label="R SW",
            description="Right arm IK/FK switch (Alt+Click or Right-Click to toggle R Arm IK/FK display)",
            x=arm_sw_rx, y=arm_sw_ry, width=0.080, height=0.025,
            color=COLOR_SWITCH, shape="switch_badge", rotation=0.0,
            side="right", category="switch", section="body",
            limb_group="arm_r", limb_mode="both",
            hints=["fkik_arm_r", "r_arm_switch", "arm_settings_r", "r_arm_ikfk"],
        ),
        PresetSlotDefinition(
            slot_id="arm_switch_l",
            label="L SW",
            description="Left arm IK/FK switch (Alt+Click or Right-Click to toggle L Arm IK/FK display)",
            x=arm_sw_lx, y=arm_sw_ly, width=0.080, height=0.025,
            color=COLOR_SWITCH, shape="switch_badge", rotation=0.0,
            side="left", category="switch", section="body",
            limb_group="arm_l", limb_mode="both",
            hints=["fkik_arm_l", "l_arm_switch", "arm_settings_l", "l_arm_ikfk"],
        ),
        PresetSlotDefinition(
            slot_id="leg_switch_r",
            label="R SW",
            description="Right leg IK/FK switch (Alt+Click or Right-Click to toggle R Leg IK/FK display)",
            x=leg_sw_rx, y=leg_sw_ry, width=0.080, height=0.025,
            color=COLOR_SWITCH, shape="switch_badge", rotation=0.0,
            side="right", category="switch", section="body",
            limb_group="leg_r", limb_mode="both",
            hints=["fkik_leg_r", "r_leg_switch", "leg_settings_r", "r_leg_ikfk"],
        ),
        PresetSlotDefinition(
            slot_id="leg_switch_l",
            label="L SW",
            description="Left leg IK/FK switch (Alt+Click or Right-Click to toggle L Leg IK/FK display)",
            x=leg_sw_lx, y=leg_sw_ly, width=0.080, height=0.025,
            color=COLOR_SWITCH, shape="switch_badge", rotation=0.0,
            side="left", category="switch", section="body",
            limb_group="leg_l", limb_mode="both",
            hints=["fkik_leg_l", "l_leg_switch", "leg_settings_l", "l_leg_ikfk"],
        ),
    ]


def _limb_ik_slots() -> List[PresetSlotDefinition]:
    """IK limb slots tagged with their limb_group and limb_mode='ik'."""
    arm_ik_rx, arm_ik_ry = _body_xy(0.138, 0.428)
    arm_pv_rx, arm_pv_ry = _body_xy(0.135, 0.295)
    arm_ik_lx, arm_ik_ly = _body_xy(0.862, 0.428)
    arm_pv_lx, arm_pv_ly = _body_xy(0.865, 0.295)

    leg_pv_rx, leg_pv_ry = _body_xy(0.235, 0.715)
    leg_ik_rx, leg_ik_ry = _body_xy(0.362, 0.876)
    toe_ik_rx, toe_ik_ry = _body_xy(0.346, 0.928)
    leg_pv_lx, leg_pv_ly = _body_xy(0.765, 0.715)
    leg_ik_lx, leg_ik_ly = _body_xy(0.638, 0.876)
    toe_ik_lx, toe_ik_ly = _body_xy(0.654, 0.928)

    return [
        PresetSlotDefinition(
            slot_id="arm_ik_r",
            label="R Hand",
            description="Character Right arm IK wrist/hand controller",
            x=arm_ik_rx, y=arm_ik_ry, width=0.092, height=0.056,
            color=COLOR_RIGHT, shape="hand_ik_r", rotation=42.0,
            side="right", category="ik", section="body",
            limb_group="arm_r", limb_mode="ik",
            hints=["ik_hand_r", "r_hand_ik", "ik_arm_r", "r_arm_ik", "ikwrist_r"],
        ),
        PresetSlotDefinition(
            slot_id="arm_pv_r",
            label="R PV",
            description="Character Right arm IK pole vector (elbow aim) controller",
            x=arm_pv_rx, y=arm_pv_ry, width=0.086, height=0.038,
            color=COLOR_RIGHT_PV, shape="pole_target_r", rotation=28.0,
            side="right", category="pole_vector", section="body",
            limb_group="arm_r", limb_mode="ik",
            hints=["pv_arm_r", "r_arm_pv", "elbow_pv_r", "r_elbow_pv", "polearm_r"],
        ),
        PresetSlotDefinition(
            slot_id="arm_ik_l",
            label="L Hand",
            description="Character Left arm IK wrist/hand controller",
            x=arm_ik_lx, y=arm_ik_ly, width=0.092, height=0.056,
            color=COLOR_LEFT, shape="hand_ik_l", rotation=-42.0,
            side="left", category="ik", section="body",
            limb_group="arm_l", limb_mode="ik",
            hints=["ik_hand_l", "l_hand_ik", "ik_arm_l", "l_arm_ik", "ikwrist_l"],
        ),
        PresetSlotDefinition(
            slot_id="arm_pv_l",
            label="L PV",
            description="Character Left arm IK pole vector (elbow aim) controller",
            x=arm_pv_lx, y=arm_pv_ly, width=0.086, height=0.038,
            color=COLOR_LEFT_PV, shape="pole_target_l", rotation=-28.0,
            side="left", category="pole_vector", section="body",
            limb_group="arm_l", limb_mode="ik",
            hints=["pv_arm_l", "l_arm_pv", "elbow_pv_l", "l_elbow_pv", "polearm_l"],
        ),
        PresetSlotDefinition(
            slot_id="leg_pv_r",
            label="R PV",
            description="Character Right leg IK pole vector (knee aim) controller",
            x=leg_pv_rx, y=leg_pv_ry, width=0.086, height=0.038,
            color=COLOR_RIGHT_PV, shape="pole_target_r", rotation=0.0,
            side="right", category="pole_vector", section="body",
            limb_group="leg_r", limb_mode="ik",
            hints=["pv_leg_r", "r_leg_pv", "knee_pv_r", "r_knee_pv", "poleleg_r"],
        ),
        PresetSlotDefinition(
            slot_id="leg_ik_r",
            label="R Foot",
            description="Character Right leg IK foot/ankle controller",
            x=leg_ik_rx, y=leg_ik_ry, width=0.100, height=0.052,
            color=COLOR_RIGHT, shape="foot_ik_r", rotation=0.0,
            side="right", category="ik", section="body",
            limb_group="leg_r", limb_mode="ik",
            hints=["ik_foot_r", "r_foot_ik", "ik_leg_r", "r_leg_ik", "foot_r"],
        ),
        PresetSlotDefinition(
            slot_id="toe_ik_r",
            label="R Toe",
            description="Character Right toe wiggle controller",
            x=toe_ik_rx, y=toe_ik_ry, width=0.086, height=0.024,
            color=COLOR_RIGHT, shape="toe_wedge_r", rotation=0.0,
            side="right", category="ik", section="body",
            limb_group="leg_r", limb_mode="ik",
            hints=["toe_r", "r_toe", "toewiggle_r", "r_toewiggle", "r_toetap"],
        ),
        PresetSlotDefinition(
            slot_id="leg_pv_l",
            label="L PV",
            description="Character Left leg IK pole vector (knee aim) controller",
            x=leg_pv_lx, y=leg_pv_ly, width=0.086, height=0.038,
            color=COLOR_LEFT_PV, shape="pole_target_l", rotation=0.0,
            side="left", category="pole_vector", section="body",
            limb_group="leg_l", limb_mode="ik",
            hints=["pv_leg_l", "l_leg_pv", "knee_pv_l", "l_knee_pv", "poleleg_l"],
        ),
        PresetSlotDefinition(
            slot_id="leg_ik_l",
            label="L Foot",
            description="Character Left leg IK foot/ankle controller",
            x=leg_ik_lx, y=leg_ik_ly, width=0.100, height=0.052,
            color=COLOR_LEFT, shape="foot_ik_l", rotation=0.0,
            side="left", category="ik", section="body",
            limb_group="leg_l", limb_mode="ik",
            hints=["ik_foot_l", "l_foot_ik", "ik_leg_l", "l_leg_ik", "foot_l"],
        ),
        PresetSlotDefinition(
            slot_id="toe_ik_l",
            label="L Toe",
            description="Character Left toe wiggle controller",
            x=toe_ik_lx, y=toe_ik_ly, width=0.086, height=0.024,
            color=COLOR_LEFT, shape="toe_wedge_l", rotation=0.0,
            side="left", category="ik", section="body",
            limb_group="leg_l", limb_mode="ik",
            hints=["toe_l", "l_toe", "toewiggle_l", "l_toewiggle", "l_toetap"],
        ),
    ]


def _foot_pivot_slots() -> List[PresetSlotDefinition]:
    """Heel, ball, toe tip and side tilt of the foot, each at its place on the foot picture.

    They are there in the IK and in the FK view of the leg: the page would be empty otherwise."""
    # slot, label, words, center and size in pixels of foot_silhouette.png, rotation, shape, hints
    specs = [
        ("toe_tip", "Tip", "toe tip pivot", (352, 116), (424, 232), 0.0, "toe_arc",
         ["toetip_{s}", "{s}_toetip", "rolltoesend_{s}", "{s}_toeend"]),
        ("ball", "Ball", "ball of the foot roll", (343, 432), (322, 66), 7.0, "ball_pad",
         ["ball_{s}", "{s}_ball", "rolltoes_{s}", "{s}_ballroll"]),
        ("bank_in", "In", "inner foot edge tilt", (216, 612), (56, 200), -4.5, "foot_edge",
         ["bankin_{s}", "{s}_bankin", "{s}_tiltin"]),
        ("bank_out", "Out", "outer foot edge tilt", (465, 612), (56, 200), 11.0, "foot_edge",
         ["bankout_{s}", "{s}_bankout", "{s}_tiltout"]),
        ("heel", "Heel", "heel pivot", (327, 862), (196, 116), 0.0, "heel_cup",
         ["heel_{s}", "{s}_heel", "rollheel_{s}", "{s}_heelroll"]),
    ]
    slots: List[PresetSlotDefinition] = []
    for side, s_short, word, color in (("right", "r", "Right", COLOR_RIGHT_PV), ("left", "l", "Left", COLOR_LEFT_PV)):
        for base, label, words, at, size, turn, shape, hints in specs:
            x, y = _foot_xy(at[0], at[1], side)
            w, h = _foot_size(*size)
            if shape == "toe_arc":  # the big toe is on the inner side
                shape = "toe_arc_l" if side == "left" else "toe_arc_r"
            if shape == "foot_edge":  # bulges to the outside of the picture
                shape = "foot_edge_l" if (base == "bank_in") == (side == "left") else "foot_edge_r"
            slots.append(
                PresetSlotDefinition(
                    slot_id=f"{base}_{s_short}",
                    label=label,
                    description=f"Character {word} {words} controller",
                    x=x, y=y, width=w, height=h,
                    color=color, shape=shape, rotation=-turn if side == "right" else turn,
                    side=side, category="ik", section=layout.FEET,
                    hints=[h_.format(s=s_short) for h_ in hints],
                )
            )
    return slots


def _single_toe_slots() -> List[PresetSlotDefinition]:
    """Three joints for each toe. Few characters have them, so they only show when a controller was found."""
    slots: List[PresetSlotDefinition] = []
    for side in ("right", "left"):
        s_short, word = ("r", "Right") if side == "right" else ("l", "Left")
        for toe in layout.TOES:
            for no in (1, 2, 3):
                slot = PresetSlotDefinition(
                    slot_id=f"toe_{toe}_{no:02d}_{s_short}",
                    label="",
                    description=f"Character {word} {layout.TOE_WORD[toe]} toe joint {no} controller",
                    x=0.5, y=0.5,
                    color=COLOR_RIGHT_FINGER if side == "right" else COLOR_LEFT_FINGER,
                    shape="finger_joint",
                    side=side, category="finger", section=layout.FEET,
                    hints=[f"{s_short}_{toe}toe{no}", f"{toe}toe{no}_{s_short}"], optional=True,
                )
                layout.place_toe(slot, no, 3)
                slots.append(slot)
    return slots


def _limb_fk_slots() -> List[PresetSlotDefinition]:
    """FK limb slots tagged with their limb_group and limb_mode='fk'."""
    sh_rx, sh_ry = _body_xy(0.312, 0.278)
    el_rx, el_ry = _body_xy(0.228, 0.354)
    wr_rx, wr_ry = _body_xy(0.145, 0.425)

    sh_lx, sh_ly = _body_xy(0.688, 0.278)
    el_lx, el_ly = _body_xy(0.772, 0.354)
    wr_lx, wr_ly = _body_xy(0.855, 0.425)

    th_rx, th_ry = _body_xy(0.415, 0.585)
    kn_rx, kn_ry = _body_xy(0.382, 0.745)
    an_rx, an_ry = _body_xy(0.362, 0.876)
    to_rx, to_ry = _body_xy(0.346, 0.928)

    th_lx, th_ly = _body_xy(0.585, 0.585)
    kn_lx, kn_ly = _body_xy(0.618, 0.745)
    an_lx, an_ly = _body_xy(0.638, 0.876)
    to_lx, to_ly = _body_xy(0.654, 0.928)

    return [
        PresetSlotDefinition(
            slot_id="shoulder_fk_r",
            label="R Arm",
            description="Character Right upper arm / shoulder FK controller",
            x=sh_rx, y=sh_ry, width=0.064, height=0.095,
            color=COLOR_RIGHT, shape="limb_capsule", rotation=40.0,
            side="right", category="fk", section="body",
            limb_group="arm_r", limb_mode="fk",
            hints=["fk_shoulder_r", "r_shoulder_fk", "upperarm_r", "r_arm_fk_01", "fkshoulder_r"],
        ),
        PresetSlotDefinition(
            slot_id="elbow_fk_r",
            label="R Elb",
            description="Character Right forearm / elbow FK controller",
            x=el_rx, y=el_ry, width=0.058, height=0.090,
            color=COLOR_RIGHT, shape="limb_capsule", rotation=42.0,
            side="right", category="fk", section="body",
            limb_group="arm_r", limb_mode="fk",
            hints=["fk_elbow_r", "r_elbow_fk", "forearm_r", "lowerarm_r", "fkelbow_r"],
        ),
        PresetSlotDefinition(
            slot_id="wrist_fk_r",
            label="R Wrs",
            description="Character Right wrist / hand FK controller",
            x=wr_rx, y=wr_ry, width=0.092, height=0.042,
            color=COLOR_RIGHT, shape="hand_mitten", rotation=42.0,
            side="right", category="fk", section="body",
            limb_group="arm_r", limb_mode="fk",
            hints=["fk_wrist_r", "r_wrist_fk", "hand_fk_r", "r_hand_fk", "fkwrist_r"],
        ),
        PresetSlotDefinition(
            slot_id="shoulder_fk_l",
            label="L Arm",
            description="Character Left upper arm / shoulder FK controller",
            x=sh_lx, y=sh_ly, width=0.064, height=0.095,
            color=COLOR_LEFT, shape="limb_capsule", rotation=-40.0,
            side="left", category="fk", section="body",
            limb_group="arm_l", limb_mode="fk",
            hints=["fk_shoulder_l", "l_shoulder_fk", "upperarm_l", "l_arm_fk_01", "fkshoulder_l"],
        ),
        PresetSlotDefinition(
            slot_id="elbow_fk_l",
            label="L Elb",
            description="Character Left forearm / elbow FK controller",
            x=el_lx, y=el_ly, width=0.058, height=0.090,
            color=COLOR_LEFT, shape="limb_capsule", rotation=-42.0,
            side="left", category="fk", section="body",
            limb_group="arm_l", limb_mode="fk",
            hints=["fk_elbow_l", "l_elbow_fk", "forearm_l", "lowerarm_l", "fkelbow_l"],
        ),
        PresetSlotDefinition(
            slot_id="wrist_fk_l",
            label="L Wrs",
            description="Character Left wrist / hand FK controller",
            x=wr_lx, y=wr_ly, width=0.092, height=0.042,
            color=COLOR_LEFT, shape="hand_mitten", rotation=-42.0,
            side="left", category="fk", section="body",
            limb_group="arm_l", limb_mode="fk",
            hints=["fk_wrist_l", "l_wrist_fk", "hand_fk_l", "l_hand_fk", "fkwrist_l"],
        ),
        PresetSlotDefinition(
            slot_id="thigh_fk_r",
            label="R Thigh",
            description="Character Right hip / thigh FK controller",
            x=th_rx, y=th_ry, width=0.082, height=0.132,
            color=COLOR_RIGHT, shape="limb_capsule", rotation=5.0,
            side="right", category="fk", section="body",
            limb_group="leg_r", limb_mode="fk",
            hints=["fk_hip_r", "r_thigh_fk", "upperleg_r", "r_leg_fk_01", "fkhip_r"],
        ),
        PresetSlotDefinition(
            slot_id="knee_fk_r",
            label="R Shin",
            description="Character Right knee / shin FK controller",
            x=kn_rx, y=kn_ry, width=0.070, height=0.132,
            color=COLOR_RIGHT, shape="limb_capsule", rotation=4.0,
            side="right", category="fk", section="body",
            limb_group="leg_r", limb_mode="fk",
            hints=["fk_knee_r", "r_knee_fk", "lowerleg_r", "shin_r", "fkknee_r"],
        ),
        PresetSlotDefinition(
            slot_id="ankle_fk_r",
            label="R Foot",
            description="Character Right ankle / foot FK controller",
            x=an_rx, y=an_ry, width=0.098, height=0.048,
            color=COLOR_RIGHT, shape="foot_ik_r", rotation=0.0,
            side="right", category="fk", section="body",
            limb_group="leg_r", limb_mode="fk",
            hints=["fk_ankle_r", "r_ankle_fk", "foot_fk_r", "r_foot_fk", "fkankle_r"],
        ),
        PresetSlotDefinition(
            slot_id="toe_fk_r",
            label="R Toe",
            description="Character Right toe FK controller",
            x=to_rx, y=to_ry, width=0.086, height=0.024,
            color=COLOR_RIGHT, shape="toe_wedge_r", rotation=0.0,
            side="right", category="fk", section="body",
            limb_group="leg_r", limb_mode="fk",
            hints=["fk_toe_r", "r_toe_fk", "toes_fk_r", "fktoes_r"],
        ),
        PresetSlotDefinition(
            slot_id="thigh_fk_l",
            label="L Thigh",
            description="Character Left hip / thigh FK controller",
            x=th_lx, y=th_ly, width=0.082, height=0.132,
            color=COLOR_LEFT, shape="limb_capsule", rotation=-5.0,
            side="left", category="fk", section="body",
            limb_group="leg_l", limb_mode="fk",
            hints=["fk_hip_l", "l_thigh_fk", "upperleg_l", "l_leg_fk_01", "fkhip_l"],
        ),
        PresetSlotDefinition(
            slot_id="knee_fk_l",
            label="L Shin",
            description="Character Left knee / shin FK controller",
            x=kn_lx, y=kn_ly, width=0.070, height=0.132,
            color=COLOR_LEFT, shape="limb_capsule", rotation=-4.0,
            side="left", category="fk", section="body",
            limb_group="leg_l", limb_mode="fk",
            hints=["fk_knee_l", "l_knee_fk", "lowerleg_l", "shin_l", "fkknee_l"],
        ),
        PresetSlotDefinition(
            slot_id="ankle_fk_l",
            label="L Foot",
            description="Character Left ankle / foot FK controller",
            x=an_lx, y=an_ly, width=0.098, height=0.048,
            color=COLOR_LEFT, shape="foot_ik_l", rotation=0.0,
            side="left", category="fk", section="body",
            limb_group="leg_l", limb_mode="fk",
            hints=["fk_ankle_l", "l_ankle_fk", "foot_fk_l", "l_foot_fk", "fkankle_l"],
        ),
        PresetSlotDefinition(
            slot_id="toe_fk_l",
            label="L Toe",
            description="Character Left toe FK controller",
            x=to_lx, y=to_ly, width=0.086, height=0.024,
            color=COLOR_LEFT, shape="toe_wedge_l", rotation=0.0,
            side="left", category="fk", section="body",
            limb_group="leg_l", limb_mode="fk",
            hints=["fk_toe_l", "l_toe_fk", "toes_fk_l", "fktoes_l"],
        ),
    ]


def _all_hybrid_biped_slots() -> List[PresetSlotDefinition]:
    return (
        _shared_torso_head_slots()
        + _limb_switch_slots()
        + _limb_ik_slots()
        + _limb_fk_slots()
        + _dual_hand_finger_slots()
        + _foot_pivot_slots()
        + _single_toe_slots()
    )


def build_ik_biped_preset() -> PresetDefinition:
    """Built-in IK Biped preset (defaults all 4 limbs to IK, each switchable to FK independently)."""
    return PresetDefinition(
        preset_id="ik_biped",
        name="IK Biped",
        description="Humanoid IK preset (all limbs start IK; toggle any arm/leg to FK independently).",
        background_image="body_apose.png",
        canvas_aspect=BODY_SECTION_ASPECT,
        sections=_biped_sections(),
        background_layers=_biped_background_layers(),
        default_limb_modes={"arm_r": "ik", "arm_l": "ik", "leg_r": "ik", "leg_l": "ik"},
        slots=_all_hybrid_biped_slots(),
        builtin=True,
    )


def build_fk_biped_preset() -> PresetDefinition:
    """Built-in FK Biped preset (defaults all 4 limbs to FK, each switchable to IK independently)."""
    return PresetDefinition(
        preset_id="fk_biped",
        name="FK Biped",
        description="Humanoid FK preset (all limbs start FK; toggle any arm/leg to IK independently).",
        background_image="body_apose.png",
        canvas_aspect=BODY_SECTION_ASPECT,
        sections=_biped_sections(),
        background_layers=_biped_background_layers(),
        default_limb_modes={"arm_r": "fk", "arm_l": "fk", "leg_r": "fk", "leg_l": "fk"},
        slots=_all_hybrid_biped_slots(),
        builtin=True,
    )


def build_blank_manual_preset() -> PresetDefinition:
    """Empty Body + Hands + Foot studio preset for 100% manual picker building."""
    return PresetDefinition(
        preset_id="manual_custom",
        name="Manual / Custom",
        description="Blank Body, Hands & Foot canvas for manual Ctrl+Alt+Click creation.",
        background_image="body_apose.png",
        canvas_aspect=BODY_SECTION_ASPECT,
        sections=_biped_sections(),
        background_layers=_biped_background_layers(),
        default_limb_modes={},
        slots=[],
        builtin=True,
    )


class PresetRegistry:
    """Manages built-in and user-extensible JSON presets for the Preset menu."""

    def __init__(self, user_presets_dir: Optional[Path] = None) -> None:
        self._presets: Dict[str, PresetDefinition] = {}
        self.user_presets_dir = user_presets_dir or (Path.home() / ".arugs" / "presets")
        self.reload()

    def reload(self) -> None:
        self._presets.clear()
        for preset in (
            build_ik_biped_preset(),
            build_fk_biped_preset(),
            build_blank_manual_preset(),
        ):
            self._presets[preset.preset_id] = preset

        if self.user_presets_dir.exists():
            for json_path in sorted(self.user_presets_dir.glob("*.json")):
                try:
                    data = json.loads(json_path.read_text(encoding="utf-8"))
                    preset = layout.upgrade_preset(PresetDefinition.from_dict(data))
                    preset.builtin = False
                    self._presets[preset.preset_id] = preset
                except Exception:
                    continue

    def list_presets(self) -> List[PresetDefinition]:
        return list(self._presets.values())

    def get(self, preset_id: str) -> Optional[PresetDefinition]:
        return self._presets.get(preset_id)

    def register(self, preset: PresetDefinition) -> None:
        self._presets[preset.preset_id] = preset

    def save_user_preset(self, preset: PresetDefinition) -> Path:
        self.user_presets_dir.mkdir(parents=True, exist_ok=True)
        safe_id = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in preset.preset_id)
        if not safe_id:
            safe_id = "custom_preset"
        preset.preset_id = safe_id
        preset.builtin = False
        target = self.user_presets_dir / f"{safe_id}.json"
        target.write_text(json.dumps(preset.to_dict(), indent=2), encoding="utf-8")
        self._presets[preset.preset_id] = preset
        return target

    def save_page_as_preset(
        self,
        page: PresetPageData,
        preset_id: str,
        name: str,
        description: str = "",
    ) -> PresetDefinition:
        slots: List[PresetSlotDefinition] = []
        for idx, btn in enumerate(page.buttons):
            slot_id = btn.slot_id or f"slot_{idx + 1}_{btn.label.lower().replace(' ', '_')}"
            slots.append(
                PresetSlotDefinition(
                    slot_id=slot_id,
                    label=btn.label,
                    description=btn.tooltip or btn.label,
                    x=btn.x,
                    y=btn.y,
                    width=btn.width,
                    height=btn.height,
                    color=btn.color,
                    shape=btn.shape,
                    rotation=btn.rotation,
                    side="center",
                    category="custom",
                    section=btn.section,
                    limb_group=btn.limb_group,
                    limb_mode=btn.limb_mode,
                )
            )
        preset = PresetDefinition(
            preset_id=preset_id,
            name=name,
            description=description or f"Custom preset created from {page.name}",
            background_image=page.background_image,
            canvas_aspect=page.canvas_aspect,
            sections=list(page.sections),
            background_layers=list(page.background_layers),
            default_limb_modes=dict(page.limb_modes),
            slots=slots,
            builtin=False,
        )
        self.save_user_preset(preset)
        return preset

    def create_default_document(self, name: str = "Untitled") -> PickerDocument:
        doc = PickerDocument(name=name, active_preset="ik_biped", active_section="body")
        for preset in self.list_presets():
            doc.ensure_page(preset)
        return doc


def apply_slot_assignments(
    page: PresetPageData,
    preset: PresetDefinition,
    assignments: Dict[str, List[str]],
    visible_controls: Optional[set] = None,
    preserve_custom_buttons: bool = True,
) -> Dict[str, Any]:
    """Populate a preset page strictly with assigned visible controllers across all sections.

    Automatically aligns each limb's IK/FK display mode when only IK or only FK controls
    were assigned for that limb.
    """
    custom_buttons: List[PickerButtonData] = []
    if preserve_custom_buttons:
        custom_buttons = [b for b in page.buttons if b.is_custom]

    new_buttons: List[PickerButtonData] = []
    assigned_count = 0
    skipped_hidden: List[str] = []
    omitted_slots: List[str] = []
    limb_assigned_modes: Dict[str, set] = {}

    for slot in preset.slots:
        raw_controls = assignments.get(slot.slot_id, [])
        if isinstance(raw_controls, str):
            raw_controls = [raw_controls] if raw_controls.strip() else []

        valid_controls: List[str] = []
        for ctrl in raw_controls:
            ctrl_name = str(ctrl).strip()
            if not ctrl_name:
                continue
            if visible_controls is not None and ctrl_name not in visible_controls:
                skipped_hidden.append(ctrl_name)
                continue
            if ctrl_name not in valid_controls:
                valid_controls.append(ctrl_name)

        if valid_controls:
            new_buttons.append(PickerButtonData.from_slot(slot, controls=valid_controls))
            assigned_count += 1
            if slot.limb_group and slot.limb_mode in ("ik", "fk"):
                limb_assigned_modes.setdefault(slot.limb_group, set()).add(slot.limb_mode)
        else:
            omitted_slots.append(slot.slot_id)

    page.buttons = new_buttons + custom_buttons
    page.auto_filled = bool(new_buttons)
    page.background_image = preset.background_image
    page.canvas_aspect = preset.canvas_aspect
    page.sections = list(preset.sections)
    page.background_layers = list(preset.background_layers)
    if not page.limb_modes and preset.default_limb_modes:
        page.limb_modes = dict(preset.default_limb_modes)

    # Auto-align limb display mode if a limb exclusively received IK or FK visible controls
    for lg, modes in limb_assigned_modes.items():
        if modes == {"fk"}:
            page.limb_modes[lg] = "fk"
        elif modes == {"ik"}:
            page.limb_modes[lg] = "ik"

    if preset.builtin:
        layout.arrange(page)

    return {
        "assigned_count": assigned_count,
        "skipped_hidden": skipped_hidden,
        "omitted_slots": omitted_slots,
        "total_buttons": len(page.buttons),
    }


def resolve_resource_path(filename: str) -> Optional[Path]:
    if not filename:
        return None
    candidate = Path(filename)
    if candidate.is_file():
        return candidate
    bundled = Path(__file__).resolve().parent.parent / "resources" / filename
    if bundled.is_file():
        return bundled
    return None
