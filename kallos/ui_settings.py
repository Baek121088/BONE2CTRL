# -*- coding: utf-8 -*-
"""Settings window: language, help text, rig-build safety options and naming rules."""

from .qt_compat import QtCore, QtWidgets, is_valid, qt_enum

from . import settings, ui_scale
from .ui_style import THEMES, normalize_theme
from .i18n import LANGUAGES, T, language, set_language


class SettingsDialog(QtWidgets.QDialog):
    def __init__(self, version, parent=None):
        super().__init__(parent)
        self.setWindowTitle(T("Settings"))
        self.setMinimumWidth(460)
        self.needs_rebuild = False
        s = settings.load()

        root = QtWidgets.QVBoxLayout(self)
        tabs = QtWidgets.QTabWidget()
        root.addWidget(tabs, 1)

        # --- General ---------------------------------------------------------------
        gen = QtWidgets.QWidget()
        gl = QtWidgets.QFormLayout(gen)
        gl.setFieldGrowthPolicy(qt_enum(QtWidgets.QFormLayout, "FieldGrowthPolicy", "AllNonFixedFieldsGrow"))
        self.lang_cb = QtWidgets.QComboBox()
        for code, label in LANGUAGES:
            self.lang_cb.addItem(label, code)
        self.lang_cb.setCurrentIndex(max(self.lang_cb.findData(language()), 0))
        gl.addRow(T("Language"), self.lang_cb)
        self.theme_cb = QtWidgets.QComboBox()
        for code, label in THEMES:
            self.theme_cb.addItem(T(label), code)
        self.theme_cb.setCurrentIndex(max(self.theme_cb.findData(normalize_theme(s.get("theme"))), 0))
        self.theme_cb.setToolTip(T("Window colors. 3ds Max: dark panels, rollout title bars and blue highlights."))
        self.theme_cb.currentIndexChanged.connect(self._preview_theme)
        gl.addRow(T("Color theme"), self.theme_cb)
        # The size belongs to a screen: a small one far from Windows' own scale needs another one than the monitor at home.
        self.screen_ = ui_scale.screen_of(self)
        self.scale_cb = QtWidgets.QComboBox()
        self.scale_cb.addItem(T("Automatic ({} %)").format(int(round(ui_scale.automatic(self.screen_) * 100))), 0)
        chosen = (settings.get("ui_scale") or {}).get(ui_scale.key(self.screen_), 0)
        for percent in sorted(set(ui_scale.STEPS) | ({chosen} if chosen else set())):
            self.scale_cb.addItem("{} %".format(percent), percent)
        self.scale_cb.setCurrentIndex(max(self.scale_cb.findData(chosen), 0))
        self.scale_cb.setToolTip(T("Size of text and buttons on this screen. Each screen keeps its own. Ctrl and + or - does the same, "
                                   "Ctrl+0 goes back to automatic."))
        gl.addRow(T("Interface size"), self.scale_cb)
        self.help_chk = QtWidgets.QCheckBox(T("Show help text on every page"))
        self.help_chk.setChecked(bool(s["show_help"]))
        self.adv_chk = QtWidgets.QCheckBox(T("Open 'Advanced' sections by default"))
        self.adv_chk.setChecked(bool(s["expand_advanced"]))
        self.page_chk = QtWidgets.QCheckBox(T("Reopen the last page I used"))
        self.page_chk.setChecked(bool(s["remember_page"]))
        for w in (self.help_chk, self.adv_chk, self.page_chk):
            gl.addRow(w)
        self.light_sp = {}
        for key, title, tip in (
            ("light_shade", T("Character light: side in shadow"), T("Brightness where no light arrives. 1 = color of the texture.")),
            ("light_strength", T("Character light: side in light"), T("What the light adds on the bright side.")),
        ):
            sp = QtWidgets.QDoubleSpinBox()
            sp.setRange(0.0, 2.0)
            sp.setSingleStep(0.05)
            sp.setValue(float(s[key]))
            sp.setToolTip(tip)
            self.light_sp[key] = sp
            gl.addRow(title, sp)
        tabs.addTab(gen, T("General"))

        # --- Rig building --------------------------------------------------------------
        rig = QtWidgets.QWidget()
        rl = QtWidgets.QVBoxLayout(rig)
        self.reuse_chk = QtWidgets.QCheckBox(T("Reuse existing FK controls"))
        self.reuse_chk.setChecked(bool(s["reuse_existing_fk"]))
        self.adopt_chk = QtWidgets.QCheckBox(T("If they cannot be reused, take over their shape and color"))
        self.adopt_chk.setChecked(bool(s["adopt_existing_fk"]))
        self.disc_chk = QtWidgets.QCheckBox(T("Disconnect old drivers (MMD D-bones, expressions)"))
        self.disc_chk.setChecked(bool(s["disconnect_existing"]))
        for w, tip in (
            (self.reuse_chk, T("Controls made on the FK Controls page become the FK side of the new rig. No duplicates.")),
            (self.adopt_chk, T("Old controls are replaced by new ones that keep their look.")),
            (self.disc_chk, T("Prevents old constraints or expressions from fighting the new rig. Recommended.")),
        ):
            rl.addWidget(w)
            lbl = QtWidgets.QLabel(tip)
            lbl.setObjectName("Subtle")
            lbl.setWordWrap(True)
            lbl.setContentsMargins(22, 0, 0, 6)
            rl.addWidget(lbl)
        rl.addStretch(1)
        tabs.addTab(rig, T("Rig building"))

        # --- Naming ----------------------------------------------------------------------
        nam = QtWidgets.QWidget()
        nl = QtWidgets.QFormLayout(nam)
        nl.setFieldGrowthPolicy(qt_enum(QtWidgets.QFormLayout, "FieldGrowthPolicy", "AllNonFixedFieldsGrow"))
        self.left_ed = QtWidgets.QLineEdit(s["left_tokens"])
        self.right_ed = QtWidgets.QLineEdit(s["right_tokens"])
        self.master_ed = QtWidgets.QLineEdit(s["org_master"])
        self.ctrls_ed = QtWidgets.QLineEdit(s["org_controls"])
        self.cons_ed = QtWidgets.QLineEdit(s["org_constraints"])
        note = QtWidgets.QLabel(T("Left / right name parts, separated by commas. Used to color FK controls by side."))
        note.setObjectName("Subtle")
        note.setWordWrap(True)
        nl.addRow(note)
        nl.addRow(T("Left side"), self.left_ed)
        nl.addRow(T("Right side"), self.right_ed)
        note2 = QtWidgets.QLabel(T("Group names used by the Organize page."))
        note2.setObjectName("Subtle")
        nl.addRow(note2)
        nl.addRow(T("Master group"), self.master_ed)
        nl.addRow(T("Controls group"), self.ctrls_ed)
        nl.addRow(T("Constraints group"), self.cons_ed)
        tabs.addTab(nam, T("Naming"))

        # --- About -------------------------------------------------------------------------
        ab = QtWidgets.QWidget()
        al = QtWidgets.QVBoxLayout(ab)
        title = QtWidgets.QLabel("BONE2CTRL  {}".format(version))
        title.setObjectName("Title")
        al.addWidget(title)
        info = QtWidgets.QLabel(T("Settings are saved in Maya's preferences and kept after restarting Maya."))
        info.setObjectName("Subtle")
        info.setWordWrap(True)
        al.addWidget(info)
        terms = QtWidgets.QLabel(T("Free for commercial use. Ask for permission before redistributing BONE2CTRL itself, changed or not. What you make with it is yours."))
        terms.setWordWrap(True)
        terms.setToolTip("LICENSE.txt")
        al.addWidget(terms)
        self.update_chk = QtWidgets.QCheckBox(T("Look for a new version on GitHub when the window opens"))
        self.update_chk.setChecked(bool(s["updates"]))
        al.addWidget(self.update_chk)
        row = QtWidgets.QHBoxLayout()
        check = QtWidgets.QPushButton(T("Look now"))
        answer = QtWidgets.QLabel()
        answer.setObjectName("Subtle")
        notice = getattr(parent, "update_notice", None)
        check.setEnabled(notice is not None)

        def tell(text):
            if is_valid(answer):
                answer.setText(text)

        def look(_=False):
            answer.setText("…")
            notice.look(True, tell)

        check.clicked.connect(look)
        row.addWidget(check)
        row.addWidget(answer, 1)
        al.addLayout(row)
        reset = QtWidgets.QPushButton(T("Reset all settings"))
        reset.setObjectName("Danger")
        reset.clicked.connect(self._reset)
        al.addWidget(reset)
        al.addStretch(1)
        tabs.addTab(ab, T("About"))

        ok_btn = qt_enum(QtWidgets.QDialogButtonBox, "StandardButton", "Ok")
        cancel_btn = qt_enum(QtWidgets.QDialogButtonBox, "StandardButton", "Cancel")
        btns = QtWidgets.QDialogButtonBox(ok_btn | cancel_btn)
        btns.button(ok_btn).setText(T("Save"))
        btns.button(cancel_btn).setText(T("Cancel"))
        btns.accepted.connect(self._save)
        btns.rejected.connect(self.reject)
        root.addWidget(btns)
        ui_scale.dialog(self)

    def _preview_theme(self, *_):
        par = self.parent()
        if par is not None and hasattr(par, "apply_theme"):
            par.apply_theme(self.theme_cb.currentData())

    def reject(self):
        par = self.parent()
        if par is not None and hasattr(par, "apply_theme"):
            par.apply_theme(settings.get("theme"))
        super().reject()

    def _reset(self):
        settings.reset()
        set_language(language())
        self.needs_rebuild = True
        self.accept()

    def _save(self):
        old = settings.load()
        new_lang = self.lang_cb.currentData()
        values = {
            "theme": self.theme_cb.currentData(),
            "show_help": self.help_chk.isChecked(),
            "expand_advanced": self.adv_chk.isChecked(),
            "remember_page": self.page_chk.isChecked(),
            "updates": self.update_chk.isChecked(),
            "reuse_existing_fk": self.reuse_chk.isChecked(),
            "adopt_existing_fk": self.adopt_chk.isChecked(),
            "disconnect_existing": self.disc_chk.isChecked(),
            "left_tokens": self.left_ed.text().strip() or settings.DEFAULTS["left_tokens"],
            "right_tokens": self.right_ed.text().strip() or settings.DEFAULTS["right_tokens"],
            "org_master": self.master_ed.text().strip() or settings.DEFAULTS["org_master"],
            "org_controls": self.ctrls_ed.text().strip() or settings.DEFAULTS["org_controls"],
            "org_constraints": self.cons_ed.text().strip() or settings.DEFAULTS["org_constraints"],
        }
        values.update({key: round(sp.value(), 3) for key, sp in self.light_sp.items()})
        self.needs_rebuild = (
            new_lang != language()
            or values["show_help"] != old["show_help"]
            or values["expand_advanced"] != old["expand_advanced"]
        )
        settings.save(values)
        ui_scale.choose(self.screen_, self.scale_cb.currentData())
        if new_lang != language():
            set_language(new_lang)
        self.accept()
