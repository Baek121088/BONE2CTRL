# -*- coding: utf-8 -*-
"""Clean-room HumanIK characterization helper for BONE2CTRL (Maya 2022-2027 / PySide2 & PySide6)."""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from ..qt_compat import QtCore, QtWidgets
from maya import cmds, mel

from .. import ui_scale
from ..i18n import T

# Standard Maya HIK slot IDs -> (label, Japanese .namae candidates, English/romaji regex)
_HIK_SLOTS: Tuple[Tuple[int, str, Tuple[str, ...], str], ...] = (
    (1, "Hips", ("センター", "腰", "下半身"), r"^(?:hips|pelvis|sentaa|koshi|kahanshin)$"),
    (2, "LeftUpLeg", ("左足", "左足D"), r"^(?:thigh_l|leftupleg|hidariashi|hidariashid)$"),
    (3, "LeftLeg", ("左ひざ", "左膝", "左ひざD"), r"^(?:calf_l|shin_l|leftleg|hidarihiza|hidarihizad)$"),
    (4, "LeftFoot", ("左足首", "左足首D"), r"^(?:foot_l|ankle_l|leftfoot|hidariashikubi|hidariashikubid)$"),
    (5, "RightUpLeg", ("右足", "右足D"), r"^(?:thigh_r|rightupleg|migiashi|migiashid)$"),
    (6, "RightLeg", ("右ひざ", "右膝", "右ひざD"), r"^(?:calf_r|shin_r|rightleg|migihiza|migihizad)$"),
    (7, "RightFoot", ("右足首", "右足首D"), r"^(?:foot_r|ankle_r|rightfoot|migiashikubi|migiashikubid)$"),
    (8, "Spine", ("上半身",), r"^(?:spine|spine1|jouhanshin)$"),
    (23, "Spine1", ("上半身2",), r"^(?:chest|spine2|jouhanshin2)$"),
    (18, "LeftShoulder", ("左肩",), r"^(?:clavicle_l|shoulder_l|leftshoulder|hidarikata)$"),
    (9, "LeftArm", ("左腕",), r"^(?:upperarm_l|leftarm|hidariude)$"),
    (10, "LeftForeArm", ("左ひじ", "左肘"), r"^(?:lowerarm_l|forearm_l|leftforearm|hidarihiji)$"),
    (11, "LeftHand", ("左手首",), r"^(?:hand_l|wrist_l|lefthand|hidaritekubi)$"),
    (19, "RightShoulder", ("右肩",), r"^(?:clavicle_r|shoulder_r|rightshoulder|migikata)$"),
    (12, "RightArm", ("右腕",), r"^(?:upperarm_r|rightarm|migiude)$"),
    (13, "RightForeArm", ("右ひじ", "右肘"), r"^(?:lowerarm_r|forearm_r|rightforearm|migihiji)$"),
    (14, "RightHand", ("右手首",), r"^(?:hand_r|wrist_r|righthand|migitekubi)$"),
    (20, "Neck", ("首",), r"^(?:neck|kubi)$"),
    (15, "Head", ("頭",), r"^(?:head|atama)$"),
)


def _match_joints(joints: List[str]) -> Dict[int, str]:
    by_namae: Dict[str, str] = {}
    by_short: List[Tuple[str, str]] = []
    for j in joints:
        sn = j.rsplit("|", 1)[-1].split(":")[-1].lower()
        by_short.append((sn, j))
        if cmds.attributeQuery("namae", node=j, exists=True):
            nm = (cmds.getAttr(f"{j}.namae") or "").strip()
            if nm and nm not in by_namae:
                by_namae[nm] = j

    matched: Dict[int, str] = {}
    for slot_id, _label, namae_cands, pat in _HIK_SLOTS:
        hit = None
        for nm in namae_cands:
            if nm in by_namae:
                hit = by_namae[nm]
                break
        if hit is None:
            rx = re.compile(pat, re.IGNORECASE)
            for sn, j in by_short:
                if rx.match(sn):
                    hit = j
                    break
        if hit:
            matched[slot_id] = hit
    return matched


class HumanIKDialog(QtWidgets.QDialog):
    """Minimal Maya HumanIK characterization helper for MMD / BONE2CTRL skeletons."""

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("BONE2CTRL - HumanIK")
        self.setMinimumWidth(380)

        layout = QtWidgets.QVBoxLayout(self)
        note = QtWidgets.QLabel(
            T("Select a root joint (or leave empty to scan the scene), then click Define HIK Character.")
        )
        note.setWordWrap(True)
        layout.addWidget(note)

        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(180)
        layout.addWidget(self.log, 1)

        row = QtWidgets.QHBoxLayout()
        self.btn_define = QtWidgets.QPushButton(T("Define HIK Character"))
        self.btn_define.clicked.connect(self._define_hik)
        self.btn_rig = QtWidgets.QPushButton(T("Create Control Rig"))
        self.btn_rig.setEnabled(False)
        self.btn_rig.clicked.connect(self._create_control_rig)
        row.addWidget(self.btn_define)
        row.addWidget(self.btn_rig)
        layout.addLayout(row)

    def _collect_joints(self) -> List[str]:
        sel = cmds.ls(selection=True, long=True) or []
        joints: List[str] = []
        for s in sel:
            if cmds.nodeType(s) == "joint":
                joints.append(s)
            desc = cmds.listRelatives(s, allDescendents=True, fullPath=True, type="joint") or []
            for d in desc:
                if d not in joints:
                    joints.append(d)
        if not joints:
            joints = cmds.ls(type="joint", long=True) or []
        return joints

    def _define_hik(self) -> None:
        self.log.clear()
        joints = self._collect_joints()
        if not joints:
            self.log.appendPlainText("No joints found in the scene.")
            return
        matched = _match_joints(joints)
        if not matched:
            self.log.appendPlainText("Could not match standard MMD or BONE2CTRL joints.")
            return

        before = set(cmds.ls(type="HIKCharacterNode") or [])
        mel.eval("hikCreateDefinition")
        after = set(cmds.ls(type="HIKCharacterNode") or [])
        created = list(after - before)
        if not created:
            self.log.appendPlainText("Maya did not create a HIKCharacterNode.")
            return
        hik_node = cmds.rename(created[0], "BONE2CTRL_HIK")

        label_map = {sid: lbl for sid, lbl, _, _ in _HIK_SLOTS}
        for slot_id, jpath in matched.items():
            short = jpath.rsplit("|", 1)[-1]
            mel.eval(f'hikSetCharacterObject "{jpath}" "{hik_node}" {slot_id} 0')
            self.log.appendPlainText(f"  [{slot_id:2d}] {label_map[slot_id]:14s} -> {short}")

        self.log.appendPlainText(f"\nDefined '{hik_node}' with {len(matched)} / {len(_HIK_SLOTS)} bones.")
        self.btn_rig.setEnabled(True)

    def _create_control_rig(self) -> None:
        mel.eval("hikCreateControlRig")
        self.log.appendPlainText("HumanIK Control Rig created.")
