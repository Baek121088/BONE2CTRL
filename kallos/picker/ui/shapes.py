"""Refined studio-grade anatomical vector shape library (QPainterPath) for Arugs."""

from __future__ import annotations

from typing import List, Tuple

from kallos.qt_compat import QtCore, QtGui, qt_enum


SHAPE_OPTIONS: List[Tuple[str, str]] = [
    ("Rounded Rectangle", "rounded_rect"),
    ("Head Contour", "head_oval"),
    ("Neck Collar", "neck_collar"),
    ("Clavicle Arc (Right)", "clavicle_r"),
    ("Clavicle Arc (Left)", "clavicle_l"),
    ("Chest Plate", "chest_shield"),
    ("Spine Segment", "spine_band"),
    ("Pelvis / COG Shield", "pelvis_basin"),
    ("Limb Capsule (FK Bone)", "limb_capsule"),
    ("IK Hand Cuff (Right)", "hand_ik_r"),
    ("IK Hand Cuff (Left)", "hand_ik_l"),
    ("Wrist Pad", "hand_mitten"),
    ("Palm Core", "palm_core"),
    ("Finger Phalanx", "finger_joint"),
    ("IK Foot Sole (Right)", "foot_ik_r"),
    ("IK Foot Sole (Left)", "foot_ik_l"),
    ("Toe Wedge (Right)", "toe_wedge_r"),
    ("Toe Wedge (Left)", "toe_wedge_l"),
    ("Pole Vector Aim (Right)", "pole_target_r"),
    ("Pole Vector Aim (Left)", "pole_target_l"),
    ("Pole Vector Diamond", "pole_target"),
    ("IK/FK Switch Dial", "switch_badge"),
    ("Root Compass Platform", "root_platform"),
    ("Diamond", "diamond"),
    ("Circle", "circle"),
]


def build_shape_path(shape: str, w: float, h: float) -> QtGui.QPainterPath:
    """Return a crisp vector QPainterPath centered at (0, 0) within [-w/2..w/2, -h/2..h/2]."""
    hw = w * 0.5
    hh = h * 0.5
    rect = QtCore.QRectF(-hw, -hh, w, h)
    path = QtGui.QPainterPath()

    if shape == "circle":
        path.addEllipse(rect)
        return path

    if shape in ("diamond", "pole_target"):
        poly = QtGui.QPolygonF(
            [
                QtCore.QPointF(0.0, -hh),
                QtCore.QPointF(hw, 0.0),
                QtCore.QPointF(0.0, hh),
                QtCore.QPointF(-hw, 0.0),
            ]
        )
        path.addPolygon(poly)
        path.closeSubpath()
        return path

    if shape in ("pole_target_r", "pole_target_l"):
        # Precision directional aim chevron-kite pointing inward toward elbow/knee
        # R (screen left) points RIGHT (+X); L (screen right) points LEFT (-X)
        d = 1.0 if shape == "pole_target_r" else -1.0
        poly = QtGui.QPolygonF(
            [
                QtCore.QPointF(d * hw * 1.00, 0.0),           # Sharp aim tip toward joint
                QtCore.QPointF(d * hw * 0.10, -hh * 0.92),    # Top shoulder bevel
                QtCore.QPointF(-d * hw * 0.85, -hh * 0.52),   # Rear top wing
                QtCore.QPointF(-d * hw * 0.62, 0.0),          # Tail notch
                QtCore.QPointF(-d * hw * 0.85, hh * 0.52),    # Rear bottom wing
                QtCore.QPointF(d * hw * 0.10, hh * 0.92),     # Bottom shoulder bevel
            ]
        )
        path.addPolygon(poly)
        path.closeSubpath()
        return path

    if shape == "head_oval":
        # Sculpted sleek cranium & jawline contour
        path.moveTo(0.0, -hh)
        path.cubicTo(hw * 0.86, -hh, hw * 1.02, -hh * 0.35, hw * 0.92, hh * 0.20)
        path.cubicTo(hw * 0.80, hh * 0.72, hw * 0.38, hh * 1.00, 0.0, hh * 1.00)
        path.cubicTo(-hw * 0.38, hh * 1.00, -hw * 0.80, hh * 0.72, -hw * 0.92, hh * 0.20)
        path.cubicTo(-hw * 1.02, -hh * 0.35, -hw * 0.86, -hh, 0.0, -hh)
        path.closeSubpath()
        return path

    if shape == "neck_collar":
        # Refined curved neck collar plate
        path.moveTo(-hw * 0.74, -hh * 0.82)
        path.quadTo(0.0, -hh * 0.52, hw * 0.74, -hh * 0.82)
        path.lineTo(hw * 0.96, hh * 0.68)
        path.quadTo(0.0, hh * 1.06, -hw * 0.96, hh * 0.68)
        path.closeSubpath()
        return path

    if shape in ("clavicle_r", "clavicle_l"):
        # Sleek sculpted collarbone arc hugging the trapezius-to-acromion contour
        s = 1.0 if shape == "clavicle_l" else -1.0
        path.moveTo(-s * hw * 0.95, hh * 0.22)
        path.cubicTo(-s * hw * 0.45, -hh * 0.62, s * hw * 0.35, -hh * 0.90, s * hw * 0.96, -hh * 0.10)
        path.quadTo(s * hw * 1.02, hh * 0.50, s * hw * 0.70, hh * 0.66)
        path.cubicTo(s * hw * 0.25, hh * 0.08, -s * hw * 0.38, hh * 0.20, -s * hw * 0.80, hh * 0.84)
        path.quadTo(-s * hw * 1.02, hh * 0.62, -s * hw * 0.95, hh * 0.22)
        path.closeSubpath()
        return path

    if shape == "chest_shield":
        # Crisp architectural V-tapered upper torso ribcage plate
        path.moveTo(-hw * 0.78, -hh * 0.96)
        path.quadTo(0.0, -hh * 0.76, hw * 0.78, -hh * 0.96)
        path.quadTo(hw * 1.02, -hh * 0.86, hw * 0.98, -hh * 0.25)
        path.lineTo(hw * 0.74, hh * 0.72)
        path.quadTo(hw * 0.55, hh * 0.96, 0.0, hh * 1.00)
        path.quadTo(-hw * 0.55, hh * 0.96, -hw * 0.74, hh * 0.72)
        path.lineTo(-hw * 0.98, -hh * 0.25)
        path.quadTo(-hw * 1.02, -hh * 0.86, -hw * 0.78, -hh * 0.96)
        path.closeSubpath()
        return path

    if shape == "spine_band":
        # Sleek curved rib/waist plate with subtle chamfered side taper
        path.moveTo(-hw * 0.88, -hh * 0.76)
        path.quadTo(0.0, -hh * 1.02, hw * 0.88, -hh * 0.76)
        path.quadTo(hw * 1.02, -hh * 0.45, hw * 0.94, hh * 0.35)
        path.quadTo(hw * 0.86, hh * 0.86, 0.0, hh * 0.98)
        path.quadTo(-hw * 0.86, hh * 0.86, -hw * 0.94, hh * 0.35)
        path.quadTo(-hw * 1.02, -hh * 0.45, -hw * 0.88, -hh * 0.76)
        path.closeSubpath()
        return path

    if shape == "pelvis_basin":
        # Sculpted hip-crest / pelvis chevron shield
        path.moveTo(-hw * 0.92, -hh * 0.86)
        path.quadTo(0.0, -hh * 0.62, hw * 0.92, -hh * 0.86)
        path.quadTo(hw * 1.04, -hh * 0.58, hw * 0.94, hh * 0.14)
        path.lineTo(hw * 0.44, hh * 0.84)
        path.quadTo(0.0, hh * 1.04, -hw * 0.44, hh * 0.84)
        path.lineTo(-hw * 0.94, hh * 0.14)
        path.quadTo(-hw * 1.04, -hh * 0.58, -hw * 0.92, -hh * 0.86)
        path.closeSubpath()
        return path

    if shape == "limb_capsule":
        # Sleek tapered anatomical bone capsule (proximal flare -> slender distal end)
        path.moveTo(0.0, -hh)
        path.cubicTo(hw * 0.86, -hh, hw * 1.02, -hh * 0.58, hw * 0.90, -hh * 0.18)
        path.lineTo(hw * 0.70, hh * 0.66)
        path.cubicTo(hw * 0.58, hh * 0.98, hw * 0.24, hh, 0.0, hh)
        path.cubicTo(-hw * 0.24, hh, -hw * 0.58, hh * 0.98, -hw * 0.70, hh * 0.66)
        path.lineTo(-hw * 0.90, -hh * 0.18)
        path.cubicTo(-hw * 1.02, -hh * 0.58, -hw * 0.86, -hh, 0.0, -hh)
        path.closeSubpath()
        return path

    if shape in ("hand_ik_r", "hand_ik_l"):
        # Sculpted IK Hand / Wrist Cuff + Chamfered Palm Grip Handle
        # Top = narrow wrist cuff, Bottom = broader beveled palm/knuckle bar with subtle thumb notch
        s = 1.0 if shape == "hand_ik_l" else -1.0
        path.moveTo(-s * hw * 0.66, -hh * 0.96)
        path.lineTo(s * hw * 0.66, -hh * 0.96)
        path.quadTo(s * hw * 0.82, -hh * 0.92, s * hw * 0.86, -hh * 0.35)
        path.lineTo(s * hw * 0.96, hh * 0.38)
        path.quadTo(s * hw * 0.94, hh * 0.92, s * hw * 0.52, hh * 0.96)
        path.lineTo(-s * hw * 0.64, hh * 0.96)
        path.quadTo(-s * hw * 1.02, hh * 0.88, -s * hw * 1.00, hh * 0.25)
        path.lineTo(-s * hw * 0.86, -hh * 0.35)
        path.quadTo(-s * hw * 0.82, -hh * 0.92, -s * hw * 0.66, -hh * 0.96)
        path.closeSubpath()
        return path

    if shape == "hand_mitten":
        # Compact beveled wrist cuff for FK wrist
        c = min(hw, hh) * 0.36
        poly = QtGui.QPolygonF(
            [
                QtCore.QPointF(-hw * 0.76, -hh),
                QtCore.QPointF(hw * 0.76, -hh),
                QtCore.QPointF(hw, -hh + c),
                QtCore.QPointF(hw * 0.92, hh - c * 0.6),
                QtCore.QPointF(hw * 0.68, hh),
                QtCore.QPointF(-hw * 0.68, hh),
                QtCore.QPointF(-hw * 0.92, hh - c * 0.6),
                QtCore.QPointF(-hw, -hh + c),
            ]
        )
        path.addPolygon(poly)
        path.closeSubpath()
        return path

    if shape == "palm_core":
        # Refined anatomical palm pentagon
        path.moveTo(0.0, -hh * 0.96)
        path.lineTo(hw * 0.92, -hh * 0.40)
        path.quadTo(hw * 1.00, hh * 0.28, hw * 0.70, hh * 0.92)
        path.quadTo(0.0, hh * 1.04, -hw * 0.70, hh * 0.92)
        path.quadTo(-hw * 1.00, hh * 0.28, -hw * 0.92, -hh * 0.40)
        path.closeSubpath()
        return path

    if shape == "finger_joint":
        # Sleek tapered anatomical phalanx capsule
        r = min(hw, hh) * 0.78
        path.addRoundedRect(rect, r, r)
        return path

    if shape in ("foot_ik_r", "foot_ik_l", "foot_wedge_r", "foot_wedge_l"):
        # Architectural IK Foot / Ankle Platform Block:
        # Clean ankle collar top, sleek outer instep slope, crisp flat sole edge to pair with Toe Wedge
        s = 1.0 if shape in ("foot_ik_l", "foot_wedge_l") else -1.0
        path.moveTo(-s * hw * 0.56, -hh * 0.96)
        path.lineTo(s * hw * 0.42, -hh * 0.96)
        path.quadTo(s * hw * 0.66, -hh * 0.92, s * hw * 0.76, -hh * 0.22)
        path.lineTo(s * hw * 0.98, hh * 0.56)
        path.quadTo(s * hw * 1.00, hh * 0.96, s * hw * 0.66, hh * 0.96)
        path.lineTo(-s * hw * 0.72, hh * 0.96)
        path.quadTo(-s * hw * 0.96, hh * 0.92, -s * hw * 0.92, hh * 0.48)
        path.lineTo(-s * hw * 0.76, -hh * 0.68)
        path.quadTo(-s * hw * 0.72, -hh * 0.96, -s * hw * 0.56, -hh * 0.96)
        path.closeSubpath()
        return path

    if shape in ("toe_wedge_r", "toe_wedge_l", "toe_cap"):
        # Sleek low-profile anatomical forefoot toe plate matching foot_ik sole edge
        s = 1.0 if shape == "toe_wedge_l" else (-1.0 if shape == "toe_wedge_r" else 1.0)
        path.moveTo(-s * hw * 0.84, -hh * 0.88)
        path.lineTo(s * hw * 0.72, -hh * 0.88)
        path.quadTo(s * hw * 1.04, -hh * 0.65, s * hw * 0.98, hh * 0.28)
        path.quadTo(s * hw * 0.92, hh * 0.94, s * hw * 0.25, hh * 0.96)
        path.lineTo(-s * hw * 0.68, hh * 0.92)
        path.quadTo(-s * hw * 0.98, hh * 0.82, -s * hw * 0.94, hh * 0.05)
        path.quadTo(-s * hw * 0.92, -hh * 0.84, -s * hw * 0.84, -hh * 0.88)
        path.closeSubpath()
        return path

    if shape == "switch_badge":
        # Compact crisp studio pill toggle badge
        r = hh
        path.addRoundedRect(rect, r, r)
        return path

    if shape == "root_platform":
        # Grounded studio compass/master root bar with sleek forward chevron and wing bevels
        path.moveTo(-hw * 0.92, -hh * 0.36)
        path.lineTo(-hw * 0.13, -hh * 0.36)
        path.lineTo(0.0, -hh * 1.00)
        path.lineTo(hw * 0.13, -hh * 0.36)
        path.lineTo(hw * 0.92, -hh * 0.36)
        path.lineTo(hw * 1.00, hh * 0.15)
        path.quadTo(hw * 0.98, hh * 0.94, hw * 0.82, hh * 0.94)
        path.lineTo(-hw * 0.82, hh * 0.94)
        path.quadTo(-hw * 0.98, hh * 0.94, -hw * 1.00, hh * 0.15)
        path.closeSubpath()
        return path

    # Default: Maya Qt slightly rounded rectangle
    path.addRoundedRect(rect, 5.0, 5.0)
    return path


def paint_shape_accent(
    painter: QtGui.QPainter,
    shape: str,
    w: float,
    h: float,
    accent_color: QtGui.QColor,
) -> None:
    """Crisp internal studio micro-details drawn inside anatomical & IK shapes."""
    hw = w * 0.5
    hh = h * 0.5
    painter.save()
    painter.setBrush(qt_enum(QtCore.Qt, "BrushStyle", "NoBrush"))

    if shape in ("pole_target", "pole_target_r", "pole_target_l"):
        # Precision crosshair pip inside aim chevron
        pen = QtGui.QPen(accent_color, 1.0)
        painter.setPen(pen)
        d = 1.0 if shape == "pole_target_r" else (-1.0 if shape == "pole_target_l" else 0.0)
        cx = d * hw * 0.28
        r = min(w, h) * 0.18
        painter.drawEllipse(QtCore.QPointF(cx, 0.0), r, r)
        painter.drawLine(QtCore.QPointF(cx - r * 1.4, 0.0), QtCore.QPointF(cx + r * 1.4, 0.0))
        painter.drawLine(QtCore.QPointF(cx, -r * 1.4), QtCore.QPointF(cx, r * 1.4))

    elif shape in ("hand_ik_r", "hand_ik_l"):
        # Subtle wrist-cuff seam line separating cuff from palm grip
        pen = QtGui.QPen(accent_color, 1.1)
        painter.setPen(pen)
        y_seam = -hh * 0.36
        painter.drawLine(QtCore.QPointF(-hw * 0.76, y_seam), QtCore.QPointF(hw * 0.76, y_seam))

    elif shape in ("foot_ik_r", "foot_ik_l"):
        # Subtle sole line near bottom of IK foot platform
        pen = QtGui.QPen(accent_color, 1.1)
        painter.setPen(pen)
        y_sole = hh * 0.58
        painter.drawLine(QtCore.QPointF(-hw * 0.76, y_sole), QtCore.QPointF(hw * 0.80, y_sole))

    elif shape == "pelvis_basin":
        # Subtle belt accent across top of COG/pelvis shield
        pen = QtGui.QPen(accent_color, 1.0)
        painter.setPen(pen)
        painter.drawLine(QtCore.QPointF(-hw * 0.72, -hh * 0.38), QtCore.QPointF(hw * 0.72, -hh * 0.38))

    elif shape == "switch_badge":
        # Subtle dual-dot IK/FK indicator accents on left/right edges
        painter.setPen(qt_enum(QtCore.Qt, "PenStyle", "NoPen"))
        painter.setBrush(accent_color)
        r = min(w, h) * 0.13
        painter.drawEllipse(QtCore.QPointF(-hw * 0.68, 0.0), r, r)
        painter.drawEllipse(QtCore.QPointF(hw * 0.68, 0.0), r, r)

    elif shape == "root_platform":
        # Clean directional center rail accent
        pen = QtGui.QPen(accent_color, 1.0)
        painter.setPen(pen)
        painter.drawLine(QtCore.QPointF(-hw * 0.78, hh * 0.52), QtCore.QPointF(hw * 0.78, hh * 0.52))

    painter.restore()
