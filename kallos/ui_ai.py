# -*- coding: utf-8 -*-
"""AI page: let an AI rig the character from the file to the finished rig, and watch it work."""

import os
import re
import threading
import time

from maya import cmds

from . import character, settings
from .autorig import job, keys, programs, services
from .i18n import T, language
from .qt_compat import QtCore, QtGui, QtWidgets, is_valid, qt_enum
from .ui_style import NoWheelComboBox

BACKENDS = tuple(programs.ALL) + tuple(services.ALL)
LANGUAGES = {"ko": "Korean", "ja": "Japanese", "zh": "Simplified Chinese", "en": "English"}
PREFERRED = ("anthropic/claude-opus-5.6", "anthropic/claude-sonnet-5.6", "openai/gpt-6")  # first choice on OpenRouter
EFFORT = {"none": "Off", "minimal": "Minimal", "low": "Low", "medium": "Medium", "high": "High",
          "xhigh": "Very high", "max": "Maximum", "ultra": "Ultra"}

STAGE_TITLES = {
    "import": "Import the character", "textures": "Check the textures", "names": "Translate bone names",
    "rig": "Build the rig", "face": "Build the face controls", "organize": "Organize",
    "check": "Final check and repairs",
}
TOOL_TITLES = {
    "scene_status": "Looking at the scene", "find_models": "Looking for model files",
    "inspect_model": "Reading the model file", "import_model": "Importing the character",
    "check_textures": "Checking the textures", "find_images": "Looking for image files",
    "fix_textures": "Repairing the textures", "list_bones": "Reading the bone names",
    "translate_bones": "Translating the bone names", "clean_duplicate_bones": "Removing duplicate bones",
    "detect_rig": "Finding the body parts", "build_rig": "Building the rig", "remove_rig": "Removing the rig",
    "list_morphs": "Reading the face morphs", "build_face": "Building the face board",
    "organize": "Sorting controls into groups and layers", "check_rig": "Checking the finished rig",
    "repair": "Repairing", "undo_last": "Undoing the last step", "finish": "Final check", "update_plan": "Plan",
}
PROBLEMS = {
    "no_rig": "There is no rig", "controls_not_at_zero": "Some controls are not at zero",
    "rest_pose_changed": "The rig changes the rest pose", "limb_broken": "Parts of an arm or leg rig are missing",
    "ik_does_not_follow": "A hand or foot does not follow its IK control",
    "fk_does_not_turn": "FK controls do not move an arm or leg",
    "bones_stay_behind": "Some bones do not follow the Main control",
    "mesh_moves_twice": "A mesh would move twice", "limb_missing": "An arm or leg has no controls",
    "not_detected": "A body part was not found", "loose_controls": "Some controls lie outside the groups",
    "no_layers": "There are no display layers", "cycle": "Some nodes depend on themselves (cycle)",
    "textures": "Some textures are missing", "no_face_board": "The face morphs have no controls",
}
REPAIRS = {"zero_controls": "Controls back to zero", "mesh_follow": "Meshes that move twice",
           "ik_space": "IK hands and feet follow the root", "empty_groups": "Empty groups"}
MARK = {"pending": "☐", "in_progress": "◐", "completed": "☑", "skipped": "–", "stopped": "☒"}
COLOR = {"text": "#e6e6e6", "dim": "#9a9a9a", "run": "#e3c472", "done": "#7fbf7f", "failed": "#f08c8c",
         "note": "#8fb9e0"}


_ACCOUNT = re.compile(r"log.?in|sign.?in|auth|credential|api.?key|token.*(expired|invalid)|\b40[13]\b|exit code", re.I)


def outcome(event):
    """One line for the user about what a tool did."""
    name, d = event["name"], job.brief(event)
    if event["state"] == "failed":
        return (event.get("text") or "").strip().replace("\n", " ")[:200]
    n = lambda k: d[k] if isinstance(d.get(k), int) else len(d.get(k) or ())
    if name == "find_models" or name == "find_images":
        return T("{} files").format(n("files"))
    if name == "inspect_model":
        info = d.get("info") or {}
        return T("{} bones · {} morphs · {} textures").format(
            info.get("bones", "–"), info.get("morphs", "–"), d.get("textures", 0))
    if name == "import_model":
        return T("{} bones · {} meshes").format(n("bones"), n("meshes"))
    if name == "check_textures":
        return T("{} textures · {} problems").format(n("texture_nodes"), n("problem_count"))
    if name == "fix_textures":
        return T("{} repaired · {} left").format(n("fixed"), n("still_wrong"))
    if name == "list_bones":
        return T("{} bones · {} in the dictionary · {} words to translate").format(
            n("bones"), n("dictionary_renames"), n("words_to_translate"))
    if name == "translate_bones":
        return T("{} bones renamed").format(n("renamed"))
    if name == "clean_duplicate_bones":
        return T("{} bones removed").format(n("deleted_bones"))
    if name == "detect_rig":
        return "  ·  ".join(str(r).split(":")[0] for r in d.get("found") or ()) or T("Nothing found")
    if name == "build_rig":
        return "  ·  ".join(map(str, d.get("built") or ()))
    if name == "list_morphs":
        return T("{} morphs").format(n("count"))
    if name == "build_face":
        return T("{} sliders · {} morphs").format(n("sliders"), n("morphs"))
    if name == "organize":
        return T("{} layers").format(n("layers"))
    if name == "check_rig" or name == "finish":
        rows = d.get("problems") if name == "check_rig" else d.get("still_wrong")
        return " · ".join(problem_texts(rows)) or T("No problems")
    return ""


def problem_texts(rows):
    out = []  # [[text, names]]
    for p in rows or ():
        text = T(PROBLEMS.get(p.get("problem"), "Something else"))
        same = next((row for row in out if row[0] == text), None)
        if same is None:
            same = [text, []]
            out.append(same)
        same[1].extend(n for n in p.get("names") or () if n not in same[1])
    return [text + (" ({}{})".format(", ".join(names[:8]), " …" if len(names) > 8 else "") if names else "")
            for text, names in out]


class Log(QtWidgets.QTextEdit):
    """What the AI says and does, line by line. Texts are inserted as plain text, never as HTML."""

    def __init__(self, parent=None):
        super(Log, self).__init__(parent)
        self.setReadOnly(True)
        self.setMinimumHeight(280)
        # Keep the newest line in view, unless the user scrolled up to read.
        self._at_end, bar = True, self.verticalScrollBar()
        bar.rangeChanged.connect(self._grew)
        bar.valueChanged.connect(self._scrolled)
        self.reset()

    def _grew(self, _low, high):
        if self._at_end:
            self.verticalScrollBar().setValue(high)

    def _scrolled(self, value):
        self._at_end = value >= self.verticalScrollBar().maximum() - 4

    def reset(self):
        self.clear()
        self.begin()

    def begin(self):
        """A new run: its tool calls are counted from one again."""
        self._blocks, self._open, self._words = {}, None, ""

    def _write(self, cursor, text, color, bold=False, italic=False):
        f = QtGui.QTextCharFormat()
        f.setForeground(QtGui.QColor(COLOR[color]))
        f.setFontWeight(qt_enum(QtGui.QFont, "Weight", "Bold" if bold else "Normal"))
        f.setFontItalic(italic)
        cursor.insertText(text, f)

    def _new_line(self):
        """A cursor on a new last line; it stays on that line when others are added."""
        cursor = QtGui.QTextCursor(self.document())
        cursor.movePosition(qt_enum(QtGui.QTextCursor, "MoveOperation", "End"))
        if not self.document().isEmpty():
            cursor.insertBlock()
        return cursor

    def _refill(self, cursor, parts):
        cursor.movePosition(qt_enum(QtGui.QTextCursor, "MoveOperation", "StartOfBlock"))
        cursor.movePosition(qt_enum(QtGui.QTextCursor, "MoveOperation", "EndOfBlock"),
                            qt_enum(QtGui.QTextCursor, "MoveMode", "KeepAnchor"))
        cursor.removeSelectedText()
        for part in parts:
            self._write(cursor, *part)

    def line(self, *parts):
        self._open, cursor = None, self._new_line()
        for part in parts:
            self._write(cursor, *part)

    def stream(self, text, kind="text"):
        """Text that arrives in pieces."""
        if self._open is None or self._open[0] != kind:
            self._open, self._words = (kind, self._new_line()), ""
        words = (self._words + text).lstrip()
        for old, new in (("\r", ""), ("**", ""), ("`", "")):
            words = words.replace(old, new)
        self._words = words
        # One block: a line break inside of it is only a line break.
        self._refill(self._open[1], [(words.rstrip().replace("\n", "\u2028"),
                                      "dim" if kind == "think" else "text", False, kind == "think")])

    def end(self):
        self._open = None

    def tool(self, event):
        ident, state = event["id"], event["state"]
        title = [("●  ", {"running": "run", "failed": "failed"}.get(state, "done")),
                 (T(TOOL_TITLES.get(event["name"], event["name"])), "text", True)]
        detail = self._detail(event)
        if detail:
            title.append(("   " + detail, "dim"))
        if state != "running":
            title.append(("   {:.1f}s".format(event.get("seconds", 0)), "dim"))

        self._open = None
        if ident not in self._blocks:
            self._blocks[ident] = self._new_line()
        cursor = self._blocks[ident]
        self._refill(cursor, title)
        text = outcome(event) if state != "running" else ""
        if text:
            below = QtGui.QTextCursor(cursor)
            below.movePosition(qt_enum(QtGui.QTextCursor, "MoveOperation", "EndOfBlock"))
            below.insertBlock()
            self._write(below, "     └  " + text, "failed" if state == "failed" else "dim")
            cursor.setPosition(below.block().previous().position())

    @staticmethod
    def _detail(event):
        args = event.get("args") or {}
        if not isinstance(args, dict):
            return ""
        if args.get("path"):
            first, more = str(args["path"]).split("|")[0], str(args["path"]).count("|")
            return job.file_name(first) + (" +{}".format(more) if more else "")
        if event["name"] == "translate_bones":
            words = [w for w in args.get("words") or () if isinstance(w, dict)]
            shown = ", ".join("{} → {}".format(w.get("word"), w.get("english")) for w in words[:3])
            return shown + (" … ({})".format(len(words)) if len(words) > 3 else "")
        if args.get("kind"):
            return T(REPAIRS.get(args["kind"], str(args["kind"])))
        return str(args.get("words") or "")[:80] if isinstance(args.get("words"), str) else ""


class _Finder(QtCore.QObject):
    """Looks for the programs and asks for their models without holding Maya up."""

    programs = QtCore.Signal(object)
    models = QtCore.Signal(int, str, object, str)

    def look(self):
        def work():
            found = {}
            for p in programs.ALL:
                try:
                    found[p.key] = bool(p.find())
                except OSError:
                    found[p.key] = False
            self._send(self.programs, found)
        threading.Thread(target=work, daemon=True).start()

    def ask(self, number, backend, key="", url=""):
        def work():
            try:
                rows = backend.models(key, url) if isinstance(backend, services.Service) else backend.models()
                self._send(self.models, number, backend.key, rows, "")
            except Exception as exc:
                self._send(self.models, number, backend.key, [], str(exc) or type(exc).__name__)
        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def _send(sig, *args):
        try:
            sig.emit(*args)
        except RuntimeError:
            pass  # the window was closed in the meantime


class AiPanel(QtWidgets.QGroupBox):
    busy = QtCore.Signal(bool)  # a run started or ended

    def __init__(self, box, parent=None):
        super(AiPanel, self).__init__(T("Let an AI do everything"), parent)
        self.box = box  # the toolbox window
        self.memory = dict(settings.get("ai") or {})
        self.job, self._installed, self._models, self._summary, self._began = None, None, {}, "", 0
        self._doing, self._percent = "", None
        self._asked, self._asks = {}, 0  # {provider: number of the question that is under way}
        self.finder = _Finder(self)
        self.finder.programs.connect(self._found)
        self.finder.models.connect(self._got_models)
        self._clock = QtCore.QTimer(self)
        self._clock.setInterval(500)
        self._clock.timeout.connect(self._tick)
        self._build()
        self._load_choice()

    # -- layout --------------------------------------------------------------------------------------
    def _build(self):
        b, lay = self.box, QtWidgets.QVBoxLayout(self)
        lay.setSpacing(6)
        lay.addWidget(b._note(T(
            "Choose a character file and press Start. The AI imports it, checks the textures, translates the bone names, "
            "builds the rig and the face, organizes everything, then tests the result and repairs what it finds.")))
        self.provider = NoWheelComboBox()
        for p in BACKENDS:
            self.provider.addItem(p.title, p.key)
        self.model = NoWheelComboBox()
        self.model.setEditable(True)
        self.model.setInsertPolicy(qt_enum(QtWidgets.QComboBox, "InsertPolicy", "NoInsert"))
        self.model.setMinimumContentsLength(14)
        self.model.setSizeAdjustPolicy(qt_enum(
            QtWidgets.QComboBox, "SizeAdjustPolicy", "AdjustToMinimumContentsLengthWithIcon"))
        self.model.setToolTip(T("Type a part of the name to search. A name that is not in the list works as well."))
        search = self.model.completer()
        search.setFilterMode(qt_enum(QtCore.Qt, "MatchFlag", "MatchContains"))
        search.setCompletionMode(qt_enum(QtWidgets.QCompleter, "CompletionMode", "PopupCompletion"))
        self.effort = NoWheelComboBox()
        self.effort.setToolTip(T("How long the AI thinks before it acts. Higher is slower and uses more of your limit."))
        self.refresh = QtWidgets.QPushButton("↻")
        self.refresh.setFixedWidth(34)
        self.refresh.setToolTip(T("Look again for installed programs and their models"))
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(3)
        for i, (name, w, stretch) in enumerate((("AI", self.provider, 3), (T("Model"), self.model, 4),
                                                (T("Reasoning effort"), self.effort, 2), ("", self.refresh, 0))):
            grid.addWidget(QtWidgets.QLabel(name), 0, i)
            grid.addWidget(w, 1, i)
            grid.setColumnStretch(i, stretch)
        lay.addLayout(grid)
        self.state = b._note("")
        self.state.setOpenExternalLinks(True)
        lay.addWidget(self.state)

        self.url = QtWidgets.QLineEdit()
        self.url.setPlaceholderText(services.Custom.url)
        self.url_row = self._line(T("Address"), self.url)
        lay.addWidget(self.url_row)
        self.key = QtWidgets.QLineEdit()
        self.key.setEchoMode(qt_enum(QtWidgets.QLineEdit, "EchoMode", "Password"))
        self.key_save = b._btn(T("Save key"), self._save_key)
        self.key_drop = b._btn(T("Delete key"), self._drop_key)
        self.key_row = self._line(T("API key"), self.key, self.key_save, self.key_drop)
        lay.addWidget(self.key_row)

        self.file = QtWidgets.QLineEdit()
        self.file.setClearButtonEnabled(True)
        self.file.setPlaceholderText(T("Empty: the character that is already in the scene"))
        self.browse = b._btn(T("Browse…"), self._browse)
        lay.addWidget(self._line(T("Character"), self.file, self.browse))
        self.wish = QtWidgets.QPlainTextEdit()
        self.wish.setFixedHeight(46)
        self.wish.setPlaceholderText(T("Anything special? (optional)  For example: start the arms in IK, let the skirt "
                                       "follow the legs"))
        lay.addWidget(self.wish)
        self.picker = b._check(T("Make the picker too"), bool(self.memory.get("picker", False)), T(
            "When the rig is finished, the built-in AI of the picker makes the buttons for body, hands and feet. This part "
            "runs on this computer and costs nothing."))
        lay.addWidget(self.picker)
        self.start_btn = b._btn(T("Start"), self._start, primary=True)
        self.stop_btn = b._btn(T("Stop"), self.stop, danger=True)
        self.stop_btn.setMinimumHeight(self.start_btn.minimumHeight())
        lay.addLayout(b._row(self.start_btn, self.stop_btn, stretches=(3, 1)))
        lay.addWidget(b._note(T(
            "Names of bones, morphs, textures and files are sent to the AI service you choose. The model itself stays on "
            "this computer. The rig uses the options of the Quick Menu page.")))

        self.view = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(self.view)
        v.setContentsMargins(0, 4, 0, 0)
        v.setSpacing(6)
        self.plan_box = QtWidgets.QFrame()
        self.plan_box.setObjectName("StepCard")
        self.plan_lay = QtWidgets.QVBoxLayout(self.plan_box)
        self.plan_lay.setContentsMargins(10, 8, 10, 8)
        self.plan_lay.setSpacing(3)
        v.addWidget(self.plan_box)
        self.now = QtWidgets.QLabel("")
        self.now.setTextFormat(qt_enum(QtCore.Qt, "TextFormat", "PlainText"))
        self.now.setSizePolicy(qt_enum(QtWidgets.QSizePolicy, "Policy", "Ignored"),
                               qt_enum(QtWidgets.QSizePolicy, "Policy", "Preferred"))
        self.bar = QtWidgets.QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(6)
        v.addWidget(self.now)
        v.addWidget(self.bar)
        self.log = Log()
        v.addWidget(self.log)
        self.picker_btn = b._btn(T("Open the picker"), lambda: b.go("picker"))
        self.picker_btn.hide()
        v.addWidget(self.picker_btn)
        self.thoughts = b._check(T("Show what the AI is thinking"), bool(self.memory.get("thoughts", False)))
        v.addWidget(self.thoughts)
        self.more = QtWidgets.QLineEdit()
        self.more.setPlaceholderText(T("Ask for more, for example: make the controls bigger"))
        self.more_btn = b._btn(T("Continue"), self._continue)
        self.more_row = self._line("", self.more, self.more_btn)
        v.addWidget(self.more_row)
        lay.addWidget(self.view)
        self.view.hide()
        self.more_row.hide()
        self._show_running(False)

        self.provider.currentIndexChanged.connect(lambda *_a: self._provider_changed())
        self.model.currentIndexChanged.connect(lambda *_a: self._model_changed())
        self.model.lineEdit().editingFinished.connect(self._model_changed)
        self.effort.currentIndexChanged.connect(lambda *_a: self._remember())
        self.url.editingFinished.connect(self._url_changed)
        self.refresh.clicked.connect(lambda *_a: self.look())
        self.thoughts.toggled.connect(lambda *_a: self._remember())
        self.picker.toggled.connect(lambda *_a: self._remember())
        self.more.returnPressed.connect(self.more_btn.click)

    @staticmethod
    def _line(label, field, *buttons):
        w = QtWidgets.QWidget()
        h = QtWidgets.QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        if label:
            name = QtWidgets.QLabel(label)
            name.setMinimumWidth(72)
            h.addWidget(name)
        h.addWidget(field, 1)
        for b in buttons:
            b.setMinimumHeight(0)
            b.setSizePolicy(qt_enum(QtWidgets.QSizePolicy, "Policy", "Minimum"),
                            qt_enum(QtWidgets.QSizePolicy, "Policy", "Preferred"))
            h.addWidget(b)
        return w

    # -- choosing an AI -------------------------------------------------------------------------------
    @property
    def backend(self):
        return BACKENDS[max(0, self.provider.currentIndex())]

    def _is_service(self):
        return isinstance(self.backend, services.Service)

    def _load_choice(self):
        self.url.setText(self.memory.get("url", ""))
        self.provider.blockSignals(True)
        self.provider.setCurrentIndex(max(0, self.provider.findData(self.memory.get("provider", ""))))
        self.provider.blockSignals(False)
        self._provider_changed(remember=False)

    def showEvent(self, event):
        super(AiPanel, self).showEvent(event)
        if self._installed is None:
            self._installed = {}
            self.look()

    def look(self):
        self._forget_models()
        self.finder.look()
        self._provider_changed(remember=False)

    def _found(self, installed):
        self._installed = installed
        for i, p in enumerate(BACKENDS):
            if p.key in installed:
                self.provider.setItemText(i, p.title + ("" if installed[p.key] else "  ({})".format(T("not installed"))))
        if not self.memory.get("provider"):  # first time: take one that is there
            here = next((i for i, p in enumerate(BACKENDS) if installed.get(p.key)), None)
            if here is not None:
                self.provider.setCurrentIndex(here)
        self._show_state()
        self._ask_models()

    def _provider_changed(self, remember=True):
        p = self.backend
        self.url_row.setVisible(p.key == "custom")
        self.key_row.setVisible(self._is_service())
        self.key.clear()
        self._fill_models()
        self._show_state()
        self._ask_models()
        if remember:
            self._remember()

    def _forget_models(self):
        self._models.pop(self.backend.key, None)
        self._asked.pop(self.backend.key, None)

    def _ask_models(self):
        p = self.backend
        if p.key in self._models or p.key in self._asked or not self.isVisible():
            return
        if not self._is_service() and not (self._installed or {}).get(p.key):
            return
        self._asks += 1
        self._asked[p.key] = self._asks
        self.finder.ask(self._asks, p, keys.load(p.key) if self._is_service() else "", self.url.text().strip())
        self._show_state()

    def _got_models(self, number, key, rows, error):
        if self._asked.get(key) != number:
            return  # the address or the key changed since
        del self._asked[key]
        self._models[key] = rows
        if key == self.backend.key:
            self._fill_models()
            self._show_state(error)

    def _fill_models(self):
        p, box = self.backend, self.model
        rows = self._models.get(p.key, ())
        wanted = (self.memory.get("models") or {}).get(p.key, "")
        box.blockSignals(True)
        box.clear()
        if not self._is_service():
            box.addItem(T("Default of the program"), "")
        for m in rows:
            box.addItem(m.label if m.label == m.id else "{}  ·  {}".format(m.label, m.id), m.id)
        at = box.findData(wanted) if wanted else -1
        if at < 0 and not wanted:
            at = next((i for i in (box.findData(m) for m in PREFERRED) if i >= 0), 0) if rows or not self._is_service() \
                else -1
        box.setCurrentIndex(at)
        if at < 0:
            box.setEditText(wanted)
        box.blockSignals(False)
        self._fill_efforts()

    def model_id(self):
        text = self.model.currentText().strip()
        at = self.model.findText(text)
        return str(self.model.itemData(at) or "") if at >= 0 else text

    def _model_row(self):
        ident = self.model_id()
        return next((m for m in self._models.get(self.backend.key, ()) if m.id == ident), None)

    def _fill_efforts(self):
        row, box = self._model_row(), self.effort
        if row is not None:
            levels = row.efforts
        elif isinstance(self.backend, (programs.Claude, services.Anthropic)):
            levels = programs.EFFORTS[2:7]
        else:  # an unknown model: the usual three, and the connection leaves them out when they are refused
            levels = programs.EFFORTS[2:5]
        wanted = (self.memory.get("efforts") or {}).get(self.backend.key, "")
        box.blockSignals(True)
        box.clear()
        usual = row.default if row is not None else ""
        box.addItem(T("Default") + (" ({})".format(T(EFFORT.get(usual, usual))) if usual else ""), "")
        for e in levels:
            box.addItem("{} ({})".format(T(EFFORT[e]), e) if e in EFFORT else e, e)
        box.setCurrentIndex(max(0, box.findData(wanted)))
        box.setEnabled(bool(levels) and self.job is None)
        box.blockSignals(False)

    def _model_changed(self):
        self._fill_efforts()
        self._remember()

    def _url_changed(self):
        self._forget_models()
        self._remember()
        self._ask_models()

    def _remember(self):
        m = self.memory
        m["provider"], m["url"], m["thoughts"] = self.backend.key, self.url.text().strip(), self.thoughts.isChecked()
        m["picker"] = self.picker.isChecked()
        m["models"] = dict(m.get("models") or {}, **{self.backend.key: self.model_id()})
        m["efforts"] = dict(m.get("efforts") or {}, **{self.backend.key: self.effort.currentData() or ""})
        settings.set_value("ai", dict(m))

    def _show_state(self, error=""):
        p = self.backend
        link = '<a style="color:#8fb9e0" href="{0}">{0}</a>'.format(p.site) if p.site else ""
        if self._is_service():
            where = keys.where(p.key)
            self.key.setPlaceholderText({
                "saved": T("Saved. Type a new key to replace it."),
                "environment": T("Taken from the environment variable {}").format(keys.ENV[p.key]),
            }.get(where, T("Paste your key here") if p.needs_key else T("Only if the address needs one")))
            self.key_drop.setEnabled(where == "saved")
            text = "" if where or not p.needs_key else T("Needs an API key. Get one here: {}").format(link)
            if where == "saved" and not keys.can_store():
                text = T("The key is kept until Maya closes.")
        elif self._installed is None or p.key not in self._installed:
            text = T("Looking for the program…")
        elif self._installed[p.key]:
            text = T("Installed. It uses the account you are signed in with in that program.")
        else:
            text = T("Not installed on this computer. Install it here, sign in once, then press ↻: {}").format(link)
        if p.key in self._asked:
            text += ("  " if text else "") + T("Reading the model list…")
        elif error:
            text += ("  " if text else "") + T("The model list could not be read: {}").format(
                error[:160].replace("<", "&lt;"))
        self.state.setText(text)
        self.state.setVisible(bool(text))

    def _save_key(self):
        text = self.key.text().strip()
        if not text:
            raise RuntimeError(T("Paste the key into the field first."))
        keys.save(self.backend.key, text)
        self.key.clear()
        self._forget_models()
        self._show_state()
        self._ask_models()
        self.box._toast(T("Key saved. It is encrypted for your Windows account.") if keys.can_store()
                        else T("The key is kept until Maya closes."))

    def _drop_key(self):
        keys.save(self.backend.key, "")
        self._show_state()
        self.box._toast(T("Key deleted."))

    def _browse(self):
        from .mmd_studio import formats
        start = os.path.dirname(self.file.text().split("|")[0]) or self.memory.get("folder", "")
        paths, _filter = QtWidgets.QFileDialog.getOpenFileNames(self, T("Choose the character"), start, formats.FILE_FILTER)
        if paths:
            self.file.setText("|".join(paths) if all(p.lower().endswith(".uemodel") for p in paths) else paths[0])
            self.memory["folder"] = os.path.dirname(paths[0])
            self._remember()

    # -- running --------------------------------------------------------------------------------------
    def _check_choice(self):
        p = self.backend
        if self._is_service():
            if self.key.text().strip():
                self._save_key()
            if p.needs_key and not keys.load(p.key):
                raise RuntimeError(T("{} needs an API key. Paste it into the field and press Save key.").format(p.title))
            if not self.model_id():
                raise RuntimeError(T("Choose a model first."))
        elif not p.find():
            raise RuntimeError(T("{} is not installed on this computer.").format(p.title))

    def _start(self):
        self._check_choice()
        path = self.file.text().strip().strip('"')
        options = self.box._ai_options()
        options.update(file="", paths=[], character="")
        if path:
            missing = [f for f in path.split("|") if not os.path.isfile(f)]
            if missing and not os.path.isdir(path):
                raise RuntimeError(T("There is no such file: {}").format(missing[0]))
            options["paths"] = [path]
            options["file"] = "" if os.path.isdir(path) else path
        else:
            people = [p for p in character.find() if p]
            if not people:
                raise RuntimeError(T("There is no character in the scene. Choose a character file first."))
            mine = character.choose(people=people)  # asks for one when it is not clear
            if not self._agree(mine, options):
                return
            options["character"] = cmds.ls(character.top_of(mine), uuid=True)[0]
            options["paths"] = self._model_files(mine)
        self._summary = ""
        self.log.reset()
        self._run(options, self.wish.toPlainText().strip(), "")

    def _agree(self, mine, options):
        """A character with a rig or an animation: ask before anything is changed."""
        cancel = T("Cancel")
        if character.rigs_of(mine):
            keep, again = T("Keep the rig, only check and repair"), T("Remove it and build a new one")
            got = cmds.confirmDialog(
                title=T("This character already has a rig"), icon="question",
                message=T("What should the AI do with the rig of {}?").format(character.label(mine)),
                button=[keep, again, cancel], defaultButton=keep, cancelButton=cancel, dismissString=cancel)
            if got == cancel:
                return False
            options["may_replace_rig"] = got == again
            options["only_check"] = got == keep
            if got == again:
                options["note"] = "Remove the rig that is there now with remove_rig and build a new one."
        elif not self.box._qr_keys_ok({"animated": len(character.animated(mine))}):
            return False
        return True

    @staticmethod
    def _model_files(joints):
        """Where the character came from, to look for missing textures there."""
        import json
        from .mmd_studio import maya_textures
        out = []
        for node in maya_textures.owned_nodes():
            try:
                path = json.loads(cmds.getAttr(node + ".mmdModernModel") or '""')
            except (ValueError, TypeError, RuntimeError):
                continue
            if path and path not in out and os.path.isdir(os.path.dirname(path.split("|")[0])):
                out.append(path)
        return out

    def _continue(self):
        text = self.more.text().strip()
        if not text:
            raise RuntimeError(T("Write what the AI should do next."))
        self._check_choice()
        options = dict(self._options, file="", may_replace_rig=True, only_check=False, note="")
        options.update({k: v for k, v in self.box._ai_options().items()})
        options["character"] = self.job_character or options.get("character", "")
        self.more.clear()
        self.log.line(("❯  " + text, "note", True))
        self._run(options, text, self._summary or "(no report)")

    def _run(self, options, request, earlier):
        p = self.backend
        self._options = options
        request = "\n".join(t for t in (options.get("note"), request) if t)
        service = self._is_service()
        self.job = job.Job(
            options, p, self.model_id(), self.effort.currentData() or "", keys.load(p.key) if service else "",
            self.url.text().strip() if p.key == "custom" else "", request, earlier,
            LANGUAGES.get(language(), "English"), {k: T(v) for k, v in STAGE_TITLES.items()}, self)
        self.job.event.connect(self._event)
        self.job.plan.connect(self._show_plan)
        self.job.over.connect(self._over)
        self._began, self._doing, self._percent = time.time(), T("Starting {}…").format(p.title), None
        self.log.begin()
        self.view.show()
        self.more_row.hide()
        self.picker_btn.hide()
        self._show_running(True)
        self.busy.emit(True)
        self._clock.start()
        self._tick()
        try:
            self.job.start()
        except Exception:
            self.job.running = False
            self._ended()
            raise

    def stop(self):
        if self.job is not None:
            self.job.stop()

    def close_down(self):
        """The window closes: end the run and everything it started."""
        self._clock.stop()
        if self.job is not None:
            self.job.stop()

    def _show_running(self, on):
        for w in (self.provider, self.model, self.effort, self.refresh, self.url_row, self.key_row, self.file, self.browse,
                  self.wish, self.picker, self.start_btn):
            w.setEnabled(not on)
        self.stop_btn.setEnabled(on)
        self.now.setVisible(on)
        self.bar.setVisible(on)

    def _event(self, e):
        kind = e["kind"]
        if self.sender() is not None and self.sender() is not self.job:
            return
        if kind == "tool":
            self.log.tool(e)
            self._percent = None
            self._doing = T(TOOL_TITLES.get(e["name"], e["name"])) if e["state"] == "running" else T("Thinking…")
        elif kind == "progress":
            self._percent = e["percent"]
        elif kind in ("more", "text"):
            self.log.stream(e["text"])
            self._doing = T("Writing…")
        elif kind == "think":
            self._doing = T("Thinking…")
            if self.thoughts.isChecked() and e["text"].strip():
                self.log.stream(e["text"], "think")
        elif kind == "end":
            self.log.end()
        elif kind == "note":
            self.log.line((T("The AI stopped halfway. It is asked to go on.") if e["text"] == "continue"
                           else T("Waiting: {}").format(e["text"][:160]), "note"))
        self._tick()

    def _show_plan(self, steps):
        while self.plan_lay.count():
            w = self.plan_lay.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        self.plan_box.setVisible(bool(steps))
        for s in steps:
            lbl = QtWidgets.QLabel("{}  {}".format(MARK[s["status"]], s["title"]))
            lbl.setTextFormat(qt_enum(QtCore.Qt, "TextFormat", "PlainText"))
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: {}; {}".format(
                {"completed": COLOR["done"], "in_progress": COLOR["run"], "stopped": COLOR["failed"],
                 "skipped": COLOR["dim"]}.get(s["status"], COLOR["text"]),
                "font-weight: bold;" if s["status"] == "in_progress" else ""))
            self.plan_lay.addWidget(lbl)

    def _tick(self):
        if self.job is None or not is_valid(self):
            return
        gone = int(time.time() - self._began)
        self.now.setText("{}   {}:{:02d}".format(self._doing, gone // 60, gone % 60))
        if self._percent is None:
            self.bar.setRange(0, 0)
        else:
            self.bar.setRange(0, 100)
            self.bar.setValue(int(min(100, max(0, self._percent))))

    def _over(self, r):
        self._ended()
        gone = int(time.time() - self._began)
        took = "{}:{:02d}".format(gone // 60, gone % 60)
        check = r.get("check") or {}
        left = problem_texts(check.get("problems"))
        if r["finished"]:
            self._summary = r["summary"]
            self.log.line(("✔  " + T("Done in {}").format(took), "done", True))
            self.log.stream(r["summary"])
            self.log.end()
            if left:
                self.log.line((T("Still open: {}").format(" · ".join(left)), "run"))
            elif check.get("passed"):
                self.log.line((T("Final check: {} tests, no problems").format(len(check["passed"])), "done"))
            if self.picker.isChecked():
                self._make_picker()
            self.box._toast(T("The AI is done.") if not left else T("The AI is done. Some points are still open."))
        elif r["stopped"]:
            self._summary = r["summary"] or "The user stopped the run."
            self.log.line(("■  " + T("Stopped. What was done so far stays; Ctrl+Z takes it back step by step."), "run", True))
            self.box._toast(T("The AI was stopped."))
        else:
            self._summary = r["summary"]
            unfinished = r["error"] == "unfinished"
            self.log.line(("✘  " + (T("The AI ended before the job was finished. Another model or a higher effort may do "
                                      "better.") if unfinished else T("The AI could not go on: {}").format(r["error"][:600])),
                           "failed", True))
            if not unfinished and not self._is_service() and _ACCOUNT.search(r["error"]):
                self.log.line((T("If it is about signing in, open {} once in a terminal and sign in there.").format(
                    self.backend.title), "dim"))
            self.box._toast(T("The AI could not finish the job."))
        self.more_row.show()

    def _make_picker(self):
        """The rig is done: its buttons as well. Whatever goes wrong here leaves the rig alone."""
        self.log.line((T("Making the picker…"), "run"))
        QtWidgets.QApplication.processEvents(qt_enum(QtCore.QEventLoop, "ProcessEventsFlag", "ExcludeUserInputEvents"))
        try:
            got = self.box.make_picker(self.job_character)
        except Exception as exc:
            got = {"buttons": 0, "message": str(exc)}
        if got.get("kept"):
            self.log.line((T("Your unsaved picker was kept here: {}").format(got["kept"]), "note"))
        if not got["buttons"]:
            self.log.line(("✘  " + T("The picker could not be made: {}").format(got["message"]), "failed"))
            return
        self.log.line(("✔  " + T("Picker: {}").format(got["message"]), "done"))
        self.picker_btn.show()

    def _ended(self):
        self._clock.stop()
        self.job_character = self.job.box.uuid if self.job is not None else ""
        if self.job is not None:
            self._options["absent"] = self.job.box.absent
        self.job = None
        self._show_running(False)
        self._fill_efforts()
        self.busy.emit(False)
