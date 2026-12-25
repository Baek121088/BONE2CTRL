# -*- coding: utf-8 -*-
"""The character box at the top of the window: which character every page works on.

It follows the viewport: clicking the body, a bone or a control of another character switches it.
"""

from maya import cmds
import maya.api.OpenMaya as om

from . import character, facial_rig
from .i18n import T
from .qt_compat import QtCore
from .ui_style import NoWheelComboBox

_EVENTS = ("SelectionChanged", "SceneOpened", "NewSceneOpened", "SceneImported", "PostSceneRead")
_LOOK_AT = 20  # selected nodes that are checked: enough to tell, and fast with thousands selected


class CharacterBox(NoWheelComboBox):
    changed = QtCore.Signal()   # another character is meant now (or none)
    chosen = QtCore.Signal()    # ... because the user picked it in this box

    def __init__(self, busy, parent=None):
        super().__init__(parent)
        self.setObjectName("CharacterBox")
        self.setMinimumContentsLength(18)
        self.setMaximumWidth(340)
        self.setToolTip(T("The character that builds, bone names, face and layers work on. Clicking a character in the viewport "
                          "switches it as well."))
        self._busy = busy
        self._people, self._key, self._shown = [], None, ()
        self._timer = QtCore.QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self.sync)
        self.activated.connect(self._on_activated)
        known = set(om.MEventMessage.getEventNames())
        self._ids = [om.MEventMessage.addEventCallback(e, self.sync_soon) for e in _EVENTS if e in known]

    def stop(self):
        ids, self._ids = self._ids, []
        for i in ids:
            om.MMessage.removeCallback(i)
        character.pick(None)

    def sync_soon(self, *_args):
        try:
            self._timer.start()
        except RuntimeError:
            self.stop()  # the window is gone

    def showPopup(self):
        self.sync()
        super().showPopup()

    def people(self):
        """character.find(), asked again only when bones, skins or rigs were added, removed or renamed."""
        key = (tuple(cmds.ls(type="joint", long=True) or []), tuple(cmds.ls(type="skinCluster") or []),
               tuple(character._rig_groups()))
        if key != self._key:
            self._people, self._key = [p for p in character.find() if p], key
        return self._people

    def sync(self, follow=True):
        """Show the characters of the scene and the one that is meant."""
        if self._busy() or character.active():
            self._timer.start()  # a tool is running: look again when it is done
            return
        people = self.people()
        if follow and len(people) > 1:
            clicked = facial_rig.selected_character(people, _LOOK_AT)
            if clicked:
                character.pick(clicked)
        self._show(people)

    def _show(self, people):
        many = len(people) > 1
        mine = character.picked(people) if many else (people[0] if people else None)
        names = character.labels(people)
        ask = many and mine is None
        rows = [(T("Choose a character ({})").format(len(people)), -1)] if ask else []
        rows += [(n, i) for i, n in enumerate(names)] or [(T("No character in the scene"), -1)]
        if rows != [(self.itemText(i), self.itemData(i)) for i in range(self.count())]:
            self.blockSignals(True)
            self.clear()
            for text, i in rows:
                self.addItem(text, i)
            self.blockSignals(False)
        self.setCurrentIndex(0 if mine is None else self.findData(people.index(mine)))
        self.setProperty("ask", ask)
        self.style().unpolish(self)
        self.style().polish(self)
        now = (many, character._handle(character.top_of(mine)).hashCode() if mine else None)
        if now != self._shown:
            self._shown = now
            self.changed.emit()

    def _on_activated(self, row):
        i = self.itemData(row)
        people = self.people()
        if i is None or not 0 <= i < len(people):
            return
        mine = people[i]
        if len(people) > 1:
            character.pick(mine)
            # A selection on somebody else would win over this choice.
            clicked = facial_rig.selected_character(people, _LOOK_AT)
            if clicked and clicked is not mine:
                cmds.select(clear=True)
        self._show(people)
        self.chosen.emit()
