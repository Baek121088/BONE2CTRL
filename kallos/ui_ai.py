# -*- coding: utf-8 -*-
"""AI page: let an AI rig the character from the file to the finished rig, and watch it work."""

import os
import re
import threading
import time

from maya import cmds

from . import character, settings, ui_icons, ui_scale
from .autorig import features, job, keys, programs, services, local, local_plan, local_talk
from .i18n import T, language
from .qt_compat import QtCore, QtGui, QtWidgets, enum_int, is_valid, qt_enum
from .ui_choice import NOTE, SECTION, TITLE, ChoiceButton
from .ui_icons import Fold, IconButton, Mark
from .ui_scale import px
from .ui_style import NoWheelComboBox

BACKENDS = (local.LOCAL,) + tuple(programs.ALL) + tuple(services.ALL)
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
    "local_overlap": "overlap",
    "picked_labels": "Reading the bone names", "picked_translate": "Translating the bone names",
    "switch_limbs": "IK / FK", "color_controls": "Color · Controls",
    "diagnose_parts": "Finding hair and clothes", "add_part_fk": "FK controls on hair and clothes",
    "list_features": "Looking up a feature", "run_feature": "Feature",
    "selected_fk": "FK · Selected", "resize_controls": "Resize · Controls",
    "scene_status": "Looking at the scene", "find_models": "Looking for model files",
    "inspect_model": "Reading the model file", "import_model": "Importing the character",
    "check_textures": "Checking the textures", "find_images": "Looking for image files",
    "fix_textures": "Repairing the textures", "list_bones": "Reading the bone names",
    "translate_bones": "Translating the bone names", "clean_duplicate_bones": "Removing duplicate bones",
    "detect_rig": "Finding the body parts", "build_rig": "Building the rig", "remove_rig": "Removing the rig",
    "list_morphs": "Reading the face morphs", "build_face": "Building the face board",
    "organize": "Sorting controls into groups and layers", "check_rig": "Checking the finished rig",
    "repair": "Repairing", "undo_last": "Undoing the last step", "undo_request": "Undoing the last step", "finish": "Final check", "update_plan": "Plan",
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
COLOR = {"text": "#e6e6e6", "dim": "#9a9a9a", "run": "#e3c472", "done": "#7fbf7f", "failed": "#f08c8c",
         "note": "#8fb9e0"}


_ACCOUNT = re.compile(r"log.?in|sign.?in|auth|credential|api.?key|token.*(expired|invalid)|\b40[13]\b|exit code", re.I)


def outcome(event):
    """One line for the user about what a tool did."""
    name, d = event["name"], job.brief(event)
    if event["state"] == "failed":
        return (event.get("text") or "").strip().replace("\n", " ")[:200]
    n = lambda k: d[k] if isinstance(d.get(k), int) else len(d.get(k) or ())
    if name == "diagnose_parts":
        return "  ·  ".join("{} {}".format(T(k), v["bones"]) for k, v in (d.get("parts") or {}).items()) or T("Nothing found")
    if name == "add_part_fk":
        return T("{} controls").format(n("created")) + "".join(
            "  ·  {} {}".format(T(k), v) for k, v in (d.get("by_part") or {}).items())
    if name == "run_feature":
        return ", ".join(map(str, d["failed"]))[:200] if d.get("failed") else ""
    if name in ("selected_fk","resize_controls"):
        return str(d.get("created", d.get("resized", 0)))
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
    if name in ("translate_bones","picked_translate"):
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
        return T("{} sliders · {} morphs").format(n("controls"), n("morphs"))
    if name == "organize":
        return T("{} layers").format(n("layers"))
    if name == "check_rig" or name == "finish":
        rows = d.get("problems") if name == "check_rig" else d.get("still_wrong")
        return " · ".join(problem_texts(rows)) or T("No problems")
    return ""


def tool_title(event):
    if event["name"] == "run_feature":
        row = features.BY_NAME.get((event.get("args") or {}).get("name"))
        if row:
            return row["ko"] if language() == "ko" else row["en"]
    return T(TOOL_TITLES.get(event["name"], event["name"]))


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


ICON = "icon:"  # a drawn mark instead of text (ui_icons.py)
BUBBLE = enum_int(qt_enum(QtGui.QTextFormat, "Property", "UserProperty")) + 7  # marks the blocks the user wrote: 1 text, 2 a file
SHOWN_FILES = 3  # more than these are only counted


class FileCard(QtWidgets.QFrame):
    """An attached file in the input field: a sheet, its name, its kind and a cross."""

    def __init__(self, path, remove):
        super(FileCard, self).__init__()
        self.setObjectName("FileCard")
        self.setToolTip(path)
        name = os.path.basename(path.rstrip("/\\"))
        self.name, self.kind = os.path.splitext(name)[0] or name, os.path.splitext(name)[1].lstrip(".").upper()
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 5, 0)
        lay.addStretch(1)
        self.cross = IconButton("cross", remove, "첨부 해제" if language() == "ko" else "Remove attachment", 10)
        self.cross.setObjectName("Small")
        self.cross.setFixedSize(20, 20)
        lay.addWidget(self.cross)
        self.setSizePolicy(qt_enum(QtWidgets.QSizePolicy, "Policy", "Maximum"), qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"))

    def sizeHint(self):
        words = max(self.fontMetrics().horizontalAdvance(t) for t in (self.name, self.kind))
        return QtCore.QSize(min(px(210), words + px(38) + px(34)), px(44))

    def minimumSizeHint(self):
        return QtCore.QSize(px(90), px(44))

    def paintEvent(self, event):
        super(FileCard, self).paintEvent(event)
        p, m = QtGui.QPainter(self), self.fontMetrics()
        ui_icons.draw(p, "file", px(20), self.height() / 2.0, px(20), COLOR["note"] if self.isEnabled() else "#7a7a7a")
        area = QtCore.QRect(px(38), 0, self.width() - px(38) - px(28), self.height())
        middle, right = self.height() // 2, qt_enum(QtCore.Qt, "TextElideMode", "ElideRight")
        p.setFont(self.font())
        p.setPen(QtGui.QColor("#f0f0f0" if self.isEnabled() else "#8a8a8a"))
        p.drawText(area.left(), middle - m.descent() - px(1), m.elidedText(self.name, right, area.width()))
        p.setPen(QtGui.QColor(COLOR["dim"]))
        p.drawText(area.left(), middle + m.ascent() + px(1), m.elidedText(self.kind, right, area.width()))
        p.end()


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

    def _icon(self, cursor, kind, color):
        """A drawn mark in the line of text."""
        size = int(self.fontMetrics().height() * .8)
        f = QtGui.QTextImageFormat()
        f.setName("mark:{}:{}:{}".format(kind, color, size))
        f.setWidth(size)
        f.setHeight(size)
        f.setVerticalAlignment(qt_enum(QtGui.QTextCharFormat, "VerticalAlignment", "AlignMiddle"))
        self.document().addResource(enum_int(qt_enum(QtGui.QTextDocument, "ResourceType", "ImageResource")), QtCore.QUrl(f.name()),
                                    ui_icons.image(kind, COLOR[color], size, self.devicePixelRatioF()))
        cursor.insertImage(f)

    def _write(self, cursor, text, color, bold=False, italic=False):
        if text.startswith(ICON):
            return self._icon(cursor, text[len(ICON):], color)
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
        fmt=QtGui.QTextBlockFormat()
        fmt.setTopMargin(px(6))
        cursor.setBlockFormat(fmt)
        return cursor

    def speaker(self, name):
        self.end()
        cursor=self._new_line()
        fmt=cursor.blockFormat()
        fmt.setTopMargin(px(18))
        cursor.setBlockFormat(fmt)
        self._write(cursor,name,"note",True)

    def _bubble_format(self, text, kind=1):
        """Margins of a message of the user: at the right edge, as wide as its longest line and never wider than 80 %."""
        room=self.viewport().width()-2*self.document().documentMargin()
        metrics=QtGui.QFontMetricsF(self.font())
        longest=max(metrics.horizontalAdvance(line.replace("\ufffc","")) for line in text.split("\u2028"))+4
        if kind==2:
            longest+=self.fontMetrics().height()
        fmt=QtGui.QTextBlockFormat()
        fmt.setProperty(BUBBLE,kind)
        fmt.setTopMargin(px(24))
        fmt.setBottomMargin(px(2) if kind==2 else px(14))
        fmt.setRightMargin(px(14))
        fmt.setLeftMargin(max(room*.2,room-px(14)-longest))
        return fmt

    def _bubbles(self):
        block=self.document().begin()
        while block.isValid():
            if block.blockFormat().property(BUBBLE):
                yield block
            block=block.next()

    def rescaled(self, times):
        """Margins and marks of what is there already."""
        self.document().setDocumentMargin(px(10))
        block = self.document().begin()
        while times != 1 and block.isValid():
            fmt = block.blockFormat()
            fmt.setTopMargin(fmt.topMargin() * times)
            cursor = QtGui.QTextCursor(block)
            cursor.setBlockFormat(fmt)
            it, marks = block.begin(), []
            while not it.atEnd():
                piece = it.fragment()
                if piece.isValid() and piece.charFormat().isImageFormat():
                    marks.append((piece.position(), piece.charFormat().toImageFormat().name()))
                it += 1
            for at, name in marks:
                cursor.setPosition(at)
                cursor.setPosition(at + 1, qt_enum(QtGui.QTextCursor, "MoveMode", "KeepAnchor"))
                cursor.removeSelectedText()
                self._icon(cursor, *name.split(":")[1:3])
            block = block.next()
        self._reflow()

    def resizeEvent(self, event):
        super(Log,self).resizeEvent(event)
        self._reflow()

    def _reflow(self):
        for block in list(self._bubbles()):
            fmt=self._bubble_format(block.text(),int(block.blockFormat().property(BUBBLE)))
            if abs(fmt.leftMargin()-block.blockFormat().leftMargin())>1:
                QtGui.QTextCursor(block).setBlockFormat(fmt)

    def paintEvent(self, event):
        """What the user wrote stands on a background of its own, as in other AI chats."""
        p=QtGui.QPainter(self.viewport())
        p.setRenderHint(qt_enum(QtGui.QPainter,"RenderHint","Antialiasing"))
        down=self.verticalScrollBar().value()
        for block in self._bubbles():
            lay=block.layout()
            if not lay.lineCount():
                continue
            box=QtCore.QRectF()
            for i in range(lay.lineCount()):
                line=lay.lineAt(i)
                box=box.united(line.naturalTextRect())
                box.setRight(max(box.right(),line.x()+line.width()))  # every bubble ends at the same edge
            box.translate(lay.position())
            box.translate(0,-down)
            sheet=int(block.blockFormat().property(BUBBLE))==2
            p.setPen(QtGui.QColor("#666666") if sheet else qt_enum(QtCore.Qt,"PenStyle","NoPen"))
            p.setBrush(QtGui.QColor("#3b3b3b" if sheet else "#5a6673"))
            p.drawRoundedRect(box.adjusted(-px(13),-px(8),px(13),px(8)),px(9),px(9))
        p.end()
        super(Log,self).paintEvent(event)

    def files(self,names):
        """The files that go with a message: each in a frame of its own above it."""
        rest=len(names)-SHOWN_FILES
        for name in names[:SHOWN_FILES]+(["+ {}".format(rest)] if rest>0 else []):
            cursor=self._new_line()
            cursor.setBlockFormat(self._bubble_format("  "+name,2))
            self._icon(cursor,"file","note")
            self._write(cursor,"  "+name,"text")

    def message(self,text):
        cursor=self._new_line()
        cursor.setBlockFormat(self._bubble_format(text.replace("\n","\u2028")))
        self._write(cursor,text.replace("\n","\u2028"),"text")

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
        title = [(ICON + {"running": "in_progress", "failed": "failed"}.get(state, "completed"),
                  {"running": "run", "failed": "failed"}.get(state, "done")), ("  ", "text"),
                 (tool_title(event), "text", True)]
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
            self._write(below, "        " + text, "failed" if state == "failed" else "dim")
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


class AiPanel(QtWidgets.QWidget):
    busy = QtCore.Signal(bool)  # a run started or ended

    def __init__(self, box, parent=None):
        super(AiPanel, self).__init__(parent)
        self.box = box  # the toolbox window
        self.memory = dict(settings.get("ai") or {})
        self.job, self._installed, self._models, self._summary, self._began = None, None, {}, "", 0
        self._doing, self._percent = "", None
        self._steps, self._factor = [], 1.0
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
        b, ko = self.box, language()=="ko"
        W = QtWidgets
        self.setObjectName("AiChat")
        self.setFocusPolicy(qt_enum(QtCore.Qt,"FocusPolicy","ClickFocus"))  # a click beside the input field leaves it
        self.setStyleSheet("""
        QWidget#AiChat {background:transparent;}
        QFrame#ChatInput {background:#343434;border:1px solid #636363;border-radius:9px;}
        QFrame#ChatInput[active="true"] {border:1px solid #74abe1;}
        QFrame#ChatPlan,QFrame#ChatOptions {background:#3c3c3c;border:1px solid #575757;border-radius:9px;}
        QPlainTextEdit#Ask,QTextEdit#Conversation {background:transparent; border:none; padding:2px; color:#f0f0f0;}
        QPlainTextEdit#Ask {font-size:14px;}
        QTextEdit#Conversation {font-size:14px;}
        QPushButton#Send {background:#4a7fb0;color:#ffffff;border:0;border-radius:5px;padding:0;}
        QPushButton#Send:hover {background:#5b95ca;}
        QPushButton#Send:pressed {background:#3d6c97;}
        QPushButton#Send:disabled {background:#4a4a4a;}
        QPushButton#Halt {background:#5a5a5a;color:#f3f3f3;border:0;border-radius:5px;padding:0;}
        QPushButton#Halt:hover {background:#a5524b;}
        QPushButton#Small {background:transparent;color:#dddddd;border:0;padding:2px 6px;border-radius:5px;}
        QPushButton#Small:hover,QPushButton#Small:checked {background:#545454;color:white;}
        QPushButton#Hint {text-align:left;border:1px solid #616161;background:#484848;color:#e6e6e6;border-radius:8px;padding:8px 12px;}
        QPushButton#Hint:hover {border:1px solid #78ade0;background:#505962;}
        QPushButton#Attach {border:none;background:transparent;color:#cfcfcf;border-radius:5px;padding:0;}
        QPushButton#Attach:hover {background:#4d4d4d;color:#ffffff;}
        QFrame#FileCard {background:#424242;border:1px solid #616161;border-radius:8px;}
        QLabel#More {color:#c8c8c8;}
        QComboBox#ChatChoice {border:0;background:transparent;color:#ededed;padding:3px 20px 3px 5px;border-radius:4px;}
        QComboBox#ChatChoice::drop-down {background:transparent;border:0;}
        QComboBox#ChatChoice:hover {background:#505050;}
        QLabel#ChatPrompt {font-size:21px;font-weight:bold;color:#ededed;}
        QLabel#ChatSub {font-size:13px;color:#c8c8c8;}
        """)
        lay=W.QVBoxLayout(self)
        lay.setContentsMargins(14,9,14,7)
        lay.setSpacing(8)
        def small(text,slot,tip=""):
            item=b._btn(text,slot,tip=tip)
            item.setObjectName("Small")
            item.setSizePolicy(qt_enum(W.QSizePolicy,"Policy","Minimum"),qt_enum(W.QSizePolicy,"Policy","Fixed"))
            return item
        def row(parent=None):
            h=W.QHBoxLayout(parent)
            h.setContentsMargins(0,0,0,0)
            h.setSpacing(6)
            return h
        self._has_chat=False
        self._chat_provider=None
        self._past=[]  # what the local AI did in this conversation, see autorig/local_talk.py
        head=row()
        title=W.QLabel("AI 어시스턴트" if ko else T("AI Assistance"))
        title.setObjectName("PageTitle")
        head.addWidget(title,1)
        self.fresh=small("새 대화" if ko else "New chat",self._new_chat)
        head.addWidget(self.fresh)
        lay.addLayout(head)
        self.state=b._note("")
        self.state.setOpenExternalLinks(True)
        lay.addWidget(self.state)
        self.greeting=W.QWidget()
        welcome=W.QVBoxLayout(self.greeting)
        welcome.setContentsMargins(6,0,6,0)
        welcome.setSpacing(11)
        welcome.addStretch(3)
        center=qt_enum(QtCore.Qt,"AlignmentFlag","AlignCenter")
        self.badge=W.QLabel()
        welcome.addWidget(self.badge,0,center)
        prompt=W.QLabel("어떤 작업을 도와드릴까요?" if ko else "What would you like to rig?")
        prompt.setObjectName("ChatPrompt")
        welcome.addWidget(prompt,0,center)
        self.intro=W.QLabel("캐릭터를 첨부하거나 씬에서 선택하세요." if ko else "Attach a character or select one in the scene.")
        self.intro.setObjectName("ChatSub")
        self.intro.setAlignment(center)
        self.intro.setWordWrap(True)
        welcome.addWidget(self.intro)
        welcome.addSpacing(9)
        self.examples=W.QWidget()
        self.examples.setMaximumWidth(490)
        sample=W.QGridLayout(self.examples)
        sample.setContentsMargins(0,0,0,0)
        sample.setSpacing(8)
        pairs=([("머리카락 · 옷에 컨트롤러","머리카락, 옷에 컨트롤러를 추가해 줘"),("선택한 본에 FK 추가","선택한 본에만 FK 컨트롤러 추가해 줘"),
                ("전체 리깅","팔은 IK, 다리는 FK로 전체 세팅"),("머리카락 오버랩","머리카락 오버랩 강도 40 루프")] if ko else
               [("Hair and clothes","Add controllers to the hair and clothes"),("Add selected FK","Add FK to selected joints only"),
                ("Full rig","Full setup with arms IK, legs FK"),("Hair overlap","Hair overlap strength 40 loop")])
        for i,(label,q) in enumerate(pairs):
            btn=W.QPushButton(label)
            btn.setObjectName("Hint")
            btn.setMinimumHeight(42)
            btn.setToolTip(q)
            btn.clicked.connect(lambda _on=False,t=q:self._example(t))
            sample.addWidget(btn,i//2,i%2)
        sample.setColumnStretch(0,1)
        sample.setColumnStretch(1,1)
        wrap=row()
        wrap.addStretch(1)
        wrap.addWidget(self.examples,12)
        wrap.addStretch(1)
        welcome.addLayout(wrap)
        welcome.addStretch(4)
        self.log=Log()
        self.log.setObjectName("Conversation")
        self.log.setMinimumHeight(98)
        self.log.hide()
        lay.addWidget(self.greeting,1)
        lay.addWidget(self.log,1)
        self.plan_box=W.QFrame()
        self.plan_box.setObjectName("ChatPlan")
        plans=W.QVBoxLayout(self.plan_box)
        plans.setContentsMargins(9,5,9,7)
        plans.setSpacing(2)
        self.plan_toggle=Fold(self._toggle_plan)
        self.plan_toggle.setObjectName("Small")
        self.plan_toggle.setStyleSheet("font-weight:bold;")
        self.plan_toggle.setChecked(True)
        plans.addWidget(self.plan_toggle)
        self.plan_scroll=W.QScrollArea()
        self.plan_scroll.setWidgetResizable(True)
        self.plan_scroll.setFrameShape(qt_enum(W.QFrame,"Shape","NoFrame"))
        self.plan_scroll.setStyleSheet("QScrollArea,QWidget#TaskList {background:transparent;}")
        plan_list=W.QWidget()
        plan_list.setObjectName("TaskList")
        self.plan_lay=W.QVBoxLayout(plan_list)
        self.plan_lay.setContentsMargins(7,3,7,3)
        self.plan_lay.setSpacing(4)
        self.plan_scroll.setWidget(plan_list)
        plans.addWidget(self.plan_scroll)
        lay.addWidget(self.plan_box)
        self._plan_text=""
        self.plan_box.hide()
        self.now=W.QLabel("")
        self.now.setTextFormat(qt_enum(QtCore.Qt,"TextFormat","PlainText"))
        self.now.setSizePolicy(qt_enum(W.QSizePolicy,"Policy","Ignored"),qt_enum(W.QSizePolicy,"Policy","Preferred"))
        self.bar=W.QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(3)
        lay.addWidget(self.now)
        lay.addWidget(self.bar)
        self.picker_btn=small(T("Open the picker"),lambda:b.go("picker"))
        self.picker_btn.hide()
        lay.addWidget(self.picker_btn)
        self.provider=NoWheelComboBox()
        for provider in BACKENDS:
            self.provider.addItem(provider.title,provider.key)
            at=self.provider.count()-1
            for first,heading in ((local.LOCAL,T("On this computer")),(programs.ALL[0],T("Your subscription")),
                                  (services.ALL[0],T("With an API key"))):
                if provider is first:
                    self.provider.setItemData(at,heading,SECTION)
        self.model=NoWheelComboBox()
        self.model.setEditable(True)
        self.model.setInsertPolicy(qt_enum(W.QComboBox,"InsertPolicy","NoInsert"))
        self.model.setToolTip(T("Type a part of the name to search. A name that is not in the list works as well."))
        search=self.model.completer()
        search.setFilterMode(qt_enum(QtCore.Qt,"MatchFlag","MatchContains"))
        search.setCompletionMode(qt_enum(W.QCompleter,"CompletionMode","PopupCompletion"))
        for menu in (self.model,self.provider):
            menu.setMinimumContentsLength(6)
            menu.setSizeAdjustPolicy(qt_enum(W.QComboBox,"SizeAdjustPolicy","AdjustToMinimumContentsLengthWithIcon"))
            menu.setObjectName("ChatChoice")
        self.provider_btn,self.model_btn=ChoiceButton(self.provider,parent=self),ChoiceButton(self.model,True,self)
        self.model_btn.typed.connect(self._model_changed)
        self.effort=NoWheelComboBox()
        self.effort.setToolTip(T("How long the AI thinks before it acts. Higher is slower and uses more of your limit."))
        self.effort_btn=ChoiceButton(self.effort,parent=self,wide=190,quiet=True)
        self.refresh=IconButton("refresh",lambda:b._act(self.look),T("Look again for installed programs and their models"),14)
        self.refresh.setObjectName("Small")
        self.refresh.setFixedSize(28,24)
        self.settings_btn=small("모델 설정" if ko else "Options",self._toggle_settings)
        self.settings_btn.setCheckable(True)
        self.options_card=W.QFrame()
        self.options_card.setObjectName("ChatOptions")
        opt=W.QVBoxLayout(self.options_card)
        opt.setContentsMargins(10,9,10,9)
        opt.setSpacing(6)
        self.url=W.QLineEdit()
        self.url.setPlaceholderText(services.Custom.url)
        self.url_row=self._line(T("Address"),self.url)
        self.key=W.QLineEdit()
        self.key.setEchoMode(qt_enum(W.QLineEdit,"EchoMode","Password"))
        self.key_save=b._btn(T("Save key"),self._save_key)
        self.key_drop=b._btn(T("Delete key"),self._drop_key)
        self.key_row=self._line(T("API key"),self.key,self.key_save,self.key_drop)
        self.model_state=W.QLabel()
        self.model_state.setWordWrap(True)
        self.get_weights=b._btn("모델 다운로드" if ko else "Download",self._download_model)
        self.load_weights=b._btn("모델 불러오기…" if ko else "Load model…",self._load_model)
        self.weights_row=self._line("",self.model_state,self.get_weights,self.load_weights)
        self.local_task=NoWheelComboBox()
        for name in local_plan.LABELS:
            if name not in local_plan.HIDDEN:
                self.local_task.addItem(local_plan.label(name,ko),name)
        self.local_row=self._line("로컬 작업" if ko else "Local task",self.local_task)
        for r in (self.url_row,self.key_row,self.weights_row,self.local_row):
            opt.addWidget(r)
        tune=row()
        self.effort_title=W.QLabel("CPU 사용량" if ko else "CPU load")  # only the local AI: it has no levels of thinking
        self.effort_title.setMinimumWidth(72)
        tune.addWidget(self.effort_title)
        tune.addWidget(self.effort,1)
        self.picker=b._check(T("Make the picker too"),bool(self.memory.get("picker",False)))
        tune.addWidget(self.picker)
        opt.addLayout(tune)
        self.thoughts=b._check(T("Show what the AI is thinking"),bool(self.memory.get("thoughts",False)))
        opt.addWidget(self.thoughts)
        self.local_note=b._note("변경 전 계획을 확인하세요. 빈 요청은 전체 세팅입니다." if ko else
                                "Review edits before applying. Blank requests use full setup.")
        opt.addWidget(self.local_note)
        lay.addWidget(self.options_card)
        self.options_card.hide()
        self.privacy=b._note(T("Names of bones, morphs, textures and files are sent to the AI service you choose. The model itself stays on this computer. The rig uses the options of the Quick Menu page."))
        lay.addWidget(self.privacy)
        self.file=W.QLineEdit(self)
        self.file.hide()
        self.file_row=W.QWidget()
        self.file_lay=row(self.file_row)
        self.file_row.hide()
        self.file.textChanged.connect(lambda _t:self._show_files())
        self.composer=W.QFrame()
        self.composer.setObjectName("ChatInput")
        self.composer.setFocusPolicy(qt_enum(QtCore.Qt,"FocusPolicy","ClickFocus"))
        composer=W.QVBoxLayout(self.composer)
        composer.setContentsMargins(9,9,9,8)
        composer.setSpacing(6)
        self.browse=IconButton("folder",lambda:b._act(self._browse),T("Choose the character"),17)
        self.browse.setObjectName("Attach")
        self.wish=QtWidgets.QPlainTextEdit()
        self.wish.setObjectName("Ask")
        self.wish.setFixedHeight(30)
        self.wish.setTabChangesFocus(True)
        self.wish.installEventFilter(self)
        self.wish.textChanged.connect(self._grow)
        self._wish_hint="메시지를 입력하세요" if ko else "Type a message"
        self._effort_tip=self.effort.toolTip()
        self._model_tip=self.model.toolTip()
        self.start_btn=IconButton("send",lambda:b._act(self._send),"전송  Enter" if ko else "Send  Enter",15)
        self.start_btn.setObjectName("Send")
        self.stop_btn=IconButton("stop",lambda:b._act(self.stop),T("Stop"),16)
        self.stop_btn.setObjectName("Halt")
        for btn in (self.browse,self.start_btn,self.stop_btn):
            btn.setFixedSize(30,30)
        self.composer.setFocusProxy(self.wish)
        composer.addWidget(self.file_row)
        composer.addWidget(self.wish)
        below=row()
        below.addWidget(self.browse)
        below.addStretch(1)
        below.addWidget(self.start_btn)
        below.addWidget(self.stop_btn)
        composer.addLayout(below)
        lay.addWidget(self.composer)
        footer=row()
        for hidden in (self.provider,self.model):  # they keep the entries; the buttons show them
            hidden.setParent(self)
            hidden.hide()
        footer.addWidget(self.provider_btn)
        footer.addWidget(self.model_btn)
        footer.addWidget(self.effort_btn)
        footer.addStretch(1)
        footer.addWidget(self.settings_btn)
        footer.addWidget(self.refresh)
        lay.addLayout(footer)
        self._show_running(False)
        self.local_task.currentIndexChanged.connect(lambda *_:self._hint())

        self.provider.currentIndexChanged.connect(lambda *_a: self._provider_changed())
        self.model.currentIndexChanged.connect(lambda *_a: self._model_changed())
        self.model.lineEdit().editingFinished.connect(self._model_changed)
        self.effort.currentIndexChanged.connect(lambda *_a: self._remember())
        self.url.editingFinished.connect(self._url_changed)

        self.thoughts.toggled.connect(lambda *_a: self._remember())
        self.picker.toggled.connect(lambda *_a: self._remember())

    def _toggle_plan(self):
        expanded=self.plan_toggle.isChecked()
        self.plan_scroll.setVisible(expanded)
        self.plan_box.setFixedHeight(self.plan_toggle.sizeHint().height()+px(15)+(self.plan_scroll.height() if expanded else 0))
        self.plan_toggle.setText(self._plan_text)

    def rescaled(self):
        """The window has another size of text and buttons now."""
        now = ui_scale.factor()
        self.log.rescaled(now / self._factor)
        self._factor = now
        ratio, size = self.devicePixelRatioF(), px(48)
        picture = QtGui.QPixmap(os.path.join(os.path.dirname(__file__), "resources", "bone2ctrl_icon_192.png")).scaled(
            int(size * ratio), int(size * ratio), qt_enum(QtCore.Qt, "AspectRatioMode", "KeepAspectRatio"),
            qt_enum(QtCore.Qt, "TransformationMode", "SmoothTransformation"))
        picture.setDevicePixelRatio(ratio)
        self.badge.setPixmap(picture)
        self._grow()
        shown = not self.plan_box.isHidden()
        self._show_plan(self._steps)
        self.plan_box.setVisible(shown)

    def _show_files(self):
        """One card for each attached file, in the input field."""
        while self.file_lay.count():
            old=self.file_lay.takeAt(0).widget()
            if old is not None:
                old.hide()
                old.deleteLater()
        paths=[p for p in self.file.text().split("|") if p.strip()]
        for path in paths[:SHOWN_FILES]:
            card=FileCard(path,lambda gone=path:self.file.setText("|".join(p for p in paths if p!=gone)))
            self.file_lay.addWidget(card)
            ui_scale.fit(card)
        if len(paths)>SHOWN_FILES:
            more=QtWidgets.QLabel("+ {}".format(len(paths)-SHOWN_FILES))
            more.setObjectName("More")
            more.setToolTip("\n".join(paths[SHOWN_FILES:]))
            self.file_lay.addWidget(more)
        self.file_lay.addStretch(1)
        self.file_row.setVisible(bool(paths))

    def _toggle_settings(self):
        self.options_card.setVisible(self.settings_btn.isChecked())

    def _grow(self):
        lines=max(1,self.wish.document().size().height())
        edge=2*self.wish.document().documentMargin()+px(4)+2
        self.wish.setFixedHeight(int(min(px(110),max(px(30),lines*self.wish.fontMetrics().height()+edge))))

    def eventFilter(self, obj, event):
        if obj is getattr(self,"wish",None):
            kind=event.type()
            E=QtCore.QEvent
            if kind in (qt_enum(E,"Type","FocusIn"),qt_enum(E,"Type","FocusOut")):
                self.composer.setProperty("active",kind==qt_enum(E,"Type","FocusIn"))
                self.composer.style().unpolish(self.composer)
                self.composer.style().polish(self.composer)
            elif kind==qt_enum(E,"Type","KeyPress") and event.key() in (
                    qt_enum(QtCore.Qt,"Key","Key_Return"),qt_enum(QtCore.Qt,"Key","Key_Enter")):
                if not (event.modifiers() & qt_enum(QtCore.Qt,"KeyboardModifier","ShiftModifier")):
                    if not event.isAutoRepeat() and self.job is None:
                        self.start_btn.click()
                    return True
        return super(AiPanel,self).eventFilter(obj,event)

    def _hint(self):
        ko=language()=="ko"
        if self.backend is local.LOCAL and self.local_task.currentData()!="auto":
            hint=self.local_task.currentText()
        elif self._has_chat:
            hint="이어서 요청하세요" if ko else "Ask a follow-up"
        else:
            hint="메시지를 입력하세요   ·   Shift+Enter 줄바꿈" if ko else "Message   ·   Shift+Enter for a new line"
        self.wish.setPlaceholderText(hint)

    def _new_chat(self):
        if self.job is not None:
            return
        self._has_chat=False
        self._options={}
        self._summary=""
        self._past=[]
        self.job_character=""
        self.log.reset()
        self.log.hide()
        self.greeting.show()
        self.file.clear()
        self.wish.clear()
        self.local_task.setCurrentIndex(0)
        self.plan_box.hide()
        self.picker_btn.hide()
        self._hint()
        self.wish.setFocus()

    def _send(self):
        if self.job is not None:
            return
        text=self.wish.toPlainText().strip()
        has_file=bool(self.file.text().strip())
        if not text and not has_file and self.local_task.currentData()=="auto" and self._has_chat:
            self.wish.setFocus()
            return
        if self._has_chat and not has_file and text and self.job_character and (
                self.backend is not local.LOCAL or self.local_task.currentData()=="auto"):
            self._continue()
        else:
            self._start()

    def _chat_turn(self,request,options):
        self._has_chat=True
        self.greeting.hide()
        self.log.show()
        self.plan_toggle.setChecked(True)
        self._toggle_plan()
        self.settings_btn.setChecked(False)
        self._toggle_settings()
        ko=language()=="ko"
        title=request or (self.local_task.currentText() if self.backend is local.LOCAL and
                         self.local_task.currentData()!="auto" else ("전체 세팅" if ko else "Full setup"))
        self._sent=self.file.text()
        self.log.files([os.path.basename(p) for p in (options.get("file") or "").split("|") if p])
        self.log.message(title)
        self.log.speaker(self.backend.title)
        self.wish.clear()
        self.file.clear()
        self._last_query=request
        self._hint()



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
        if self.backend is local.LOCAL:
            self._installed = self._installed or {}
        else:
            self._installed = None
            self.finder.look()
        self._provider_changed(remember=False)

    def _found(self, installed):
        self._installed = installed
        for i, p in enumerate(BACKENDS):
            if p.key in installed:
                self.provider.setItemData(i, "" if installed[p.key] else T("not installed"), NOTE)
        if not self.memory.get("provider") and self.backend is not local.LOCAL:
            here = next((i for i, p in enumerate(BACKENDS) if installed.get(p.key)), None)
            if here is not None:
                self.provider.setCurrentIndex(here)
        self._show_state()
        self._ask_models()

    def _provider_changed(self, remember=True):
        p = self.backend
        here, ko = p is local.LOCAL, language() == "ko"
        if self._chat_provider!=p.key:
            if self._chat_provider is not None:
                self._new_chat()
            self._chat_provider=p.key
            self.settings_btn.setChecked(self._is_service())
            self._toggle_settings()
        self.effort_title.setVisible(here)
        self.effort.setVisible(here)
        self.local_row.setVisible(here)
        self.weights_row.setVisible(here and local.local_cpu.supported())
        self.settings_btn.setText(("모델 설치" if ko else "Get model") if here and local.local_cpu.supported() and not local.local_cpu.available() else ("모델 설정" if ko else "Options"))
        self.local_note.setVisible(here)
        self.examples.setVisible(here)
        self.privacy.setVisible(not here)
        self.thoughts.setVisible(not here)
        self.model.lineEdit().setReadOnly(here)
        self._hint()
        self.effort.setToolTip(("CPU 스레드 상한 2 / 4 / 8" if ko else "CPU thread limit 2 / 4 / 8")
                               if here else self._effort_tip)
        self.model.setToolTip(("자동은 여유 메모리 4 GiB 미만에서 경량 모드로 전환합니다." if ko else
            "Auto switches to Lite below 4 GiB free RAM.") if here else self._model_tip)
        if here:
            self._models[p.key] = p.models(ko)
        elif self._installed == {}:
            self.finder.look()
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
        if p is local.LOCAL and wanted not in [m.id for m in rows]:
            wanted = "auto"
        if not self._is_service() and p is not local.LOCAL:
            box.addItem(T("Default of the program"), "")
        for m in rows:
            box.addItem(m.label if p is local.LOCAL or m.label == m.id else "{}  ·  {}".format(m.label, m.id), m.id)
            box.setItemData(box.count() - 1, m.label, TITLE)
            if m.label != m.id and p is not local.LOCAL:
                box.setItemData(box.count() - 1, m.id, NOTE)
        at = box.findData(wanted) if wanted else -1
        if at < 0 and not wanted:
            at = next((i for i in (box.findData(m) for m in PREFERRED) if i >= 0), 0) if rows or not self._is_service() \
                else -1
        box.setCurrentIndex(at)
        if at < 0:
            box.setEditText(wanted)
        box.blockSignals(False)
        self.model_btn.sync()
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
        if self.backend is local.LOCAL:
            box.addItem(T("Default") if levels else "—", "")
            for key, count in zip(levels, (2,4,8)):
                box.addItem(("최대 %d개" if language()=="ko" else "Up to %d") % count, key)
            box.setCurrentIndex(max(0,box.findData(wanted)))
            box.setEnabled(bool(levels) and self.job is None)
            box.blockSignals(False)
            self.effort_btn.hide()
            return
        # The usual level of the model is sent as "": then a model without this setting works as well.
        if usual not in levels:
            box.addItem(T("Default"), "")
        for e in levels:
            box.addItem(T(EFFORT.get(e, e)), "" if e == usual else e)
            if e == usual:
                box.setItemData(box.count() - 1, T("Default"), NOTE)
        box.setItemData(0, T("Reasoning effort"), SECTION)
        box.setCurrentIndex(max(0, box.findData("" if wanted == usual else wanted)))
        box.blockSignals(False)
        self.effort_btn.setVisible(bool(levels))
        self.effort_btn.setEnabled(self.job is None)
        self.effort_btn.sync()

    def _model_changed(self):
        self._fill_efforts()
        if self.backend is local.LOCAL:
            self._show_state()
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
        if p is local.LOCAL:
            ko = language()=="ko"
            mode = self.model_id()
            loaded = local.local_cpu.available()
            status = ("사용 가능" if ko else "Ready") if loaded else ("선택 설치" if ko else "Optional")
            self.model_state.setText("Qwen3 4B  ·  %s  ·  2.5 GB" % status)
            lite = mode=="lite" or mode=="auto" and not local.local_cpu.enough_memory()
            engine = ("경량 엔진" if ko else "Lite") if lite else "Qwen3 4B"
            text = ('<b style="color:#7fcfb4">%s</b> &nbsp;·&nbsp; %s &nbsp;·&nbsp; %s' %
                    ("오프라인" if ko else "Offline", engine,
                     "API 키 및 GPU 불필요" if ko else "No API key or GPU needed"))
        elif self._is_service():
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
        self.provider_btn.sync()
        self.model_btn.sync()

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

    def _download_model(self):
        ko = language()=="ko"
        ok, cancel = ("브라우저 열기", "취소") if ko else ("Open browser", "Cancel")
        msg = ("Hugging Face에서 Unsloth의 Qwen3 4B 모델을 받습니다. 약 2.5 GB입니다.\n"
               "브라우저가 외부 사이트에 연결됩니다. 플러그인은 씬이나 요청을 보내지 않습니다.\n"
               "다운로드가 끝나면 ‘모델 불러오기’에서 GGUF 파일을 고르세요." if ko else
               "Download Unsloth Qwen3 4B from Hugging Face (2.5 GB).\n"
               "Your browser will connect to the site. The plugin sends no scene or request text.\n"
               "Choose Load model and select the downloaded GGUF file.")
        if cmds.confirmDialog(title="BONE2CTRL Local AI", message=msg, button=[ok,cancel],
                              defaultButton=ok, cancelButton=cancel, dismissString=cancel)==ok:
            if not QtGui.QDesktopServices.openUrl(QtCore.QUrl(local.local_cpu.DOWNLOAD)):
                raise RuntimeError("브라우저를 열 수 없습니다. / Cannot open the browser.")

    def _load_model(self):
        ko = language()=="ko"
        path,_ = QtWidgets.QFileDialog.getOpenFileName(
            self,"Qwen3-4B-Instruct-2507 Q4_K_M","","GGUF (*.gguf)")
        if not path:
            return
        dlg = QtWidgets.QProgressDialog("모델 복사 및 SHA-256 검증 중" if ko else "Copying and verifying SHA-256",
                                        "취소" if ko else "Cancel",0,100,self)
        dlg.setWindowTitle("BONE2CTRL Local AI")
        dlg.setWindowModality(qt_enum(QtCore.Qt,"WindowModality","ApplicationModal"))
        dlg.setMinimumDuration(0)
        dlg.setValue(0)
        def tick(n):
            if n!=dlg.value():
                dlg.setValue(n)
            return not dlg.wasCanceled()
        try:
            if not local.local_cpu.install_model(path,tick):
                return
        finally:
            dlg.hide()
            dlg.deleteLater()
        self._provider_changed(remember=False)
        self.model.setCurrentIndex(self.model.findData("auto"))
        self._show_state()
        self._remember()

    def _browse(self):
        from .mmd_studio import formats
        start = os.path.dirname(self.file.text().split("|")[0]) or self.memory.get("folder", "")
        paths, _filter = QtWidgets.QFileDialog.getOpenFileNames(self, T("Choose the character"), start, formats.FILE_FILTER)
        if paths:
            self.file.setText("|".join(paths) if all(p.lower().endswith(".uemodel") for p in paths) else paths[0])
            if self.backend is not local.LOCAL:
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
        follows=self.backend is local.LOCAL and not path and self.local_task.currentData()=="auto" and local_talk.follow(
            self.wish.toPlainText(),self._past)
        if self.backend is local.LOCAL and local_plan.motion_request(self.wish.toPlainText(),self.local_task.currentData()):
            if path:
                raise RuntimeError("파일을 비우고 체인을 선택하세요." if language()=="ko" else "Clear the file and select the chain.")
        elif self.backend is local.LOCAL and not follows and (self.local_task.currentData()=="advice" or
                not path and self.local_task.currentData()=="auto" and local_plan.readonly(self.wish.toPlainText())):
            self.local_task.setCurrentIndex(self.local_task.findData("advice"))
            people = [p for p in character.find() if p]
            if people:
                mine = character.choose(people=people)
                options["character"] = cmds.ls(character.top_of(mine), uuid=True)[0]
        elif path:
            if self.backend is local.LOCAL:
                local.validate_path(path)
            missing = [f for f in path.split("|") if not os.path.isfile(f)]
            if missing and not os.path.isdir(path):
                raise RuntimeError(T("There is no such file: {}").format(missing[0]))
            options["paths"] = [path]
            options["file"] = "" if os.path.isdir(path) else path
        else:
            people = [p for p in character.find() if p]
            if not people and self.backend is local.LOCAL and self.local_task.currentData()=="auto" and self.wish.toPlainText().strip():
                self.local_task.setCurrentIndex(self.local_task.findData("advice"))
                self._summary=""
                self._run(options,self.wish.toPlainText().strip(),"")
                return
            if not people:
                raise RuntimeError(T("There is no character in the scene. Choose a character file first."))
            mine = character.choose(people=people)  # asks for one when it is not clear
            if self.backend is not local.LOCAL and not self._agree(mine, options):
                return
            options["character"] = cmds.ls(character.top_of(mine), uuid=True)[0]
            options["paths"] = self._model_files(mine, local_only=self.backend is local.LOCAL)
        self._summary = ""
        self._run(options, self.wish.toPlainText().strip(), "")

    def _agree(self, mine, options):
        """A character with a rig or an animation: ask before anything is changed."""
        cancel = T("Cancel")
        if character.rigs_of(mine):
            wish = self.wish.toPlainText().strip()
            keep, again = T("Keep the rig, do what I wrote") if wish else T("Keep the rig, only check and repair"), T(
                "Remove it and build a new one")
            got = cmds.confirmDialog(
                title=T("This character already has a rig"), icon="question",
                message=T("What should the AI do with the rig of {}?").format(character.label(mine)),
                button=[keep, again, cancel], defaultButton=keep, cancelButton=cancel, dismissString=cancel)
            if got == cancel:
                return False
            options["may_replace_rig"] = got == again
            options["only_check"] = got == keep and not wish
            options["keep_rig"] = got == keep
            if got == again:
                options["note"] = "Remove the rig that is there now with remove_rig and build a new one."
        elif not self.box._qr_keys_ok({"animated": len(character.animated(mine))}):
            return False
        return True

    @staticmethod
    def _model_files(joints, local_only=False):
        """Where the character came from, to look for missing textures there."""
        import json
        from .mmd_studio import maya_textures
        out = []
        for node in maya_textures.owned_nodes():
            try:
                path = json.loads(cmds.getAttr(node + ".mmdModernModel") or '""')
            except (ValueError, TypeError, RuntimeError):
                continue
            if local_only and (not isinstance(path, str) or not all(local.local_path(p) for p in path.split("|"))):
                continue
            if path and path not in out and os.path.isdir(os.path.dirname(path.split("|")[0])):
                out.append(path)
        return out

    def _continue(self):
        text = self.wish.toPlainText().strip()
        if not text:
            raise RuntimeError(T("Write what the AI should do next."))
        self._check_choice()
        options = dict(self._options, file="", may_replace_rig=True, only_check=False, keep_rig=False, note="")
        options.update({k: v for k, v in self.box._ai_options().items()})
        options["character"] = self.job_character or options.get("character", "")
        self._run(options, text, self._summary or "(no report)")

    def _example(self, text):
        self.local_task.setCurrentIndex(0)
        self.wish.setPlainText(text)
        self.wish.setFocus()

    def _confirm_local(self, preview):
        ok, cancel = (("실행", "취소") if language()=="ko" else ("Apply", "Cancel"))
        return cmds.confirmDialog(title=local.LOCAL.title, message=preview, icon="question",
                                  button=[ok, cancel], defaultButton=ok, cancelButton=cancel, dismissString=cancel) == ok

    def _run(self, options, request, earlier):
        p = self.backend
        if p is local.LOCAL:
            picked = cmds.ls(selection=True, long=True, type="joint") or []
            options.update(local_task="auto" if earlier else self.local_task.currentData(),
                           local_confirm=self._confirm_local, local_picker=self.picker.isChecked(),
                           local_built=False, local_joints=cmds.ls(picked, uuid=True) if picked else [],
                           may_replace_rig=False)
            from .motion_ot.bridge import play_range
            nodes = cmds.ls(selection=True, long=True, type="transform") or []
            options.update(local_chain=cmds.ls(nodes,uuid=True) if nodes else [],local_range=play_range())
            if local_plan.motion_request(request,options["local_task"]):
                pass
            elif earlier and not options.get("character") and self.local_task.currentData()=="advice":
                options["local_task"] = "advice"
            elif earlier and not options.get("character"):
                raise RuntimeError(T("There is no character in the scene. Choose a character file first."))
        if p is local.LOCAL:
            now = self._picked()
            options.update(local_past=list(self._past), local_now=now if self._past and now != self._past[-1]["picked"] else [])
        now = cmds.ls(selection=True, objectsOnly=True, long=True, dagObjects=False) or []
        options.update(picked=cmds.ls(now, uuid=True) if now else [], make_picker=self.box.make_picker, open_page="",
                       chains_known=False)
        self._options = options
        shown, request = request, "\n".join(t for t in (options.get("note"), request) if t)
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
        self._chat_turn(shown,options)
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
            self.file.setText(self._sent)
            raise

    @staticmethod
    def _picked():
        """Ids of the joints and controls that are selected."""
        nodes = [n for n in cmds.ls(selection=True, long=True, type="transform") or [] if cmds.nodeType(n) == "joint" or
                 cmds.listRelatives(n, shapes=True, type="nurbsCurve", fullPath=True)]
        return sorted(cmds.ls(nodes, uuid=True)) if nodes else []

    def stop(self):
        if self.job is not None:
            self.job.stop()

    def close_down(self):
        """The window closes: end the run and everything it started."""
        self._clock.stop()
        if self.job is not None:
            self.job.stop()

    def _show_running(self, on):
        for w in (self.provider, self.model, self.provider_btn, self.model_btn, self.effort, self.effort_btn, self.refresh, self.url_row, self.key_row, self.file, self.browse,
                  self.wish, self.picker, self.start_btn, self.local_row, self.weights_row, self.examples):
            w.setEnabled(not on)
        self.start_btn.setVisible(not on)
        self.stop_btn.setVisible(on)
        self.stop_btn.setEnabled(on)
        self.fresh.setEnabled(not on)
        self.settings_btn.setEnabled(not on)
        self.file_row.setEnabled(not on)
        self.now.setVisible(on)
        self.bar.setVisible(on)

    def _event(self, e):
        kind = e["kind"]
        if self.sender() is not None and self.sender() is not self.job:
            return
        if kind == "tool":
            self.log.tool(e)
            self._percent = None
            self._doing = tool_title(e) if e["state"] == "running" else T("Thinking…")
        elif kind == "progress":
            self._percent = e["percent"]
        elif kind in ("more", "text"):
            if self.backend is not local.LOCAL:
                self.log.stream(e["text"])
            self._doing = T("Writing…")
        elif kind == "think":
            self._doing = T("Thinking…")
            if self.thoughts.isChecked() and e["text"].strip():
                self.log.stream(e["text"], "think")
        elif kind == "model":
            self.log.line((T("Model: {}").format(e["text"]), "dim"))
        elif kind == "end":
            self.log.end()
        elif kind == "note":
            self.log.line((T("The AI stopped halfway. It is asked to go on.") if e["text"] == "continue"
                           else T("Waiting: {}").format(e["text"][:160]), "note"))
        self._tick()

    def _show_plan(self, steps):
        self._steps = steps
        while self.plan_lay.count():
            w = self.plan_lay.takeAt(0).widget()
            if w is not None:
                w.hide()
                w.deleteLater()
        self.plan_box.setVisible(bool(steps))
        count=sum(1 for step in steps if step["status"]=="completed")
        self._plan_text=("작업 단계" if language()=="ko" else "Steps")+"    %d / %d" % (count,len(steps))
        self.plan_scroll.setFixedHeight(min(px(145),px(10)+len(steps)*(self.fontMetrics().height()+px(5))))
        self._toggle_plan()
        for s in steps:
            lbl = QtWidgets.QLabel(s["title"])
            lbl.setTextFormat(qt_enum(QtCore.Qt, "TextFormat", "PlainText"))
            lbl.setWordWrap(True)
            now = s["status"] == "in_progress"
            lbl.setStyleSheet("color: {}; {}".format(COLOR["text"] if now else COLOR["dim"], "font-weight: bold;" if now else ""))
            lbl.setAlignment(qt_enum(QtCore.Qt, "AlignmentFlag", "AlignTop") | qt_enum(QtCore.Qt, "AlignmentFlag", "AlignLeft"))
            with ui_scale.raw():
                mark = Mark(s["status"], {"completed": COLOR["done"], "in_progress": COLOR["run"], "stopped": COLOR["failed"]}.get(
                    s["status"], COLOR["dim"]))
            line = QtWidgets.QWidget()
            pair = QtWidgets.QHBoxLayout(line)
            pair.setContentsMargins(0, 0, 0, 0)
            pair.setSpacing(7)
            pair.addWidget(mark)
            pair.addWidget(lbl, 1)
            self.plan_lay.addWidget(line)
            ui_scale.fit(line)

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
        rec = self._options.pop("local_record", None)
        if rec is not None:  # the last one stands at the end, also when it is an earlier one that was taken back
            rec["picked"] = self._picked()
            self._past = [r for r in self._past if r is not rec][-11:] + [rec]
        if r["finished"]:
            self._summary = r["summary"]
            answer=self._options.pop("local_answer",None)
            if answer:
                self.plan_box.hide()
            else:
                self.log.line((T("Done in {}").format(took), "done", True))
            self.log.stream(answer or r["summary"])
            self.log.end()
            if left:
                self.log.line((T("Still open: {}").format(" · ".join(left)), "run"))
            elif check.get("passed"):
                self.log.line((T("Final check: {} tests, no problems").format(len(check["passed"])), "done"))
            if self.picker.isChecked() and (self.backend is not local.LOCAL or self._options.get("local_built")):
                self._make_picker()
            self.box._toast(T("The AI is done.") if not left else T("The AI is done. Some points are still open."))
        elif r["stopped"]:
            self._summary = r["summary"] or "The user stopped the run."
            self._options.pop("local_answer",None)
            if rec is not None and rec["state"] == "cancelled":
                self.plan_box.hide()
                self.log.line(("실행하지 않았습니다. 바꿀 내용을 적거나 ‘응’이라고 보내면 이어서 합니다." if language()=="ko" else
                               "Nothing was run. Write what to change, or send ‘yes’ to go on.", "dim"))
            else:
                self.log.line((T("Stopped. What was done so far stays; Ctrl+Z takes it back step by step."), "run", True))
                self.box._toast(T("The AI was stopped."))
        else:
            self._summary = r["summary"]
            self._options.pop("local_answer",None)
            unfinished = r["error"] == "unfinished"
            self.log.line(((T("The AI ended before the job was finished. Another model or a higher effort may do "
                                      "better.") if unfinished else T("The AI could not go on: {}").format(r["error"][:600])),
                           "failed", True))
            if not unfinished and self.backend is not local.LOCAL and not self._is_service() and _ACCOUNT.search(r["error"]):
                self.log.line((T("If it is about signing in, open {} once in a terminal and sign in there.").format(
                    self.backend.title), "dim"))
            self.box._toast(T("The AI could not finish the job."))
        page = self._options.pop("open_page", "")
        if page:
            self.box.go(page)
        self.plan_toggle.setChecked(False)
        self._toggle_plan()
        if not (self.job_character or r["finished"]):
            self.file.setText(self._sent)  # for another try
        self.local_task.setCurrentIndex(0)
        self._hint()
        self.wish.setFocus()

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
            self.log.line((T("The picker could not be made: {}").format(got["message"]), "failed"))
            return
        self.log.line((T("Picker: {}").format(got["message"]), "done"))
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
