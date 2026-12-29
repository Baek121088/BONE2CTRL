# -*- coding: utf-8 -*-
"""BONE2CTRL - small undoable commands (Maya Python API 2.0). Loaded automatically by BONE2CTRL.

`kallosUiValue`  one slider / field change on Maya's undo queue, so Ctrl+Z / Ctrl+Y move the widget back and forth
                 together with the scene
`kallosKeys`     writes many animation keys in one go, as one step to undo
"""

import sys

import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma

CMD_NAME = "kallosUiValue"
KEYS_NAME = "kallosKeys"


def maya_useNewAPI():
    pass


def _bridge():
    return sys.modules.get("kallos_ui_undo_bridge") or sys.modules.get("kallos.ui_undo")


def _number_syntax():
    s = om.MSyntax()
    s.addArg(om.MSyntax.kLong)
    return s


class KallosUiValueCmd(om.MPxCommand):
    def __init__(self):
        super().__init__()
        self.token = 0

    @staticmethod
    def creator():
        return KallosUiValueCmd()

    @staticmethod
    def syntax():
        return _number_syntax()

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


class KallosKeysCmd(om.MPxCommand):
    """The keys to write wait in `kallos_keys_waiting` under the number given: a list of
    (curve, frames, values in radians / centimetres, tangent type). All keys of a curve in that stretch are replaced.
    """

    def __init__(self):
        super().__init__()
        self.change = None

    @staticmethod
    def creator():
        return KallosKeysCmd()

    @staticmethod
    def syntax():
        return _number_syntax()

    def isUndoable(self):
        return True

    def doIt(self, args):
        token = om.MArgDatabase(self.syntax(), args).commandArgumentInt(0)
        waiting = getattr(sys.modules.get("kallos_keys_waiting"), "work", {})
        self.change = oma.MAnimCurveChange()
        unit = om.MTime.uiUnit()
        for curve, frames, values, tangent in waiting.pop(token, ()):
            node = om.MSelectionList().add(curve).getDependNode(0)
            fn = oma.MFnAnimCurve(node)
            fn.addKeys(om.MTimeArray([om.MTime(f, unit) for f in frames]), values, tangent, tangent, False,
                       self.change)

    def redoIt(self):
        self.change.redoIt()

    def undoIt(self):
        self.change.undoIt()


def initializePlugin(mobject):
    plugin = om.MFnPlugin(mobject, "BONE2CTRL", "0.0.8", "Any")
    plugin.registerCommand(CMD_NAME, KallosUiValueCmd.creator, KallosUiValueCmd.syntax)
    plugin.registerCommand(KEYS_NAME, KallosKeysCmd.creator, KallosKeysCmd.syntax)


def uninitializePlugin(mobject):
    plugin = om.MFnPlugin(mobject)
    plugin.deregisterCommand(CMD_NAME)
    plugin.deregisterCommand(KEYS_NAME)
