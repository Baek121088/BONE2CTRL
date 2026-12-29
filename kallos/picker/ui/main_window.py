"""Main Window for the Arugs Maya 2022-2027 Animation Picker plugin."""

from __future__ import annotations

import copy
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from kallos.qt_compat import (
    QAction,
    QActionGroup,
    QtCore,
    QtGui,
    QtWidgets,
    enum_int,
    exec_qt,
    maya_version_str,
    qt_enum,
    text_width,
)

from kallos import ui_scale
from kallos.picker import __title__
from kallos.picker.ai import autofill, extras
from kallos.picker.ai.learning import Memory
from kallos.picker.core.extractor import ExtractionResult
from kallos.picker.core.maya_bridge import BaseMayaBackend, get_maya_backend, get_maya_main_window
from kallos.picker.core.models import PickerButtonData, PickerDocument
from kallos.picker.core.presets import LIMB_GROUPS, PresetRegistry, apply_slot_assignments
from kallos.picker.core.scene_store import SceneStore
from kallos.picker.core.storage import SessionStore, load_argus_file, save_argus_file
from kallos.picker.ui.canvas import PickerCanvas
from kallos.picker.ui.dialogs import (
    AIAssignDialog,
    AboutDialog,
    ButtonEditorDialog,
    SavePresetDialog,
    SettingsDialog,
)
from kallos.picker.ui.flow import ElidedLabel, FlowLayout, group
from kallos.picker.ui.theme import MAYA_ARUGS_QSS
from kallos.picker.ui.viewport_focus import ViewportFocus
from kallos.picker.i18n import t

try:  # edits follow Maya's Ctrl+Z / Ctrl+Y
    from kallos import ui_undo
    from kallos.ui_state import InputTracker
except Exception:  # outside Maya
    ui_undo = None
    InputTracker = None


_WINDOW_INSTANCE: Optional["ArugsMainWindow"] = None


def _views_of(answer: Any) -> Dict[str, str]:
    """{"arm_l": "fk"}: the IK or FK side of each limb that the rig shows now."""
    out = {}
    for limb, _label in LIMB_GROUPS:
        kind, side = limb.split("_")
        turning = ("shoulder_fk", "elbow_fk", "wrist_fk") if kind == "arm" else ("thigh_fk", "knee_fk", "ankle_fk")
        seen = [s for s in answer.slots if s not in answer.veiled]
        ik = "%s_ik_%s" % (kind, side) in seen
        fk = any("%s_%s" % (p, side) in seen for p in turning)
        if ik != fk:
            out[limb] = "ik" if ik else "fk"
    return out


class ArugsMainWindow(QtWidgets.QMainWindow):
    """Main editor-style window for Arugs with File, Edit, Preset, About and AI menus."""

    OBJECT_NAME = "ArugsMainWindow"

    def __init__(
        self,
        backend: Optional[BaseMayaBackend] = None,
        registry: Optional[PresetRegistry] = None,
        session_store: Optional[SessionStore] = None,
        parent: Optional[QtWidgets.QWidget] = None,
        embedded: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName(self.OBJECT_NAME)
        self.embedded = embedded
        if embedded:
            # BONE2CTRL: lives inside the main window and follows its style sheet.
            self.setWindowFlags(qt_enum(QtCore.Qt, "WindowType", "Widget"))
        else:
            self.setStyleSheet(MAYA_ARUGS_QSS)
        self.resize(740, 780)

        self.backend = backend or get_maya_backend()
        self.registry = registry or PresetRegistry()
        self.session_store = session_store or SessionStore()
        self._settings = self.session_store.load_settings()
        self._memory = Memory(self.session_store.config_dir)
        self._store = SceneStore(self.backend, self.session_store.config_dir)
        self._leaving = False  # another scene is being opened: nothing of the old picker may get into it
        self._store_timer = QtCore.QTimer(self)
        self._store_timer.setSingleShot(True)
        self._store_timer.setInterval(300)
        self._store_timer.timeout.connect(self._store_now)
        self._viewport_focus = ViewportFocus(self, self.backend, get_maya_main_window,
                                             enabled=bool(self._settings.get("viewport_to_front", True)))

        self.current_file: Optional[Path] = None
        self.is_dirty: bool = False
        self.document: PickerDocument = self.registry.create_default_document()
        self._preset_actions: Dict[str, QAction] = {}
        self._selection_job_id: Optional[int] = None
        self._ai_dialog: Optional[AIAssignDialog] = None
        self._doc_serial = 0
        self._doc_base: dict = {}
        self._inputs = None

        self._build_menu_bar()
        self._build_central_area()
        self._build_status_bar()

        self._open_picker_of_scene()
        self._refresh_all_views()
        self._new_undo_base()
        self._track_view_options()

        self._scene_watch = self.backend.watch_scene(
            self._before_save, self._leave_scene, self._scene_opened, self._store_now)
        if self._settings.get("sync_maya_selection", True):
            self._selection_job_id = self.backend.register_selection_callback(
                self._sync_from_maya_selection
            )

    # ---- UI Construction ----

    def _build_menu_bar(self) -> None:
        mb = self.menuBar()
        mb.clear()

        # 1. File Menu
        self.file_menu = mb.addMenu(t("&File"))

        act_new = self.file_menu.addAction(t("New Picker"))
        act_new.setShortcut(qt_enum(QtGui.QKeySequence, "StandardKey", "New"))
        act_new.triggered.connect(self.new_document)

        act_open = self.file_menu.addAction(t("Open .argus..."))
        act_open.setShortcut(qt_enum(QtGui.QKeySequence, "StandardKey", "Open"))
        act_open.triggered.connect(self.open_file_dialog)

        self.recent_menu = self.file_menu.addMenu(t("Open Recent"))
        self._rebuild_recent_menu()

        self.file_menu.addSeparator()

        act_save = self.file_menu.addAction(t("Save"))
        act_save.setShortcut(qt_enum(QtGui.QKeySequence, "StandardKey", "Save"))
        act_save.triggered.connect(self.save_file)

        act_save_as = self.file_menu.addAction(t("Save As..."))
        act_save_as.setShortcut(QtGui.QKeySequence("Ctrl+Shift+S"))
        act_save_as.triggered.connect(self.save_file_as)

        self.file_menu.addSeparator()

        act_exit = self.file_menu.addAction(t("Exit"))
        act_exit.triggered.connect(self.close)

        # 2. Edit Menu
        self.edit_menu = mb.addMenu(t("&Edit"))

        act_add_manual = self.edit_menu.addAction(t("Add Custom Button (Ctrl+Alt+Click)"))
        act_add_manual.triggered.connect(self.add_custom_button_center)

        act_edit_sel = self.edit_menu.addAction(t("Edit Selected Button..."))
        act_edit_sel.triggered.connect(self.edit_selected_button)

        act_assign_sel = self.edit_menu.addAction(t("Assign Maya Selection to Selected Button"))
        act_assign_sel.triggered.connect(self.assign_maya_selection_to_selected_button)

        act_del_sel = self.edit_menu.addAction(t("Delete Selected Button(s)"))
        act_del_sel.triggered.connect(self._delete_selected_buttons)

        act_clear_page = self.edit_menu.addAction(t("Clear Current Preset Buttons"))
        act_clear_page.triggered.connect(self.clear_current_page_buttons)

        self.edit_menu.addSeparator()

        act_frame = self.edit_menu.addAction(t("Frame Selected (Zoom)"))
        act_frame.setShortcut(QtGui.QKeySequence("F"))
        act_frame.triggered.connect(self.frame_selected_controls)

        act_frame_all = self.edit_menu.addAction(t("Reset Zoom / Frame All"))
        act_frame_all.setShortcut(QtGui.QKeySequence("A"))
        act_frame_all.triggered.connect(self._reset_canvas_view)

        self.edit_menu.addSeparator()

        self.act_toggle_guides = self.edit_menu.addAction(t("Show Unassigned Preset Guides"))
        self.act_toggle_guides.setCheckable(True)
        self.act_toggle_guides.setChecked(bool(self._settings.get("show_template_guides", True)))
        self.act_toggle_guides.toggled.connect(self._toggle_guides)
        self.act_toggle_guides.triggered.connect(self._ask_for_guides)

        act_settings = self.edit_menu.addAction(t("Settings..."))
        act_settings.triggered.connect(self.open_settings_dialog)

        # 3. Preset Menu (extensible for future presets!)
        self.preset_menu = mb.addMenu(t("&Preset"))
        self._rebuild_preset_menu()

        # 4. About Menu
        self.about_menu = mb.addMenu(t("&About"))
        act_about = self.about_menu.addAction(t("About Picker"))
        act_about.triggered.connect(self.open_about_dialog)

        act_shortcuts = self.about_menu.addAction(t("Keyboard & Mouse Shortcuts").replace("&", "&&"))
        act_shortcuts.triggered.connect(self.open_about_dialog)

        # 5. AI Menu: the button does the usual thing at once, everything else is here
        self.ai_menu = mb.addMenu(t("A&I"))
        self.ai_menu.setToolTipsVisible(True)

        act_auto = self.ai_menu.addAction(t("Auto Assign"))
        act_auto.setShortcut(QtGui.QKeySequence("Ctrl+I"))
        act_auto.setToolTip(t("The built-in AI fills the picker: offline, no API key"))
        act_auto.triggered.connect(lambda: self.auto_assign())

        act_ai = self.ai_menu.addAction(t("AI Assign (Report and Options)..."))
        act_ai.triggered.connect(lambda: self.open_ai_dialog("builtin"))

        self.ai_menu.addSeparator()

        act_chatbot = self.ai_menu.addAction(t("Chatbot Mode (Extract Prompt -> Paste Code)..."))
        act_chatbot.setShortcut(QtGui.QKeySequence("Ctrl+B"))
        act_chatbot.setToolTip(t("Extract visible curves as a prompt for ChatGPT / Gemini / Claude"))
        act_chatbot.triggered.connect(lambda: self.open_ai_dialog("chatbot"))

        act_api = self.ai_menu.addAction(t("AI Agent (API Key)..."))
        act_api.triggered.connect(lambda: self.open_ai_dialog("api"))

        act_cli = self.ai_menu.addAction(t("Local CLI Agent (Codex / Claude / Antigravity)..."))
        act_cli.triggered.connect(lambda: self.open_ai_dialog("cli"))

    def _rebuild_preset_menu(self) -> None:
        self.preset_menu.clear()
        self._preset_actions.clear()
        group = QActionGroup(self)
        group.setExclusive(True)

        for preset in self.registry.list_presets():
            act = self.preset_menu.addAction(t(preset.name))
            act.setCheckable(True)
            act.setChecked(preset.preset_id == self.document.active_preset)
            act.setToolTip(preset.description)
            act.triggered.connect(lambda _checked=False, pid=preset.preset_id: self.switch_preset(pid))
            group.addAction(act)
            self._preset_actions[preset.preset_id] = act

        self.preset_menu.addSeparator()

        act_save_preset = self.preset_menu.addAction(t("Save Current Layout as Preset..."))
        act_save_preset.triggered.connect(self.save_current_as_preset)

        act_reload = self.preset_menu.addAction(t("Reload Presets"))
        act_reload.triggered.connect(self.reload_presets)

        act_folder = self.preset_menu.addAction(t("Open Presets Folder"))
        act_folder.triggered.connect(self.open_presets_folder)

    def _rebuild_recent_menu(self) -> None:
        self.recent_menu.clear()
        recent = self.session_store.get_recent_files()
        if not recent:
            empty = self.recent_menu.addAction(t("(No recent .argus files)"))
            empty.setEnabled(False)
            return
        for path_str in recent:
            act = self.recent_menu.addAction(Path(path_str).name)
            act.setToolTip(path_str)
            act.triggered.connect(lambda _checked=False, p=path_str: self.load_file(Path(p)))

    def _build_central_area(self) -> None:
        container = QtWidgets.QWidget(self)
        vbox = QtWidgets.QVBoxLayout(container)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        # Top control strip: wraps group by group when the window is narrow
        bar = QtWidgets.QFrame(container)
        bar.setObjectName("PickerBar")
        if not self.embedded:
            bar.setStyleSheet(
                "QFrame { background-color: #3E3E3E; border-bottom: 1px solid #2C2C2C; }"
            )
        flow = FlowLayout(bar)
        flow.setContentsMargins(8, 5, 8, 5)

        self.preset_combo = QtWidgets.QComboBox()
        self.preset_combo.setMinimumWidth(108)
        self._populate_preset_combo()
        self.preset_combo.currentIndexChanged.connect(self._on_preset_combo_changed)
        flow.add(group(bar, QtWidgets.QLabel(t("Preset:")), self.preset_combo))

        self.ns_combo = QtWidgets.QComboBox()
        self.ns_combo.setMinimumWidth(82)
        self.ns_combo.setEditable(True)
        self.ns_combo.currentTextChanged.connect(self._on_namespace_changed)
        self.ns_combo.activated.connect(lambda *_: self._commit_doc("namespace"))
        self.ns_combo.lineEdit().editingFinished.connect(lambda: self._commit_doc("namespace"))
        ns_refresh = QtWidgets.QPushButton(t("Sync"))
        ns_refresh.setToolTip(t("Refresh Maya namespaces"))
        ns_refresh.clicked.connect(self._refresh_namespaces)
        flow.add(group(bar, QtWidgets.QLabel(t("NS:")), self.ns_combo, ns_refresh))

        self.opacity_slider = QtWidgets.QSlider(qt_enum(QtCore.Qt, "Orientation", "Horizontal"))
        self.opacity_slider.setRange(15, 100)
        init_opacity = int(round(float(self._settings.get("button_opacity", 0.90)) * 100))
        self.opacity_slider.setValue(max(15, min(100, init_opacity)))
        self.opacity_slider.setFixedWidth(84)
        self.opacity_slider.setToolTip(t("Adjust controller button opacity (15% - 100%)"))
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)
        self.opacity_label = QtWidgets.QLabel(f"{self.opacity_slider.value()}%")
        flow.add(
            group(bar, QtWidgets.QLabel(t("Opacity:")), self.opacity_slider, self.opacity_label), right=True
        )

        self.zoom_out_btn = QtWidgets.QPushButton("-")
        self.zoom_out_btn.setFixedWidth(26)
        self.zoom_out_btn.setToolTip(t("Zoom Out (-)"))
        self.zoom_out_btn.clicked.connect(lambda: self.canvas.zoom_at(1.0 / 1.2))

        self.zoom_reset_btn = QtWidgets.QPushButton("100%")
        self.zoom_reset_btn.setToolTip(t("Reset Zoom / Frame All (A) — Select controller & press F to frame"))
        self.zoom_reset_btn.clicked.connect(self._reset_canvas_view)

        self.zoom_in_btn = QtWidgets.QPushButton("+")
        self.zoom_in_btn.setFixedWidth(26)
        self.zoom_in_btn.setToolTip(t("Zoom In (+)"))
        self.zoom_in_btn.clicked.connect(lambda: self.canvas.zoom_at(1.2))
        flow.add(group(bar, self.zoom_out_btn, self.zoom_reset_btn, self.zoom_in_btn, gap=3), right=True)

        self.ai_btn = QtWidgets.QPushButton(t("Auto Assign"))
        self.ai_btn.setProperty("accent", True)
        self.ai_btn.setObjectName("Primary")
        self.ai_btn.setToolTip(t("The built-in AI finds the controllers of the character and makes the buttons: one click, "
                                 "offline. Select a control first when the scene has several characters."))
        self.ai_btn.clicked.connect(lambda: self.auto_assign())
        flow.add(group(bar, self.ai_btn), right=True)

        vbox.addWidget(bar)

        # Top Section Tab Bar (Body | Hands | Foot | future custom sections)
        section_strip = QtWidgets.QFrame(container)
        section_strip.setObjectName("PickerStrip")
        if not self.embedded:
            section_strip.setStyleSheet(
                "QFrame { background-color: #343434; border-bottom: 1px solid #262626; }"
            )
        sec_layout = FlowLayout(section_strip, v_gap=2)
        sec_layout.setContentsMargins(10, 4, 10, 0)

        self.section_tabs = QtWidgets.QTabBar(section_strip)
        self.section_tabs.setDrawBase(False)
        self.section_tabs.setExpanding(False)
        self.section_tabs.currentChanged.connect(self._on_section_tab_changed)
        sec_layout.add(self.section_tabs)

        # Compact per-limb IK / FK display toggles (e.g. Arms=FK, Legs=IK)
        self.limb_toggle_container = QtWidgets.QWidget(section_strip)
        limb_row = QtWidgets.QHBoxLayout(self.limb_toggle_container)
        limb_row.setContentsMargins(0, 0, 0, 4)
        limb_row.setSpacing(4)
        self._limb_buttons: Dict[str, QtWidgets.QPushButton] = {}
        for lg_id, lg_label in LIMB_GROUPS:
            btn = QtWidgets.QPushButton(f"{t(lg_label)}: IK")
            btn.setMinimumHeight(22)
            btn.setToolTip(t("Toggle {label} display between IK and FK (independent per limb)", label=t(lg_label)))
            btn.clicked.connect(lambda _checked=False, lg=lg_id: self.toggle_limb_mode(lg))
            limb_row.addWidget(btn)
            self._limb_buttons[lg_id] = btn
        sec_layout.add(self.limb_toggle_container, right=True)
        vbox.addWidget(section_strip)

        self.canvas = PickerCanvas(container)
        self.canvas.set_show_template_guides(bool(self._settings.get("show_template_guides", True)))
        self.canvas.set_button_opacity(self.opacity_slider.value() / 100.0)
        self.canvas.selection_triggered.connect(self._on_canvas_select)
        self.canvas.selection_cleared.connect(self._on_canvas_clear_selection)
        self.canvas.document_modified.connect(self._mark_dirty)
        self.canvas.custom_button_requested.connect(self._on_create_custom_button_at)
        self.canvas.edit_button_requested.connect(self.edit_button_by_id)
        self.canvas.assign_selection_to_button_requested.connect(self._assign_selection_to_button)
        self.canvas.assign_selection_to_slot_requested.connect(self._assign_selection_to_slot)
        self.canvas.limb_mode_toggle_requested.connect(self.toggle_limb_mode)
        self.canvas.ai_assign_requested.connect(lambda: self.auto_assign())
        self.canvas.entered.connect(self._sync_scene)
        self.canvas.zoom_changed.connect(self._on_zoom_changed)
        self.canvas.status_message.connect(self.show_status)
        vbox.addWidget(self.canvas, 1)

        self.setCentralWidget(container)
        self._refresh_namespaces()

    def _build_status_bar(self) -> None:
        sb = self.statusBar()
        self.status_label = ElidedLabel(
            t("F: Frame Selected  |  Wheel/Alt+RMB: Zoom  |  MMB: Pan  |  Ctrl+Alt+Click: Create  |  Ctrl+Drag: Move")
        )
        sb.addWidget(self.status_label, 1)

        ver = maya_version_str()
        mode_text = t("Standalone Mock") if self.backend.is_mock else (f"Maya {ver}" if ver else "Maya")
        self.runtime_badge = QtWidgets.QLabel(mode_text)
        self.runtime_badge.setProperty("muted", True)
        sb.addPermanentWidget(self.runtime_badge)

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        super().showEvent(event)
        # Room for the widest percentage, so the row does not jump while a value changes
        for widget, pad in ((self.opacity_label, 4), (self.zoom_reset_btn, 14)):
            widget.setMinimumWidth(text_width(widget.fontMetrics(), "100%") + ui_scale.px(pad))
        self._take_newer_picker()
        self._sync_scene()
        self._viewport_focus.start()

    def hideEvent(self, event: QtGui.QHideEvent) -> None:
        self._viewport_focus.stop()
        self._store_now()
        super().hideEvent(event)

    # ---- Refresh & Sync ----

    def show_status(self, text: str) -> None:
        self.status_label.setText(text)

    def _mark_dirty(self) -> None:
        self.is_dirty = True
        self._update_window_title()
        self._commit_doc("pages")
        self._keep_soon()

    # ---- The picker of the scene ----

    def _keep_soon(self) -> None:
        self._leaving = False
        self._store_timer.start()

    def _store_now(self) -> None:
        """Keep the picker with the scene. An empty one only when it replaces another."""
        self._store_timer.stop()
        if self._leaving:
            return
        if self._store.time or any(p.buttons for p in self.document.pages.values()):
            self._store.write(copy.deepcopy(self.document.to_dict()), str(self.current_file or ""))

    def _before_save(self) -> None:
        self._store_now()
        self._store.put_in_scene(str(self.current_file or ""))

    def _leave_scene(self) -> None:
        self._store_now()
        self._leaving = True

    def _scene_opened(self) -> None:
        self._close_ai_dialog()
        self._store = SceneStore(self.backend, self.session_store.config_dir)
        self._open_picker_of_scene()
        self._leaving = False
        self._refresh_namespaces()
        self._refresh_all_views()
        self._new_undo_base()

    def _open_picker_of_scene(self) -> None:
        """The picker that was made in this scene, else the file last used if it fits, else an empty one."""
        self.document, self.current_file, self.is_dirty = self.registry.create_default_document(), None, False
        if not self._open_record(self._store.read()):
            self._restore_last_session_if_enabled()
            self._store.seen(copy.deepcopy(self.document.to_dict()), 0.0)  # opening alone does not change the scene

    def _open_record(self, record: Optional[Dict[str, Any]]) -> bool:
        if record is None:
            return False
        try:
            self.document = PickerDocument.from_dict(record["picker"])
        except Exception:
            return False
        file = Path(record.get("file") or "")
        self.current_file = file if record.get("file") and file.is_file() else None
        self.is_dirty = False
        self._store.seen(copy.deepcopy(self.document.to_dict()), record["time"])
        return True

    def _take_newer_picker(self) -> None:
        """The other picker window (in BONE2CTRL or on its own) may have changed the picker of this scene."""
        record = self._store.read()
        if record is not None and record["time"] > self._store.time and not self._store_timer.isActive() and \
                self._open_record(record):
            self._refresh_all_views()
            self._new_undo_base()

    # ---- Undo / redo (on Maya's undo queue) ----

    def _doc_state(self) -> dict:
        data = self.document.to_dict()
        return copy.deepcopy({k: data[k] for k in ("pages", "active_preset", "active_section", "namespace")})

    def _new_undo_base(self) -> None:
        """Another picker was opened: undo steps of the previous one no longer apply."""
        self._doc_serial += 1
        self._doc_base = self._doc_state()

    def _commit_doc(self, *changed: str) -> None:
        """Record an edit of the parts `changed`; undo shows the page where it was made."""
        new = self._doc_state()
        old = dict(new, **{k: self._doc_base[k] for k in changed if k in self._doc_base})
        self._doc_base = new
        if ui_undo is not None and old != new:
            ui_undo.record(self, [self._doc_serial, old], [self._doc_serial, new])

    def _kallos_restore(self, value) -> None:
        serial, state = value
        if serial != self._doc_serial:
            return
        self.document = PickerDocument.from_dict({**self.document.to_dict(), **state})
        self.is_dirty = True
        self._refresh_all_views()
        self._doc_base = self._doc_state()
        self._keep_soon()

    def _track_view_options(self) -> None:
        if InputTracker is None:
            return
        self._inputs = InputTracker(self)
        sld, guides = self.opacity_slider, self.act_toggle_guides
        self._inputs.add("picker", "opacity", sld.value, sld.setValue, default=90, signal=True)
        self._inputs.add("picker", "guides", guides.isChecked, guides.setChecked, default=True, signal=True)
        # One drag = one step
        sld.valueChanged.connect(lambda *_: None if sld.isSliderDown() else self._inputs.changed())
        sld.sliderReleased.connect(lambda: self._inputs.changed())
        guides.toggled.connect(lambda *_: self._inputs.changed())

    def reset_to_defaults(self) -> None:
        """View options only: the picker buttons and files are not changed."""
        if self._inputs is not None:
            self._inputs.reset("picker")
        self._reset_canvas_view()

    def _update_window_title(self) -> None:
        name = self.current_file.name if self.current_file else self.document.name
        dirty_mark = " *" if self.is_dirty else ""
        self.setWindowTitle(f"{__title__} — {name}{dirty_mark}")

    def _populate_preset_combo(self) -> None:
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        for preset in self.registry.list_presets():
            self.preset_combo.addItem(t(preset.name), preset.preset_id)
        idx = self.preset_combo.findData(self.document.active_preset)
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)
        self.preset_combo.blockSignals(False)

    def _refresh_namespaces(self) -> None:
        current = self.document.namespace
        self.ns_combo.blockSignals(True)
        self.ns_combo.clear()
        self.ns_combo.addItem("")
        for ns in self.backend.list_namespaces():
            self.ns_combo.addItem(ns)
        self.ns_combo.setCurrentText(current)
        self.ns_combo.blockSignals(False)

    def _refresh_all_views(self) -> None:
        preset_def = self.registry.get(self.document.active_preset)
        if preset_def is not None:
            page = self.document.ensure_page(preset_def)
        else:
            page = self.document.get_active_page()

        self._rebuild_section_tabs(page, preset_def)
        self.canvas.set_page(page, preset_def, section=self.document.active_section)
        self._refresh_limb_toggle_buttons()
        self._populate_preset_combo()
        for pid, act in self._preset_actions.items():
            act.setChecked(pid == self.document.active_preset)
        self.ns_combo.blockSignals(True)
        self.ns_combo.setCurrentText(self.document.namespace)
        self.ns_combo.blockSignals(False)
        self._update_window_title()
        self._sync_scene()

    def _sync_scene(self) -> None:
        """Buttons follow the scene: one whose controller is gone is not shown until the controller is back."""
        rows = [b for b in self.document.get_active_page().buttons if b.controls]
        try:
            gone = self.backend.missing_controls({c for b in rows for c in b.controls}, self.document.namespace)
        except Exception:
            gone = set()
        absent = {b.button_id for b in rows if all(c in gone for c in b.controls)}
        self.canvas.set_absent(absent, bool(rows) and len(absent) == len(rows))

    def _rebuild_section_tabs(self, page, preset_def) -> None:
        sections = page.sections or (preset_def.sections if preset_def else [])
        self.section_tabs.blockSignals(True)
        while self.section_tabs.count() > 0:
            self.section_tabs.removeTab(0)

        if not sections:
            idx = self.section_tabs.addTab(t("Body"))
            self.section_tabs.setTabData(idx, "body")
            self.document.active_section = "body"
        else:
            valid_ids = [s.section_id for s in sections]
            if self.document.active_section not in valid_ids:
                self.document.active_section = valid_ids[0]
            for sec in sections:
                idx = self.section_tabs.addTab(t(sec.label))
                self.section_tabs.setTabData(idx, sec.section_id)
                if sec.section_id == self.document.active_section:
                    self.section_tabs.setCurrentIndex(idx)
        self.section_tabs.blockSignals(False)

    def switch_section(self, section_id: str) -> None:
        self.document.active_section = section_id
        for idx in range(self.section_tabs.count()):
            if str(self.section_tabs.tabData(idx)) == section_id:
                self.section_tabs.blockSignals(True)
                self.section_tabs.setCurrentIndex(idx)
                self.section_tabs.blockSignals(False)
                break
        self.canvas.set_active_section(section_id, reset_camera=True)
        self._refresh_limb_toggle_buttons()

    def _on_section_tab_changed(self, index: int) -> None:
        if index < 0:
            return
        sec_id = str(self.section_tabs.tabData(index) or "body")
        self.document.active_section = sec_id
        self.canvas.set_active_section(sec_id, reset_camera=True)
        self._refresh_limb_toggle_buttons()
        self.show_status(t("Switched section to {name}.", name=self.section_tabs.tabText(index)))

    def _refresh_limb_toggle_buttons(self) -> None:
        page = self.document.get_active_page()
        has_limbs = bool(page.limb_modes) and self.document.active_section == "body"
        self.limb_toggle_container.setVisible(has_limbs)
        if not has_limbs:
            return
        for lg_id, lg_label in LIMB_GROUPS:
            btn = self._limb_buttons.get(lg_id)
            if btn is None:
                continue
            # A limb with only one kind of controls has nothing to switch to
            btn.setVisible(not page.auto_filled or len(page.modes_of_limb(lg_id)) > 1)
            mode = page.limb_modes.get(lg_id, "ik").lower()
            btn.setText(f"{t(lg_label)}: {mode.upper()}")
            if mode == "fk":
                btn.setStyleSheet(
                    "QPushButton { background-color: #3E7358; color: #FFFFFF; "
                    "border: 1px solid #2D5742; border-radius: 4px; padding: 2px 7px; font-size: 11px; font-weight: 600; }"
                    "QPushButton:hover { background-color: #4A8768; }"
                )
            else:
                btn.setStyleSheet(
                    "QPushButton { background-color: #456E8A; color: #FFFFFF; "
                    "border: 1px solid #325268; border-radius: 4px; padding: 2px 7px; font-size: 11px; font-weight: 600; }"
                    "QPushButton:hover { background-color: #5285A6; }"
                )

    def set_limb_mode(self, limb_group: str, mode: str) -> None:
        mode_clean = "fk" if mode.lower() == "fk" else "ik"
        page = self.document.get_active_page()
        if page.limb_modes.get(limb_group) == mode_clean:
            return
        page.limb_modes[limb_group] = mode_clean
        self._refresh_limb_toggle_buttons()
        self._mark_dirty()
        self.canvas.update()
        label = dict(LIMB_GROUPS).get(limb_group, limb_group)
        self.show_status(t("{label} switched to {mode} display.", label=t(label), mode=mode_clean.upper()))

    def toggle_limb_mode(self, limb_group: str) -> None:
        page = self.document.get_active_page()
        current = page.limb_modes.get(limb_group, "ik").lower()
        wanted = "fk" if current == "ik" else "ik"
        if page.auto_filled and wanted not in page.modes_of_limb(limb_group):
            self.show_status(t("{label} has no {mode} controllers on this picker.",
                               label=t(dict(LIMB_GROUPS).get(limb_group, limb_group)), mode=wanted.upper()))
            return
        self.set_limb_mode(limb_group, wanted)

    def _on_opacity_changed(self, percent: int) -> None:
        self.opacity_label.setText(f"{percent}%")
        val = percent / 100.0
        self.canvas.set_button_opacity(val)
        self.session_store.save_settings({"button_opacity": val})

    def _sync_from_maya_selection(self) -> None:
        if not self._settings.get("sync_maya_selection", True):
            return
        try:
            self.canvas.set_selected_buttons_by_controls(self.backend.get_selection())
        except Exception:
            pass

    # ---- Session & File Operations ----

    def _restore_last_session_if_enabled(self) -> None:
        if not self._settings.get("auto_reopen_last_file", True):
            return
        scene_path = self.backend.get_current_scene_path()
        last_file = self.session_store.get_last_saved_file(scene_path=scene_path)
        if last_file and last_file.is_file():
            try:
                document = load_argus_file(last_file)
                used = {c for p in document.pages.values() for b in p.buttons for c in b.controls}
                if used and len(self.backend.missing_controls(used, document.namespace)) > 0.5 * len(used):
                    return  # the picker of another character
                self.document = document
                self.current_file = last_file
                self.is_dirty = False
                self.show_status(t("Auto-restored last session picker: {name}", name=last_file.name))
            except Exception as exc:
                self.show_status(t("Could not restore {name}: {error}", name=last_file.name, error=exc))

    def new_document(self) -> None:
        self._close_ai_dialog()
        self.document = self.registry.create_default_document()
        self.current_file = None
        self.is_dirty = False
        self._refresh_all_views()
        self._new_undo_base()
        self._keep_soon()
        self.show_status(t("Created new picker."))

    def open_file_dialog(self) -> None:
        start_dir = str(self.current_file.parent) if self.current_file else str(Path.home())
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            t("Open Picker File"),
            start_dir,
            t("Picker Files (*.argus);;All Files (*)"),
        )
        if file_path:
            self.load_file(Path(file_path))

    def load_file(self, file_path: Path) -> bool:
        try:
            doc = load_argus_file(file_path)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, __title__, t("Failed to open .argus file:\n{error}", error=exc))
            return False

        self._close_ai_dialog()
        self.document = doc
        self.current_file = file_path.resolve()
        self.is_dirty = False
        self.session_store.set_last_saved_file(
            self.current_file, scene_path=self.backend.get_current_scene_path()
        )
        self._rebuild_recent_menu()
        self._refresh_all_views()
        self._new_undo_base()
        self._keep_soon()
        self.show_status(t("Loaded picker: {name}", name=self.current_file.name))
        return True

    def save_file(self) -> bool:
        if self.current_file is None:
            return self.save_file_as()
        return self._write_to_path(self.current_file)

    def save_file_as(self) -> bool:
        default_dir = str(self.current_file.parent) if self.current_file else str(Path.home())
        default_name = str(Path(default_dir) / f"{self.document.name or 'character'}.argus")
        file_path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self,
            t("Save Picker File"),
            default_name,
            t("Picker Files (*.argus)"),
        )
        if not file_path:
            return False
        return self._write_to_path(Path(file_path))

    def _write_to_path(self, target: Path) -> bool:
        try:
            saved = save_argus_file(self.document, target)
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, __title__, t("Failed to save .argus file:\n{error}", error=exc))
            return False

        self.current_file = saved.resolve()
        self.document.name = saved.stem
        self.is_dirty = False
        self.session_store.set_last_saved_file(
            self.current_file, scene_path=self.backend.get_current_scene_path()
        )
        self._rebuild_recent_menu()
        self._update_window_title()
        self.show_status(t("Saved picker: {path}", path=self.current_file))
        return True

    # ---- Preset Operations ----

    def switch_preset(self, preset_id: str) -> None:
        if preset_id == self.document.active_preset:
            return
        self._doc_base = self._doc_state()
        self.document.active_preset = preset_id
        preset_def = self.registry.get(preset_id)
        if preset_def:
            self.document.ensure_page(preset_def)
        self._refresh_all_views()
        self._commit_doc("active_preset", "active_section")
        self.show_status(t("Switched preset to {name}.", name=t(preset_def.name) if preset_def else preset_id))

    def _on_preset_combo_changed(self, _index: int) -> None:
        pid = str(self.preset_combo.currentData())
        if pid:
            self.switch_preset(pid)

    def save_current_as_preset(self) -> None:
        page = self.document.get_active_page()
        if not page.buttons:
            QtWidgets.QMessageBox.information(
                self, __title__, t("Add at least one button before saving a reusable preset.")
            )
            return
        dlg = ui_scale.dialog(SavePresetDialog(self))
        if exec_qt(dlg) != qt_enum(QtWidgets.QDialog, "DialogCode", "Accepted"):
            return
        vals = dlg.values()
        preset = self.registry.save_page_as_preset(
            page,
            preset_id=vals["preset_id"],
            name=vals["name"],
            description=vals["description"],
        )
        self._rebuild_preset_menu()
        self._populate_preset_combo()
        self.show_status(t("Saved reusable preset '{name}' to Preset menu.", name=preset.name))

    def reload_presets(self) -> None:
        self.registry.reload()
        self._rebuild_preset_menu()
        self._populate_preset_combo()
        self.show_status(t("Reloaded presets."))

    def open_presets_folder(self) -> None:
        folder = self.registry.user_presets_dir
        folder.mkdir(parents=True, exist_ok=True)
        try:
            if os.name == "nt":
                os.startfile(str(folder))  # type: ignore[attr-defined]
            else:
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(folder)))
        except Exception:
            QtWidgets.QMessageBox.information(self, __title__, t("Presets folder:\n{path}", path=folder))

    # ---- Canvas & Manual Editing ----

    def _on_namespace_changed(self, text: str) -> None:
        self.document.namespace = text.strip()
        self._keep_soon()
        self._sync_scene()

    def _on_canvas_select(self, controls: List[str], mode: str) -> None:
        resolved = self.backend.select_controls(
            controls, namespace=self.document.namespace, mode=mode
        )
        if resolved:
            self.show_status(t("Selected: {names}", names=", ".join(resolved)))
        else:
            self.show_status(t("Not found in Maya scene: {names}", names=", ".join(controls)))

    def _on_canvas_clear_selection(self) -> None:
        self.backend.clear_selection()

    def _on_create_custom_button_at(self, nx: float, ny: float) -> None:
        sel = self.backend.get_selection()
        btn = self.canvas.create_custom_button_at(nx, ny, controls=sel)
        if btn is not None:
            if btn.controls:
                self.show_status(
                    t("Created custom button '{label}' assigned to {names}.", label=btn.label, names=", ".join(btn.controls))
                )
            else:
                self.show_status(
                    t("Created custom button '{label}' (double-click to assign controls).", label=btn.label)
                )

    def add_custom_button_center(self) -> None:
        self._on_create_custom_button_at(0.5, 0.5)

    def edit_selected_button(self) -> None:
        ids = self.canvas.selected_button_ids()
        if not ids:
            self.show_status(t("Select a picker button first to edit it."))
            return
        self.edit_button_by_id(ids[0])

    def edit_button_by_id(self, button_id: str) -> None:
        page = self.document.get_active_page()
        btn = page.find_button(button_id)
        if btn is None:
            return
        dlg = ui_scale.dialog(ButtonEditorDialog(btn, self.backend, self))
        before = list(btn.controls)
        if exec_qt(dlg) == qt_enum(QtWidgets.QDialog, "DialogCode", "Accepted"):
            dlg.apply_to_button()
            if btn.controls != before:
                self._remember(btn.slot_id, btn.controls)
            self._mark_dirty()
            self.canvas.update()
            self.show_status(t("Updated button '{label}'.", label=btn.label))

    def assign_maya_selection_to_selected_button(self) -> None:
        ids = self.canvas.selected_button_ids()
        if not ids:
            self.show_status(t("Select a picker button first."))
            return
        self._assign_selection_to_button(ids[0])

    def _assign_selection_to_button(self, button_id: str) -> None:
        sel = [s.split("|")[-1].split(":")[-1] for s in self.backend.get_selection()]
        if not sel:
            self.show_status(t("Select one or more controls in Maya first."))
            return
        btn = self.document.get_active_page().find_button(button_id)
        if btn is None:
            return
        btn.controls = sel
        btn.tooltip = ", ".join(sel)
        self._remember(btn.slot_id, sel)
        self._mark_dirty()
        self.canvas.update()
        self.show_status(t("Assigned {names} to '{label}'.", names=", ".join(sel), label=btn.label))

    def _assign_selection_to_slot(self, slot_id: str) -> None:
        sel = [s.split("|")[-1].split(":")[-1] for s in self.backend.get_selection()]
        if not sel:
            self.show_status(t("Select a controller in Maya first, then right-click the slot."))
            return
        preset = self.registry.get(self.document.active_preset)
        if not preset:
            return
        slot = preset.get_slot(slot_id)
        if not slot:
            return
        page = self.document.get_active_page()
        existing = page.find_by_slot(slot_id)
        if existing:
            existing.controls = sel
        else:
            page.buttons.append(PickerButtonData.from_slot(slot, controls=sel))
        self._remember(slot_id, sel)
        self._mark_dirty()
        self.canvas.update()
        self.show_status(t("Assigned {names} to slot '{label}'.", names=", ".join(sel), label=slot.label))

    def _remember(self, slot_id: Optional[str], controls: List[str]) -> None:
        """The built-in AI learns from a button that was assigned by hand."""
        if not slot_id or slot_id.startswith(extras.SLOT_PREFIX):
            return
        try:
            names = [s for s in self.backend.get_selection()] + list(controls)
            marks = next((m for m in map(self.backend.rig_marks, names[:4]) if m), [])
            self._memory.learn(marks, slot_id, list(controls))
        except Exception:
            return  # learning is a bonus: the button itself is already assigned
        if self._ai_dialog is not None:
            self._ai_dialog.refresh_memory_label()

    def _delete_selected_buttons(self) -> None:
        removed = self.canvas.delete_selected_buttons()
        if removed:
            self.show_status(t("Deleted {count} button(s).", count=removed))

    def clear_current_page_buttons(self) -> None:
        page = self.document.get_active_page()
        if not page.buttons:
            return
        reply = QtWidgets.QMessageBox.question(
            self,
            __title__,
            t("Clear all {count} buttons on '{name}'?", count=len(page.buttons), name=page.name),
        )
        if reply == qt_enum(QtWidgets.QMessageBox, "StandardButton", "Yes"):
            page.buttons.clear()
            page.auto_filled = False
            self._mark_dirty()
            self.canvas.update()
            self.show_status(t("Cleared all buttons on '{name}'.", name=page.name))

    def _toggle_guides(self, checked: bool) -> None:
        self.canvas.set_show_template_guides(checked)
        self.session_store.save_settings({"show_template_guides": checked})

    def _ask_for_guides(self, checked: bool) -> None:
        """Asked for by hand: also on a page the AI has filled, to add a control it did not find."""
        page = self.document.get_active_page()
        if checked and page.auto_filled:
            page.auto_filled = False
            self._refresh_limb_toggle_buttons()
            self.canvas.update()

    def _on_zoom_changed(self, zoom: float) -> None:
        self.zoom_reset_btn.setText(f"{int(round(zoom * 100))}%")

    def _reset_canvas_view(self) -> None:
        self.canvas.reset_view()

    def frame_selected_controls(self) -> None:
        """Frame selected button(s); auto-switches section tab if matched selection is in another tab."""
        if not self.canvas.selected_button_ids():
            matched_sec = self.canvas.set_selected_buttons_by_controls(self.backend.get_selection())
            if matched_sec and matched_sec != self.document.active_section:
                self.switch_section(matched_sec)
                self.canvas.set_selected_buttons_by_controls(self.backend.get_selection())
        else:
            # If selected button belongs to another section, switch to it before framing
            page = self.document.get_active_page()
            for bid in self.canvas.selected_button_ids():
                b = page.find_button(bid)
                if b and b.section != self.document.active_section:
                    self.switch_section(b.section)
                    break
        self.canvas.frame_selected()

    # ---- AI Workflow ----

    def auto_assign(self, roots: Optional[List[str]] = None, quiet: bool = False,
                    keep_other: bool = False) -> Dict[str, Any]:
        """The built-in AI fills the picker at once, one undo step. Returns {"buttons", "more", "doubtful", "message"}.

        The character is the one of the selection, else the one of this picker, else the main one of the scene.
        keep_other: an unsaved picker of another character is first written to a file, {"kept": its path}."""
        active = self.registry.get(self.document.active_preset)
        names = [self.document.active_preset] if active is not None and active.slots else ["ik_biped"]
        if names[0] in ("ik_biped", "fk_biped"):
            names += [p for p in ("ik_biped", "fk_biped") if p not in names]
        presets = [p for p in map(self.registry.get, names) if p is not None]
        if roots is None:
            old, space = self.document.root_controller, self.document.namespace
            roots = self.backend.get_selection() + ([f"{space}:{old}" if space else old] if old else [])
        start = time.time()
        QtWidgets.QApplication.setOverrideCursor(qt_enum(QtCore.Qt, "CursorShape", "WaitCursor"))
        try:
            hidden = bool(self.session_store.load_settings().get("fill_hidden", True))
            fill = autofill.run(self.backend, presets, roots, hidden, self._memory)
            if roots and fill.best < 20:
                # A control of the face or a prop is selected: it is not part of the body, take the whole character
                whole = autofill.run(self.backend, presets, [], hidden, self._memory)
                if whole.best > fill.best and (not fill.usable or
                                               whole.extraction.namespace == fill.extraction.namespace):
                    fill = whole
        except Exception as exc:
            return self._auto_result(0, 0, 0, t("Error: {error}", error=exc), quiet, failed=True)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        if fill.nothing:
            return self._auto_result(0, 0, 0, t("No visible controllers (curves) were found in the scene."), quiet, True)
        if not fill.usable:
            return self._auto_result(0, 0, 0, t(
                "Only {count} controller(s) fit this preset. This does not look like a two-legged character, or "
                "its controllers are hidden.", count=fill.best), quiet, True)
        kept = ""
        if self._is_other_character(fill):
            if keep_other:
                try:
                    kept = self._keep_document()
                except Exception as exc:
                    return self._auto_result(0, 0, 0, t("Failed to save .argus file:\n{error}", error=exc), quiet, True)
                self.new_document()
            # Its file must not be overwritten with this character by a quick Ctrl+S
            self.current_file, self.document.name = None, "character"
        if active is None or not active.slots:
            self.document.active_preset = names[0]
        more = self._apply_builtin(fill.answers, fill.extraction)
        count, doubtful = len(fill.first.slots), len(fill.first.uncertain)
        text = t("{count} buttons filled, {percent}% sure on average ({seconds} s).", count=count,
                 percent=int(round(fill.first.confidence * 100)), seconds="%.1f" % (time.time() - start))
        if more:
            text += " " + t("{count} more buttons on the 'More' tab.", count=more)
        if doubtful:
            text += " " + t("{count} doubtful: see AI > AI Assign.", count=doubtful)
        return dict(self._auto_result(count, more, doubtful, text, quiet), kept=kept)

    def _is_other_character(self, fill: Any) -> bool:
        """The open picker has buttons, and they belong to another character than the one that was just read."""
        there = {c for page in self.document.pages.values() for b in page.buttons for c in b.controls}
        if len(there) < 6:
            return False
        if not there & {c for a in fill.answers.values() for rows in a.slots.values() for c in rows}:
            return True
        # The same rig twice in the scene: it is another one while the old name space still has its controllers
        space = self.document.namespace
        return space != fill.extraction.namespace and \
            len(self.backend.missing_controls(there, space)) < 0.5 * len(there)

    def _keep_document(self) -> str:
        """Write unsaved buttons to the backup folder. Returns the path, or "" when there was nothing to keep."""
        if not self.is_dirty:
            return ""
        folder = Path(self.session_store.config_dir) / "backup"
        folder.mkdir(parents=True, exist_ok=True)
        name = time.strftime("picker_%Y%m%d_%H%M%S")
        path, k = folder / (name + ".argus"), 2
        while path.exists():
            path, k = folder / ("%s_%d.argus" % (name, k)), k + 1
        return str(save_argus_file(copy.deepcopy(self.document), path))

    def _auto_result(self, count: int, more: int, doubtful: int, text: str, quiet: bool,
                     failed: bool = False) -> Dict[str, Any]:
        self.show_status(text)
        if failed and not quiet:
            QtWidgets.QMessageBox.information(self, __title__, t("The picker was not changed.") + "\n\n" + text)
        return {"buttons": count, "more": more, "doubtful": doubtful, "message": text}

    def open_ai_dialog(self, initial_tab: str = "builtin") -> None:
        """Open the AI window next to Maya (not modal), so controllers can be picked in the viewport."""
        if self._ai_dialog is not None:
            self._ai_dialog.show_tab(initial_tab)
            self._ai_dialog.showNormal()
            self._ai_dialog.raise_()
            self._ai_dialog.activateWindow()
            return
        dlg = AIAssignDialog(
            backend=self.backend,
            registry=self.registry,
            session_store=self.session_store,
            active_preset_id=self.document.active_preset,
            initial_root=self.document.root_controller,
            initial_tab=initial_tab,
            parent=self,
            apply_builtin=self._apply_builtin,
            memory=self._memory,
        )
        ui_scale.dialog(dlg)
        self._ai_dialog = dlg
        dlg.setModal(False)
        dlg.finished.connect(self._on_ai_dialog_finished)
        dlg.show()

    def _close_ai_dialog(self) -> None:
        """The AI window belongs to the picker it was opened for."""
        if self._ai_dialog is not None:
            self._ai_dialog.reject()

    def _on_ai_dialog_finished(self, result: int) -> None:
        dlg, self._ai_dialog = self._ai_dialog, None
        if dlg is None:
            return
        dlg.deleteLater()
        if result == enum_int(qt_enum(QtWidgets.QDialog, "DialogCode", "Accepted")):
            if dlg.parsed_assignments and dlg.extraction_result:
                self._apply_ai_result(dlg.parsed_assignments, dlg.extraction_result)

    def _apply_builtin(self, answers: Dict[str, Any], extraction: ExtractionResult) -> int:
        """Result of the built-in AI, one undo step. Returns the number of extra buttons."""
        more = {pid: a.extras for pid, a in answers.items()} if self.session_store.load_settings().get(
            "builtin_extras", True) else {}
        views = {pid: _views_of(a) for pid, a in answers.items()}
        return self._apply_ai_result({pid: a.slots for pid, a in answers.items()}, extraction, more, views)

    def _apply_ai_result(self, assignments: Dict[str, Dict[str, List[str]]], extraction: ExtractionResult,
                         more: Optional[Dict[str, List[Dict[str, str]]]] = None,
                         views: Optional[Dict[str, Dict[str, str]]] = None) -> int:
        visible_set = extraction.visible_name_set
        self.document.root_controller = extraction.root_controller
        self.document.namespace = extraction.namespace

        summary_parts: List[str] = []
        total_skipped_hidden = 0
        first_applied_preset: Optional[str] = None
        extra_count = 0

        for pid, slot_map in assignments.items():
            preset_def = self.registry.get(pid)
            if preset_def is None:
                continue
            page = self.document.ensure_page(preset_def)
            res = apply_slot_assignments(
                page,
                preset_def,
                slot_map,
                visible_controls=visible_set,
                preserve_custom_buttons=True,
            )
            page.limb_modes.update((views or {}).get(pid, {}))
            extra_count = max(extra_count, extras.attach(page, (more or {}).get(pid, [])))
            total_skipped_hidden += len(res["skipped_hidden"])
            summary_parts.append(t("{name}: {count} assigned", name=t(preset_def.name), count=res["assigned_count"]))
            if first_applied_preset is None and res["assigned_count"] > 0:
                first_applied_preset = pid

        if first_applied_preset and first_applied_preset != self.document.active_preset:
            # Keep user's current preset if it was also updated; otherwise switch to updated preset
            if self.document.active_preset not in assignments:
                self.document.active_preset = first_applied_preset

        self._mark_dirty()
        self._refresh_all_views()

        summary_msg = t("AI Auto-Assign complete — {summary}", summary=", ".join(summary_parts))
        if total_skipped_hidden:
            summary_msg += t(" ({count} hidden/invalid controls blocked)", count=total_skipped_hidden)
        self.show_status(summary_msg)
        return extra_count

    # ---- Settings & About ----

    def open_settings_dialog(self) -> None:
        dlg = ui_scale.dialog(SettingsDialog(self.session_store, self))
        if exec_qt(dlg) == qt_enum(QtWidgets.QDialog, "DialogCode", "Accepted"):
            self._settings = self.session_store.load_settings()
            guides = bool(self._settings.get("show_template_guides", True))
            self.act_toggle_guides.setChecked(guides)
            self.canvas.set_show_template_guides(guides)
            self._viewport_focus.set_enabled(bool(self._settings.get("viewport_to_front", True)))
            self.show_status(t("Settings saved."))

    def open_about_dialog(self) -> None:
        dlg = ui_scale.dialog(AboutDialog(is_mock=self.backend.is_mock, parent=self))
        exec_qt(dlg)

    # ---- Lifecycle ----

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        self._close_ai_dialog()
        self._viewport_focus.stop()
        self._store_now()
        self.backend.unwatch_scene(self._scene_watch)
        self._scene_watch = []
        self.backend.remove_selection_callback(self._selection_job_id)
        self._selection_job_id = None
        super().closeEvent(event)


def show_arugs_window(dockable: bool = False) -> ArugsMainWindow:
    """Create or raise the singleton Arugs Picker window inside Maya 2022-2027 or standalone."""
    global _WINDOW_INSTANCE

    if _WINDOW_INSTANCE is not None:
        try:
            if _WINDOW_INSTANCE.isVisible():
                _WINDOW_INSTANCE.raise_()
                _WINDOW_INSTANCE.activateWindow()
                return _WINDOW_INSTANCE
            _WINDOW_INSTANCE.close()
            _WINDOW_INSTANCE.deleteLater()
        except RuntimeError:
            pass
        _WINDOW_INSTANCE = None

    parent = get_maya_main_window()
    _WINDOW_INSTANCE = ArugsMainWindow(parent=parent)
    _WINDOW_INSTANCE.show()
    _WINDOW_INSTANCE.raise_()
    _WINDOW_INSTANCE.activateWindow()
    return _WINDOW_INSTANCE
