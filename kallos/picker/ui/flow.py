"""Small layout helpers that keep the Picker readable at any window size."""

from __future__ import annotations

from typing import List, Optional

from kallos.qt_compat import QtCore, QtGui, QtWidgets, no_orientations, qt_enum


class FlowLayout(QtWidgets.QLayout):
    """Places widgets in a row and wraps them onto the next line when the row is full.

    Widgets added with `right=True` sit at the right edge while everything fits on one line.
    """

    def __init__(self, parent: Optional[QtWidgets.QWidget] = None, h_gap: int = 10, v_gap: int = 5) -> None:
        super().__init__(parent)
        self._items: List[QtWidgets.QLayoutItem] = []
        self._right: List[QtWidgets.QWidget] = []
        self._h_gap = h_gap
        self._v_gap = v_gap

    def add(self, widget: QtWidgets.QWidget, right: bool = False) -> None:
        if right:
            self._right.append(widget)
        self.addWidget(widget)

    def addItem(self, item: QtWidgets.QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> Optional[QtWidgets.QLayoutItem]:
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> Optional[QtWidgets.QLayoutItem]:
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self):
        return no_orientations()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._arrange(QtCore.QRect(0, 0, width, 0), apply=False)

    def setGeometry(self, rect: QtCore.QRect) -> None:
        super().setGeometry(rect)
        self._arrange(rect, apply=True)

    def minimumSize(self) -> QtCore.QSize:
        size = QtCore.QSize()
        for item in self._visible():
            size = size.expandedTo(item.minimumSize())
        m = self.contentsMargins()
        return size + QtCore.QSize(m.left() + m.right(), m.top() + m.bottom())

    def sizeHint(self) -> QtCore.QSize:
        items = self._visible()
        m = self.contentsMargins()
        width = sum(i.sizeHint().width() for i in items) + self._h_gap * max(0, len(items) - 1)
        height = max((i.sizeHint().height() for i in items), default=0)
        return QtCore.QSize(width + m.left() + m.right(), height + m.top() + m.bottom())

    def _visible(self) -> List[QtWidgets.QLayoutItem]:
        return [i for i in self._items if not i.isEmpty()]

    def _arrange(self, rect: QtCore.QRect, apply: bool) -> int:
        m = self.contentsMargins()
        area = rect.adjusted(m.left(), m.top(), -m.right(), -m.bottom())
        rows: List[list] = [[]]
        used = 0
        for item in self._visible():
            width = min(item.sizeHint().width(), max(1, area.width()))
            if rows[-1] and used + self._h_gap + width > area.width():
                rows.append([])
                used = 0
            used += width + (self._h_gap if rows[-1] else 0)
            rows[-1].append((item, width))

        y = area.top()
        for row in rows:
            height = max((i.sizeHint().height() for i, _ in row), default=0)
            if apply:
                spare = area.width() - sum(w for _, w in row) - self._h_gap * max(0, len(row) - 1)
                x = area.left()
                for item, width in row:
                    if len(rows) == 1 and spare > 0 and item.widget() in self._right:
                        x += spare
                        spare = 0
                    item.setGeometry(QtCore.QRect(x, y, width, height))
                    x += width + self._h_gap
            y += height + self._v_gap
        return y - self._v_gap - rect.top() + m.bottom()


class ElidedLabel(QtWidgets.QLabel):
    """One-line label that shortens its text with … instead of widening or being cut off."""

    def __init__(self, text: str = "", parent: Optional[QtWidgets.QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setSizePolicy(
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Ignored"),
            qt_enum(QtWidgets.QSizePolicy, "Policy", "Preferred"),
        )
        self.setToolTip(text)

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setToolTip(text)

    def minimumSizeHint(self) -> QtCore.QSize:
        return QtCore.QSize(0, super().minimumSizeHint().height())

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        rect = self.contentsRect()
        line = " ".join(self.text().split("\n"))
        shown = self.fontMetrics().elidedText(
            line, qt_enum(QtCore.Qt, "TextElideMode", "ElideRight"), rect.width()
        )
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(
            rect,
            qt_enum(QtCore.Qt, "AlignmentFlag", "AlignVCenter")
            | qt_enum(QtCore.Qt, "AlignmentFlag", "AlignLeft"),
            shown,
        )


def group(parent: QtWidgets.QWidget, *widgets: QtWidgets.QWidget, gap: int = 5) -> QtWidgets.QWidget:
    """Controls that belong together and never get split across two lines."""
    box = QtWidgets.QWidget(parent)
    row = QtWidgets.QHBoxLayout(box)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(gap)
    for widget in widgets:
        row.addWidget(widget)
    return box
