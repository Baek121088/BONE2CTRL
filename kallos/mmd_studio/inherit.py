# -*- coding: utf-8 -*-
"""The Maya expressions of MMD's inherited bones ("append"): a sleeve, twist or hip bone that takes over a part
of another bone's rotation or movement.

MMD takes the part of the rotation itself, about axes that both bones share. Multiplying the three rotate channels
is not the same: 0,91,0 and 180,89,180 are one pose but their halves are two, so the helper jumped, and where the
two bones have different axes it turned the other way. Only an exact copy may be written channel by channel.

`rotation_lines` and `translation_lines` write an expression, `rotations` reads one back, also those that older
versions wrote. No Maya calls in here.
"""

import math
import re

HALF_TURN = 150.0  # degrees of the source from which on a share smaller than the whole goes back, see rotation_lines
_COPY = re.compile(r"^\s*([\w:|]+)\.rotate([XYZ])\s*=\s*([\w:|]+)\.rotate([XYZ])\s*\*\s*([+-]?\d*\.?\d+)\s*$")
_SHARE = re.compile(r"\$share\s*=\s*([+-]?\d*\.?\d+)\s*;")
_FROM = re.compile(r"deg_to_rad\(\s*([\w:|]+)\.rotateX\s*\)")
_INTO = re.compile(r"(?m)^\s*([\w:|]+)\.rotateX\s*=")


def _same(m):
    return all(abs(m[r][c] - (1.0 if r == c else 0.0)) < 1e-4 for r in range(3) for c in range(3))


def _sum(names, factors):
    """"$x*0.6 + $z*0.8", without the terms that are zero."""
    terms = ["{}*{:.6f}".format(n, f) for n, f in zip(names, factors) if abs(f) > 5e-7]
    return " + ".join(terms) or "0.0"


def rotation_lines(dst, src, ratio, axes):
    """dst turns by `ratio` of the rotation of src.

    `axes` is the 3x3 matrix (rows) that takes a vector from the rest axes of src into those of dst.
    """
    if ratio == 1.0 and _same(axes):
        return ["{}.rotate{} = {}.rotate{} * 1.000000;".format(dst, a, src, a) for a in "XYZ"]
    column = [[axes[r][c] for r in range(3)] for c in range(3)]
    fade = []
    if abs(ratio) < 1.0:
        # Half of 180 degrees to the left or to the right are two poses, and the bone jumped from one to the other.
        # Shortly before that the share goes back to none, or to all of it for more than half: there both sides meet.
        start, wide = math.radians(HALF_TURN / 2.0), math.radians((180.0 - HALF_TURN) / 2.0)
        goal = 0.0 if abs(ratio) <= 0.5 else math.copysign(math.pi / 2.0, ratio)
        fade = [
            "float $e = (atan2($s, $w) - {:.6f}) / {:.6f};".format(start, wide),
            "if ($e > 0.0) $h = $share * ({:.6f}*(2.0*$e*$e*$e - 3.0*$e*$e + 1.0) + {:.6f}*($e*$e*$e - 2.0*$e*$e + $e))"
            " + {:.6f}*(3.0*$e*$e - 2.0*$e*$e*$e);".format(start, wide, goal),
        ]
    # Rotation of src as a quaternion, its angle times the share, its axis in the axes of dst, back to angles
    return [
        "float $share = {:.6f};".format(ratio),
        "float $a = 0.5 * deg_to_rad({}.rotateX);".format(src),
        "float $b = 0.5 * deg_to_rad({}.rotateY);".format(src),
        "float $c = 0.5 * deg_to_rad({}.rotateZ);".format(src),
        "float $x = sin($a)*cos($b)*cos($c) - cos($a)*sin($b)*sin($c);",
        "float $y = cos($a)*sin($b)*cos($c) + sin($a)*cos($b)*sin($c);",
        "float $z = cos($a)*cos($b)*sin($c) - sin($a)*sin($b)*cos($c);",
        "float $w = cos($a)*cos($b)*cos($c) + sin($a)*sin($b)*sin($c);",
        "if ($w < 0.0) { $x = -$x; $y = -$y; $z = -$z; $w = -$w; }",
        "float $s = sqrt($x*$x + $y*$y + $z*$z);",
        "float $h = $share * atan2($s, $w);",
    ] + fade + [        "float $k = $share;",
        "if ($s > 0.0000001) $k = sin($h) / $s;",
        "float $p = $k * ({});".format(_sum(("$x", "$y", "$z"), column[0])),
        "float $q = $k * ({});".format(_sum(("$x", "$y", "$z"), column[1])),
        "float $r = $k * ({});".format(_sum(("$x", "$y", "$z"), column[2])),
        "$w = cos($h);",
        "float $t = 2.0 * ($w*$q - $r*$p);",
        "float $u = atan2(2.0*($w*$p + $q*$r), 1.0 - 2.0*($p*$p + $q*$q));",
        "float $v = atan2(2.0*($w*$r + $p*$q), 1.0 - 2.0*($q*$q + $r*$r));",
        "if (abs($t) > 0.99999999) { $u = 2.0 * atan2($p, $w); $v = 0.0; }",
        "{}.rotateX = rad_to_deg($u);".format(dst),
        "{}.rotateY = rad_to_deg(asin(clamp(-1.0, 1.0, $t)));".format(dst),
        "{}.rotateZ = rad_to_deg($v);".format(dst),
    ]


def translation_lines(dst, src, ratio, base, start, axes):
    """dst moves by `ratio` of what src moved from `start`; `axes` as above, for the parents of the two bones."""
    out = []
    for c, a in enumerate("XYZ"):
        if _same(axes):
            moved = "({}.translate{} - {:.6f})".format(src, a, start[c])
        else:
            moved = "({})".format(_sum(["({}.translate{} - {:.6f})".format(src, x, s) for x, s in zip("XYZ", start)],
                                       [axes[r][c] for r in range(3)]))
        out.append("{}.translate{} = {:.6f} + {} * {:.6f};".format(dst, a, base[c], moved, ratio))
    return out


def rotations(script):
    """[(dst, src, ratio)] of the inherited rotations in an expression, as the names stand there."""
    out, axes = [], {}
    for line in re.split(r"[;\n]", script or ""):
        m = _COPY.match(line)
        if m and m.group(2) == m.group(4):
            axes.setdefault((m.group(1), m.group(3), float(m.group(5))), set()).add(m.group(2))
    out += [key for key, seen in axes.items() if len(seen) == 3]
    share, src, dst = _SHARE.search(script or ""), _FROM.search(script or ""), _INTO.search(script or "")
    if share and src and dst:
        out.append((dst.group(1), src.group(1), float(share.group(1))))
    return out
