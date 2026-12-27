# -*- coding: utf-8 -*-
"""Step 1: MMD Bone Extraction (for AI/Agent), Built-in Standardizer, and Safe Batch Renamer.

Workflow:
  1. Extract all joints in the scene with original Japanese/Chinese `.namae`,
     parent name, world position, and actual skinCluster weight status.
  2. Either:
       a) Click 'Auto Standardize' (built-in MMD -> Traditional English Rig dictionary), OR
       b) Copy/Export AI Prompt + Bone JSON -> send to an AI/Agent -> paste back the
          returned `{ "old_name": "Standard_Name" }` JSON mapping!
  3. Preview every rename in a table (editable) and apply safely with full Undo:
       - Preserves original Maya name in `.mmdOrigName` for 1-click Restore.
       - Updates Maya `expression` scripts so MMD twist/cancel expressions never break.
       - Optionally renames existing `*_ctrl` / `*_offset` controllers to match.
       - Skin weights and joint orientations are 100% untouched.
"""

import json
import math
import os
import re
import sys

from maya import cmds
import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma

from . import character
from .i18n import T
from .math_utils import (
    IDENT3,
    euler_to_matrix,
    euler_xyz,
    flat,
    inv4,
    is_referenced,
    leaf_name,
    mat_mul,
    namespace_of,
    parent_of,
    rot3,
    rows,
    short_name,
    transpose3,
    undoable,
    world_matrix,
    world_pos,
)
from .mmd_studio import inherit
from .stretch_layer import paused

PRESET_STANDARD = "standard"
PRESET_ADV_SKEL = "advanced_skeleton"
DEFAULT_AS_NAMESPACE = "NameMatcher"

# Advanced Skeleton (biped.ma / NameMatcher) Japanese `.namae` -> AS Joint Name
_AS_NAMAE_EXACT_MAP = {
    "全ての親": "RootAll_M",
    "操作中心": "ManipCenter_M",
    "センター": "Center_M",
    "グルーブ": "Groove_M",
    "腰": "Root_M",
    "下半身": "Pelvis_M",
    "上半身": "Spine1_M",
    "上半身1": "SpineMid_M",
    "上半身2": "Chest_M",
    "首": "Neck_M",
    "頭": "Head_M",
    "顎": "Jaw_M",
    "あご": "Jaw_M",
    "両目": "EyesMaster_M",
    "両目先": "EyesMasterEnd_M",
    # Eyes & Brows (Japanese + Chinese variants)
    "头": "Head_M",
    "颈": "Neck_M",
    "脖子": "Neck_M",
    "左目": "Eye_L",
    "右目": "Eye_R",
    "左眼": "Eye_L",
    "右眼": "Eye_R",
    "左目先": "EyeEnd_L",
    "右目先": "EyeEnd_R",
    "左眉頭": "BrowInner_L",
    "右眉頭": "BrowInner_R",
    "左眉头": "BrowInner_L",
    "右眉头": "BrowInner_R",
    "左眉中": "BrowMid_L",
    "右眉中": "BrowMid_R",
    "左眉尾": "BrowOuter_L",
    "右眉尾": "BrowOuter_R",
    "左眉尻": "BrowOuter_L",
    "右眉尻": "BrowOuter_R",
    "左眉": "Brow_L",
    "右眉": "Brow_R",
    "左眉毛": "Brow_L",
    "右眉毛": "Brow_R",
    "左まゆ": "Brow_L",
    "右まゆ": "Brow_R",
    "左まゆ頭": "BrowInner_L",
    "右まゆ頭": "BrowInner_R",
    "左まゆ尻": "BrowOuter_L",
    "右まゆ尻": "BrowOuter_R",
    "上齿": "TeethUpper_M",
    "下齿": "TeethLower_M",
    "上歯": "TeethUpper_M",
    "下歯": "TeethLower_M",
    # Shoulders & Arms (including twist bones ShoulderPart1 / ElbowPart1)
    "左肩P": "ScapulaP_L",
    "右肩P": "ScapulaP_R",
    "左肩": "Scapula_L",
    "右肩": "Scapula_R",
    "左肩C": "ScapulaC_L",
    "右肩C": "ScapulaC_R",
    "左肩辅": "ScapulaHelper_L",
    "右肩辅": "ScapulaHelper_R",
    "左腕": "Shoulder_L",
    "右腕": "Shoulder_R",
    "左腕捩": "ShoulderPart1_L",
    "右腕捩": "ShoulderPart1_R",
    "左腕捩1": "ShoulderPart2_L",
    "右腕捩1": "ShoulderPart2_R",
    "左腕捩2": "ShoulderPart3_L",
    "右腕捩2": "ShoulderPart3_R",
    "左腕捩3": "ShoulderPart4_L",
    "右腕捩3": "ShoulderPart4_R",
    "左ひじ": "Elbow_L",
    "右ひじ": "Elbow_R",
    "左手捩": "ElbowPart1_L",
    "右手捩": "ElbowPart1_R",
    "左手捩1": "ElbowPart2_L",
    "右手捩1": "ElbowPart2_R",
    "左手捩2": "ElbowPart3_L",
    "右手捩2": "ElbowPart3_R",
    "左手捩3": "ElbowPart4_L",
    "右手捩3": "ElbowPart4_R",
    "左手首": "Wrist_L",
    "右手首": "Wrist_R",
    "左手先": "WristEnd_L",
    "右手先": "WristEnd_R",
    # Fingers (exact biped.ma naming)
    "左親指0": "ThumbFinger1_L",
    "左親指1": "ThumbFinger2_L",
    "左親指2": "ThumbFinger3_L",
    "左親指先": "ThumbFinger4_L",
    "右親指0": "ThumbFinger1_R",
    "右親指1": "ThumbFinger2_R",
    "右親指2": "ThumbFinger3_R",
    "右親指先": "ThumbFinger4_R",
    "左人指1": "IndexFinger1_L",
    "左人指2": "IndexFinger2_L",
    "左人指3": "IndexFinger3_L",
    "左人差指1": "IndexFinger1_L",
    "左人差指2": "IndexFinger2_L",
    "左人差指3": "IndexFinger3_L",
    "左人差指先": "IndexFinger4_L",
    "右人指1": "IndexFinger1_R",
    "右人指2": "IndexFinger2_R",
    "右人指3": "IndexFinger3_R",
    "右人差指1": "IndexFinger1_R",
    "右人差指2": "IndexFinger2_R",
    "右人差指3": "IndexFinger3_R",
    "右人差指先": "IndexFinger4_R",
    "左中指1": "MiddleFinger1_L",
    "左中指2": "MiddleFinger2_L",
    "左中指3": "MiddleFinger3_L",
    "左中指先": "MiddleFinger4_L",
    "右中指1": "MiddleFinger1_R",
    "右中指2": "MiddleFinger2_R",
    "右中指3": "MiddleFinger3_R",
    "右中指先": "MiddleFinger4_R",
    "左薬指1": "RingFinger1_L",
    "左薬指2": "RingFinger2_L",
    "左薬指3": "RingFinger3_L",
    "左薬指先": "RingFinger4_L",
    "右薬指1": "RingFinger1_R",
    "右薬指2": "RingFinger2_R",
    "右薬指3": "RingFinger3_R",
    "右薬指先": "RingFinger4_R",
    "左小指1": "PinkyFinger1_L",
    "左小指2": "PinkyFinger2_L",
    "左小指3": "PinkyFinger3_L",
    "左小指先": "PinkyFinger4_L",
    "右小指1": "PinkyFinger1_R",
    "右小指2": "PinkyFinger2_R",
    "右小指3": "PinkyFinger3_R",
    "右小指先": "PinkyFinger4_R",
    # MMD Leg helpers
    "腰キャンセル左": "HipCancel_L",
    "腰キャンセル右": "HipCancel_R",
    "左足IK親": "LegIKParent_L",
    "右足IK親": "LegIKParent_R",
    "左足IK": "LegIK_L",
    "右足IK": "LegIK_R",
    "左つま先IK": "ToeIK_L",
    "右つま先IK": "ToeIK_R",
    # Common Chinese / English MMD variants
    "左臂": "Shoulder_L",
    "右臂": "Shoulder_R",
    "左上臂": "Shoulder_L",
    "右上臂": "Shoulder_R",
    "左肘": "Elbow_L",
    "右肘": "Elbow_R",
    "左前臂": "Elbow_L",
    "右前臂": "Elbow_R",
    "左手腕": "Wrist_L",
    "右手腕": "Wrist_R",
    "左大腿": "Hip_L",
    "右大腿": "Hip_R",
    "左膝": "Knee_L",
    "右膝": "Knee_R",
    "左小腿": "Knee_L",
    "右小腿": "Knee_R",
    "左脚踝": "Ankle_L",
    "右脚踝": "Ankle_R",
    "左脚": "Ankle_L",
    "右脚": "Ankle_R",
    "左脚尖": "Toes_L",
    "右脚尖": "Toes_R",
    "左足先": "Toes_L",
    "右足先": "Toes_R",
    "左人指先": "IndexFinger4_L",
    "右人指先": "IndexFinger4_R",
}

_AS_ROMAJI_EXACT_MAP = {
    "sentaa": "Center_M",
    "guruubu": "Groove_M",
    "koshi": "Root_M",
    "kahanshin": "Pelvis_M",
    "jouhanshin": "Spine1_M",
    "jouhanshin1": "SpineMid_M",
    "jouhanshin2": "Chest_M",
    "kubi": "Neck_M",
    "atama": "Head_M",
    "jawJoint": "Jaw_M",
    "ryoume": "EyesMaster_M",
    "hidarime": "Eye_L",
    "migime": "Eye_R",
    "hidarikata": "Scapula_L",
    "migikata": "Scapula_R",
    "hidarikataP": "ScapulaP_L",
    "migikataP": "ScapulaP_R",
    "hidarikataC": "ScapulaC_L",
    "migikataC": "ScapulaC_R",
    "hidariude": "Shoulder_L",
    "migiude": "Shoulder_R",
    "hidariudemojiri": "ShoulderPart1_L",
    "migiudemojiri": "ShoulderPart1_R",
    "hidarihiji": "Elbow_L",
    "migihiji": "Elbow_R",
    "hidaritemojiri": "ElbowPart1_L",
    "migitemojiri": "ElbowPart1_R",
    "hidaritekubi": "Wrist_L",
    "migitekubi": "Wrist_R",
    # MMD Romaji fingers (when `.namae` is absent)
    "hidarioyayubi0": "ThumbFinger1_L",
    "hidarioyayubi1": "ThumbFinger2_L",
    "hidarioyayubi2": "ThumbFinger3_L",
    "migioyayubi0": "ThumbFinger1_R",
    "migioyayubi1": "ThumbFinger2_R",
    "migioyayubi2": "ThumbFinger3_R",
    "hidarihitosashiyubi1": "IndexFinger1_L",
    "hidarihitosashiyubi2": "IndexFinger2_L",
    "hidarihitosashiyubi3": "IndexFinger3_L",
    "migihitosashiyubi1": "IndexFinger1_R",
    "migihitosashiyubi2": "IndexFinger2_R",
    "migihitosashiyubi3": "IndexFinger3_R",
    "hidarinakayubi1": "MiddleFinger1_L",
    "hidarinakayubi2": "MiddleFinger2_L",
    "hidarinakayubi3": "MiddleFinger3_L",
    "miginakayubi1": "MiddleFinger1_R",
    "miginakayubi2": "MiddleFinger2_R",
    "miginakayubi3": "MiddleFinger3_R",
    "hidarikusuriyubi1": "RingFinger1_L",
    "hidarikusuriyubi2": "RingFinger2_L",
    "hidarikusuriyubi3": "RingFinger3_L",
    "migikusuriyubi1": "RingFinger1_R",
    "migikusuriyubi2": "RingFinger2_R",
    "migikusuriyubi3": "RingFinger3_R",
    "hidarikoyubi1": "PinkyFinger1_L",
    "hidarikoyubi2": "PinkyFinger2_L",
    "hidarikoyubi3": "PinkyFinger3_L",
    "migikoyubi1": "PinkyFinger1_R",
    "migikoyubi2": "PinkyFinger2_R",
    "migikoyubi3": "PinkyFinger3_R",
    # Mixamo / HumanIK standard names -> Advanced Skeleton
    "Spine2": "Chest_M",
    "LeftShoulder": "Scapula_L",
    "RightShoulder": "Scapula_R",
    "LeftArm": "Shoulder_L",
    "RightArm": "Shoulder_R",
    "LeftForeArm": "Elbow_L",
    "RightForeArm": "Elbow_R",
    "LeftHand": "Wrist_L",
    "RightHand": "Wrist_R",
    "LeftUpLeg": "Hip_L",
    "RightUpLeg": "Hip_R",
    "LeftLeg": "Knee_L",
    "RightLeg": "Knee_R",
    "LeftFoot": "Ankle_L",
    "RightFoot": "Ankle_R",
    "LeftToeBase": "Toes_L",
    "RightToeBase": "Toes_R",
    "LeftHandThumb1": "ThumbFinger1_L",
    "LeftHandThumb2": "ThumbFinger2_L",
    "LeftHandThumb3": "ThumbFinger3_L",
    "RightHandThumb1": "ThumbFinger1_R",
    "RightHandThumb2": "ThumbFinger2_R",
    "RightHandThumb3": "ThumbFinger3_R",
    "LeftHandIndex1": "IndexFinger1_L",
    "LeftHandIndex2": "IndexFinger2_L",
    "LeftHandIndex3": "IndexFinger3_L",
    "RightHandIndex1": "IndexFinger1_R",
    "RightHandIndex2": "IndexFinger2_R",
    "RightHandIndex3": "IndexFinger3_R",
    "LeftHandMiddle1": "MiddleFinger1_L",
    "LeftHandMiddle2": "MiddleFinger2_L",
    "LeftHandMiddle3": "MiddleFinger3_L",
    "RightHandMiddle1": "MiddleFinger1_R",
    "RightHandMiddle2": "MiddleFinger2_R",
    "RightHandMiddle3": "MiddleFinger3_R",
    "LeftHandRing1": "RingFinger1_L",
    "LeftHandRing2": "RingFinger2_L",
    "LeftHandRing3": "RingFinger3_L",
    "RightHandRing1": "RingFinger1_R",
    "RightHandRing2": "RingFinger2_R",
    "RightHandRing3": "RingFinger3_R",
    "LeftHandPinky1": "PinkyFinger1_L",
    "LeftHandPinky2": "PinkyFinger2_L",
    "LeftHandPinky3": "PinkyFinger3_L",
    "RightHandPinky1": "PinkyFinger1_R",
    "RightHandPinky2": "PinkyFinger2_R",
    "RightHandPinky3": "PinkyFinger3_R",
    # VRoid / VRM (`J_Bip_*`) -> Advanced Skeleton
    "J_Bip_C_Hips": "Root_M",
    "J_Bip_C_Spine": "Spine1_M",
    "J_Bip_C_Chest": "SpineMid_M",
    "J_Bip_C_UpperChest": "Chest_M",
    "J_Bip_C_Neck": "Neck_M",
    "J_Bip_C_Head": "Head_M",
    "J_Adj_L_FaceEye": "Eye_L",
    "J_Adj_R_FaceEye": "Eye_R",
    "J_Bip_L_Shoulder": "Scapula_L",
    "J_Bip_R_Shoulder": "Scapula_R",
    "J_Bip_L_UpperArm": "Shoulder_L",
    "J_Bip_R_UpperArm": "Shoulder_R",
    "J_Bip_L_LowerArm": "Elbow_L",
    "J_Bip_R_LowerArm": "Elbow_R",
    "J_Bip_L_Hand": "Wrist_L",
    "J_Bip_R_Hand": "Wrist_R",
    "J_Bip_L_UpperLeg": "Hip_L",
    "J_Bip_R_UpperLeg": "Hip_R",
    "J_Bip_L_LowerLeg": "Knee_L",
    "J_Bip_R_LowerLeg": "Knee_R",
    "J_Bip_L_Foot": "Ankle_L",
    "J_Bip_R_Foot": "Ankle_R",
    "J_Bip_L_ToeBase": "Toes_L",
    "J_Bip_R_ToeBase": "Toes_R",
    # Unreal Mannequin (UE4 / UE5) -> Advanced Skeleton
    "pelvis": "Root_M",
    "spine_01": "Spine1_M",
    "spine_02": "SpineMid_M",
    "spine_03": "Chest_M",
    "neck_01": "Neck_M",
    "head": "Head_M",
    "clavicle_l": "Scapula_L",
    "clavicle_r": "Scapula_R",
    "upperarm_l": "Shoulder_L",
    "upperarm_r": "Shoulder_R",
    "upperarm_twist_01_l": "ShoulderPart1_L",
    "upperarm_twist_01_r": "ShoulderPart1_R",
    "lowerarm_l": "Elbow_L",
    "lowerarm_r": "Elbow_R",
    "lowerarm_twist_01_l": "ElbowPart1_L",
    "lowerarm_twist_01_r": "ElbowPart1_R",
    "hand_l": "Wrist_L",
    "hand_r": "Wrist_R",
    "thigh_l": "Hip_L",
    "thigh_r": "Hip_R",
    "calf_l": "Knee_L",
    "calf_r": "Knee_R",
    "foot_l": "Ankle_L",
    "foot_r": "Ankle_R",
    "ball_l": "Toes_L",
    "ball_r": "Toes_R",
    # Also support upgrading already-renamed Traditional Maya names -> Advanced Skeleton
    "Hips": "Root_M",
    "Pelvis": "Pelvis_M",
    "Spine": "Spine1_M",
    "Spine1": "SpineMid_M",
    "Chest": "Chest_M",
    "Neck": "Neck_M",
    "Head": "Head_M",
    "Clavicle_L": "Scapula_L",
    "Clavicle_R": "Scapula_R",
    "UpperArm_L": "Shoulder_L",
    "UpperArm_R": "Shoulder_R",
    "UpperArmTwist_L": "ShoulderPart1_L",
    "UpperArmTwist_R": "ShoulderPart1_R",
    "LowerArm_L": "Elbow_L",
    "LowerArm_R": "Elbow_R",
    "LowerArmTwist_L": "ElbowPart1_L",
    "LowerArmTwist_R": "ElbowPart1_R",
    "Hand_L": "Wrist_L",
    "Hand_R": "Wrist_R",
    "Thigh_L": "Hip_L",
    "Thigh_R": "Hip_R",
    "Calf_L": "Knee_L",
    "Calf_R": "Knee_R",
    "Foot_L": "Ankle_L",
    "Foot_R": "Ankle_R",
    "Toe_L": "Toes_L",
    "Toe_R": "Toes_R",
    "Thumb_01_L": "ThumbFinger1_L",
    "Thumb_02_L": "ThumbFinger2_L",
    "Thumb_03_L": "ThumbFinger3_L",
    "Thumb_01_R": "ThumbFinger1_R",
    "Thumb_02_R": "ThumbFinger2_R",
    "Thumb_03_R": "ThumbFinger3_R",
    "Index_01_L": "IndexFinger1_L",
    "Index_02_L": "IndexFinger2_L",
    "Index_03_L": "IndexFinger3_L",
    "Index_01_R": "IndexFinger1_R",
    "Index_02_R": "IndexFinger2_R",
    "Index_03_R": "IndexFinger3_R",
    "Middle_01_L": "MiddleFinger1_L",
    "Middle_02_L": "MiddleFinger2_L",
    "Middle_03_L": "MiddleFinger3_L",
    "Middle_01_R": "MiddleFinger1_R",
    "Middle_02_R": "MiddleFinger2_R",
    "Middle_03_R": "MiddleFinger3_R",
    "Ring_01_L": "RingFinger1_L",
    "Ring_02_L": "RingFinger2_L",
    "Ring_03_L": "RingFinger3_L",
    "Ring_01_R": "RingFinger1_R",
    "Ring_02_R": "RingFinger2_R",
    "Ring_03_R": "RingFinger3_R",
    "Pinky_01_L": "PinkyFinger1_L",
    "Pinky_02_L": "PinkyFinger2_L",
    "Pinky_03_L": "PinkyFinger3_L",
    "Pinky_01_R": "PinkyFinger1_R",
    "Pinky_02_R": "PinkyFinger2_R",
    "Pinky_03_R": "PinkyFinger3_R",
}

# Standard MMD Japanese `.namae` -> Traditional English Rig Name
_NAMAE_EXACT_MAP = {
    "全ての親": "Root",
    "操作中心": "ManipCenter",
    "センター": "Center",
    "グルーブ": "Groove",
    "腰": "Hips",
    "下半身": "Pelvis",
    "上半身": "Spine",
    "上半身1": "Spine1",
    "上半身2": "Chest",
    "首": "Neck",
    "頭": "Head",
    "両目": "Eyes_Master",
    "両目先": "Eyes_Master_End",
    # Left / Right Eye & Brows
    "左目": "Eye_L",
    "右目": "Eye_R",
    "左目先": "EyeEnd_L",
    "右目先": "EyeEnd_R",
    "左眉頭": "BrowInner_L",
    "右眉頭": "BrowInner_R",
    "左眉头": "BrowInner_L",
    "右眉头": "BrowInner_R",
    "左眉中": "BrowMid_L",
    "右眉中": "BrowMid_R",
    "左眉尾": "BrowOuter_L",
    "右眉尾": "BrowOuter_R",
    "左眉尻": "BrowOuter_L",
    "右眉尻": "BrowOuter_R",
    "左眉": "Brow_L",
    "右眉": "Brow_R",
    "左眉毛": "Brow_L",
    "右眉毛": "Brow_R",
    "左まゆ": "Brow_L",
    "右まゆ": "Brow_R",
    "左まゆ頭": "BrowInner_L",
    "右まゆ頭": "BrowInner_R",
    "左まゆ尻": "BrowOuter_L",
    "右まゆ尻": "BrowOuter_R",
    "上齿": "TeethUpper",
    "下齿": "TeethLower",
    "上歯": "TeethUpper",
    "下歯": "TeethLower",
    # Shoulders & Arms
    "左肩P": "ClavicleP_L",
    "右肩P": "ClavicleP_R",
    "左肩": "Clavicle_L",
    "右肩": "Clavicle_R",
    "左肩C": "ClavicleC_L",
    "右肩C": "ClavicleC_R",
    "左肩辅": "ClavicleHelper_L",
    "右肩辅": "ClavicleHelper_R",
    "左腕": "UpperArm_L",
    "右腕": "UpperArm_R",
    "左腕捩": "UpperArmTwist_L",
    "右腕捩": "UpperArmTwist_R",
    "左腕捩1": "UpperArmTwist1_L",
    "右腕捩1": "UpperArmTwist1_R",
    "左腕捩2": "UpperArmTwist2_L",
    "右腕捩2": "UpperArmTwist2_R",
    "左腕捩3": "UpperArmTwist3_L",
    "右腕捩3": "UpperArmTwist3_R",
    "左ひじ": "LowerArm_L",
    "右ひじ": "LowerArm_R",
    "左手捩": "LowerArmTwist_L",
    "右手捩": "LowerArmTwist_R",
    "左手捩1": "LowerArmTwist1_L",
    "右手捩1": "LowerArmTwist1_R",
    "左手捩2": "LowerArmTwist2_L",
    "右手捩2": "LowerArmTwist2_R",
    "左手捩3": "LowerArmTwist3_L",
    "右手捩3": "LowerArmTwist3_R",
    "左手首": "Hand_L",
    "右手首": "Hand_R",
    "左手先": "HandEnd_L",
    "右手先": "HandEnd_R",
    # Fingers (full-width & ASCII digits handled via normalization)
    "左親指0": "Thumb_01_L",
    "左親指1": "Thumb_02_L",
    "左親指2": "Thumb_03_L",
    "左親指先": "Thumb_End_L",
    "右親指0": "Thumb_01_R",
    "右親指1": "Thumb_02_R",
    "右親指2": "Thumb_03_R",
    "右親指先": "Thumb_End_R",
    "左人指1": "Index_01_L",
    "左人指2": "Index_02_L",
    "左人指3": "Index_03_L",
    "左人差指1": "Index_01_L",
    "左人差指2": "Index_02_L",
    "左人差指3": "Index_03_L",
    "左人差指先": "Index_End_L",
    "右人指1": "Index_01_R",
    "右人指2": "Index_02_R",
    "右人指3": "Index_03_R",
    "右人差指1": "Index_01_R",
    "右人差指2": "Index_02_R",
    "右人差指3": "Index_03_R",
    "右人差指先": "Index_End_R",
    "左中指1": "Middle_01_L",
    "左中指2": "Middle_02_L",
    "左中指3": "Middle_03_L",
    "左中指先": "Middle_End_L",
    "右中指1": "Middle_01_R",
    "右中指2": "Middle_02_R",
    "右中指3": "Middle_03_R",
    "右中指先": "Middle_End_R",
    "左薬指1": "Ring_01_L",
    "左薬指2": "Ring_02_L",
    "左薬指3": "Ring_03_L",
    "左薬指先": "Ring_End_L",
    "右薬指1": "Ring_01_R",
    "右薬指2": "Ring_02_R",
    "右薬指3": "Ring_03_R",
    "右薬指先": "Ring_End_R",
    "左小指1": "Pinky_01_L",
    "左小指2": "Pinky_02_L",
    "左小指3": "Pinky_03_L",
    "左小指先": "Pinky_End_L",
    "右小指1": "Pinky_01_R",
    "右小指2": "Pinky_02_R",
    "右小指3": "Pinky_03_R",
    "右小指先": "Pinky_End_R",
    # Legs & Feet (D-bone vs non-D resolved dynamically by skin weight)
    "腰キャンセル左": "HipCancel_L",
    "腰キャンセル右": "HipCancel_R",
    "左足IK親": "LegIKParent_L",
    "右足IK親": "LegIKParent_R",
    "左足IK": "LegIK_L",
    "右足IK": "LegIK_R",
    "左つま先IK": "ToeIK_L",
    "右つま先IK": "ToeIK_R",
}

# Fallback Romaji map when `.namae` is absent
_ROMAJI_EXACT_MAP = {
    "sentaa": "Center",
    "guruubu": "Groove",
    "koshi": "Hips",
    "kahanshin": "Pelvis",
    "jouhanshin": "Spine",
    "jouhanshin1": "Spine1",
    "jouhanshin2": "Chest",
    "kubi": "Neck",
    "atama": "Head",
    "ryoume": "Eyes_Master",
    "hidarime": "Eye_L",
    "migime": "Eye_R",
    "hidariude": "UpperArm_L",
    "migiude": "UpperArm_R",
    "hidarihiji": "LowerArm_L",
    "migihiji": "LowerArm_R",
    "hidaritekubi": "Hand_L",
    "migitekubi": "Hand_R",
    "hidarikata": "Clavicle_L",
    "migikata": "Clavicle_R",
    "hidarikataP": "ClavicleP_L",
    "migikataP": "ClavicleP_R",
    "hidarikataC": "ClavicleC_L",
    "migikataC": "ClavicleC_R",
}


def _normalize_jp_digits(text):
    """Convert full-width digits/letters (０-９, ＩＫ) to ASCII for reliable matching."""
    table = str.maketrans(
        "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ－",
        "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-",
    )
    return (text or "").translate(table).strip()


def _sanitize_maya_name(name):
    """Ensure a valid Maya node name (ASCII alphanumeric + underscore, no leading digit)."""
    cleaned = re.sub(r"[^A-Za-z0-9_]", "_", str(name or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        cleaned = "Bone"
    if cleaned[0].isdigit():
        cleaned = "Bone_" + cleaned
    return cleaned


def _sanitize_namespace(ns):
    """Sanitize a Maya namespace string (supports nested `A:B`, returns '' for root)."""
    parts = []
    for seg in str(ns or "").strip().split(":"):
        seg = seg.strip()
        if not seg:
            continue
        cleaned = _sanitize_maya_name(seg)
        parts.append(cleaned)
    return ":".join(parts)


def _split_target_name(raw):
    """Split a target name like `NameMatcher:Root_M`, `:Root_M`, or `Root_M`.

    Returns `(namespace_or_None, sanitized_short_name)`:
      - `namespace is None`: keep the joint's existing namespace (unless overridden)
      - `namespace == ""`: move explicitly to root namespace `:`
      - `namespace == "NameMatcher"`: move into `:NameMatcher:`
    """
    text = str(raw or "").strip()
    if ":" in text:
        ns_raw, leaf_raw = text.rsplit(":", 1)
        ns = _sanitize_namespace(ns_raw)
        return ns, _sanitize_maya_name(leaf_raw)
    return None, _sanitize_maya_name(text)


def _format_target_name(ns, leaf):
    if ns is None:
        return leaf
    if ns == "":
        return ":" + leaf
    return f"{ns}:{leaf}"


def _compute_skinned_weights(progress=None):
    """Fast OpenMaya API pass returning {short_joint_name: total_skin_weight}."""
    sums = {}
    skins = cmds.ls(type="skinCluster") or []
    total_skins = max(len(skins), 1)
    for s_idx, skin in enumerate(skins):
        if progress:
            try:
                pct = 10 + int(55 * (s_idx / float(total_skins)))
                progress(pct, T("Reading skin weights ({}/{}): {}").format(s_idx + 1, len(skins), short_name(skin)))
            except Exception:
                pass
        try:
            sel = om.MSelectionList()
            sel.add(skin)
            fn_skin = oma.MFnSkinCluster(sel.getDependNode(0))
            infs = fn_skin.influenceObjects()
            if not any(character.owns(i.fullPathName()) for i in infs):
                continue
            geos = fn_skin.getOutputGeometry()
            if not geos:
                continue
            mesh_dag = om.MDagPath.getAPathTo(geos[0])
            if not mesh_dag.hasFn(om.MFn.kMesh):
                continue
            fn_mesh = om.MFnMesh(mesh_dag)
            comp_fn = om.MFnSingleIndexedComponent()
            vtx_comp = comp_fn.create(om.MFn.kMeshVertComponent)
            comp_fn.addElements(range(fn_mesh.numVertices))
            weights, num_infs = fn_skin.getWeights(mesh_dag, vtx_comp)
            if num_infs <= 0:
                continue
            try:
                local_sums = [sum(weights[j::num_infs]) for j in range(num_infs)]
            except Exception:
                local_sums = [0.0] * num_infs
                for i, w in enumerate(weights):
                    if w > 1e-5:
                        local_sums[i % num_infs] += w
            for i, inf in enumerate(infs):
                sn = inf.partialPathName().split("|")[-1]
                sums[sn] = sums.get(sn, 0.0) + local_sums[i]
        except Exception:
            pass
    return sums


_INTERNAL_RIG_SUFFIXES = ("_fk_jnt", "_ik_jnt", "_ball_jnt", "_toetip_jnt", "_ik_ankle", "_ik_ball", "_ik_toetip")
_AS_SYSTEM_ROOTS = ("FitSkeleton", "DeformationSystem", "MotionSystem", "DrivingSystem", "ConstraintSystem")


def _is_internal_rig_joint(j_long):
    sn_low = short_name(j_long).lower()
    if any(sn_low.endswith(sfx) for sfx in _INTERNAL_RIG_SUFFIXES):
        return True
    parts = [p.split(":")[-1] for p in j_long.split("|") if p]
    return any(p in _AS_SYSTEM_ROOTS for p in parts[:-1]) or (parts and parts[0] in _AS_SYSTEM_ROOTS)


def extract_scene_bones(progress=None):
    """Extract structured metadata for every model joint in the scene (skipping internal FK/IK/AS rig joints)."""
    if progress:
        try:
            progress(5, T("Listing scene joints…"))
        except Exception:
            pass
    all_joints = [
        j for j in character.scan_joints()
        if not _is_internal_rig_joint(j)
    ]
    skin_sums = _compute_skinned_weights(progress=progress)
    records = []
    total_j = max(len(all_joints), 1)
    for idx, j in enumerate(all_joints):
        if progress and (idx == 0 or idx % 40 == 0):
            try:
                pct = 68 + int(30 * (idx / float(total_j)))
                progress(pct, T("Reading joints ({}/{})…").format(idx + 1, len(all_joints)))
            except Exception:
                pass
        leaf = leaf_name(j)
        sn = short_name(j)
        ns = namespace_of(j)
        par = parent_of(j)
        par_leaf = leaf_name(par) if par else ""
        namae = ""
        if cmds.attributeQuery("namae", node=j, exists=True):
            try:
                namae = cmds.getAttr(j + ".namae") or ""
            except Exception:
                pass
        orig = ""
        if cmds.attributeQuery("mmdOrigName", node=j, exists=True):
            try:
                orig = cmds.getAttr(j + ".mmdOrigName") or ""
            except Exception:
                pass
        pos = [round(v, 1) for v in world_pos(j)]
        wsum = round(skin_sums.get(leaf, skin_sums.get(sn, 0.0)), 2)
        records.append(
            {
                "long": j,
                "maya_name": leaf,
                "short_name": sn,
                "namespace": ns,
                "namae": namae,
                "orig_maya_name": orig or sn,
                "parent": par_leaf,
                "skinned": wsum > 0.01,
                "weight_sum": wsum,
                "pos": pos,
            }
        )
    if progress:
        try:
            progress(100, T("Scanned {} joints").format(len(records)))
        except Exception:
            pass
    return records


def _suggest_pattern_name(maya_name, namae_norm):
    """Rule-based English name generator for hair, clothes, tongue, breast, accessories."""
    # Side prefix detection
    side = ""
    core = namae_norm
    if core.startswith("左"):
        side = "_L"
        core = core[1:]
    elif core.startswith("右"):
        side = "_R"
        core = core[1:]
    elif core.startswith("中"):
        side = "_C"
        core = core[1:]

    # Extract trailing index like "1", "1-2", "2-10"
    m = re.search(r"(\d+(?:-\d+)?)$", core)
    idx_str = ""
    stem = core
    if m:
        parts = m.group(1).split("-")
        idx_str = "_" + "_".join(f"{int(p):02d}" for p in parts)
        stem = core[: m.start()].strip()

    jp_stems = {
        "胸": "Breast",
        "舌": "Tongue",
        "领带": "Tie",
        "ネクタイ": "Tie",
        "发带": "HairRibbon",
        "侧发": "HairSide",
        "刘海": "HairBangs",
        "发穗": "HairStrand",
        "发结": "HairKnot",
        "碎发": "HairWisp",
        "后发髻亲": "HairBunRoot",
        "后发髻": "HairBun",
        "外套领亲": "CoatCollarRoot",
        "外套领": "CoatCollar",
        "外套": "Coat",
        "腰环": "WaistRing",
        "耳坠": "Earring",
        "背坠": "BackOrnament",
        "环珠": "Bead",
        "手套扣": "GloveButton",
        "刀": "Sword",
        "刀鞘": "Scabbard",
        "刀套": "SwordSheath",
        "スカート": "Skirt",
        "髪": "Hair",
        "足": "ThighHelper",
        "ひざ": "KneeHelper",
    }
    for k, eng in jp_stems.items():
        if stem == k:
            return _sanitize_maya_name(f"{eng}{idx_str}{side}")

    # Fallback: check maya_name endings
    if maya_name.endswith("_subetenooya"):
        return "Root"
    if maya_name.endswith("_sousachuushin"):
        return "ManipCenter"
    return ""


def model_name(rec):
    """Bone name as the model file has it, without the number Maya adds when two characters share it."""
    if rec.get("long") and not rec.get("namae") and character.active():  # .namae tells the bone by itself
        return character.bone_name(rec["long"])
    return rec.get("short_name") or short_name(rec["maya_name"])


def mapping_for(records, mapping):
    """{name in the scene: new name}. Accepts names with or without the namespace, as renaming does."""
    out = {}
    for r in records:
        for name in (r["maya_name"], r.get("short_name"), model_name(r)):
            if name in mapping:
                out[r["maya_name"]] = mapping[name]
                break
    return out


def _names_by_shape(is_as):
    """{long name: standard name} of the body when the names say nothing (joint23), read from its shape."""
    from . import bone_sense, quick_rig

    if not bone_sense.by_shape(look=True):
        return {}
    det = quick_rig.detect_quick_rig()
    spine, out = det["spine"], {}
    if spine.get("ok"):
        chain = [j for j in spine["spine"] if j not in (spine["waist"], spine["chest"])]
        for i, j in enumerate(chain):
            out[j] = "Spine{}_M".format(i + 1) if is_as else "Spine" + ("_{:02d}".format(i + 1) if i else "")
        out[spine["waist"]], out[spine["chest"]] = ("Root_M", "Chest_M") if is_as else ("Hips", "Chest")
    for part in ("neck", "head"):
        if spine.get(part):
            out[spine[part]] = part.capitalize() + ("_M" if is_as else "")
    arm = ("Shoulder", "Elbow", "Wrist") if is_as else ("UpperArm", "LowerArm", "Hand")
    leg = ("Hip", "Knee", "Ankle", "Toes") if is_as else ("Thigh", "Calf", "Foot", "Toe")
    for side in "LR":
        rows = [(det["clavicles"][side], "Scapula" if is_as else "Clavicle")]
        for limb, names in ((det["arms"][side], arm), (det["legs"][side], leg)):
            rows += zip([limb.get(k) for k in ("start", "mid", "end", "ball")], names) if limb else []
        for finger, chain in ((det["fingers"][side] or {}).get("anim_joints") or {}).items():
            if finger in ("Thumb", "Index", "Middle", "Ring", "Pinky"):
                rows += [(j, ("{}Finger{}" if is_as else "{}_{:02d}").format(finger, i + 1)) for i, j in enumerate(chain)]
        out.update({j: "{}_{}".format(name, side) for j, name in rows if j})
    return out


def generate_standard_mapping(
    records=None,
    preset=PRESET_STANDARD,
    include_namespace=False,
    namespace=DEFAULT_AS_NAMESPACE,
):
    """Build an automatic {old_maya_name: new_name} mapping for MMD skeletons.

    Supports two target conventions:
      - `standard`: Traditional Maya English (`Hips`, `Spine`, `UpperArm_L`, `Thigh_L`, ...)
      - `advanced_skeleton`: Advanced Skeleton biped/NameMatcher (`Root_M`, `Spine1_M`,
        `Shoulder_L`, `ShoulderPart1_L`, `Hip_L`, `ThumbFinger1_L`, ...)

    Skin-weight aware: automatically assigns active leg names to the actually-skinned
    leg chain (e.g. MMD D-bones `hidariashiD` when skinned, or regular `hidariashi`).
    """
    if records is None:
        records = extract_scene_bones()

    is_as = (preset == PRESET_ADV_SKEL)
    exact_map = _AS_NAMAE_EXACT_MAP if is_as else _NAMAE_EXACT_MAP
    romaji_map = _AS_ROMAJI_EXACT_MAP if is_as else _ROMAJI_EXACT_MAP
    ns_clean = _sanitize_namespace(namespace) if (is_as and include_namespace) else ""

    by_namae = {_normalize_jp_digits(r["namae"]): r for r in records if r["namae"]}
    by_sn = {model_name(r): r for r in records}

    # Decide whether D-bones are the skinned leg bones (works with or without `.namae`)
    d_leg_skinned = any(
        by_namae.get(k, {}).get("skinned", False)
        for k in ("左足D", "右足D", "左ひざD", "右ひざD", "左足首D", "右足首D")
    ) or any(
        by_sn.get(k, {}).get("skinned", False)
        for k in ("hidariashiD", "migiashiD", "hidarihizaD", "migihizaD", "hidariashikubiD", "migiashikubiD")
    )

    leg_map = {}
    romaji_leg_map = {}
    if is_as:
        if d_leg_skinned:
            leg_map.update(
                {
                    "左足D": "Hip_L",
                    "右足D": "Hip_R",
                    "左ひざD": "Knee_L",
                    "右ひざD": "Knee_R",
                    "左足首D": "Ankle_L",
                    "右足首D": "Ankle_R",
                    "左足先EX": "Toes_L",
                    "右足先EX": "Toes_R",
                    "左足": "Hip_MMD_L",
                    "右足": "Hip_MMD_R",
                    "左ひざ": "Knee_MMD_L",
                    "右ひざ": "Knee_MMD_R",
                    "左足首": "Ankle_MMD_L",
                    "右足首": "Ankle_MMD_R",
                    "左つま先": "Toes_MMD_L",
                    "右つま先": "Toes_MMD_R",
                }
            )
            romaji_leg_map.update(
                {
                    "hidariashiD": "Hip_L",
                    "migiashiD": "Hip_R",
                    "hidarihizaD": "Knee_L",
                    "migihizaD": "Knee_R",
                    "hidariashikubiD": "Ankle_L",
                    "migiashikubiD": "Ankle_R",
                    "hidariashisakiEX": "Toes_L",
                    "migiashisakiEX": "Toes_R",
                    "hidariashi": "Hip_MMD_L",
                    "migiashi": "Hip_MMD_R",
                    "hidarihiza": "Knee_MMD_L",
                    "migihiza": "Knee_MMD_R",
                    "hidariashikubi": "Ankle_MMD_L",
                    "migiashikubi": "Ankle_MMD_R",
                    "hidaritsumasaki": "Toes_MMD_L",
                    "migitsumasaki": "Toes_MMD_R",
                }
            )
        else:
            leg_map.update(
                {
                    "左足": "Hip_L",
                    "右足": "Hip_R",
                    "左ひざ": "Knee_L",
                    "右ひざ": "Knee_R",
                    "左足首": "Ankle_L",
                    "右足首": "Ankle_R",
                    "左つま先": "Toes_L",
                    "右つま先": "Toes_R",
                }
            )
            romaji_leg_map.update(
                {
                    "hidariashi": "Hip_L",
                    "migiashi": "Hip_R",
                    "hidarihiza": "Knee_L",
                    "migihiza": "Knee_R",
                    "hidariashikubi": "Ankle_L",
                    "migiashikubi": "Ankle_R",
                    "hidaritsumasaki": "Toes_L",
                    "migitsumasaki": "Toes_R",
                }
            )
    else:
        if d_leg_skinned:
            leg_map.update(
                {
                    "左足D": "Thigh_L",
                    "右足D": "Thigh_R",
                    "左ひざD": "Calf_L",
                    "右ひざD": "Calf_R",
                    "左足首D": "Foot_L",
                    "右足首D": "Foot_R",
                    "左足先EX": "Toe_L",
                    "右足先EX": "Toe_R",
                    "左足": "Thigh_MMD_L",
                    "右足": "Thigh_MMD_R",
                    "左ひざ": "Calf_MMD_L",
                    "右ひざ": "Calf_MMD_R",
                    "左足首": "Foot_MMD_L",
                    "右足首": "Foot_MMD_R",
                    "左つま先": "Toe_MMD_L",
                    "右つま先": "Toe_MMD_R",
                }
            )
            romaji_leg_map.update(
                {
                    "hidariashiD": "Thigh_L",
                    "migiashiD": "Thigh_R",
                    "hidarihizaD": "Calf_L",
                    "migihizaD": "Calf_R",
                    "hidariashikubiD": "Foot_L",
                    "migiashikubiD": "Foot_R",
                    "hidariashisakiEX": "Toe_L",
                    "migiashisakiEX": "Toe_R",
                    "hidariashi": "Thigh_MMD_L",
                    "migiashi": "Thigh_MMD_R",
                    "hidarihiza": "Calf_MMD_L",
                    "migihiza": "Calf_MMD_R",
                    "hidariashikubi": "Foot_MMD_L",
                    "migiashikubi": "Foot_MMD_R",
                    "hidaritsumasaki": "Toe_MMD_L",
                    "migitsumasaki": "Toe_MMD_R",
                }
            )
        else:
            leg_map.update(
                {
                    "左足": "Thigh_L",
                    "右足": "Thigh_R",
                    "左ひざ": "Calf_L",
                    "右ひざ": "Calf_R",
                    "左足首": "Foot_L",
                    "右足首": "Foot_R",
                    "左つま先": "Toe_L",
                    "右つま先": "Toe_R",
                }
            )
            romaji_leg_map.update(
                {
                    "hidariashi": "Thigh_L",
                    "migiashi": "Thigh_R",
                    "hidarihiza": "Calf_L",
                    "migihiza": "Calf_R",
                    "hidariashikubi": "Foot_L",
                    "migiashikubi": "Foot_R",
                    "hidaritsumasaki": "Toe_L",
                    "migitsumasaki": "Toe_R",
                }
            )

    mapping = {}
    used_targets = set()
    shaped = {} if any(r["namae"] for r in records) else _names_by_shape(is_as)

    for r in records:
        old = r["maya_name"]
        old_sn = model_name(r)
        nn = _normalize_jp_digits(r["namae"])
        cand = ""

        if nn in leg_map:
            cand = leg_map[nn]
        elif nn in exact_map:
            cand = exact_map[nn]
        elif nn:
            cand = _suggest_pattern_name(old_sn, nn)
        if not cand and old_sn in romaji_leg_map:
            cand = romaji_leg_map[old_sn]
        if not cand and old_sn in romaji_map:
            cand = romaji_map[old_sn]
        if not cand and is_as and old_sn.startswith("mixamorig_"):
            stripped = old_sn[len("mixamorig_"):]
            if stripped in romaji_map:
                cand = romaji_map[stripped]
        cand = shaped.get(r["long"]) or cand

        if not cand:
            continue

        cand = _sanitize_maya_name(cand)
        final = cand
        n = 1
        while final in used_targets:
            final = f"{cand}_{n:02d}"
            n += 1
        used_targets.add(final)

        target = f"{ns_clean}:{final}" if ns_clean else final
        if target == old or (not ns_clean and final == old_sn):
            continue
        mapping[old] = target

    return mapping


def generate_advanced_skeleton_mapping(
    records=None,
    include_namespace=True,
    namespace=DEFAULT_AS_NAMESPACE,
):
    """Shortcut for Advanced Skeleton biped/NameMatcher bone mapping."""
    return generate_standard_mapping(
        records=records,
        preset=PRESET_ADV_SKEL,
        include_namespace=include_namespace,
        namespace=namespace,
    )


_SECONDARY_SKIP_KEYWORDS = (
    "髪", "发", "ヘア", "hair", "bang", "ahoge", "pony", "twin", "braid",
    "スカート", "裙", "skirt", "dress", "ribbon", "リボン", "带", "紐",
    "マント", "cape", "cloak", "coat", "外套", "collar", "袖", "sleeve",
    "胸", "乳", "breast", "boob", "bust", "oppai",
    "耳", "ear", "tail", "尻尾", "しっぽ", "wing", "羽", "horn", "角",
    "tie", "ネクタイ", "领带", "scarf", "マフラー", "belt", "ベルト",
    "lace", "frill", "bead", "珠", "ring", "环", "chain", "鎖",
    "sword", "刀", "weapon", "prop", "bag", "hat", "帽", "glass", "眼鏡",
    "sleeve", "glove", "button", "扣", "ornament", "坠", "strap",
)


def _is_core_candidate_bone(rec):
    """Return True if a joint looks like a core body/limb/finger/head/eye bone (excludes hair/cloth spam)."""
    nn = _normalize_jp_digits(rec.get("namae") or "")
    sn = rec.get("short_name") or short_name(rec.get("maya_name") or "")
    sn_low = sn.lower()

    # Exact known core / leg / IK / AS bones are ALWAYS included
    if nn in _AS_NAMAE_EXACT_MAP or nn in _NAMAE_EXACT_MAP:
        return True
    if any(nn in pair for pair in _DBONE_LEG_PAIRS):
        return True
    if sn in _AS_ROMAJI_EXACT_MAP or sn in _ROMAJI_EXACT_MAP:
        return True

    # Already-named AS / Maya core bones
    core_tokens = (
        "root", "pelvis", "hip", "spine", "chest", "neck", "head", "jaw", "eye",
        "scapula", "clavicle", "shoulder", "arm", "elbow", "wrist", "hand",
        "thumb", "index", "middle", "ring", "pinky", "finger",
        "thigh", "knee", "calf", "ankle", "foot", "toe", "ball",
        "koshi", "kahanshin", "jouhanshin", "kubi", "atama", "kata", "ude",
        "hiji", "tekubi", "ashi", "hiza", "tsumasaki", "yubi", "me",
        "腰", "上半身", "下半身", "首", "頭", "目", "肩", "腕", "ひじ", "肘",
        "手", "指", "足", "ひざ", "膝", "つま先", "顎", "あご",
    )
    combined = (nn + " " + sn_low).lower()
    if any(sk in combined for sk in _SECONDARY_SKIP_KEYWORDS):
        return False
    if any(tok in combined for tok in core_tokens):
        return True

    # Keep shallow structural roots (depth <= 4) just in case of unusual naming
    depth = (rec.get("long") or "").count("|")
    return depth <= 4


def _one_per_line(rows):
    """JSON with one bone per line: about half as long as indented JSON, so big characters fit into an AI chat."""
    return "[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]"


def prompt_records(records, preset=PRESET_STANDARD, include_secondary=False):
    """The bones an AI is asked to name.

    For Advanced Skeleton core-only mode, filter out 300+ hair/skirt/cloth joints so
    the AI never hits output token limits or truncates critical _R / finger bones.
    """
    if preset == PRESET_ADV_SKEL and not include_secondary:
        filtered = [r for r in records if _is_core_candidate_bone(r)]
        if len(filtered) >= 12:
            return filtered
    return records


def build_ai_prompt_payload(
    records=None,
    only_non_standard=False,
    preset=PRESET_STANDARD,
    include_namespace=False,
    include_secondary=False,
    namespace=DEFAULT_AS_NAMESPACE,
):
    """Build a ready-to-send prompt + compact JSON for an AI/Agent to standardize bone names."""
    if records is None:
        records = extract_scene_bones()

    selected_records = prompt_records(records, preset, include_secondary)
    skipped_secondary = len(records) - len(selected_records)

    bone_list = []
    for r in selected_records:
        bone_list.append(
            {
                "name": r["maya_name"],
                "orig": r["namae"],
                "parent": r["parent"],
                "skinned": r["skinned"],
                "pos": r["pos"],
            }
        )

    if preset == PRESET_ADV_SKEL:
        ns_clean = _sanitize_namespace(namespace) if include_namespace else ""
        ns_prefix = (ns_clean + ":") if ns_clean else ""
        ns_rule = (
            f"- Prefix EVERY target name with `{ns_prefix}` (e.g. `\"{ns_prefix}Root_M\"`) so the character skeleton "
            "stays isolated from Advanced Skeleton's FitSkeleton/DeformationSystem without name collisions."
            if ns_prefix
            else "- Output clean base joint names without namespace prefix (e.g. `\"Root_M\"`). "
                 "The toolbox automatically moves all joints into `NameMatcher:` on apply."
        )
        sec_rule = (
            "- Secondary bones (hair, skirt, breast, ribbon, coat, accessories): translate into clean ASCII names "
            f"like `{ns_prefix}HairBangs_01_L`, `{ns_prefix}SkirtFront_01_R`, `{ns_prefix}Breast_L` with unique numbering."
            if include_secondary
            else f"- Core-only mode ({skipped_secondary} secondary hair/cloth bones already filtered out): "
                 "return ONLY the core body/eye/arm/twist/finger/leg bones + unskinned duplicate leg renames. "
                 "NEVER truncate or write `...` — output every required Left (`_L`) AND Right (`_R`) joint completely!"
        )
        prompt = (
            "<task>\n"
            "Map the Maya character skeleton joints in <input_data> to exact Advanced Skeleton `biped.ma` / NameMatcher joint names.\n"
            "</task>\n\n"
            "<rules>\n"
            "1. Output ONLY one valid JSON object mapping `{\"old_maya_name\": \"New_AS_Name\"}`. No commentary, no omissions, no ellipsis (`...`).\n"
            f"2. {ns_rule.lstrip('- ')}\n"
            "3. Every target value must be unique, ASCII `[A-Za-z0-9_]` (plus optional namespace `:`), with no leading digit.\n"
            "4. Side convention — match world X (`pos[0]`) and name cues strictly:\n"
            "   - Character Left (+X, 左, hidari, L) -> `_L`\n"
            "   - Character Right (-X, 右, migi, R) -> `_R`\n"
            "   - Centerline (X ≈ 0) -> `_M`\n"
            "   - BOTH `_L` and `_R` limbs and fingers MUST be mapped completely (Advanced Skeleton FitSkeleton snaps to `_R`).\n"
            "5. Duplicate skinned vs unskinned leg chains (e.g. MMD D-bones `左足D`/`右足D`/`左ひざD`/`左足首D`/`左足先EX`):\n"
            "   - Inspect `\"skinned\": true`. Assign "
            f"`{ns_prefix}Hip_L/R`, `{ns_prefix}Knee_L/R`, `{ns_prefix}Ankle_L/R`, `{ns_prefix}Toes_L/R` to the actively skinned leg chain.\n"
            f"   - Rename unskinned duplicate leg bones to `{ns_prefix}Hip_MMD_L/R`, `{ns_prefix}Knee_MMD_L/R`, `{ns_prefix}Ankle_MMD_L/R`, `{ns_prefix}Toes_MMD_L/R`.\n"
            f"6. {sec_rule.lstrip('- ')}\n"
            "7. If a bone is unknown or has no matching slot, omit it rather than inventing an invalid Advanced Skeleton name.\n"
            "</rules>\n\n"
            "<target_names>\n"
            f"- Center (_M): 腰/koshi -> {ns_prefix}Root_M | 下半身/kahanshin -> {ns_prefix}Pelvis_M | 上半身/jouhanshin -> {ns_prefix}Spine1_M | "
            f"上半身1 -> {ns_prefix}SpineMid_M | 上半身2 -> {ns_prefix}Chest_M | 首 -> {ns_prefix}Neck_M | 頭 -> {ns_prefix}Head_M | 顎/jaw -> {ns_prefix}Jaw_M\n"
            f"- Eyes: 左目/右目 -> {ns_prefix}Eye_L / {ns_prefix}Eye_R | 両目 -> {ns_prefix}EyesMaster_M\n"
            f"- Arms + Twist: 肩 -> {ns_prefix}Scapula_L/R | 腕 -> {ns_prefix}Shoulder_L/R | 腕捩 -> {ns_prefix}ShoulderPart1_L/R | "
            f"ひじ -> {ns_prefix}Elbow_L/R | 手捩 -> {ns_prefix}ElbowPart1_L/R | 手首 -> {ns_prefix}Wrist_L/R\n"
            f"- Fingers (_L and _R): 親指0..2 -> {ns_prefix}ThumbFinger1..3_L/R | 人指1..3 -> {ns_prefix}IndexFinger1..3_L/R | "
            f"中指1..3 -> {ns_prefix}MiddleFinger1..3_L/R | 薬指1..3 -> {ns_prefix}RingFinger1..3_L/R | 小指1..3 -> {ns_prefix}PinkyFinger1..3_L/R\n"
            f"- Legs (skinned chain, _L and _R): 足(D) -> {ns_prefix}Hip_L/R | ひざ(D) -> {ns_prefix}Knee_L/R | "
            f"足首(D) -> {ns_prefix}Ankle_L/R | つま先/足先EX -> {ns_prefix}Toes_L/R\n"
            f"- MMD Roots: 全ての親 -> {ns_prefix}RootAll_M | センター -> {ns_prefix}Center_M | グルーブ -> {ns_prefix}Groove_M\n"
            "</target_names>\n\n"
            "<examples>\n"
            "<example>\n"
            "<input>\n"
            '[{"name": "b_leg_l", "orig": "左足", "parent": "kahanshin", "skinned": false, "pos": [9.0, 82.0, 0.0]}, '
            '{"name": "b_leg_l_d", "orig": "左足D", "parent": "kahanshin", "skinned": true, "pos": [9.0, 82.0, 0.0]}, '
            '{"name": "b_hand_r", "orig": "右手首", "parent": "b_elbow_r", "skinned": true, "pos": [-30.0, 118.0, 0.0]}]\n'
            "</input>\n"
            "<output>\n"
            f'{{"b_leg_l": "{ns_prefix}Hip_MMD_L", "b_leg_l_d": "{ns_prefix}Hip_L", "b_hand_r": "{ns_prefix}Wrist_R"}}\n'
            "</output>\n"
            "</example>\n"
            "</examples>\n\n"
            "<verification>\n"
            "Before emitting JSON, verify:\n"
            "- Every key exists verbatim as a `name` in <input_data>.\n"
            "- No duplicate target values exist.\n"
            "- `_L` matches +X and `_R` matches -X across both arms, fingers, and legs.\n"
            "</verification>\n\n"
            "<input_data>\n"
            + _one_per_line(bone_list)
            + "\n</input_data>"
        )
        return prompt, bone_list

    prompt = (
        "<task>\n"
        "Rename the character skeleton joints in <input_data> into clean, standard English Maya rig bone names.\n"
        "</task>\n\n"
        "<rules>\n"
        "1. Output ONLY one valid JSON object: `{\"old_maya_name\": \"New_Standard_Name\"}`. No commentary, no omissions.\n"
        "2. Use ASCII alphanumeric + underscore `[A-Za-z0-9_]` only; every target value must be unique with no leading digit.\n"
        "3. Side convention: Character Left (+X, 左/hidari) -> `_L`, Character Right (-X, 右/migi) -> `_R`.\n"
        "4. Inspect `\"skinned\": true`. Assign `Thigh_L/R`, `Calf_L/R`, `Foot_L/R`, `Toe_L/R` to the actively skinned leg chain "
        "(e.g. `*D` / `*EX` bones), and name unskinned duplicate helper leg bones `Thigh_MMD_L/R`, `Calf_MMD_L/R`, etc.\n"
        "5. Omit unknown joints or map secondary joints cleanly (e.g. `HairBangs_01_L`, `SkirtFront_01_R`) without colliding with core names.\n"
        "</rules>\n\n"
        "<target_names>\n"
        "Root, Center, Groove, Hips, Pelvis, Spine, Spine1, Chest, Neck, Head, Jaw, Eye_L/R, "
        "Clavicle_L/R, UpperArm_L/R, UpperArmTwist_L/R, LowerArm_L/R, LowerArmTwist_L/R, Hand_L/R, "
        "Thumb_01..03_L/R, Index_01..03_L/R, Middle_01..03_L/R, Ring_01..03_L/R, Pinky_01..03_L/R, "
        "Thigh_L/R, Calf_L/R, Foot_L/R, Toe_L/R\n"
        "</target_names>\n\n"
        "<examples>\n"
        "<example>\n"
        "<input>\n"
        '[{"name": "hidariashi", "orig": "左足", "parent": "kahanshin", "skinned": false, "pos": [9.0, 82.0, 0.0]}, '
        '{"name": "hidariashiD", "orig": "左足D", "parent": "kahanshin", "skinned": true, "pos": [9.0, 82.0, 0.0]}, '
        '{"name": "migitekubi", "orig": "右手首", "parent": "migihiji", "skinned": true, "pos": [-30.0, 118.0, 0.0]}]\n'
        "</input>\n"
        "<output>\n"
        '{"hidariashi": "Thigh_MMD_L", "hidariashiD": "Thigh_L", "migitekubi": "Hand_R"}\n'
        "</output>\n"
        "</example>\n"
        "</examples>\n\n"
        "<verification>\n"
        "Before emitting JSON, verify every target name is unique, ASCII-only, and `_L`/`_R` signs match `pos[0]`.\n"
        "</verification>\n\n"
        "<input_data>\n"
        + _one_per_line(bone_list)
        + "\n</input_data>"
    )
    return prompt, bone_list


def parse_mapping_json(raw_text):
    """Parse an AI response or JSON string into `{old_name: new_name}` dict.

    Tolerates markdown code fences (```json ... ```) around the JSON object,
    and preserves explicit namespace prefixes like `NameMatcher:Root_M`.
    """
    text = (raw_text or "").strip()
    if not text:
        raise RuntimeError("Mapping JSON is empty.")

    # Strip markdown ```json ... ``` wrapper if pasted from chat
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]

    data = json.loads(text)
    if not isinstance(data, dict):
        raise RuntimeError("JSON must be an object mapping {\"old_name\": \"new_name\"}.")

    return _clean_mapping(data)


def _clean_mapping(data):
    cleaned = {}
    for k, v in data.items():
        if not isinstance(k, str) or not isinstance(v, str):
            continue
        k = k.strip()
        ns, leaf = _split_target_name(v)
        target = _format_target_name(ns, leaf)
        if k and target and k != target:
            cleaned[k] = target
    return cleaned


def read_ai_answer(raw_text):
    """({old: new}, complete) from whatever was copied from an AI chat.

    A chat cuts long answers off, or gives them in several blocks: every whole pair counts.
    """
    pairs = {}
    for old, new in re.findall(r'"((?:[^"\\]|\\.)+)"\s*:\s*"((?:[^"\\]|\\.)*)"', raw_text or ""):
        try:
            pairs[json.loads('"' + old + '"')] = json.loads('"' + new + '"')
        except ValueError:
            pass
    names = _clean_mapping(pairs)
    text = (raw_text or "").strip()
    try:
        names.update(parse_mapping_json(text))
        return names, True
    except (RuntimeError, ValueError):
        # Several whole blocks are fine as well; an answer that stops in the middle leaves one open.
        return names, text.count("{") == text.count("}")


def _update_expressions_for_renames(rename_pairs):
    """Update Maya expression scripts cleanly when referenced joints are renamed."""
    if not rename_pairs:
        return 0
    # Build single-pass regex over exact identifier boundaries
    sorted_old = sorted(rename_pairs.keys(), key=len, reverse=True)
    pattern = re.compile(
        r"(?<![A-Za-z0-9_])(" + "|".join(re.escape(k) for k in sorted_old) + r")(?=\.)"
    )
    updated = 0
    for expr in cmds.ls(type="expression") or []:
        try:
            script = cmds.expression(expr, q=True, s=True) or ""
            new_script = pattern.sub(lambda m: rename_pairs[m.group(1)], script)
            if new_script != script:
                cmds.expression(expr, e=True, s=new_script)
                updated += 1
        except Exception:
            pass
    return updated


def _controls(ctrl, joint):
    if not cmds.objExists(ctrl):
        return False
    ties = cmds.listConnections(ctrl, source=False, type="constraint") or []
    driven = cmds.ls(cmds.listConnections(ties, source=False, type="joint") or [], long=True) if ties else []
    return cmds.ls(joint, long=True)[0] in driven


@undoable
@character.renaming()
def apply_bone_mapping(
    mapping,
    update_expressions=True,
    rename_matching_controls=True,
    target_namespace=None,
    move_unmapped_to_namespace=False,
    exact_names=False,
):
    """Safely rename joints bottom-up according to `{old_name: new_name}`.

    Supports explicit namespace targets (e.g. `NameMatcher:Root_M` or `:koshi`) as
    well as bulk moving the character skeleton into `target_namespace` (for
    Advanced Skeleton NameMatcher isolation).
    Preserves `.mmdOrigName` and `.mmdOrigNamespace` on every touched joint so
    original names and namespaces can be restored anytime.
    Never modifies skinCluster weights or joint orientations.
    `exact_names`: the new names were Maya names before, so they are not tidied ("a__1" stays).
    """
    target_ns_clean = _sanitize_namespace(target_namespace) if target_namespace else None
    if not mapping and not (target_ns_clean and move_unmapped_to_namespace):
        raise RuntimeError("No bone renames to apply.")

    all_joints = character.scan_joints()
    shared = {leaf_name(j) for j in set(cmds.ls(type="joint", long=True) or []) - set(all_joints)}
    # Sort deepest DAG paths first so renaming children never invalidates parent paths
    all_joints.sort(key=lambda n: n.count("|"), reverse=True)

    # First pass: resolve joints to rename. Referenced or locked nodes cannot be renamed;
    # filtering them out up-front prevents a half-finished rename that would leave
    # joints stuck with temporary `__rt_tmp_rename_N__` names.
    plan = []
    blocked = []
    for j_long in all_joints:
        leaf = leaf_name(j_long)
        sn = short_name(j_long)
        cur_ns = namespace_of(j_long)

        raw_target = None
        if mapping:
            if leaf in mapping:
                raw_target = mapping[leaf]
            elif sn in mapping:
                raw_target = mapping[sn]

        if raw_target is not None:
            explicit_ns, new_leaf = _split_target_name(raw_target)
            if exact_names:
                new_leaf = raw_target.rsplit(":", 1)[-1]
            if explicit_ns is not None:
                dst_ns = explicit_ns
            elif target_ns_clean is not None:
                dst_ns = target_ns_clean
            else:
                dst_ns = cur_ns
        elif target_ns_clean and move_unmapped_to_namespace and not _is_internal_rig_joint(j_long):
            dst_ns = target_ns_clean
            new_leaf = sn
        else:
            continue

        if dst_ns == cur_ns and new_leaf == sn:
            continue

        if is_referenced(j_long):
            blocked.append((leaf, "referenced"))
            continue
        try:
            if cmds.lockNode(j_long, q=True, lock=True)[0]:
                blocked.append((leaf, "locked node"))
                continue
        except Exception:
            pass
        plan.append((j_long, leaf, sn, cur_ns, dst_ns, new_leaf))

    if not plan:
        if blocked:
            raise RuntimeError(
                "All matching joints are referenced or locked and cannot be renamed: {}".format(
                    ", ".join(n for n, _ in blocked[:10])
                )
            )
        raise RuntimeError("None of the source bone names in the mapping exist in the current scene.")

    # Ensure every destination namespace exists before renaming
    for ns in sorted({d for _, _, _, _, d, _ in plan if d}):
        if not cmds.namespace(exists=":" + ns):
            cmds.namespace(add=":" + ns)

    # Save original Maya name & namespace attributes BEFORE renaming
    for j_long, _leaf, sn, cur_ns, _dst_ns, _new_leaf in plan:
        if not cmds.attributeQuery("mmdOrigName", node=j_long, exists=True):
            try:
                cmds.addAttr(j_long, longName="mmdOrigName", dataType="string")
                cmds.setAttr(j_long + ".mmdOrigName", sn, type="string")
            except Exception:
                pass
        if not cmds.attributeQuery("mmdOrigNamespace", node=j_long, exists=True):
            try:
                cmds.addAttr(j_long, longName="mmdOrigNamespace", dataType="string")
                cmds.setAttr(j_long + ".mmdOrigNamespace", cur_ns, type="string")
            except Exception:
                pass

    # Two-phase rename (old -> unique tmp -> final) prevents swap collisions (e.g. A->B, B->A).
    # Leading `:` guarantees absolute namespace placement (never nested under current namespace).
    temp_handles = []
    for idx, (j_long, old_leaf, old_sn, _cur_ns, dst_ns, new_leaf) in enumerate(plan):
        dst_prefix = f":{dst_ns}:" if dst_ns else ":"
        tmp_name = f"{dst_prefix}__rt_tmp_rename_{idx}__"
        actual_tmp = cmds.rename(j_long, tmp_name)
        temp_handles.append((actual_tmp, dst_prefix, old_leaf, old_sn, new_leaf))

    applied_pairs = {}
    renamed_ctrls = 0
    for tmp_name, dst_prefix, old_leaf, old_sn, new_leaf in temp_handles:
        resolved = cmds.ls(tmp_name, long=True) or [tmp_name]
        actual = cmds.rename(resolved[0], dst_prefix + new_leaf)
        actual_leaf = leaf_name(actual)
        actual_sn = short_name(actual)
        applied_pairs[old_leaf] = actual_leaf

        if rename_matching_controls and old_sn != actual_sn:
            old_ctrl = old_sn + "_ctrl"
            old_off = old_sn + "_ctrl_offset"
            if old_leaf in shared and not _controls(old_ctrl, actual):
                continue  # the control of another character's bone with the same name
            if cmds.objExists(old_ctrl) and not cmds.objExists(actual_sn + "_ctrl"):
                try:
                    cmds.rename(old_ctrl, actual_sn + "_ctrl")
                    renamed_ctrls += 1
                except Exception:
                    pass
            if cmds.objExists(old_off) and not cmds.objExists(actual_sn + "_ctrl_offset"):
                try:
                    cmds.rename(old_off, actual_sn + "_ctrl_offset")
                except Exception:
                    pass

    updated_exprs = 0
    if update_expressions:
        # Maya already rewrites direct attribute references in expressions when a node
        # is renamed. Only text references to names that no longer exist (e.g. inside
        # getAttr strings) still need patching. Skipping names that now belong to
        # another node prevents double-renaming in swap cases (A->B, B->A).
        stale_pairs = {
            old: new for old, new in applied_pairs.items()
            if not cmds.ls(old) and not cmds.ls("*:" + old)
        }
        updated_exprs = _update_expressions_for_renames(stale_pairs)

    return {
        "renamed_joints": len(applied_pairs),
        "renamed_controls": renamed_ctrls,
        "updated_expressions": updated_exprs,
        "pairs": applied_pairs,
        "blocked": blocked,
    }


@undoable
def restore_original_bone_names():
    """Restore all joints that have `.mmdOrigName` back to their original MMD names & namespaces."""
    all_joints = character.scan_joints()
    mapping = {}
    touched_ns = set()
    for j in all_joints:
        if cmds.attributeQuery("mmdOrigName", node=j, exists=True):
            orig = cmds.getAttr(j + ".mmdOrigName") or ""
            cur_leaf = leaf_name(j)
            cur_sn = short_name(j)
            cur_ns = namespace_of(j)
            if cmds.attributeQuery("mmdOrigNamespace", node=j, exists=True):
                orig_ns = cmds.getAttr(j + ".mmdOrigNamespace") or ""
            else:
                orig_ns = cur_ns
            if orig and (orig != cur_sn or orig_ns != cur_ns):
                mapping[cur_leaf] = f"{orig_ns}:{orig}" if orig_ns else f":{orig}"
                if cur_ns and cur_ns != orig_ns:
                    touched_ns.add(cur_ns)
    if not mapping:
        raise RuntimeError("No renamed joints with saved original names (.mmdOrigName) found.")
    res = apply_bone_mapping(mapping, update_expressions=True, rename_matching_controls=True, exact_names=True)

    # Clean up now-empty namespaces (e.g. NameMatcher) if nothing else remains in them
    for ns in sorted(touched_ns, key=len, reverse=True):
        try:
            full_ns = ":" + ns
            if cmds.namespace(exists=full_ns):
                contents = cmds.namespaceInfo(full_ns, listNamespace=True) or []
                if not contents:
                    cmds.namespace(removeNamespace=full_ns)
        except Exception:
            pass
    return res


# =============================================================================
# Safe MMD D-Bone, Duplicate Leg/IK & Conflicting Expression Cleanup
# =============================================================================
CLEANUP_MODE_KEEP_SKINNED = "keep_skinned"
CLEANUP_MODE_MERGE_DBONE = "merge_dbone_to_regular"
CLEANUP_MODE_EXPRESSIONS_ONLY = "expressions_only"

# Tokens identifying MMD body/arm-twist/helper/eye expressions that fight FK/IK or Advanced Skeleton
_CONFLICTING_EXPR_TOKENS = (
    # Leg D-bone / cancel
    "hidariashiD", "migiashiD", "hidarihizaD", "migihizaD",
    "hidariashikubiD", "migiashikubiD", "hidariashisakiEX", "migiashisakiEX",
    "koshikyanseru", "HipCancel",
    # Arm / forearm / wrist twist (main cause of candy-wrapper arm/wrist pinching under IK/AS)
    "udemojiri", "temojiri", "udenejiri", "tenejiri", "nejiri",
    "ShoulderPart", "ElbowPart", "UpperArmTwist", "LowerArmTwist",
    "WristHelper", "WristTwist", "HandTwist", "ForearmTwist",
    "腕捩", "手捩", "手首補助", "手首補", "手腕辅助", "前臂扭", "上臂扭",
    # Elbow / knee / shoulder helpers (Euler *0.5 expressions gimbal-flip under IK!)
    "hijihojo", "ElbowHelper", "Elbow_B", "Elbow_F", "Elbow_Back", "Elbow_Front",
    "hiji_B", "hiji_F", "Knee_B", "Knee_F", "Knee_Back", "Knee_Front", "hiza_B", "hiza_F",
    "kataC", "kataP", "ScapulaC", "ClavicleC",
    "ScapulaHelper", "ClavicleHelper", "肩C", "肩P", "肩辅", "ひじ補助", "肘辅助",
    # Eye follow (conflicts with Eye Aim / AS AimEye)
    "hidarime", "migime", "ryoume", "Eye_L", "Eye_R", "EyesMaster",
)

# Multi-segment arm/forearm twist sub-bones -> primary twist bone (or main limb bone fallback)
# Consolidating Part2..4 onto Part1 (or Elbow/Shoulder) prevents frozen dead twist bones
# right next to the wrist when building Advanced Skeleton or FK/IK rigs.
_ARM_TWIST_SUB_GROUPS = (
    # (side, sub_namae_list, sub_short_list, primary_namae, primary_short_cands, fallback_namae, fallback_short_cands)
    (
        "L",
        ("左手捩1", "左手捩2", "左手捩3"),
        ("ElbowPart2_L", "ElbowPart3_L", "ElbowPart4_L",
         "LowerArmTwist1_L", "LowerArmTwist2_L", "LowerArmTwist3_L"),
        "左手捩",
        ("ElbowPart1_L", "LowerArmTwist_L", "hidaritemojiri"),
        "左ひじ",
        ("Elbow_L", "LowerArm_L", "hidarihiji"),
    ),
    (
        "R",
        ("右手捩1", "右手捩2", "右手捩3"),
        ("ElbowPart2_R", "ElbowPart3_R", "ElbowPart4_R",
         "LowerArmTwist1_R", "LowerArmTwist2_R", "LowerArmTwist3_R"),
        "右手捩",
        ("ElbowPart1_R", "LowerArmTwist_R", "migitemojiri"),
        "右ひじ",
        ("Elbow_R", "LowerArm_R", "migihiji"),
    ),
    (
        "L",
        ("左腕捩1", "左腕捩2", "左腕捩3"),
        ("ShoulderPart2_L", "ShoulderPart3_L", "ShoulderPart4_L",
         "UpperArmTwist1_L", "UpperArmTwist2_L", "UpperArmTwist3_L"),
        "左腕捩",
        ("ShoulderPart1_L", "UpperArmTwist_L", "hidariudemojiri"),
        "左腕",
        ("Shoulder_L", "UpperArm_L", "hidariude"),
    ),
    (
        "R",
        ("右腕捩1", "右腕捩2", "右腕捩3"),
        ("ShoulderPart2_R", "ShoulderPart3_R", "ShoulderPart4_R",
         "UpperArmTwist1_R", "UpperArmTwist2_R", "UpperArmTwist3_R"),
        "右腕捩",
        ("ShoulderPart1_R", "UpperArmTwist_R", "migiudemojiri"),
        "右腕",
        ("Shoulder_R", "UpperArm_R", "migiude"),
    ),
)

_CORE_LIMB_DRIVER_SHORTS = {
    "shoulder_l", "shoulder_r", "shoulderpart1_l", "shoulderpart1_r",
    "elbow_l", "elbow_r", "elbowpart1_l", "elbowpart1_r",
    "wrist_l", "wrist_r", "scapula_l", "scapula_r",
    "upperarm_l", "upperarm_r", "upperarmtwist_l", "upperarmtwist_r",
    "lowerarm_l", "lowerarm_r", "lowerarmtwist_l", "lowerarmtwist_r",
    "hand_l", "hand_r", "clavicle_l", "clavicle_r",
    "hip_l", "hip_r", "knee_l", "knee_r", "ankle_l", "ankle_r",
    "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r",
    "hidariude", "migiude", "hidarihiji", "migihiji", "hidaritekubi", "migitekubi",
    "hidariudemojiri", "migiudemojiri", "hidaritemojiri", "migitemojiri",
}

_CORE_LIMB_DRIVER_NAMAE = {
    "左肩", "右肩", "左腕", "右腕", "左腕捩", "右腕捩",
    "左ひじ", "右ひじ", "左手捩", "右手捩", "左手首", "右手首",
    "左肘", "右肘", "左前臂", "右前臂", "左手腕", "右手腕",
    "左足", "右足", "左足D", "右足D", "左ひざ", "右ひざ", "左ひざD", "右ひざD",
    "左足首", "右足首", "左足首D", "右足首D",
}

_DBONE_LEG_PAIRS = (
    ("左足D", "左足"),
    ("右足D", "右足"),
    ("左ひざD", "左ひざ"),
    ("右ひざD", "右ひざ"),
    ("左足首D", "左足首"),
    ("右足首D", "右足首"),
    ("左足先EX", "左つま先"),
    ("右足先EX", "右つま先"),
)

_MMD_LEG_IK_HELPERS = {
    "左足IK",
    "右足IK",
    "左足IK親",
    "右足IK親",
    "左つま先IK",
    "右つま先IK",
    "腰キャンセル左",
    "腰キャンセル右",
}

_MMD_LEG_HELPER_ROMAJI = {
    "hidariashiIK",
    "migiashiIK",
    "hidariashiIKoya",
    "migiashiIKoya",
    "hidaritsumasakiIK",
    "migitsumasakiIK",
    "koshikyanseruhidari",
    "koshikyanserumigi",
}


def _expression_driven_joints(expr, nodes=False):
    """Return list of joint leaf names whose transform channels are driven by `expr` (including via unitConversion)."""
    driven = []
    seen = set()
    outs = cmds.listConnections(expr, s=False, d=True) or []
    queue = list(outs)
    visited = set()
    while queue:
        node = queue.pop(0)
        if node in visited or not cmds.objExists(node):
            continue
        visited.add(node)
        try:
            ntype = cmds.nodeType(node)
        except Exception:
            continue
        if ntype == "joint":
            lf = leaf_name(node)
            if lf not in seen:
                seen.add(lf)
                driven.append(cmds.ls(node, long=True)[0] if nodes else lf)
        elif ntype in ("unitConversion", "pairBlend", "multiplyDivide", "plusMinusAverage"):
            nxt = cmds.listConnections(node, s=False, d=True) or []
            queue.extend(nxt)
    return driven


def _expression_source_joints(expr, nodes=False):
    """Return list of joint leaf names whose channels feed into `expr`."""
    sources = []
    seen = set()
    ins = cmds.listConnections(expr, s=True, d=False) or []
    queue = list(ins)
    visited = set()
    while queue:
        node = queue.pop(0)
        if node in visited or not cmds.objExists(node):
            continue
        visited.add(node)
        try:
            ntype = cmds.nodeType(node)
        except Exception:
            continue
        if ntype == "joint":
            lf = leaf_name(node)
            if lf not in seen:
                seen.add(lf)
                sources.append(cmds.ls(node, long=True)[0] if nodes else lf)
        elif ntype in ("unitConversion", "pairBlend", "multiplyDivide", "plusMinusAverage"):
            prev = cmds.listConnections(node, s=True, d=False) or []
            queue.extend(prev)
    return sources


def _my_expressions():
    """Expression nodes, without those that only move the bones of another character."""
    out = cmds.ls(type="expression") or []
    if not character.active():
        return out
    ends = {e: _expression_driven_joints(e, nodes=True) or _expression_source_joints(e, nodes=True) for e in out}
    return [e for e in out if not ends[e] or any(character.owns(j) for j in ends[e])]


def _is_secondary_physics_rec(rec):
    if not rec:
        return False
    combined = (_normalize_jp_digits(rec.get("namae") or "") + " " + (rec.get("short_name") or "")).lower()
    return any(sk in combined for sk in _SECONDARY_SKIP_KEYWORDS)


def _is_core_limb_driver_rec(rec):
    if not rec:
        return False
    nn = _normalize_jp_digits(rec.get("namae") or "")
    sn_low = (rec.get("short_name") or short_name(rec.get("maya_name") or "")).lower()
    return (nn in _CORE_LIMB_DRIVER_NAMAE) or (sn_low in _CORE_LIMB_DRIVER_SHORTS)


def _is_conflicting_mmd_expression(expr, script, driven, sources, by_name, expr_tokens_low):
    """True if `expr` is an MMD body/limb/wrist/twist/helper/eye expression that fights FK/IK or AS.

    Checks tokens on expression text AND joint `.namae`/`.orig_maya_name` metadata, PLUS
    structural detection (non-secondary joint driven by a core arm/wrist/leg joint) so
    Chinese/custom/hashed (`mmd_xxxx`) wrist twist helper expressions are never missed.
    """
    extra_parts = [expr, script] + list(driven) + list(sources)
    for jn in driven + sources:
        rec = by_name.get(jn)
        if rec:
            if rec.get("namae"):
                extra_parts.append(_normalize_jp_digits(rec["namae"]))
            if rec.get("orig_maya_name"):
                extra_parts.append(rec["orig_maya_name"])
    haystack = " ".join(extra_parts).lower()
    if any(tok in haystack for tok in expr_tokens_low):
        return True

    # Structural catch: expression reads a core limb/wrist joint and drives a non-cloth/hair helper joint
    if driven and any(_is_core_limb_driver_rec(by_name.get(s)) for s in sources):
        if any(not _is_secondary_physics_rec(by_name.get(d)) for d in driven):
            return True
    return False


def _short_script(script):
    """What an expression does, in few words: an AI chat gets hundreds of them."""
    parts = ["{0}.rotate = {2:g} * {1}.rotate".format(d, s, r) for d, s, r in inherit.rotations(script)]
    return "; ".join(parts) if parts else script[:320]


def extract_cleanup_scene_data(records=None, expressions_only=False, filter_secondary=True):
    """Extract bones (with children + skin weights + current rotate) and Maya expressions for safe cleanup.

    When `filter_secondary=True` (default), strips uninvolved hair/skirt/cloth physics chains
    so AI prompts stay compact and never truncate right-side or wrist-twist entries.
    """
    if records is None:
        records = extract_scene_bones()

    by_name = {r["maya_name"]: r for r in records}
    expressions = []
    expr_involved_set = set()
    for expr in _my_expressions():
        try:
            script = (cmds.expression(expr, q=True, s=True) or "").strip()
        except Exception:
            script = ""
        driven = _expression_driven_joints(expr)
        sources = _expression_source_joints(expr)
        expr_involved_set.update(driven)
        expr_involved_set.update(sources)
        expressions.append(
            {
                "name": expr,
                "driven_joints": driven,
                "source_joints": sources,
                "snippet": _short_script(script),
            }
        )

    keep_names = set(expr_involved_set)
    for n in list(expr_involved_set):
        rec = by_name.get(n)
        if rec and rec.get("parent"):
            keep_names.add(rec["parent"])

    bones = []
    skipped_secondary = 0
    for r in records:
        if expressions_only and r["maya_name"] not in expr_involved_set:
            continue
        if (
            filter_secondary
            and not expressions_only
            and r["maya_name"] not in keep_names
            and not _is_core_candidate_bone(r)
        ):
            skipped_secondary += 1
            continue
        j_long = r["long"]
        child_jnts = cmds.listRelatives(j_long, children=True, type="joint", fullPath=True) or []
        try:
            rot = [round(v, 1) for v in cmds.getAttr(j_long + ".rotate")[0]]
        except Exception:
            rot = [0.0, 0.0, 0.0]
        bones.append(
            {
                "name": r["maya_name"],
                "orig": r["namae"],
                "parent": r["parent"],
                "children": [leaf_name(c) for c in child_jnts],
                "skinned": r["skinned"],
                "weight_sum": r["weight_sum"],
                "pos": r["pos"],
                "rotate": rot,
            }
        )

    return {"bones": bones, "expressions": expressions, "skipped_secondary": skipped_secondary}


def build_dbone_cleanup_prompt(records=None, mode=CLEANUP_MODE_KEEP_SKINNED):
    """Build an AI prompt + compact core/expression JSON for safe D-bone, twist & expression cleanup."""
    is_expr_only = (mode == CLEANUP_MODE_EXPRESSIONS_ONLY)
    data = extract_cleanup_scene_data(records, expressions_only=is_expr_only, filter_secondary=True)
    skipped_note = (
        f"({data['skipped_secondary']} uninvolved hair/skirt/cloth physics bones already filtered out for accuracy.)\n"
        if data.get("skipped_secondary")
        else ""
    )
    expr_rules = (
        "Conflicting MMD Expressions to put in `delete_expressions` (and list their `driven_joints` in `reset_rotate_bones`):\n"
        "  * Arm/Forearm/Wrist twist expressions (`udemojiri`/`temojiri`/`nejiri`/`ShoulderPart*`/`ElbowPart*`/`UpperArmTwist*`/`LowerArmTwist*`/any wrist/forearm helper driven by Elbow/Wrist) — "
        "these copy local Euler rotations and cause severe candy-wrapper wrist/arm twisting under FK/IK or Advanced Skeleton!\n"
        "  * Elbow & shoulder helper expressions (`hijihojo`/`ElbowHelper*`/`kataC`/`ScapulaC*`/`ClavicleC*`).\n"
        "  * Leg D-bone / cancel expressions (`ashiD`/`hizaD`/`ashikubiD`/`ashisakiEX`/`koshikyanseru`/`HipCancel`).\n"
        "  * Eye-follow expressions (`hidarime`/`migime`/`ryoume`/`Eye_L`/`Eye_R`/`EyesMaster`) that fight Eye Aim rigs.\n"
        "  * DO NOT delete secondary hair/skirt/cloth physics expressions unless they reference deleted bones."
    )
    twist_rule = (
        "Arm/Forearm Multi-Twist Consolidation (CRITICAL for Advanced Skeleton wrist quality!):\n"
        "  * If MMD sub-twist bones exist (`左手捩1~3`/`右手捩1~3` = `ElbowPart2..4_L/R`, `左腕捩1~3`/`右腕捩1~3` = `ShoulderPart2..4_L/R`):\n"
        "    - Transfer their skin weights in `transfer_weights` onto the primary twist bone (`ElbowPart1_L/R` or `Elbow_L/R`; `ShoulderPart1_L/R` or `Shoulder_L/R`),\n"
        "    - Reparent any kept children (sleeves/cuffs) onto that target, and put the empty sub-twist bones into `delete_bones`.\n"
        "    - This prevents `ElbowPart2..4` from freezing rigidly next to the wrist after expressions are removed!"
    )
    if is_expr_only:
        strategy_block = (
            "Strategy (`expressions_only` — Delete conflicting MMD body/twist/eye expressions ONLY, keep ALL bones):\n"
            "1. Leave `delete_bones`, `transfer_weights`, and `reparent` EMPTY (`[]` / `{}`). NEVER delete any joints!\n"
            f"2. {expr_rules}\n"
            "3. Put every joint driven by the deleted expressions into `reset_rotate_bones` (BONE2CTRL resets them bind-pose-safely)."
        )
    elif mode == CLEANUP_MODE_MERGE_DBONE:
        strategy_block = (
            "Strategy (`merge_dbone_to_regular` — Transfer D-bone & multi-twist weights then remove redundant bones + conflicting expressions):\n"
            "1. Inspect every bone's `skinned` and `weight_sum`.\n"
            "2. For every skinned MMD D-bone (`左足D`/`右足D`/`左ひざD`/`右ひざD`/`左足首D`/`右足首D`/`左足先EX`/`右足先EX`), "
            "map it in `transfer_weights` to its matching regular leg bone (e.g. `{\"hidariashiD\": \"hidariashi\"}`) so skin weights are merged safely before deletion.\n"
            "3. Put those D-bones AND unskinned MMD leg IK helper bones (`足IK`, `足IK親`, `つま先IK`, `腰キャンセル`) into `delete_bones`.\n"
            f"4. {twist_rule}\n"
            "5. If any bone in `delete_bones` has child joints that are NOT being deleted (e.g. skirt/boot/sleeve/accessory), map them in `reparent` to a kept bone.\n"
            f"6. {expr_rules}"
        )
    else:
        strategy_block = (
            "Strategy (`keep_skinned` — RECOMMENDED, 0% skin weight loss):\n"
            "1. HARD SAFETY RULE: NEVER put any bone with `\"skinned\": true` into `delete_bones` UNLESS its weights are first moved in `transfer_weights`!\n"
            "2. Check whether the D-bones (`左足D`/`右足D`/`左ひざD`/`右ひざD`/`左足首D`/`右足首D`/`左足先EX`/`右足先EX`) "
            "or the regular leg bones (`左足`/`右足`/`左ひざ`/`右ひざ`/`左足首`/`右足首`/`左つま先`/`右つま先`) carry actual skin weights (`skinned: true`).\n"
            "3. Keep the actively skinned leg chain intact. Put ONLY the unskinned duplicate leg chain + "
            "unskinned MMD leg IK/cancel helper bones (`左足IK`, `右足IK`, `左足IK親`, `右足IK親`, `左つま先IK`, `右つま先IK`, `腰キャンセル左/右`) into `delete_bones`.\n"
            f"4. {twist_rule}\n"
            "5. If any bone in `delete_bones` has child joints that are NOT being deleted (e.g. skirt/boot/sleeve/accessory), map them in `reparent` to a safe kept parent.\n"
            f"6. {expr_rules}"
        )

    prompt = (
        "<task>\n"
        "Inspect the Maya skeleton joints and expressions in <input_data> and produce a zero-weight-loss cleanup plan JSON "
        "for Advanced Skeleton / FK-IK control rigging.\n"
        f"{skipped_note}"
        "</task>\n\n"
        "<rules>\n"
        f"{strategy_block}\n"
        "- Output ONLY one valid JSON object matching <output_schema>. No prose or commentary outside JSON.\n"
        "- Every bone name and expression name MUST match a `name` verbatim from <input_data>.\n"
        "</rules>\n\n"
        "<output_schema>\n"
        "{\n"
        f'  "mode": "{mode}",\n'
        '  "transfer_weights": {"source_bone": "target_bone"},\n'
        '  "reparent": {"kept_child_bone": "safe_parent_bone"},\n'
        '  "delete_bones": ["unskinned_or_emptied_bone"],\n'
        '  "delete_expressions": ["conflicting_expr_name"],\n'
        '  "reset_rotate_bones": ["freed_joint_name"],\n'
        '  "notes": "Brief summary of what is kept vs removed"\n'
        "}\n"
        "</output_schema>\n\n"
        "<examples>\n"
        "<example>\n"
        "<input>\n"
        '{"bones": [\n'
        '  {"name": "NameMatcher:ElbowPart1_L", "orig": "左手捩", "parent": "NameMatcher:Elbow_L", "children": ["NameMatcher:ElbowPart2_L"], "skinned": true, "weight_sum": 14.2, "pos": [22.0, 125.0, 0.0], "rotate": [0.0, 0.0, 0.0]},\n'
        '  {"name": "NameMatcher:ElbowPart2_L", "orig": "左手捩1", "parent": "NameMatcher:ElbowPart1_L", "children": ["NameMatcher:Sleeve_L"], "skinned": true, "weight_sum": 8.6, "pos": [26.0, 121.0, 0.0], "rotate": [0.0, 0.0, 0.0]},\n'
        '  {"name": "NameMatcher:Hip_MMD_L", "orig": "左足", "parent": "NameMatcher:Pelvis_M", "children": [], "skinned": false, "weight_sum": 0.0, "pos": [9.0, 82.0, 0.0], "rotate": [0.0, 0.0, 0.0]}\n'
        '], "expressions": [{"name": "expr_temojiri_l", "driven_joints": ["NameMatcher:ElbowPart2_L"], "source_joints": ["NameMatcher:ElbowPart1_L"], "snippet": "ElbowPart2_L.rx = ElbowPart1_L.rx * 0.5;"}]}\n'
        "</input>\n"
        "<output>\n"
        "{\n"
        f'  "mode": "{mode}",\n'
        '  "transfer_weights": {"NameMatcher:ElbowPart2_L": "NameMatcher:ElbowPart1_L"},\n'
        '  "reparent": {"NameMatcher:Sleeve_L": "NameMatcher:ElbowPart1_L"},\n'
        '  "delete_bones": ["NameMatcher:ElbowPart2_L", "NameMatcher:Hip_MMD_L"],\n'
        '  "delete_expressions": ["expr_temojiri_l"],\n'
        '  "reset_rotate_bones": ["NameMatcher:ElbowPart1_L"],\n'
        '  "notes": "Merged ElbowPart2_L into ElbowPart1_L, reparented Sleeve_L, removed unskinned Hip_MMD_L and twist expression."\n'
        "}\n"
        "</output>\n"
        "</example>\n"
        "</examples>\n\n"
        "<verification>\n"
        "Before emitting JSON, verify:\n"
        "- No bone with `skinned: true` appears in `delete_bones` unless it is also a key in `transfer_weights`.\n"
        "- Every kept child of a deleted bone is mapped in `reparent` to a bone NOT in `delete_bones`.\n"
        "- Secondary hair/skirt/cloth physics expressions are untouched unless referencing deleted bones.\n"
        "</verification>\n\n"
        "<input_data>\n"
        + json.dumps({"bones": data["bones"], "expressions": data["expressions"]}, ensure_ascii=False, indent=2)
        + "\n</input_data>"
    )
    return prompt, data


def generate_auto_dbone_cleanup_plan(
    records=None,
    mode=CLEANUP_MODE_KEEP_SKINNED,
    consolidate_arm_twists=True,
):
    """Offline rule-based safe D-bone / duplicate leg / arm multi-twist / conflicting MMD expression cleanup planner."""
    if records is None:
        records = extract_scene_bones()

    by_namae = {_normalize_jp_digits(r["namae"]): r for r in records if r["namae"]}
    by_name = {r["maya_name"]: r for r in records}
    by_sn = {r.get("short_name") or short_name(r["maya_name"]): r for r in records}

    d_leg_skinned = any(
        by_namae.get(d_jp, {}).get("skinned", False)
        for d_jp, _reg_jp in _DBONE_LEG_PAIRS
    )

    transfer_weights = {}
    delete_bones = []
    delete_set = set()
    reparent = {}

    def _queue_delete(rec):
        if rec and rec["maya_name"] not in delete_set:
            delete_bones.append(rec["maya_name"])
            delete_set.add(rec["maya_name"])

    def _find_rec(namae_key, short_cands):
        rec = by_namae.get(namae_key) if namae_key else None
        if rec:
            return rec
        for sc in short_cands:
            if sc in by_sn:
                return by_sn[sc]
        return None

    consolidated_twists = 0
    if mode != CLEANUP_MODE_EXPRESSIONS_ONLY:
        if mode == CLEANUP_MODE_MERGE_DBONE:
            for d_jp, reg_jp in _DBONE_LEG_PAIRS:
                d_rec = by_namae.get(d_jp)
                reg_rec = by_namae.get(reg_jp)
                if d_rec and reg_rec:
                    if d_rec["skinned"]:
                        transfer_weights[d_rec["maya_name"]] = reg_rec["maya_name"]
                    _queue_delete(d_rec)
                elif d_rec and not d_rec["skinned"]:
                    _queue_delete(d_rec)
        else:
            # Recommended keep_skinned mode: NEVER delete a skinned bone (unless weights transferred first)
            for d_jp, reg_jp in _DBONE_LEG_PAIRS:
                d_rec = by_namae.get(d_jp)
                reg_rec = by_namae.get(reg_jp)
                if d_leg_skinned:
                    if reg_rec and not reg_rec["skinned"]:
                        _queue_delete(reg_rec)
                else:
                    if d_rec and not d_rec["skinned"]:
                        _queue_delete(d_rec)

        # Also catch unskinned MMD IK / cancel helpers (and *_MMD_L/R renamed helpers)
        for r in records:
            if r["skinned"]:
                continue
            nn = _normalize_jp_digits(r["namae"])
            sn = r.get("short_name") or short_name(r["maya_name"])
            if (
                nn in _MMD_LEG_IK_HELPERS
                or sn in _MMD_LEG_HELPER_ROMAJI
                or sn.endswith("_MMD_L")
                or sn.endswith("_MMD_R")
            ):
                _queue_delete(r)

        # Consolidate multi-segment MMD arm/forearm twist sub-bones (Part2..4 -> Part1 or Elbow/Shoulder)
        # so wrist/arm weights never get stranded on frozen disconnected joints under Advanced Skeleton.
        if consolidate_arm_twists:
            for (
                _side,
                sub_namae_list,
                sub_short_list,
                pri_namae,
                pri_shorts,
                fb_namae,
                fb_shorts,
            ) in _ARM_TWIST_SUB_GROUPS:
                target_rec = _find_rec(pri_namae, pri_shorts) or _find_rec(fb_namae, fb_shorts)
                if not target_rec:
                    continue
                subs = []
                seen_sub = set()
                for snm in sub_namae_list:
                    r = by_namae.get(snm)
                    if r and r["maya_name"] not in seen_sub and r["maya_name"] != target_rec["maya_name"]:
                        seen_sub.add(r["maya_name"])
                        subs.append(r)
                for sshort in sub_short_list:
                    r = by_sn.get(sshort)
                    if r and r["maya_name"] not in seen_sub and r["maya_name"] != target_rec["maya_name"]:
                        seen_sub.add(r["maya_name"])
                        subs.append(r)
                for sub_rec in subs:
                    if sub_rec["skinned"]:
                        transfer_weights[sub_rec["maya_name"]] = target_rec["maya_name"]
                    _queue_delete(sub_rec)
                    consolidated_twists += 1

        # Compute safe reparenting for any kept child under a bone scheduled for deletion
        for b_name in delete_bones:
            rec = by_name.get(b_name)
            if not rec:
                continue
            j_long = rec["long"]
            safe_parent = ""
            cur = parent_of(j_long)
            while cur:
                cur_leaf = leaf_name(cur)
                if cur_leaf not in delete_set:
                    safe_parent = cur_leaf
                    break
                cur = parent_of(cur)
            for ch in cmds.listRelatives(j_long, children=True, type="joint", fullPath=True) or []:
                ch_leaf = leaf_name(ch)
                if ch_leaf not in delete_set and safe_parent:
                    target_par = transfer_weights.get(b_name) or safe_parent
                    reparent[ch_leaf] = target_par

    # Detect conflicting MMD leg / arm-twist / wrist-helper / elbow-helper / shoulder-cancel / eye expressions
    delete_expressions = []
    reset_rotate_bones = []
    reset_seen = set()

    expr_tokens = set(delete_set) | {short_name(n) for n in delete_set}
    expr_tokens.update(transfer_weights.keys())
    expr_tokens.update(_CONFLICTING_EXPR_TOKENS)
    expr_tokens_low = {tok.lower() for tok in expr_tokens if tok}

    for expr in _my_expressions():
        try:
            script = cmds.expression(expr, q=True, s=True) or ""
        except Exception:
            continue
        driven = _expression_driven_joints(expr)
        sources = _expression_source_joints(expr)
        if _is_conflicting_mmd_expression(expr, script, driven, sources, by_name, expr_tokens_low):
            delete_expressions.append(expr)
            for dj in driven:
                if dj not in delete_set and dj not in reset_seen:
                    reset_seen.add(dj)
                    reset_rotate_bones.append(dj)

    twist_note = (
        T(" · consolidated {} arm/wrist twist sub-bones").format(consolidated_twists)
        if consolidated_twists
        else ""
    )
    if mode == CLEANUP_MODE_EXPRESSIONS_ONLY:
        notes = T("Delete only conflicting MMD twist / helper / eye expressions + bind-safe rotate reset (no bones deleted)")
    elif mode == CLEANUP_MODE_MERGE_DBONE:
        notes = T("Move weights, then delete D-bones + conflicting expressions") + twist_note
    else:
        notes = (
            T("Keep skinned D-bones · clean up unskinned duplicate leg / IK bones + arm twist / conflicting expressions (0% weight loss)")
            if d_leg_skinned
            else T("Keep skinned regular leg bones · clean up unskinned D-bones / IK bones + arm twist / conflicting expressions (0% weight loss)")
        ) + twist_note
    return {
        "mode": mode,
        "transfer_weights": transfer_weights,
        "reparent": reparent,
        "delete_bones": delete_bones,
        "delete_expressions": delete_expressions,
        "reset_rotate_bones": reset_rotate_bones,
        "notes": notes,
    }


def parse_cleanup_plan_json(raw_text):
    """Parse AI or auto-generated cleanup plan JSON cleanly."""
    text = (raw_text or "").strip()
    if not text:
        raise RuntimeError("Cleanup plan JSON is empty.")

    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S)
    if fence:
        text = fence.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            text = text[start : end + 1]

    data = json.loads(text)
    if not isinstance(data, dict):
        raise RuntimeError("Cleanup plan JSON must be an object.")

    def _clean_str_list(val):
        if not isinstance(val, list):
            return []
        out, seen = [], set()
        for item in val:
            if isinstance(item, str):
                s = item.strip()
                if s and s not in seen:
                    out.append(s)
                    seen.add(s)
        return out

    def _clean_str_dict(val):
        if not isinstance(val, dict):
            return {}
        return {
            str(k).strip(): str(v).strip()
            for k, v in val.items()
            if isinstance(k, str) and isinstance(v, str) and k.strip() and v.strip()
        }

    return {
        "mode": str(data.get("mode") or CLEANUP_MODE_KEEP_SKINNED),
        "transfer_weights": _clean_str_dict(data.get("transfer_weights")),
        "reparent": _clean_str_dict(data.get("reparent")),
        "delete_bones": _clean_str_list(data.get("delete_bones")),
        "delete_expressions": _clean_str_list(data.get("delete_expressions")),
        "reset_rotate_bones": _clean_str_list(data.get("reset_rotate_bones")),
        "notes": str(data.get("notes") or "").strip(),
    }


def _resolve_scene_joint(name):
    matches = cmds.ls(name, type="joint", long=True) or []
    if not matches and ":" not in name:
        matches = cmds.ls("*:" + name, type="joint", long=True) or []
    matches = [m for m in matches if character.owns(m)]
    return matches[0] if matches else None


def _transfer_joint_skin_weights(src_long, dst_long):
    """Add all skinCluster weights from `src_long` onto `dst_long`, then zero `src_long`."""
    transferred_skins = 0
    for skin in cmds.ls(type="skinCluster") or []:
        try:
            sel = om.MSelectionList()
            sel.add(skin)
            fn_skin = oma.MFnSkinCluster(sel.getDependNode(0))
            infs = fn_skin.influenceObjects()
            inf_paths = [inf.fullPathName() for inf in infs]
            if src_long not in inf_paths:
                continue

            if dst_long not in inf_paths:
                cmds.skinCluster(skin, e=True, addInfluence=dst_long, lockWeights=False, weight=0.0)
                infs = fn_skin.influenceObjects()
                inf_paths = [inf.fullPathName() for inf in infs]
            if dst_long not in inf_paths:
                continue

            src_idx = inf_paths.index(src_long)
            dst_idx = inf_paths.index(dst_long)

            geos = fn_skin.getOutputGeometry()
            if not geos:
                continue
            mesh_dag = om.MDagPath.getAPathTo(geos[0])
            if not mesh_dag.hasFn(om.MFn.kMesh):
                continue
            fn_mesh = om.MFnMesh(mesh_dag)
            comp_fn = om.MFnSingleIndexedComponent()
            vtx_comp = comp_fn.create(om.MFn.kMeshVertComponent)
            num_vtx = fn_mesh.numVertices
            comp_fn.addElements(range(num_vtx))

            weights, num_infs = fn_skin.getWeights(mesh_dag, vtx_comp)
            moved = []  # (vertex, new target weight)
            for v in range(num_vtx):
                base = v * num_infs
                w_src = weights[base + src_idx]
                if w_src > 1e-6:
                    moved.append((v, weights[base + dst_idx] + w_src))

            if moved:
                # Temporarily unlock weights on src & dst so Maya allows exact transfer
                for j in (src_long, dst_long):
                    if cmds.attributeQuery("liw", node=j, exists=True):
                        try:
                            cmds.setAttr(j + ".liw", 0)
                        except Exception:
                            pass
                # setAttr instead of MFnSkinCluster.setWeights: Ctrl+Z has to bring the weights back
                src_plug = fn_skin.indexForInfluenceObject(infs[src_idx])
                dst_plug = fn_skin.indexForInfluenceObject(infs[dst_idx])
                for v, w_new in moved:
                    cmds.setAttr("{}.weightList[{}].weights[{}]".format(skin, v, dst_plug), w_new)
                    cmds.setAttr("{}.weightList[{}].weights[{}]".format(skin, v, src_plug), 0.0)
                transferred_skins += 1

            try:
                cmds.skinCluster(skin, e=True, removeInfluence=src_long)
            except Exception:
                pass
        except Exception:
            pass
    return transferred_skins


def _joint_bind_world_rot(j_long):
    """Return 3x3 world rotation matrix from skinCluster.bindPreMatrix (inv(B)), or None if unskinned."""
    conns = (
        cmds.listConnections(
            j_long + ".worldMatrix[0]",
            source=False,
            destination=True,
            plugs=True,
            type="skinCluster",
        )
        or []
    )
    for dst_plug in conns:
        if ".matrix[" not in dst_plug:
            continue
        sc = dst_plug.split(".")[0]
        try:
            idx = int(dst_plug.split(".matrix[")[1].split("]")[0])
            b_mat = rows(cmds.getAttr("{}.bindPreMatrix[{}]".format(sc, idx)))
            return rot3(inv4(b_mat))
        except Exception:
            continue
    return None


def _rot_angle_deg(r_a, r_b):
    """Geodesic angle (degrees) between two 3x3 rotation matrices."""
    tr = sum(r_a[i][k] * r_b[i][k] for i in range(3) for k in range(3))
    c = max(-1.0, min(1.0, (tr - 1.0) * 0.5))
    return math.degrees(math.acos(c))


def _reset_joint_rotate_bind_safe(j_long):
    """Zero local rotate (0,0,0) without ever distorting a joint bound with non-zero rotate.

    - If `rotate=(0,0,0)` matches the joint's `inv(bindPreMatrix)` (normal pose / twisted by
      an expression), simply zeroes `rotate` so any twist damage snaps back to bind pose.
    - If the joint was originally bound with a non-zero `rotate` (e.g. legacy PMX connectJoint
      imports), absorbs the bind-pose rotation into `jointOrient` while keeping every child's
      world transform intact so `rotate==(0,0,0)` with zero mesh deformation.
    """
    active_con = cmds.listConnections(j_long, s=True, d=False, type="constraint") or []
    if active_con:
        return False
    for ax in ("rx", "ry", "rz"):
        plug = "{}.{}".format(j_long, ax)
        try:
            if cmds.getAttr(plug, lock=True) or cmds.listConnections(plug, s=True, d=False):
                return False
        except Exception:
            return False

    try:
        cur_rot = cmds.getAttr(j_long + ".rotate")[0]
    except Exception:
        return False
    if abs(cur_rot[0]) < 1e-4 and abs(cur_rot[1]) < 1e-4 and abs(cur_rot[2]) < 1e-4:
        return False

    r_bind = _joint_bind_world_rot(j_long)
    if r_bind is not None:
        try:
            par = parent_of(j_long)
            r_par = rot3(world_matrix(par)) if par else IDENT3
            r_jo = euler_to_matrix(cmds.getAttr(j_long + ".jointOrient")[0], 0)
            r_zero = mat_mul(r_jo, r_par)
            if _rot_angle_deg(r_zero, r_bind) > 0.5:
                # Joint was bound with a non-zero rotate: bake bind rotation into jointOrient!
                jo_writable = all(
                    not cmds.getAttr("{}.jointOrient{}".format(j_long, ax), lock=True)
                    and not cmds.listConnections("{}.jointOrient{}".format(j_long, ax), s=True, d=False)
                    for ax in "XYZ"
                )
                if jo_writable:
                    kids = [
                        c for c in (cmds.listRelatives(j_long, children=True, type="transform", fullPath=True) or [])
                        if not cmds.objectType(c, isAType="constraint")
                    ]
                    kid_mats = [(c, world_matrix(c)) for c in kids]
                    r_local_bind = mat_mul(r_bind, transpose3(r_par))
                    jo_new = euler_xyz(r_local_bind)
                    cmds.setAttr(j_long + ".rotate", 0.0, 0.0, 0.0, type="double3")
                    try:
                        if not cmds.getAttr(j_long + ".rotateAxis", lock=True):
                            cmds.setAttr(j_long + ".rotateAxis", 0.0, 0.0, 0.0, type="double3")
                    except Exception:
                        pass
                    cmds.setAttr(j_long + ".jointOrient", jo_new[0], jo_new[1], jo_new[2], type="double3")
                    for c, wm in kid_mats:
                        try:
                            cmds.xform(c, ws=True, m=flat(wm))
                        except Exception:
                            pass
                    return True
                # If jointOrient is locked/connected, keep bind pose untouched rather than deforming mesh
                return False
        except Exception:
            pass

    changed_any = False
    for ax in ("rx", "ry", "rz"):
        plug = "{}.{}".format(j_long, ax)
        try:
            cmds.setAttr(plug, 0.0)
            changed_any = True
        except Exception:
            pass
    return changed_any


@undoable
@paused()
@character.renaming()
def apply_dbone_cleanup_plan(plan, allow_delete_skinned=False):
    """Execute a cleanup plan safely with automatic child rescue & hard skin-weight guard."""
    if not isinstance(plan, dict):
        raise RuntimeError("Invalid cleanup plan.")

    transfer_weights = plan.get("transfer_weights") or {}
    reparent = plan.get("reparent") or {}
    delete_bones = plan.get("delete_bones") or []
    delete_expressions = plan.get("delete_expressions") or []
    reset_rotate_bones = list(plan.get("reset_rotate_bones") or [])

    # 1. Transfer weights first (only if requested)
    transferred = 0
    for src_name, dst_name in transfer_weights.items():
        src_long = _resolve_scene_joint(src_name)
        dst_long = _resolve_scene_joint(dst_name)
        if src_long and dst_long and src_long != dst_long:
            transferred += _transfer_joint_skin_weights(src_long, dst_long)

    # 2. Delete conflicting expressions (and record driven joints so their rotate XYZ can be zeroed)
    deleted_exprs = 0
    auto_reset_candidates = []
    for expr in delete_expressions:
        if cmds.objExists(expr) and cmds.nodeType(expr) == "expression":
            auto_reset_candidates.extend(_expression_driven_joints(expr))
            try:
                cmds.delete(expr)
                deleted_exprs += 1
            except Exception:
                pass

    # 2b. Bind-pose-safe rotate zeroing on freed joints (never corrupts non-zero bind rotates)
    reset_rotates = 0
    reset_done = set()
    for b_name in reset_rotate_bones + auto_reset_candidates:
        if not b_name or b_name in reset_done:
            continue
        reset_done.add(b_name)
        j_long = _resolve_scene_joint(b_name)
        if not j_long or not cmds.objExists(j_long):
            continue
        if _reset_joint_rotate_bind_safe(j_long):
            reset_rotates += 1

    # 3. Explicit reparenting
    reparented = 0
    for child_name, new_par_name in reparent.items():
        ch_long = _resolve_scene_joint(child_name)
        par_long = _resolve_scene_joint(new_par_name)
        if ch_long and par_long and parent_of(ch_long) != par_long:
            try:
                cmds.parent(ch_long, par_long)
                reparented += 1
            except Exception:
                pass

    # 4. Recompute live skin weights after any transfers and enforce hard skinned guard
    live_weights = _compute_skinned_weights()
    delete_targets = []
    skipped_skinned = []
    missing = []

    for b_name in delete_bones:
        j_long = _resolve_scene_joint(b_name)
        if not j_long:
            missing.append(b_name)
            continue
        if is_referenced(j_long):
            skipped_skinned.append((b_name, "referenced"))
            continue
        leaf = leaf_name(j_long)
        sn = short_name(j_long)
        wsum = live_weights.get(leaf, live_weights.get(sn, 0.0))
        if wsum > 0.01 and not allow_delete_skinned:
            skipped_skinned.append((leaf, f"skinned ({wsum:.2f})"))
            continue
        delete_targets.append(j_long)

    # Sort deepest first and rescue any child transforms not in delete_targets
    delete_target_set = set(delete_targets)
    delete_targets.sort(key=lambda p: p.count("|"), reverse=True)

    deleted_bones = []
    rescued_children = 0
    for j_long in delete_targets:
        if not cmds.objExists(j_long):
            continue
        par = parent_of(j_long)
        children = cmds.listRelatives(j_long, children=True, type="transform", fullPath=True) or []
        for ch in children:
            if ch not in delete_target_set:
                try:
                    if par and cmds.objExists(par):
                        cmds.parent(ch, par)
                    else:
                        cmds.parent(ch, world=True)
                    rescued_children += 1
                except Exception:
                    pass
        try:
            lbl = leaf_name(j_long)
            # Cleanly detach from any skinCluster before deleting to avoid sparse influence holes
            for skin in cmds.ls(type="skinCluster") or []:
                try:
                    infs = cmds.skinCluster(skin, q=True, influence=True) or []
                    inf_longs = [cmds.ls(inf, long=True)[0] for inf in infs if cmds.objExists(inf)]
                    if j_long in inf_longs:
                        cmds.skinCluster(skin, e=True, removeInfluence=j_long)
                except Exception:
                    pass
            cmds.delete(j_long)
            deleted_bones.append(lbl)
        except Exception:
            pass

    return {
        "deleted_bones": len(deleted_bones),
        "deleted_bone_names": deleted_bones,
        "deleted_expressions": deleted_exprs,
        "reset_rotates": reset_rotates,
        "transferred_skins": transferred,
        "reparented": reparented + rescued_children,
        "skipped_skinned": skipped_skinned,
        "missing": missing,
    }


# =============================================================================
# Universal Advanced Skeleton NameMatcher Preset Auto-Discovery & 1-Click Save
# =============================================================================
AS_NAMEMATCHER_PRESET_FILENAME = "MMD_AdvancedSkeleton.txt"

AS_NAMEMATCHER_PRESET_TEXT = 'sideRight=R\nsideLeft=L\nsideMiddle=M\nsideBeforeName=0\nsideUnderScore=1\n\nRoot=Root\nSpine1=Spine1\nChest=Chest\nScapula=Scapula\nShoulder=Shoulder\nShoulderPart1=ShoulderPart1\nElbow=Elbow\nElbowPart1=ElbowPart1\nWrist=Wrist\nThumbFinger1=ThumbFinger1\nThumbFinger2=ThumbFinger2\nThumbFinger3=ThumbFinger3\nIndexFinger1=IndexFinger1\nIndexFinger2=IndexFinger2\nIndexFinger3=IndexFinger3\nMiddleFinger1=MiddleFinger1\nMiddleFinger2=MiddleFinger2\nMiddleFinger3=MiddleFinger3\nRingFinger1=RingFinger1\nRingFinger2=RingFinger2\nRingFinger3=RingFinger3\nPinkyFinger1=PinkyFinger1\nPinkyFinger2=PinkyFinger2\nPinkyFinger3=PinkyFinger3\nNeck=Neck\nHead=Head\nEye=Eye\nHip=Hip\nKnee=Knee\nAnkle=Ankle\nToes=Toes\n'

_AS_SKIP_SCAN_DIRS = {
    ".git", ".svn", ".hg", "__pycache__", "node_modules", ".idea", ".vscode",
    "autosave", "cache", "images", "sourceimages", "scenes", "movies",
    "renders", "sound", "textures", "icons", "demos", "samples", "temp", "tmp",
    "picker", "vrm_engine", "vrm_maya", "overlap", "mmd_studio",
}


def get_as_namematcher_preset_text(records=None, dynamic=True):
    """Return the NameMatcher preset text matched to the current scene's actual twist/core joints.

    When the scene already has renamed AS joints (e.g. `Wrist_L`, `Elbow_L`), optional entries
    like `ShoulderPart1` / `ElbowPart1` / `ElbowPart2` / `Spine2` / `Jaw` are included ONLY when
    those joints actually exist in the scene, avoiding NameMatcher mismatches on VRM or twist-less
    models while supporting 1- or 2-twist MMD skeletons accurately.
    """
    if dynamic:
        try:
            recs = records if records is not None else extract_scene_bones()
            shorts = {r.get("short_name") or short_name(r.get("maya_name") or "") for r in recs}
            has_as_core = any(n in shorts for n in ("Root_M", "Elbow_L", "Elbow_R", "Wrist_L", "Wrist_R"))
            if has_as_core:
                lines = [
                    "sideRight=R",
                    "sideLeft=L",
                    "sideMiddle=M",
                    "sideBeforeName=0",
                    "sideUnderScore=1",
                    "",
                    "Root=Root",
                    "Spine1=Spine1",
                ]
                if "Spine2_M" in shorts:
                    lines.append("Spine2=Spine2")
                lines.extend([
                    "Chest=Chest",
                    "Scapula=Scapula",
                    "Shoulder=Shoulder",
                ])
                for idx in (1, 2, 3):
                    if f"ShoulderPart{idx}_L" in shorts or f"ShoulderPart{idx}_R" in shorts:
                        lines.append(f"ShoulderPart{idx}=ShoulderPart{idx}")
                lines.append("Elbow=Elbow")
                for idx in (1, 2, 3):
                    if f"ElbowPart{idx}_L" in shorts or f"ElbowPart{idx}_R" in shorts:
                        lines.append(f"ElbowPart{idx}=ElbowPart{idx}")
                lines.extend([
                    "Wrist=Wrist",
                    "ThumbFinger1=ThumbFinger1",
                    "ThumbFinger2=ThumbFinger2",
                    "ThumbFinger3=ThumbFinger3",
                    "IndexFinger1=IndexFinger1",
                    "IndexFinger2=IndexFinger2",
                    "IndexFinger3=IndexFinger3",
                    "MiddleFinger1=MiddleFinger1",
                    "MiddleFinger2=MiddleFinger2",
                    "MiddleFinger3=MiddleFinger3",
                    "RingFinger1=RingFinger1",
                    "RingFinger2=RingFinger2",
                    "RingFinger3=RingFinger3",
                    "PinkyFinger1=PinkyFinger1",
                    "PinkyFinger2=PinkyFinger2",
                    "PinkyFinger3=PinkyFinger3",
                    "Neck=Neck",
                    "Head=Head",
                ])
                if "Jaw_M" in shorts:
                    lines.append("Jaw=Jaw")
                lines.extend([
                    "Eye=Eye",
                    "Hip=Hip",
                    "Knee=Knee",
                    "Ankle=Ankle",
                    "Toes=Toes",
                ])
                return "\n".join(lines) + "\n"
        except Exception:
            pass

    try:
        res_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)),
            "resources",
            AS_NAMEMATCHER_PRESET_FILENAME,
        )
        if os.path.isfile(res_path):
            with open(res_path, "r", encoding="utf-8") as fh:
                txt = fh.read().replace("\r\n", "\n")
                if txt.strip():
                    return txt if txt.endswith("\n") else (txt + "\n")
    except Exception:
        pass
    return AS_NAMEMATCHER_PRESET_TEXT


def _kallos_package_root():
    try:
        return os.path.realpath(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    except Exception:
        return ""


def _norm_dir_key(path):
    try:
        return os.path.normcase(os.path.realpath(path))
    except Exception:
        return os.path.normcase(os.path.abspath(path))


def _is_inside_dir(path, root):
    if not path or not root:
        return False
    try:
        rp = os.path.normcase(os.path.realpath(path))
        rr = os.path.normcase(os.path.realpath(root))
        return os.path.commonpath([rp, rr]) == rr
    except Exception:
        return False


def _is_namematcher_preset_file(filepath):
    """True when `filepath` is an Advanced Skeleton NameMatcher template .txt file."""
    try:
        if not filepath.lower().endswith(".txt"):
            return False
        base = os.path.basename(filepath).lower()
        if base.startswith(("readme", "license", "changelog", "install", "copying")):
            return False
        with open(filepath, "r", encoding="utf-8", errors="ignore") as fh:
            head = fh.read(2048)
        return ("sideRight=" in head) and ("sideLeft=" in head or "sideBeforeName=" in head)
    except Exception:
        return False


def _dir_has_namematcher_presets(directory):
    """True when `directory` directly contains one or more NameMatcher .txt templates."""
    try:
        if not os.path.isdir(directory):
            return False
        for entry in os.listdir(directory):
            if entry.lower().endswith(".txt"):
                full = os.path.join(directory, entry)
                if os.path.isfile(full) and _is_namematcher_preset_file(full):
                    return True
    except Exception:
        pass
    return False


def _extract_paths_from_text(text):
    """Extract existing file/directory paths mentioned in MEL scripts, shelves, or .mod files."""
    if not text:
        return []
    found = []

    # 1) Escaped inner quotes inside MEL shelf_*.mel commands (e.g. -command "source \"C:/My Tools/AS5.mel\";")
    for m in re.finditer(r'\\+["\']([^"\'\r\n]{3,400}?)\\+["\']', text):
        cand = m.group(1).strip().replace("\\\\", "\\")
        if ("/" in cand or "\\" in cand) and not cand.startswith(("http://", "https://")):
            found.append(cand)

    # 2) Regular quoted strings (handles paths with spaces across Windows/macOS/Linux)
    for m in re.finditer(r'["\']([^"\'\r\n]{3,400})["\']', text):
        cand = m.group(1).strip().rstrip("\\").replace("\\\\", "\\")
        if ("/" in cand or "\\" in cand) and not cand.startswith(("http://", "https://")):
            found.append(cand)

    # 3) Unquoted Windows drive paths or POSIX absolute paths
    for m in re.finditer(
        r'(?:[A-Za-z]:[/\\][^\s"\';|<>]+|/(?:Users|home|opt|Applications|Library|Volumes|mnt|srv|usr|var|tmp)/[^\s"\';|<>]+)',
        text,
    ):
        found.append(m.group(0).strip().rstrip(";,'\"\\"))

    resolved = []
    seen = set()
    for raw in found:
        expanded = os.path.expandvars(os.path.expanduser(raw.strip()))
        p = os.path.normpath(expanded)
        if os.path.isfile(p):
            p = os.path.dirname(p)
        if os.path.isdir(p):
            key = _norm_dir_key(p)
            if key not in seen:
                seen.add(key)
                resolved.append(p)
    return resolved


def _as_root_from_hint_dir(path):
    """Climb up from a subfolder (e.g. icons/, mel/, NameMatcher/) to the AdvancedSkeleton root if visible."""
    if not path or not os.path.isdir(path):
        return []
    out = [path]
    cur = path
    for _ in range(4):
        parent = os.path.dirname(cur)
        if not parent or parent == cur:
            break
        low_cur = os.path.basename(cur).lower()
        low_par = os.path.basename(parent).lower()
        if "advancedskeleton" in low_cur or "advancedskeleton" in low_par or "namematcher" in low_cur:
            out.append(parent)
        cur = parent
    return out


def _collect_as_roots_from_mel():
    """Query live Maya MEL (read-only `whatIs` + optionVars) for Advanced Skeleton install paths."""
    roots = []
    try:
        from maya import mel
    except Exception:
        return roots

    procs = (
        "AdvancedSkeleton",
        "AdvancedSkeleton5",
        "AdvancedSkeleton6",
        "asNameMatcher",
        "asNameMatcherUI",
        "asFitMode",
        "asBuildAdvancedSkeleton",
        "asSelectorbiped",
        "asScriptLocation",
        "asGetScriptLocation",
    )
    for proc in procs:
        try:
            ans = str(mel.eval('whatIs "{}"'.format(proc)) or "")
        except Exception:
            continue
        if ":" in ans and "found in:" in ans.lower():
            idx = ans.lower().find("found in:")
            fp = ans[idx + len("found in:") :].strip()
            fp = os.path.normpath(os.path.expandvars(os.path.expanduser(fp)))
            d = os.path.dirname(fp) if os.path.isfile(fp) else (fp if os.path.isdir(fp) else "")
            if d:
                roots.extend(_as_root_from_hint_dir(d))

    # Inspect Maya optionVars for any stored Advanced Skeleton paths (read-only)
    try:
        for var in cmds.optionVar(list=True) or []:
            vl = str(var).lower()
            if any(k in vl for k in ("advancedskeleton", "namematcher", "asinstall", "asscript")):
                try:
                    val = cmds.optionVar(q=var)
                except Exception:
                    continue
                if isinstance(val, str):
                    for p in _extract_paths_from_text(val):
                        roots.extend(_as_root_from_hint_dir(p))
    except Exception:
        pass
    return roots


def _collect_as_roots_from_shelves():
    """Inspect active Maya shelf buttons and on-disk shelf_*.mel files for Advanced Skeleton paths."""
    roots = []
    # 1) Active UI shelves
    try:
        from maya import mel

        top = mel.eval("$tmp = $gShelfTopLevel")
        if top and cmds.tabLayout(top, q=True, exists=True):
            for shelf in cmds.tabLayout(top, q=True, childArray=True) or []:
                if not cmds.shelfLayout(shelf, q=True, exists=True):
                    continue
                for child in cmds.shelfLayout(shelf, q=True, childArray=True) or []:
                    if not cmds.shelfButton(child, q=True, exists=True):
                        continue
                    try:
                        cmd_txt = cmds.shelfButton(child, q=True, command=True) or ""
                        lbl = cmds.shelfButton(child, q=True, label=True) or ""
                        ann = cmds.shelfButton(child, q=True, annotation=True) or ""
                        img = cmds.shelfButton(child, q=True, image1=True) or ""
                    except Exception:
                        continue
                    blob = " ".join((cmd_txt, lbl, ann, img))
                    if "advancedskeleton" in blob.lower() or "asinstall" in blob.lower() or "namematcher" in blob.lower():
                        for p in _extract_paths_from_text(cmd_txt + "\n" + img):
                            roots.extend(_as_root_from_hint_dir(p))
    except Exception:
        pass

    # 2) On-disk shelf_*.mel files (catches shelves not yet lazy-loaded in the Maya UI)
    shelf_dirs = []
    try:
        pref_dir = cmds.internalVar(userPrefDir=True)
        if pref_dir:
            shelf_dirs.append(os.path.join(pref_dir, "shelves"))
    except Exception:
        pass
    for sd in shelf_dirs:
        if not os.path.isdir(sd):
            continue
        try:
            for fn in os.listdir(sd):
                if not fn.lower().endswith(".mel"):
                    continue
                fp = os.path.join(sd, fn)
                if not os.path.isfile(fp):
                    continue
                try:
                    with open(fp, "r", encoding="utf-8", errors="ignore") as fh:
                        txt = fh.read()
                except Exception:
                    continue
                if "advancedskeleton" in txt.lower() or "namematcher" in txt.lower():
                    for p in _extract_paths_from_text(txt):
                        if "advancedskeleton" in p.lower() or "namematcher" in p.lower():
                            roots.extend(_as_root_from_hint_dir(p))
        except Exception:
            pass
    return roots


def _collect_as_roots_from_modules():
    """Parse Maya .mod files in MAYA_MODULE_PATH and user Maya module folders."""
    roots = []
    mod_dirs = []
    env_mod = os.environ.get("MAYA_MODULE_PATH", "")
    if env_mod:
        mod_dirs.extend(p for p in env_mod.split(os.pathsep) if p)
    try:
        app_dir = cmds.internalVar(userAppDir=True)
        if app_dir:
            mod_dirs.append(os.path.join(app_dir, "modules"))
            ver = cmds.about(version=True)
            if ver:
                mod_dirs.append(os.path.join(app_dir, str(ver), "modules"))
    except Exception:
        pass

    seen_dirs = set()
    for md in mod_dirs:
        if not md or not os.path.isdir(md):
            continue
        dk = _norm_dir_key(md)
        if dk in seen_dirs:
            continue
        seen_dirs.add(dk)
        try:
            entries = os.listdir(md)
        except Exception:
            continue
        for fn in entries:
            fp = os.path.join(md, fn)
            if os.path.isdir(fp) and "advancedskeleton" in fn.lower():
                roots.append(fp)
            elif fn.lower().endswith(".mod") and os.path.isfile(fp):
                try:
                    with open(fp, "r", encoding="utf-8", errors="ignore") as fh:
                        txt = fh.read()
                except Exception:
                    continue
                if "advancedskeleton" in txt.lower() or "advancedskeleton" in fn.lower():
                    for line in txt.splitlines():
                        line_s = line.strip()
                        if not line_s or line_s.startswith("#"):
                            continue
                        if "+" in line_s:
                            parts = line_s.split()
                            if len(parts) >= 4:
                                idx = 1
                                while idx < len(parts) and ":" in parts[idx]:
                                    idx += 1
                                if idx + 2 < len(parts):
                                    raw_p = " ".join(parts[idx + 2 :])
                                    cand = raw_p if os.path.isabs(raw_p) else os.path.join(md, raw_p)
                                    cand = os.path.normpath(os.path.expandvars(os.path.expanduser(cand)))
                                    if os.path.isdir(cand):
                                        roots.append(cand)
                        for p in _extract_paths_from_text(line_s):
                            roots.extend(_as_root_from_hint_dir(p))
    return roots


def _collect_as_roots_from_maya_paths():
    """Collect Advanced Skeleton folders from MAYA_SCRIPT_PATH, sys.path, and standard Maya dirs."""
    roots = []
    search_bases = []

    try:
        usd = cmds.internalVar(userScriptDir=True)
        if usd:
            search_bases.append(usd)
            search_bases.append(os.path.dirname(usd.rstrip("/\\")))
    except Exception:
        pass
    try:
        uad = cmds.internalVar(userAppDir=True)
        if uad:
            search_bases.append(uad)
            search_bases.append(os.path.join(uad, "scripts"))
    except Exception:
        pass

    for env_var in ("MAYA_SCRIPT_PATH", "MAYA_APP_DIR"):
        val = os.environ.get(env_var, "")
        if val:
            search_bases.extend(p for p in val.split(os.pathsep) if p)

    for sp in sys.path:
        if sp and isinstance(sp, str) and ("maya" in sp.lower() or "advancedskeleton" in sp.lower()):
            search_bases.append(sp)

    # Cross-platform standard Maya user folders (Windows, Windows OneDrive, macOS, Linux)
    home = os.path.expanduser("~")
    for rel in (
        os.path.join("Documents", "maya"),
        os.path.join("OneDrive", "Documents", "maya"),
        os.path.join("maya"),
        os.path.join("Library", "Preferences", "Autodesk", "maya"),
    ):
        p = os.path.join(home, rel)
        if os.path.isdir(p):
            search_bases.append(p)

    seen = set()
    for base in search_bases:
        if not base or not os.path.isdir(base):
            continue
        base_norm = os.path.normpath(base)
        bk = _norm_dir_key(base_norm)
        if bk in seen:
            continue
        seen.add(bk)

        bl = base_norm.lower()
        if "advancedskeleton" in bl or "namematcher" in bl:
            roots.extend(_as_root_from_hint_dir(base_norm))
            continue

        try:
            kids = os.listdir(base_norm)
        except Exception:
            continue
        for k in kids:
            kp = os.path.join(base_norm, k)
            if not os.path.isdir(kp):
                continue
            kl = k.lower()
            if "advancedskeleton" in kl or "namematcher" in kl:
                roots.append(kp)
            elif kl == "scripts" or re.match(r"^20\d\d$", kl):
                sub_targets = [kp]
                sc = os.path.join(kp, "scripts")
                if os.path.isdir(sc):
                    sub_targets.append(sc)
                for st in sub_targets:
                    try:
                        for sk in os.listdir(st):
                            skp = os.path.join(st, sk)
                            if os.path.isdir(skp) and ("advancedskeleton" in sk.lower() or "namematcher" in sk.lower()):
                                roots.append(skp)
                    except Exception:
                        pass
    return roots


def _scan_dir_for_namematcher(root_dir, max_depth=5, exclude_dirs=(), allow_unqualified_name=False):
    """Walk `root_dir` (bounded depth) and return (verified_dirs, named_fallback_dirs)."""
    verified = []
    named = []
    if not root_dir or not os.path.isdir(root_dir):
        return verified, named

    root_norm = os.path.normpath(root_dir)
    if any(_is_inside_dir(root_norm, ex) for ex in exclude_dirs):
        return verified, named

    base_depth = root_norm.rstrip(os.sep).count(os.sep)
    for cur_dir, dirnames, filenames in os.walk(root_norm):
        if any(_is_inside_dir(cur_dir, ex) for ex in exclude_dirs):
            dirnames[:] = []
            continue

        depth = cur_dir.rstrip(os.sep).count(os.sep) - base_depth
        if depth >= max_depth:
            dirnames[:] = []
        else:
            dirnames[:] = [
                d for d in dirnames
                if d.lower() not in _AS_SKIP_SCAN_DIRS and not d.startswith(".")
            ]

        has_preset = False
        for fn in filenames:
            if fn.lower().endswith(".txt"):
                fp = os.path.join(cur_dir, fn)
                if _is_namematcher_preset_file(fp):
                    has_preset = True
                    break
        if has_preset:
            verified.append(cur_dir)
            continue

        bn = os.path.basename(cur_dir).lower()
        if bn in ("namematcher", "namematchers"):
            if allow_unqualified_name or "advancedskeleton" in cur_dir.lower():
                named.append(cur_dir)
    return verified, named


def resolve_as_namematcher_dir(chosen_dir):
    """Resolve a user-picked folder (AS root, ASFiles, or NameMatcher dir) to the exact preset dir."""
    if not chosen_dir:
        return ""
    p = os.path.normpath(os.path.expandvars(os.path.expanduser(str(chosen_dir).strip())))
    if os.path.isfile(p):
        p = os.path.dirname(p)
    if not os.path.isdir(p):
        return ""

    if _dir_has_namematcher_presets(p):
        return p

    kallos_root = _kallos_package_root()
    excludes = (kallos_root,) if (kallos_root and not _is_inside_dir(p, kallos_root)) else ()
    verified, named = _scan_dir_for_namematcher(p, max_depth=5, exclude_dirs=excludes, allow_unqualified_name=True)
    if verified:
        verified.sort(key=lambda d: ("namematcher" not in d.lower(), len(d)))
        return verified[0]
    if named:
        named.sort(key=len)
        return named[0]
    return p


def find_as_namematcher_dirs(custom_dir=None):
    """Find all valid Advanced Skeleton NameMatcher preset directories on this machine.

    Works across Windows (including OneDrive Documents), macOS, Linux, Maya 2025+,
    Advanced Skeleton 5 / 6, shelf-installed copies, .mod modules, and custom folders.
    """
    kallos_root = _kallos_package_root()
    excludes = (kallos_root,) if kallos_root else ()

    ordered_verified = []
    ordered_named = []
    seen_v = set()
    seen_n = set()

    def _add_v(d):
        if not d or not os.path.isdir(d) or any(_is_inside_dir(d, ex) for ex in excludes):
            return
        k = _norm_dir_key(d)
        if k not in seen_v:
            seen_v.add(k)
            ordered_verified.append(os.path.normpath(d))

    def _add_n(d):
        if not d or not os.path.isdir(d) or any(_is_inside_dir(d, ex) for ex in excludes):
            return
        k = _norm_dir_key(d)
        if k not in seen_v and k not in seen_n:
            seen_n.add(k)
            ordered_named.append(os.path.normpath(d))

    # 1. User-specified custom directory (highest priority if valid)
    if custom_dir:
        resolved = resolve_as_namematcher_dir(custom_dir)
        if resolved and os.path.isdir(resolved):
            _add_v(resolved)

    # 2. Auto-discovered candidate roots in priority order (live MEL -> Shelves -> .mod -> Maya paths)
    candidate_roots = []
    seen_roots = set()
    for src_roots in (
        _collect_as_roots_from_mel(),
        _collect_as_roots_from_shelves(),
        _collect_as_roots_from_modules(),
        _collect_as_roots_from_maya_paths(),
    ):
        for r in src_roots:
            if not r or not os.path.isdir(r):
                continue
            rk = _norm_dir_key(r)
            if rk not in seen_roots and not any(_is_inside_dir(r, ex) for ex in excludes):
                seen_roots.add(rk)
                candidate_roots.append(r)

    for root in candidate_roots:
        v_dirs, n_dirs = _scan_dir_for_namematcher(root, max_depth=5, exclude_dirs=excludes)
        v_dirs.sort(key=lambda d: ("namematcher" not in d.lower(), len(d)))
        for d in v_dirs:
            _add_v(d)
        for d in n_dirs:
            _add_n(d)

    return ordered_verified if ordered_verified else ordered_named


def _try_refresh_as_namematcher_ui():
    """If Advanced Skeleton's NameMatcher window is open, attempt a safe non-destructive refresh."""
    try:
        from maya import mel

        wins = cmds.lsUI(windows=True) or []
        nm_open = any("namematcher" in str(w).lower() for w in wins)
        if not nm_open:
            return False
        for proc in ("asPopulateNameMatcher", "asNameMatcherPopulate", "asUpdateNameMatcher"):
            try:
                if int(mel.eval('exists "{}"'.format(proc))):
                    mel.eval(proc)
                    return True
            except Exception:
                pass
    except Exception:
        pass
    return False


def install_as_namematcher_preset(
    target_dir=None,
    preset_name=AS_NAMEMATCHER_PRESET_FILENAME,
    custom_dir=None,
    save_all_found=True,
    records=None,
):
    """Save `MMD_AdvancedSkeleton.txt` into Advanced Skeleton's NameMatcher preset folder(s)."""
    if target_dir:
        resolved = resolve_as_namematcher_dir(target_dir)
        dirs = [resolved] if (resolved and os.path.isdir(resolved)) else []
    else:
        dirs = find_as_namematcher_dirs(custom_dir=custom_dir)
        if dirs and not save_all_found:
            dirs = [dirs[0]]

    if not dirs:
        return {
            "ok": False,
            "reason": "not_found",
            "preset_name": preset_name,
            "saved_paths": [],
            "dirs": [],
            "refreshed_ui": False,
        }

    content = get_as_namematcher_preset_text(records=records)
    saved_paths = []
    saved_dirs = []
    errors = []

    for d in dirs:
        try:
            os.makedirs(d, exist_ok=True)
            out_path = os.path.join(d, preset_name)
            with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(content)
            saved_paths.append(out_path)
            saved_dirs.append(d)
        except Exception as exc:
            errors.append("{}: {}".format(d, exc))

    if not saved_paths:
        raise RuntimeError(
            "Could not write {} ({}). Check folder write permissions.".format(
                preset_name, "; ".join(errors)
            )
        )

    refreshed = _try_refresh_as_namematcher_ui()
    return {
        "ok": True,
        "reason": "",
        "preset_name": preset_name,
        "saved_paths": saved_paths,
        "dirs": saved_dirs,
        "refreshed_ui": refreshed,
    }
