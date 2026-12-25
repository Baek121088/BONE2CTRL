"""Dialogs for Arugs: AI Auto-Assign (API / CLI / Chatbot), Manual Button Editor, Settings, Preset Save, About."""

from __future__ import annotations

from typing import Callable, Dict, List, Optional

from kallos.qt_compat import QtCore, QtGui, QtWidgets, maya_runtime_label, qt_enum

from kallos.picker import __title__, __version__
from kallos.picker.ai.api_client import APIConfig, PROVIDER_DEFAULTS, call_llm_api
from kallos.picker.ai.cli_agent import CLI_AGENTS, detect_available_cli_agents, run_cli_agent
from kallos.picker.ai.prompt_builder import SYSTEM_PROMPT, build_chatbot_prompt, build_user_prompt
from kallos.picker.ai.response_parser import parse_ai_assignments
from kallos.picker.core.extractor import ExtractionResult, extract_visible_controllers
from kallos.picker.core.maya_bridge import BaseMayaBackend
from kallos.picker.core.models import PickerButtonData, PresetDefinition
from kallos.picker.core.presets import PresetRegistry
from kallos.picker.core.storage import SessionStore
from kallos.picker.ui.shapes import SHAPE_OPTIONS
from kallos.picker.i18n import t, t_html


SWATCH_COLORS = [
    ("#E5B94E", "Center Gold"),
    ("#4E9AE5", "Left Blue"),
    ("#E55E5E", "Right Red"),
    ("#8BC34A", "Root Green"),
    ("#64C7D9", "Left PV Cyan"),
    ("#F08C5B", "Right PV Orange"),
    ("#A57CE5", "Switch Purple"),
    ("#5a9bd6", "Maya Blue"),
]


class _AIWorkerThread(QtCore.QThread):
    """Background worker so API / CLI calls never freeze Maya's UI thread."""

    finished_ok = QtCore.Signal(str)
    failed = QtCore.Signal(str)

    def __init__(self, fn: Callable[[], str], parent: Optional[QtCore.QObject] = None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:
        try:
            output = self._fn()
            self.finished_ok.emit(output)
        except Exception as exc:
            self.failed.emit(str(exc))


# Running AI calls. Held here, not by the dialog, so closing a window never destroys a live thread.
_ACTIVE_WORKERS: set = set()


class ButtonEditorDialog(QtWidgets.QDialog):
    """Manual editor for creating or customizing a picker button."""

    def __init__(
        self,
        button: PickerButtonData,
        backend: BaseMayaBackend,
        parent: Optional[QtWidgets.QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Edit Picker Button — {label}", label=button.label))
        self.setMinimumWidth(420)
        self._button = button
        self._backend = backend
        self._color_hex = button.color

        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()

        self.label_edit = QtWidgets.QLineEdit(button.label)
        form.addRow(t("Label:"), self.label_edit)

        self.controls_edit = QtWidgets.QPlainTextEdit("\n".join(button.controls))
        self.controls_edit.setPlaceholderText(t("One Maya controller name per line (e.g., Head_Ctrl)"))
        self.controls_edit.setFixedHeight(84)

        ctrl_box = QtWidgets.QVBoxLayout()
        ctrl_box.addWidget(self.controls_edit)
        grab_row = QtWidgets.QHBoxLayout()
        self.grab_btn = QtWidgets.QPushButton(t("Grab Maya Selection"))
        self.grab_btn.clicked.connect(self._grab_maya_selection)
        self.append_btn = QtWidgets.QPushButton(t("Append Selection"))
        self.append_btn.clicked.connect(self._append_maya_selection)
        grab_row.addWidget(self.grab_btn)
        grab_row.addWidget(self.append_btn)
        ctrl_box.addLayout(grab_row)
        form.addRow(t("Controls:"), ctrl_box)

        self.shape_combo = QtWidgets.QComboBox()
        for label_txt, shape_key in SHAPE_OPTIONS:
            self.shape_combo.addItem(t(label_txt), shape_key)
        idx = self.shape_combo.findData(button.shape)
        if idx >= 0:
            self.shape_combo.setCurrentIndex(idx)
        form.addRow(t("Shape:"), self.shape_combo)

        self.rotation_spin = QtWidgets.QDoubleSpinBox()
        self.rotation_spin.setRange(-180.0, 180.0)
        self.rotation_spin.setSingleStep(5.0)
        self.rotation_spin.setDecimals(1)
        self.rotation_spin.setSuffix("°")
        self.rotation_spin.setValue(button.rotation)
        form.addRow(t("Rotation:"), self.rotation_spin)

        # Color picker + swatches
        color_row = QtWidgets.QHBoxLayout()
        self.color_preview = QtWidgets.QPushButton(self._color_hex)
        self.color_preview.clicked.connect(self._pick_custom_color)
        self._refresh_color_preview()
        color_row.addWidget(self.color_preview)

        for hex_col, tip in SWATCH_COLORS:
            sw = QtWidgets.QPushButton()
            sw.setFixedSize(22, 22)
            sw.setToolTip(t(tip))
            sw.setStyleSheet(
                f"background-color: {hex_col}; border: 1px solid #222; border-radius: 4px; padding: 0;"
            )
            sw.clicked.connect(lambda _checked=False, c=hex_col: self._set_color(c))
            color_row.addWidget(sw)
        form.addRow(t("Color:"), color_row)

        size_row = QtWidgets.QHBoxLayout()
        self.width_spin = QtWidgets.QDoubleSpinBox()
        self.width_spin.setRange(0.03, 0.45)
        self.width_spin.setSingleStep(0.01)
        self.width_spin.setDecimals(3)
        self.width_spin.setValue(button.width)

        self.height_spin = QtWidgets.QDoubleSpinBox()
        self.height_spin.setRange(0.02, 0.25)
        self.height_spin.setSingleStep(0.005)
        self.height_spin.setDecimals(3)
        self.height_spin.setValue(button.height)

        size_row.addWidget(QtWidgets.QLabel("W:"))
        size_row.addWidget(self.width_spin)
        size_row.addWidget(QtWidgets.QLabel("H:"))
        size_row.addWidget(self.height_spin)
        form.addRow(t("Size (Norm):"), size_row)

        self.tooltip_edit = QtWidgets.QLineEdit(button.tooltip)
        form.addRow(t("Tooltip:"), self.tooltip_edit)

        layout.addLayout(form)

        buttons = QtWidgets.QDialogButtonBox(
            qt_enum(QtWidgets.QDialogButtonBox, "StandardButton", "Ok")
            | qt_enum(QtWidgets.QDialogButtonBox, "StandardButton", "Cancel")
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _set_color(self, hex_col: str) -> None:
        self._color_hex = hex_col
        self._refresh_color_preview()

    def _refresh_color_preview(self) -> None:
        self.color_preview.setText(self._color_hex)
        self.color_preview.setStyleSheet(
            f"background-color: {self._color_hex}; color: #111; font-weight: 600; "
            "border: 1px solid #222; border-radius: 4px; padding: 4px 8px;"
        )

    def _pick_custom_color(self) -> None:
        chosen = QtWidgets.QColorDialog.getColor(QtGui.QColor(self._color_hex), self, t("Select Button Color"))
        if chosen.isValid():
            self._set_color(chosen.name())

    def _grab_maya_selection(self) -> None:
        sel = [s.split("|")[-1].split(":")[-1] for s in self._backend.get_selection()]
        if not sel:
            QtWidgets.QMessageBox.information(self, __title__, t("No objects are currently selected in Maya."))
            return
        self.controls_edit.setPlainText("\n".join(sel))

    def _append_maya_selection(self) -> None:
        sel = [s.split("|")[-1].split(":")[-1] for s in self._backend.get_selection()]
        if not sel:
            return
        existing = [ln.strip() for ln in self.controls_edit.toPlainText().splitlines() if ln.strip()]
        for item in sel:
            if item not in existing:
                existing.append(item)
        self.controls_edit.setPlainText("\n".join(existing))

    def apply_to_button(self) -> PickerButtonData:
        self._button.label = self.label_edit.text().strip() or self._button.label
        self._button.controls = [
            ln.strip().split("|")[-1].split(":")[-1]
            for ln in self.controls_edit.toPlainText().splitlines()
            if ln.strip()
        ]
        self._button.shape = str(self.shape_combo.currentData())
        self._button.rotation = float(self.rotation_spin.value())
        self._button.color = self._color_hex
        self._button.width = float(self.width_spin.value())
        self._button.height = float(self.height_spin.value())
        self._button.tooltip = self.tooltip_edit.text().strip()
        return self._button


class AIAssignDialog(QtWidgets.QDialog):
    """Unified AI workflow dialog supporting API Key Agent, Local CLI Agent, and Chatbot Mode."""

    def __init__(
        self,
        backend: BaseMayaBackend,
        registry: PresetRegistry,
        session_store: SessionStore,
        active_preset_id: str,
        initial_root: str = "",
        initial_tab: int = 0,  # 0=API Key, 1=Local CLI, 2=Chatbot
        parent: Optional[QtWidgets.QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("BONE2CTRL Picker — AI Auto-Assign"))
        self.resize(680, 620)

        self._backend = backend
        self._registry = registry
        self._session_store = session_store
        self._settings = session_store.load_settings()
        self._active_preset_id = active_preset_id
        self._extraction: Optional[ExtractionResult] = None
        self._worker: Optional[_AIWorkerThread] = None

        # Output populated when user succeeds
        self.parsed_assignments: Optional[Dict[str, Dict[str, List[str]]]] = None
        self.extraction_result: Optional[ExtractionResult] = None

        root_layout = QtWidgets.QVBoxLayout(self)

        # ---- Step 1: Root & Extraction Bar ----
        extract_group = QtWidgets.QGroupBox(t("1. Extract Visible NURBS Curve Controllers"))
        extract_layout = QtWidgets.QVBoxLayout(extract_group)

        row1 = QtWidgets.QHBoxLayout()
        row1.addWidget(QtWidgets.QLabel(t("Root Controller:")))
        self.root_edit = QtWidgets.QLineEdit(initial_root)
        self.root_edit.setPlaceholderText(t("Select Root controller in Maya or type name..."))
        row1.addWidget(self.root_edit, 1)

        self.pick_sel_btn = QtWidgets.QPushButton(t("Use Selection"))
        self.pick_sel_btn.clicked.connect(self._use_maya_selection)
        row1.addWidget(self.pick_sel_btn)

        self.extract_btn = QtWidgets.QPushButton(t("Extract Curves"))
        self.extract_btn.setProperty("accent", True)
        self.extract_btn.clicked.connect(self._run_extraction)
        row1.addWidget(self.extract_btn)
        extract_layout.addLayout(row1)

        row2 = QtWidgets.QHBoxLayout()
        row2.addWidget(QtWidgets.QLabel(t("Target Preset:")))
        self.target_preset_combo = QtWidgets.QComboBox()
        self._populate_preset_targets()
        row2.addWidget(self.target_preset_combo, 1)

        self.extract_status = QtWidgets.QLabel(t("Not extracted yet (hidden curves will be excluded)."))
        self.extract_status.setProperty("muted", True)
        row2.addWidget(self.extract_status, 2)
        extract_layout.addLayout(row2)
        root_layout.addWidget(extract_group)

        # ---- Step 2: Prompt Input ----
        prompt_group = QtWidgets.QGroupBox(t("2. Prompt Instruction"))
        prompt_layout = QtWidgets.QVBoxLayout(prompt_group)
        self.prompt_edit = QtWidgets.QPlainTextEdit(
            t("Analyze the visible controllers under the selected Root and assign all primary controls "
              "to the matching preset slots. Do not include hidden or secondary tweak controllers.")
        )
        self.prompt_edit.setFixedHeight(64)
        prompt_layout.addWidget(self.prompt_edit)
        root_layout.addWidget(prompt_group)

        # ---- Step 3: AI Mode Tabs ----
        self.tabs = QtWidgets.QTabWidget()
        self.tabs.addTab(self._build_api_tab(), t("Agent (API Key)"))
        self.tabs.addTab(self._build_cli_tab(), t("Local Agent (Codex / Claude / Antigravity)"))
        self.tabs.addTab(self._build_chatbot_tab(), t("Chatbot Mode (Prompt -> Code)"))
        self.tabs.setCurrentIndex(max(0, min(2, initial_tab)))
        root_layout.addWidget(self.tabs, 1)

        # ---- Footer Log & Close ----
        self.log_label = QtWidgets.QLabel(t("Ready. Extract visible controllers first, then run AI or Chatbot mode."))
        self.log_label.setWordWrap(True)
        root_layout.addWidget(self.log_label)

        footer = QtWidgets.QHBoxLayout()
        footer.addStretch()
        self.close_btn = QtWidgets.QPushButton(t("Close"))
        self.close_btn.clicked.connect(self.reject)
        footer.addWidget(self.close_btn)
        root_layout.addLayout(footer)

        # Auto-fill root from Maya selection if empty
        if not self.root_edit.text().strip():
            sel = self._backend.get_selection()
            if sel:
                self.root_edit.setText(sel[0])

    def _populate_preset_targets(self) -> None:
        self.target_preset_combo.clear()
        self.target_preset_combo.addItem(t("Both IK Biped & FK Biped"), "__both_ik_fk__")
        for preset in self._registry.list_presets():
            if preset.slots:
                self.target_preset_combo.addItem(
                    t("{name} ({count} slots)", name=t(preset.name), count=len(preset.slots)), preset.preset_id
                )
        idx = self.target_preset_combo.findData(self._active_preset_id)
        if idx >= 0:
            self.target_preset_combo.setCurrentIndex(idx)

    def _selected_target_presets(self) -> List[PresetDefinition]:
        data = str(self.target_preset_combo.currentData())
        if data == "__both_ik_fk__":
            presets = []
            for pid in ("ik_biped", "fk_biped"):
                p = self._registry.get(pid)
                if p is not None:
                    presets.append(p)
            return presets
        p = self._registry.get(data)
        return [p] if p else []

    def _build_api_tab(self) -> QtWidgets.QWidget:
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)
        form = QtWidgets.QFormLayout()

        self.provider_combo = QtWidgets.QComboBox()
        for key, meta in PROVIDER_DEFAULTS.items():
            self.provider_combo.addItem(meta["label"], key)
        idx = self.provider_combo.findData(self._settings.get("api_provider", "gemini"))
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        form.addRow(t("Provider:"), self.provider_combo)

        self.model_edit = QtWidgets.QLineEdit(str(self._settings.get("api_model", "gemini-2.5-flash")))
        form.addRow(t("Model:"), self.model_edit)

        key_row = QtWidgets.QHBoxLayout()
        self.api_key_edit = QtWidgets.QLineEdit(str(self._settings.get("api_key", "")))
        self.api_key_edit.setEchoMode(qt_enum(QtWidgets.QLineEdit, "EchoMode", "Password"))
        self.api_key_edit.setPlaceholderText(t("Paste your API key (saved locally in ~/.arugs/settings.json)"))
        self.show_key_chk = QtWidgets.QCheckBox(t("Show"))
        self.show_key_chk.toggled.connect(
            lambda checked: self.api_key_edit.setEchoMode(
                qt_enum(QtWidgets.QLineEdit, "EchoMode", "Normal")
                if checked
                else qt_enum(QtWidgets.QLineEdit, "EchoMode", "Password")
            )
        )
        key_row.addWidget(self.api_key_edit, 1)
        key_row.addWidget(self.show_key_chk)
        form.addRow(t("API Key:"), key_row)

        self.base_url_edit = QtWidgets.QLineEdit(str(self._settings.get("api_base_url", "")))
        self.base_url_edit.setPlaceholderText(t("Optional custom endpoint (e.g., http://localhost:11434/v1/chat/completions)"))
        form.addRow(t("Base URL:"), self.base_url_edit)

        layout.addLayout(form)
        layout.addStretch()

        self.run_api_btn = QtWidgets.QPushButton(t("Run AI Agent & Auto-Assign").replace("&", "&&"))
        self.run_api_btn.setProperty("accent", True)
        self.run_api_btn.clicked.connect(self._run_api_agent)
        layout.addWidget(self.run_api_btn)
        return tab

    def _build_cli_tab(self) -> QtWidgets.QWidget:
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)

        detected = detect_available_cli_agents()
        form = QtWidgets.QFormLayout()

        self.cli_combo = QtWidgets.QComboBox()
        for aid, spec in CLI_AGENTS.items():
            if aid == "custom":
                label = spec.label
            else:
                status = t("Detected") if detected.get(aid) else t("Not on PATH")
                label = f"{spec.label}  [{status}]"
            self.cli_combo.addItem(label, aid)
        idx = self.cli_combo.findData(self._settings.get("cli_agent", "codex"))
        if idx >= 0:
            self.cli_combo.setCurrentIndex(idx)
        form.addRow(t("Local Agent:"), self.cli_combo)

        self.cli_custom_edit = QtWidgets.QLineEdit(str(self._settings.get("cli_custom_command", "")))
        self.cli_custom_edit.setPlaceholderText(
            t("Only for Custom CLI — e.g.: my-agent --prompt-file {prompt_file}")
        )
        form.addRow(t("Custom Command:"), self.cli_custom_edit)

        info = QtWidgets.QLabel(
            t("Runs Codex CLI, Claude Code, Antigravity CLI (agy), or any custom local agent "
              "asynchronously so Maya stays responsive. Uses your local CLI login with no API key entry needed.")
        )
        info.setWordWrap(True)
        info.setProperty("muted", True)

        layout.addLayout(form)
        layout.addWidget(info)
        layout.addStretch()

        self.run_cli_btn = QtWidgets.QPushButton(t("Run Local CLI Agent & Auto-Assign").replace("&", "&&"))
        self.run_cli_btn.setProperty("accent", True)
        self.run_cli_btn.clicked.connect(self._run_cli_agent)
        layout.addWidget(self.run_cli_btn)
        return tab

    def _build_chatbot_tab(self) -> QtWidgets.QWidget:
        tab = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(tab)

        step1_row = QtWidgets.QHBoxLayout()
        self.copy_prompt_btn = QtWidgets.QPushButton(t("1. Generate & Copy Prompt to Clipboard").replace("&", "&&"))
        self.copy_prompt_btn.setProperty("accent", True)
        self.copy_prompt_btn.clicked.connect(self._generate_and_copy_chatbot_prompt)
        step1_row.addWidget(self.copy_prompt_btn)
        layout.addLayout(step1_row)

        self.generated_prompt_view = QtWidgets.QPlainTextEdit()
        self.generated_prompt_view.setReadOnly(True)
        self.generated_prompt_view.setFixedHeight(90)
        self.generated_prompt_view.setPlaceholderText(
            t("Click 'Generate & Copy Prompt' to extract visible controllers and build a ready-to-paste Chatbot prompt.")
        )
        layout.addWidget(self.generated_prompt_view)

        layout.addWidget(QtWidgets.QLabel(t("2. Paste the JSON / Python Code Returned by Your Chatbot:")))
        self.chatbot_response_edit = QtWidgets.QPlainTextEdit()
        self.chatbot_response_edit.setPlaceholderText(
            t("Paste the chatbot output here (JSON, ```json ...```, or Python dict code)...")
        )
        layout.addWidget(self.chatbot_response_edit, 1)

        self.apply_chatbot_btn = QtWidgets.QPushButton(t("Apply Chatbot Code to Picker"))
        self.apply_chatbot_btn.setProperty("accent", True)
        self.apply_chatbot_btn.clicked.connect(self._apply_chatbot_code)
        layout.addWidget(self.apply_chatbot_btn)
        return tab

    # ---- Actions ----

    def _on_provider_changed(self) -> None:
        prov = str(self.provider_combo.currentData())
        defaults = PROVIDER_DEFAULTS.get(prov, {})
        if defaults:
            self.model_edit.setText(defaults["default_model"])
            if prov == "openai_compatible":
                self.base_url_edit.setText(defaults["base_url"])
            else:
                self.base_url_edit.clear()

    def _use_maya_selection(self) -> None:
        sel = self._backend.get_selection()
        if not sel:
            self.log_label.setText(t("No Root controller selected in Maya."))
            return
        self.root_edit.setText(sel[0])
        self._run_extraction()

    def _run_extraction(self) -> bool:
        root_name = self.root_edit.text().strip()
        try:
            self._extraction = extract_visible_controllers(root_name or None, backend=self._backend)
        except Exception as exc:
            self.extract_status.setText(t("Extraction failed: {error}", error=exc))
            self.log_label.setText(t("Error: {error}", error=exc))
            return False

        self.root_edit.setText(
            f"{self._extraction.namespace}:{self._extraction.root_controller}"
            if self._extraction.namespace
            else self._extraction.root_controller
        )
        self.extract_status.setText(
            t("Extracted {count} visible curves ({hidden} hidden excluded).",
              count=len(self._extraction.visible_controllers), hidden=self._extraction.hidden_count)
        )
        if len(self._extraction.visible_controllers) <= 2:
            # Only the root (or almost nothing) is visible: the AI cannot assign the other slots.
            self.log_label.setText(t(
                "Only {count} visible controller(s) found. Select the rig's top Root (or the group that "
                "holds all controllers) and make sure the controllers are not hidden, then extract again.",
                count=len(self._extraction.visible_controllers)))
            return True
        self.log_label.setText(t("Visible curves ready. Choose API Agent, Local CLI Agent, or Chatbot Mode."))
        return True

    def _ensure_extracted(self) -> bool:
        if self._extraction is not None:
            return True
        return self._run_extraction()

    def _set_busy(self, busy: bool, message: str = "") -> None:
        for btn in (self.run_api_btn, self.run_cli_btn, self.apply_chatbot_btn, self.extract_btn):
            btn.setEnabled(not busy)
        if message:
            self.log_label.setText(message)

    def _start_worker(self, presets: List[PresetDefinition]) -> None:
        worker = self._worker
        assert worker is not None
        worker.finished_ok.connect(lambda text: self._handle_ai_raw_output(text, presets))
        worker.failed.connect(self._handle_ai_error)
        _ACTIVE_WORKERS.add(worker)
        worker.finished.connect(lambda: _ACTIVE_WORKERS.discard(worker))
        worker.start()

    def show_tab(self, index: int) -> None:
        self.tabs.setCurrentIndex(max(0, min(2, index)))

    def done(self, result: int) -> None:
        # Closed while the AI is still working: its late answer must not reach the picker
        if self._worker is not None:
            self._worker.finished_ok.disconnect()
            self._worker.failed.disconnect()
            self._worker = None
        super().done(result)

    def _save_ai_settings_from_ui(self) -> None:
        self._session_store.save_settings(
            {
                "api_provider": str(self.provider_combo.currentData()),
                "api_key": self.api_key_edit.text().strip(),
                "api_model": self.model_edit.text().strip(),
                "api_base_url": self.base_url_edit.text().strip(),
                "cli_agent": str(self.cli_combo.currentData()),
                "cli_custom_command": self.cli_custom_edit.text().strip(),
            }
        )

    def _run_api_agent(self) -> None:
        if not self._ensure_extracted():
            return
        presets = self._selected_target_presets()
        if not presets:
            self.log_label.setText(t("Selected preset has no template slots."))
            return

        self._save_ai_settings_from_ui()
        config = APIConfig(
            provider=str(self.provider_combo.currentData()),
            api_key=self.api_key_edit.text().strip(),
            model=self.model_edit.text().strip(),
            base_url=self.base_url_edit.text().strip(),
        )
        assert self._extraction is not None
        user_prompt = build_user_prompt(self._extraction, presets, self.prompt_edit.toPlainText())

        self._set_busy(True, t("Calling {provider} ({model})...", provider=config.provider, model=config.model))
        self._worker = _AIWorkerThread(lambda: call_llm_api(config, SYSTEM_PROMPT, user_prompt))
        self._start_worker(presets)

    def _run_cli_agent(self) -> None:
        if not self._ensure_extracted():
            return
        presets = self._selected_target_presets()
        if not presets:
            self.log_label.setText(t("Selected preset has no template slots."))
            return

        self._save_ai_settings_from_ui()
        agent_id = str(self.cli_combo.currentData())
        custom_cmd = self.cli_custom_edit.text().strip()
        timeout = int(self._settings.get("cli_timeout_sec", 120))
        assert self._extraction is not None
        full_prompt = build_chatbot_prompt(self._extraction, presets, self.prompt_edit.toPlainText())

        self._set_busy(True, t("Running local agent '{agent}'... please wait.", agent=agent_id))
        self._worker = _AIWorkerThread(
            lambda: run_cli_agent(agent_id, full_prompt, custom_command=custom_cmd, timeout_sec=timeout)
        )
        self._start_worker(presets)

    def _generate_and_copy_chatbot_prompt(self) -> None:
        if not self._ensure_extracted():
            return
        presets = self._selected_target_presets()
        if not presets:
            self.log_label.setText(t("Selected preset has no template slots."))
            return
        assert self._extraction is not None
        prompt_text = build_chatbot_prompt(self._extraction, presets, self.prompt_edit.toPlainText())
        self.generated_prompt_view.setPlainText(prompt_text)
        clipboard = QtWidgets.QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(prompt_text)
        self.log_label.setText(
            t("Copied Chatbot prompt ({count} visible controls) to clipboard! "
              "Paste it into ChatGPT / Gemini / Claude, then paste the returned code below.",
              count=len(self._extraction.visible_controllers))
        )

    def _apply_chatbot_code(self) -> None:
        if not self._ensure_extracted():
            return
        presets = self._selected_target_presets()
        raw = self.chatbot_response_edit.toPlainText().strip()
        if not raw:
            self.log_label.setText(t("Please paste the JSON/code returned by the chatbot first."))
            return
        self._handle_ai_raw_output(raw, presets)

    def _handle_ai_raw_output(self, raw_text: str, presets: List[PresetDefinition]) -> None:
        self._set_busy(False)
        try:
            target_ids = [p.preset_id for p in presets]
            parsed = parse_ai_assignments(raw_text, target_ids)
        except Exception as exc:
            self.log_label.setText(t("Failed to parse AI output: {error}", error=exc))
            return

        self.parsed_assignments = parsed
        self.extraction_result = self._extraction
        self.accept()

    def _handle_ai_error(self, message: str) -> None:
        self._set_busy(False, t("AI Error: {error}", error=message))


class SavePresetDialog(QtWidgets.QDialog):
    """Save the current picker canvas layout as a reusable preset in the Preset menu."""

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Save Current Layout as Reusable Preset"))
        self.setMinimumWidth(380)

        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()

        self.name_edit = QtWidgets.QLineEdit()
        self.name_edit.setPlaceholderText(t("e.g., Quadruped IK, Facial Core, Custom Biped"))
        form.addRow(t("Preset Name:"), self.name_edit)

        self.id_edit = QtWidgets.QLineEdit()
        self.id_edit.setPlaceholderText(t("e.g., quadruped_ik (auto-filled if empty)"))
        form.addRow(t("Preset ID:"), self.id_edit)

        self.desc_edit = QtWidgets.QLineEdit()
        self.desc_edit.setPlaceholderText(t("Short description for AI prompt guidance"))
        form.addRow(t("Description:"), self.desc_edit)

        layout.addLayout(form)

        buttons = QtWidgets.QDialogButtonBox(
            qt_enum(QtWidgets.QDialogButtonBox, "StandardButton", "Save")
            | qt_enum(QtWidgets.QDialogButtonBox, "StandardButton", "Cancel")
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _validate_and_accept(self) -> None:
        if not self.name_edit.text().strip():
            QtWidgets.QMessageBox.warning(self, __title__, t("Please enter a Preset Name."))
            return
        self.accept()

    def values(self) -> Dict[str, str]:
        name = self.name_edit.text().strip()
        pid = self.id_edit.text().strip() or name.lower().replace(" ", "_")
        return {
            "name": name,
            "preset_id": pid,
            "description": self.desc_edit.text().strip(),
        }


class SettingsDialog(QtWidgets.QDialog):
    """Preferences dialog for session auto-restore and AI defaults."""

    def __init__(self, session_store: SessionStore, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("BONE2CTRL Picker — Settings"))
        self.setMinimumWidth(440)
        self._store = session_store
        cfg = session_store.load_settings()

        layout = QtWidgets.QVBoxLayout(self)

        self.auto_reopen_chk = QtWidgets.QCheckBox(
            t("Automatically reopen the last saved .argus file on launch")
        )
        self.auto_reopen_chk.setChecked(bool(cfg.get("auto_reopen_last_file", True)))
        layout.addWidget(self.auto_reopen_chk)

        self.sync_sel_chk = QtWidgets.QCheckBox(t("Sync picker highlight with Maya viewport selection"))
        self.sync_sel_chk.setChecked(bool(cfg.get("sync_maya_selection", True)))
        layout.addWidget(self.sync_sel_chk)

        self.guides_chk = QtWidgets.QCheckBox(t("Show unassigned preset guide slots on canvas"))
        self.guides_chk.setChecked(bool(cfg.get("show_template_guides", True)))
        layout.addWidget(self.guides_chk)

        form = QtWidgets.QFormLayout()
        self.timeout_spin = QtWidgets.QSpinBox()
        self.timeout_spin.setRange(15, 600)
        self.timeout_spin.setSuffix(t(" sec"))
        self.timeout_spin.setValue(int(cfg.get("cli_timeout_sec", 120)))
        form.addRow(t("Local Agent Timeout:"), self.timeout_spin)
        layout.addLayout(form)

        buttons = QtWidgets.QDialogButtonBox(
            qt_enum(QtWidgets.QDialogButtonBox, "StandardButton", "Save")
            | qt_enum(QtWidgets.QDialogButtonBox, "StandardButton", "Cancel")
        )
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _save(self) -> None:
        self._store.save_settings(
            {
                "auto_reopen_last_file": self.auto_reopen_chk.isChecked(),
                "sync_maya_selection": self.sync_sel_chk.isChecked(),
                "show_template_guides": self.guides_chk.isChecked(),
                "cli_timeout_sec": int(self.timeout_spin.value()),
            }
        )
        self.accept()


class AboutDialog(QtWidgets.QDialog):
    """About Arugs & Shortcut Reference dialog."""

    def __init__(self, is_mock: bool, parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("About {title}", title=__title__))
        self.setMinimumWidth(460)

        layout = QtWidgets.QVBoxLayout(self)

        title = QtWidgets.QLabel(f"<h2>{__title__} v{__version__}</h2>")
        layout.addWidget(title)

        runtime = t("Standalone Preview Mode (Mock Maya)") if is_mock else maya_runtime_label()
        desc = QtWidgets.QLabel(t_html("ABOUT_HTML", runtime=runtime))
        desc.setWordWrap(True)
        layout.addWidget(desc)

        ok_btn = QtWidgets.QPushButton(t("Close"))
        ok_btn.clicked.connect(self.accept)
        row = QtWidgets.QHBoxLayout()
        row.addStretch()
        row.addWidget(ok_btn)
        layout.addLayout(row)
