# -*- coding: utf-8 -*-
"""A chooser like the model menu of today's AI apps: a quiet button with the name on it, and a list with a search field, a
second line per entry and a check mark. The combo box it stands for stays hidden and keeps the entries and the choice."""

import time

from . import ui_scale
from .i18n import T
from .qt_compat import QtCore, QtGui, QtWidgets, enum_int, qt_enum

USER = enum_int(qt_enum(QtCore.Qt, "ItemDataRole", "UserRole"))
TITLE, NOTE, SECTION = USER + 11, USER + 12, USER + 13  # roles of the combo box entries: name, small text, heading above it
_ROW, _HEAD = 44, 24
_CARD, _LINE, _HOVER, _TEXT, _DIM, _BLUE = "#2e2e2e", "#565656", "#414141", "#f2f2f2", "#a3a3a3", "#7fb8ee"


def _px(widget, value):
    """Pixels at 96 dpi -> pixels of this screen's text size."""
    return int(round(value * max(1.0, widget.fontMetrics().height() / 16.0)))


class _Rows(QtWidgets.QStyledItemDelegate):
    def sizeHint(self, option, index):
        list_ = self.parent()
        note = index.data(NOTE)
        height = _ROW if note else 32
        return QtCore.QSize(10, _px(list_, height + (_HEAD if index.data(SECTION) else 0)))

    def paint(self, p, option, index):
        list_ = self.parent()
        rect = QtCore.QRect(option.rect)
        p.save()
        p.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "Antialiasing"))
        left, middle = qt_enum(QtCore.Qt, "AlignmentFlag", "AlignLeft"), qt_enum(QtCore.Qt, "AlignmentFlag", "AlignVCenter")
        base = QtGui.QFont(list_.font())
        small = QtGui.QFont(base)
        if base.pixelSize() > 0:
            small.setPixelSize(max(9, base.pixelSize() - 2))
        else:
            small.setPointSizeF(max(6.0, base.pointSizeF() * .86))
        pad = _px(list_, 12)
        if index.data(SECTION):
            head = QtCore.QRect(rect.left() + pad, rect.top(), rect.width() - 2 * pad, _px(list_, _HEAD))
            p.setFont(small)
            p.setPen(QtGui.QColor(_DIM))
            p.drawText(head, enum_int(left | middle), index.data(SECTION))
            rect.setTop(head.bottom() + 1)
        state = option.state
        if state & qt_enum(QtWidgets.QStyle, "StateFlag", "State_Selected") or \
                state & qt_enum(QtWidgets.QStyle, "StateFlag", "State_MouseOver"):
            p.setPen(qt_enum(QtCore.Qt, "PenStyle", "NoPen"))
            p.setBrush(QtGui.QColor(_HOVER))
            p.drawRoundedRect(QtCore.QRectF(rect.adjusted(4, 1, -4, -1)), 7, 7)
        mark = _px(list_, 26)
        words = rect.adjusted(pad, 0, -pad - mark, 0)
        elide = qt_enum(QtCore.Qt, "TextElideMode", "ElideRight")
        note, current = index.data(NOTE), index.data(USER) == list_.chosen
        bold = QtGui.QFont(base)
        bold.setWeight(qt_enum(QtGui.QFont, "Weight", "DemiBold"))
        p.setFont(bold)
        p.setPen(QtGui.QColor(_TEXT))
        top, bottom = QtCore.QRect(words), QtCore.QRect(words)
        if note:
            top.setBottom(words.center().y() + 1)
            bottom.setTop(words.center().y() + 1)
        name = QtGui.QFontMetrics(bold).elidedText(index.data(TITLE), elide, words.width())
        p.drawText(top, enum_int(left | (qt_enum(QtCore.Qt, "AlignmentFlag", "AlignBottom") if note else middle)), name)
        if note:
            p.setFont(small)
            p.setPen(QtGui.QColor(_DIM))
            p.drawText(bottom, enum_int(left | qt_enum(QtCore.Qt, "AlignmentFlag", "AlignTop")),
                       QtGui.QFontMetrics(small).elidedText(note, elide, words.width()))
        if current:
            pen = QtGui.QPen(QtGui.QColor(_BLUE), _px(list_, 220) / 100.0)
            pen.setCapStyle(qt_enum(QtCore.Qt, "PenCapStyle", "RoundCap"))
            p.setPen(pen)
            x, y = rect.right() - pad - _px(list_, 8), rect.center().y()
            s = _px(list_, 100) / 100.0
            p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(x - 5 * s, y), QtCore.QPointF(x - s, y + 4 * s), QtCore.QPointF(x + 7 * s, y - 5 * s)]))
        p.restore()


class _List(QtWidgets.QListWidget):
    chosen = -1


class _Card(QtWidgets.QFrame):
    """The open list."""

    def __init__(self, button):
        super(_Card, self).__init__(button, qt_enum(QtCore.Qt, "WindowType", "Popup") |
                                    qt_enum(QtCore.Qt, "WindowType", "FramelessWindowHint") |
                                    qt_enum(QtCore.Qt, "WindowType", "NoDropShadowWindowHint"))
        self.setAttribute(qt_enum(QtCore.Qt, "WidgetAttribute", "WA_TranslucentBackground"))
        self.setAttribute(qt_enum(QtCore.Qt, "WidgetAttribute", "WA_DeleteOnClose"))
        self.button, combo = button, button.combo
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(1, 7, 1, 7)
        lay.setSpacing(5)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText(T("Search, or type a model name") if button.free else T("Search"))
        self.search.setClearButtonEnabled(True)
        field = QtWidgets.QHBoxLayout()
        field.setContentsMargins(8, 0, 8, 0)
        field.addWidget(self.search)
        lay.addLayout(field)
        self.list = _List()
        self.list.setItemDelegate(_Rows(self.list))
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(qt_enum(QtCore.Qt, "ScrollBarPolicy", "ScrollBarAlwaysOff"))
        self.list.setVerticalScrollMode(qt_enum(QtWidgets.QAbstractItemView, "ScrollMode", "ScrollPerPixel"))
        self.list.setFrameShape(qt_enum(QtWidgets.QFrame, "Shape", "NoFrame"))
        self.list.chosen = combo.currentIndex()
        lay.addWidget(self.list)
        for i in range(combo.count()):
            item = QtWidgets.QListWidgetItem()
            item.setData(USER, i)
            item.setData(TITLE, combo.itemData(i, TITLE) or combo.itemText(i))
            for role in (NOTE, SECTION):
                item.setData(role, combo.itemData(i, role) or "")
            self.list.addItem(item)
        self.setStyleSheet(
            "QListWidget {{background:transparent;border:0;outline:0;}} QListWidget::item {{border:0;}}"
            "QLineEdit {{background:#232323;border:1px solid {1};border-radius:7px;color:{2};padding:5px 8px;}}"
            "QLineEdit:focus {{border:1px solid {3};}}"
            "QScrollBar:vertical {{background:transparent;width:9px;margin:2px;}}"
            "QScrollBar::handle:vertical {{background:#666;border-radius:3px;min-height:24px;}}"
            "QScrollBar::add-line,QScrollBar::sub-line,QScrollBar::add-page,QScrollBar::sub-page {{background:none;height:0;}}"
            .format(_CARD, _LINE, _TEXT, _BLUE))
        self.search.setVisible(button.free or combo.count() > 8)
        self.search.textChanged.connect(self._filter)
        self.search.installEventFilter(self)
        self.list.installEventFilter(self)
        self.list.itemClicked.connect(self._take)
        self.list.setCurrentRow(max(0, combo.currentIndex()))
        ui_scale.fit(self)

    def closeEvent(self, event):
        super(_Card, self).closeEvent(event)
        self.button.list_closed()

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        p.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "Antialiasing"))
        p.setPen(QtGui.QColor(_LINE))
        p.setBrush(QtGui.QColor(_CARD))
        p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 11, 11)

    def open_at(self):
        """Above the button when there is more room, always inside the screen."""
        b = self.button
        rows = sum(self.list.sizeHintForRow(i) for i in range(self.list.count()))
        corner = b.mapToGlobal(QtCore.QPoint(0, 0))
        screen = (QtWidgets.QApplication.screenAt(corner) if hasattr(QtWidgets.QApplication, "screenAt") else None) or \
            QtWidgets.QApplication.primaryScreen()
        room = screen.availableGeometry()
        above, below = corner.y() - room.top(), room.bottom() - corner.y() - b.height()
        extra = ui_scale.px(20) + (self.search.sizeHint().height() + ui_scale.px(14) if self.search.isVisibleTo(self) else 0)
        height = min(rows + extra, _px(b, 420), max(above, below) - 8)
        width = min(max(b.width(), _px(b, b.wide)), room.width() - 12)
        self.resize(width, height)
        x = min(max(corner.x(), room.left() + 6), room.right() - width - 6)
        self.move(x, corner.y() - height - 5 if above >= below else corner.y() + b.height() + 5)
        self.show()
        self.list.scrollToItem(self.list.currentItem()) if self.list.currentItem() else None
        (self.search if self.search.isVisible() else self.list).setFocus()

    def _filter(self, text):
        words, first = text.lower().split(), None
        for i in range(self.list.count()):
            item = self.list.item(i)
            whole = " ".join(str(item.data(r) or "") for r in (TITLE, NOTE)).lower()
            item.setHidden(not all(w in whole for w in words))
            if first is None and not item.isHidden():
                first = i
        self.list.setCurrentRow(-1 if first is None else first)

    def _take(self, item):
        at = item.data(USER)
        self.close()
        self.button.combo.setCurrentIndex(at)
        self.button.sync()

    def _enter(self):
        item, text = self.list.currentItem(), self.search.text().strip()
        if item is not None and not item.isHidden():
            self._take(item)
        elif text and self.button.free:
            self.close()
            self.button.type_name(text)

    def eventFilter(self, obj, event):
        if event.type() == qt_enum(QtCore.QEvent, "Type", "KeyPress"):
            key = event.key()
            name = {qt_enum(QtCore.Qt, "Key", "Key_" + k): k for k in ("Up", "Down", "Return", "Enter")}.get(key)
            if name in ("Return", "Enter"):
                self._enter()
                return True
            if name and obj is self.search:
                step, row = 1 if name == "Down" else -1, self.list.currentRow()
                row += step
                while 0 <= row < self.list.count() and self.list.item(row).isHidden():
                    row += step
                if 0 <= row < self.list.count():
                    self.list.setCurrentRow(row)
                return True
        return super(_Card, self).eventFilter(obj, event)


class ChoiceButton(QtWidgets.QPushButton):
    typed = QtCore.Signal()  # a name that is not in the list was entered

    def __init__(self, combo, free=False, parent=None, wide=300, quiet=False):
        """`free`: names that are not in the list may be typed (the combo box has to be editable). `wide`: smallest width of
        the list. `quiet`: a second choice, written in grey."""
        super(ChoiceButton, self).__init__(parent)
        self.combo, self.free, self.wide, self.quiet = combo, free, wide, quiet
        self._open_now, self._closed, self._same_click, self._by_key = False, 0.0, False, False
        self.setObjectName("Choice")
        self.setMinimumWidth(50 if quiet else 70)
        self.setSizePolicy(qt_enum(QtWidgets.QSizePolicy, "Policy", "Maximum"), qt_enum(QtWidgets.QSizePolicy, "Policy", "Fixed"))
        self.pressed.connect(self._pressed)
        self.clicked.connect(self._open)
        combo.currentIndexChanged.connect(lambda *_a: self.sync())
        combo.hide()

    def title(self):
        at = self.combo.currentIndex()
        if self.free:
            at = self.combo.findText(self.combo.currentText())
            if at < 0:
                return self.combo.currentText()
        return (self.combo.itemData(at, TITLE) or self.combo.itemText(at)) if at >= 0 else ""

    def sync(self):
        name = self.title() or T("Choose a model")
        self.setText(name)
        self.setToolTip(name + ("\n" + self.combo.toolTip() if self.combo.toolTip() else ""))
        self.setAccessibleName(name)
        self.updateGeometry()
        self.update()

    def sizeHint(self):
        m = self.fontMetrics()
        return QtCore.QSize(m.horizontalAdvance(self.text()) + _px(self, 38), m.height() + _px(self, 12))

    def minimumSizeHint(self):
        return QtCore.QSize(_px(self, 50 if self.quiet else 70), self.sizeHint().height())

    def type_name(self, text):
        self.combo.setEditText(text)
        self.sync()
        self.typed.emit()

    def _pressed(self):
        """A click on the button while its list is open closes the list first and arrives here right after."""
        self._same_click = time.time() - self._closed < .2

    def _open(self):
        if self._same_click:
            self._same_click = False
        elif self.combo.count() or self.free:
            self._open_now = True
            _Card(self).open_at()
            self.update()

    def list_closed(self):
        self._open_now, self._closed = False, time.time()
        # Qt does not notice that the mouse left while the list was open: the button would stay marked.
        self.setAttribute(qt_enum(QtCore.Qt, "WidgetAttribute", "WA_UnderMouse"),
                          self.rect().contains(self.mapFromGlobal(QtGui.QCursor.pos())))
        self.update()

    def focusInEvent(self, event):
        """Marked as chosen only when the keyboard went here, not after a click."""
        self._by_key = event.reason() in (qt_enum(QtCore.Qt, "FocusReason", "TabFocusReason"),
                                          qt_enum(QtCore.Qt, "FocusReason", "BacktabFocusReason"))
        super(ChoiceButton, self).focusInEvent(event)

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        p.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "Antialiasing"))
        on = self.isEnabled()
        if on and (self.underMouse() or self.isDown() or self._open_now or self.hasFocus() and self._by_key):
            p.setPen(qt_enum(QtCore.Qt, "PenStyle", "NoPen"))
            p.setBrush(QtGui.QColor("#565656" if self.isDown() or self.underMouse() else "#4c4c4c"))
            p.drawRoundedRect(QtCore.QRectF(self.rect()), 8, 8)
        color = QtGui.QColor((_DIM if self.quiet else _TEXT) if on else "#8a8a8a")
        pad, arrow = _px(self, 10), _px(self, 18)
        font = QtGui.QFont(self.font())
        font.setWeight(qt_enum(QtGui.QFont, "Weight", "Medium"))
        p.setFont(font)
        p.setPen(color)
        area = self.rect().adjusted(pad, 0, -arrow - 4, 0)
        p.drawText(area, enum_int(qt_enum(QtCore.Qt, "AlignmentFlag", "AlignLeft") | qt_enum(QtCore.Qt, "AlignmentFlag", "AlignVCenter")),
                   QtGui.QFontMetrics(font).elidedText(self.text(), qt_enum(QtCore.Qt, "TextElideMode", "ElideRight"), area.width()))
        pen = QtGui.QPen(QtGui.QColor(_DIM if on else "#777"), _px(self, 160) / 100.0)
        pen.setCapStyle(qt_enum(QtCore.Qt, "PenCapStyle", "RoundCap"))
        p.setPen(pen)
        x, y = self.width() - arrow / 2.0 - 2, self.height() / 2.0
        s = _px(self, 100) / 100.0
        p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(x - 4 * s, y - 2 * s), QtCore.QPointF(x, y + 2.5 * s), QtCore.QPointF(x + 4 * s, y - 2 * s)]))
