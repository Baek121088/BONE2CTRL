# -*- coding: utf-8 -*-
"""Small icons drawn as shapes. A character of a font such as an arrow or a square sits where its font puts it, which is never
quite the middle of a button; these stand exactly in the middle and stay sharp at every size."""

from . import ui_scale
from .qt_compat import QtCore, QtGui, QtWidgets, qt_enum

_P = QtCore.QPointF


def _line(p, color, width, points, closed=False):
    pen = QtGui.QPen(QtGui.QColor(color), width)
    pen.setCapStyle(qt_enum(QtCore.Qt, "PenCapStyle", "RoundCap"))
    pen.setJoinStyle(qt_enum(QtCore.Qt, "PenJoinStyle", "RoundJoin"))
    p.setPen(pen)
    p.setBrush(qt_enum(QtCore.Qt, "BrushStyle", "NoBrush"))
    shape = QtGui.QPolygonF([_P(x, y) for x, y in points])
    (p.drawPolygon if closed else p.drawPolyline)(shape)


def _fill(p, color):
    p.setPen(qt_enum(QtCore.Qt, "PenStyle", "NoPen"))
    p.setBrush(QtGui.QColor(color))


def draw(p, kind, x, y, size, color):
    """An icon around (x, y). All shapes are given in a square from -8 to 8 with their middle at 0."""
    p.save()
    p.setRenderHint(qt_enum(QtGui.QPainter, "RenderHint", "Antialiasing"))
    p.translate(x, y)
    p.scale(size / 16.0, size / 16.0)
    if kind == "send":  # a dart to the right
        _line(p, color, 1.4, [(-6.3, -5.8), (6.3, 0), (-6.3, 5.8), (-3.6, 0)], True)
        p.setBrush(QtGui.QColor(color))
        p.drawPolygon(QtGui.QPolygonF([_P(-6.3, -5.8), _P(6.3, 0), _P(-6.3, 5.8), _P(-3.6, 0)]))
    elif kind == "stop":
        _fill(p, color)
        p.drawRect(QtCore.QRectF(-5, -5, 10, 10))
    elif kind == "folder":
        _line(p, color, 1.4, [(-7, -5.5), (-2, -5.5), (-.4, -3.3), (7, -3.3), (7, 5.5), (-7, 5.5)], True)
        _line(p, color, 1.4, [(-7, -.6), (7, -.6)])
    elif kind == "file":  # a sheet with a folded corner
        _line(p, color, 1.3, [(-5, -7), (1.5, -7), (5, -3.5), (5, 7), (-5, 7)], True)
        _line(p, color, 1.3, [(1.5, -7), (1.5, -3.5), (5, -3.5)])
    elif kind == "refresh":  # two half turns, each with its arrow head
        for turn in (0, 180):
            p.save()
            p.rotate(turn)
            pen = QtGui.QPen(QtGui.QColor(color), 1.5)
            pen.setCapStyle(qt_enum(QtCore.Qt, "PenCapStyle", "FlatCap"))
            p.setPen(pen)
            p.setBrush(qt_enum(QtCore.Qt, "BrushStyle", "NoBrush"))
            p.drawArc(QtCore.QRectF(-5.5, -5.5, 11, 11), 25 * 16, 130 * 16)
            _fill(p, color)
            p.drawPolygon(QtGui.QPolygonF([_P(7.4, -4.6), _P(6.5, .6), _P(2.4, -2.4)]))
            p.restore()
    elif kind in ("cross", "failed", "stopped"):
        _line(p, color, 1.7, [(-4, -4), (4, 4)])
        _line(p, color, 1.7, [(4, -4), (-4, 4)])
    elif kind == "plus":
        _line(p, color, 1.6, [(-5.5, 0), (5.5, 0)])
        _line(p, color, 1.6, [(0, -5.5), (0, 5.5)])
    elif kind == "open":
        _line(p, color, 1.7, [(-4.5, -2.2), (0, 2.2), (4.5, -2.2)])
    elif kind == "closed":
        _line(p, color, 1.7, [(-2.2, -4.5), (2.2, 0), (-2.2, 4.5)])
    elif kind == "completed":
        _line(p, color, 2, [(-5.2, .2), (-1.6, 3.8), (5.2, -3.8)])
    elif kind == "in_progress":
        _fill(p, color)
        p.drawPolygon(QtGui.QPolygonF([_P(-3.6, -4.8), _P(3.6, 0), _P(-3.6, 4.8)]))
    elif kind == "skipped":
        _line(p, color, 1.7, [(-3.5, 0), (3.5, 0)])
    elif kind == "pending":
        _fill(p, color)
        p.drawEllipse(QtCore.QRectF(-1.7, -1.7, 3.4, 3.4))
    p.restore()


class IconButton(QtWidgets.QPushButton):
    """A button that is only an icon. The style sheet gives its ground, "color" there the icon."""

    def __init__(self, kind, slot=None, tip="", size=16, parent=None):
        super(IconButton, self).__init__(parent)
        self.kind, self.icon_size = kind, size
        self.setToolTip(tip)
        self.setAccessibleName(tip.split("\n")[0])
        self.setAutoDefault(False)
        if slot is not None:
            self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, event):
        super(IconButton, self).paintEvent(event)
        p = QtGui.QPainter(self)
        draw(p, self.kind, self.width() / 2.0, self.height() / 2.0, ui_scale.factor() * self.icon_size,
             self.palette().color(self.foregroundRole()) if self.isEnabled() else "#7a7a7a")
        p.end()


class Fold(QtWidgets.QPushButton):
    """A title that opens and closes what is below it."""

    def __init__(self, slot, parent=None):
        super(Fold, self).__init__(parent)
        self.setCheckable(True)
        self.setAutoDefault(False)
        self.clicked.connect(lambda _=False: slot())

    def sizeHint(self):
        m = self.fontMetrics()
        return QtCore.QSize(m.horizontalAdvance(self.text()) + ui_scale.px(34), m.height() + ui_scale.px(8))

    minimumSizeHint = sizeHint

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        color = QtGui.QColor("#ffffff" if self.underMouse() else "#dddddd")
        draw(p, "open" if self.isChecked() else "closed", ui_scale.px(12), self.height() / 2.0, ui_scale.px(13), color)
        p.setFont(self.font())
        p.setPen(color)
        p.drawText(self.rect().adjusted(ui_scale.px(26), 0, 0, 0),
                   qt_enum(QtCore.Qt, "AlignmentFlag", "AlignVCenter") | qt_enum(QtCore.Qt, "AlignmentFlag", "AlignLeft"), self.text())
        p.end()


class Mark(QtWidgets.QWidget):
    """State of a step, in the middle of the first line of the text beside it."""

    def __init__(self, kind, color, parent=None):
        super(Mark, self).__init__(parent)
        self.kind, self.color = kind, color
        self.setFixedWidth(ui_scale.px(16))

    def sizeHint(self):
        return QtCore.QSize(ui_scale.px(16), self.fontMetrics().height())

    def paintEvent(self, _event):
        p = QtGui.QPainter(self)
        draw(p, self.kind, self.width() / 2.0, self.fontMetrics().height() / 2.0, ui_scale.px(14), self.color)
        p.end()


def image(kind, color, size, ratio=1.0):
    """For the text of the conversation."""
    n = int(round(size * ratio))
    out = QtGui.QImage(n, n, qt_enum(QtGui.QImage, "Format", "Format_ARGB32_Premultiplied"))
    out.fill(0)
    p = QtGui.QPainter(out)
    draw(p, kind, n / 2.0, n / 2.0, n, color)
    p.end()
    out.setDevicePixelRatio(ratio)
    return out
