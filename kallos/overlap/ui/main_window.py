"""Clean, Overlap Helper-inspired floating PySide2/PySide6 UI for ApexOverlap v2.0 (Maya 2022-2027).

Design principles:
- Floating Maya tool window by default (NEVER auto-docks into Maya's sidebar)
- One compact preset row, no batch library — just 2 focused tabs:
    1. `오버랩 · 물리` (`Overlap`): Chain detection (including multi-branch skirts & Ignore 1st),
       Overlap / Physics / Key Offset modes, collapsible Wind & Colliders and Advanced (Aim Axis,
       Per-Axis Scale, Falloff Ramp).
    2. `지글 · 컨트롤` (`Controls`): Overlap Helper-style Surface Jiggle / Fake Muscle & Aux control
       generator with visual shape pills, Orient to World, Soft Selection, Surface/Volume falloff,
       and `Paint | Remove | Smooth | ⚙` weight toolbar + 1-click Spring Bake.
- Strict mouse-wheel guard on all numeric inputs & dropdowns so wheel ALWAYS scrolls the UI cleanly.
"""

from __future__ import annotations

import copy
from dataclasses import replace
from typing import Dict, List, Optional, Sequence

from ...qt_compat import QtCore, QtWidgets, enum_int, is_valid, qt_enum, wrapInstance

from ..constants import (
    AIM_AXIS_OVERRIDES,
    BakeTarget,
    ControlShape,
    FalloffCurve,
    FalloffMode,
    SolverMode,
    TOOL_NAME,
    TOOL_VERSION,
    WORKSPACE_CONTROL_NAME,
)
from ..core.baker import (
    BakeReport,
    bake_attribute_spring,
    bake_chains_overlap,
    get_selected_channelbox_attrs,
    nothing_to_move,
    skip_text,
)
from ..core.colliders import create_capsule_collider_proxy, create_sphere_collider_proxy
from ..core.hierarchy import (
    DRIVEN,
    FIXED,
    PlanEntry,
    axis_to_label,
    detect_chains_from_selection,
    flatten_chains,
    get_timeline_range,
    inspect_chain_nodes,
    shared_anchor_flags,
)
from ..core.jiggle_rig import (
    JiggleControlInfo,
    bake_aux_to_rig_and_cleanup,
    create_aux_overlap_control,
    create_surface_jiggle_control,
    delete_jiggle_control,
    list_jiggle_controls,
    open_paint_tool_settings,
    open_paint_weights_tool,
    recalculate_jiggle_weights,
    set_jiggle_world_orient,
    smooth_jiggle_weights,
    update_jiggle_appearance,
)
from ..core.live_preview import (
    _read_manifest,
    is_live_preview_active,
    settings_plan,
    settle_live_preview,
    start_live_preview_chains,
    stop_live_preview,
    update_live_parameters,
)
from ..core.wind import create_wind_arrow_rig, is_wind_rig
from ..i18n import Translator
from ..presets import PRESET_FIELDS, OverlapSettings, PresetManager, RAMP_PRESET_POINTS, preset_label
from ... import ui_undo
from ...ui_state import InputTracker
from .theme import build_stylesheet
from .widgets import (
    FalloffRampWidget,
    MayaFrameBox,
    ModeSelectorBar,
    NoWheelComboBox,
    NoWheelDoubleSpinBox,
    NoWheelSpinBox,
    SliderSpinRow,
    StatusBanner,
    install_no_wheel_guard,
    WrapLabel,
)


_IN_MAYA = False
try:
    import maya.cmds as _maya_cmds
    import maya.OpenMayaUI as _maya_omui

    if hasattr(_maya_cmds, "workspaceControl"):
        _IN_MAYA = True
except Exception:
    _maya_cmds = None  # type: ignore
    _maya_omui = None  # type: ignore


def _get_maya_main_window() -> Optional[QtWidgets.QWidget]:
    """Return Maya's main QMainWindow so the floating tool stays cleanly above the viewport."""
    if not _IN_MAYA or _maya_omui is None:
        return None
    try:
        ptr = _maya_omui.MQtUtil.mainWindow()
        if ptr:
            return wrapInstance(int(ptr), QtWidgets.QWidget)
    except Exception:
        pass
    return None


def _delete_existing_workspace_control() -> None:
    """Clean up any leftover v1.x docked workspaceControl so Maya's sidebar stays free."""
    if not _IN_MAYA or _maya_cmds is None:
        return
    try:
        if _maya_cmds.workspaceControl(WORKSPACE_CONTROL_NAME, query=True, exists=True):
            _maya_cmds.workspaceControl(WORKSPACE_CONTROL_NAME, edit=True, close=True)
            _maya_cmds.deleteUI(WORKSPACE_CONTROL_NAME, control=True)
    except Exception:
        pass


def _is_qt_alive(widget: Optional[QtWidgets.QWidget]) -> bool:
    return is_valid(widget)


class ApexOverlapWindow(QtWidgets.QWidget):
    """Focused, Overlap Helper-style floating tool window for Maya 2022-2027."""

    _instance: Optional["ApexOverlapWindow"] = None

    def __init__(
        self,
        parent: Optional[QtWidgets.QWidget] = None,
        lang: str = "ko",
        embedded: bool = False,
    ) -> None:
        maya_parent = parent if parent is not None else _get_maya_main_window()
        super().__init__(parent=maya_parent)
        self.embedded = embedded
        if embedded:
            # BONE2CTRL: a page inside the main window, styled by the toolbox theme.
            self.setWindowFlags(qt_enum(QtCore.Qt, "WindowType", "Widget"))
        else:
            self.setWindowFlags(
                qt_enum(QtCore.Qt, "WindowType", "Window")
                | qt_enum(QtCore.Qt, "WindowType", "WindowTitleHint")
                | qt_enum(QtCore.Qt, "WindowType", "WindowCloseButtonHint")
                | qt_enum(QtCore.Qt, "WindowType", "WindowMinimizeButtonHint")
            )
        self.setObjectName(TOOL_NAME)
        self.setWindowTitle(f"{TOOL_NAME} v{TOOL_VERSION}")
        self.setMinimumWidth(295)
        self.resize(336, 680)

        self.i18n = Translator(lang=lang)
        self._active_chains: List[List[str]] = []
        # The selection that `_active_chains` came from, and the one this tool made itself (after a bake)
        self._capture_sel: List[str] = []
        self._tool_sel: List[str] = []
        self._presets = PresetManager()
        self._collider_nodes: List[str] = []
        self._wind_rig_node: str = ""
        self._syncing_ui: bool = False
        self._playback_before: Optional[List[float]] = None
        self._inputs = InputTracker(self, on_restore=self._after_inputs_restored)

        self.setStyleSheet(build_stylesheet(in_maya=_IN_MAYA or embedded))
        self._build_ui()
        # Protect EVERY numeric input & dropdown from accidental mouse-wheel edits!
        self._wheel_guard = install_no_wheel_guard(self)

        # The first frame depends on the motion before it: played again a moment after a setting changed
        self._settle_timer = self._single_shot(300, self._settle_preview)
        self._follow_timer = self._single_shot(120, self._show_selected_targets)

        self._connect_signals()
        self._apply_translations()
        self._update_physics_visibility()
        with self._inputs.quiet():
            self._sync_timeline_from_maya()
        self._refresh_jiggle_list_ui()
        self._try_adopt_initial_selection()
        self._update_live_button_state()
        self.status_banner.set_status(self.i18n.tr("status_ready"), "info")
        self._selection_job = None
        self._watch_selection()

    def _single_shot(self, msec: int, slot) -> QtCore.QTimer:
        timer = QtCore.QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(msec)
        timer.timeout.connect(slot)
        return timer

    def _watch_selection(self) -> None:
        """Show what the selected controllers would do, before anything is baked."""
        if not _IN_MAYA:
            return
        import maya.api.OpenMaya as om

        def changed(*_args) -> None:
            try:
                if self.isVisible():
                    self._follow_timer.start()
            except RuntimeError:  # the window is gone
                self.stop()

        self._selection_job = om.MEventMessage.addEventCallback("SelectionChanged", changed)

    def stop(self) -> None:
        """Called when the window closes for good."""
        job, self._selection_job = self._selection_job, None
        if job is not None:
            import maya.api.OpenMaya as om

            om.MMessage.removeCallback(job)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if getattr(self, "_selection_job", 0) is None:
            self._watch_selection()
        self._follow_timer.start()

    def closeEvent(self, event) -> None:
        self.stop()
        super().closeEvent(event)

    # ------------------------------------------------------------------
    # UI Construction (Clean Overlap Helper-Style 2-Tab Floating Window)
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root_layout = QtWidgets.QVBoxLayout(self)
        root_layout.setContentsMargins(6, 6, 6, 6)
        root_layout.setSpacing(5)

        # 1. Minimal Single-Line Header (Title + Version + Demo + Lang)
        top_row = QtWidgets.QHBoxLayout()
        top_row.setContentsMargins(2, 0, 2, 0)
        top_row.setSpacing(4)
        self.lbl_title = QtWidgets.QLabel(TOOL_NAME, self)
        self.lbl_title.setProperty("role", "title")
        self.lbl_badge = QtWidgets.QLabel(f"v{TOOL_VERSION}", self)
        self.lbl_badge.setProperty("role", "badge")

        self.btn_lang = QtWidgets.QPushButton("EN", self)
        self.btn_lang.setMinimumWidth(44)
        self.btn_lang.setProperty("variant", "chip")

        top_row.addWidget(self.lbl_title)
        top_row.addWidget(self.lbl_badge)
        top_row.addStretch(1)
        top_row.addWidget(self.btn_lang)
        root_layout.addLayout(top_row)

        # 2. Focused 2-Tab Workspace (Overlap/Physics | Controls/Jiggle)
        self.tabs = QtWidgets.QTabWidget(self)
        self.tabs.addTab(self._wrap_scroll(self._build_overlap_tab()), "")
        self.tabs.addTab(self._wrap_scroll(self._build_controls_tab()), "")
        root_layout.addWidget(self.tabs, 1)

        # 3. Compact Bake Footer (Range + Loop + Target + Collapsible Advanced Bake)
        bake_card = QtWidgets.QFrame(self)
        bake_card.setProperty("card", True)
        bake_lay = QtWidgets.QVBoxLayout(bake_card)
        bake_lay.setContentsMargins(6, 5, 6, 5)
        bake_lay.setSpacing(4)

        range_row = QtWidgets.QHBoxLayout()
        range_row.setSpacing(4)
        self.lbl_frame_range = QtWidgets.QLabel(self)
        self.spin_start = NoWheelDoubleSpinBox(self)
        self.spin_start.setRange(-100000.0, 100000.0)
        self.spin_start.setDecimals(1)
        self.spin_start.setValue(1.0)
        self.spin_start.setButtonSymbols(qt_enum(QtWidgets.QAbstractSpinBox, "ButtonSymbols", "NoButtons"))
        self.spin_start.setFixedWidth(48)
        self.spin_end = NoWheelDoubleSpinBox(self)
        self.spin_end.setRange(-100000.0, 100000.0)
        self.spin_end.setDecimals(1)
        self.spin_end.setValue(49.0)
        self.spin_end.setButtonSymbols(qt_enum(QtWidgets.QAbstractSpinBox, "ButtonSymbols", "NoButtons"))
        self.spin_end.setFixedWidth(48)
        self.btn_sync_range = QtWidgets.QPushButton(self)
        self.btn_sync_range.setProperty("variant", "chip")
        self.chk_loop_mode = QtWidgets.QCheckBox(self)
        range_row.addWidget(self.lbl_frame_range)
        range_row.addWidget(self.spin_start)
        range_row.addWidget(QtWidgets.QLabel("–", self))
        range_row.addWidget(self.spin_end)
        range_row.addWidget(self.btn_sync_range)
        range_row.addStretch(1)
        range_row.addWidget(self.chk_loop_mode)

        target_row = QtWidgets.QHBoxLayout()
        target_row.setSpacing(4)
        self.lbl_bake_target = QtWidgets.QLabel(self)
        self.cmb_bake_target = NoWheelComboBox(self)
        self._configure_compact_combo(self.cmb_bake_target)
        self.cmb_bake_target.addItem("", BakeTarget.NEW_LAYER_OVERRIDE.value)
        self.cmb_bake_target.addItem("", BakeTarget.NEW_LAYER_ADDITIVE.value)
        self.cmb_bake_target.addItem("", BakeTarget.ACTIVE_LAYER.value)
        self.cmb_bake_target.addItem("", BakeTarget.BASE_ANIMATION.value)
        target_row.addWidget(self.lbl_bake_target)
        target_row.addWidget(self.cmb_bake_target, 1)

        self.grp_bake_adv = MayaFrameBox("", collapsed=True, parent=bake_card)
        adv_b_lay = self.grp_bake_adv.body_layout

        preroll_row = QtWidgets.QHBoxLayout()
        preroll_row.setSpacing(4)
        self.lbl_preroll = QtWidgets.QLabel(self)
        self.spin_preroll = NoWheelSpinBox(self)
        self.spin_preroll.setRange(1, 6)
        self.spin_preroll.setValue(2)
        self.spin_preroll.setButtonSymbols(qt_enum(QtWidgets.QAbstractSpinBox, "ButtonSymbols", "NoButtons"))
        self.spin_preroll.setFixedWidth(36)
        self.chk_euler_filter = QtWidgets.QCheckBox(self)
        self.chk_euler_filter.setChecked(True)
        preroll_row.addWidget(self.lbl_preroll)
        preroll_row.addWidget(self.spin_preroll)
        preroll_row.addSpacing(6)
        preroll_row.addWidget(self.chk_euler_filter, 1)
        self.chk_lead_in = QtWidgets.QCheckBox(self)
        self.chk_lead_in.setChecked(True)

        simp_row = QtWidgets.QHBoxLayout()
        simp_row.setSpacing(4)
        self.chk_create_set = QtWidgets.QCheckBox(self)
        self.chk_smart_simplify = QtWidgets.QCheckBox(self)
        self.spin_simplify_tol = NoWheelDoubleSpinBox(self)
        self.spin_simplify_tol.setRange(0.01, 5.0)
        self.spin_simplify_tol.setSingleStep(0.05)
        self.spin_simplify_tol.setDecimals(2)
        self.spin_simplify_tol.setValue(0.15)
        self.spin_simplify_tol.setButtonSymbols(qt_enum(QtWidgets.QAbstractSpinBox, "ButtonSymbols", "NoButtons"))
        self.spin_simplify_tol.setFixedWidth(44)
        simp_row.addWidget(self.chk_create_set)
        simp_row.addWidget(self.chk_smart_simplify, 1)
        simp_row.addWidget(self.spin_simplify_tol)

        adv_b_lay.addWidget(self.chk_lead_in)
        adv_b_lay.addLayout(preroll_row)
        adv_b_lay.addLayout(simp_row)

        bake_lay.addLayout(range_row)
        bake_lay.addLayout(target_row)
        bake_lay.addWidget(self.grp_bake_adv)
        root_layout.addWidget(bake_card)

        # 4. Primary CTA Bar
        cta_row = QtWidgets.QHBoxLayout()
        cta_row.setSpacing(4)
        self.btn_live_preview = QtWidgets.QPushButton(self)
        self.btn_live_preview.setProperty("variant", "live_off")
        self.btn_bake = QtWidgets.QPushButton(self)
        self.btn_bake.setProperty("variant", "primary")
        self.btn_undo = QtWidgets.QPushButton(self)
        self.btn_undo.setMinimumWidth(56)
        self.btn_undo.setMinimumHeight(26)

        cta_row.addWidget(self.btn_live_preview, 2)
        cta_row.addWidget(self.btn_bake, 3)
        cta_row.addWidget(self.btn_undo)
        root_layout.addLayout(cta_row)

        # 5. Persistent Status Banner
        self.status_banner = StatusBanner(self)
        root_layout.addWidget(self.status_banner)

    def _wrap_scroll(self, widget: QtWidgets.QWidget) -> QtWidgets.QScrollArea:
        widget.setProperty("scrollPage", True)
        area = QtWidgets.QScrollArea(self)
        area.setWidgetResizable(True)
        area.setFrameShape(qt_enum(QtWidgets.QFrame, "Shape", "NoFrame"))
        area.setHorizontalScrollBarPolicy(qt_enum(QtCore.Qt, "ScrollBarPolicy", "ScrollBarAlwaysOff"))
        area.viewport().setProperty("scrollPage", True)
        area.setWidget(widget)
        return area

    @staticmethod
    def _configure_compact_combo(combo: QtWidgets.QComboBox) -> None:
        combo.setSizeAdjustPolicy(qt_enum(QtWidgets.QComboBox, "SizeAdjustPolicy", "AdjustToMinimumContentsLengthWithIcon"))
        combo.setMinimumContentsLength(6)
        combo.setSizePolicy(
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Expanding"),
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"),
        )

    # ------------------------------------------------------------------
    # Tab 1: Overlap & Physics (Rig Chains)
    # ------------------------------------------------------------------

    def _build_overlap_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget(self)
        lay = QtWidgets.QVBoxLayout(page)
        lay.setContentsMargins(5, 6, 5, 6)
        lay.setSpacing(6)

        # Chain Selection Frame
        self.grp_selection = MayaFrameBox("", parent=page)
        sel_lay = self.grp_selection.body_layout

        sel_btns = QtWidgets.QHBoxLayout()
        sel_btns.setSpacing(3)
        self.btn_detect_chain = QtWidgets.QPushButton(self)
        self.btn_use_selected = QtWidgets.QPushButton(self)
        self.btn_select_chain = QtWidgets.QPushButton(self)
        self.btn_clear_chain = QtWidgets.QPushButton(self)
        self.btn_clear_chain.setMinimumWidth(56)
        sel_btns.addWidget(self.btn_detect_chain, 2)
        sel_btns.addWidget(self.btn_use_selected, 2)
        sel_btns.addWidget(self.btn_select_chain, 1)
        sel_btns.addWidget(self.btn_clear_chain, 1)

        self.lbl_chain_info = WrapLabel("", self)
        self.lbl_chain_info.setProperty("role", "hint")

        self.chk_auto_hierarchy = QtWidgets.QCheckBox(self)
        self.chk_auto_hierarchy.setChecked(True)
        self.chk_detect_branches = QtWidgets.QCheckBox(self)
        self.chk_detect_branches.setChecked(True)
        self.chk_skip_root = QtWidgets.QCheckBox(self)
        self.chk_skip_root.setChecked(False)

        sel_lay.addLayout(sel_btns)
        sel_lay.addWidget(self.lbl_chain_info)
        sel_lay.addWidget(self.chk_auto_hierarchy)
        sel_lay.addWidget(self.chk_detect_branches)
        sel_lay.addWidget(self.chk_skip_root)
        lay.addWidget(self.grp_selection)

        # Core Overlap & Physics Parameters Card (Overlap Helper-style Physics On/Off Toggle!)
        self.sim_panel = QtWidgets.QFrame(page)
        self.sim_panel.setProperty("card", True)
        sim_lay = QtWidgets.QVBoxLayout(self.sim_panel)
        sim_lay.setContentsMargins(6, 6, 6, 6)
        sim_lay.setSpacing(4)

        preset_row = QtWidgets.QHBoxLayout()
        preset_row.setSpacing(3)
        self.lbl_preset = QtWidgets.QLabel(self)
        self.cmb_preset = NoWheelComboBox(self)
        self._configure_compact_combo(self.cmb_preset)
        self.btn_preset_save = QtWidgets.QPushButton(self)
        self.btn_preset_save.setProperty("variant", "chip")
        self.btn_preset_delete = QtWidgets.QPushButton(self)
        self.btn_preset_delete.setProperty("variant", "chip")
        preset_row.addWidget(self.lbl_preset)
        preset_row.addWidget(self.cmb_preset, 1)
        preset_row.addWidget(self.btn_preset_save)
        preset_row.addWidget(self.btn_preset_delete)
        sim_lay.addLayout(preset_row)

        # Top toggle strip: [v] Rotate  [ ] Trans  |  [ ] Physics Mode
        toggle_row = QtWidgets.QHBoxLayout()
        toggle_row.setSpacing(6)
        self.chk_overlap_rot = QtWidgets.QCheckBox(self)
        self.chk_overlap_rot.setChecked(True)
        self.chk_overlap_trans = QtWidgets.QCheckBox(self)
        self.chk_physics_mode = QtWidgets.QCheckBox(self)
        self.chk_physics_mode.setChecked(False)
        toggle_row.addWidget(self.chk_overlap_rot)
        toggle_row.addWidget(self.chk_overlap_trans)
        toggle_row.addStretch(1)
        toggle_row.addWidget(self.chk_physics_mode)
        sim_lay.addLayout(toggle_row)

        self.phys_engine_row = QtWidgets.QWidget(self.sim_panel)
        pe_lay = QtWidgets.QHBoxLayout(self.phys_engine_row)
        pe_lay.setContentsMargins(0, 2, 0, 2)
        pe_lay.setSpacing(5)
        self.lbl_physics_engine = QtWidgets.QLabel(self)
        self.cmb_physics_engine = NoWheelComboBox(self)
        self._configure_compact_combo(self.cmb_physics_engine)
        self.cmb_physics_engine.addItem("", SolverMode.SPRING.value)
        self.cmb_physics_engine.addItem("", SolverMode.VERLET.value)
        pe_lay.addWidget(self.lbl_physics_engine)
        pe_lay.addWidget(self.cmb_physics_engine, 1)
        sim_lay.addWidget(self.phys_engine_row)

        self.sld_amplitude = SliderSpinRow("", 0.0, 2.5, 1.0, step=0.05)
        self.sld_softness = SliderSpinRow("", 0.0, 0.96, 0.50, step=0.01)
        self.sld_inertia = SliderSpinRow("", 0.0, 1.0, 0.42, step=0.02)
        self.sld_stiffness = SliderSpinRow("", 1.0, 80.0, 18.0, step=0.5, decimals=1)
        self.sld_damping = SliderSpinRow("", 0.2, 20.0, 3.8, step=0.1, decimals=1)
        self.sld_quick_gravity = SliderSpinRow("", -20.0, 30.0, 4.5, step=0.5, decimals=1)
        self.sld_quick_wind = SliderSpinRow("", 0.0, 25.0, 0.0, step=0.2, decimals=1)
        self.chk_quick_floor = QtWidgets.QCheckBox(self)

        for w in (
            self.sld_amplitude,
            self.sld_softness,
            self.sld_inertia,
            self.sld_stiffness,
            self.sld_damping,
            self.sld_quick_gravity,
            self.sld_quick_wind,
            self.chk_quick_floor,
        ):
            sim_lay.addWidget(w)

        lay.addWidget(self.sim_panel)

        # Collapsible Wind & Colliders (only active & visible when Physics Mode is ON!)
        self.grp_wind_col = MayaFrameBox("", collapsed=True, parent=page)
        wc_lay = self.grp_wind_col.body_layout

        self.sld_gravity = SliderSpinRow("", -20.0, 30.0, 4.5, step=0.5, decimals=1)
        self.sld_wind_str = SliderSpinRow("", 0.0, 25.0, 0.0, step=0.2, decimals=1)
        self.sld_wind_freq = SliderSpinRow("", 0.1, 8.0, 1.5, step=0.1, decimals=2)
        self.sld_wind_turb = SliderSpinRow("", 0.0, 1.5, 0.35, step=0.05, decimals=2)
        for sld in (self.sld_gravity, self.sld_wind_str, self.sld_wind_freq, self.sld_wind_turb):
            wc_lay.addWidget(sld)

        dir_row = QtWidgets.QHBoxLayout()
        dir_row.setSpacing(3)
        self.lbl_wind_dir = QtWidgets.QLabel(self)
        self.spin_wdir_x = NoWheelDoubleSpinBox(self)
        self.spin_wdir_y = NoWheelDoubleSpinBox(self)
        self.spin_wdir_z = NoWheelDoubleSpinBox(self)
        for sp, dv in ((self.spin_wdir_x, 1.0), (self.spin_wdir_y, 0.0), (self.spin_wdir_z, 0.0)):
            sp.setRange(-10.0, 10.0)
            sp.setSingleStep(0.1)
            sp.setDecimals(2)
            sp.setValue(dv)
            sp.setButtonSymbols(qt_enum(QtWidgets.QAbstractSpinBox, "ButtonSymbols", "NoButtons"))
            sp.setFixedWidth(42)
        dir_row.addWidget(self.lbl_wind_dir)
        dir_row.addStretch(1)
        dir_row.addWidget(self.spin_wdir_x)
        dir_row.addWidget(self.spin_wdir_y)
        dir_row.addWidget(self.spin_wdir_z)
        wc_lay.addLayout(dir_row)

        wrig_btns = QtWidgets.QHBoxLayout()
        wrig_btns.setSpacing(4)
        self.btn_create_wind_rig = QtWidgets.QPushButton(self)
        self.btn_link_wind_rig = QtWidgets.QPushButton(self)
        wrig_btns.addWidget(self.btn_create_wind_rig)
        wrig_btns.addWidget(self.btn_link_wind_rig)
        self.lbl_wind_rig = QtWidgets.QLabel(self)
        self.lbl_wind_rig.setProperty("role", "hint")
        wc_lay.addLayout(wrig_btns)
        wc_lay.addWidget(self.lbl_wind_rig)

        floor_row = QtWidgets.QHBoxLayout()
        self.chk_floor_enable = QtWidgets.QCheckBox(self)
        self.lbl_floor_height = QtWidgets.QLabel(self)
        self.spin_floor_height = NoWheelDoubleSpinBox(self)
        self.spin_floor_height.setRange(-10000.0, 10000.0)
        self.spin_floor_height.setDecimals(2)
        self.spin_floor_height.setValue(0.0)
        self.spin_floor_height.setButtonSymbols(qt_enum(QtWidgets.QAbstractSpinBox, "ButtonSymbols", "NoButtons"))
        self.spin_floor_height.setFixedWidth(50)
        floor_row.addWidget(self.chk_floor_enable, 1)
        floor_row.addWidget(self.lbl_floor_height)
        floor_row.addWidget(self.spin_floor_height)

        self.sld_col_radius = SliderSpinRow("", 0.0, 20.0, 1.0, step=0.1, decimals=2)
        self.sld_col_friction = SliderSpinRow("", 0.0, 1.0, 0.25, step=0.05, decimals=2)

        col_btns = QtWidgets.QHBoxLayout()
        col_btns.setSpacing(3)
        self.btn_add_sphere = QtWidgets.QPushButton(self)
        self.btn_add_capsule = QtWidgets.QPushButton(self)
        self.btn_add_mesh = QtWidgets.QPushButton(self)
        col_btns.addWidget(self.btn_add_sphere)
        col_btns.addWidget(self.btn_add_capsule)
        col_btns.addWidget(self.btn_add_mesh)

        self.list_colliders = QtWidgets.QListWidget(self)
        self.list_colliders.setMinimumHeight(55)
        self.list_colliders.setMaximumHeight(72)
        self.btn_remove_collider = QtWidgets.QPushButton(self)
        self.btn_remove_collider.setProperty("variant", "danger")

        wc_lay.addLayout(floor_row)
        wc_lay.addWidget(self.sld_col_radius)
        wc_lay.addWidget(self.sld_col_friction)
        wc_lay.addLayout(col_btns)
        wc_lay.addWidget(self.list_colliders)
        wc_lay.addWidget(self.btn_remove_collider)
        lay.addWidget(self.grp_wind_col)

        # Collapsible Advanced Settings + Axis Controls + Falloff Ramp
        self.grp_advanced = MayaFrameBox("", collapsed=True, parent=page)
        adv_lay = self.grp_advanced.body_layout

        self.sld_twist = SliderSpinRow("", 0.0, 1.5, 0.5, step=0.05)
        self.sld_stretch = SliderSpinRow("", 0.0, 1.0, 0.0, step=0.02)
        self.sld_cone_limit = SliderSpinRow("", 5.0, 180.0, 75.0, step=1.0, decimals=0)
        self.sld_teleport = SliderSpinRow("", 0.0, 500.0, 80.0, step=5.0, decimals=0)
        self.sld_substeps = SliderSpinRow("", 2, 12, 4, step=1, is_int=True)
        for sld in (self.sld_twist, self.sld_stretch, self.sld_cone_limit, self.sld_teleport, self.sld_substeps):
            adv_lay.addWidget(sld)

        self.chk_adaptive_scale = QtWidgets.QCheckBox(self)
        self.chk_adaptive_scale.setChecked(True)
        adv_lay.addWidget(self.chk_adaptive_scale)

        aim_row = QtWidgets.QHBoxLayout()
        aim_row.setSpacing(4)
        self.lbl_aim_override = QtWidgets.QLabel(self)
        self.cmb_aim_override = NoWheelComboBox(self)
        self._configure_compact_combo(self.cmb_aim_override)
        for opt in AIM_AXIS_OVERRIDES:
            self.cmb_aim_override.addItem("Auto" if opt == "auto" else opt, opt)
        aim_row.addWidget(self.lbl_aim_override)
        aim_row.addWidget(self.cmb_aim_override, 1)
        adv_lay.addLayout(aim_row)

        axis_row = QtWidgets.QHBoxLayout()
        axis_row.setSpacing(3)
        self.lbl_axis_scale = QtWidgets.QLabel(self)
        self.spin_axis_x = NoWheelDoubleSpinBox(self)
        self.spin_axis_y = NoWheelDoubleSpinBox(self)
        self.spin_axis_z = NoWheelDoubleSpinBox(self)
        for sp in (self.spin_axis_x, self.spin_axis_y, self.spin_axis_z):
            sp.setRange(0.0, 2.0)
            sp.setSingleStep(0.1)
            sp.setDecimals(2)
            sp.setValue(1.0)
            sp.setButtonSymbols(qt_enum(QtWidgets.QAbstractSpinBox, "ButtonSymbols", "NoButtons"))
            sp.setFixedWidth(42)
        axis_row.addWidget(self.lbl_axis_scale)
        axis_row.addStretch(1)
        axis_row.addWidget(self.spin_axis_x)
        axis_row.addWidget(self.spin_axis_y)
        axis_row.addWidget(self.spin_axis_z)
        adv_lay.addLayout(axis_row)

        self.lbl_ramp_title = QtWidgets.QLabel(self)
        self.lbl_ramp_title.setProperty("role", "subtitle")
        self.ramp_widget = FalloffRampWidget(parent=self.grp_advanced)
        self.lbl_ramp_hint = QtWidgets.QLabel(self)
        self.lbl_ramp_hint.setProperty("role", "hint")

        ramp_btns = QtWidgets.QHBoxLayout()
        ramp_btns.setSpacing(2)
        self._ramp_buttons: Dict[str, QtWidgets.QPushButton] = {}
        for key in ("ease_in", "linear_up", "s_curve", "tip_heavy", "bell", "uniform"):
            btn = QtWidgets.QPushButton(self)
            btn.setProperty("variant", "chip")
            btn.clicked.connect(lambda _=False, k=key: self._apply_ramp_preset(k))
            self._ramp_buttons[key] = btn
            ramp_btns.addWidget(btn)

        adv_lay.addWidget(self.lbl_ramp_title)
        adv_lay.addWidget(self.ramp_widget)
        adv_lay.addLayout(ramp_btns)
        adv_lay.addWidget(self.lbl_ramp_hint)

        lay.addWidget(self.grp_advanced)

        # Collapsible Key Offset & Attribute Spring Utilities (collapsed by default)
        self.grp_offset_utils = MayaFrameBox("", collapsed=True, parent=page)
        ou_lay = self.grp_offset_utils.body_layout
        self.lbl_stagger_desc = QtWidgets.QLabel(self)
        self.lbl_stagger_desc.setProperty("role", "hint")
        self.lbl_stagger_desc.setWordWrap(True)
        self.sld_stagger_frames = SliderSpinRow("", -15.0, 15.0, 2.0, step=0.25, decimals=2)
        self.sld_stagger_amp = SliderSpinRow("", 0.1, 2.0, 1.0, step=0.05, decimals=2)
        self.chk_stagger_loop = QtWidgets.QCheckBox(self)
        self.chk_stagger_loop.setChecked(True)
        self.btn_apply_stagger = QtWidgets.QPushButton(self)
        self.lbl_attr_desc = QtWidgets.QLabel(self)
        self.lbl_attr_desc.setProperty("role", "hint")
        self.lbl_attr_desc.setWordWrap(True)
        self.btn_bake_attr_spring = QtWidgets.QPushButton(self)
        ou_lay.addWidget(self.lbl_stagger_desc)
        ou_lay.addWidget(self.sld_stagger_frames)
        ou_lay.addWidget(self.sld_stagger_amp)
        ou_lay.addWidget(self.chk_stagger_loop)
        ou_lay.addWidget(self.btn_apply_stagger)
        ou_lay.addWidget(self.lbl_attr_desc)
        ou_lay.addWidget(self.btn_bake_attr_spring)
        lay.addWidget(self.grp_offset_utils)

        lay.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Tab 2: Overlap Helper-Style Controls / Surface Jiggle / Fake Muscle
    # ------------------------------------------------------------------

    def _build_controls_tab(self) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget(self)
        lay = QtWidgets.QVBoxLayout(page)
        lay.setContentsMargins(5, 6, 5, 6)
        lay.setSpacing(6)

        # Section 1: Create Control (Surface Jiggle / Fake Muscle / Aux)
        self.grp_jiggle_create = MayaFrameBox("", parent=page)
        jc_lay = self.grp_jiggle_create.body_layout

        # Name
        name_row = QtWidgets.QHBoxLayout()
        name_row.setSpacing(4)
        self.lbl_jiggle_name = QtWidgets.QLabel(self)
        self.edit_jiggle_name = QtWidgets.QLineEdit(self)
        self.edit_jiggle_name.setPlaceholderText("muscleJiggle")
        name_row.addWidget(self.lbl_jiggle_name)
        name_row.addWidget(self.edit_jiggle_name, 1)
        jc_lay.addLayout(name_row)

        # Visual Shape Pill Bar (Sphere | Cube | Diamond | Circle | Cross)
        self.shape_bar = ModeSelectorBar(
            [
                ControlShape.SPHERE.value,
                ControlShape.CUBE.value,
                ControlShape.DIAMOND.value,
                ControlShape.CIRCLE.value,
                ControlShape.CROSS.value,
            ],
            parent=self.grp_jiggle_create,
        )
        self.shape_bar.set_labels(
            {
                ControlShape.SPHERE.value: "Sphere",
                ControlShape.CUBE.value: "Cube",
                ControlShape.DIAMOND.value: "Diamond",
                ControlShape.CIRCLE.value: "Circle",
                ControlShape.CROSS.value: "Cross",
            }
        )
        jc_lay.addWidget(self.shape_bar)

        self.sld_jiggle_size = SliderSpinRow("", 0.1, 15.0, 1.5, step=0.1, decimals=2)
        jc_lay.addWidget(self.sld_jiggle_size)

        # Falloff Mode + Curve side-by-side compact row
        fo_row = QtWidgets.QHBoxLayout()
        fo_row.setSpacing(4)
        self.lbl_falloff_mode = QtWidgets.QLabel(self)
        self.cmb_falloff_mode = NoWheelComboBox(self)
        self._configure_compact_combo(self.cmb_falloff_mode)
        self.cmb_falloff_mode.addItem("", FalloffMode.SURFACE.value)
        self.cmb_falloff_mode.addItem("", FalloffMode.VOLUME.value)

        self.lbl_falloff_curve = QtWidgets.QLabel(self)
        self.cmb_falloff_curve = NoWheelComboBox(self)
        self._configure_compact_combo(self.cmb_falloff_curve)
        self.cmb_falloff_curve.addItem("", FalloffCurve.SPLINE.value)
        self.cmb_falloff_curve.addItem("", FalloffCurve.SMOOTH.value)
        self.cmb_falloff_curve.addItem("", FalloffCurve.LINEAR.value)
        self.cmb_falloff_curve.addItem("", FalloffCurve.NONE.value)

        fo_row.addWidget(self.lbl_falloff_mode)
        fo_row.addWidget(self.cmb_falloff_mode, 3)
        fo_row.addWidget(self.lbl_falloff_curve)
        fo_row.addWidget(self.cmb_falloff_curve, 2)
        jc_lay.addLayout(fo_row)

        self.sld_falloff_radius = SliderSpinRow("", 0.1, 40.0, 5.0, step=0.2, decimals=2)
        jc_lay.addWidget(self.sld_falloff_radius)

        self.chk_jiggle_world_orient = QtWidgets.QCheckBox(self)
        self.chk_jiggle_world_orient.setChecked(True)
        self.chk_jiggle_soft_sel = QtWidgets.QCheckBox(self)
        self.chk_jiggle_soft_sel.setChecked(True)
        jc_lay.addWidget(self.chk_jiggle_world_orient)
        jc_lay.addWidget(self.chk_jiggle_soft_sel)

        # Primary Create Row: Surface Jiggle | Aux Control
        create_row = QtWidgets.QHBoxLayout()
        create_row.setSpacing(4)
        self.btn_create_surface_jiggle = QtWidgets.QPushButton(self)
        self.btn_create_surface_jiggle.setProperty("variant", "primary")
        self.btn_create_aux_ctrl = QtWidgets.QPushButton(self)
        self.btn_create_aux_ctrl.setMinimumHeight(26)
        create_row.addWidget(self.btn_create_surface_jiggle, 3)
        create_row.addWidget(self.btn_create_aux_ctrl, 2)
        jc_lay.addLayout(create_row)

        lay.addWidget(self.grp_jiggle_create)

        # Section 2: Overlap Helper-Style Weights · Edit · Bake
        self.grp_jiggle_manage = MayaFrameBox("", parent=page)
        jm_lay = self.grp_jiggle_manage.body_layout

        self.list_jiggle = QtWidgets.QListWidget(self)
        self.list_jiggle.setMinimumHeight(68)
        self.list_jiggle.setMaximumHeight(88)
        jm_lay.addWidget(self.list_jiggle)

        # Weight Painting Toolbar: Paint | Remove | Smooth | ⚙ (Brush Settings)
        w_row = QtWidgets.QHBoxLayout()
        w_row.setSpacing(3)
        self.btn_jiggle_paint = QtWidgets.QPushButton(self)
        self.btn_jiggle_remove = QtWidgets.QPushButton(self)
        self.btn_jiggle_smooth = QtWidgets.QPushButton(self)
        self.btn_jiggle_brush_settings = QtWidgets.QPushButton("Opt", self)
        self.btn_jiggle_brush_settings.setFixedWidth(38)
        w_row.addWidget(self.btn_jiggle_paint, 1)
        w_row.addWidget(self.btn_jiggle_remove, 1)
        w_row.addWidget(self.btn_jiggle_smooth, 1)
        w_row.addWidget(self.btn_jiggle_brush_settings)
        jm_lay.addLayout(w_row)

        # Control Edit Row
        edit_row = QtWidgets.QHBoxLayout()
        edit_row.setSpacing(3)
        self.btn_jiggle_recalc = QtWidgets.QPushButton(self)
        self.btn_jiggle_update_shape = QtWidgets.QPushButton(self)
        self.btn_jiggle_toggle_world = QtWidgets.QPushButton(self)
        edit_row.addWidget(self.btn_jiggle_recalc, 1)
        edit_row.addWidget(self.btn_jiggle_update_shape, 1)
        edit_row.addWidget(self.btn_jiggle_toggle_world, 1)
        jm_lay.addLayout(edit_row)

        # Bake & Cleanup
        self.btn_jiggle_sim_bake = QtWidgets.QPushButton(self)
        self.btn_jiggle_sim_bake.setProperty("variant", "primary")
        jm_lay.addWidget(self.btn_jiggle_sim_bake)

        util_row = QtWidgets.QHBoxLayout()
        util_row.setSpacing(3)
        self.btn_aux_bake_rig = QtWidgets.QPushButton(self)
        self.btn_jiggle_refresh = QtWidgets.QPushButton(self)
        self.btn_jiggle_delete = QtWidgets.QPushButton(self)
        self.btn_jiggle_delete.setProperty("variant", "danger")
        util_row.addWidget(self.btn_aux_bake_rig, 2)
        util_row.addWidget(self.btn_jiggle_refresh, 1)
        util_row.addWidget(self.btn_jiggle_delete, 1)
        jm_lay.addLayout(util_row)

        lay.addWidget(self.grp_jiggle_manage)
        lay.addStretch(1)
        return page

    # ------------------------------------------------------------------
    # Signal Connections
    # ------------------------------------------------------------------

    def _connect_signals(self) -> None:
        self.btn_lang.clicked.connect(self._on_toggle_language)

        # Chain controls
        self.btn_detect_chain.clicked.connect(self._step(lambda: self._capture_chain(auto_expand=True)))
        self.btn_use_selected.clicked.connect(self._step(lambda: self._capture_chain(auto_expand=False)))
        self.btn_select_chain.clicked.connect(self._on_select_chain_in_maya)
        self.btn_clear_chain.clicked.connect(self._step(self._on_clear_chain))

        self.cmb_preset.activated.connect(self._on_preset_chosen)
        self.btn_preset_save.clicked.connect(self._on_save_preset)
        self.btn_preset_delete.clicked.connect(self._on_delete_preset)

        # Check boxes, lists and number fields
        self._track_inputs()

        # Sync quick Physics gravity/wind/floor <-> collapsible Wind & Colliders box
        self.sld_quick_gravity.valueChanged.connect(lambda v: self._sync_pair(self.sld_gravity, v))
        self.sld_gravity.valueChanged.connect(lambda v: self._sync_pair(self.sld_quick_gravity, v))
        self.sld_quick_wind.valueChanged.connect(lambda v: self._sync_pair(self.sld_wind_str, v))
        self.sld_wind_str.valueChanged.connect(lambda v: self._sync_pair(self.sld_quick_wind, v))

        for sld in (
            self.sld_amplitude,
            self.sld_softness,
            self.sld_stiffness,
            self.sld_damping,
            self.sld_inertia,
            self.sld_twist,
            self.sld_stretch,
            self.sld_cone_limit,
            self.sld_teleport,
            self.sld_gravity,
            self.sld_wind_str,
            self.sld_wind_freq,
            self.sld_wind_turb,
            self.sld_col_radius,
            self.sld_col_friction,
            self.sld_substeps,
        ):
            sld.valueChanged.connect(self._on_any_param_changed)

        self.ramp_widget.rampChanged.connect(self._on_any_param_changed)

        # Wind & Colliders
        self.btn_create_wind_rig.clicked.connect(self._step(self._on_create_wind_rig))
        self.btn_link_wind_rig.clicked.connect(self._step(self._on_link_wind_rig))
        self.btn_add_sphere.clicked.connect(self._step(self._on_add_sphere_collider))
        self.btn_add_capsule.clicked.connect(self._step(self._on_add_capsule_collider))
        self.btn_add_mesh.clicked.connect(self._step(self._on_add_mesh_collider))
        self.btn_remove_collider.clicked.connect(self._step(self._on_remove_collider))

        # Key Offset & Attr Spring
        self.btn_apply_stagger.clicked.connect(self._step(self._on_apply_stagger))
        self.btn_bake_attr_spring.clicked.connect(self._step(self._on_bake_attr_spring))

        # Controls / Surface Jiggle / Fake Muscle
        self.btn_create_surface_jiggle.clicked.connect(self._step(self._on_create_surface_jiggle))
        self.btn_create_aux_ctrl.clicked.connect(self._step(self._on_create_aux_ctrl))
        self.list_jiggle.currentItemChanged.connect(
            lambda cur, prev: self._step(lambda: self._on_jiggle_list_selected(cur, prev))()
        )
        self.btn_jiggle_paint.clicked.connect(lambda: self._on_jiggle_paint_weights("paint"))
        self.btn_jiggle_remove.clicked.connect(lambda: self._on_jiggle_paint_weights("remove"))
        self.btn_jiggle_smooth.clicked.connect(self._step(self._on_jiggle_smooth_weights))
        self.btn_jiggle_brush_settings.clicked.connect(self._on_jiggle_brush_settings)
        self.btn_jiggle_recalc.clicked.connect(self._step(self._on_jiggle_recalc_weights))
        self.btn_jiggle_update_shape.clicked.connect(self._step(self._on_jiggle_update_shape))
        self.btn_jiggle_toggle_world.clicked.connect(self._step(self._on_jiggle_toggle_world))
        self.btn_jiggle_sim_bake.clicked.connect(self._step(self._on_jiggle_sim_bake))
        self.btn_aux_bake_rig.clicked.connect(self._step(self._on_aux_bake_to_rig))
        self.btn_jiggle_refresh.clicked.connect(self._refresh_jiggle_list_ui)
        self.btn_jiggle_delete.clicked.connect(self._step(self._on_jiggle_delete))

        # Footer Actions
        self.btn_sync_range.clicked.connect(self._step(self._sync_timeline_from_maya))
        self.btn_live_preview.clicked.connect(self._step(self._on_toggle_live_preview))
        self.btn_bake.clicked.connect(self._step(self._on_bake_overlap))
        self.btn_undo.clicked.connect(self._on_undo_bake)

    # -- BONE2CTRL undo / redo and reset ------------------------------------------------
    def _step(self, fn):
        """Slot for a button: the scene change and the fields it fills are one Ctrl+Z."""
        def run(*_args) -> None:
            with self._inputs.batch("ApexOverlap"):
                fn()
        return run

    def _track_inputs(self) -> None:
        """Every input below follows Ctrl+Z / Ctrl+Y together with a running preview."""
        param, rebuild = self._on_any_param_changed, self._on_structural_option_toggled
        inputs = {
            "chk_auto_hierarchy": self._on_detect_option_toggled,
            "chk_detect_branches": self._on_detect_option_toggled,
            "chk_lead_in": rebuild,
            "chk_skip_root": rebuild,
            "chk_overlap_rot": rebuild,
            "chk_overlap_trans": rebuild,
            "cmb_aim_override": rebuild,
            "chk_loop_mode": rebuild,
            "chk_physics_mode": self._on_physics_toggled,
            "cmb_physics_engine": param,
            "chk_quick_floor": lambda: self._on_floor_toggled(self.chk_quick_floor, self.chk_floor_enable),
            "chk_floor_enable": lambda: self._on_floor_toggled(self.chk_floor_enable, self.chk_quick_floor),
            "spin_floor_height": param,
            "chk_adaptive_scale": param,
            "spin_axis_x": param,
            "spin_axis_y": param,
            "spin_axis_z": param,
            "spin_wdir_x": param,
            "spin_wdir_y": param,
            "spin_wdir_z": param,
            "spin_start": param,
            "spin_end": param,
            "spin_preroll": None,
            "cmb_bake_target": None,
            "chk_euler_filter": None,
            "chk_create_set": None,
            "chk_smart_simplify": None,
            "spin_simplify_tol": None,
            "chk_stagger_loop": None,
            "edit_jiggle_name": None,
            "cmb_falloff_mode": None,
            "cmb_falloff_curve": None,
            "chk_jiggle_world_orient": None,
            "chk_jiggle_soft_sel": None,
        }
        page = "overlap"
        for name, after in inputs.items():
            # The frame range has no fixed default: a reset reads it from the timeline
            self._inputs.track(page, name, getattr(self, name), after, reset=name not in ("spin_start", "spin_end"))
        self._inputs.add(page, "shape_bar", self.shape_bar.current_mode, self.shape_bar.set_mode, signal=True)
        self.shape_bar.modeChanged.connect(lambda *_: self._inputs.changed())
        # Sliders and the curve record their own drags
        for name, w in list(vars(self).items()):
            if isinstance(w, SliderSpinRow):
                self._inputs.add(page, name, w.value, w.set_value)
        self._inputs.add(
            page, "ramp", self.ramp_widget.points, lambda pts: self.ramp_widget.set_points(pts, emit=False)
        )
        self._inputs.add(page, "preset", self._current_preset, self._show_preset, default="")
        # What the buttons captured or created
        for name in ("_active_chains", "_capture_sel", "_tool_sel", "_collider_nodes", "_wind_rig_node"):
            self._inputs.add(
                page,
                name,
                lambda n=name: copy.deepcopy(getattr(self, n)),
                lambda v, n=name: setattr(self, n, v),
                reset=False,
            )

    def _after_inputs_restored(self) -> None:
        self._update_physics_visibility()
        self._refresh_chain_summary_label()
        self._refresh_wind_label()
        if [self.list_colliders.item(i).text() for i in range(self.list_colliders.count())] != self._collider_nodes:
            self.list_colliders.clear()
            self.list_colliders.addItems(self._collider_nodes)

    def after_scene_undo(self) -> None:
        """Called by BONE2CTRL after Maya's undo / redo: show the state the scene has now."""
        self._update_live_button_state()
        self._refresh_jiggle_list_ui()
        self._sync_preview_playback()

    def _sync_preview_playback(self) -> None:
        """Playback speed is not on Maya's undo queue, so it has to follow the preview here."""
        if _maya_cmds is None:
            return
        saved = _read_manifest().get("playback")
        if saved:
            self._playback_before = saved
            want = [0.0, 1.0]
        elif self._playback_before and not is_live_preview_active():
            want, self._playback_before = self._playback_before, None
        else:
            return
        _maya_cmds.playbackOptions(edit=True, playbackSpeed=want[0])
        _maya_cmds.playbackOptions(edit=True, maxPlaybackSpeed=want[1])

    def reset_to_defaults(self) -> None:
        """Settings only: captured chain, colliders, wind arrow and the scene stay."""
        def follow() -> None:
            with self._inputs.quiet():
                self._sync_timeline_from_maya()
            self._update_physics_visibility()
            self._on_structural_option_toggled()

        self._inputs.reset("overlap", after=follow)

    def _on_floor_toggled(self, source: QtWidgets.QCheckBox, target: QtWidgets.QCheckBox) -> None:
        target.blockSignals(True)
        target.setChecked(source.isChecked())
        target.blockSignals(False)
        self._on_any_param_changed()

    def _sync_pair(self, target: SliderSpinRow, val: float) -> None:
        if abs(target.value() - val) > 1e-4:
            target.set_value(val, emit=False)
            self._on_any_param_changed()

    # ------------------------------------------------------------------
    # Physics Mode Toggle (Clean On/Off — Zero Physics Leak when OFF!)
    # ------------------------------------------------------------------

    def _on_physics_toggled(self) -> None:
        self._update_physics_visibility()
        self._on_any_param_changed()

    def _update_physics_visibility(self) -> None:
        is_physics = self.chk_physics_mode.isChecked()
        self.phys_engine_row.setVisible(is_physics)
        self.sld_softness.setVisible(not is_physics)
        self.sld_inertia.setVisible(not is_physics)

        self.sld_stiffness.setVisible(is_physics)
        self.sld_damping.setVisible(is_physics)
        self.sld_quick_gravity.setVisible(is_physics)
        self.sld_quick_wind.setVisible(is_physics)
        self.chk_quick_floor.setVisible(is_physics)
        self.grp_wind_col.setVisible(is_physics)

    def _current_solver_mode(self) -> str:
        if self.chk_physics_mode.isChecked():
            return str(self.cmb_physics_engine.currentData() or SolverMode.SPRING.value)
        return SolverMode.KINETIC.value

    # ------------------------------------------------------------------
    # Localization (KO <-> EN)
    # ------------------------------------------------------------------

    def _on_toggle_language(self) -> None:
        self.i18n.toggle()
        self._apply_translations()
        self.status_banner.set_status(self.i18n.tr("status_ready"), "info")

    def _apply_translations(self) -> None:
        tr = self.i18n.tr
        self.btn_lang.setText(tr("lang_toggle"))

        self.tabs.setTabText(0, tr("tab_basic"))
        self.tabs.setTabText(1, tr("tab_jiggle"))

        self.grp_selection.setTitle(tr("grp_selection"))
        self.btn_detect_chain.setText(tr("btn_detect_chain"))
        self.btn_use_selected.setText(tr("btn_use_selected"))
        self.btn_select_chain.setText(tr("btn_select_chain"))
        self.btn_clear_chain.setText(tr("btn_clear_chain"))
        self.chk_auto_hierarchy.setText(tr("chk_auto_hierarchy"))
        self.chk_detect_branches.setText(tr("chk_detect_branches"))
        self.chk_detect_branches.setToolTip(tr("tip_detect_branches"))
        self.chk_skip_root.setText(tr("chk_skip_root"))
        self._refresh_chain_summary_label()
        self.lbl_preset.setText(tr("lbl_preset_quick"))
        self.cmb_preset.setToolTip(tr("tip_preset"))
        self.btn_preset_save.setText(tr("btn_preset_save"))
        self.btn_preset_delete.setText(tr("btn_preset_delete"))
        self._fill_presets(self._current_preset())
        self.chk_lead_in.setText(tr("chk_lead_in"))
        self.chk_lead_in.setToolTip(tr("tip_lead_in"))
        up = self._up_axis()

        self.chk_physics_mode.setText(tr("mode_physics"))
        self.chk_physics_mode.setToolTip(tr("mode_physics_desc"))
        self.lbl_physics_engine.setText(tr("lbl_physics_engine"))
        self.cmb_physics_engine.setItemText(0, tr("phys_spring"))
        self.cmb_physics_engine.setItemText(1, tr("phys_verlet"))

        slider_keys = (
            (self.sld_amplitude, "lbl_amplitude", "tip_amplitude"),
            (self.sld_softness, "lbl_softness", "tip_softness"),
            (self.sld_stiffness, "lbl_stiffness", "tip_stiffness"),
            (self.sld_damping, "lbl_damping", "tip_damping"),
            (self.sld_inertia, "lbl_inertia", "tip_inertia"),
            (self.sld_quick_gravity, "lbl_gravity", "tip_gravity"),
            (self.sld_quick_wind, "lbl_wind_strength", "tip_wind_strength"),
            (self.sld_twist, "lbl_twist_scale", "tip_twist_scale"),
            (self.sld_stretch, "lbl_stretch", "tip_stretch"),
            (self.sld_cone_limit, "lbl_cone_limit", "tip_cone_limit"),
            (self.sld_teleport, "lbl_teleport_guard", "tip_teleport_guard"),
            (self.sld_substeps, "lbl_substeps", "tip_substeps"),
            (self.sld_gravity, "lbl_gravity", "tip_gravity"),
            (self.sld_wind_str, "lbl_wind_strength", "tip_wind_strength"),
            (self.sld_wind_freq, "lbl_wind_freq", "tip_wind_freq"),
            (self.sld_wind_turb, "lbl_wind_turbulence", "tip_wind_turbulence"),
        )
        for sld, lk, tk in slider_keys:
            sld.set_label(tr(lk))
            sld.set_tooltip(tr(tk, up=up) if tk == "tip_gravity" else tr(tk))

        self.chk_quick_floor.setText(tr("chk_quick_floor", up=up))
        self.chk_overlap_rot.setText(tr("chk_overlap_rot"))
        self.chk_overlap_trans.setText(tr("chk_overlap_trans"))
        self.chk_adaptive_scale.setText(tr("chk_adaptive_scale"))
        self.lbl_aim_override.setText(tr("lbl_aim_override"))
        self.lbl_axis_scale.setText(tr("lbl_axis_scale"))

        # Wind & Colliders collapsible
        self.grp_wind_col.setTitle(f"{tr('tab_env')} ({tr('grp_colliders').split('(')[0].strip()})")
        self.lbl_wind_dir.setText(tr("lbl_wind_dir"))
        self.btn_create_wind_rig.setText(tr("btn_create_wind_rig"))
        self.btn_link_wind_rig.setText(tr("btn_link_wind_rig"))
        self._refresh_wind_label()
        self.chk_floor_enable.setText(tr("chk_floor_enable"))
        self.lbl_floor_height.setText(tr("lbl_floor_height", up=up))
        self.sld_col_radius.set_label(tr("lbl_collider_radius"))
        self.sld_col_friction.set_label(tr("lbl_collider_friction"))
        self.btn_add_sphere.setText(tr("btn_add_sphere"))
        self.btn_add_capsule.setText(tr("btn_add_capsule"))
        self.btn_add_mesh.setText(tr("btn_add_mesh"))
        self.btn_remove_collider.setText(tr("btn_remove_collider"))

        # Advanced & Ramp
        self.grp_advanced.setTitle(tr("grp_advanced"))
        self.lbl_ramp_title.setText(tr("lbl_ramp_title"))
        self.lbl_ramp_hint.setText(tr("ramp_hint"))
        for k, btn in self._ramp_buttons.items():
            btn.setText(tr(f"ramp_{k}"))

        # Stagger & Attr Spring collapsible
        self.grp_offset_utils.setTitle(tr("mode_offset"))
        self.lbl_stagger_desc.setText(tr("stagger_desc"))
        self.sld_stagger_frames.set_label(tr("lbl_stagger_frames"))
        self.sld_stagger_amp.set_label(tr("lbl_stagger_amp"))
        self.chk_stagger_loop.setText(tr("chk_stagger_loop"))
        self.btn_apply_stagger.setText(tr("btn_apply_stagger"))
        self.lbl_attr_desc.setText(tr("attr_desc"))
        self.btn_bake_attr_spring.setText(tr("btn_bake_attr_spring"))

        # Controls / Surface Jiggle Tab
        self.grp_jiggle_create.setTitle(tr("grp_jiggle_create"))
        self.lbl_jiggle_name.setText(tr("lbl_jiggle_name"))
        self.sld_jiggle_size.set_label(tr("lbl_jiggle_size"))
        self.lbl_falloff_mode.setText(tr("lbl_falloff_mode"))
        self.cmb_falloff_mode.setItemText(0, tr("falloff_surface"))
        self.cmb_falloff_mode.setItemText(1, tr("falloff_volume"))
        self.lbl_falloff_curve.setText(tr("lbl_falloff_curve"))
        self.cmb_falloff_curve.setItemText(0, tr("curve_spline"))
        self.cmb_falloff_curve.setItemText(1, tr("curve_smooth"))
        self.cmb_falloff_curve.setItemText(2, tr("curve_linear"))
        self.cmb_falloff_curve.setItemText(3, tr("curve_none"))
        self.sld_falloff_radius.set_label(tr("lbl_falloff_radius"))
        self.chk_jiggle_world_orient.setText(tr("chk_jiggle_world_orient"))
        self.chk_jiggle_soft_sel.setText(tr("chk_jiggle_soft_sel"))
        self.btn_create_surface_jiggle.setText(tr("btn_create_surface_jiggle"))
        self.btn_create_aux_ctrl.setText(tr("btn_create_aux_ctrl"))

        self.grp_jiggle_manage.setTitle(tr("grp_jiggle_manage"))
        self.btn_jiggle_paint.setText(tr("btn_jiggle_paint"))
        self.btn_jiggle_remove.setText(tr("btn_jiggle_remove"))
        self.btn_jiggle_smooth.setText(tr("btn_jiggle_smooth"))
        self.btn_jiggle_brush_settings.setText({"ko": "설정", "ja": "設定", "zh": "设置"}.get(self.i18n.lang, "Opt"))
        self.btn_jiggle_brush_settings.setToolTip(tr("tip_jiggle_brush_settings"))
        self.btn_jiggle_recalc.setText(tr("btn_jiggle_recalc"))
        self.btn_jiggle_update_shape.setText(tr("btn_jiggle_update_shape"))
        self.btn_jiggle_toggle_world.setText(tr("btn_jiggle_toggle_world"))
        self.btn_jiggle_sim_bake.setText(tr("btn_jiggle_sim_bake"))
        self.btn_aux_bake_rig.setText(tr("btn_aux_bake_rig"))
        self.btn_jiggle_refresh.setText(tr("btn_jiggle_refresh"))
        self.btn_jiggle_delete.setText(tr("btn_jiggle_delete"))

        # Footer
        self.lbl_frame_range.setText(tr("lbl_frame_range"))
        self.btn_sync_range.setText(tr("btn_sync_range"))
        self.chk_loop_mode.setText({"ko": "루프", "ja": "ループ", "zh": "循环"}.get(self.i18n.lang, "Loop"))
        self.lbl_bake_target.setText(tr("lbl_bake_target"))
        self.cmb_bake_target.setItemText(0, tr("target_new_override"))
        self.cmb_bake_target.setItemText(1, tr("target_new_additive"))
        self.cmb_bake_target.setItemText(2, tr("target_active_layer"))
        self.cmb_bake_target.setItemText(3, tr("target_base"))
        self.grp_bake_adv.setTitle(tr("grp_bake_adv"))
        self.lbl_preroll.setText(tr("lbl_preroll"))
        self.chk_euler_filter.setText(tr("chk_euler_filter"))
        self.chk_create_set.setText(tr("chk_create_set"))
        self.chk_smart_simplify.setText(tr("chk_smart_simplify"))

        self.btn_bake.setText(tr("btn_bake"))
        self.btn_undo.setText(tr("btn_undo_bake"))
        self._update_live_button_state()

    # ------------------------------------------------------------------
    # Settings <-> UI Serialization
    # ------------------------------------------------------------------

    def collect_settings(self) -> OverlapSettings:
        is_physics = self.chk_physics_mode.isChecked()
        return OverlapSettings(
            solver_mode=self._current_solver_mode(),
            amplitude=self.sld_amplitude.value(),
            softness=self.sld_softness.value(),
            stiffness=self.sld_stiffness.value(),
            damping=self.sld_damping.value(),
            inertia=self.sld_inertia.value(),
            twist_scale=self.sld_twist.value(),
            stretch=self.sld_stretch.value(),
            cone_limit_deg=self.sld_cone_limit.value(),
            teleport_guard=self.sld_teleport.value(),
            substeps=int(round(self.sld_substeps.value())),
            overlap_rotation=self.chk_overlap_rot.isChecked(),
            overlap_translation=self.chk_overlap_trans.isChecked(),
            skip_root=self.chk_skip_root.isChecked(),
            adaptive_scale=self.chk_adaptive_scale.isChecked(),
            aim_axis_override=str(self.cmb_aim_override.currentData() or "auto"),
            axis_scale=[
                float(self.spin_axis_x.value()),
                float(self.spin_axis_y.value()),
                float(self.spin_axis_z.value()),
            ],
            ramp_points=self.ramp_widget.points(),
            # Strictly isolate physics forces when Physics Mode is OFF (zero gravity/wind/floor leak!)
            gravity=self.sld_gravity.value() if is_physics else 0.0,
            wind_strength=self.sld_wind_str.value() if is_physics else 0.0,
            wind_frequency=self.sld_wind_freq.value(),
            wind_turbulence=self.sld_wind_turb.value(),
            wind_direction=[
                float(self.spin_wdir_x.value()),
                float(self.spin_wdir_y.value()),
                float(self.spin_wdir_z.value()),
            ],
            wind_rig_node=self._wind_rig_node if is_physics else "",
            floor_enabled=self.chk_floor_enable.isChecked() if is_physics else False,
            floor_height=float(self.spin_floor_height.value()),
            collider_radius=self.sld_col_radius.value(),
            collider_friction=self.sld_col_friction.value(),
            loop_enabled=self.chk_loop_mode.isChecked(),
            loop_preroll_passes=int(self.spin_preroll.value()),
            lead_in=self.chk_lead_in.isChecked(),
            bake_target=str(self.cmb_bake_target.currentData() or BakeTarget.NEW_LAYER_OVERRIDE.value),
            euler_filter=self.chk_euler_filter.isChecked(),
            create_selection_set=self.chk_create_set.isChecked(),
            smart_simplify=self.chk_smart_simplify.isChecked(),
            simplify_tolerance=float(self.spin_simplify_tol.value()),
            stagger_frames=self.sld_stagger_frames.value(),
            stagger_amplitude=self.sld_stagger_amp.value(),
            stagger_loop_wrap=self.chk_stagger_loop.isChecked(),
        )

    def apply_settings(self, s: OverlapSettings) -> None:
        with self._inputs.batch("ApexOverlap settings"):
            self._apply_settings(s)

    def _apply_settings(self, s: OverlapSettings) -> None:
        self._syncing_ui = True
        try:
            is_phys = s.solver_mode in (SolverMode.SPRING.value, SolverMode.VERLET.value)
            self.chk_physics_mode.setChecked(is_phys)
            if is_phys:
                p_idx = self.cmb_physics_engine.findData(s.solver_mode)
                if p_idx >= 0:
                    self.cmb_physics_engine.setCurrentIndex(p_idx)

            self.sld_amplitude.set_value(s.amplitude)
            self.sld_softness.set_value(s.softness)
            self.sld_stiffness.set_value(s.stiffness)
            self.sld_damping.set_value(s.damping)
            self.sld_inertia.set_value(s.inertia)
            self.sld_twist.set_value(s.twist_scale)
            self.sld_stretch.set_value(s.stretch)
            self.sld_cone_limit.set_value(s.cone_limit_deg)
            self.sld_teleport.set_value(s.teleport_guard)
            self.sld_substeps.set_value(s.substeps)

            self.chk_overlap_rot.setChecked(s.overlap_rotation)
            self.chk_overlap_trans.setChecked(s.overlap_translation)
            self.chk_skip_root.setChecked(s.skip_root)
            self.chk_adaptive_scale.setChecked(s.adaptive_scale)
            a_idx = self.cmb_aim_override.findData(s.aim_axis_override)
            if a_idx >= 0:
                self.cmb_aim_override.setCurrentIndex(a_idx)
            if len(s.axis_scale) >= 3:
                self.spin_axis_x.setValue(float(s.axis_scale[0]))
                self.spin_axis_y.setValue(float(s.axis_scale[1]))
                self.spin_axis_z.setValue(float(s.axis_scale[2]))
            self.ramp_widget.set_points(s.ramp_points, emit=False)

            self.sld_gravity.set_value(s.gravity)
            self.sld_quick_gravity.set_value(s.gravity)
            self.sld_wind_str.set_value(s.wind_strength)
            self.sld_quick_wind.set_value(s.wind_strength)
            self.sld_wind_freq.set_value(s.wind_frequency)
            self.sld_wind_turb.set_value(s.wind_turbulence)
            if len(s.wind_direction) >= 3:
                self.spin_wdir_x.setValue(float(s.wind_direction[0]))
                self.spin_wdir_y.setValue(float(s.wind_direction[1]))
                self.spin_wdir_z.setValue(float(s.wind_direction[2]))
            self._wind_rig_node = s.wind_rig_node
            self._refresh_wind_label()

            self.chk_floor_enable.setChecked(s.floor_enabled)
            self.chk_quick_floor.setChecked(s.floor_enabled)
            self.spin_floor_height.setValue(s.floor_height)
            self.sld_col_radius.set_value(s.collider_radius)
            self.sld_col_friction.set_value(s.collider_friction)

            self.chk_loop_mode.setChecked(s.loop_enabled)
            self.spin_preroll.setValue(s.loop_preroll_passes)
            self.chk_lead_in.setChecked(s.lead_in)
            b_idx = self.cmb_bake_target.findData(s.bake_target)
            if b_idx >= 0:
                self.cmb_bake_target.setCurrentIndex(b_idx)
            self.chk_euler_filter.setChecked(s.euler_filter)
            self.chk_create_set.setChecked(s.create_selection_set)
            self.chk_smart_simplify.setChecked(s.smart_simplify)
            self.spin_simplify_tol.setValue(s.simplify_tolerance)

            self.sld_stagger_frames.set_value(s.stagger_frames)
            self.sld_stagger_amp.set_value(s.stagger_amplitude)
            self.chk_stagger_loop.setChecked(s.stagger_loop_wrap)
        finally:
            self._syncing_ui = False

        self._update_physics_visibility()
        self._on_structural_option_toggled()

    # -- presets ------------------------------------------------------------------------
    @staticmethod
    def _up_axis() -> str:
        try:
            return "Z" if _maya_cmds.upAxis(query=True, axis=True) == "z" else "Y"
        except Exception:
            return "Y"

    def _current_preset(self) -> str:
        return str(self.cmb_preset.currentData() or "")

    def _show_preset(self, name: str) -> None:
        self.cmb_preset.blockSignals(True)
        self.cmb_preset.setCurrentIndex(max(0, self.cmb_preset.findData(name)))
        self.cmb_preset.blockSignals(False)
        self.btn_preset_delete.setEnabled(bool(name) and not self._presets.is_builtin(name))

    def _fill_presets(self, current: str) -> None:
        self.cmb_preset.blockSignals(True)
        self.cmb_preset.clear()
        self.cmb_preset.addItem(self.i18n.tr("preset_custom"), "")
        for name in self._presets.list_all():
            self.cmb_preset.addItem(preset_label(name, self.i18n.lang), name)
        self.cmb_preset.blockSignals(False)
        self._show_preset(current)

    def _on_preset_chosen(self, *_args) -> None:
        name = self._current_preset()
        preset = self._presets.get(name) if name else None
        self._show_preset(name)
        if preset is None:
            return
        now = self.collect_settings()
        fields = {f: getattr(preset, f) for f in PRESET_FIELDS}
        if preset.loop_enabled:
            fields.update(loop_enabled=True, loop_preroll_passes=preset.loop_preroll_passes)
        # Not part of a preset, and reported as off while physics is off
        fields.update(wind_rig_node=self._wind_rig_node, floor_enabled=self.chk_floor_enable.isChecked())
        self.apply_settings(replace(now, **fields))
        self._show_preset(name)

    def _on_save_preset(self) -> None:
        current = self._current_preset()
        name, ok = QtWidgets.QInputDialog.getText(
            self, self.i18n.tr("btn_preset_save"), self.i18n.tr("preset_ask_name"),
            text="" if self._presets.is_builtin(current) else current,
        )
        name = name.strip()
        if not ok or not name:
            return
        if self._presets.is_builtin(name):
            name += " 2"  # it would hide the built-in one, and could not be deleted
        try:
            self._presets.save_user_preset(name, self.collect_settings())
        except OSError as exc:
            self.status_banner.set_status(str(exc), "error")
            return
        self._fill_presets(name)

    def _on_delete_preset(self) -> None:
        name = self._current_preset()
        if not name or self._presets.is_builtin(name):
            return
        ask = QtWidgets.QMessageBox.question(
            self, self.i18n.tr("btn_preset_delete"), "{}: {}".format(self.i18n.tr("btn_preset_delete"), name))
        if enum_int(ask) != enum_int(qt_enum(QtWidgets.QMessageBox, "StandardButton", "Yes")):
            return
        self._presets.delete_user_preset(name)
        self._fill_presets("")

    def _apply_ramp_preset(self, key: str) -> None:
        pts = RAMP_PRESET_POINTS.get(key)
        if pts:
            self.ramp_widget.commit_points([[x, y] for x, y in pts])

    # ------------------------------------------------------------------
    # Maya Runtime Actions
    # ------------------------------------------------------------------

    def _require_maya(self) -> bool:
        if not _IN_MAYA or _maya_cmds is None:
            self.status_banner.set_status(self.i18n.tr("err_no_maya"), "error")
            return False
        return True

    def _show_viewport_hud(self, text: str) -> None:
        if not _IN_MAYA or _maya_cmds is None:
            return
        try:
            if not _maya_cmds.about(batch=True):
                _maya_cmds.inViewMessage(
                    amg=f"<hl>ApexOverlap</hl>: {text}",
                    pos="topCenter",
                    fade=True,
                    fadeStayTime=2400,
                )
        except Exception:
            pass

    def _sync_timeline_from_maya(self) -> None:
        if not _IN_MAYA:
            return
        try:
            s, e = get_timeline_range()
            self.spin_start.setValue(s)
            self.spin_end.setValue(e)
        except Exception:
            pass

    @property
    def _active_chain(self) -> List[str]:
        return flatten_chains(self._active_chains)

    @_active_chain.setter
    def _active_chain(self, nodes: List[str]) -> None:
        self._active_chains = [list(nodes)] if nodes else []

    def _try_adopt_initial_selection(self) -> None:
        if not _IN_MAYA or _maya_cmds is None:
            return
        try:
            chains = detect_chains_from_selection(
                auto_expand=True, detect_branches=self.chk_detect_branches.isChecked()
            )
            if chains and any(entry.status == DRIVEN for entry in self._plan(chains)):
                self._active_chains = chains
                self._capture_sel = self._selected_nodes()
                self._refresh_chain_summary_label()
        except Exception:
            pass

    def _selected_nodes(self) -> List[str]:
        """The selection without the tool's own helpers: a collider or wind arrow is not a chain to overlap."""
        sel = _maya_cmds.ls(selection=True, type="transform", long=True) or []
        helpers = set(_maya_cmds.ls(self._collider_nodes, long=True) or []) if self._collider_nodes else set()
        return [n for n in sel if n not in helpers and not is_wind_rig(n)]

    def _targets(self) -> List[List[str]]:
        """The chains that preview and bake work on for what is selected right now.

        The captured chains stay as long as the selection is the one they came from, the one this tool left
        behind, or empty. Any other selection means other controllers.
        """
        sel = self._selected_nodes()
        known = (self._capture_sel, self._tool_sel, self._active_chain)
        chains = self._active_chains
        if sel and not (chains and any(set(sel) == set(k) for k in known)):
            chains = detect_chains_from_selection(
                auto_expand=self.chk_auto_hierarchy.isChecked(),
                detect_branches=self.chk_detect_branches.isChecked(),
                nodes=sel,
            )
        chains = [[n for n in chain if _maya_cmds.objExists(n)] for chain in chains]
        return [c for c in chains if c]

    def _ensure_chain_from_viewport_or_cache(self) -> bool:
        if not self._require_maya():
            return False
        chains = self._targets()
        if not chains:
            self._active_chains = []
            self._refresh_chain_summary_label()
            self.status_banner.set_status(self.i18n.tr("err_no_chain"), "error")
            self._show_viewport_hud(self.i18n.tr("err_no_chain"))
            return False
        if chains != self._active_chains:
            self._active_chains = chains
            self._capture_sel = self._selected_nodes() or self._capture_sel
        self._refresh_chain_summary_label()
        return True

    def _capture_chain(self, auto_expand: bool, show_hud: bool = True) -> None:
        if not self._require_maya():
            return
        self._capture_nodes(self._selected_nodes(), auto_expand and self.chk_auto_hierarchy.isChecked(), show_hud)

    def _capture_nodes(self, nodes: Sequence[str], expand: bool, show_hud: bool) -> None:
        chains = detect_chains_from_selection(
            auto_expand=expand, detect_branches=self.chk_detect_branches.isChecked(), nodes=nodes
        )
        if not chains:
            self.status_banner.set_status(self.i18n.tr("err_no_chain"), "error")
            if show_hud:
                self._show_viewport_hud(self.i18n.tr("err_no_chain"))
            return
        self._active_chains = chains
        self._capture_sel = list(nodes)
        self._on_structural_option_toggled()  # a running preview follows the newly captured chain
        usable = any(entry.status == DRIVEN for entry in self._plan(chains))
        self.status_banner.set_status(self.lbl_chain_info.text(), "success" if usable else "error")
        if show_hud:
            self._show_viewport_hud(self.lbl_chain_info.text())

    def _on_detect_option_toggled(self) -> None:
        """Look again below the controllers that were picked."""
        if self._syncing_ui or not _IN_MAYA:
            return
        nodes = [n for n in self._capture_sel if _maya_cmds.objExists(n)]
        if self._active_chains and nodes:
            self._capture_nodes(nodes, self.chk_auto_hierarchy.isChecked(), show_hud=False)
        else:
            self._refresh_chain_summary_label()

    # -- what will happen, before it happens ----------------------------------------------
    def _plan(self, chains: Sequence[Sequence[str]]) -> List[PlanEntry]:
        return settings_plan(
            chains, self.collect_settings(), float(self.spin_start.value()), float(self.spin_end.value())
        )

    def _show_selected_targets(self) -> None:
        """Describe the current selection. Nothing is captured: that happens on preview or bake."""
        try:
            if is_live_preview_active() or _maya_cmds.play(query=True, state=True):
                return
            self._refresh_chain_summary_label(self._targets())
        except Exception:
            pass

    def _refresh_chain_summary_label(self, chains: Optional[Sequence[Sequence[str]]] = None) -> None:
        chains = self._active_chains if chains is None else chains
        if not chains or not _IN_MAYA:
            self.lbl_chain_info.setText(self.i18n.tr("lbl_chain_empty"))
            return
        try:
            self.lbl_chain_info.setText(self._describe(chains))
        except Exception as exc:
            self.lbl_chain_info.setText(str(exc))

    def _describe(self, chains: Sequence[Sequence[str]]) -> str:
        tr = self.i18n.tr

        def short(node: str) -> str:
            return node.rsplit("|", 1)[-1]

        chains = [[n for n in chain if _maya_cmds.objExists(n)] for chain in chains]
        chains = [c for c in chains if c]
        plan = self._plan(chains)
        driven = [e.node for e in plan if e.status == DRIVEN]
        if not driven:
            return nothing_to_move(plan)
        moving = set(driven)
        if len(chains) == 1:
            names = [short(n) for n in driven]
            preview = " → ".join(names) if len(names) <= 2 else f"{names[0]} → … → {names[-1]}"
            aim = str(self.cmb_aim_override.currentData() or "auto")
            info = {i.name: i for i in inspect_chain_nodes(chains[0], aim_axis_override=aim)}[driven[0]]
            text = tr("lbl_plan", active=len(driven), chain_preview=preview)
            text += tr("lbl_plan_axis", axis=axis_to_label(info.aim_axis))
        else:
            heads: List[str] = []
            for chain, shared in zip(chains, shared_anchor_flags(chains)):
                first = next((n for n in chain[1 if shared and len(chain) > 1 else 0:] if n in moving), "")
                if first:
                    heads.append(short(first))
            preview = ", ".join(heads[:3]) + (f", … (+{len(heads) - 3})" if len(heads) > 3 else "")
            text = tr("lbl_plan_strands", chains=len(heads), active=len(driven), chain_preview=preview)
        fixed = [short(e.node) for e in plan if e.status == FIXED]
        if fixed:
            names = ", ".join(fixed[:2]) + ("…" if len(fixed) > 2 else "")
            text += "\n" + tr("lbl_plan_fixed", count=len(fixed), names=names)
        return text + self._skipped_text(plan, "\n")

    def _skipped_text(self, plan: Sequence[PlanEntry], before: str) -> str:
        text = ""
        for attr, key in (("reason", "lbl_plan_skipped"), ("partly", "lbl_plan_partly")):
            count = sum(1 for e in plan if getattr(e, attr))
            if count:
                text += before + self.i18n.tr(key, count=count, why=skip_text(plan, attr=attr))
        return text

    def _show_report(self, report: BakeReport) -> None:
        """What a bake did: how many controllers, how far they moved, what was left out."""
        tr = self.i18n.tr
        peaks = []
        if report.max_overlap_deg > 0.01:
            peaks.append("{:.1f}°".format(report.max_overlap_deg))
        if report.max_overlap_units > 0.001:
            peaks.append(tr("peak_move", value=report.max_overlap_units))
        if not peaks and report.plan:
            text, level = tr("status_no_motion"), "error"
        else:
            text = tr("status_done", count=report.node_count, peak=" / ".join(peaks) or "-", elapsed=report.elapsed_sec)
            level = "success"
        text += self._skipped_text(report.plan, " · ")
        if report.stacked:
            text += " · " + tr("status_stacked")
        self.status_banner.set_status(text, level)
        self._show_viewport_hud(text)

    def _on_select_chain_in_maya(self) -> None:
        if not self._require_maya() or not self._active_chain:
            return
        valid = [n for n in self._active_chain if _maya_cmds.objExists(n)]
        if valid:
            _maya_cmds.select(valid, replace=True)
            self._tool_sel = valid

    def _on_clear_chain(self) -> None:
        self._active_chains, self._capture_sel, self._tool_sel = [], [], []
        self._refresh_chain_summary_label()

    def _on_structural_option_toggled(self, *_args) -> None:
        self._refresh_chain_summary_label()
        if self._syncing_ui or not _IN_MAYA:
            return
        try:
            if is_live_preview_active() and self._active_chains:
                stop_live_preview()
                self._start_preview()
        except Exception as exc:
            self._update_live_button_state()
            self.status_banner.set_status(str(exc), "error")

    def _start_preview(self) -> int:
        """Start the Live Preview with exactly the inputs the bake uses."""
        count = start_live_preview_chains(
            chains=self._active_chains,
            settings=self.collect_settings(),
            start_frame=float(self.spin_start.value()),
            end_frame=float(self.spin_end.value()),
            collider_nodes=self._collider_nodes,
        )
        if not count:
            raise ValueError(nothing_to_move(self._plan(self._active_chains)))
        self._playback_before = _read_manifest().get("playback") or self._playback_before
        return count

    def _settle_preview(self) -> None:
        """Play the frames before the range again with the new settings."""
        try:
            if not is_live_preview_active() or self.chk_loop_mode.isChecked():
                return  # a loop settles while it plays
            playing = bool(_maya_cmds.play(query=True, state=True))
            if playing:
                _maya_cmds.play(state=False)
            try:
                settle_live_preview(
                    self.collect_settings(), float(self.spin_start.value()), float(self.spin_end.value())
                )
            finally:
                if playing:
                    _maya_cmds.play(state=True)
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    def _on_any_param_changed(self, *_args) -> None:
        if self._syncing_ui or not _IN_MAYA or ui_undo.is_restoring():
            return
        self._show_preset("")
        self._apply_live_update()

    def _apply_live_update(self) -> None:
        try:
            if is_live_preview_active():
                update_live_parameters(
                    self.collect_settings(), float(self.spin_start.value()), float(self.spin_end.value())
                )
                self._settle_timer.start()
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    def _update_live_button_state(self) -> None:
        active = False
        if _IN_MAYA:
            try:
                active = is_live_preview_active()
            except Exception:
                active = False
        self.btn_live_preview.setProperty("variant", "live_on" if active else "live_off")
        self.btn_live_preview.setText(
            self.i18n.tr("btn_live_preview_off" if active else "btn_live_preview_on")
        )
        self.btn_live_preview.style().unpolish(self.btn_live_preview)
        self.btn_live_preview.style().polish(self.btn_live_preview)

    def _on_toggle_live_preview(self) -> None:
        if not self._require_maya():
            return
        try:
            if is_live_preview_active():
                stop_live_preview()
                self._update_live_button_state()
                self.status_banner.set_status(self.i18n.tr("status_ready"), "info")
                self._show_viewport_hud(self.i18n.tr("btn_live_preview_off"))
                return

            if not self._ensure_chain_from_viewport_or_cache():
                return

            count = self._start_preview()
            self._update_live_button_state()
            msg = f"{self.i18n.tr('status_preview_active')} ({count})"
            self.status_banner.set_status(msg, "live")
            self._show_viewport_hud(msg)
        except Exception as exc:
            self._update_live_button_state()
            self.status_banner.set_status(str(exc), "error")
            self._show_viewport_hud(str(exc))

    def _on_bake_overlap(self) -> None:
        if not self._require_maya():
            return
        try:
            # While previewing, bake what is being previewed, whatever happens to be selected right now
            previewing = is_live_preview_active() and bool(self._active_chains)
            if not previewing and not self._ensure_chain_from_viewport_or_cache():
                return
            if is_live_preview_active():
                stop_live_preview()
                self._update_live_button_state()

            self.status_banner.set_status(self.i18n.tr("status_baking"), "info")
            self.status_banner.set_progress(0.02)

            settings = self.collect_settings()
            # The bake and the selection after it are ONE undo step
            _maya_cmds.undoInfo(openChunk=True, chunkName="ApexOverlapBake")
            try:
                report = bake_chains_overlap(
                    chains=self._active_chains,
                    settings=settings,
                    start_frame=float(self.spin_start.value()),
                    end_frame=float(self.spin_end.value()),
                    collider_nodes=self._collider_nodes,
                    progress_cb=self.status_banner.set_progress,
                )
                self.status_banner.set_progress(None)
                if report.baked_nodes:
                    _maya_cmds.select(report.baked_nodes, replace=True)
                    self._tool_sel = list(report.baked_nodes)
            finally:
                _maya_cmds.undoInfo(closeChunk=True)
            self._show_report(report)
        except Exception as exc:
            self.status_banner.set_progress(None)
            self.status_banner.set_status(str(exc), "error")
            self._show_viewport_hud(str(exc))

    def _on_undo_bake(self) -> None:
        if not self._require_maya():
            return
        try:
            _maya_cmds.undo()
            self._refresh_jiggle_list_ui()
            self.status_banner.set_status(self.i18n.tr("status_ready"), "info")
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    # ------------------------------------------------------------------
    # Surface Jiggle / Fake Muscle / Aux Control Handlers
    # ------------------------------------------------------------------

    def _selected_jiggle_ctrl(self) -> Optional[str]:
        item = self.list_jiggle.currentItem()
        if item is not None:
            ctrl = str(item.data(qt_enum(QtCore.Qt, "ItemDataRole", "UserRole")) or "")
            if ctrl and (_maya_cmds is None or _maya_cmds.objExists(ctrl)):
                return ctrl
        if _IN_MAYA and _maya_cmds is not None:
            for node in _maya_cmds.ls(selection=True, type="transform", long=True) or []:
                if _maya_cmds.attributeQuery("apexJiggleRig", node=node, exists=True):
                    return node
        return None

    def _refresh_jiggle_list_ui(self) -> None:
        if not _IN_MAYA:
            return
        prev_ctrl = None
        if self.list_jiggle.currentItem() is not None:
            prev_ctrl = str(self.list_jiggle.currentItem().data(qt_enum(QtCore.Qt, "ItemDataRole", "UserRole")) or "")
        self.list_jiggle.blockSignals(True)
        try:
            self.list_jiggle.clear()
            restore_row = -1
            for row, info in enumerate(list_jiggle_controls()):
                short = info.ctrl.rsplit("|", 1)[-1]
                tag = "[Surface]" if info.kind == "surface" else "[Aux]"
                extra = (
                    info.mesh.rsplit("|", 1)[-1]
                    if info.kind == "surface"
                    else info.target_rig_ctrl.rsplit("|", 1)[-1]
                )
                label = f"{tag} {short} ({extra})" if extra else f"{tag} {short}"
                item = QtWidgets.QListWidgetItem(label)
                item.setData(qt_enum(QtCore.Qt, "ItemDataRole", "UserRole"), info.ctrl)
                item.setData(enum_int(qt_enum(QtCore.Qt, "ItemDataRole", "UserRole")) + 1, info)
                self.list_jiggle.addItem(item)
                if prev_ctrl and info.ctrl == prev_ctrl:
                    restore_row = row
            if restore_row >= 0:
                self.list_jiggle.setCurrentRow(restore_row)
            elif self.list_jiggle.count() > 0:
                self.list_jiggle.setCurrentRow(0)
        finally:
            self.list_jiggle.blockSignals(False)

    def _on_jiggle_list_selected(
        self,
        current: Optional[QtWidgets.QListWidgetItem],
        _prev: Optional[QtWidgets.QListWidgetItem],
    ) -> None:
        if current is None:
            return
        info = current.data(enum_int(qt_enum(QtCore.Qt, "ItemDataRole", "UserRole")) + 1)
        if not isinstance(info, JiggleControlInfo):
            return
        self.edit_jiggle_name.setText(info.ctrl.rsplit("|", 1)[-1])
        self.shape_bar.set_mode(info.shape, emit=False)
        self.sld_jiggle_size.set_value(info.size, emit=False)
        fm_idx = self.cmb_falloff_mode.findData(info.falloff_mode)
        if fm_idx >= 0:
            self.cmb_falloff_mode.setCurrentIndex(fm_idx)
        fc_idx = self.cmb_falloff_curve.findData(info.falloff_curve)
        if fc_idx >= 0:
            self.cmb_falloff_curve.setCurrentIndex(fc_idx)
        self.sld_falloff_radius.set_value(info.radius, emit=False)
        self.chk_jiggle_world_orient.setChecked(info.world_orient)
        if _IN_MAYA and _maya_cmds is not None and _maya_cmds.objExists(info.ctrl):
            try:
                _maya_cmds.select(info.ctrl, replace=True)
            except Exception:
                pass

    def _on_create_surface_jiggle(self) -> None:
        if not self._require_maya():
            return
        try:
            name = self.edit_jiggle_name.text().strip() or "apexJiggle"
            info = create_surface_jiggle_control(
                name=name,
                radius=float(self.sld_falloff_radius.value()),
                falloff_mode=str(self.cmb_falloff_mode.currentData() or FalloffMode.SURFACE.value),
                falloff_curve=str(self.cmb_falloff_curve.currentData() or FalloffCurve.SPLINE.value),
                shape=self.shape_bar.current_mode(),
                size=float(self.sld_jiggle_size.value()),
                orient_to_world=self.chk_jiggle_world_orient.isChecked(),
                use_soft_selection=self.chk_jiggle_soft_sel.isChecked(),
            )
            self._refresh_jiggle_list_ui()
            for i in range(self.list_jiggle.count()):
                if self.list_jiggle.item(i).data(qt_enum(QtCore.Qt, "ItemDataRole", "UserRole")) == info.ctrl:
                    self.list_jiggle.setCurrentRow(i)
                    break
            short = info.ctrl.rsplit("|", 1)[-1]
            msg = self.i18n.tr("status_jiggle_created", name=short)
            self.status_banner.set_status(msg, "success")
            self._show_viewport_hud(msg)
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")
            self._show_viewport_hud(str(exc))

    def _on_create_aux_ctrl(self) -> None:
        if not self._require_maya():
            return
        try:
            sel = _maya_cmds.ls(selection=True, type="transform", long=True) or []
            if not sel:
                raise ValueError(self.i18n.tr("err_no_chain"))
            info = create_aux_overlap_control(
                target_rig_ctrl=sel[0],
                shape=self.shape_bar.current_mode(),
                size=float(self.sld_jiggle_size.value()),
                orient_to_world=self.chk_jiggle_world_orient.isChecked(),
            )
            self._refresh_jiggle_list_ui()
            for i in range(self.list_jiggle.count()):
                if self.list_jiggle.item(i).data(qt_enum(QtCore.Qt, "ItemDataRole", "UserRole")) == info.ctrl:
                    self.list_jiggle.setCurrentRow(i)
                    break
            short = info.ctrl.rsplit("|", 1)[-1]
            msg = self.i18n.tr("status_aux_created", name=short)
            self.status_banner.set_status(msg, "success")
            self._show_viewport_hud(msg)
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")
            self._show_viewport_hud(str(exc))

    def _on_jiggle_paint_weights(self, mode: str = "paint") -> None:
        if not self._require_maya():
            return
        ctrl = self._selected_jiggle_ctrl()
        if not ctrl:
            return
        try:
            open_paint_weights_tool(ctrl, mode=mode)
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    def _on_jiggle_brush_settings(self) -> None:
        if not self._require_maya():
            return
        try:
            open_paint_tool_settings()
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    def _on_jiggle_smooth_weights(self) -> None:
        if not self._require_maya():
            return
        ctrl = self._selected_jiggle_ctrl()
        if not ctrl:
            return
        try:
            cnt = smooth_jiggle_weights(ctrl, iterations=2, strength=0.5)
            msg = self.i18n.tr("status_jiggle_weights", count=cnt)
            self.status_banner.set_status(msg, "success")
            self._show_viewport_hud(msg)
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    def _on_jiggle_recalc_weights(self) -> None:
        if not self._require_maya():
            return
        ctrl = self._selected_jiggle_ctrl()
        if not ctrl:
            return
        try:
            cnt = recalculate_jiggle_weights(
                ctrl,
                radius=float(self.sld_falloff_radius.value()),
                falloff_mode=str(self.cmb_falloff_mode.currentData() or FalloffMode.SURFACE.value),
                falloff_curve=str(self.cmb_falloff_curve.currentData() or FalloffCurve.SPLINE.value),
            )
            self._refresh_jiggle_list_ui()
            msg = self.i18n.tr("status_jiggle_weights", count=cnt)
            self.status_banner.set_status(msg, "success")
            self._show_viewport_hud(msg)
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    def _on_jiggle_update_shape(self) -> None:
        if not self._require_maya():
            return
        ctrl = self._selected_jiggle_ctrl()
        if not ctrl:
            return
        try:
            update_jiggle_appearance(
                ctrl,
                shape=self.shape_bar.current_mode(),
                size=float(self.sld_jiggle_size.value()),
                new_name=self.edit_jiggle_name.text().strip() or None,
            )
            self._refresh_jiggle_list_ui()
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    def _on_jiggle_toggle_world(self) -> None:
        if not self._require_maya():
            return
        ctrl = self._selected_jiggle_ctrl()
        if not ctrl:
            return
        try:
            cur = bool(
                _maya_cmds.getAttr(f"{ctrl}.apexJiggleWorldOrient")
                if _maya_cmds.attributeQuery("apexJiggleWorldOrient", node=ctrl, exists=True)
                else True
            )
            set_jiggle_world_orient(ctrl, not cur)
            self.chk_jiggle_world_orient.setChecked(not cur)
            self._refresh_jiggle_list_ui()
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    def _on_jiggle_sim_bake(self) -> None:
        if not self._require_maya():
            return
        ctrl = self._selected_jiggle_ctrl()
        if not ctrl:
            self.status_banner.set_status(self.i18n.tr("err_no_chain"), "error")
            return
        try:
            if is_live_preview_active():
                stop_live_preview()
                self._update_live_button_state()
            settings = self.collect_settings()
            settings.skip_root = False
            if not settings.overlap_translation:
                settings.solver_mode = SolverMode.SPRING.value
                settings.overlap_rotation = False
                settings.overlap_translation = True
                settings.amplitude = max(0.65, settings.amplitude)
                settings.stiffness = max(12.0, settings.stiffness)
                settings.damping = min(5.0, max(1.8, settings.damping))
                settings.ramp_points = [[0.0, 1.0], [1.0, 1.0]]

            self.status_banner.set_status(self.i18n.tr("status_baking"), "info")
            report = bake_chains_overlap(
                chains=[[ctrl]],
                settings=settings,
                start_frame=float(self.spin_start.value()),
                end_frame=float(self.spin_end.value()),
                collider_nodes=self._collider_nodes,
                chain_label=ctrl.rsplit("|", 1)[-1],
                progress_cb=self.status_banner.set_progress,
            )
            self.status_banner.set_progress(None)
            _maya_cmds.select(ctrl, replace=True)
            self._show_report(report)
        except Exception as exc:
            self.status_banner.set_progress(None)
            self.status_banner.set_status(str(exc), "error")
            self._show_viewport_hud(str(exc))

    def _on_aux_bake_to_rig(self) -> None:
        if not self._require_maya():
            return
        ctrl = self._selected_jiggle_ctrl()
        if not ctrl:
            return
        try:
            tgt = bake_aux_to_rig_and_cleanup(
                ctrl,
                start_frame=float(self.spin_start.value()),
                end_frame=float(self.spin_end.value()),
            )
            self._refresh_jiggle_list_ui()
            msg = self.i18n.tr("status_aux_baked", target=tgt.rsplit("|", 1)[-1])
            self.status_banner.set_status(msg, "success")
            self._show_viewport_hud(msg)
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")
            self._show_viewport_hud(str(exc))

    def _on_jiggle_delete(self) -> None:
        if not self._require_maya():
            return
        ctrl = self._selected_jiggle_ctrl()
        if not ctrl:
            return
        try:
            delete_jiggle_control(ctrl)
            self._refresh_jiggle_list_ui()
            self.status_banner.set_status(self.i18n.tr("status_ready"), "info")
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    # ------------------------------------------------------------------
    # Wind & Colliders Handlers
    # ------------------------------------------------------------------

    def _refresh_wind_label(self) -> None:
        if self._wind_rig_node:
            self.lbl_wind_rig.setText(self.i18n.tr("lbl_wind_rig_linked", name=self._wind_rig_node))
        else:
            self.lbl_wind_rig.setText(self.i18n.tr("lbl_wind_rig_none"))

    def _on_create_wind_rig(self) -> None:
        if not self._require_maya():
            return
        try:
            ctrl = create_wind_arrow_rig(
                strength=max(1.0, self.sld_wind_str.value()),
                frequency=self.sld_wind_freq.value(),
                turbulence=self.sld_wind_turb.value(),
            )
            self._wind_rig_node = ctrl
            self._refresh_wind_label()
            self._on_any_param_changed()
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    def _on_link_wind_rig(self) -> None:
        if not self._require_maya():
            return
        sel = _maya_cmds.ls(selection=True) or []
        if sel and is_wind_rig(sel[0]):
            self._wind_rig_node = sel[0]
            self._refresh_wind_label()
            self._on_any_param_changed()

    def _add_collider_item(self, node: str) -> None:
        if node not in self._collider_nodes:
            self._collider_nodes.append(node)
            self.list_colliders.addItem(node)
            self._on_structural_option_toggled()

    def _on_add_sphere_collider(self) -> None:
        if not self._require_maya():
            return
        self._add_collider_item(create_sphere_collider_proxy())

    def _on_add_capsule_collider(self) -> None:
        if not self._require_maya():
            return
        self._add_collider_item(create_capsule_collider_proxy())

    def _on_add_mesh_collider(self) -> None:
        if not self._require_maya():
            return
        for node in _maya_cmds.ls(selection=True, type="transform") or []:
            shapes = _maya_cmds.listRelatives(node, shapes=True, type="mesh") or []
            if shapes:
                self._add_collider_item(node)

    def _on_remove_collider(self) -> None:
        for item in self.list_colliders.selectedItems():
            name = item.text()
            if name in self._collider_nodes:
                self._collider_nodes.remove(name)
            self.list_colliders.takeItem(self.list_colliders.row(item))
        self._on_structural_option_toggled()

    # ------------------------------------------------------------------
    # Key Offset & Attribute Spring Handlers
    # ------------------------------------------------------------------

    def _on_bake_attr_spring(self) -> None:
        if not self._require_maya():
            return
        pairs = get_selected_channelbox_attrs()
        if not pairs:
            self.status_banner.set_status(self.i18n.tr("attr_desc"), "error")
            return
        try:
            report = bake_attribute_spring(
                node_attrs=pairs,
                settings=self.collect_settings(),
                start_frame=float(self.spin_start.value()),
                end_frame=float(self.spin_end.value()),
            )
            self._update_live_button_state()
            self._show_report(report)
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")

    def _on_apply_stagger(self) -> None:
        try:
            if not self._ensure_chain_from_viewport_or_cache():
                return
            settings = self.collect_settings()
            settings.solver_mode = SolverMode.STAGGER.value
            report = bake_chains_overlap(
                chains=self._active_chains,
                settings=settings,
                start_frame=float(self.spin_start.value()),
                end_frame=float(self.spin_end.value()),
                chain_label="Stagger",
            )
            self._update_live_button_state()
            self._show_report(report)
        except Exception as exc:
            self.status_banner.set_status(str(exc), "error")


def restore_window(lang: str = "ko") -> Optional[ApexOverlapWindow]:
    """Safe compatibility hook for legacy Maya layouts that saved a v1.x workspaceControl.

    Defers removal of any stale sidebar workspaceControl so Maya never crashes during
    layout restore and ApexOverlap never auto-docks into the sidebar again.
    """
    if not _IN_MAYA:
        return show_window(lang=lang)
    try:
        import maya.utils

        maya.utils.executeDeferred(_delete_existing_workspace_control)
    except Exception:
        pass
    return None


def show_window(lang: str = "ko", dockable: bool = False, dock_sidebar: bool = False) -> ApexOverlapWindow:
    """Launch ApexOverlap as a clean floating Maya tool window (never auto-docks)."""
    _delete_existing_workspace_control()

    if _is_qt_alive(ApexOverlapWindow._instance):
        try:
            ApexOverlapWindow._instance.close()  # type: ignore[union-attr]
            ApexOverlapWindow._instance.deleteLater()  # type: ignore[union-attr]
        except Exception:
            pass

    win = ApexOverlapWindow(parent=_get_maya_main_window(), lang=lang)
    ApexOverlapWindow._instance = win
    win.show()
    win.raise_()
    win.activateWindow()
    return win
