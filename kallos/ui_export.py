# -*- coding: utf-8 -*-
"""Export page: the animated character to Blender or Unreal Engine 5."""
import os

from maya import cmds

from . import render_export, settings
from .i18n import T
from .qt_compat import QtWidgets
from .render_export import programs
from .ui_style import NoWheelSpinBox

NONE = ""


class ExportPage(object):
    """The widgets of the page. `win`: the BONE2CTRL window, whose helpers build them."""

    def __init__(self, win):
        self.win, self.report, self._range = win, None, None
        saved = settings.get("export") or {}

        t_g, tl = win._group(T("1. Where to"))
        self.to_blender = QtWidgets.QRadioButton("Blender")
        self.to_unreal = QtWidgets.QRadioButton("Unreal Engine 5")
        (self.to_unreal if saved.get("target") == "unreal" else self.to_blender).setChecked(True)
        tl.addLayout(win._row(self.to_blender, self.to_unreal))
        self.blender_box, self.unreal_box = QtWidgets.QWidget(), QtWidgets.QWidget()
        for box in (self.blender_box, self.unreal_box):
            lay = QtWidgets.QVBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(6)
            tl.addWidget(box)
        self.blender_lbl = win._note("")
        self.blender_box.layout().addLayout(win._row(self.blender_lbl, win._btn(T("Choose…"), self.choose_blender), stretches=(3, 1)))
        self.project = win._combo([(NONE, T("Only write the files"))])
        self.project.setToolTip(T("The character goes into the folder BONE2CTRL of this project. Close the project first."))
        self.unreal_box.layout().addLayout(win._row(self.project, win._btn(T("Choose…"), self.choose_project), stretches=(3, 1)))
        note = win._help(T("With a project, the character, its materials and a level sequence are put in by themselves. Close the "
                           "project in Unreal first. The first time takes some minutes."))
        if note:
            self.unreal_box.layout().addWidget(note)

        w_g, wl = win._group(T("2. What to send"))
        self.bones = QtWidgets.QRadioButton(T("Bones and expressions (FBX)"))
        self.bones.setToolTip(T("Light, and you can go on animating it there."))
        self.exact = QtWidgets.QRadioButton(T("Exact shape (Alembic)"))
        self.exact.setToolTip(T("Every frame looks as in Maya, also with free stretch. It has no bones there, and the file is large."))
        self.bones.setChecked(True)
        self._picked = False  # has the user chosen one of the two?
        for r in (self.bones, self.exact):
            r.clicked.connect(self._shape_picked)
        wl.addLayout(win._row(self.bones, self.exact))
        self.stretch_lbl = win._note(T("This character has free stretch. Only Exact shape (Alembic) keeps it as it is."))
        self.stretch_lbl.hide()
        wl.addWidget(self.stretch_lbl)

        f = win._form()
        self.first, self.last = NoWheelSpinBox(), NoWheelSpinBox()
        for s in (self.first, self.last):
            s.setRange(-100000, 1000000)
        a, b = render_export.frames()
        self.first.setValue(a)
        self.last.setValue(b)
        self._range = (a, b)
        f.addRow(T("Frames"), win._row(self.first, self.last, win._btn(T("From the time slider"), self.slider_range)))
        self.size = win._combo([(1.0, T("As in Maya"))])
        self.size.setToolTip(T("MMD models are about 20 cm tall in Maya. Light and focus look right at life size."))
        f.addRow(T("Size"), self.size)
        self.camera = win._combo([(NONE, T("No camera"))])
        f.addRow(T("Camera"), self.camera)
        self.folder = QtWidgets.QLineEdit(saved.get("folder") or "")
        self.folder.setPlaceholderText(render_export.suggested_folder())
        f.addRow(T("Folder"), win._row(self.folder, win._btn(T("Choose…"), self.choose_folder), stretches=(3, 1)))
        wl.addLayout(f)
        self.go = win._btn(T("Send to Blender"), self.send, primary=True)

        self.done_g, dl = win._group(T("Result"))
        self.done_lbl = win._note("")
        self.open_btn = win._btn(T("Open in Blender"), self.open_result)
        dl.addWidget(self.done_lbl)
        dl.addLayout(win._row(self.open_btn, win._btn(T("Open the folder"), lambda: programs.show(self.report["folder"]))))
        self.done_g.hide()

        for r in (self.to_blender, self.to_unreal):
            r.toggled.connect(lambda on: on and self._target_changed())
        self.page = win._page("export", t_g, w_g, self.go, self.done_g)
        self._show_target()

    # -- what the page shows
    @property
    def target(self):
        return "unreal" if self.to_unreal.isChecked() else "blender"

    def _show_target(self):
        unreal = self.target == "unreal"
        self.blender_box.setVisible(not unreal)
        self.unreal_box.setVisible(unreal)
        self.go.setText(T("Send to Unreal") if unreal else T("Send to Blender"))

    def _target_changed(self):
        self._show_target()
        self.win._run(self._look_for_programs)

    def _shape_picked(self, *_):
        self._picked = True

    def refresh(self):
        """The page is shown: what is in the scene now?"""
        with self.win._inputs.quiet():
            self._refresh()

    def _refresh(self):
        self.folder.setPlaceholderText(render_export.suggested_folder())
        if (self.first.value(), self.last.value()) == self._range:  # the user has not typed other frames
            self.slider_range()
        self._fill(self.camera, [(NONE, T("No camera"))] + [(c, c.rsplit("|", 1)[-1]) for c in render_export.cameras()])
        tall, stretch = 0.0, False
        if cmds.ls(type="mesh"):
            try:
                tall, stretch = render_export.height(), render_export.has_stretch()
            except RuntimeError:  # several characters and none is chosen: the export asks
                pass
        self.stretch_lbl.setVisible(stretch)
        if not self._picked:
            (self.exact if stretch else self.bones).setChecked(True)
        big = render_export.life_size(tall)
        rows = [(1.0, T("As in Maya") + (" ({:.0f} cm)".format(tall) if tall else ""))]
        if big != 1.0:
            rows.insert(0, (big, T("Life size") + " ({:.0f} cm)".format(tall * big)))
        self._fill(self.size, rows)
        self._look_for_programs()

    @staticmethod
    def _fill(combo, rows):
        """New rows; the chosen one stays when it is still there."""
        old = [(combo.itemData(i), combo.itemText(i)) for i in range(combo.count())]
        if old == rows:
            return
        kept = combo.currentData() if combo.count() > 1 else None
        combo.blockSignals(True)
        combo.clear()
        for data, text in rows:
            combo.addItem(text, data)
        combo.setCurrentIndex(next((i for i, r in enumerate(rows) if r[0] == kept), 0))
        combo.blockSignals(False)

    def _look_for_programs(self):
        if self.target == "blender":
            path = programs.find_blender()
            version = programs.blender_version(path) if path else None
            self.blender_lbl.setText("Blender {}.{} · {}".format(version[0], version[1], path) if version else
                                     T("Blender was not found. Choose it, or only the files are written."))
            return
        chosen, saved = self.project.currentData(), (settings.get("export") or {}).get("project")
        first = self.project.count() == 1
        paths = programs.recent_projects()[:12]
        for p in (saved, chosen):
            if p and p not in paths and os.path.isfile(p):
                paths.insert(0, p)
        self._fill(self.project, [(NONE, T("Only write the files"))] + [
            (p, "{} · {}".format(os.path.splitext(os.path.basename(p))[0], os.path.dirname(p))) for p in paths])
        if first and saved in paths:
            self.project.setCurrentIndex(self.project.findData(saved))

    # -- buttons
    def slider_range(self):
        self._range = render_export.frames()
        self.first.setValue(self._range[0])
        self.last.setValue(self._range[1])

    def choose_blender(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self.win, "Blender", os.path.dirname(programs.find_blender() or ""),
                                                        "Blender (*.exe)" if programs.WINDOWS else "")
        if not path:
            return
        program = programs.blender_program(path)
        if not program or not programs.blender_version(program):
            raise RuntimeError(T("This is not Blender: {}").format(path))
        settings.set_value("blender_path", program)
        self._look_for_programs()

    def choose_project(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self.win, "Unreal", os.path.dirname(self.project.currentData() or ""),
                                                        "Unreal (*.uproject)")
        if path:
            path = os.path.normpath(path)
            if self.project.findData(path) < 0:
                self.project.addItem("{} · {}".format(os.path.splitext(os.path.basename(path))[0], os.path.dirname(path)), path)
            self.project.setCurrentIndex(self.project.findData(path))

    def choose_folder(self):
        path = QtWidgets.QFileDialog.getExistingDirectory(self.win, T("Folder"), self.folder.text() or render_export.suggested_folder())
        if path:
            self.folder.setText(os.path.normpath(path))

    def send(self):
        target, folder = self.target, self.folder.text().strip().strip('"')
        project = self.project.currentData() if target == "unreal" else None
        if project and programs.is_open(project):
            raise RuntimeError(T("The project is open in Unreal. Close it first."))
        settings.set_value("export", {"target": target, "folder": folder, "project": project or
                                      (settings.get("export") or {}).get("project", "")})
        self.done_g.hide()
        self.report = self.win._with_loading(self.go.text(), lambda p: render_export.export(
            target, folder or render_export.suggested_folder(), first=self.first.value(), last=self.last.value(),
            shape="exact" if self.exact.isChecked() else "bones", camera=self.camera.currentData() or None,
            project=project or None, size=float(self.size.currentData() or 1.0), progress=p))
        self.show_report()

    def show_report(self):
        r = self.report
        self.open_btn.setText(T("Open in Blender") if r["target"] == "blender" else T("Open in Unreal"))
        self.open_btn.setVisible(bool(r["result"]))
        self.done_lbl.setText(summary(r))
        self.done_g.show()
        self.win._toast(summary(r).splitlines()[0])

    def open_result(self):
        if self.report["target"] == "blender":
            programs.show(self.report["result"], self.report.get("program"))
        else:
            programs.show(self.report["result"])


def summary(r):
    """What the export did, for people."""
    place = os.path.basename(r["result"]) if r["result"] else os.path.basename(r["folder"])
    rows = [T("Exported: {}").format(place) + " · " + T("frames {} to {}").format(*r["frames"])]
    if r["target"] == "unreal" and r["result"]:
        rows.append(T("In the Content Browser: {} · level sequence {}").format(r["content"], r.get("shot") or "-"))
    if r["target"] == "unreal" and not r["result"] and not r["warnings"]:
        rows.append(programs.unreal_by_hand())
    if r["hidden"]:
        rows.append(T("Hidden meshes were left out: {}").format(", ".join(r["hidden"][:5])))
    return "\n".join(rows + ["•  " + w for w in r["warnings"]])
