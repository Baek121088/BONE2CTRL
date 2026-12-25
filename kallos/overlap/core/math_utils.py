"""Pure-math Quaternion, Matrix, Euler unwrapping, Falloff Ramp, Wind Noise, and RDP utilities.

Convention:
- Vectors are 3D column vectors in NumPy (`shape=(3,)`).
- Quaternions are stored as `[x, y, z, w]` (matching Maya's MQuaternion layout),
  using standard Hamilton composition where `q_world = quat_multiply(q_parent, q_local)`
  and `quat_rotate_vec(quat_multiply(q1, q2), v) == quat_rotate_vec(q1, quat_rotate_vec(q2, v))`.
- Maya 4x4 row-major matrices (`v_row' = v_row * M_maya`) convert cleanly via
  `maya_matrix_to_pos_quat` / `pos_quat_to_maya_matrix`.
"""

from __future__ import annotations

import math
from typing import Iterable, List, Optional, Sequence, Tuple

from ._np_compat import np

from ..constants import ROTATE_ORDERS

EPS = 1e-10
TWO_PI = 2.0 * math.pi


# ---------------------------------------------------------------------------
# Vector utilities
# ---------------------------------------------------------------------------

def vec3(x: float = 0.0, y: float = 0.0, z: float = 0.0) -> np.ndarray:
    return np.array([float(x), float(y), float(z)], dtype=np.float64)


def safe_normalize(v: np.ndarray, fallback: Optional[np.ndarray] = None) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < EPS:
        if fallback is not None:
            return np.array(fallback, dtype=np.float64)
        return np.array([1.0, 0.0, 0.0], dtype=np.float64)
    return v / n


# ---------------------------------------------------------------------------
# Quaternion utilities ([x, y, z, w])
# ---------------------------------------------------------------------------

def quat_identity() -> np.ndarray:
    return np.array([0.0, 0.0, 0.0, 1.0], dtype=np.float64)


def quat_normalize(q: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(q))
    if n < EPS:
        return quat_identity()
    return q / n


def quat_conjugate(q: np.ndarray) -> np.ndarray:
    return np.array([-q[0], -q[1], -q[2], q[3]], dtype=np.float64)


def quat_inverse(q: np.ndarray) -> np.ndarray:
    n2 = float(np.dot(q, q))
    if n2 < EPS:
        return quat_identity()
    return np.array([-q[0] / n2, -q[1] / n2, -q[2] / n2, q[3] / n2], dtype=np.float64)


def quat_multiply(q1: np.ndarray, q2: np.ndarray) -> np.ndarray:
    """Hamilton product `q1 * q2` (applies q2 first, then q1)."""
    x1, y1, z1, w1 = q1
    x2, y2, z2, w2 = q2
    return np.array(
        [
            w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
            w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2,
            w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2,
            w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2,
        ],
        dtype=np.float64,
    )


def quat_rotate_vec(q: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Rotate a 3D vector `v` by unit quaternion `q`."""
    qv = q[:3]
    qw = q[3]
    t = 2.0 * np.cross(qv, v)
    return v + qw * t + np.cross(qv, t)


def quat_slerp(q1: np.ndarray, q2: np.ndarray, t: float) -> np.ndarray:
    """Hemisphere-corrected shortest-path spherical linear interpolation."""
    t = max(0.0, min(1.0, float(t)))
    q1 = quat_normalize(q1)
    q2 = quat_normalize(q2)
    dot = float(np.dot(q1, q2))
    if dot < 0.0:
        q2 = -q2
        dot = -dot
    if dot > 0.9995:
        return quat_normalize(q1 + t * (q2 - q1))
    dot = min(1.0, max(-1.0, dot))
    theta_0 = math.acos(dot)
    sin_theta_0 = math.sin(theta_0)
    if abs(sin_theta_0) < EPS:
        return q1.copy()
    theta = theta_0 * t
    s0 = math.cos(theta) - dot * math.sin(theta) / sin_theta_0
    s1 = math.sin(theta) / sin_theta_0
    return quat_normalize(s0 * q1 + s1 * q2)


def axis_angle_to_quat(axis: np.ndarray, angle_rad: float) -> np.ndarray:
    half = 0.5 * float(angle_rad)
    s = math.sin(half)
    c = math.cos(half)
    ax = safe_normalize(axis)
    return np.array([ax[0] * s, ax[1] * s, ax[2] * s, c], dtype=np.float64)


def quat_to_rotvec(q: np.ndarray) -> np.ndarray:
    """Logarithm map: unit quaternion -> shortest-arc rotation vector `axis * angle` (rad)."""
    qn = quat_normalize(q)
    if qn[3] < 0.0:
        qn = -qn
    v = qn[:3]
    v_norm = float(np.linalg.norm(v))
    if v_norm < EPS:
        return np.zeros(3, dtype=np.float64)
    angle = 2.0 * math.atan2(v_norm, min(1.0, max(-1.0, float(qn[3]))))
    return (v / v_norm) * angle


def rotvec_to_quat(rotvec: np.ndarray) -> np.ndarray:
    """Exponential map: rotation vector `axis * angle` (rad) -> unit quaternion."""
    angle = float(np.linalg.norm(rotvec))
    if angle < EPS:
        return np.array([0.5 * rotvec[0], 0.5 * rotvec[1], 0.5 * rotvec[2], 1.0], dtype=np.float64)
    axis = rotvec / angle
    return axis_angle_to_quat(axis, angle)


def quat_from_two_vectors(v_from: np.ndarray, v_to: np.ndarray) -> np.ndarray:
    """Shortest-arc unit quaternion rotating `v_from` onto `v_to`."""
    u = safe_normalize(v_from)
    v = safe_normalize(v_to)
    dot = float(np.dot(u, v))
    if dot > 1.0 - 1e-9:
        return quat_identity()
    if dot < -1.0 + 1e-9:
        # 180-degree rotation around any orthogonal axis
        ortho = np.cross(np.array([1.0, 0.0, 0.0]), u)
        if float(np.linalg.norm(ortho)) < 1e-5:
            ortho = np.cross(np.array([0.0, 1.0, 0.0]), u)
        return axis_angle_to_quat(safe_normalize(ortho), math.pi)
    c = np.cross(u, v)
    q = np.array([c[0], c[1], c[2], 1.0 + dot], dtype=np.float64)
    return quat_normalize(q)


def quat_swing_twist(q: np.ndarray, twist_axis: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Decompose unit quaternion `q` into `q_swing * q_twist` around `twist_axis`."""
    qn = quat_normalize(q)
    if qn[3] < 0.0:
        qn = -qn
    axis = safe_normalize(twist_axis)
    proj = float(np.dot(qn[:3], axis)) * axis
    q_twist = np.array([proj[0], proj[1], proj[2], qn[3]], dtype=np.float64)
    if float(np.linalg.norm(q_twist)) < EPS:
        q_twist = quat_identity()
    else:
        q_twist = quat_normalize(q_twist)
    q_swing = quat_normalize(quat_multiply(qn, quat_conjugate(q_twist)))
    return q_swing, q_twist


def clamp_quat_cone(
    q_rel: np.ndarray,
    aim_axis: np.ndarray,
    max_angle_rad: float,
    softness: float = 0.0,
) -> np.ndarray:
    """Clamp swing deflection of relative rotation `q_rel` to a cone of `max_angle_rad`."""
    if max_angle_rad >= math.pi - 1e-4:
        return quat_normalize(q_rel)
    q_swing, q_twist = quat_swing_twist(q_rel, aim_axis)
    rv = quat_to_rotvec(q_swing)
    angle = float(np.linalg.norm(rv))
    if angle <= max_angle_rad or angle < EPS:
        return quat_normalize(q_rel)
    if softness > 0.0:
        # Smooth asymptotic soft-limit knee above (1-softness)*max_angle
        excess = angle - max_angle_rad
        clamped = max_angle_rad + softness * math.tanh(excess / max(softness, EPS))
        clamped = min(clamped, math.pi - 1e-4)
    else:
        clamped = max_angle_rad
    q_swing_clamped = rotvec_to_quat((rv / angle) * clamped)
    return quat_normalize(quat_multiply(q_swing_clamped, q_twist))


# ---------------------------------------------------------------------------
# Rotation Matrix & Maya 4x4 Matrix Conversions
# ---------------------------------------------------------------------------

def quat_to_matrix3(q: np.ndarray) -> np.ndarray:
    """Convert unit quaternion `[x, y, z, w]` to 3x3 column-vector rotation matrix."""
    x, y, z, w = quat_normalize(q)
    xx, yy, zz = x * x, y * y, z * z
    xy, xz, yz = x * y, x * z, y * z
    wx, wy, wz = w * x, w * y, w * z
    return np.array(
        [
            [1.0 - 2.0 * (yy + zz), 2.0 * (xy - wz), 2.0 * (xz + wy)],
            [2.0 * (xy + wz), 1.0 - 2.0 * (xx + zz), 2.0 * (yz - wx)],
            [2.0 * (xz - wy), 2.0 * (yz + wx), 1.0 - 2.0 * (xx + yy)],
        ],
        dtype=np.float64,
    )


def matrix3_to_quat(R: np.ndarray) -> np.ndarray:
    """Numerically stable Shepperd method converting 3x3 rotation matrix to `[x, y, z, w]`."""
    m00, m01, m02 = R[0, 0], R[0, 1], R[0, 2]
    m10, m11, m12 = R[1, 0], R[1, 1], R[1, 2]
    m20, m21, m22 = R[2, 0], R[2, 1], R[2, 2]
    tr = m00 + m11 + m22

    if tr > 0.0:
        s = math.sqrt(tr + 1.0) * 2.0
        w = 0.25 * s
        x = (m21 - m12) / s
        y = (m02 - m20) / s
        z = (m10 - m01) / s
    elif m00 > m11 and m00 > m22:
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2.0
        w = (m21 - m12) / s
        x = 0.25 * s
        y = (m01 + m10) / s
        z = (m02 + m20) / s
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2.0
        w = (m02 - m20) / s
        x = (m01 + m10) / s
        y = 0.25 * s
        z = (m12 + m21) / s
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2.0
        w = (m10 - m01) / s
        x = (m02 + m20) / s
        y = (m12 + m21) / s
        z = 0.25 * s

    return quat_normalize(np.array([x, y, z, w], dtype=np.float64))


def maya_matrix_to_pos_quat(m16: Sequence[float]) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Decompose a Maya 16-float row-major transform matrix into `(pos, quat, scale)`.

    In Maya, row 0/1/2 are the world basis X/Y/Z axes (possibly scaled) and row 3 is translation.
    """
    m = np.asarray(m16, dtype=np.float64).reshape(4, 4)
    pos = m[3, :3].copy()
    # Maya's row-major upper 3x3 is the transpose of standard column-vector R @ diag(scale).
    col_x = m[0, :3]
    col_y = m[1, :3]
    col_z = m[2, :3]
    sx = float(np.linalg.norm(col_x))
    sy = float(np.linalg.norm(col_y))
    sz = float(np.linalg.norm(col_z))

    ux = col_x / sx if sx > EPS else np.array([1.0, 0.0, 0.0])
    uy = col_y / sy if sy > EPS else np.array([0.0, 1.0, 0.0])
    uz = col_z / sz if sz > EPS else np.array([0.0, 0.0, 1.0])

    # Column-vector rotation matrix has ux, uy, uz as its columns
    R = np.column_stack([ux, uy, uz])
    # Handle negative determinant (mirrored rig scale) cleanly
    if float(np.linalg.det(R)) < 0.0:
        sz = -sz
        R[:, 2] = -R[:, 2]

    # Gram-Schmidt re-orthonormalize in case of slight shear
    R[:, 0] = safe_normalize(R[:, 0])
    R[:, 1] = safe_normalize(R[:, 1] - np.dot(R[:, 0], R[:, 1]) * R[:, 0])
    R[:, 2] = np.cross(R[:, 0], R[:, 1])

    q = matrix3_to_quat(R)
    return pos, q, np.array([sx, sy, sz], dtype=np.float64)


def pos_quat_to_maya_matrix(
    pos: np.ndarray,
    quat: np.ndarray,
    scale: Optional[np.ndarray] = None,
) -> List[float]:
    """Convert `(pos, quat, scale)` back into a Maya 16-float row-major matrix list."""
    R = quat_to_matrix3(quat)
    if scale is not None:
        R = R * np.asarray(scale, dtype=np.float64)[np.newaxis, :]
    m = np.eye(4, dtype=np.float64)
    m[:3, :3] = R.T
    m[3, :3] = pos
    return m.reshape(16).tolist()


# ---------------------------------------------------------------------------
# Euler <-> Quaternion (ALL 6 Maya rotateOrders + Continuous Unwrapping!)
# ---------------------------------------------------------------------------

# Maps rotateOrder -> (first_axis_idx, second_axis_idx, third_axis_idx, is_even_cyclic)
# Maya applies i first, then j, then k -> R = Rk(tk) @ Rj(tj) @ Ri(ti)
_ORDER_SPECS = {
    "xyz": (0, 1, 2, True),
    "yzx": (1, 2, 0, True),
    "zxy": (2, 0, 1, True),
    "xzy": (0, 2, 1, False),
    "yxz": (1, 0, 2, False),
    "zyx": (2, 1, 0, False),
}

_AXIS_VECTORS = (
    np.array([1.0, 0.0, 0.0], dtype=np.float64),
    np.array([0.0, 1.0, 0.0], dtype=np.float64),
    np.array([0.0, 0.0, 1.0], dtype=np.float64),
)


def euler_to_quat(
    rx: float,
    ry: float,
    rz: float,
    rotate_order: str = "xyz",
    degrees: bool = True,
) -> np.ndarray:
    """Convert Maya Euler angles `(rx, ry, rz)` with `rotate_order` to unit quaternion."""
    angles = [rx, ry, rz]
    if degrees:
        angles = [math.radians(a) for a in angles]
    i, j, k, _ = _ORDER_SPECS[rotate_order.lower()]
    qi = axis_angle_to_quat(_AXIS_VECTORS[i], angles[i])
    qj = axis_angle_to_quat(_AXIS_VECTORS[j], angles[j])
    qk = axis_angle_to_quat(_AXIS_VECTORS[k], angles[k])
    # Apply i, then j, then k -> qk * qj * qi
    return quat_normalize(quat_multiply(qk, quat_multiply(qj, qi)))


def _decompose_euler_branches(R: np.ndarray, rotate_order: str) -> List[np.ndarray]:
    """Return both mathematically equivalent Euler angle branches (rad) for rotation matrix R."""
    i, j, k, is_even = _ORDER_SPECS[rotate_order.lower()]
    sign = 1.0 if is_even else -1.0

    sin_j = max(-1.0, min(1.0, -sign * float(R[k, i])))
    cos_j_sq = max(0.0, 1.0 - sin_j * sin_j)
    cos_j = math.sqrt(cos_j_sq)

    branches: List[np.ndarray] = []
    if cos_j > 1e-6:
        # Branch 1: cos_j > 0
        tj1 = math.asin(sin_j)
        ti1 = math.atan2(sign * float(R[k, j]), float(R[k, k]))
        tk1 = math.atan2(sign * float(R[j, i]), float(R[i, i]))
        e1 = np.zeros(3, dtype=np.float64)
        e1[i], e1[j], e1[k] = ti1, tj1, tk1
        branches.append(e1)

        # Branch 2: equivalent flipped branch (cos_j < 0)
        tj2 = math.pi - tj1 if tj1 >= 0.0 else -math.pi - tj1
        ti2 = math.atan2(-sign * float(R[k, j]), -float(R[k, k]))
        tk2 = math.atan2(-sign * float(R[j, i]), -float(R[i, i]))
        e2 = np.zeros(3, dtype=np.float64)
        e2[i], e2[j], e2[k] = ti2, tj2, tk2
        branches.append(e2)
    else:
        # Gimbal lock: sin_j is +/-1 -> tk is free; pick tk = 0 and solve ti cleanly
        tj = math.copysign(0.5 * math.pi, sin_j)
        tk = 0.0
        # For even: R[i, j] = sin(ti*sin_j - tk)*..., easier & exact via R[j, j] & R[i, j]
        # Let's derive uniformly: when tk = 0, R = Rj(±pi/2) @ Ri(ti)
        # R[j, j] = cos(ti), R[i, j] = -sign * (-sin_j) * sin(ti)? Wait: verify directly:
        # For xyz (even, sign=+1): R = Ry(±pi/2) @ Rx(ti)
        #   Ry(+pi/2)@Rx(ti) => row0=[0, sin(ti), cos(ti)], row1=[0, cos(ti), -sin(ti)], row2=[-1,0,0]
        #   So R[0, 1] = +sin(ti), R[1, 1] = cos(ti) => R[i, j] = sin_j * sin(ti) * sign?
        # Check xzy (odd, sign=-1): R = Rz(±pi/2) @ Rx(ti)
        #   Rz(+pi/2)@Rx(ti) => row0=[0, -cos(ti), sin(ti)], row1=[1,0,0], row2=[0, sin(ti), cos(ti)]
        #   Here i=0, j=2, k=1 => R[i, j] = R[0, 2] = +sin(ti), R[j, j] = R[2, 2] = cos(ti)!
        # Check yxz (odd, sign=-1): R = Rx(±pi/2) @ Ry(ti), i=1, j=0, k=2
        #   Rx(+pi/2)@Ry(ti) => row0=[cos(ti), 0, sin(ti)], row1=[sin(ti), 0, -cos(ti)], row2=[0, 1, 0]
        #   R[i, j] = R[1, 0] = +sin(ti), R[j, j] = R[0, 0] = cos(ti)!
        # Check zyx (odd, sign=-1): R = Ry(±pi/2) @ Rz(ti), i=2, j=1, k=0
        #   Ry(+pi/2)@Rz(ti) => row0=[0, 0, 1], row1=[sin(ti), cos(ti), 0], row2=[-cos(ti), sin(ti), 0]
        #   R[i, j] = R[2, 1] = +sin(ti), R[j, j] = R[1, 1] = cos(ti)!
        # Universally for ALL 6 orders at tk = 0:
        #   R[i, j] = sin_j * sin(ti), R[j, j] = cos(ti)!!
        ti = math.atan2(math.copysign(1.0, sin_j) * float(R[i, j]), float(R[j, j]))
        e1 = np.zeros(3, dtype=np.float64)
        e1[i], e1[j], e1[k] = ti, tj, tk
        branches.append(e1)

    return branches


def _wrap_angle_near(angle: float, reference: float) -> float:
    """Shift `angle` by integer multiples of 2*pi to be closest to `reference`."""
    diff = (angle - reference + math.pi) % TWO_PI - math.pi
    return reference + diff


def quat_to_euler(
    q: np.ndarray,
    rotate_order: str = "xyz",
    prev_euler: Optional[Sequence[float]] = None,
    degrees: bool = True,
) -> np.ndarray:
    """Convert unit quaternion to Maya Euler angles with optional continuous unwrapping.

    If `prev_euler` is provided (in the same unit as `degrees`), selects the mathematically
    equivalent Euler branch and 2*pi winding that minimizes angular jump from `prev_euler` —
    preventing gimbal flips directly at the solver level.
    """
    R = quat_to_matrix3(q)
    branches = _decompose_euler_branches(R, rotate_order)

    if prev_euler is None:
        best = branches[0]
    else:
        prev_rad = np.array(
            [math.radians(a) for a in prev_euler] if degrees else prev_euler,
            dtype=np.float64,
        )
        i, j, k, is_even = _ORDER_SPECS[rotate_order.lower()]
        # If in gimbal lock (only 1 branch), keep tk matched to prev_rad[k] and shift ti accordingly
        if len(branches) == 1:
            e = branches[0].copy()
            sin_j = 1.0 if e[j] > 0.0 else -1.0
            delta_k = prev_rad[k] - e[k]
            e[k] = prev_rad[k]
            # Coupling at gimbal lock: for even orders ti - sin_j*tk = const; for odd ti + sin_j*tk = const
            if is_even:
                e[i] = _wrap_angle_near(e[i] + sin_j * delta_k, prev_rad[i])
            else:
                e[i] = _wrap_angle_near(e[i] - sin_j * delta_k, prev_rad[i])
            e[j] = _wrap_angle_near(e[j], prev_rad[j])
            best = e
        else:
            best = None
            best_dist = float("inf")
            for cand in branches:
                unwrapped = np.array(
                    [_wrap_angle_near(cand[idx], prev_rad[idx]) for idx in range(3)],
                    dtype=np.float64,
                )
                dist = float(np.sum((unwrapped - prev_rad) ** 2))
                if dist < best_dist:
                    best_dist = dist
                    best = unwrapped

    if degrees:
        return np.degrees(best)
    return best


def unwrap_euler_sequence(
    quats: Sequence[np.ndarray],
    rotate_order: str = "xyz",
    initial_euler_deg: Optional[Sequence[float]] = None,
) -> np.ndarray:
    """Convert a time sequence of quaternions into a continuous gimbal-safe Euler array (deg)."""
    n = len(quats)
    out = np.zeros((n, 3), dtype=np.float64)
    prev = initial_euler_deg
    for idx, q in enumerate(quats):
        e = quat_to_euler(q, rotate_order=rotate_order, prev_euler=prev, degrees=True)
        out[idx] = e
        prev = e
    return out


def euler_filter(eulers: np.ndarray, rotate_order: str = "xyz", half_turn: float = 180.0) -> np.ndarray:
    """Pick, per frame, the equivalent Euler triple closest to the previous frame (no flips / spins).

    Every row still describes exactly the same rotation. `half_turn` is 180 for degrees, pi for radians.
    """
    out = np.array(eulers, dtype=np.float64)
    full = 2.0 * half_turn
    middle = "xyz".index(rotate_order[1])
    for i in range(1, len(out)):
        prev = out[i - 1]
        flipped = out[i] + half_turn
        flipped[middle] = half_turn - out[i, middle]
        near = [e - full * np.round((e - prev) / full) for e in (out[i], flipped)]
        out[i] = min(near, key=lambda e: float(np.sum(np.abs(e - prev))))
    return out


# ---------------------------------------------------------------------------
# Falloff Ramp (Fritsch-Carlson Monotone Cubic Hermite Spline)
# ---------------------------------------------------------------------------

class FalloffRamp:
    """Smooth monotone Hermite falloff curve over u in [0.0, 1.0] -> [0.0, 1.0]."""

    def __init__(self, points: Sequence[Tuple[float, float]]) -> None:
        cleaned = sorted(
            [(max(0.0, min(1.0, float(x))), max(0.0, min(1.0, float(y)))) for x, y in points],
            key=lambda p: p[0],
        )
        # Deduplicate coincident x positions
        dedup: List[Tuple[float, float]] = []
        for x, y in cleaned:
            if dedup and abs(x - dedup[-1][0]) < 1e-6:
                dedup[-1] = (x, y)
            else:
                dedup.append((x, y))
        if not dedup:
            dedup = [(0.0, 1.0), (1.0, 1.0)]
        self.points = dedup
        self._tangents = self._compute_monotone_tangents()

    def _compute_monotone_tangents(self) -> List[float]:
        n = len(self.points)
        if n <= 1:
            return [0.0] * n
        xs = [p[0] for p in self.points]
        ys = [p[1] for p in self.points]
        deltas = [(ys[i + 1] - ys[i]) / max(xs[i + 1] - xs[i], EPS) for i in range(n - 1)]
        m = [0.0] * n
        m[0] = deltas[0]
        m[-1] = deltas[-1]
        for i in range(1, n - 1):
            if deltas[i - 1] * deltas[i] <= 0.0:
                m[i] = 0.0
            else:
                m[i] = 0.5 * (deltas[i - 1] + deltas[i])
        # Fritsch-Carlson monotonicity clamp
        for i in range(n - 1):
            if abs(deltas[i]) < EPS:
                m[i] = 0.0
                m[i + 1] = 0.0
            else:
                alpha = m[i] / deltas[i]
                beta = m[i + 1] / deltas[i]
                hypot = math.hypot(alpha, beta)
                if hypot > 3.0:
                    scale = 3.0 / hypot
                    m[i] = scale * alpha * deltas[i]
                    m[i + 1] = scale * beta * deltas[i]
        return m

    def evaluate(self, u: float) -> float:
        u = max(0.0, min(1.0, float(u)))
        pts = self.points
        if len(pts) == 1 or u <= pts[0][0]:
            return pts[0][1]
        if u >= pts[-1][0]:
            return pts[-1][1]
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            if x0 <= u <= x1:
                h = max(x1 - x0, EPS)
                t = (u - x0) / h
                t2 = t * t
                t3 = t2 * t
                h00 = 2.0 * t3 - 3.0 * t2 + 1.0
                h10 = t3 - 2.0 * t2 + t
                h01 = -2.0 * t3 + 3.0 * t2
                h11 = t3 - t2
                val = h00 * y0 + h10 * h * self._tangents[i] + h01 * y1 + h11 * h * self._tangents[i + 1]
                return max(0.0, min(1.0, val))
        return pts[-1][1]

    def sample_chain(self, count: int) -> List[float]:
        if count <= 1:
            return [self.evaluate(1.0)]
        return [self.evaluate(i / float(count - 1)) for i in range(count)]


# ---------------------------------------------------------------------------
# Procedural Wind & Gust Turbulence (Loop-Aware!)
# ---------------------------------------------------------------------------

def evaluate_wind_force(
    time_sec: float,
    node_phase: float,
    direction: np.ndarray,
    strength: float,
    frequency: float,
    turbulence: float,
    loop_period_sec: Optional[float] = None,
) -> np.ndarray:
    """Compute smooth 3D procedural wind acceleration vector with optional exact cycle periodicity."""
    if abs(strength) < EPS:
        return np.zeros(3, dtype=np.float64)

    base_dir = safe_normalize(direction, fallback=np.array([1.0, 0.0, 0.0]))
    # Build orthonormal lateral basis for turbulence gusts
    ref = np.array([0.0, 1.0, 0.0]) if abs(base_dir[1]) < 0.9 else np.array([1.0, 0.0, 0.0])
    side_a = safe_normalize(np.cross(base_dir, ref))
    side_b = safe_normalize(np.cross(base_dir, side_a))

    if loop_period_sec is not None and loop_period_sec > EPS:
        # Snap effective frequency to integer cycles per loop period -> 100% seamless wind!
        cycles = max(1, int(round(max(0.25, frequency) * loop_period_sec)))
        theta = TWO_PI * cycles * (time_sec / loop_period_sec) - node_phase * 0.65
        gust = (
            0.55 * math.sin(theta)
            + 0.30 * math.sin(2.0 * theta + 1.1)
            + 0.15 * math.cos(3.0 * theta - 0.7)
        )
        swirl_a = 0.65 * math.cos(theta + 0.5) + 0.35 * math.sin(2.0 * theta - 0.4)
        swirl_b = 0.60 * math.sin(theta - 1.2) + 0.40 * math.cos(2.0 * theta + 0.9)
    else:
        w = TWO_PI * max(0.05, frequency) * time_sec - node_phase * 0.65
        gust = (
            0.55 * math.sin(w)
            + 0.30 * math.sin(1.93 * w + 1.1)
            + 0.15 * math.sin(3.17 * w - 0.7)
        )
        swirl_a = 0.65 * math.cos(1.27 * w + 0.5) + 0.35 * math.sin(2.41 * w - 0.4)
        swirl_b = 0.60 * math.sin(1.61 * w - 1.2) + 0.40 * math.cos(2.89 * w + 0.9)

    # Steady component + dynamic gust modulation
    axial_mag = strength * (0.65 + 0.35 * gust * (0.5 + turbulence))
    lateral_mag = strength * turbulence * 0.55
    return base_dir * axial_mag + side_a * (lateral_mag * swirl_a) + side_b * (lateral_mag * swirl_b)


# ---------------------------------------------------------------------------
# Smart Key Simplifier (Ramer-Douglas-Peucker with Extrema Preservation)
# ---------------------------------------------------------------------------

def rdp_simplify_keys(
    frames: Sequence[float],
    values: Sequence[float],
    tolerance: float,
    preserve_extrema: bool = True,
) -> List[int]:
    """Return sorted indices of keyframes to keep so linear error stays within `tolerance`.

    Preserving local extrema prevents peak/valley timing from being clipped during cleanup.
    """
    n = len(frames)
    if n <= 2 or tolerance <= 0.0:
        return list(range(n))

    xs = np.asarray(frames, dtype=np.float64)
    ys = np.asarray(values, dtype=np.float64)

    keep = {0, n - 1}
    if preserve_extrema:
        for i in range(1, n - 1):
            d_prev = ys[i] - ys[i - 1]
            d_next = ys[i + 1] - ys[i]
            if d_prev * d_next < 0.0 and (abs(d_prev) > tolerance * 0.5 or abs(d_next) > tolerance * 0.5):
                keep.add(i)

    def _rdp_segment(start_i: int, end_i: int) -> None:
        if end_i - start_i <= 1:
            return
        x0, y0 = xs[start_i], ys[start_i]
        x1, y1 = xs[end_i], ys[end_i]
        dx = x1 - x0
        max_err = -1.0
        split_i = -1
        for idx in range(start_i + 1, end_i):
            t = (xs[idx] - x0) / dx if abs(dx) > EPS else 0.0
            interp = y0 + t * (y1 - y0)
            err = abs(ys[idx] - interp)
            if err > max_err:
                max_err = err
                split_i = idx
        if max_err > tolerance and split_i != -1:
            keep.add(split_i)
            _rdp_segment(start_i, split_i)
            _rdp_segment(split_i, end_i)

    anchors = sorted(keep)
    for a, b in zip(anchors[:-1], anchors[1:]):
        _rdp_segment(a, b)

    return sorted(keep)
