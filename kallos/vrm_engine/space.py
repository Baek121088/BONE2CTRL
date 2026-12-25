"""Coordinate-space conversion glTF -> target (Maya).

glTF and Maya are both right-handed and Y-up, so no axis swap or handedness
flip is needed. Two optional changes are applied:

* ``scale``   : unit scale (glTF meters -> Maya centimeters = 100).
* ``flip_y180``: rotate the whole asset 180 degrees about Y. VRM 0.x avatars
  face -Z in glTF space while VRM 1.0 avatars face +Z; flipping VRM 0.x makes
  every avatar face +Z (Maya front view).

Both are a similarity transform S = s * R (R = diag(-1, 1, -1) or I). It is a
proper rotation, so triangle winding and tangent handedness are unchanged.
Every local transform M becomes S M S^-1, which keeps hierarchies, inverse
bind matrices and animation consistent.
"""


class Space(object):
    def __init__(self, scale=1.0, flip_y180=False):
        self.scale = float(scale)
        self.flip = bool(flip_y180)
        self.sx = -1.0 if self.flip else 1.0
        self.sz = -1.0 if self.flip else 1.0

    @property
    def identity(self):
        return self.scale == 1.0 and not self.flip

    def describe(self):
        return {"scale": self.scale, "rotate_y_180": self.flip}

    # -- vectors -------------------------------------------------------------
    def point(self, v):
        s = self.scale
        return [v[0] * s * self.sx, v[1] * s, v[2] * s * self.sz]

    def direction(self, v):
        return [v[0] * self.sx, v[1], v[2] * self.sz]

    def length(self, value):
        return value * self.scale

    def points_flat(self, flat, stride=3):
        """Convert a flat list of positions/deltas (first 3 of every `stride`)."""
        if self.identity:
            return list(flat)
        s, ax, az = self.scale, self.sx * self.scale, self.sz * self.scale
        out = list(flat)
        out[0::stride] = [v * ax for v in flat[0::stride]]
        out[1::stride] = [v * s for v in flat[1::stride]]
        out[2::stride] = [v * az for v in flat[2::stride]]
        return out

    def directions_flat(self, flat, stride=3):
        if not self.flip:
            return list(flat)
        out = list(flat)
        out[0::stride] = [-v for v in flat[0::stride]]
        out[2::stride] = [-v for v in flat[2::stride]]
        return out

    # -- rotations / matrices -------------------------------------------------
    def quat(self, q):
        if not self.flip:
            return list(q)
        return [-q[0], q[1], -q[2], q[3]]

    def quats_flat(self, flat):
        if not self.flip:
            return list(flat)
        out = list(flat)
        out[0::4] = [-v for v in flat[0::4]]
        out[2::4] = [-v for v in flat[2::4]]
        return out

    def matrix(self, m):
        """S M S^-1 for a column-major 4x4."""
        if self.identity:
            return list(m)
        sign = (self.sx, 1.0, self.sz)
        s = self.scale
        out = list(m)
        for c in range(4):
            for r in range(4):
                v = m[c * 4 + r]
                if r < 3 and c < 3:
                    v = v * sign[r] * sign[c]
                elif r < 3 and c == 3:
                    v = v * s * sign[r]
                elif r == 3 and c < 3:
                    v = v * sign[c] / s
                out[c * 4 + r] = v
        return out

    def axis_name(self, axis):
        """Remap a VRM constraint axis name ('PositiveX', 'X', ...) under the flip."""
        if not self.flip or not axis:
            return axis
        swap = {"PositiveX": "NegativeX", "NegativeX": "PositiveX",
                "PositiveZ": "NegativeZ", "NegativeZ": "PositiveZ"}
        return swap.get(axis, axis)
