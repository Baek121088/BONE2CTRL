# -*- coding: utf-8 -*-
"""Anatomical Pure-Curve Human-Head Face Board (Studio Grade).

Design goals:
- 100% pure NURBS curves (ZERO opaque polygon background slabs, ZERO surfaceShaders).
  Completely transparent over Maya's viewport background in both Wireframe and Shaded modes.
- High-contrast Viewport 2.0 readability:
  - Calm architectural Head Silhouette + Ears + Neck (Template grey, non-selectable).
  - Vivid region-coded real human anatomy curves (`display_type = 0` so Viewport 2.0 renders
    full RGB color instead of flat grey):
      * Sculpted Human Eyebrows (Mint Emerald)
      * Sculpted Human Almond Eyes + Eyelid Crease + Iris Ring (Sky Cyan)
      * Sculpted Nose Bridge / Nostrils & Cheekbone Contours (Warm Peach)
      * Sculpted Human Lips with Cupid's Bow (Rose Lip Coral)
  - Crisp Snow-White single-stroke vector labels (`LABEL_CAP = 0.82 / 0.70`, zero collisions).
  - Brilliant Sunburst-Gold selectable knobs (Iris/Pupil knobs in Eyes, Diamond-Jewel knob
    in Lips, Crisp Gold Circle knobs on all 1D tracks).
- Clean picking:
  - All decorative curves are locked/hidden and tagged `rtFaceBoardDeco = True`.
  - An idempotent Maya `SelectionChanged` guard strips `rtFaceBoardDeco` automatically so
    clicking or marquee-selecting the board picks ONLY the golden knobs (or Master frame).
  - `Facial_Master_ctrl.ArtworkMode` (`VividColor` / `LockedGrey`) lets animators toggle
    native Template lock anytime from the Channel Box.
- Smart anatomical slot inference:
  - Brows map semantically to Inner (Angry/Sad/InnerUp), Mid Arch (Up/Dn bipolar), and
    Outer Tail (OuterUp/Dn) right along the sculpted eyebrows.
  - Eyes place iris/pupil 2D joysticks inside the sculpted Left & Right almond eyes plus
    a binocular center eyes frame, with outer-temple & under-eye secondary bars.
  - Nose/Cheeks place Sneer beside nostrils and CheekPuff/Blush on cheekbones.
  - Lips place a diamond 2D joystick at lip center, 3 non-overlapping Lip-Corner sliders
    outside each corner, and an evenly spaced horizontal Vowel Dock (I/U/E/O/Wa) beneath.
- Full BlendShape Mixer & VMD animation sync across rebuilds.
"""

import math
import re

from maya import cmds

from .math_utils import (
    lock_hide,
    nodes_with_attr,
    set_curve_color,
    set_curve_width,
    set_outliner_color,
    short_name,
    unique_name,
    world_pos,
)

BOARD_ROLE = "viewport_board"
_SHADER_TAG = "rtFaceBoardShader"
_UTIL_TAG = "rtFaceBoardUtil"
_JOINT_BROW_UTIL_TAG = "rtFaceBoardJointBrow"
_NORM_PASS_TAG = "rtNormPass"
_DECO_TAG = "rtFaceBoardDeco"
_GUARD_JOB = {"id": None}
VIEW_WINDOW = "rtFaceBoardViewWin"
VIEW_PANEL = "rtFaceBoardPanel"

# --- High-Contrast Anatomical Curve Palette (Viewport 2.0 RGB) -----------------------
COL_FRAME = (0.44, 0.64, 0.88)         # Master outer frame (selectable move/scale)
COL_HEAD_OUTLINE = (0.76, 0.80, 0.86)  # Head silhouette (drawn as calm Template grey)
COL_GUIDE = (0.36, 0.44, 0.56)         # Subtle inner alignment guides

COL_BROW_ART = (0.34, 0.92, 0.68)      # Mint Emerald sculpted human eyebrows
COL_BROW_TRACK = (0.30, 0.78, 0.58)    # Soft Mint brow slider rails
COL_EYE_ART = (0.34, 0.82, 1.00)       # Sky Cyan sculpted human almond eyes
COL_EYE_TRACK = (0.32, 0.68, 0.92)     # Soft Cyan eye rails & center frame
COL_NOSE_ART = (1.00, 0.70, 0.48)      # Warm Peach nose & cheekbone contours
COL_NOSE_TRACK = (0.88, 0.62, 0.44)    # Soft Peach nose/cheek rails
COL_LIPS_ART = (1.00, 0.46, 0.64)      # Rose Lip Coral sculpted human lips
COL_LIPS_TRACK = (0.90, 0.46, 0.62)    # Soft Rose lip-corner rails & vowel dock
COL_SIDE_TRACK = (0.56, 0.72, 0.90)    # Slate Blue auxiliary side panel

COL_TRACK = (0.90, 0.76, 0.36)         # Default fallback track color
COL_TEXT = (0.95, 0.97, 1.00)          # Crisp Snow White vector labels
COL_TEXT_SUB = (0.68, 0.78, 0.92)      # Subtle section headers / R / L badges
COL_KNOB = (1.00, 0.90, 0.14)          # Brilliant Sunburst Gold selectable knobs
COL_KNOB_INNER = (1.00, 0.98, 0.72)    # Luminous inner iris/jewel highlight

# --- Local Board Dimensions (scaled down cleanly to character head height) -----------
TRACK_W = 5.4       # default nominal rail length (kept for external compatibility)
HEAD_RX = 32.0      # cranium width ~44.9, ear-to-ear ~51.1
HEAD_RY = 34.5      # crown to chin = 69.0
HEAD_FRAME_HALF_W = 29.5
HEAD_FRAME_TOP = 38.2
HEAD_FRAME_BOT = -42.5
HEAD_FRAME_W = HEAD_FRAME_HALF_W * 2.0
HEAD_FRAME_H = HEAD_FRAME_TOP - HEAD_FRAME_BOT

KNOB_R = 0.68       # crisp golden selectable knob radius
EYE_CENTER_X = 12.6
EYE_CENTER_Y = 2.8
BOX_HALF_EYE_X = 3.20
BOX_HALF_EYE_Y = 2.15
BOX_HALF_CENTER_EYE_X = 2.65
BOX_HALF_CENTER_EYE_Y = 2.35
MOUTH_CENTER_Y = -17.5
BOX_HALF_MOUTH_X = 3.20
BOX_HALF_MOUTH_Y = 2.45

BROW_RAIL_LEN = 5.0
EYE_RAIL_LEN = 4.5
NOSE_RAIL_LEN = 3.0
CHEEK_RAIL_LEN = 4.6
LIP_CORNER_LEN = 4.2
VOWEL_RAIL_LEN = 3.4
SIDE_TRACK_LEN = 7.6
SIDE_SLOT_W = 10.4
SIDE_ROW_H = 3.55
LABEL_CAP = 0.82
LABEL_CAP_SM = 0.70

# --- Single-stroke vector font (grid x 0..4, y 0..6) ---------------------------------
_O = [(1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5), (4, 1), (3, 0), (1, 0)]
_P = [(0, 0), (0, 6), (3, 6), (4, 5), (4, 4), (3, 3), (0, 3)]
GLYPHS = {
    "A": [[(0, 0), (0, 4), (2, 6), (4, 4), (4, 0)], [(0, 3), (4, 3)]],
    "B": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 4), (3, 3), (0, 3)], [(3, 3), (4, 2), (4, 1), (3, 0), (0, 0)]],
    "C": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1)]],
    "D": [[(0, 0), (0, 6), (3, 6), (4, 5), (4, 1), (3, 0), (0, 0)]],
    "E": [[(4, 6), (0, 6), (0, 0), (4, 0)], [(0, 3), (3, 3)]],
    "F": [[(4, 6), (0, 6), (0, 0)], [(0, 3), (3, 3)]],
    "G": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1), (4, 3), (2, 3)]],
    "H": [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    "I": [[(1, 6), (3, 6)], [(2, 6), (2, 0)], [(1, 0), (3, 0)]],
    "J": [[(4, 6), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "K": [[(0, 0), (0, 6)], [(4, 6), (0, 2)], [(1, 3), (4, 0)]],
    "L": [[(0, 6), (0, 0), (4, 0)]],
    "M": [[(0, 0), (0, 6), (2, 3), (4, 6), (4, 0)]],
    "N": [[(0, 0), (0, 6), (4, 0), (4, 6)]],
    "O": [_O],
    "P": [_P],
    "Q": [_O, [(2, 2), (4, 0)]],
    "R": [_P, [(2, 3), (4, 0)]],
    "S": [[(4, 5), (3, 6), (1, 6), (0, 5), (0, 4), (1, 3), (3, 3), (4, 2), (4, 1), (3, 0), (1, 0), (0, 1)]],
    "T": [[(0, 6), (4, 6)], [(2, 6), (2, 0)]],
    "U": [[(0, 6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 6)]],
    "V": [[(0, 6), (2, 0), (4, 6)]],
    "W": [[(0, 6), (1, 0), (2, 3), (3, 0), (4, 6)]],
    "X": [[(0, 0), (4, 6)], [(0, 6), (4, 0)]],
    "Y": [[(0, 6), (2, 3), (4, 6)], [(2, 3), (2, 0)]],
    "Z": [[(0, 6), (4, 6), (0, 0), (4, 0)]],
    "0": [_O, [(1, 1), (3, 5)]],
    "1": [[(1, 5), (2, 6), (2, 0)], [(1, 0), (3, 0)]],
    "2": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (0, 0), (4, 0)]],
    "3": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3), (4, 2), (4, 1), (3, 0), (1, 0), (0, 1)], [(1, 3), (3, 3)]],
    "4": [[(3, 0), (3, 6), (0, 2), (4, 2)]],
    "5": [[(4, 6), (0, 6), (0, 3), (3, 3), (4, 2), (4, 1), (3, 0), (0, 0)]],
    "6": [[(3, 6), (1, 6), (0, 5), (0, 1), (1, 0), (3, 0), (4, 1), (4, 2), (3, 3), (0, 3)]],
    "7": [[(0, 6), (4, 6), (1, 0)]],
    "8": [[(1, 3), (0, 4), (0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3), (1, 3), (0, 2), (0, 1), (1, 0), (3, 0), (4, 1), (4, 2), (3, 3)]],
    "9": [[(4, 3), (1, 3), (0, 4), (0, 5), (1, 6), (3, 6), (4, 5), (4, 1), (3, 0), (1, 0)]],
    "_": [[(0, -0.5), (4, -0.5)]],
    "-": [[(1, 3), (3, 3)]],
    ".": [[(1.8, 0), (2.2, 0.4)]],
    "/": [[(0, 0), (4, 6)]],
    "(": [[(3, 6), (2, 5), (2, 1), (3, 0)]],
    ")": [[(1, 6), (2, 5), (2, 1), (1, 0)]],
    "+": [[(2, 1), (2, 5)], [(0, 3), (4, 3)]],
    "?": [[(0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (2, 2.5), (2, 1.6)], [(1.9, 0), (2.1, 0.35)]],
    " ": [],
}
_ADV = 5.6


# --- Human Head Silhouette Geometry (right half, y in [-1, +1]) ----------------------
_FACE_PROFILE_RIGHT = [
    (0.000, 1.000),
    (0.145, 0.992),
    (0.285, 0.962),
    (0.415, 0.906),
    (0.530, 0.818),
    (0.620, 0.698),
    (0.678, 0.555),
    (0.702, 0.410),
    (0.694, 0.285),
    (0.676, 0.175),
    (0.672, 0.040),
    (0.668, -0.095),
    (0.662, -0.212),
    (0.642, -0.325),
    (0.606, -0.455),
    (0.542, -0.592),
    (0.452, -0.725),
    (0.340, -0.845),
    (0.215, -0.935),
    (0.100, -0.985),
    (0.000, -1.000),
]

_EAR_PROFILE_RIGHT = [
    (0.676, 0.175),
    (0.712, 0.214),
    (0.758, 0.216),
    (0.792, 0.172),
    (0.798, 0.092),
    (0.786, -0.004),
    (0.766, -0.098),
    (0.738, -0.178),
    (0.700, -0.224),
    (0.662, -0.212),
]

_EAR_INNER_RIGHT = [
    (0.710, 0.140),
    (0.746, 0.130),
    (0.754, 0.052),
    (0.740, -0.042),
    (0.716, -0.118),
    (0.692, -0.138),
]

_NECK_RIGHT = [
    (0.390, -0.795),
    (0.365, -0.935),
    (0.378, -1.065),
    (0.430, -1.148),
]


def _chaikin_smooth(pts, iterations=2, closed=False):
    cur = list(pts)
    for _ in range(iterations):
        if len(cur) < 3:
            break
        nxt = []
        if closed:
            n = len(cur)
            for i in range(n):
                p0, p1 = cur[i], cur[(i + 1) % n]
                nxt.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
                nxt.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
        else:
            nxt.append(cur[0])
            for i in range(len(cur) - 1):
                p0, p1 = cur[i], cur[i + 1]
                nxt.append((0.75 * p0[0] + 0.25 * p1[0], 0.75 * p0[1] + 0.25 * p1[1]))
                nxt.append((0.25 * p0[0] + 0.75 * p1[0], 0.25 * p0[1] + 0.75 * p1[1]))
            nxt.append(cur[-1])
        cur = nxt
    return cur


def _to_board(cx, cy, pts_norm):
    return [(cx + x * HEAD_RX, cy + y * HEAD_RY) for x, y in pts_norm]


def _build_head_outline_loop(cx, cy):
    right_chain = _FACE_PROFILE_RIGHT[:10] + _EAR_PROFILE_RIGHT[1:-1] + _FACE_PROFILE_RIGHT[12:]
    left_chain = [(-x, y) for x, y in reversed(right_chain[1:-1])]
    smooth_norm = _chaikin_smooth(right_chain + left_chain, iterations=2, closed=True)
    pts = _to_board(cx, cy, smooth_norm)
    pts.append(pts[0])
    return pts


def _trim_outline(path,cy,zones):
    parts=[]
    segment=[]
    for pt in path:
        if any(lo<=pt[1]-cy<=hi for lo,hi in zones):
            if len(segment)>3:
                parts.append(segment)
            segment=[]
        else:
            segment.append(pt)
    if len(segment)>3:
        parts.append(segment)
    return parts

def _build_head_detail_polylines(cx, cy):
    """Subtle ear inner folds & neck lines (pure curves)."""
    lines = []
    ear_in = _chaikin_smooth(_EAR_INNER_RIGHT, iterations=1, closed=False)
    neck_r = _chaikin_smooth(_NECK_RIGHT, iterations=1, closed=False)
    for sign in (1.0, -1.0):
        lines.append([(cx + sign * x * HEAD_RX, cy + y * HEAD_RY) for x, y in ear_in])
        lines.append([(cx + sign * x * HEAD_RX, cy + y * HEAD_RY) for x, y in neck_r])
    return lines


def _build_eyebrow_shapes(cx, cy):
    """Sculpted tapered arched human eyebrow outlines (Left & Right) in board space."""
    # Right-of-center (character's Left brow, +x): inner thicker head -> high arch -> tapered outer tail
    upper_arch = [
        (4.2, 10.6),
        (6.4, 11.4),
        (9.6, 12.1),
        (13.2, 12.4),
        (16.6, 11.4),
        (19.6, 9.7),
    ]
    lower_arch = [
        (19.6, 9.7),
        (16.4, 10.3),
        (12.8, 10.8),
        (9.4, 10.3),
        (6.2, 9.6),
        (4.2, 9.2),
    ]
    spine = [
        (4.9, 9.9),
        (8.6, 10.9),
        (12.9, 11.6),
        (16.4, 10.9),
        (18.8, 9.9),
    ]
    u_sm = _chaikin_smooth(upper_arch, iterations=2, closed=False)
    l_sm = _chaikin_smooth(lower_arch, iterations=2, closed=False)
    s_sm = _chaikin_smooth(spine, iterations=1, closed=False)

    lines = []
    for sign in (-1.0, 1.0):
        # Closed tapered eyebrow silhouette (crisp inner head + crisp pointed outer tail)
        outline = [(cx + sign * x, cy + y) for x, y in u_sm]
        outline.extend((cx + sign * x, cy + y) for x, y in l_sm[1:])
        outline.append(outline[0])
        lines.append(outline)
        # Subtle inner brow spine accent
        lines.append([(cx + sign * x, cy + y) for x, y in s_sm])
    return lines


def _build_almond_eye_shapes(cx, cy, eye_x=EYE_CENTER_X, eye_y=EYE_CENTER_Y):
    """Sculpted human almond eyes (upper lid, lower lid, crease, lash wing, iris ring).

    Returns `(primary_lines, detail_lines)` so lid contours render thicker than crease/iris.
    """
    primary = []
    details = []

    # Local coordinates for character's LEFT eye (inner tear duct at -x, outer corner at +x)
    upper_lid_l = [
        (-4.75, -0.35),
        (-3.35, 1.35),
        (-1.10, 2.38),
        (1.45, 2.28),
        (3.55, 1.40),
        (4.90, 0.25),
    ]
    lower_lid_l = [
        (4.90, 0.25),
        (3.25, -1.45),
        (0.85, -2.18),
        (-1.55, -2.05),
        (-3.55, -1.35),
        (-4.75, -0.35),
    ]
    crease_l = [
        (-3.75, 1.75),
        (-1.45, 3.05),
        (1.35, 3.00),
        (3.65, 2.15),
        (4.55, 1.35),
    ]
    lash_wing_l = [
        (4.45, 0.55),
        (5.15, 0.65),
        (5.65, 1.05),
    ]

    u_sm = _chaikin_smooth(upper_lid_l, iterations=2, closed=False)
    lo_sm = _chaikin_smooth(lower_lid_l, iterations=2, closed=False)
    cr_sm = _chaikin_smooth(crease_l, iterations=2, closed=False)
    lw_sm = _chaikin_smooth(lash_wing_l, iterations=1, closed=False)

    for sign in (-1.0, 1.0):
        ex = cx + sign * eye_x
        ey = cy + eye_y
        primary.append([(ex + sign * x, ey + y) for x, y in u_sm])
        primary.append([(ex + sign * x, ey + y) for x, y in lo_sm])
        primary.append([(ex + sign * x, ey + y) for x, y in lw_sm])
        details.append([(ex + sign * x, ey + y) for x, y in cr_sm])
        # Iris reference ring inside the almond eye (clipped naturally to eye height)
        details.append(_circle_loop(ex, ey, 1.92, sides=24))

    return primary, details


def _build_center_eyes_frame(cx, cy, eye_y=EYE_CENTER_Y):
    """Sleek rounded binocular bridge frame for Center Both-Eyes control."""
    hw = BOX_HALF_CENTER_EYE_X
    hh = BOX_HALF_CENTER_EYE_Y
    r = 0.85
    pts = []
    corners = [
        (cx + hw - r, cy + eye_y + hh - r, 0.0, math.pi * 0.5),
        (cx - hw + r, cy + eye_y + hh - r, math.pi * 0.5, math.pi),
        (cx - hw + r, cy + eye_y - hh + r, math.pi, math.pi * 1.5),
        (cx + hw - r, cy + eye_y - hh + r, math.pi * 1.5, math.pi * 2.0),
    ]
    for ccx, ccy, a0, a1 in corners:
        for i in range(5):
            a = a0 + (a1 - a0) * (i / 4.0)
            pts.append((ccx + r * math.cos(a), ccy + r * math.sin(a)))
    pts.append(pts[0])
    # Subtle horizontal binocular bridge connectors toward both almond eyes
    bridge_l = [(cx + hw + 0.35, cy + eye_y), (cx + EYE_CENTER_X - 5.25, cy + eye_y)]
    bridge_r = [(cx - hw - 0.35, cy + eye_y), (cx - EYE_CENTER_X + 5.25, cy + eye_y)]
    return [pts], [bridge_l, bridge_r]


def _build_nose_cheek_shapes(cx, cy):
    """Sculpted nose bridge, nose tip + nostril wings, and soft cheekbone contour arcs."""
    lines = []
    # Delicate vertical nose bridge sides
    bridge_r = _chaikin_smooth([(1.05, -0.3), (0.95, -2.6), (1.25, -4.9)], iterations=1)
    for sign in (-1.0, 1.0):
        lines.append([(cx + sign * x, cy + y) for x, y in bridge_r])

    # Sculpted nose tip + curved nostril wings
    nose_tip = _chaikin_smooth([
        (-2.95, -6.2),
        (-3.25, -6.95),
        (-2.55, -7.55),
        (-1.45, -7.40),
        (-0.70, -7.80),
        (0.00, -7.92),
        (0.70, -7.80),
        (1.45, -7.40),
        (2.55, -7.55),
        (3.25, -6.95),
        (2.95, -6.2),
    ], iterations=1, closed=False)
    lines.append([(cx + x, cy + y) for x, y in nose_tip])

    # Soft cheekbone contour arcs
    cheek_arc = _chaikin_smooth([
        (15.2, -5.8),
        (17.4, -6.6),
        (18.8, -7.8),
        (19.3, -9.2),
    ], iterations=1, closed=False)
    for sign in (-1.0, 1.0):
        lines.append([(cx + sign * x, cy + y) for x, y in cheek_arc])
    return lines


def _build_lips_shapes(cx, cy, mouth_y=MOUTH_CENTER_Y):
    """Sculpted realistic human lips with Cupid's bow, center seam, and full lower lip.

    Returns `(primary_lines, detail_lines)`.
    """
    my = cy + mouth_y

    # Upper lip vermilion border with crisp Cupid's bow peaks and central philtrum dip
    upper_r = _chaikin_smooth([
        (-8.40, 0.00),
        (-6.30, 1.28),
        (-3.90, 2.55),
        (-2.15, 3.22),
        (-1.55, 3.18),
        (0.00, 2.38),
    ], iterations=1, closed=False)
    upper_l = [(-x, y) for x, y in reversed(upper_r[:-1])]
    upper_lip = [(cx + x, my + y) for x, y in (upper_r + upper_l)]

    # Lower lip full rounded cushion
    lower_lip_raw = _chaikin_smooth([
        (-8.40, 0.00),
        (-6.50, -1.78),
        (-3.80, -3.22),
        (-1.60, -3.66),
        (0.00, -3.75),
        (1.60, -3.66),
        (3.80, -3.22),
        (6.50, -1.78),
        (8.40, 0.00),
    ], iterations=2, closed=False)
    lower_lip = [(cx + x, my + y) for x, y in lower_lip_raw]

    # Natural central lip parting line (gentle bow + subtle central tubercle dip)
    seam_raw = _chaikin_smooth([
        (-8.05, 0.00),
        (-5.20, 0.30),
        (-2.30, 0.16),
        (0.00, -0.34),
        (2.30, 0.16),
        (5.20, 0.30),
        (8.05, 0.00),
    ], iterations=1, closed=False)
    seam = [(cx + x, my + y) for x, y in seam_raw]

    # Subtle lower-lip reflection highlight arc
    highlight = _chaikin_smooth([(-2.8, -2.55), (0.0, -2.82), (2.8, -2.55)], iterations=1, closed=False)
    highlight_pts = [(cx + x, my + y) for x, y in highlight]

    return [upper_lip, lower_lip], [seam, highlight_pts]


def _build_subtle_guides(cx, cy):
    """Minimal central alignment axis hints."""
    return [
        [(cx, cy + 31.8), (cx, cy + 29.6)],
        [(cx, cy - 34.0), (cx, cy - 35.8)],
    ]


# --- Vector Curve Text ---------------------------------------------------------------
def _clean_text(text):
    s = str(text or "").upper()
    return "".join(ch if ch in GLYPHS else "?" for ch in s)


def text_width(text, cap):
    s = _clean_text(text)
    unit = cap / 6.0
    return max(0.0, len(s) * _ADV * unit - 1.6 * unit)


def text_polylines(text, x, y, cap, align="left", max_width=None):
    """Return list of 2D polylines forming single-stroke vector curve text."""
    s = _clean_text(text)
    if max_width:
        w = text_width(s, cap)
        if w > max_width > 0:
            cap = cap * max_width / w
    unit = cap / 6.0
    width = text_width(s, cap)
    if align == "center":
        x -= width * 0.5
    elif align == "right":
        x -= width
    lines = []
    for i, ch in enumerate(s):
        ox = x + i * _ADV * unit
        for stroke in GLYPHS.get(ch, []):
            pts = [(ox + gx * unit, y + gy * unit) for gx, gy in stroke]
            if len(pts) >= 2:
                lines.append(pts)
    return lines, width


def _rect_loop(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def _circle_loop(cx, cy, r, sides=18):
    pts = [(cx + r * math.cos(2.0 * math.pi * i / sides), cy + r * math.sin(2.0 * math.pi * i / sides))
           for i in range(sides)]
    pts.append(pts[0])
    return pts


def _diamond_loop(cx, cy, rx, ry):
    return [(cx, cy + ry), (cx + rx, cy), (cx, cy - ry), (cx - rx, cy), (cx, cy + ry)]


# --- Decorative Selection Guard & Utility Cleanup ------------------------------------
def _strip_deco_from_selection():
    """Remove non-selectable decorative face-board artwork if clicked or marquee-selected."""
    try:
        sel = cmds.ls(selection=True, long=True) or []
        if not sel:
            return
        keep = []
        changed = False
        for node in sel:
            if cmds.objExists(node) and cmds.attributeQuery(_DECO_TAG, node=node, exists=True):
                changed = True
            else:
                keep.append(node)
        if changed:
            if keep:
                cmds.select(keep, replace=True)
            else:
                cmds.select(clear=True)
    except Exception:
        pass


def _ensure_deco_selection_guard():
    """Register one lightweight Maya SelectionChanged job so colored artwork stays unpickable."""
    try:
        jid = _GUARD_JOB.get("id")
        if jid is not None and cmds.scriptJob(exists=jid):
            return jid
        jid = cmds.scriptJob(event=["SelectionChanged", _strip_deco_from_selection], protected=False)
        _GUARD_JOB["id"] = jid
        return jid
    except Exception:
        return None


def _tag_util(node):
    try:
        if not cmds.attributeQuery(_UTIL_TAG, node=node, exists=True):
            cmds.addAttr(node, longName=_UTIL_TAG, attributeType="bool", defaultValue=True)
    except Exception:
        pass
    return node


def cleanup_joint_brow_drivers(keep=()):
    """Disconnect & delete face-board joint-brow driver nodes and restore joint rest translates.

    Drivers of the joints in `keep` (long names, the bones of other characters) stay."""
    nodes = [n for n in nodes_with_attr(_JOINT_BROW_UTIL_TAG) if cmds.objExists(n)]
    if keep and nodes:
        tagged, busy = set(nodes), set()
        todo = [n for n in nodes if set(cmds.ls(cmds.listConnections(
            n, source=False, destination=True, type="joint") or [], long=True) or []) & set(keep)]
        while todo:
            n = todo.pop()
            if n not in busy:
                busy.add(n)
                todo += [x for x in cmds.listConnections(n, source=True, destination=False) or [] if x in tagged]
        nodes = [n for n in nodes if n not in busy]
    restored_joints = set()
    for node in nodes:
        for dst in cmds.listConnections(node, source=False, destination=True, plugs=True) or []:
            dst_node = dst.split(".")[0]
            if cmds.objExists(dst_node) and cmds.nodeType(dst_node) == "joint":
                restored_joints.add(dst_node)
            try:
                src = cmds.connectionInfo(dst, sourceFromDestination=True)
                if src:
                    cmds.disconnectAttr(src, dst)
            except Exception:
                pass
    dead = [n for n in nodes if cmds.objExists(n) and not cmds.referenceQuery(n, isNodeReferenced=True)]
    if dead:
        try:
            cmds.delete(dead)
        except Exception:
            pass
    for j in restored_joints:
        if cmds.objExists(j) and cmds.attributeQuery("rtBrowRestTranslate", node=j, exists=True):
            try:
                rest = cmds.getAttr(j + ".rtBrowRestTranslate")[0]
                for ax, val in zip("XYZ", rest):
                    plug = "{}.translate{}".format(j, ax)
                    if not cmds.getAttr(plug, lock=True) and not cmds.listConnections(plug, source=True, destination=False):
                        cmds.setAttr(plug, float(val))
            except Exception:
                pass
    return len(dead)


def cleanup_unused_board_utils():
    """Delete any orphaned face-board DG utility nodes left after removing an old board."""
    candidates=set(nodes_with_attr(_UTIL_TAG))
    # Walk backwards from any surviving external consumer. Delete only tagged orphans.
    upstream={}
    live=set()
    for node in candidates:
        for dst in cmds.listConnections(node,source=False,destination=True) or []:
            if dst not in candidates:
                live.add(node)
            else:
                upstream.setdefault(dst,set()).add(node)
    queue=list(live)
    while queue:
        for node in upstream.get(queue.pop(),()):
            if node not in live:
                live.add(node)
                queue.append(node)
    dead=[n for n in candidates-live if not cmds.referenceQuery(n,isNodeReferenced=True)]
    if dead:
        cmds.delete(dead)
    return len(dead)


def cleanup_unused_board_shaders():
    """Remove any legacy polygon-board surfaceShaders left from older versions."""
    removed = 0
    for sg in cmds.ls(type="shadingEngine") or []:
        if not cmds.attributeQuery(_SHADER_TAG, node=sg, exists=True):
            continue
        if cmds.sets(sg, q=True):
            continue
        shaders = cmds.listConnections(sg + ".surfaceShader", source=True, destination=False) or []
        try:
            cmds.delete([sg] + shaders)
            removed += 1
        except Exception:
            pass
    return removed


def _add_curve_shapes(parent_xform, polylines, z, rgb, width=1.4, display_type=0, mode_plug=None):
    """Create degree-1 NURBS curve shapes directly under `parent_xform`.

    display_type:
      0 = Normal (renders full vivid overrideColorRGB in Viewport 2.0)
      1 = Template (calm non-selectable light-grey architectural line)
    """
    if not polylines:
        return []
    created = []
    for pts in polylines:
        if len(pts) < 2:
            continue
        n = len(pts)
        shape = cmds.createNode("nurbsCurve", parent=parent_xform, skipSelect=True)
        shape_path = cmds.ls(shape, long=True)[0]
        cvs = [(float(p[0]), float(p[1]), float(z)) for p in pts]
        cmds.setAttr(shape_path + ".cached", 1, n - 1, 0, False, 3, list(range(n)), n, n, *cvs, type="nurbsCurve")
        cmds.setAttr(shape_path + ".overrideEnabled", 1)
        cmds.setAttr(shape_path + ".overrideRGBColors", 1)
        cmds.setAttr(shape_path + ".overrideColorRGB", rgb[0], rgb[1], rgb[2])
        if mode_plug:
            try:
                cmds.connectAttr(mode_plug, shape_path + ".overrideDisplayType", force=True)
            except Exception:
                cmds.setAttr(shape_path + ".overrideDisplayType", int(display_type))
        elif display_type:
            cmds.setAttr(shape_path + ".overrideDisplayType", int(display_type))
        try:
            cmds.setAttr(shape_path + ".lineWidth", float(width))
        except Exception:
            pass
        created.append(shape_path)
    return created


def _deco_curves(name, parent, polylines, z, rgb, width=1.4, display_type=0, mode_plug=None):
    """Create one transform holding decorative NURBS curve shapes (tagged non-selectable)."""
    if not polylines:
        return None
    xf = cmds.createNode("transform", name=unique_name(name), parent=parent)
    xf = cmds.ls(xf, long=True)[0]
    try:
        cmds.addAttr(xf, longName=_DECO_TAG, attributeType="bool", defaultValue=True)
    except Exception:
        pass
    _add_curve_shapes(xf, polylines, z, rgb, width=width, display_type=display_type, mode_plug=mode_plug)
    lock_hide(xf)
    return xf


def _make_knob_ctrl(name, parent, z=0.18, style="dot"):
    """Create a selectable brilliant-gold pure NURBS knob (`dot`, `iris`, or `lip`)."""
    knob = cmds.createNode("transform", name=unique_name(name), parent=parent)
    knob = cmds.ls(knob, long=True)[0]
    if style == "iris":
        outer = _circle_loop(0.0, 0.0, 0.84, sides=20)
        pupil = _circle_loop(0.0, 0.0, 0.36, sides=12)
        cr = 0.24
        cross = [[(-cr, 0.0), (cr, 0.0)], [(0.0, -cr), (0.0, cr)]]
        _add_curve_shapes(knob, [outer], z, COL_KNOB, width=2.8, display_type=0)
        _add_curve_shapes(knob, [pupil] + cross, z + 0.02, COL_KNOB_INNER, width=2.0, display_type=0)
    elif style == "lip":
        outer = _diamond_loop(0.0, 0.0, 0.96, 0.70)
        inner = _circle_loop(0.0, 0.0, 0.30, sides=12)
        _add_curve_shapes(knob, [outer], z, COL_KNOB, width=2.8, display_type=0)
        _add_curve_shapes(knob, [inner], z + 0.02, COL_KNOB_INNER, width=2.0, display_type=0)
    else:
        outer = _circle_loop(0.0, 0.0, KNOB_R, sides=18)
        inner = _circle_loop(0.0, 0.0, KNOB_R * 0.42, sides=12)
        cr = KNOB_R * 0.32
        cross = [[(-cr, 0.0), (cr, 0.0)], [(0.0, -cr), (0.0, cr)]]
        _add_curve_shapes(knob, [outer], z, COL_KNOB, width=2.6, display_type=0)
        _add_curve_shapes(knob, [inner] + cross, z + 0.02, COL_KNOB_INNER, width=1.9, display_type=0)
    return knob


# --- Morph Classification & Semantic Helpers -----------------------------------------
_TEETH_TONGUE_KEYS = (
    "haue", "hashita", "teeth", "tooth", "fang", "bero", "tongue", "pero",
    "歯", "舌", "牙", "ぺろ", "吐舌", "혀", "이빨",
)
_NOSE_CHEEK_KEYS = (
    "nose", "hana", "sneer", "nostril", "cheek", "hoho", "tere", "blush", "puff", "puku",
    "鼻", "頬", "照れ", "赤面", "ぷく", "脸红", "鼓腮", "볼", "홍조", "코찡",
)

# Explicit AI-plan placement (facial_ai): {target: region} / {target: "L"|"R"|"C"} while a board builds.
_PLAN_OVERRIDE = {"region": {}, "side": {}}


_SEATS = {}  # {target: face_plan.Seat} while a measured board builds


def set_plan_override(region=None, side=None):
    _PLAN_OVERRIDE["region"] = dict(region or {})
    _PLAN_OVERRIDE["side"] = dict(side or {})


def _board_region(target, friendly, base_classify, jp_hint=""):
    if target in _PLAN_OVERRIDE["region"]:
        return _PLAN_OVERRIDE["region"][target]
    base = base_classify(target)
    if base in ("Brow", "Eye", "NoseCheek", "Mouth", "TeethTongue"):
        return base
    low = (target or "").lower().strip()
    fl = (friendly or "").lower().strip()
    combined = " ".join(x for x in (low, (jp_hint or "").lower(), fl) if x)
    if any(k in combined for k in _TEETH_TONGUE_KEYS):
        return "TeethTongue"
    if any(k in combined for k in _NOSE_CHEEK_KEYS):
        return "NoseCheek"
    return base if base in ("Brow", "Eye", "NoseCheek", "Mouth", "TeethTongue", "Other") else "Other"


def _side_of(target, friendly, jp_hint=""):
    if target in _PLAN_OVERRIDE["side"]:
        return _PLAN_OVERRIDE["side"][target]
    raw = (target or "").strip()
    jp = (jp_hint or "").strip()
    low = raw.lower().replace(".", "_").replace("-", "_")
    f = (friendly or "").lower().replace(".", "_").replace("-", "_")

    # Explicit Right indicators (guarded so standalone Korean vowel '우' stays Center!)
    kr_right = (
        "오른쪽" in raw or "우측" in raw
        or (len(raw) >= 2 and (raw.endswith("우") or raw.startswith("우_")))
    )
    kr_left = (
        "왼쪽" in raw or "좌측" in raw
        or (len(raw) >= 2 and (raw.endswith("좌") or raw.startswith("좌_")))
    )

    if (
        "migi" in low or "右" in raw or "右" in jp or kr_right
        or f.endswith("_r") or low.endswith("_r") or low.startswith("r_")
        or "_r_" in low or "_right" in low or low.endswith("right") or f.endswith("right")
        or low.startswith("right_") or re.search(r"[a-z]R$", raw)
    ):
        return "R"
    if (
        "hidari" in low or "左" in raw or "左" in jp or kr_left
        or f.endswith("_l") or low.endswith("_l") or low.startswith("l_")
        or "_l_" in low or "_left" in low or low.endswith("left") or f.endswith("left")
        or low.startswith("left_") or re.search(r"[a-z]L$", raw)
    ):
        return "L"
    if low.startswith(("uinku", "wink", "ウィンク", "ｳｨﾝｸ", "윙크")) or jp.startswith(("ウィンク", "ｳｨﾝｸ")):
        return "L"
    return "C"


def _norm_key(target, friendly):
    return re.sub(r"[^a-z0-9]", "", (friendly or target or "").lower())


def _pair_key(target, friendly):
    k = (friendly or target or "").lower()
    for tok in ("hidari", "migi", "_l", "_r", "left", "right", "左", "右"):
        k = k.replace(tok, "")
    return re.sub(r"[^a-z0-9]", "", k)


def _pop_match(pool, label_of, predicates):
    """Pop the first target in `pool` whose normalized friendly/raw key matches any predicate."""
    for pred in predicates:
        for i, t in enumerate(pool):
            nk = _norm_key(t, label_of(t))
            rk = re.sub(r"[^a-z0-9]", "", (t or "").lower())
            if pred(nk, rk):
                return pool.pop(i)
    return None


def _node_label(label_of, target):
    """Name for the nodes of a handle: the label with its side, FaceCtrl_Wink_L."""
    seat = _SEATS.get(target)
    if seat is None:
        return label_of(target)
    return seat.label + ("_" + seat.side if seat.side in ("L", "R") else "")


def _short_label(label_of, target, max_len=11):
    lbl = _clean_text(label_of(target))
    if len(lbl) <= max_len:
        return lbl
    if lbl.endswith(("_R", "_L")) and max_len >= 4:
        return lbl[: max_len - 2] + lbl[-2:]
    return lbl[:max_len]


# --- Rig Wiring Primitives (1D Directional / 1D Bidirectional / 2D Anatomical Joystick)
def _wire_axis_single(knob, axis, rail_len, target, master_plug, initial, label_base):
    """Wire one knob axis (`X` or `Y`) with signed `rail_len` to `master_plug`."""
    plug_attr = "translate" + axis
    md = _tag_util(cmds.createNode("multiplyDivide", name=unique_name("facMap_" + label_base)))
    cmds.setAttr(md + ".operation", 2)  # Divide
    cmds.setAttr(md + ".input2X", float(rail_len))
    cmds.connectAttr("{}.{}".format(knob, plug_attr), md + ".input1X", force=True)
    cmds.connectAttr(md + ".outputX", master_plug, force=True)
    cmds.setAttr("{}.{}".format(knob, plug_attr), float(initial) * float(rail_len))
    return md + ".outputX"


def _wire_axis_bipolar(knob, axis, half_len, pos_target, pos_plug, pos_init, neg_target, neg_plug, neg_init, base):
    """Wire one knob axis (`X` or `Y`) in `[-half_len, +half_len]` to opposing pos/neg morphs."""
    plug_attr = "{}.translate{}".format(knob, axis)
    c_pos = _tag_util(cmds.createNode("clamp", name=unique_name("facClampPos_" + base)))
    cmds.setAttr(c_pos + ".minR", 0.0)
    cmds.setAttr(c_pos + ".maxR", float(half_len))
    cmds.connectAttr(plug_attr, c_pos + ".inputR", force=True)
    md_pos = _tag_util(cmds.createNode("multiplyDivide", name=unique_name("facMapPos_" + base)))
    cmds.setAttr(md_pos + ".operation", 2)
    cmds.setAttr(md_pos + ".input2X", float(half_len))
    cmds.connectAttr(c_pos + ".outputR", md_pos + ".input1X", force=True)
    cmds.connectAttr(md_pos + ".outputX", pos_plug, force=True)

    c_neg = _tag_util(cmds.createNode("clamp", name=unique_name("facClampNeg_" + base)))
    cmds.setAttr(c_neg + ".minR", -float(half_len))
    cmds.setAttr(c_neg + ".maxR", 0.0)
    cmds.connectAttr(plug_attr, c_neg + ".inputR", force=True)
    md_neg = _tag_util(cmds.createNode("multiplyDivide", name=unique_name("facMapNeg_" + base)))
    cmds.setAttr(md_neg + ".operation", 2)
    cmds.setAttr(md_neg + ".input2X", -float(half_len))
    cmds.connectAttr(c_neg + ".outputR", md_neg + ".input1X", force=True)
    cmds.connectAttr(md_neg + ".outputX", neg_plug, force=True)

    init_pos = (float(pos_init) - float(neg_init)) * float(half_len)
    cmds.setAttr(plug_attr, max(-float(half_len), min(float(half_len), init_pos)))
    return md_pos + ".outputX", md_neg + ".outputX"


def _normalize_box_closing_axes(raw_map, closing_keys, attr_map, bindings, name_tag):
    """Prevent 2D Eye diagonal corner drags from summing closing morphs past 1.0 (100%)."""
    entries = []
    for key in closing_keys:
        t = bindings.get(key)
        raw_plug = raw_map.get(key)
        if t and raw_plug and t in attr_map:
            entries.append((key, t, raw_plug, attr_map[t]))
    _never_above_one(entries, name_tag)


def _never_above_one(entries, name_tag):
    """[(key, morph, raw plug, master plug)]: together at most 1."""
    if len(entries) < 2:
        return

    pma = _tag_util(cmds.createNode("plusMinusAverage", name=unique_name("facNormSum_" + name_tag)))
    for i, (_k, _t, raw_plug, _mp) in enumerate(entries):
        cmds.connectAttr(raw_plug, "{}.input1D[{}]".format(pma, i), force=True)

    denom = _tag_util(cmds.createNode("clamp", name=unique_name("facNormDenom_" + name_tag)))
    cmds.setAttr(denom + ".minR", 1.0)
    cmds.setAttr(denom + ".maxR", 1.0e6)
    cmds.connectAttr(pma + ".output1D", denom + ".inputR", force=True)

    for key, _t, raw_plug, master_plug in entries:
        div = _tag_util(cmds.createNode("multiplyDivide", name=unique_name("facNormOut_{}_{}".format(name_tag, key))))
        cmds.addAttr(div, longName=_NORM_PASS_TAG, attributeType="bool", defaultValue=True)
        cmds.setAttr(div + ".operation", 2)
        cmds.connectAttr(raw_plug, div + ".input1X", force=True)
        cmds.connectAttr(denom + ".outputR", div + ".input2X", force=True)
        cmds.connectAttr(div + ".outputX", master_plug, force=True)


def _lock_unused_attrs(knob, free_axes):
    keep = set("t" + a.lower() for a in free_axes)
    for attr in ("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz", "v"):
        if attr in keep:
            continue
        try:
            cmds.setAttr("{}.{}".format(knob, attr), lock=True, keyable=False, channelBox=False)
        except Exception:
            pass


def _build_1d_slider(
    target,
    x0,
    y0,
    angle_deg,
    rail_len,
    sliders_parent,
    track_lines,
    label_lines,
    label_of,
    initial,
    master_plug,
    label_pos="tip",
    label_offset=0.95,
    label_align=None,
    label_cap=LABEL_CAP_SM,
    max_label_w=6.8,
):
    """Build a pure-curve 1D directional slider starting at (x0, y0) pointing along `angle_deg`."""
    rad = math.radians(angle_deg)
    dx, dy = math.cos(rad), math.sin(rad)
    nx, ny = -dy, dx
    x1, y1 = x0 + dx * rail_len, y0 + dy * rail_len

    # Track rail + crisp start/end cap ticks
    tk = 0.36
    track_lines.append([(x0, y0), (x1, y1)])
    track_lines.append([(x0 - nx * tk, y0 - ny * tk), (x0 + nx * tk, y0 + ny * tk)])
    track_lines.append([(x1 - nx * tk, y1 - ny * tk), (x1 + nx * tk, y1 + ny * tk)])

    # Horizontal readable label
    lbl = _short_label(label_of, target, max_len=11)
    if label_pos == "none":
        lbl = ""
    elif label_pos == "above_track":
        lx = x0
        ly = y0 + label_offset
        align = label_align or "left"
    elif label_pos == "above_mid":
        lx = (x0 + x1) * 0.5
        ly = max(y0, y1) + label_offset
        align = label_align or "center"
    elif label_pos == "below_mid":
        lx = (x0 + x1) * 0.5
        ly = min(y0, y1) - label_offset - label_cap
        align = label_align or "center"
    elif label_pos == "start":
        lx = x0 - dx * label_offset
        ly = y0 - dy * label_offset - label_cap * 0.45
        if abs(dx) < 0.30:
            align = label_align or "center"
            ly = (y0 - label_offset - label_cap) if dy > 0 else (y0 + label_offset)
        else:
            align = label_align or ("right" if dx > 0 else "left")
    else:  # "tip"
        lx = x1 + dx * label_offset
        ly = y1 + dy * label_offset - label_cap * 0.45
        if abs(dx) < 0.30:
            align = label_align or "center"
            ly = (y1 + label_offset * 0.72) if dy > 0 else (y1 - label_offset * 0.72 - label_cap)
        else:
            align = label_align or ("left" if dx > 0 else "right")

    if lbl and label_lines is not None:
        l_polys, _w = text_polylines(lbl, lx, ly, label_cap, align=align, max_width=max_label_w)
        label_lines.extend(l_polys)

    base = re.sub(r"[^A-Za-z0-9_]", "_", _node_label(label_of, target) or "Morph")
    slot = cmds.ls(cmds.createNode("transform", name=unique_name("FaceSlot_" + base), parent=sliders_parent), long=True)[0]
    cmds.setAttr(slot + ".translate", x0, y0, 0.0)

    ang_mod = angle_deg % 360.0
    if abs(ang_mod - 0.0) < 1e-3 or abs(ang_mod - 360.0) < 1e-3:
        axis, signed_len, lo, hi = "X", rail_len, 0.0, rail_len
    elif abs(ang_mod - 180.0) < 1e-3:
        axis, signed_len, lo, hi = "X", -rail_len, -rail_len, 0.0
    elif abs(ang_mod - 90.0) < 1e-3:
        axis, signed_len, lo, hi = "Y", rail_len, 0.0, rail_len
    elif abs(ang_mod - 270.0) < 1e-3:
        axis, signed_len, lo, hi = "Y", -rail_len, -rail_len, 0.0
    else:
        cmds.setAttr(slot + ".rotateZ", angle_deg)
        axis, signed_len, lo, hi = "X", rail_len, 0.0, rail_len
    lock_hide(slot)

    knob = _make_knob_ctrl("FaceCtrl_" + base, slot, style="dot")
    _wire_axis_single(knob, axis, signed_len, target, master_plug, initial, base)
    if axis == "X":
        cmds.transformLimits(knob, tx=(lo, hi), etx=(True, True))
    else:
        cmds.transformLimits(knob, ty=(lo, hi), ety=(True, True))
    _lock_unused_attrs(knob, [axis])
    cmds.addAttr(knob, longName="rtRailWidth", attributeType="double", defaultValue=signed_len)
    cmds.addAttr(knob, longName="rtMorphTarget", dataType="string")
    cmds.setAttr(knob + ".rtMorphTarget", target, type="string")
    cmds.addAttr(knob, longName="rtRailAxis", dataType="string")
    cmds.setAttr(knob + ".rtRailAxis", axis, type="string")
    return knob


def _build_bipolar_1d_slider(
    pos_target,
    neg_target,
    cx,
    cy,
    axis,
    half_len,
    sliders_parent,
    track_lines,
    label_lines,
    label_of,
    weight_snapshot,
    attr_map,
    max_label_w=6.2,
):
    """Build a bidirectional vertical or horizontal 1D track with center tick."""
    tk = 0.36
    if axis == "Y":
        track_lines.append([(cx, cy - half_len), (cx, cy + half_len)])
        for y in (cy - half_len, cy, cy + half_len):
            track_lines.append([(cx - tk, y), (cx + tk, y)])
        lp1, _ = text_polylines(_short_label(label_of, pos_target, 9), cx, cy + half_len + 0.72, LABEL_CAP_SM,
                                align="center", max_width=max_label_w)
        lp2, _ = text_polylines(_short_label(label_of, neg_target, 9), cx, cy - half_len - 0.72 - LABEL_CAP_SM,
                                LABEL_CAP_SM, align="center", max_width=max_label_w)
        label_lines.extend(lp1 + lp2)
    else:
        track_lines.append([(cx - half_len, cy), (cx + half_len, cy)])
        for x in (cx - half_len, cx, cx + half_len):
            track_lines.append([(x, cy - tk), (x, cy + tk)])
        lp1, _ = text_polylines(_short_label(label_of, pos_target, 9), cx + half_len + 0.65, cy - LABEL_CAP_SM * 0.45,
                                LABEL_CAP_SM, align="left", max_width=max_label_w)
        lp2, _ = text_polylines(_short_label(label_of, neg_target, 9), cx - half_len - 0.65, cy - LABEL_CAP_SM * 0.45,
                                LABEL_CAP_SM, align="right", max_width=max_label_w)
        label_lines.extend(lp1 + lp2)

    base = re.sub(r"[^A-Za-z0-9_]", "_", _node_label(label_of, pos_target) or "Bipolar")
    slot = cmds.ls(cmds.createNode("transform", name=unique_name("FaceSlot_" + base), parent=sliders_parent), long=True)[0]
    cmds.setAttr(slot + ".translate", cx, cy, 0.0)
    lock_hide(slot)

    knob = _make_knob_ctrl("FaceCtrl_" + base, slot, style="dot")
    _wire_axis_bipolar(
        knob, axis, half_len,
        pos_target, attr_map[pos_target], weight_snapshot.get(pos_target, 0.0),
        neg_target, attr_map[neg_target], weight_snapshot.get(neg_target, 0.0),
        base,
    )
    if axis == "X":
        cmds.transformLimits(knob, tx=(-half_len, half_len), etx=(True, True))
    else:
        cmds.transformLimits(knob, ty=(-half_len, half_len), ety=(True, True))
    _lock_unused_attrs(knob, [axis])
    cmds.addAttr(knob, longName="rtMorphTarget", dataType="string")
    cmds.setAttr(knob + ".rtMorphTarget", "{},{}".format(pos_target, neg_target), type="string")
    return knob


def _build_2d_control(
    name_tag,
    cx,
    cy,
    half_x,
    half_y,
    bindings,
    sliders_parent,
    guide_lines,
    label_lines,
    label_of,
    weight_snapshot,
    attr_map,
    knob_style="dot",
    label_top_offset=None,
    label_bot_offset=None,
    max_label_w=7.6,
    normalize_keys=None,
):
    """Build an anatomical 2D joystick control nested inside a sculpted Eye, Binocular, or Lip shape."""
    if not bindings:
        return None,[]
    pos_y = bindings.get("pos_y")
    neg_y = bindings.get("neg_y")
    pos_x = bindings.get("pos_x")
    neg_x = bindings.get("neg_x")

    # Subtle internal range ticks along active axes only (never obscures the anatomical outline!)
    tk = 0.28
    if pos_y or neg_y:
        y_lo = cy - half_y if neg_y else cy
        y_hi = cy + half_y if pos_y else cy
        guide_lines.append([(cx, y_lo), (cx, y_hi)])
        if pos_y:
            guide_lines.append([(cx - tk, y_hi), (cx + tk, y_hi)])
        if neg_y:
            guide_lines.append([(cx - tk, y_lo), (cx + tk, y_lo)])
    if pos_x or neg_x:
        x_lo = cx - half_x if neg_x else cx
        x_hi = cx + half_x if pos_x else cx
        guide_lines.append([(x_lo, cy), (x_hi, cy)])
        if pos_x:
            guide_lines.append([(x_hi, cy - tk), (x_hi, cy + tk)])
        if neg_x:
            guide_lines.append([(x_lo, cy - tk), (x_lo, cy + tk)])

    if not (pos_y or neg_y or pos_x or neg_x):
        guide_lines.append([(cx - 0.4, cy), (cx + 0.4, cy)])
        guide_lines.append([(cx, cy - 0.4), (cx, cy + 0.4)])
        return None, []

    cap = LABEL_CAP_SM
    top_off = label_top_offset if label_top_offset is not None else (half_y + 1.15)
    bot_off = label_bot_offset if label_bot_offset is not None else (half_y + 1.15)

    if pos_y:
        lp, _ = text_polylines(_short_label(label_of, pos_y, 9), cx, cy + top_off, cap,
                               align="center", max_width=max_label_w)
        label_lines.extend(lp)
    if neg_y:
        lp, _ = text_polylines(_short_label(label_of, neg_y, 9), cx, cy - bot_off - cap, cap,
                               align="center", max_width=max_label_w)
        label_lines.extend(lp)

    if pos_x and neg_x:
        tag = "{}/{}".format(_short_label(label_of, neg_x, 9), _short_label(label_of, pos_x, 9))
        y_lbl = cy + top_off + (cap + 0.46 if pos_y else 0.0)
        lp, _ = text_polylines(tag, cx, y_lbl, cap * 0.92, align="center", max_width=max_label_w * 1.25)
        label_lines.extend(lp)
    elif pos_x or neg_x:
        side_t = pos_x or neg_x
        y_lbl = (cy + top_off) if not pos_y else (cy + top_off + cap + 0.42)
        lp, _ = text_polylines(_short_label(label_of, side_t, 10), cx, y_lbl, cap * 0.92,
                               align="center", max_width=max_label_w)
        label_lines.extend(lp)

    slot = cmds.ls(cmds.createNode("transform", name=unique_name("FaceBoxSlot_" + name_tag), parent=sliders_parent), long=True)[0]
    cmds.setAttr(slot + ".translate", cx, cy, 0.0)
    lock_hide(slot)
    knob = _make_knob_ctrl("FaceCtrl_" + name_tag, slot, style=knob_style)

    free_axes = []
    bound = []
    raw_map = {}

    if pos_x and neg_x:
        raw_map["pos_x"], raw_map["neg_x"] = _wire_axis_bipolar(
            knob, "X", half_x,
            pos_x, attr_map[pos_x], weight_snapshot.get(pos_x, 0.0),
            neg_x, attr_map[neg_x], weight_snapshot.get(neg_x, 0.0),
            name_tag + "_X",
        )
        cmds.transformLimits(knob, tx=(-half_x, half_x), etx=(True, True))
        free_axes.append("X")
        bound.extend([pos_x, neg_x])
    elif pos_x:
        raw_map["pos_x"] = _wire_axis_single(
            knob, "X", half_x, pos_x, attr_map[pos_x], weight_snapshot.get(pos_x, 0.0), name_tag + "_PX"
        )
        cmds.transformLimits(knob, tx=(0.0, half_x), etx=(True, True))
        free_axes.append("X")
        bound.append(pos_x)
    elif neg_x:
        raw_map["neg_x"] = _wire_axis_single(
            knob, "X", -half_x, neg_x, attr_map[neg_x], weight_snapshot.get(neg_x, 0.0), name_tag + "_NX"
        )
        cmds.transformLimits(knob, tx=(-half_x, 0.0), etx=(True, True))
        free_axes.append("X")
        bound.append(neg_x)

    if pos_y and neg_y:
        raw_map["pos_y"], raw_map["neg_y"] = _wire_axis_bipolar(
            knob, "Y", half_y,
            pos_y, attr_map[pos_y], weight_snapshot.get(pos_y, 0.0),
            neg_y, attr_map[neg_y], weight_snapshot.get(neg_y, 0.0),
            name_tag + "_Y",
        )
        cmds.transformLimits(knob, ty=(-half_y, half_y), ety=(True, True))
        free_axes.append("Y")
        bound.extend([pos_y, neg_y])
    elif pos_y:
        raw_map["pos_y"] = _wire_axis_single(
            knob, "Y", half_y, pos_y, attr_map[pos_y], weight_snapshot.get(pos_y, 0.0), name_tag + "_PY"
        )
        cmds.transformLimits(knob, ty=(0.0, half_y), ety=(True, True))
        free_axes.append("Y")
        bound.append(pos_y)
    elif neg_y:
        raw_map["neg_y"] = _wire_axis_single(
            knob, "Y", -half_y, neg_y, attr_map[neg_y], weight_snapshot.get(neg_y, 0.0), name_tag + "_NY"
        )
        cmds.transformLimits(knob, ty=(-half_y, 0.0), ety=(True, True))
        free_axes.append("Y")
        bound.append(neg_y)

    if normalize_keys:
        _normalize_box_closing_axes(raw_map, normalize_keys, attr_map, bindings, name_tag)

    _lock_unused_attrs(knob, free_axes)
    cmds.addAttr(knob, longName="rtMorphTarget", dataType="string")
    cmds.setAttr(knob + ".rtMorphTarget", ",".join(bound), type="string")
    return knob, bound


# --- Semantic Layout Planner (pure Python, testable offline!) ------------------------
def _plan_measured(shown, seats, busy, profile, screen_left):
    """The layout of a measured face: everything next to the part it moves."""
    from .expressions import place
    around, inside = place(shown, seats, busy, profile, screen_left,
                           (HEAD_FRAME_W, HEAD_FRAME_TOP, HEAD_FRAME_BOT), MOUTH_CENTER_Y)
    keys = ("brow_actions", "r_eye_bind", "c_eye_bind", "l_eye_bind", "eye_temple_actions", "eye_sub_actions",
            "nose_actions", "m_bind", "lip_corner_actions", "vowel_dock_items", "jaw_chin_target", "aux_sections",
            "gaze_boxes", "lip_detail")
    plan = dict(zip(keys, inside))
    plan.update(head_cx=around["cx"], head_cy=around["cy"], eye_y=around["cy"] + EYE_CENTER_Y,
                mouth_cy=around["cy"] + MOUTH_CENTER_Y, aux_sections=[], aux_cols=0, aux_frame_w=0.0,
                aux_frame_h=0.0, around=around)
    return plan


def _build_around(plan, sliders, tracks, guide_lines, label_lines, head_lines, label_of, weights, attr_map):
    """Draw the controls around the head. Returns {target: knob}."""
    from .face_plan import EDGE, SLOT_W

    handles = {}
    around = plan["around"]
    for block in around["blocks"]:
        lines = tracks.get(block.part, tracks[""])
        title, _ = text_polylines(block.title, block.x + 0.9, block.y - 1.45, 0.80, max_width=block.w - 1.8)
        head_lines.extend(title)
        guide_lines.append([(block.x + 0.9, block.y - 1.95), (block.x + block.w - 1.1, block.y - 1.95)])
        for c in block.items:
            x0, x1, mid = c.x + 0.9, c.x + SLOT_W - 1.1, c.x + (SLOT_W - 0.2) * 0.5
            half = (x1 - x0) * 0.5

            def write(text, x, y, align, width, cap=LABEL_CAP_SM):
                polys, _w = text_polylines(text, x, y, cap, align=align, max_width=width)
                label_lines.extend(polys)

            if c.kind == "slider":
                t = c.bind["pos_x"]
                handles[t] = _build_1d_slider(
                    t, x0, c.y - 2.55, 0.0, x1 - x0, sliders, lines, label_lines, label_of, weights.get(t, 0.0),
                    attr_map[t], label_pos="above_track", label_offset=1.12, label_align="left",
                    label_cap=LABEL_CAP_SM, max_label_w=x1 - x0)
            elif c.kind == "pair":
                pos, neg = c.bind["pos_x"], c.bind["neg_x"]
                handles[pos] = handles[neg] = _build_bipolar_1d_slider(
                    pos, neg, mid, c.y - 2.55, "X", half, sliders, lines, [], label_of, weights, attr_map)
                if c.title:
                    write(c.title, mid, c.y - 1.43, "center", half * 1.05)
                room = half * (0.44 if c.title else 0.95)
                write(c.marks["neg_x"], x0, c.y - 1.43, "left", room)
                write(c.marks["pos_x"], x1, c.y - 1.43, "right", room)
            else:
                cy, hx, hy = c.y - 4.55, 2.0, 1.55
                first = next(iter(c.bind.values()))
                knob, bound = _build_2d_control(
                    re.sub(r"[^A-Za-z0-9_]", "_", c.title or _node_label(label_of, first)) + "_" + (
                        c.side if c.side in ("L", "R") else "Pad"),
                    mid, cy, hx, hy, c.bind, sliders, lines, [], label_of, weights, attr_map)
                for t in bound:
                    handles[t] = knob
                guide_lines.append(_rect_loop(mid - hx, cy - hy, mid + hx, cy + hy))
                write(c.title, mid, c.y - 1.2, "center", x1 - x0)
                for axis, x, y, align in (("pos_y", mid, cy + hy + 0.45, "center"),
                                          ("neg_y", mid, cy - hy - 1.0, "center"),
                                          ("pos_x", mid + hx + 0.85, cy - 0.3, "left"),
                                          ("neg_x", mid - hx - 0.85, cy - 0.3, "right")):
                    if axis in c.bind:
                        write(c.marks[axis], x, y, align, 2.3, 0.62)
    if around["wing"]:
        for x in (around["wing"], around["width"] - around["wing"]):
            guide_lines.append([(x, -around["top"] - EDGE), (x, -around["height"] + around["bottom"] + EDGE)])
    return handles


def _plan_board_layout(shown, classify, label_of, animated_targets=None, morph_meta=None, roles=None, profile="Classic"):
    """Compute exact anatomical coordinates for every morph in head-local coordinates."""
    animated_targets = set(animated_targets or ())
    morph_meta = morph_meta or {}

    def _jp(t):
        m = morph_meta.get(t)
        return m.get("jp", "") if isinstance(m, dict) else ""

    def _can_pair(t_pos, t_neg):
        return bool(t_pos and t_neg and not (t_pos in animated_targets and t_neg in animated_targets))

    grouped = {k: [] for k in ("Brow", "Eye", "NoseCheek", "Mouth", "TeethTongue", "Other")}
    for t in shown:
        grouped[_board_region(t, label_of(t), classify, jp_hint=_jp(t))].append(t)

    head_cx = HEAD_FRAME_HALF_W
    head_cy = -HEAD_FRAME_TOP

    brows_pool = list(grouped["Brow"])
    eyes_pool = list(grouped["Eye"])
    nose_pool = list(grouped["NoseCheek"])
    mouth_pool = list(grouped["Mouth"])

    # =================================================================================
    # 1) BROWS: Sculpted Arch Slots (Inner / Mid / Outer) + Center Glabella + Forehead
    # =================================================================================
    # Slots sit cleanly above the sculpted eyebrows (which rise to y = +12.4)
    brow_slots_primary = [
        (-16.6, 13.0, 98.0),   # 0: Outer R
        (-11.0, 13.8, 93.0),   # 1: Mid R (Arch Peak)
        (-5.2, 13.2, 90.0),    # 2: Inner R
        (5.2, 13.2, 90.0),     # 3: Inner L
        (11.0, 13.8, 87.0),    # 4: Mid L (Arch Peak)
        (16.6, 13.0, 82.0),    # 5: Outer L
    ]
    brow_actions = []  # ("1d", t, x, y, ang, len) or ("bipolar", tp, tn, x, y, axis, half)
    brow_overflow = []
    used_brow_idx = set()
    glabella_used = False

    # Center BrowUp / BrowDn bipolar at Glabella (0.0, +16.4)
    b_up_c = _pop_match(brows_pool, label_of, [
        lambda nk, rk: (nk in ("browup", "ue") or rk == "ue") and not nk.endswith(("l", "r")),
    ])
    b_dn_c = _pop_match(brows_pool, label_of, [
        lambda nk, rk: (nk in ("browdn", "browdown", "shita") or rk == "shita") and not nk.endswith(("l", "r")),
    ])
    if _can_pair(b_up_c, b_dn_c):
        brow_actions.append(("bipolar", b_up_c, b_dn_c, head_cx, head_cy + 16.4, "Y", 2.7))
        glabella_used = True
    else:
        if b_up_c:
            brows_pool.insert(0, b_up_c)
        if b_dn_c:
            brows_pool.insert(0, b_dn_c)

    b_r = [t for t in brows_pool if _side_of(t, label_of(t), _jp(t)) == "R"]
    b_l = [t for t in brows_pool if _side_of(t, label_of(t), _jp(t)) == "L"]
    b_c = [t for t in brows_pool if _side_of(t, label_of(t), _jp(t)) == "C"]

    # Check side-specific Up/Dn bipolar pairs (e.g. BrowUp_R + BrowDn_R -> Mid Arch bipolar!)
    for side_pool, mid_idx, mx in ((b_r, 1, -11.0), (b_l, 4, 11.0)):
        s_up = _pop_match(side_pool, label_of, [
            lambda nk, rk: ("browup" in nk or "mayuue" in rk) and "in" not in nk and "out" not in nk,
        ])
        s_dn = _pop_match(side_pool, label_of, [
            lambda nk, rk: ("browdn" in nk or "browdown" in nk or "mayushita" in rk) and "in" not in nk and "out" not in nk,
        ])
        if _can_pair(s_up, s_dn):
            brow_actions.append(("bipolar", s_up, s_dn, head_cx + mx, head_cy + 16.2, "Y", 2.6))
            used_brow_idx.add(mid_idx)
        else:
            if s_up:
                side_pool.insert(0, s_up)
            if s_dn:
                side_pool.insert(0, s_dn)

    def _brow_zone_pref(t):
        nk = _norm_key(t, label_of(t))
        rk = re.sub(r"[^a-z0-9]", "", (t or "").lower())
        if any(k in nk or k in rk for k in ("out", "outer", "tail")):
            return "outer"
        if any(k in nk or k in rk for k in ("in", "inner", "ang", "sad", "komar", "ikar", "furrow")):
            return "inner"
        return "mid"

    def _place_side_brows(side_list, slot_map):
        rem = []
        for t in side_list:
            pref = _brow_zone_pref(t)
            order = {
                "inner": [slot_map["inner"], slot_map["mid"], slot_map["outer"]],
                "mid": [slot_map["mid"], slot_map["outer"], slot_map["inner"]],
                "outer": [slot_map["outer"], slot_map["mid"], slot_map["inner"]],
            }[pref]
            picked = next((idx for idx in order if idx not in used_brow_idx), None)
            if picked is not None:
                x, y, ang = brow_slots_primary[picked]
                brow_actions.append(("1d", t, head_cx + x, head_cy + y, ang, BROW_RAIL_LEN))
                used_brow_idx.add(picked)
            else:
                rem.append(t)
        return rem

    b_r_rem = _place_side_brows(b_r, {"outer": 0, "mid": 1, "inner": 2})
    b_l_rem = _place_side_brows(b_l, {"inner": 3, "mid": 4, "outer": 5})

    # If Glabella center is free and we have BrowInUp or an odd center brow count, anchor it symmetrically at x=0!
    if not glabella_used and b_c:
        b_in_c = _pop_match(b_c, label_of, [
            lambda nk, rk: "inup" in nk or "inner" in nk or "glabella" in nk,
        ])
        if b_in_c is None and len(b_c) % 2 == 1:
            b_in_c = b_c.pop(0)
        if b_in_c:
            brow_actions.append(("1d", b_in_c, head_cx, head_cy + 13.4, 90.0, BROW_RAIL_LEN))
            glabella_used = True

    # Place remaining center brows symmetrically in free primary slots
    rem_brows = b_c + b_r_rem + b_l_rem
    free_primary = [i for i in (2, 3, 1, 4, 0, 5) if i not in used_brow_idx]
    if not used_brow_idx and len(rem_brows) <= 4:
        free_primary = {1: [2], 2: [2, 3], 3: [1, 2, 4], 4: [1, 2, 3, 4]}.get(len(rem_brows), free_primary)
    for idx in free_primary:
        if not rem_brows:
            break
        t = rem_brows.pop(0)
        x, y, ang = brow_slots_primary[idx]
        brow_actions.append(("1d", t, head_cx + x, head_cy + y, ang, BROW_RAIL_LEN))

    # Upper Forehead Row (spaciously above primary brow labels, well inside crown!)
    upper_count = min(len(rem_brows), 4)
    upper_layouts = {
        0: [],
        1: [(0.0, 23.0, 90.0)],
        2: [(-7.0, 22.8, 95.0), (7.0, 22.8, 85.0)],
        3: [(-10.6, 22.2, 98.0), (0.0, 23.2, 90.0), (10.6, 22.2, 82.0)],
        4: [(-13.2, 22.0, 99.0), (-4.4, 23.2, 93.0), (4.4, 23.2, 87.0), (13.2, 22.0, 81.0)],
    }
    for x, y, ang in upper_layouts[upper_count]:
        t = rem_brows.pop(0)
        brow_actions.append(("1d", t, head_cx + x, head_cy + y, ang, 4.6))
    brow_overflow.extend(rem_brows)

    # =================================================================================
    # 2) EYES: Sculpted R/L Almond Eyes + Center Binocular + Outer Temples + Under-Eye
    # =================================================================================
    eye_y = head_cy + EYE_CENTER_Y
    e_r = [t for t in eyes_pool if _side_of(t, label_of(t), _jp(t)) == "R"]
    e_l = [t for t in eyes_pool if _side_of(t, label_of(t), _jp(t)) == "L"]
    e_c = [t for t in eyes_pool if _side_of(t, label_of(t), _jp(t)) == "C"]

    def _build_side_eye_bindings(pool, is_left):
        b = {}
        wink = _pop_match(pool, label_of, [
            lambda nk, rk: nk in ("winkr", "winkl") or rk in ("uinku", "uinkumigi", "eyeblinkleft", "eyeblinkright"),
            lambda nk, rk: ("wink" in nk or "blink" in nk or "uinku" in rk or "close" in nk) and "2" not in nk and "2" not in rk,
            lambda nk, rk: "wink" in nk or "blink" in nk or "uinku" in rk,
        ])
        wide = _pop_match(pool, label_of, [
            lambda nk, rk: "shock" in nk or "wide" in nk or "bikkuri" in rk or "lidup" in nk or "surpris" in nk,
        ])
        sec_out = _pop_match(pool, label_of, [
            lambda nk, rk: "wink2" in nk or "uinku2" in rk or "squint" in nk or "smile" in nk or "joy" in nk,
            lambda nk, rk: "lookout" in nk or "half" in nk,
        ])
        sec_in = _pop_match(pool, label_of, [
            lambda nk, rk: "lookin" in nk,
        ])
        if wink:
            b["neg_y"] = wink
        if wide and (not wink or _can_pair(wide, wink)):
            b["pos_y"] = wide
        elif wide:
            pool.insert(0, wide)
        if sec_out:
            b["pos_x" if is_left else "neg_x"] = sec_out
        if sec_in and (not sec_out or _can_pair(sec_out, sec_in)):
            b["neg_x" if is_left else "pos_x"] = sec_in
        elif sec_in:
            pool.insert(0, sec_in)
        if not b and pool:
            b["neg_y"] = pool.pop(0)
        return b

    r_eye_bind = _build_side_eye_bindings(e_r, is_left=False)
    l_eye_bind = _build_side_eye_bindings(e_l, is_left=True)

    c_eye_bind = {}
    blink = _pop_match(e_c, label_of, [
        lambda nk, rk: nk == "blink" or rk == "mabataki",
        lambda nk, rk: "blink" in nk or "close" in nk,
    ])
    lid_up = _pop_match(e_c, label_of, [
        lambda nk, rk: nk in ("lidup", "shock", "wideeye", "eyewide") or "bikkuri" in rk or "surpris" in nk or "mihiraki" in rk,
    ])
    smile_eye = _pop_match(e_c, label_of, [
        lambda nk, rk: nk == "smile" or rk == "warai" or "joy" in nk,
    ])
    half_eye = _pop_match(e_c, label_of, [
        lambda nk, rk: nk in ("halfeye", "calmeye") or rk in ("jitome", "nagomi") or "half" in nk or "squint" in nk,
    ])
    if blink:
        c_eye_bind["neg_y"] = blink
    if lid_up and (not blink or _can_pair(lid_up, blink)):
        c_eye_bind["pos_y"] = lid_up
    elif lid_up:
        e_c.insert(0, lid_up)
    if smile_eye:
        c_eye_bind["pos_x"] = smile_eye
    if half_eye and (not smile_eye or _can_pair(smile_eye, half_eye)):
        c_eye_bind["neg_x"] = half_eye
    elif half_eye:
        e_c.insert(0, half_eye)
    if not c_eye_bind and e_c:
        c_eye_bind["neg_y"] = e_c.pop(0)

    # Outer-Temple Vertical Tracks (well clear of almond eye corners!) + Under-Eye Horizontal Bar
    eye_temple_actions = []  # (target, x, y, ang, len)
    eye_sub_actions = []     # (target, x, y, ang, len)
    eye_overflow = []

    temple_r_free = True
    temple_l_free = True
    if e_r:
        t = e_r.pop(0)
        nk = _norm_key(t, label_of(t))
        up_dir = any(k in nk for k in ("up", "wide", "shock", "lower"))
        eye_temple_actions.append((t, head_cx - 20.6, eye_y + (-EYE_RAIL_LEN * 0.5 if up_dir else EYE_RAIL_LEN * 0.5),
                                   90.0 if up_dir else -90.0, EYE_RAIL_LEN))
        temple_r_free = False
    if e_l:
        t = e_l.pop(0)
        nk = _norm_key(t, label_of(t))
        up_dir = any(k in nk for k in ("up", "wide", "shock", "lower"))
        eye_temple_actions.append((t, head_cx + 20.6, eye_y + (-EYE_RAIL_LEN * 0.5 if up_dir else EYE_RAIL_LEN * 0.5),
                                   90.0 if up_dir else -90.0, EYE_RAIL_LEN))
        temple_l_free = False

    # Under-eye clean horizontal slots (y = -3.4, generous clearance below eye labels & above nose/cheeks)
    sub_y = head_cy - 3.4
    sub_r_slots = [(-17.4, sub_y, 0.0, 4.6), (-8.4, sub_y, 0.0, 4.6)]
    sub_l_slots = [(12.8, sub_y, 0.0, 4.6), (3.8, sub_y, 0.0, 4.6)]
    used_sub = set()

    for t in list(e_r):
        if sub_r_slots:
            sx, sy, sang, slen = sub_r_slots.pop(0)
            eye_sub_actions.append((t, head_cx + sx, sy, sang, slen))
            used_sub.add((sx, sy))
            e_r.remove(t)
    for t in list(e_l):
        if sub_l_slots:
            sx, sy, sang, slen = sub_l_slots.pop(0)
            eye_sub_actions.append((t, head_cx + sx, sy, sang, slen))
            used_sub.add((sx, sy))
            e_l.remove(t)

    rem_eyes = e_c + e_r + e_l
    if temple_r_free and rem_eyes:
        t = rem_eyes.pop(0)
        eye_temple_actions.append((t, head_cx - 20.6, eye_y + EYE_RAIL_LEN * 0.5, -90.0, EYE_RAIL_LEN))
        temple_r_free = False
    if temple_l_free and rem_eyes:
        t = rem_eyes.pop(0)
        eye_temple_actions.append((t, head_cx + 20.6, eye_y + EYE_RAIL_LEN * 0.5, -90.0, EYE_RAIL_LEN))
        temple_l_free = False

    free_subs = sub_r_slots + sub_l_slots
    for t in rem_eyes:
        if free_subs:
            sx, sy, sang, slen = free_subs.pop(0)
            eye_sub_actions.append((t, head_cx + sx, sy, sang, slen))
        else:
            eye_overflow.append(t)

    # =================================================================================
    # 3) NOSE & CHEEKS: Nostril Sneer + Cheekbone Puff/Squint + Center Blush
    # =================================================================================
    nose_actions = []  # (target, x, y, ang, len, lpos)
    nose_overflow = []
    n_r = [t for t in nose_pool if _side_of(t, label_of(t), _jp(t)) == "R"]
    n_l = [t for t in nose_pool if _side_of(t, label_of(t), _jp(t)) == "L"]
    n_c = [t for t in nose_pool if _side_of(t, label_of(t), _jp(t)) == "C"]

    def _is_nose_morph(t):
        nk = _norm_key(t, label_of(t))
        return any(k in nk for k in ("sneer", "nose", "nostril", "hana"))

    cheek_y = head_cy - 8.6
    nostril_y = head_cy - 10.6

    for side_list, sign in ((n_r, -1.0), (n_l, 1.0)):
        nostril_free = True
        cheek_free = True
        for t in side_list:
            if _is_nose_morph(t) and nostril_free:
                nose_actions.append((t, head_cx + sign * 6.5, nostril_y, 90.0, NOSE_RAIL_LEN, "tip"))
                nostril_free = False
            elif cheek_free:
                ang = 180.0 if sign < 0 else 0.0
                nose_actions.append((t, head_cx + sign * 12.6, cheek_y, ang, CHEEK_RAIL_LEN, "above_mid"))
                cheek_free = False
            elif nostril_free:
                nose_actions.append((t, head_cx + sign * 6.5, nostril_y, 90.0, NOSE_RAIL_LEN, "tip"))
                nostril_free = False
            else:
                nose_overflow.append(t)

    if n_c:
        t0 = n_c.pop(0)
        nose_actions.append((t0, head_cx - 2.3, head_cy - 10.2, 0.0, 4.6, "above_mid"))
    nose_overflow.extend(n_c)

    # =================================================================================
    # 4) MOUTH / LIPS: Center Lips 2D Jewel + Clean Lip-Corner Sliders + Vowel Dock
    # =================================================================================
    mouth_cy = head_cy + MOUTH_CENTER_Y
    m_bind = {}
    lip_corner_actions = []  # (target, x, y, ang, len)
    vowel_dock_items = []
    jaw_chin_target = None
    mouth_overflow = []

    m_mr = _pop_match(mouth_pool, label_of, [
        lambda nk, rk: nk == "mouthr" or rk == "kuchimigi",
        lambda nk, rk: nk == "jawr",
    ])
    m_ml = _pop_match(mouth_pool, label_of, [
        lambda nk, rk: nk == "mouthl" or rk == "kuchihidari",
        lambda nk, rk: nk == "jawl",
    ])
    m_up = _pop_match(mouth_pool, label_of, [lambda nk, rk: nk in ("mouthup", "lipseal") or rk in ("koujou", "mouthclose")])
    m_dn = _pop_match(mouth_pool, label_of, [lambda nk, rk: nk == "mouthdn" or rk == "kuchishita"])
    m_wide = _pop_match(mouth_pool, label_of, [lambda nk, rk: nk == "wide" or rk == "kuchiyokobiroge"])
    m_narrow = _pop_match(mouth_pool, label_of, [lambda nk, rk: nk == "narrow" or rk == "kuchiyokohasame"])
    m_a = _pop_match(mouth_pool, label_of, [lambda nk, rk: nk in ("a", "jawopen") or rk in ("a", "jawopen")])

    # Center Lips 2D Y-axis: -Y = A / JawOpen (intuitive drag down to open lips!)
    if m_a:
        m_bind["neg_y"] = m_a
        if m_up and _can_pair(m_up, m_a):
            m_bind["pos_y"] = m_up
        elif m_up:
            mouth_pool.append(m_up)
        if m_dn:
            jaw_chin_target = m_dn
    elif m_dn:
        m_bind["neg_y"] = m_dn
        if m_up and _can_pair(m_up, m_dn):
            m_bind["pos_y"] = m_up
        elif m_up:
            mouth_pool.append(m_up)
    elif m_up:
        m_bind["pos_y"] = m_up

    # Center Lips 2D X-axis: Mouth_R/L, or Wide/Narrow
    if m_ml and m_mr and _can_pair(m_ml, m_mr):
        m_bind["pos_x"] = m_ml
        m_bind["neg_x"] = m_mr
        if m_wide:
            mouth_pool.append(m_wide)
        if m_narrow:
            mouth_pool.append(m_narrow)
    elif m_wide and m_narrow and _can_pair(m_wide, m_narrow):
        m_bind["pos_x"] = m_wide
        m_bind["neg_x"] = m_narrow
        if m_mr:
            mouth_pool.append(m_mr)
        if m_ml:
            mouth_pool.append(m_ml)
    else:
        if m_wide:
            m_bind["pos_x"] = m_wide
        elif m_narrow:
            m_bind["neg_x"] = m_narrow
        if m_mr:
            mouth_pool.append(m_mr)
        if m_ml:
            mouth_pool.append(m_ml)

    if not m_bind and mouth_pool:
        m_bind["neg_y"] = mouth_pool.pop(0)

    # Split remaining Mouth morphs by side
    m_r = [t for t in mouth_pool if _side_of(t, label_of(t), _jp(t)) == "R"]
    m_l = [t for t in mouth_pool if _side_of(t, label_of(t), _jp(t)) == "L"]
    m_c = [t for t in mouth_pool if _side_of(t, label_of(t), _jp(t)) == "C"]

    def _lip_corner_pref(t):
        nk = _norm_key(t, label_of(t))
        if any(k in nk for k in ("cornerup", "smile", "age")):
            return (0, 0)  # Primary Upper-corner (Smile / CornerUp)
        if any(k in nk for k in ("wide", "stretch", "biroge")):
            return (0, 1)  # Primary Mid-corner (Wide / Stretch)
        if any(k in nk for k in ("cornerdn", "frown", "sage")):
            return (0, 2)  # Primary Lower-corner (Frown / CornerDn)
        if any(k in nk for k in ("up", "raise")):
            return (1, 0)
        if any(k in nk for k in ("dn", "down")):
            return (1, 2)
        return (1, 1)      # Secondary Mid-corner (Dimple / Press / Jaw)

    m_r.sort(key=_lip_corner_pref)
    m_l.sort(key=_lip_corner_pref)

    # 3 spacious anatomical Lip-Corner slots per side (ZERO vertical label collisions!)
    # (dx, dy_from_mouth, angle_deg)
    r_corner_slots = [
        (-10.4, 1.55, 158.0),   # 0: Upper R corner
        (-10.8, 0.00, 180.0),   # 1: Mid R corner
        (-10.4, -1.55, -158.0), # 2: Lower R corner
    ]
    l_corner_slots = [
        (10.4, 1.55, 22.0),     # 0: Upper L corner
        (10.8, 0.00, 0.0),      # 1: Mid L corner
        (10.4, -1.55, -22.0),   # 2: Lower L corner
    ]
    used_rc = set()
    used_lc = set()

    def _place_lip_corners(side_list, slots, used_set):
        for t in side_list:
            _prio, pref = _lip_corner_pref(t)
            order = {0: [0, 1, 2], 1: [1, 0, 2], 2: [2, 1, 0]}[pref]
            picked = next((idx for idx in order if idx not in used_set), None)
            if picked is not None:
                used_set.add(picked)
                dx, dy, ang = slots[picked]
                lip_corner_actions.append((t, head_cx + dx, mouth_cy + dy, ang, LIP_CORNER_LEN))
            else:
                mouth_overflow.append(t)

    _place_lip_corners(m_r, r_corner_slots, used_rc)
    _place_lip_corners(m_l, l_corner_slots, used_lc)

    # Center JawFwd -> chin slot if free
    if not jaw_chin_target:
        m_jfwd = _pop_match(m_c, label_of, [lambda nk, rk: nk in ("jawfwd", "jawforward", "mouthdn")])
        if m_jfwd:
            jaw_chin_target = m_jfwd

    # Center CornerUp / CornerDn / Wide / Narrow (common in MMD without L/R splits) -> clean unused lip corners!
    for pref_idx, pred in (
        (0, lambda nk, rk: nk in ("cornerup", "mouthsmile") or rk == "koukakuage"),
        (2, lambda nk, rk: nk in ("cornerdn", "frown") or rk == "koukakusage"),
        (1, lambda nk, rk: nk in ("wide", "grin") or rk in ("kuchiyokobiroge", "niyari")),
        (1, lambda nk, rk: nk in ("narrow", "pout") or rk in ("kuchiyokohasame", "muu")),
    ):
        cand = _pop_match(m_c, label_of, [pred])
        if not cand:
            continue
        # Pick L corner first (or R if L taken)
        if pref_idx not in used_lc:
            used_lc.add(pref_idx)
            dx, dy, ang = l_corner_slots[pref_idx]
            lip_corner_actions.append((cand, head_cx + dx, mouth_cy + dy, ang, LIP_CORNER_LEN))
        elif pref_idx not in used_rc:
            used_rc.add(pref_idx)
            dx, dy, ang = r_corner_slots[pref_idx]
            lip_corner_actions.append((cand, head_cx + dx, mouth_cy + dy, ang, LIP_CORNER_LEN))
        else:
            m_c.insert(0, cand)

    # Orderly Horizontal Vowel Dock directly below lower lip (up to 5 slots: I, U, E, O, Wa / Pucker / Funnel)
    vowel_order = ("i", "u", "pucker", "e", "o", "funnel", "wa", "grin", "omega", "catmouth", "pout", "m")
    m_c.sort(key=lambda t: next((i for i, k in enumerate(vowel_order) if _norm_key(t, label_of(t)) == k), 50))
    while m_c and len(vowel_dock_items) < 5:
        vowel_dock_items.append(m_c.pop(0))

    # Any extra center mouth morphs fill remaining unused lip corners, then chin, then overflow
    free_corners = []
    for idx in (0, 2, 1):
        if idx not in used_rc:
            free_corners.append(r_corner_slots[idx])
        if idx not in used_lc:
            free_corners.append(l_corner_slots[idx])
    for t in m_c:
        if free_corners:
            dx, dy, ang = free_corners.pop(0)
            lip_corner_actions.append((t, head_cx + dx, mouth_cy + dy, ang, LIP_CORNER_LEN))
        elif not jaw_chin_target:
            jaw_chin_target = t
        else:
            mouth_overflow.append(t)

    # =================================================================================
    # 5) AUXILIARY SIDE PANEL (Teeth / Tongue, Extra Face, Other)
    # =================================================================================
    aux_sections = []
    if grouped["TeethTongue"]:
        aux_sections.append(("TEETH / TONGUE", grouped["TeethTongue"]))
    extra_face = brow_overflow + eye_overflow + nose_overflow + mouth_overflow
    if extra_face:
        aux_sections.append(("EXTRA FACE", extra_face))
    if grouped["Other"]:
        aux_sections.append(("OTHER", grouped["Other"]))

    gaze_boxes, lip_detail = [], []
    if roles and profile!="Classic":
        from .expressions import fixed
        (brow_actions,r_eye_bind,c_eye_bind,l_eye_bind,eye_temple_actions,eye_sub_actions,
         nose_actions,m_bind,lip_corner_actions,vowel_dock_items,jaw_chin_target,aux_sections,gaze_boxes,lip_detail)=fixed(
            shown,roles,animated_targets,profile,head_cx,head_cy,mouth_cy,
            lambda t: _side_of(t, label_of(t), _jp(t)))
    aux_cols = 0
    aux_frame_w = 0.0
    aux_frame_h = HEAD_FRAME_H
    if aux_sections:
        total_aux = sum(len(items) for _, items in aux_sections)
        header_overhead = len(aux_sections) * 3.2
        max_rows_per_col = max(1, int((HEAD_FRAME_H - 3.6 - header_overhead) / SIDE_ROW_H))
        aux_cols = max(1, min(3, int(math.ceil(total_aux / float(max_rows_per_col)))))
        aux_frame_w = aux_cols * SIDE_SLOT_W + 2.6
        req_h = 2.8
        for _title, items in aux_sections:
            nrows = max(1, int(math.ceil(len(items) / float(aux_cols))))
            req_h += 2.8 + nrows * SIDE_ROW_H + 1.1
        aux_frame_h = max(HEAD_FRAME_H, req_h)

    return {
        "gaze_boxes": gaze_boxes, "lip_detail": lip_detail,
        "head_cx": head_cx,
        "head_cy": head_cy,
        "eye_y": eye_y,
        "mouth_cy": mouth_cy,
        "brow_actions": brow_actions,
        "r_eye_bind": r_eye_bind,
        "c_eye_bind": c_eye_bind,
        "l_eye_bind": l_eye_bind,
        "eye_temple_actions": eye_temple_actions,
        "eye_sub_actions": eye_sub_actions,
        "nose_actions": nose_actions,
        "m_bind": m_bind,
        "lip_corner_actions": lip_corner_actions,
        "vowel_dock_items": vowel_dock_items,
        "jaw_chin_target": jaw_chin_target,
        "aux_sections": aux_sections,
        "aux_cols": aux_cols,
        "aux_frame_w": aux_frame_w,
        "aux_frame_h": aux_frame_h,
    }


# --- Build ---------------------------------------------------------------------------
def build_face_board(
    bs_node,
    targets,
    weight_snapshot,
    classify,
    label_of,
    make_attr_name,
    placement="right_head",
    board_scale=1.0,
    follow_head=True,
    head_joint=None,
    head_pos_override=None,
    shoulder_y=None,
    char_height=None,
    slider_targets=None,
    animated_targets=None,
    target_sources=None,
    board_title_sub=None,
    morph_meta=None, roles=None, profile="Classic", screen_left="R", seats=None, loose=None,
):
    """Create the Anatomical Pure-Curve Human-Head Face Board.

    Returns (root_grp, master, {target: knob}, {target: master_plug}, (width, height)).
    """
    shown = list(targets if slider_targets is None else slider_targets)
    screen_left = "L" if screen_left == "L" else "R"
    _SEATS.clear()
    if seats:
        _SEATS.update(seats)
        busy = {t: t for t, w in weight_snapshot.items() if w > 1e-4}
        busy.update(animated_targets if isinstance(animated_targets, dict) else {t: t for t in animated_targets or ()})
        plan = _plan_measured(shown, seats, busy, profile, screen_left)
    else:
        if isinstance(animated_targets, dict):
            animated_targets = {t for t, owner in animated_targets.items() if t == owner}
        plan = _plan_board_layout(shown, classify, label_of, animated_targets=animated_targets, morph_meta=morph_meta, roles=roles, profile=profile)
    around = plan.get("around")

    screen_right = "R" if screen_left == "L" else "L"
    if screen_left == "L":
        from .brow_layout import orient
        orient(plan, screen_left)
    head_cx = plan["head_cx"]
    head_cy = plan["head_cy"]
    eye_y = plan["eye_y"]
    mouth_cy = plan["mouth_cy"]
    aux_sections = plan["aux_sections"]
    aux_cols = plan["aux_cols"]
    aux_frame_w = plan["aux_frame_w"]
    aux_frame_h = plan["aux_frame_h"]

    aux_gap = 2.4
    frame_w, frame_h = (around["width"], around["height"]) if around else (HEAD_FRAME_W, HEAD_FRAME_H)
    board_w = frame_w + ((aux_gap + aux_frame_w) if aux_sections else 0.0)
    board_h = max(frame_h, aux_frame_h)

    # --- Placement & Head-Proportional World Scale -----------------------------------
    if head_pos_override is not None:
        head_pos = list(head_pos_override)
    else:
        head_pos = world_pos(head_joint) if head_joint else [0.0, 148.0, 0.0]
    H = char_height or max(abs(head_pos[1]) * 1.08, 1e-3)
    target_board_h = 0.17 * H
    auto = target_board_h / HEAD_FRAME_H
    s = auto * max(0.3, min(3.0, float(board_scale)))
    W, Hh = board_w * s, board_h * s

    eye_local_y = (head_cy + EYE_CENTER_Y) * s
    target_eye_y = head_pos[1] + 0.025 * H
    top_y = target_eye_y - eye_local_y
    if shoulder_y is not None and (top_y - Hh) < (shoulder_y - 0.04 * H):
        top_y = (shoulder_y - 0.04 * H) + Hh

    gap_x = 0.095 * H
    if placement == "left_head":
        origin_x = head_pos[0] - gap_x - W
    elif placement == "above_head":
        origin_x = head_pos[0] - W * 0.5
        top_y = head_pos[1] + 0.14 * H + Hh
    else:
        origin_x = head_pos[0] + gap_x

    root = cmds.group(empty=True, name=unique_name("Facial_GUI_grp"))
    root = cmds.ls(root, long=True)[0]
    cmds.xform(root, ws=True, t=[origin_x, top_y, head_pos[2]])
    set_outliner_color(root, (0.30, 0.68, 0.94))
    if follow_head and head_joint:
        cmds.parentConstraint(head_joint, root, maintainOffset=True)

    # Master outer rectangle framing the Head Board (move/scale whole board)
    master_pts = [(0, 0, 0), (frame_w, 0, 0), (frame_w, -frame_h, 0), (0, -frame_h, 0), (0, 0, 0)]
    master = cmds.curve(degree=1, point=master_pts, name=unique_name("Facial_Master_ctrl"))
    set_curve_color(master, COL_FRAME)
    set_curve_width(master, 1.8)
    master = cmds.ls(cmds.parent(master, root, relative=True)[0], long=True)[0]
    cmds.setAttr(master + ".scale", s, s, s)
    for a in ("sx", "sy", "sz"):
        cmds.setAttr("{}.{}".format(master, a), keyable=False, channelBox=True)

    # Channel-box toggle: 0 = VividColor (full RGB anatomy + scriptJob selection guard), 1 = LockedGrey (Maya Template)
    artwork_mode_plug = None
    try:
        cmds.addAttr(master, longName="ArtworkMode", attributeType="enum", enumName="VividColor:LockedGrey",
                     defaultValue=0, keyable=False)
        cmds.setAttr(master + ".ArtworkMode", channelBox=True)
        artwork_mode_plug = master + ".ArtworkMode"
    except Exception:
        pass

    deco = cmds.ls(cmds.createNode("transform", name=unique_name("FaceBoard_deco"), parent=master), long=True)[0]
    lock_hide(deco)
    sliders = cmds.ls(cmds.createNode("transform", name=unique_name("FaceBoard_sliders"), parent=master), long=True)[0]
    lock_hide(sliders)

    # --- Wire master attributes for ALL targets (multi-BlendShape sync + auto-unlock) -
    handles, attr_map = {}, {}
    used_attrs = set()
    sources = target_sources or {t: [(bs_node, t)] for t in targets}
    for t in targets:
        attr = make_attr_name(t, used_attrs, master)
        initial = weight_snapshot.get(t, 0.0)
        cmds.addAttr(master, longName=attr, attributeType="double", minValue=0.0, maxValue=1.0,
                     defaultValue=initial, keyable=True)
        plug = "{}.{}".format(master, attr)
        cmds.setAttr(plug, initial)
        for dest_bs, dest_t in sources.get(t, [(bs_node, t)]):
            dst_plug = "{}.{}".format(dest_bs, dest_t)
            try:
                if cmds.objExists(dst_plug) and cmds.getAttr(dst_plug, lock=True):
                    cmds.setAttr(dst_plug, lock=False)
                cmds.connectAttr(plug, dst_plug, force=True)
            except Exception as exc:
                cmds.warning("Face Board: could not connect morph '{}.{}': {}".format(dest_bs, dest_t, exc))
        attr_map[t] = plug

    # Give rigs without a dedicated jaw/blink morph a real board handle.
    virtual={}
    modern=bool(roles and profile!="Classic")
    if modern:
        from .expressions import attr
        available=set(roles.values())
        for role,group,enabled in (
                ("JawInput","m_bind","A" in available and "JawOpen" not in available),
                ("BothBlink","c_eye_bind","Blink" not in available and {"Wink_R","Wink_L"}<=available)):
            if enabled and role not in attr_map and "neg_y" not in plan[group]:
                virtual[role]=attr(master,role)
                attr_map[role]=virtual[role]
                plan[group]["neg_y"]=role
        original_label=label_of
        compact={"AngryBrow":"Angry","HappyBrow":"Joy","SadBrow":"Sad","BrowFwd":"Fwd",
                 "BrowInUp":"InnerUp","BrowOutUp":"OuterUp","BrowUp":"Up","BrowDn":"Down",
                 "JawInput":"Jaw","BothBlink":"Blink","CheekPuff":"Puff","CheekSq":"Lift"}
        def label_of(t):
            if t in _SEATS:
                return _SEATS[t].label
            name=t if t in virtual else original_label(t)
            suffix=name[-2:] if name.endswith(("_L","_R")) else ""
            stem=name[:-2] if suffix else name
            if not any(ch in GLYPHS for ch in name.upper()):
                return t
            return compact.get(stem,stem)+suffix
    # --- Region-separated decorative curve buckets for crisp high-contrast readability -
    brow_track_lines = []
    eye_track_lines = []
    nose_track_lines = []
    lips_track_lines = []
    side_track_lines = []
    guide_lines = [] if modern else _build_subtle_guides(head_cx, head_cy)
    label_lines = []
    sub_label_lines = []

    # Crisp corner title + side R/L badges
    t_title, _ = text_polylines("FACE BOARD", 1.3, -frame_h + 1.1, 0.86, align="left")
    t_bs, _ = text_polylines(board_title_sub or short_name(bs_node or "JOINTS"), frame_w - 1.3, -frame_h + 1.1, 0.68,
                             align="right", max_width=22.0)
    r_mk, _ = text_polylines(screen_left, head_cx - 26.6, head_cy + 10.6, 1.05, align="center")
    l_mk, _ = text_polylines(screen_right, head_cx + 26.6, head_cy + 10.6, 1.05, align="center")
    sub_label_lines.extend(t_title + t_bs + r_mk + l_mk)

    # --- 1) Instantiate BROWS controls (above sculpted eyebrows) ---------------------
    skip_brow=False
    for i,item in enumerate(plan["brow_actions"]):
        if skip_brow:
            skip_brow=False
            continue
        if item[0]=="brow":
            _,t,x,y,ang,ln,caption=item
            following=plan["brow_actions"][i+1] if i+1<len(plan["brow_actions"]) else None
            other=following[1] if following and not following[-1] else None
            center=(x+following[2])*.5 if other else x
            # Share one axis only when the two channels do not need separate values.
            keyed=animated_targets or set()
            independent = ((t in keyed or weight_snapshot.get(t,0)>0) and
                           (other in keyed or weight_snapshot.get(other,0)>0))
            if independent and seats:
                from .face_plan import clash
                independent = clash(t,other,busy)
            if other and not independent:
                half=ln*.5
                knob=_build_bipolar_1d_slider(t,other,center,y+half,"Y",half,sliders,
                    brow_track_lines,[],label_of,weight_snapshot,attr_map)
                handles[t]=handles[other]=knob
                arrows=[(center,y+ln,1),(center,y,-1)]
                skip_brow=True
            else:
                handles[t]=_build_1d_slider(t,x,y,ang,ln,sliders,brow_track_lines,label_lines,label_of,
                    weight_snapshot.get(t,0.0),attr_map[t],label_pos="none")
                sign=1 if ang>0 else -1
                arrows=[(x,y+ln*sign,sign)]
            for ax,tip,direction in arrows:
                brow_track_lines.append([(ax-.34,tip-direction*.43),(ax,tip),(ax+.34,tip-direction*.43)])
            if caption:
                polys,_=text_polylines(caption,center,y+(ln if ang>0 else 0)+1.02,.72,align="center",max_width=5.1)
                label_lines.extend(polys)
        elif item[0] == "1d":
            _, t, x, y, ang, ln = item
            handles[t] = _build_1d_slider(
                t, x, y, ang, ln, sliders, brow_track_lines, label_lines, label_of,
                weight_snapshot.get(t, 0.0), attr_map[t],
                label_pos="tip", label_offset=0.82, label_align="center", max_label_w=4.55 if modern else 5.8,
            )
        else:
            _, tp, tn, x, y, ax, hl = item
            knob = _build_bipolar_1d_slider(
                tp, tn, x, y, ax, hl, sliders, brow_track_lines, label_lines, label_of,
                weight_snapshot, attr_map, max_label_w=6.2,
            )
            handles[tp] = knob
            handles[tn] = knob

    # --- 2) Instantiate EYES controls (inside sculpted almond eyes + binocular) ------
    def _eye_closing_keys(bind):
        keys = []
        for k in ("neg_y", "pos_x", "neg_x"):
            t = bind.get(k)
            if not t:
                continue
            nk = _norm_key(t, label_of(t))
            if "look" in nk or "gaze" in nk:
                continue
            keys.append(k)
        return keys

    eye_pads = (
        ("Eye"+screen_left, head_cx - EYE_CENTER_X, BOX_HALF_EYE_X, BOX_HALF_EYE_Y, 3.65, 3.15, plan[screen_left.lower()+"_eye_bind"]),
        ("EyesCenter", head_cx, BOX_HALF_CENTER_EYE_X, BOX_HALF_CENTER_EYE_Y, 3.10, 3.15, plan["c_eye_bind"]),
        ("Eye"+screen_right, head_cx + EYE_CENTER_X, BOX_HALF_EYE_X, BOX_HALF_EYE_Y, 3.65, 3.15, plan[screen_right.lower()+"_eye_bind"]),
    )
    from .expressions import split_groups
    no_limit, apart = split_groups(loose, {p[0]: {p[6][k] for k in _eye_closing_keys(p[6])} for p in eye_pads})
    for tag, ex, hx, hy, top_off, bot_off, bind in eye_pads:
        closing = () if tag in no_limit else _eye_closing_keys(bind)
        knob, bound = _build_2d_control(
            tag, ex, eye_y, hx, hy, bind, sliders, eye_track_lines, label_lines,
            label_of, weight_snapshot, attr_map,
            knob_style="iris",
            label_top_offset=top_off,
            label_bot_offset=bot_off,
            max_label_w=7.8,
            normalize_keys=closing,
        )
        for t in bound:
            handles[t] = knob

    for side, gx, gy, bindings in plan["gaze_boxes"]:
        gaze_labels={t:{"pos_x":"Out" if gx>head_cx else "In","neg_x":"In" if gx>head_cx else "Out",
                       "pos_y":"Up","neg_y":"Down"}[k] for k,t in bindings.items()}
        knob, bound = _build_2d_control(
            "Gaze"+side,gx,gy,2.0,1.75,bindings,sliders,eye_track_lines,label_lines,
            gaze_labels.get,weight_snapshot,attr_map,knob_style="iris",
            label_top_offset=2.85,label_bot_offset=2.85,max_label_w=6.8)
        for t in bound:
            handles[t]=knob

    for t, fx, fy, fang, flen in plan["eye_temple_actions"]:
        handles[t] = _build_1d_slider(
            t, fx, fy, fang, flen, sliders, eye_track_lines, label_lines, label_of,
            weight_snapshot.get(t, 0.0), attr_map[t],
            label_pos="tip", label_offset=0.80, label_align="center", max_label_w=6.2,
        )

    for t, sx, sy, sang, slen in plan["eye_sub_actions"]:
        handles[t] = _build_1d_slider(
            t, sx, sy, sang, slen, sliders, eye_track_lines, label_lines, label_of,
            weight_snapshot.get(t, 0.0), attr_map[t],
            label_pos="below_mid", label_offset=0.96, label_align="center", max_label_w=6.4,
        )

    # --- 3) Instantiate NOSE & CHEEK controls ----------------------------------------
    for t, nx, ny, nang, nlen, lpos in plan["nose_actions"]:
        handles[t] = _build_1d_slider(
            t, nx, ny, nang, nlen, sliders, nose_track_lines, label_lines, label_of,
            weight_snapshot.get(t, 0.0), attr_map[t],
            label_pos=lpos, label_offset=0.98 if lpos != "tip" else 0.72,
            label_align="center" if lpos != "tip" else None,
            max_label_w=6.2,
        )

    # --- 4) Instantiate LIPS center 2D jewel + Lip Corners + Vowel Dock + Chin -------
    m_knob, m_bound = _build_2d_control(
        "MouthCenter", head_cx, mouth_cy, BOX_HALF_MOUTH_X, BOX_HALF_MOUTH_Y,
        plan["m_bind"], sliders, lips_track_lines, label_lines, label_of,
        weight_snapshot, attr_map,
        knob_style="lip",
        label_top_offset=3.75,
        label_bot_offset=4.35,
        max_label_w=8.4,
    )
    for t in m_bound:
        handles[t] = m_knob

    for t, lx, ly, lang, llen in plan["lip_corner_actions"]:
        handles[t] = _build_1d_slider(
            t, lx, ly, lang, llen, sliders, lips_track_lines, label_lines, label_of,
            weight_snapshot.get(t, 0.0), attr_map[t],
            label_pos="tip", label_offset=0.72, max_label_w=6.4,
        )

    # Horizontal Vowel Dock directly below lower lip (evenly spaced, zero overlap!)
    v_items = plan["vowel_dock_items"]
    if any(v_items):
        dock_xs_map = {
            1: [0.0],
            2: [-4.6, 4.6],
            3: [-7.2, 0.0, 7.2],
            4: [-9.6, -3.2, 3.2, 9.6],
            5: [-11.2, -5.6, 0.0, 5.6, 11.2],
        }
        dock_xs = dock_xs_map[len(v_items)]
        dock_y = head_cy - 28.4
        if modern:
            guide_lines.append(_rect_loop(head_cx-14.1,head_cy-30.9,head_cx+14.1,head_cy-23.8))
        for vx, vt in zip(dock_xs, v_items):
            if not vt:
                continue
            handles[vt] = _build_1d_slider(
                vt, head_cx + vx, dock_y, 90.0, VOWEL_RAIL_LEN, sliders,
                lips_track_lines, label_lines, label_of,
                weight_snapshot.get(vt, 0.0), attr_map[vt],
                label_pos="start", label_offset=1.18, label_align="center", max_label_w=5.0,
            )

    for t, lx, ly, length in plan["lip_detail"]:
        handles[t] = _build_1d_slider(
            t,lx,ly,0.0,length,sliders,lips_track_lines,label_lines,label_of,
            weight_snapshot.get(t,0.0),attr_map[t],
            label_pos="above_mid",label_offset=1.05,max_label_w=7.2)

    if plan["jaw_chin_target"]:
        jt = plan["jaw_chin_target"]
        handles[jt] = _build_1d_slider(
            jt, head_cx - 2.6, head_cy - 33.4, 0.0, 5.2, sliders,
            lips_track_lines, label_lines, label_of,
            weight_snapshot.get(jt, 0.0), attr_map[jt],
            label_pos="below_mid", label_offset=0.98, label_align="center", max_label_w=7.2,
        )

    # --- 5) Instantiate Auxiliary Side Panel -----------------------------------------
    if aux_sections:
        x_panel = HEAD_FRAME_W + aux_gap
        side_track_lines.append(_rect_loop(x_panel, -aux_frame_h, x_panel + aux_frame_w, 0.0))
        section_tracks={"BROWS":brow_track_lines,"EYES":eye_track_lines,
                        "CHEEKS / NOSE":nose_track_lines,"LIPS / JAW":lips_track_lines,
                        "SPEECH":lips_track_lines}
        y_cur = -1.6
        for s_idx, (sec_title, items) in enumerate(aux_sections):
            if s_idx > 0:
                guide_lines.append([(x_panel + 0.9, y_cur + 0.45), (x_panel + aux_frame_w - 0.9, y_cur + 0.45)])
            tp, _ = text_polylines(sec_title, x_panel + 1.3, y_cur - 1.2, 0.78, align="left",
                                   max_width=aux_frame_w - 2.6)
            sub_label_lines.extend(tp)
            y_cur -= 2.55
            nrows = max(1, int(math.ceil(len(items) / float(aux_cols))))
            for i, t in enumerate(items):
                col = i % aux_cols
                row = i // aux_cols
                sx = x_panel + 1.3 + col * SIDE_SLOT_W + 0.6
                sy = y_cur - row * SIDE_ROW_H - 1.95
                handles[t] = _build_1d_slider(
                    t, sx, sy, 0.0, SIDE_TRACK_LEN, sliders, section_tracks.get(sec_title, side_track_lines), label_lines, label_of,
                    weight_snapshot.get(t, 0.0), attr_map[t],
                    label_pos="above_track", label_offset=1.05, label_align="left",
                    label_cap=LABEL_CAP_SM, max_label_w=SIDE_TRACK_LEN + 0.4,
                )
            y_cur -= nrows * SIDE_ROW_H + 1.15

    if around:
        handles.update(_build_around(
            plan, sliders, {"Brow": brow_track_lines, "Eye": eye_track_lines, "Cheek": nose_track_lines,
                            "Mouth": lips_track_lines, "Teeth": lips_track_lines, "Speech": lips_track_lines,
                            "": side_track_lines},
            guide_lines, label_lines, sub_label_lines, label_of, weight_snapshot, attr_map))

    # --- 6) Commit Anatomical Art & Color-Coded Curves -------------------------------
    # Outer Head Silhouette stays calm architectural grey (Template = display_type 1)
    outline=[_build_head_outline_loop(head_cx, head_cy)]
    detail=_build_head_detail_polylines(head_cx,head_cy)
    if modern:
        # Leave breathing room for labels where controls cross the silhouette.
        zones=[]
        if plan["gaze_boxes"] or plan["eye_temple_actions"]:
            zones.append((-2.0,8.0))
            detail=detail[1::2]
        if plan["lip_corner_actions"]:
            zones.append((-21.9,-13.1))
        if plan["lip_detail"] or any(plan["vowel_dock_items"]) or plan["jaw_chin_target"]:
            zones.append((-38.0,-23.0))
            detail=[line for line in detail if min(p[1] for p in line)>head_cy-22]
        if len(plan["nose_actions"])>5:
            zones.append((-13,-7.8))
        outline=_trim_outline(outline[0],head_cy,zones)
    _deco_curves("FaceHead_outlineCrv", deco, outline,
                 -0.04, COL_HEAD_OUTLINE, width=2.4, display_type=1)
    _deco_curves("FaceHead_detailsCrv", deco, detail,
                 -0.04, COL_HEAD_OUTLINE, width=1.4, display_type=1)
    _deco_curves("FaceHead_guidesCrv", deco, guide_lines,
                 -0.03, COL_GUIDE, width=1.1, display_type=0, mode_plug=artwork_mode_plug)

    # Vivid Anatomical Feature Outlines (Eyebrows / Almond Eyes / Nose & Cheeks / Sculpted Lips)
    eye_primary, eye_details = _build_almond_eye_shapes(head_cx, head_cy)
    c_eye_frame, c_eye_bridges = _build_center_eyes_frame(head_cx, head_cy)
    lip_primary, lip_details = _build_lips_shapes(head_cx, head_cy)

    _deco_curves("FaceAnat_browsCrv", deco, _build_eyebrow_shapes(head_cx, head_cy),
                 0.01, COL_BROW_ART, width=2.1, display_type=0, mode_plug=artwork_mode_plug)
    _deco_curves("FaceAnat_eyesCrv", deco, eye_primary + c_eye_frame,
                 0.01, COL_EYE_ART, width=2.2, display_type=0, mode_plug=artwork_mode_plug)
    _deco_curves("FaceAnat_eyeDetailCrv", deco, eye_details + c_eye_bridges,
                 0.00, COL_EYE_TRACK, width=1.25, display_type=0, mode_plug=artwork_mode_plug)
    nose_art=_build_nose_cheek_shapes(head_cx,head_cy)
    if modern:
        nose_art=[[(x,y) for x,y in line if y<head_cy-1.4] for line in nose_art[:2]]+nose_art[2:]
        if len(plan["nose_actions"])>5:
            nose_art=nose_art[:3]
    _deco_curves("FaceAnat_noseCrv", deco, nose_art,
                 0.00, COL_NOSE_ART, width=1.6, display_type=0, mode_plug=artwork_mode_plug)
    _deco_curves("FaceAnat_lipsCrv", deco, lip_primary,
                 0.01, COL_LIPS_ART, width=2.3, display_type=0, mode_plug=artwork_mode_plug)
    _deco_curves("FaceAnat_lipsDetailCrv", deco, lip_details,
                 0.00, COL_LIPS_TRACK, width=1.35, display_type=0, mode_plug=artwork_mode_plug)

    # Region-coded Slider Tracks
    _deco_curves("FaceTracks_browsCrv", deco, brow_track_lines,
                 0.02, COL_BROW_TRACK, width=1.65, display_type=0, mode_plug=artwork_mode_plug)
    _deco_curves("FaceTracks_eyesCrv", deco, eye_track_lines,
                 0.02, COL_EYE_TRACK, width=1.60, display_type=0, mode_plug=artwork_mode_plug)
    _deco_curves("FaceTracks_noseCrv", deco, nose_track_lines,
                 0.02, COL_NOSE_TRACK, width=1.60, display_type=0, mode_plug=artwork_mode_plug)
    _deco_curves("FaceTracks_lipsCrv", deco, lips_track_lines,
                 0.02, COL_LIPS_TRACK, width=1.65, display_type=0, mode_plug=artwork_mode_plug)
    _deco_curves("FaceTracks_sideCrv", deco, side_track_lines,
                 0.02, COL_SIDE_TRACK, width=1.60, display_type=0, mode_plug=artwork_mode_plug)

    # Crisp Snow-White Vector Labels & Headers
    _deco_curves("FaceBoard_labelsCrv", deco, label_lines,
                 0.08, COL_TEXT, width=1.55, display_type=0, mode_plug=artwork_mode_plug)
    _deco_curves("FaceBoard_subLabelsCrv", deco, sub_label_lines,
                 0.08, COL_TEXT_SUB, width=1.45, display_type=0, mode_plug=artwork_mode_plug)

    cmds.addAttr(master, ln="rtBoardScreenLeft", dt="string")
    cmds.setAttr(master + ".rtBoardScreenLeft", screen_left, type="string")
    if modern:
        from .expressions import mix
        for i, group in enumerate(apart):
            # morphs with keys that shared a handle on the board before
            _never_above_one([(k, t, cmds.connectionInfo(attr_map[t], sourceFromDestination=True), attr_map[t])
                              for k, t in enumerate(sorted(group))
                              if t in attr_map and cmds.connectionInfo(attr_map[t], isDestination=True)],
                             "Apart{}".format(i))
        for role in virtual:
            attr_map.pop(role)
        mirror=None
        if seats:
            from .face_plan import mirrors
            mirror=mirrors(seats)
        if loose and loose["twins"] is not None:
            mirror=loose["twins"]
        mix(master,attr_map,roles,sources,handles,mirror,loose)
        import json
        locations={t:"Face" for t in shown}
        for title,items in aux_sections:
            locations.update(dict.fromkeys(items,title))
        for block in around["blocks"] if around else ():
            locations.update((t,block.title) for control in block.items for t in control.names)
        cmds.addAttr(master,ln="rtBoardLocations",dt="string")
        cmds.setAttr(master+".rtBoardLocations",json.dumps(locations),type="string")
    # Activate non-selectable artwork selection guard
    _ensure_deco_selection_guard()

    return root, master, handles, attr_map, (W, Hh)


# --- Face Board View (dedicated ortho camera + torn-off panel) --------------------------
def _board_roots():
    out = []
    for node in nodes_with_attr("rtFacialControlRole"):
        try:
            if cmds.getAttr(node + ".rtFacialControlRole") == BOARD_ROLE:
                out.append(node)
        except Exception:
            pass
    return out


def _meant_root(roots):
    """With a board for each character: the board or the character that is selected."""
    if len(roots) < 2:
        return roots[0]
    from . import character, facial_rig

    picked = cmds.ls(selection=True, long=True, objectsOnly=True) or []
    for r in roots:
        if any(n == r or n.startswith(r + "|") for n in picked):
            return r
    with character.scope(facial_rig.meant_character()):
        return next((r for r in roots if facial_rig._is_my_root(r)), roots[0])


def close_face_board_view():
    if cmds.window(VIEW_WINDOW, exists=True):
        cmds.deleteUI(VIEW_WINDOW)


def open_face_board_view():
    """Open a standard window showing only the curve-based face board through its ortho camera."""
    roots = _board_roots()
    if not roots:
        raise RuntimeError("Build the Face Controller first.")
    root = _meant_root(roots)
    masters = [c for c in (cmds.listRelatives(root, children=True, type="transform", fullPath=True) or [])
               if "Facial_Master_ctrl" in short_name(c)]
    if not masters:
        raise RuntimeError("Face board master control not found.")
    master = masters[0]

    cam = None
    for c in cmds.listRelatives(root, children=True, type="transform", fullPath=True) or []:
        if cmds.listRelatives(c, shapes=True, type="camera"):
            cam = c
    bb = cmds.exactWorldBoundingBox(master)
    cx, cy, cz = (bb[0] + bb[3]) * 0.5, (bb[1] + bb[4]) * 0.5, bb[5]
    bw, bh = max(bb[3] - bb[0], 1e-4), max(bb[4] - bb[1], 1e-4)
    aspect = bw / bh

    win_h = 860
    win_w = int(round(win_h * aspect))
    if win_w > 1120:
        win_w = 1120
        win_h = int(round(win_w / aspect))
    elif win_w < 560:
        win_w = 560
        win_h = int(round(win_w / aspect))
    win_h = max(460, min(940, win_h))

    if not cam:
        cam, cam_shape = cmds.camera(orthographic=True, name="FaceBoard_cam")
        cam = cmds.ls(cmds.parent(cam, root)[0], long=True)[0]
        cmds.setAttr(cam + ".visibility", 0)
    cam_shape = cmds.listRelatives(cam, shapes=True, type="camera", fullPath=True)[0]
    cmds.xform(cam, ws=True, t=(cx, cy, cz + max(bw, bh) * 2.0))
    cmds.xform(cam, ws=True, ro=(0, 0, 0))
    try:
        cmds.setAttr(cam_shape + ".renderable", 0)
    except Exception:
        pass
    win_aspect = win_w / float(max(win_h, 1))
    ortho_w = max(bw * 1.06, bh * 1.06 * win_aspect)
    cmds.setAttr(cam_shape + ".orthographicWidth", ortho_w)
    cmds.setAttr(cam_shape + ".nearClipPlane", 0.01)
    cmds.setAttr(cam_shape + ".farClipPlane", max(bw, bh) * 10.0)

    close_face_board_view()
    win = cmds.window(
        VIEW_WINDOW,
        title="Face Board",
        widthHeight=(win_w, win_h),
        minimizeButton=True,
        maximizeButton=True,
        sizeable=True,
    )
    layout = cmds.paneLayout(configuration="single")
    if cmds.modelPanel(VIEW_PANEL, exists=True):
        cmds.modelPanel(VIEW_PANEL, edit=True, parent=layout, camera=cam, menuBarVisible=False)
        panel = VIEW_PANEL
    else:
        panel = cmds.modelPanel(VIEW_PANEL, camera=cam, menuBarVisible=False, label="Face Board")
    cmds.modelEditor(
        panel, edit=True, displayAppearance="wireframe", displayLights="default", grid=False,
        headsUpDisplay=False, allObjects=False, nurbsCurves=True, polymeshes=False,
        selectionHiliteDisplay=True, manipulators=True, cameras=False, locators=False,
        joints=False, displayTextures=False, shadows=False,
    )
    try:
        cmds.modelEditor(panel, edit=True, toolbars=False)
    except Exception:
        pass
    cmds.showWindow(win)
    try:
        from .studio import board_tooltips
        board_tooltips(panel,master)
    except Exception as exc:
        cmds.warning("Face Board hover: "+str(exc))
    _ensure_deco_selection_guard()
    prev = cmds.ls(selection=True, long=True) or []
    try:
        cmds.select(root, replace=True)
        cmds.isolateSelect(panel, state=True)
        cmds.isolateSelect(panel, addDagObject=root)
    except Exception:
        pass
    if prev:
        cmds.select(prev, replace=True)
    else:
        cmds.select(clear=True)
    return panel
