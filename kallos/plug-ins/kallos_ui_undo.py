# -*- coding: utf-8 -*-
"""BONE2CTRL - `kallosUiValue` undoable command (Maya Python API 2.0).

Records one BONE2CTRL slider / field change on Maya's undo queue so Ctrl+Z / Ctrl+Y move
the widget back and forth together with the scene. Loaded automatically by BONE2CTRL.
"""

import sys

import maya.api.OpenMaya as om

CMD_NAME = "kallosUiValue"


def maya_useNewAPI():
    pass


def _bridge():
    return sys.modules.get("kallos_ui_undo_bridge") or sys.modules.get("kallos.ui_undo")


class KallosUiValueCmd(om.MPxCommand):
    def __init__(self):
        super().__init__()
        self.token = 0

    @staticmethod
    def creator():
        return KallosUiValueCmd()

    @staticmethod
    def syntax():
        s = om.MSyntax()
        s.addArg(om.MSyntax.kLong)
        return s

    def isUndoable(self):
        return True

    def doIt(self, args):
        db = om.MArgDatabase(self.syntax(), args)
        self.token = db.commandArgumentInt(0)
        # The widget already shows the new value: nothing to do on the first run.

    def redoIt(self):
        mod = _bridge()
        if mod is not None:
            mod.apply(self.token, "new")

    def undoIt(self):
        mod = _bridge()
        if mod is not None:
            mod.apply(self.token, "old")


def initializePlugin(mobject):
    plugin = om.MFnPlugin(mobject, "BONE2CTRL", "0.0.3", "Any")
    plugin.registerCommand(CMD_NAME, KallosUiValueCmd.creator, KallosUiValueCmd.syntax)


def uninitializePlugin(mobject):
    plugin = om.MFnPlugin(mobject)
    plugin.deregisterCommand(CMD_NAME)
