"""Small math helpers. Matrices are flat 16-lists in glTF column-major order.

Note for Maya: a glTF column-major list read row-major is the transpose, which
is exactly Maya's row-vector convention, so these lists can be passed to
``om.MMatrix(list)`` unchanged.
"""

import math

IDENTITY = (1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            0.0, 0.0, 0.0, 1.0)


def mat_mul(a, b):
    """a * b (column-major, column-vector convention)."""
    out = [0.0] * 16
    for c in range(4):
        for r in range(4):
            out[c * 4 + r] = (a[0 * 4 + r] * b[c * 4 + 0] + a[1 * 4 + r] * b[c * 4 + 1]
                              + a[2 * 4 + r] * b[c * 4 + 2] + a[3 * 4 + r] * b[c * 4 + 3])
    return out


def compose_trs(t, q, s):
    x, y, z, w = q
    sx, sy, sz = s
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return [
        (1 - 2 * (yy + zz)) * sx, (2 * (xy + wz)) * sx, (2 * (xz - wy)) * sx, 0.0,
        (2 * (xy - wz)) * sy, (1 - 2 * (xx + zz)) * sy, (2 * (yz + wx)) * sy, 0.0,
        (2 * (xz + wy)) * sz, (2 * (yz - wx)) * sz, (1 - 2 * (xx + yy)) * sz, 0.0,
        t[0], t[1], t[2], 1.0,
    ]


def decompose(m):
    """Matrix -> (translation, quaternion xyzw, scale). Negative determinant goes to scale.x."""
    t = [m[12], m[13], m[14]]
    cx = [m[0], m[1], m[2]]
    cy = [m[4], m[5], m[6]]
    cz = [m[8], m[9], m[10]]
    sx = math.sqrt(sum(v * v for v in cx))
    sy = math.sqrt(sum(v * v for v in cy))
    sz = math.sqrt(sum(v * v for v in cz))
    det = (cx[0] * (cy[1] * cz[2] - cy[2] * cz[1]) - cy[0] * (cx[1] * cz[2] - cx[2] * cz[1])
           + cz[0] * (cx[1] * cy[2] - cx[2] * cy[1]))
    if det < 0:
        sx = -sx
    rx = [v / sx for v in cx] if sx else [1.0, 0.0, 0.0]
    ry = [v / sy for v in cy] if sy else [0.0, 1.0, 0.0]
    rz = [v / sz for v in cz] if sz else [0.0, 0.0, 1.0]
    m00, m10, m20 = rx
    m01, m11, m21 = ry
    m02, m12, m22 = rz
    tr = m00 + m11 + m22
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        q = [(m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s, 0.25 * s]
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2
        q = [0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s]
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2
        q = [(m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s]
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2
        q = [(m02 + m20) / s, (m12 + m21) / s, 0.25 * s, (m10 - m01) / s]
    return t, q, [sx, sy, sz]


def mat_inverse(m):
    """General 4x4 inverse of a column-major matrix."""
    a = [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    inv = [[float(r == c) for c in range(4)] for r in range(4)]
    for col in range(4):
        piv = max(range(col, 4), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-30:
            raise ValueError("singular matrix")
        a[col], a[piv] = a[piv], a[col]
        inv[col], inv[piv] = inv[piv], inv[col]
        p = a[col][col]
        a[col] = [v / p for v in a[col]]
        inv[col] = [v / p for v in inv[col]]
        for r in range(4):
            if r != col:
                f = a[r][col]
                if f:
                    a[r] = [x - f * y for x, y in zip(a[r], a[col])]
                    inv[r] = [x - f * y for x, y in zip(inv[r], inv[col])]
    return [inv[r][c] for c in range(4) for r in range(4)]


def srgb_gamma_to_linear(v):
    """Same 2.2 power curve three-vrm/UniVRM use when migrating VRM0 colors."""
    return math.pow(v, 2.2) if v > 0 else 0.0
