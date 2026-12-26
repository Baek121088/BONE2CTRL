"""Native Autodesk Maya 2025 OpenMaya API 2.0 Plugin — `kallosOverlapSolver` DG Node.

Provides real-time viewport preview of Quaternion Kinetic Procedural and 2nd-Order
Quaternion Spring-Damper overlapping action directly inside Maya 2025's Dependency Graph.

This node is the ONLY implementation of the overlap motion: the bake plays this very node and
records its output (`live_preview.record_live_preview`), so preview and bake cannot diverge.
"""

from __future__ import annotations

import math
from typing import Dict, List, Optional, Tuple

import maya.api.OpenMaya as om

PLUGIN_VENDOR = "BONE2CTRL"
PLUGIN_VERSION = "2.4.0"

# Own name and id so BONE2CTRL never collides with a separately installed ApexOverlap
# (`apex_overlap_plugin` / `apexOverlapSolver`), which Maya would otherwise load instead.
NODE_NAME = "kallosOverlapSolver"
NODE_ID = om.MTypeId(0x0013F7B5)

EPS = 1e-9
TWO_PI = 2.0 * math.pi

MODE_KINETIC, MODE_SPRING, MODE_VERLET = 0, 1, 2
COL_SPHERE, COL_CAPSULE, COL_MESH = 0, 1, 2
MESH_COLLIDER_MARGIN = 0.25

# The motion constants were tuned per frame at this rate; other scene rates are converted to it.
REF_FPS = 24.0

# freeMask bits: the channels of the controller that the solver really drives
FREE_ROT, FREE_POS, FREE_SCALE = (1, 2, 4), (8, 16, 32), 64
FREE_ALL = 127

# Most frames a skipped-frame gap (scrubbing) is caught up in, one step per frame.
MAX_CATCHUP_STEPS = 48


def maya_useNewAPI() -> None:
    """Tell Maya 2025 this plugin uses Python API 2.0 (`maya.api.OpenMaya`)."""
    pass


# ---------------------------------------------------------------------------
# Lightweight OpenMaya 2.0 Quaternion Helpers (Zero External Dependencies!)
# ---------------------------------------------------------------------------

def _mquat_to_rotvec(q: om.MQuaternion) -> om.MVector:
    qn = om.MQuaternion(q).normal()
    if qn.w < 0.0:
        qn = om.MQuaternion(-qn.x, -qn.y, -qn.z, -qn.w)
    v = om.MVector(qn.x, qn.y, qn.z)
    v_len = v.length()
    if v_len < EPS:
        return om.MVector(0.0, 0.0, 0.0)
    angle = 2.0 * math.atan2(v_len, max(-1.0, min(1.0, qn.w)))
    return (v / v_len) * angle


def _rotvec_to_mquat(rv: om.MVector) -> om.MQuaternion:
    angle = rv.length()
    if angle < EPS:
        return om.MQuaternion(0.5 * rv.x, 0.5 * rv.y, 0.5 * rv.z, 1.0).normal()
    axis = rv / angle
    return om.MQuaternion(angle, axis)


def _mquat_slerp(q1: om.MQuaternion, q2: om.MQuaternion, t: float) -> om.MQuaternion:
    t = max(0.0, min(1.0, float(t)))
    a = om.MQuaternion(q1).normal()
    b = om.MQuaternion(q2).normal()
    dot = a.x * b.x + a.y * b.y + a.z * b.z + a.w * b.w
    if dot < 0.0:
        b = om.MQuaternion(-b.x, -b.y, -b.z, -b.w)
        dot = -dot
    if dot > 0.9995:
        return om.MQuaternion(
            a.x + t * (b.x - a.x),
            a.y + t * (b.y - a.y),
            a.z + t * (b.z - a.z),
            a.w + t * (b.w - a.w),
        ).normal()
    dot = max(-1.0, min(1.0, dot))
    theta0 = math.acos(dot)
    sin0 = math.sin(theta0)
    if abs(sin0) < EPS:
        return a
    theta = theta0 * t
    s0 = math.cos(theta) - dot * math.sin(theta) / sin0
    s1 = math.sin(theta) / sin0
    return om.MQuaternion(
        s0 * a.x + s1 * b.x,
        s0 * a.y + s1 * b.y,
        s0 * a.z + s1 * b.z,
        s0 * a.w + s1 * b.w,
    ).normal()


def _mquat_swing_twist(q: om.MQuaternion, axis: om.MVector) -> Tuple[om.MQuaternion, om.MQuaternion]:
    qn = om.MQuaternion(q).normal()
    if qn.w < 0.0:
        qn = om.MQuaternion(-qn.x, -qn.y, -qn.z, -qn.w)
    ax = axis.normal() if axis.length() > EPS else om.MVector(1.0, 0.0, 0.0)
    proj_mag = qn.x * ax.x + qn.y * ax.y + qn.z * ax.z
    qt = om.MQuaternion(ax.x * proj_mag, ax.y * proj_mag, ax.z * proj_mag, qn.w)
    if (qt.x * qt.x + qt.y * qt.y + qt.z * qt.z + qt.w * qt.w) < EPS:
        qt = om.MQuaternion()
    else:
        qt.normalizeIt()
    # Maya MQuaternion multiplication is row-vector (`q_first * q_second`):
    # q = q_twist * q_swing (apply twist then swing) -> q_swing = qt.inverse() * qn
    qs = (qt.inverse() * qn).normal()
    return qs, qt


def _clamp_cone_mquat(q_rel: om.MQuaternion, aim_axis: om.MVector, max_angle_rad: float) -> om.MQuaternion:
    if max_angle_rad >= math.pi - 1e-4:
        return om.MQuaternion(q_rel).normal()
    qs, qt = _mquat_swing_twist(q_rel, aim_axis)
    rv = _mquat_to_rotvec(qs)
    ang = rv.length()
    if ang <= max_angle_rad or ang < EPS:
        return om.MQuaternion(q_rel).normal()
    qs_clamped = _rotvec_to_mquat((rv / ang) * max_angle_rad)
    return (qt * qs_clamped).normal()


def _wrap_near(angle: float, ref: float) -> float:
    return ref + ((angle - ref + math.pi) % TWO_PI - math.pi)


def _eval_wind(
    t_sec: float,
    direction: om.MVector,
    strength: float,
    frequency: float,
    turbulence: float,
    loop_sec: float = 0.0,
) -> om.MVector:
    if abs(strength) < EPS:
        return om.MVector(0.0, 0.0, 0.0)
    d = direction.normal() if direction.length() > EPS else om.MVector(1.0, 0.0, 0.0)
    ref = om.MVector(0.0, 1.0, 0.0) if abs(d.y) < 0.9 else om.MVector(1.0, 0.0, 0.0)
    side_a = (d ^ ref).normal()
    side_b = (d ^ side_a).normal()
    if loop_sec > EPS:
        # Whole number of gust cycles per loop, so the wind itself is seamless too
        w = TWO_PI * max(1, int(round(max(0.25, frequency) * loop_sec))) * (t_sec / loop_sec)
        gust = 0.55 * math.sin(w) + 0.30 * math.sin(2.0 * w + 1.1) + 0.15 * math.cos(3.0 * w - 0.7)
        sa = 0.65 * math.cos(w + 0.5) + 0.35 * math.sin(2.0 * w - 0.4)
        sb = 0.60 * math.sin(w - 1.2) + 0.40 * math.cos(2.0 * w + 0.9)
    else:
        w = TWO_PI * max(0.05, frequency) * t_sec
        gust = 0.55 * math.sin(w) + 0.30 * math.sin(1.93 * w + 1.1) + 0.15 * math.sin(3.17 * w - 0.7)
        sa = 0.65 * math.cos(1.27 * w + 0.5) + 0.35 * math.sin(2.41 * w - 0.4)
        sb = 0.60 * math.sin(1.61 * w - 1.2) + 0.40 * math.cos(2.89 * w + 0.9)
    axial = strength * (0.65 + 0.35 * gust * (0.5 + turbulence))
    lat = strength * turbulence * 0.55
    return d * axial + side_a * (lat * sa) + side_b * (lat * sb)


def _lag_response(alpha: float, inert: float, keep: float, k: float) -> tuple:
    """The tuned lag step (`error, speed -> error, speed`) applied `k` times, with `k` any positive number.

    One tuned step is  e' = (1-alpha)(e + inert*v + F) + G,  v' = keep*(e' - e).
    Returns (powers of that 2x2 matrix, response to F, response to G).
    """
    b = 1.0 - alpha
    m = (b, b * inert, -keep * alpha, keep * b * inert)
    tr, det = m[0] + m[3], max(0.0, m[0] * m[3] - m[1] * m[2])
    disc = 0.25 * tr * tr - det
    if disc > 1e-12:
        root = math.sqrt(disc)
        l1, l2 = 0.5 * tr + root, max(0.0, 0.5 * tr - root)
        p1, p2 = l1 ** k / (l1 - l2), l2 ** k / (l1 - l2)
        c_m, c_i = p1 - p2, p2 * l1 - p1 * l2
    elif disc < -1e-12:
        r = math.sqrt(det)
        th = math.acos(max(-1.0, min(1.0, 0.5 * tr / r)))
        c_m = r ** (k - 1.0) * math.sin(k * th) / math.sin(th)
        c_i = r ** k * math.cos(k * th) - c_m * 0.5 * tr
    else:
        lam = max(1e-9, 0.5 * tr)
        c_m = k * lam ** (k - 1.0)
        c_i = lam ** k - c_m * lam
    p = (c_m * m[0] + c_i, c_m * m[1], c_m * m[2], c_m * m[3] + c_i)
    # (I - P)(I - M)^-1: what a steady push adds over the step
    q = (1.0 - m[0], -m[1], -m[2], 1.0 - m[3])
    dq = q[0] * q[3] - q[1] * q[2]
    inv = (q[3] / dq, -q[1] / dq, -q[2] / dq, q[0] / dq)
    r_ = (1.0 - p[0], -p[1], -p[2], 1.0 - p[3])
    g = (
        r_[0] * inv[0] + r_[1] * inv[2], r_[0] * inv[1] + r_[1] * inv[3],
        r_[2] * inv[0] + r_[3] * inv[2], r_[2] * inv[1] + r_[3] * inv[3],
    )
    push = (g[0] + g[1] * keep, g[2] + g[3] * keep)
    return p, (push[0] * b, push[1] * b), push


def _capped(v: om.MVector, limit: float) -> om.MVector:
    return v.normal() * limit if v.length() > limit else v


class _Collider:
    """World-space sphere / capsule / mesh collider evaluated at the current frame."""

    def __init__(self, shape: int, matrix: om.MMatrix, radius: float, height: float, mesh: om.MObject) -> None:
        self.shape = shape
        self.matrix = matrix
        self.center = om.MVector(matrix[12], matrix[13], matrix[14])
        self.radius = radius * om.MVector(matrix[0], matrix[1], matrix[2]).length()
        up = om.MVector(matrix[4], matrix[5], matrix[6])  # capsule axis = local Y, row length = its scale
        self.half_axis = up * (0.5 * height)
        self.fn_mesh: Optional[om.MFnMesh] = None
        if shape == COL_MESH and not mesh.isNull():
            self.fn_mesh = om.MFnMesh(mesh)
            self.inverse = matrix.inverse()

    def push_out(self, p: om.MVector, thickness: float) -> Optional[om.MVector]:
        """Return `p` moved onto the surface if it penetrates this collider, else None."""
        if self.shape == COL_MESH:
            if self.fn_mesh is None:
                return None
            cp, n, _ = self.fn_mesh.getClosestPointAndNormal(om.MPoint(p) * self.inverse, om.MSpace.kObject)
            cp_w = om.MVector(cp * self.matrix)
            n_w = (om.MVector(n) * self.matrix).normal()
            min_dist = thickness + MESH_COLLIDER_MARGIN
            signed = (p - cp_w) * n_w
            if signed < min_dist and (signed < 0.0 or (p - cp_w).length() < min_dist):
                return cp_w + n_w * min_dist
            return None

        closest = self.center
        if self.shape == COL_CAPSULE:
            a = self.center - self.half_axis
            ab = self.half_axis * 2.0
            len_sq = ab * ab
            if len_sq > EPS:
                closest = a + ab * max(0.0, min(1.0, ((p - a) * ab) / len_sq))
        delta = p - closest
        min_dist = self.radius + thickness
        if delta.length() >= min_dist - 1e-6:
            return None
        normal = delta.normal() if delta.length() > EPS else om.MVector(0.0, 1.0, 0.0)
        return closest + normal * min_dist


def _bone_samples(col: _Collider, pos: om.MVector, tip: om.MVector) -> Tuple[float, ...]:
    """Where along the bone (0 = pivot, 1 = tip) to test `col`: the closest point, and always the tip."""
    if col.shape == COL_MESH:
        return (0.25, 0.5, 0.75, 1.0)
    d = tip - pos
    dd = d * d
    if dd < EPS:
        return (1.0,)
    if col.shape == COL_SPHERE:
        t = ((col.center - pos) * d) / dd
    else:
        # closest approach of the bone and the capsule's axis
        a0, e = col.center - col.half_axis, col.half_axis * 2.0
        r, ee, b = pos - a0, e * e, d * e
        c, f = d * r, e * r
        den = dd * ee - b * b
        t = max(0.0, min(1.0, (b * f - c * ee) / den)) if den > EPS else 0.5
        u = max(0.0, min(1.0, (b * t + f) / ee)) if ee > EPS else 0.0
        t = (b * u - c) / dd
    return (t, 1.0) if 0.05 < t < 0.999 else (1.0,)


def _collide_bone(
    pos: om.MVector,
    quat: om.MQuaternion,
    aim_axis: om.MVector,
    seg_len: float,
    colliders: List[_Collider],
    thickness: float,
) -> Tuple[om.MQuaternion, bool]:
    """Swing the bone around `pos` until the whole bone is outside every collider.

    A bone that starts inside a collider (hair rooted in the head) cannot get out by turning: only its tip is kept out.
    """
    hit = False
    rooted = [col.push_out(pos, thickness) is not None for col in colliders]
    for _ in range(12):
        moved = False
        for col, inside in zip(colliders, rooted):
            tip = pos + aim_axis.rotateBy(quat) * seg_len
            for t in ((1.0,) if inside else _bone_samples(col, pos, tip)):
                aim_w = aim_axis.rotateBy(quat)
                pushed = col.push_out(pos + aim_w * (seg_len * t), thickness)
                if pushed is None or (pushed - pos).length() < EPS:
                    continue
                quat = (quat * om.MQuaternion(aim_w, (pushed - pos).normal())).normal()
                moved = hit = True
        if not moved:
            break
    return quat, hit


# ---------------------------------------------------------------------------
# Maya 2025 MPxNode Implementation
# ---------------------------------------------------------------------------

class ApexOverlapSolverNode(om.MPxNode):
    """Real-time Quaternion Kinetic & 2nd-Order Spring DG Node for Maya 2025."""

    # Input attribute handles
    aTime = om.MObject()
    aStartFrame = om.MObject()
    aTargetMatrix = om.MObject()
    aParentInverseMatrix = om.MObject()
    aRotateOrder = om.MObject()
    aAimAxis = om.MObject()
    aAimAxisX = om.MObject()
    aAimAxisY = om.MObject()
    aAimAxisZ = om.MObject()

    aSolverMode = om.MObject()
    aEnableRotation = om.MObject()
    aEnableTranslation = om.MObject()
    aAmplitude = om.MObject()
    aSoftness = om.MObject()
    aStiffness = om.MObject()
    aDamping = om.MObject()
    aInertia = om.MObject()
    aTwistScale = om.MObject()
    aConeLimit = om.MObject()
    aTeleportGuard = om.MObject()

    aGravity = om.MObject()
    aWindStrength = om.MObject()
    aWindFrequency = om.MObject()
    aWindTurbulence = om.MObject()
    aWindDirection = om.MObject()
    aWindDirectionX = om.MObject()
    aWindDirectionY = om.MObject()
    aWindDirectionZ = om.MObject()

    aFloorEnabled = om.MObject()
    aFloorHeight = om.MObject()
    aColliderRadius = om.MObject()
    aSegmentLength = om.MObject()
    aJointOrientInverse = om.MObject()
    aAxisScale = om.MObject()
    aAxisScaleX = om.MObject()
    aAxisScaleY = om.MObject()
    aAxisScaleZ = om.MObject()
    aSubsteps = om.MObject()

    aEndFrame = om.MObject()
    aLoopEnabled = om.MObject()
    aSourceMatrix = om.MObject()
    aStretch = om.MObject()
    aBaseScale = om.MObject()
    aWindFromRig = om.MObject()
    aWindMatrix = om.MObject()
    aWindWeight = om.MObject()
    aColliderFriction = om.MObject()
    aColliders = om.MObject()
    aColShape = om.MObject()
    aColMatrix = om.MObject()
    aColRadius = om.MObject()
    aColHeight = om.MObject()
    aColMesh = om.MObject()

    aCleanParentMatrix = om.MObject()
    aParentAxial = om.MObject()
    aFreeMask = om.MObject()
    aZUp = om.MObject()
    aScaleNorm = om.MObject()
    aPrerolling = om.MObject()
    aPrerollStart = om.MObject()

    # Output attribute handles
    aOutAxial = om.MObject()
    aOutTranslate = om.MObject()
    aOutTranslateX = om.MObject()
    aOutTranslateY = om.MObject()
    aOutTranslateZ = om.MObject()
    aOutRotate = om.MObject()
    aOutRotateX = om.MObject()
    aOutRotateY = om.MObject()
    aOutRotateZ = om.MObject()
    aOutWorldMatrix = om.MObject()
    aOutScale = om.MObject()
    aOutScaleX = om.MObject()
    aOutScaleY = om.MObject()
    aOutScaleZ = om.MObject()

    def __init__(self) -> None:
        super().__init__()
        self._initialized = False
        self._last_frame = -1e9
        self._last_solver_mode = -1
        self._sim_pos = om.MVector(0.0, 0.0, 0.0)
        self._sim_vel = om.MVector(0.0, 0.0, 0.0)
        self._sim_quat = om.MQuaternion()
        self._sim_omega = om.MVector(0.0, 0.0, 0.0)
        self._prev_target_pos = om.MVector(0.0, 0.0, 0.0)
        self._prev_target_quat = om.MQuaternion()
        self._prev_target_disp = om.MVector(0.0, 0.0, 0.0)
        self._prev_euler = (0.0, 0.0, 0.0)
        # Compact frame cache for smooth scrubbing backward
        self._cache: Dict[int, tuple] = {}
        # Loop mode: simulation state (relative to the target) carried from the end frame to the start frame
        self._loop_state: Optional[tuple] = None
        # State at the start frame after the motion before it was played (relative to the target)
        self._start_state: Optional[tuple] = None
        self._start_state_frame = -1e9
        # The last step was longer than the teleport guard allows
        self._leapt = False

    @staticmethod
    def creator() -> "ApexOverlapSolverNode":
        return ApexOverlapSolverNode()

    @staticmethod
    def initialize() -> None:
        u_attr = om.MFnUnitAttribute()
        n_attr = om.MFnNumericAttribute()
        m_attr = om.MFnMatrixAttribute()
        e_attr = om.MFnEnumAttribute()

        # Time & Start Frame
        ApexOverlapSolverNode.aTime = u_attr.create("time", "tm", om.MFnUnitAttribute.kTime, 1.0)
        u_attr.keyable = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aTime)

        ApexOverlapSolverNode.aStartFrame = n_attr.create("startFrame", "sf", om.MFnNumericData.kDouble, 1.0)
        n_attr.keyable = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aStartFrame)

        # Matrices
        ApexOverlapSolverNode.aTargetMatrix = m_attr.create("targetMatrix", "tmat")
        m_attr.readable = False
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aTargetMatrix)

        ApexOverlapSolverNode.aParentInverseMatrix = m_attr.create("parentInverseMatrix", "pimat")
        m_attr.readable = False
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aParentInverseMatrix)

        # Rotate order enum matching Maya's transform.rotateOrder
        ApexOverlapSolverNode.aRotateOrder = e_attr.create("rotateOrder", "ro", 0)
        for idx, label in enumerate(("xyz", "yzx", "zxy", "xzy", "yxz", "zyx")):
            e_attr.addField(label, idx)
        e_attr.keyable = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aRotateOrder)

        # Aim axis
        ApexOverlapSolverNode.aAimAxisX = n_attr.create("aimAxisX", "aax", om.MFnNumericData.kDouble, 1.0)
        ApexOverlapSolverNode.aAimAxisY = n_attr.create("aimAxisY", "aay", om.MFnNumericData.kDouble, 0.0)
        ApexOverlapSolverNode.aAimAxisZ = n_attr.create("aimAxisZ", "aaz", om.MFnNumericData.kDouble, 0.0)
        ApexOverlapSolverNode.aAimAxis = n_attr.create(
            "aimAxis", "aa",
            ApexOverlapSolverNode.aAimAxisX,
            ApexOverlapSolverNode.aAimAxisY,
            ApexOverlapSolverNode.aAimAxisZ,
        )
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aAimAxis)

        # Solver Mode
        ApexOverlapSolverNode.aSolverMode = e_attr.create("solverMode", "sm", 0)
        e_attr.addField("Kinetic", 0)
        e_attr.addField("Spring", 1)
        e_attr.addField("Verlet", 2)  # same motion as Spring + sphere / capsule / mesh colliders
        e_attr.keyable = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aSolverMode)

        # Booleans
        ApexOverlapSolverNode.aEnableRotation = n_attr.create("enableRotation", "er", om.MFnNumericData.kBoolean, True)
        n_attr.keyable = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aEnableRotation)

        ApexOverlapSolverNode.aEnableTranslation = n_attr.create("enableTranslation", "et", om.MFnNumericData.kBoolean, False)
        n_attr.keyable = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aEnableTranslation)

        # Core solver floats
        def _add_double(long_name: str, short_name: str, default: float, mn: float = None, mx: float = None) -> om.MObject:
            obj = n_attr.create(long_name, short_name, om.MFnNumericData.kDouble, default)
            n_attr.keyable = True
            if mn is not None:
                n_attr.setMin(mn)
            if mx is not None:
                n_attr.setMax(mx)
            ApexOverlapSolverNode.addAttribute(obj)
            return obj

        ApexOverlapSolverNode.aAmplitude = _add_double("amplitude", "amp", 1.0, 0.0, 3.0)
        ApexOverlapSolverNode.aSoftness = _add_double("softness", "sft", 0.45, 0.0, 0.98)
        ApexOverlapSolverNode.aStiffness = _add_double("stiffness", "stf", 18.0, 0.5, 200.0)
        ApexOverlapSolverNode.aDamping = _add_double("damping", "dmp", 4.2, 0.1, 50.0)
        ApexOverlapSolverNode.aInertia = _add_double("inertia", "inr", 0.35, 0.0, 1.0)
        ApexOverlapSolverNode.aTwistScale = _add_double("twistScale", "tws", 0.5, 0.0, 2.0)
        ApexOverlapSolverNode.aConeLimit = _add_double("coneLimit", "clm", 75.0, 1.0, 180.0)
        ApexOverlapSolverNode.aTeleportGuard = _add_double("teleportGuard", "tpg", 80.0, 0.0)

        # Environment
        ApexOverlapSolverNode.aGravity = _add_double("gravity", "grv", 0.0, -50.0, 50.0)
        ApexOverlapSolverNode.aWindStrength = _add_double("windStrength", "wst", 0.0, 0.0, 100.0)
        ApexOverlapSolverNode.aWindFrequency = _add_double("windFrequency", "wfr", 1.5, 0.05, 20.0)
        ApexOverlapSolverNode.aWindTurbulence = _add_double("windTurbulence", "wtb", 0.35, 0.0, 2.0)

        ApexOverlapSolverNode.aWindDirectionX = n_attr.create("windDirectionX", "wdx", om.MFnNumericData.kDouble, 1.0)
        ApexOverlapSolverNode.aWindDirectionY = n_attr.create("windDirectionY", "wdy", om.MFnNumericData.kDouble, 0.0)
        ApexOverlapSolverNode.aWindDirectionZ = n_attr.create("windDirectionZ", "wdz", om.MFnNumericData.kDouble, 0.0)
        ApexOverlapSolverNode.aWindDirection = n_attr.create(
            "windDirection", "wd",
            ApexOverlapSolverNode.aWindDirectionX,
            ApexOverlapSolverNode.aWindDirectionY,
            ApexOverlapSolverNode.aWindDirectionZ,
        )
        n_attr.keyable = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aWindDirection)

        ApexOverlapSolverNode.aFloorEnabled = n_attr.create("floorEnabled", "fle", om.MFnNumericData.kBoolean, False)
        n_attr.keyable = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aFloorEnabled)
        ApexOverlapSolverNode.aFloorHeight = _add_double("floorHeight", "flh", 0.0)
        ApexOverlapSolverNode.aColliderRadius = _add_double("colliderRadius", "crad", 1.0, 0.0)
        ApexOverlapSolverNode.aSegmentLength = _add_double("segmentLength", "slen", 5.0, 0.0)

        ApexOverlapSolverNode.aJointOrientInverse = m_attr.create("jointOrientInverse", "joi")
        m_attr.readable = False
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aJointOrientInverse)

        ApexOverlapSolverNode.aAxisScaleX = n_attr.create("axisScaleX", "asx", om.MFnNumericData.kDouble, 1.0)
        ApexOverlapSolverNode.aAxisScaleY = n_attr.create("axisScaleY", "asy", om.MFnNumericData.kDouble, 1.0)
        ApexOverlapSolverNode.aAxisScaleZ = n_attr.create("axisScaleZ", "asz", om.MFnNumericData.kDouble, 1.0)
        ApexOverlapSolverNode.aAxisScale = n_attr.create(
            "axisScale", "asc",
            ApexOverlapSolverNode.aAxisScaleX,
            ApexOverlapSolverNode.aAxisScaleY,
            ApexOverlapSolverNode.aAxisScaleZ,
        )
        n_attr.keyable = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aAxisScale)

        ApexOverlapSolverNode.aSubsteps = n_attr.create("substeps", "sub", om.MFnNumericData.kInt, 4)
        n_attr.setMin(2)
        n_attr.setMax(16)
        n_attr.keyable = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aSubsteps)

        # Seamless loop
        ApexOverlapSolverNode.aEndFrame = _add_double("endFrame", "ef", 1.0)
        ApexOverlapSolverNode.aLoopEnabled = n_attr.create("loopEnabled", "lpe", om.MFnNumericData.kBoolean, False)
        n_attr.keyable = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aLoopEnabled)

        # The controller's original local matrix (reference pose for the per-axis scale)
        ApexOverlapSolverNode.aSourceMatrix = m_attr.create("sourceMatrix", "smat")
        m_attr.readable = False
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aSourceMatrix)

        # Squash & stretch
        ApexOverlapSolverNode.aStretch = _add_double("stretch", "str", 0.0, 0.0, 1.0)
        scale_xyz = [
            n_attr.create(f"baseScale{ax}", f"bs{ax.lower()}", om.MFnNumericData.kDouble, 1.0) for ax in "XYZ"
        ]
        ApexOverlapSolverNode.aBaseScale = n_attr.create("baseScale", "bsc", *scale_xyz)
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aBaseScale)

        # Wind arrow rig, read live so an animated arrow drives the preview
        ApexOverlapSolverNode.aWindFromRig = n_attr.create("windFromRig", "wfrg", om.MFnNumericData.kBoolean, False)
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aWindFromRig)
        ApexOverlapSolverNode.aWindMatrix = m_attr.create("windMatrix", "wmat")
        m_attr.readable = False
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aWindMatrix)
        ApexOverlapSolverNode.aWindWeight = _add_double("windWeight", "wwt", 1.0, 0.0)

        # Colliders (Verlet mode)
        ApexOverlapSolverNode.aColliderFriction = _add_double("colliderFriction", "cfr", 0.25, 0.0, 1.0)
        ApexOverlapSolverNode.aColShape = e_attr.create("colShape", "csh", COL_SPHERE)
        for label, idx in (("Sphere", COL_SPHERE), ("Capsule", COL_CAPSULE), ("Mesh", COL_MESH)):
            e_attr.addField(label, idx)
        ApexOverlapSolverNode.aColMatrix = m_attr.create("colMatrix", "cmx")
        ApexOverlapSolverNode.aColRadius = n_attr.create("colRadius", "crd", om.MFnNumericData.kDouble, 1.0)
        ApexOverlapSolverNode.aColHeight = n_attr.create("colHeight", "chg", om.MFnNumericData.kDouble, 1.0)
        t_attr = om.MFnTypedAttribute()
        ApexOverlapSolverNode.aColMesh = t_attr.create("colMesh", "cms", om.MFnData.kMesh)
        t_attr.storable = False
        c_attr = om.MFnCompoundAttribute()
        ApexOverlapSolverNode.aColliders = c_attr.create("colliders", "cols")
        col_children = (
            ApexOverlapSolverNode.aColShape,
            ApexOverlapSolverNode.aColMatrix,
            ApexOverlapSolverNode.aColRadius,
            ApexOverlapSolverNode.aColHeight,
            ApexOverlapSolverNode.aColMesh,
        )
        for child in col_children:
            c_attr.addChild(child)
        c_attr.array = True
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aColliders)

        # The controller's parent with the overlap of the chain above it, but without its squash & stretch
        ApexOverlapSolverNode.aCleanParentMatrix = m_attr.create("cleanParentMatrix", "cpmat")
        m_attr.readable = False
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aCleanParentMatrix)
        ApexOverlapSolverNode.aParentAxial = _add_double("parentAxial", "pax", 1.0, 0.0)
        ApexOverlapSolverNode.aFreeMask = n_attr.create("freeMask", "frm", om.MFnNumericData.kInt, FREE_ALL)
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aFreeMask)
        ApexOverlapSolverNode.aZUp = n_attr.create("zUp", "zup", om.MFnNumericData.kBoolean, False)
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aZUp)
        ApexOverlapSolverNode.aScaleNorm = _add_double("scaleNorm", "snrm", 5.0, 0.0)
        ApexOverlapSolverNode.aPrerolling = n_attr.create("prerolling", "prg", om.MFnNumericData.kBoolean, False)
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aPrerolling)
        ApexOverlapSolverNode.aPrerollStart = _add_double("prerollStart", "prs", 1.0)

        # Outputs: Translate, Rotate (MAngle!), WorldMatrix, Scale
        ApexOverlapSolverNode.aOutAxial = n_attr.create("outAxial", "oax", om.MFnNumericData.kDouble, 1.0)
        n_attr.writable = False
        n_attr.storable = False
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aOutAxial)
        ApexOverlapSolverNode.aOutTranslateX = n_attr.create("outTranslateX", "otx", om.MFnNumericData.kDouble, 0.0)
        ApexOverlapSolverNode.aOutTranslateY = n_attr.create("outTranslateY", "oty", om.MFnNumericData.kDouble, 0.0)
        ApexOverlapSolverNode.aOutTranslateZ = n_attr.create("outTranslateZ", "otz", om.MFnNumericData.kDouble, 0.0)
        ApexOverlapSolverNode.aOutTranslate = n_attr.create(
            "outTranslate", "ot",
            ApexOverlapSolverNode.aOutTranslateX,
            ApexOverlapSolverNode.aOutTranslateY,
            ApexOverlapSolverNode.aOutTranslateZ,
        )
        n_attr.writable = False
        n_attr.storable = False
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aOutTranslate)

        ApexOverlapSolverNode.aOutRotateX = u_attr.create("outRotateX", "orx", om.MFnUnitAttribute.kAngle, 0.0)
        ApexOverlapSolverNode.aOutRotateY = u_attr.create("outRotateY", "ory", om.MFnUnitAttribute.kAngle, 0.0)
        ApexOverlapSolverNode.aOutRotateZ = u_attr.create("outRotateZ", "orz", om.MFnUnitAttribute.kAngle, 0.0)
        ApexOverlapSolverNode.aOutRotate = n_attr.create(
            "outRotate", "or",
            ApexOverlapSolverNode.aOutRotateX,
            ApexOverlapSolverNode.aOutRotateY,
            ApexOverlapSolverNode.aOutRotateZ,
        )
        n_attr.writable = False
        n_attr.storable = False
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aOutRotate)

        ApexOverlapSolverNode.aOutWorldMatrix = m_attr.create("outWorldMatrix", "owm")
        m_attr.writable = False
        m_attr.storable = False
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aOutWorldMatrix)

        ApexOverlapSolverNode.aOutScaleX = n_attr.create("outScaleX", "osx", om.MFnNumericData.kDouble, 1.0)
        ApexOverlapSolverNode.aOutScaleY = n_attr.create("outScaleY", "osy", om.MFnNumericData.kDouble, 1.0)
        ApexOverlapSolverNode.aOutScaleZ = n_attr.create("outScaleZ", "osz", om.MFnNumericData.kDouble, 1.0)
        ApexOverlapSolverNode.aOutScale = n_attr.create(
            "outScale", "os",
            ApexOverlapSolverNode.aOutScaleX,
            ApexOverlapSolverNode.aOutScaleY,
            ApexOverlapSolverNode.aOutScaleZ,
        )
        n_attr.writable = False
        n_attr.storable = False
        ApexOverlapSolverNode.addAttribute(ApexOverlapSolverNode.aOutScale)

        # Dirty propagation dependencies
        inputs = (
            ApexOverlapSolverNode.aTime,
            ApexOverlapSolverNode.aStartFrame,
            ApexOverlapSolverNode.aTargetMatrix,
            ApexOverlapSolverNode.aParentInverseMatrix,
            ApexOverlapSolverNode.aRotateOrder,
            ApexOverlapSolverNode.aAimAxis,
            ApexOverlapSolverNode.aSolverMode,
            ApexOverlapSolverNode.aEnableRotation,
            ApexOverlapSolverNode.aEnableTranslation,
            ApexOverlapSolverNode.aAmplitude,
            ApexOverlapSolverNode.aSoftness,
            ApexOverlapSolverNode.aStiffness,
            ApexOverlapSolverNode.aDamping,
            ApexOverlapSolverNode.aInertia,
            ApexOverlapSolverNode.aTwistScale,
            ApexOverlapSolverNode.aConeLimit,
            ApexOverlapSolverNode.aTeleportGuard,
            ApexOverlapSolverNode.aGravity,
            ApexOverlapSolverNode.aWindStrength,
            ApexOverlapSolverNode.aWindFrequency,
            ApexOverlapSolverNode.aWindTurbulence,
            ApexOverlapSolverNode.aWindDirection,
            ApexOverlapSolverNode.aFloorEnabled,
            ApexOverlapSolverNode.aFloorHeight,
            ApexOverlapSolverNode.aColliderRadius,
            ApexOverlapSolverNode.aSegmentLength,
            ApexOverlapSolverNode.aJointOrientInverse,
            ApexOverlapSolverNode.aAxisScale,
            ApexOverlapSolverNode.aSubsteps,
            ApexOverlapSolverNode.aEndFrame,
            ApexOverlapSolverNode.aLoopEnabled,
            ApexOverlapSolverNode.aSourceMatrix,
            ApexOverlapSolverNode.aStretch,
            ApexOverlapSolverNode.aBaseScale,
            ApexOverlapSolverNode.aWindFromRig,
            ApexOverlapSolverNode.aWindMatrix,
            ApexOverlapSolverNode.aWindWeight,
            ApexOverlapSolverNode.aColliderFriction,
            ApexOverlapSolverNode.aColliders,
            ApexOverlapSolverNode.aCleanParentMatrix,
            ApexOverlapSolverNode.aParentAxial,
            ApexOverlapSolverNode.aFreeMask,
            ApexOverlapSolverNode.aZUp,
            ApexOverlapSolverNode.aScaleNorm,
            ApexOverlapSolverNode.aPrerolling,
            ApexOverlapSolverNode.aPrerollStart,
        ) + col_children
        outputs = (
            ApexOverlapSolverNode.aOutTranslate,
            ApexOverlapSolverNode.aOutRotate,
            ApexOverlapSolverNode.aOutWorldMatrix,
            ApexOverlapSolverNode.aOutScale,
            ApexOverlapSolverNode.aOutAxial,
        )
        for inp in inputs:
            for out in outputs:
                ApexOverlapSolverNode.attributeAffects(inp, out)

    def getCacheSetup(self, eval_node, disabling_info, setup_info, monitored_attributes) -> None:
        """Opt out of Cached Playback: it evaluates frames out of order, which corrupts a simulation."""
        disabling_info.setCacheDisabled(True)
        disabling_info.setReason("Apex Overlap Live Preview simulates frame by frame")
        disabling_info.setMitigation("Stop the Apex Overlap Live Preview or bake it")

    def _read_colliders(self, data: om.MDataBlock) -> List[_Collider]:
        out: List[_Collider] = []
        arr = data.inputArrayValue(self.aColliders)
        while not arr.isDone():
            el = arr.inputValue()
            shape = int(el.child(self.aColShape).asShort())
            out.append(
                _Collider(
                    shape,
                    om.MMatrix(el.child(self.aColMatrix).asMatrix()),
                    float(el.child(self.aColRadius).asDouble()),
                    float(el.child(self.aColHeight).asDouble()),
                    el.child(self.aColMesh).asMesh() if shape == COL_MESH else om.MObject.kNullObj,
                )
            )
            arr.next()
        return out

    def _lag_rotation(
        self, tgt: om.MQuaternion, aim_w: om.MVector, disp: om.MVector, acc: om.MVector, ext_f: om.MVector,
        alpha: float, inert: float, soft: float, norm: float, k: float,
    ) -> None:
        """The tuned overlap step for a scene rate other than REF_FPS (`k` tuned frames long)."""
        keep = 1.0 - 0.3 * alpha
        p, push_f, push_g = _lag_response(alpha, inert, keep, k)
        gain = (0.25 + soft * 0.90) / norm
        steady = _capped((aim_w ^ (disp * (-0.55 / k))) * gain, 0.55)
        kick = _capped((aim_w ^ (acc * (-0.70 / (k * k)))) * gain, 0.55 / min(1.0, k))
        force = steady + kick
        trq = _capped((aim_w ^ ext_f) * 0.045, 0.8)
        err = _mquat_to_rotvec(tgt.inverse() * self._sim_quat)
        omega = self._sim_omega
        new_err = err * p[0] + omega * p[1] + force * push_f[0] + trq * push_g[0]
        new_omega = err * p[2] + omega * p[3] + force * push_f[1] + trq * push_g[1]
        self._sim_omega = _capped(new_omega, 0.65 * keep)
        self._sim_quat = (tgt * _rotvec_to_mquat(err + _capped(new_err - err, 0.65 * max(1.0, k)))).normal()

    def _state_rel_to_target(self) -> tuple:
        """Simulation state expressed relative to the last evaluated target pose."""
        return (
            self._sim_pos - self._prev_target_pos,
            om.MVector(self._sim_vel),
            self._sim_quat * self._prev_target_quat.inverse(),
            om.MVector(self._sim_omega),
            om.MVector(self._prev_target_disp),
        )

    def compute(self, plug: om.MPlug, data: om.MDataBlock) -> None:
        attr = plug.attribute()
        if attr not in (
            self.aOutTranslate, self.aOutTranslateX, self.aOutTranslateY, self.aOutTranslateZ,
            self.aOutRotate, self.aOutRotateX, self.aOutRotateY, self.aOutRotateZ,
            self.aOutWorldMatrix,
            self.aOutScale, self.aOutScaleX, self.aOutScaleY, self.aOutScaleZ,
            self.aOutAxial,
        ):
            return

        # Read time & parameters
        m_time = data.inputValue(self.aTime).asTime()
        cur_frame = float(m_time.value)
        cur_sec = float(m_time.asUnits(om.MTime.kSeconds))
        start_frame = float(data.inputValue(self.aStartFrame).asDouble())

        target_mat = data.inputValue(self.aTargetMatrix).asMatrix()
        parent_inv_mat = data.inputValue(self.aParentInverseMatrix).asMatrix()
        rot_order = int(data.inputValue(self.aRotateOrder).asShort())
        aim_xyz = data.inputValue(self.aAimAxis).asDouble3()
        aim_axis = om.MVector(aim_xyz[0], aim_xyz[1], aim_xyz[2])
        if aim_axis.length() < EPS:
            aim_axis = om.MVector(1.0, 0.0, 0.0)
        else:
            aim_axis.normalize()

        solver_mode = int(data.inputValue(self.aSolverMode).asShort())
        en_rot = bool(data.inputValue(self.aEnableRotation).asBool())
        en_trans = bool(data.inputValue(self.aEnableTranslation).asBool())
        amp = float(data.inputValue(self.aAmplitude).asDouble())
        softness = float(data.inputValue(self.aSoftness).asDouble())
        stiffness = float(data.inputValue(self.aStiffness).asDouble())
        damping = float(data.inputValue(self.aDamping).asDouble())
        inertia = float(data.inputValue(self.aInertia).asDouble())
        twist_scale = float(data.inputValue(self.aTwistScale).asDouble())
        cone_rad = math.radians(max(1.0, min(180.0, float(data.inputValue(self.aConeLimit).asDouble()))))
        teleport_guard = float(data.inputValue(self.aTeleportGuard).asDouble())

        gravity = float(data.inputValue(self.aGravity).asDouble())
        wind_str = float(data.inputValue(self.aWindStrength).asDouble())
        wind_freq = float(data.inputValue(self.aWindFrequency).asDouble())
        wind_turb = float(data.inputValue(self.aWindTurbulence).asDouble())
        wdir_xyz = data.inputValue(self.aWindDirection).asDouble3()
        wind_dir = om.MVector(wdir_xyz[0], wdir_xyz[1], wdir_xyz[2])
        if data.inputValue(self.aWindFromRig).asBool():
            wm = data.inputValue(self.aWindMatrix).asMatrix()
            wind_dir = om.MVector(wm[8], wm[9], wm[10])  # the arrow points along its local +Z
        wind_str *= float(data.inputValue(self.aWindWeight).asDouble())

        floor_on = bool(data.inputValue(self.aFloorEnabled).asBool())
        floor_y = float(data.inputValue(self.aFloorHeight).asDouble())
        col_rad = float(data.inputValue(self.aColliderRadius).asDouble())
        seg_len = max(1e-4, float(data.inputValue(self.aSegmentLength).asDouble()))
        scale_norm = max(1e-4, float(data.inputValue(self.aScaleNorm).asDouble()))
        clean_parent = om.MTransformationMatrix(data.inputValue(self.aCleanParentMatrix).asMatrix())
        clean_parent_q = clean_parent.rotation(asQuaternion=True).normal()
        src_mat = data.inputValue(self.aSourceMatrix).asMatrix()
        src_quat = om.MTransformationMatrix(src_mat).rotation(asQuaternion=True).normal()
        parent_axial = max(1e-3, float(data.inputValue(self.aParentAxial).asDouble()))
        free = int(data.inputValue(self.aFreeMask).asInt())
        z_up = bool(data.inputValue(self.aZUp).asBool())
        up = om.MVector(0.0, 0.0, 1.0) if z_up else om.MVector(0.0, 1.0, 0.0)
        prerolling = bool(data.inputValue(self.aPrerolling).asBool())
        preroll_start = float(data.inputValue(self.aPrerollStart).asDouble())
        sec_per_frame = om.MTime(1.0, m_time.unit).asUnits(om.MTime.kSeconds)
        frame_k = sec_per_frame * REF_FPS  # one scene frame, counted in tuned frames
        jo_inv_mat = data.inputValue(self.aJointOrientInverse).asMatrix()
        jo_inv_quat = om.MTransformationMatrix(jo_inv_mat).rotation(asQuaternion=True).normal()
        asc_xyz = data.inputValue(self.aAxisScale).asDouble3()
        axis_scale = (float(asc_xyz[0]), float(asc_xyz[1]), float(asc_xyz[2]))
        substeps_in = max(2, min(16, int(data.inputValue(self.aSubsteps).asInt())))
        end_frame = float(data.inputValue(self.aEndFrame).asDouble())
        loop_on = bool(data.inputValue(self.aLoopEnabled).asBool()) and end_frame > start_frame + 1.0
        stretch = float(data.inputValue(self.aStretch).asDouble())
        base_scale = data.inputValue(self.aBaseScale).asDouble3()
        col_friction = float(data.inputValue(self.aColliderFriction).asDouble())
        colliders = self._read_colliders(data) if solver_mode == MODE_VERLET else []
        thickness = max(0.0, col_rad)

        # Decompose target world matrix
        tm = om.MTransformationMatrix(target_mat)
        t_pos = tm.translation(om.MSpace.kWorld)
        t_quat = tm.rotation(asQuaternion=True).normal()
        t_scale = tm.scale(om.MSpace.kWorld)

        # Negative scale: a mirrored matrix has no rotation of its own, and Maya's guess turns the axes around.
        # The mirror of the parent is taken as "everything reversed", which leaves local rotations alone.
        own = [-1.0 if v < 0.0 else 1.0 for v in base_scale]
        parent_mat = clean_parent.asMatrix()
        flip = -1.0 if parent_mat.det3x3() < 0.0 else 1.0
        if flip < 0.0 or min(own) < 0.0:
            if flip < 0.0:
                clean_parent_q = om.MTransformationMatrix(parent_mat * -1.0).rotation(asQuaternion=True).normal()
            rows = [src_mat[i] * (own[i // 4] if i < 12 else 1.0) for i in range(16)]
            src_quat = om.MTransformationMatrix(om.MMatrix(rows)).rotation(asQuaternion=True).normal()
            t_quat = (src_quat * clean_parent_q).normal()
            t_scale = [abs(s) * o * flip for s, o in zip(t_scale, own)]
            aim_axis = om.MVector(*[a * o * flip for a, o in zip((aim_axis.x, aim_axis.y, aim_axis.z), own)])

        frame_key = int(round(cur_frame))
        frame_delta = cur_frame - self._last_frame

        # Loop mode: going back to the start frame continues the simulation from the end frame instead
        # of resetting it, so looped playback settles into one seamless cycle.
        at_start = cur_frame <= (preroll_start if prerolling else start_frame) + 1e-4
        resume_loop = None
        if solver_mode != self._last_solver_mode or (prerolling and at_start):
            self._start_state = None
        if (
            not prerolling and not loop_on and self._start_state is not None
            and abs(cur_frame - start_frame) < 1e-4 and abs(self._start_state_frame - start_frame) < 1e-4
        ):
            resume_loop = self._start_state  # begin with the motion the preroll arrived with
        if at_start and loop_on and self._initialized and solver_mode == self._last_solver_mode:
            if self._last_frame >= end_frame - 1e-4:
                self._loop_state = self._state_rel_to_target()
                resume_loop = self._loop_state
            elif abs(frame_delta) > 1e-4:
                resume_loop = self._loop_state
            elif self._loop_state is not None:
                at_start = False  # same frame re-evaluated: keep the state

        # One frame that jumps further than the guard is a cut. Several in a row are a fast dash, which has to
        # drag like any other motion.
        leap = t_pos - self._prev_target_pos
        guard = teleport_guard * frame_k if teleport_guard > 0.0 else float("inf")
        leaping = snapped = False
        if self._initialized and frame_delta > 1e-4:
            step_leap = leap * (1.0 / max(1.0, frame_delta))
            change = (step_leap - self._prev_target_disp).length()
            leaping = step_leap.length() > guard and change > guard
            if self._leapt and change > guard:
                self._prev_target_disp = om.MVector(step_leap)  # it was a cut: nothing swings back from it
            turn = _mquat_to_rotvec(self._prev_target_quat.inverse() * t_quat).length()
            # A T-pose keyed right before the range is not motion to start from
            snapped = prerolling and (turn > 0.6 * frame_k or change > 0.2 * guard)

        # Reset at startFrame, mode switch (Overlap <-> Physics), or uninitialized
        should_reset = (
            not self._initialized
            or solver_mode != self._last_solver_mode
            or at_start
            or snapped
            or (abs(frame_delta) <= 1e-4 and leap.length() > guard)
        )

        if resume_loop is not None:
            r_pos, r_vel, r_quat, r_omega, r_disp = resume_loop
            self._sim_pos = t_pos + r_pos
            self._sim_vel = om.MVector(r_vel)
            self._sim_quat = (r_quat * t_quat).normal()
            self._sim_omega = om.MVector(r_omega)
            self._prev_target_pos = om.MVector(t_pos)
            self._prev_target_quat = om.MQuaternion(t_quat)
            self._prev_target_disp = om.MVector(r_disp)
            self._last_frame = cur_frame
            self._leapt = False
        elif should_reset:
            self._sim_pos = om.MVector(t_pos)
            self._sim_vel = om.MVector(0.0, 0.0, 0.0)
            self._sim_quat = om.MQuaternion(t_quat)
            self._sim_omega = om.MVector(0.0, 0.0, 0.0)
            self._prev_target_pos = om.MVector(t_pos)
            self._prev_target_quat = om.MQuaternion(t_quat)
            self._prev_target_disp = om.MVector(0.0, 0.0, 0.0)
            self._cache.clear()
            self._leapt = False
            self._loop_state = None
            self._initialized = True
            self._last_frame = cur_frame
            self._last_solver_mode = solver_mode
        elif frame_delta < -1e-4:
            # Scrubbing backward: restore cached state if available, else reset cleanly
            if frame_key in self._cache:
                c_p, c_v, c_q, c_w, c_e, c_d = self._cache[frame_key]
                self._sim_pos = om.MVector(c_p)
                self._sim_vel = om.MVector(c_v)
                self._sim_quat = om.MQuaternion(c_q)
                self._sim_omega = om.MVector(c_w)
                self._prev_euler = c_e
                self._prev_target_disp = om.MVector(c_d)
            else:
                self._sim_pos = om.MVector(t_pos)
                self._sim_vel = om.MVector(0.0, 0.0, 0.0)
                self._sim_quat = om.MQuaternion(t_quat)
                self._sim_omega = om.MVector(0.0, 0.0, 0.0)
            self._prev_target_pos = om.MVector(t_pos)
            self._prev_target_quat = om.MQuaternion(t_quat)
            self._last_frame = cur_frame
            self._leapt = False
        elif leaping:
            # Come along with the pose the bone has now, without the force of the jump
            self._sim_pos += leap
            self._sim_quat = (self._sim_quat * self._prev_target_quat.inverse() * t_quat).normal()
            self._prev_target_disp = step_leap
            self._prev_target_pos = om.MVector(t_pos)
            self._prev_target_quat = om.MQuaternion(t_quat)
            self._last_frame = cur_frame
            self._leapt = True
        elif frame_delta > 1e-4:
            self._leapt = False
            # Scrubbing can skip frames: catch up one frame at a time, with the target interpolated across
            # the gap. (Evaluating the input at other times is not safe: it depends on the parent solver.)
            n_steps = max(1, min(MAX_CATCHUP_STEPS, int(math.ceil(frame_delta - 1e-3))))
            step_delta = frame_delta / float(n_steps)
            gap_pos = om.MVector(self._prev_target_pos)
            gap_quat = om.MQuaternion(self._prev_target_quat)
            for step in range(1, n_steps + 1):
                step_pos, step_quat, step_sec = t_pos, t_quat, cur_sec
                if step < n_steps:
                    frac_gap = step / float(n_steps)
                    step_pos = gap_pos + (t_pos - gap_pos) * frac_gap
                    step_quat = _mquat_slerp(gap_quat, t_quat, frac_gap)
                    step_sec = cur_sec - (frame_delta - step_delta * step) * sec_per_frame

                # Advance simulation by dt
                dt = max(1e-4, min(0.25, step_delta * sec_per_frame))
                k_step = dt * REF_FPS
                tuned = abs(k_step - 1.0) < 1e-6
                wind_sec, loop_sec = step_sec, 0.0
                if loop_on:
                    start_sec = om.MTime(start_frame, om.MTime.uiUnit()).asUnits(om.MTime.kSeconds)
                    loop_sec = om.MTime(end_frame, om.MTime.uiUnit()).asUnits(om.MTime.kSeconds) - start_sec
                    wind_sec = step_sec - start_sec
                ext_f = up * -gravity + _eval_wind(
                    wind_sec, wind_dir, wind_str, wind_freq, wind_turb, loop_sec
                )
                cur_disp = step_pos - self._prev_target_pos
                cur_acc = cur_disp - self._prev_target_disp

                if solver_mode == MODE_KINETIC:
                    # Kinetic Procedural Mode
                    soft_clamped = max(0.0, min(0.97, softness))
                    lag_frames = 0.22 + soft_clamped * 9.5
                    alpha = max(0.04, min(1.0, 1.0 - math.exp(-1.0 / lag_frames)))
                    inert = max(0.0, min(0.85, inertia * 0.78))

                    if en_trans and not tuned:
                        p, _, _ = _lag_response(alpha, inert, 1.0 - 0.35 * alpha, k_step)
                        err, vel = self._sim_pos - step_pos, self._sim_vel
                        self._sim_pos = step_pos + err * p[0] + vel * p[1]
                        self._sim_vel = err * p[2] + vel * p[3]
                    elif en_trans:
                        pred_p = self._sim_pos + self._sim_vel * inert
                        next_p = pred_p + (step_pos - pred_p) * alpha
                        self._sim_vel = (next_p - self._sim_pos) * (1.0 - 0.35 * alpha)
                        self._sim_pos = next_p
                    else:
                        self._sim_pos = om.MVector(step_pos)

                    if en_rot and not tuned:
                        self._lag_rotation(
                            step_quat, aim_axis.rotateBy(step_quat), cur_disp, cur_acc, ext_f,
                            alpha, inert, soft_clamped, scale_norm, k_step,
                        )
                    elif en_rot:
                        q_pred = (self._sim_quat * _rotvec_to_mquat(self._sim_omega * inert)).normal()
                        whip_drive = (cur_disp * 0.55 + cur_acc * 0.70) * (1.0 / scale_norm)
                        aim_w = aim_axis.rotateBy(step_quat)
                        whip_axis = aim_w ^ (-whip_drive)
                        whip_mag = min(0.55, whip_axis.length() * (0.25 + soft_clamped * 0.90))
                        if whip_mag > EPS:
                            q_pred = (q_pred * _rotvec_to_mquat(whip_axis.normal() * whip_mag)).normal()

                        q_lag = _mquat_slerp(q_pred, step_quat, alpha)
                        if ext_f.length() > EPS:
                            trq = (aim_w ^ ext_f) * 0.045
                            if trq.length() > 0.8:
                                trq = trq.normal() * 0.8
                            q_lag = (q_lag * _rotvec_to_mquat(trq)).normal()
                        delta_rv = _mquat_to_rotvec(self._sim_quat.inverse() * q_lag)
                        if delta_rv.length() > 0.65:
                            delta_rv = delta_rv.normal() * 0.65
                        self._sim_omega = delta_rv * (1.0 - 0.3 * alpha)
                        self._sim_quat = q_lag
                    else:
                        self._sim_quat = om.MQuaternion(step_quat)
                else:
                    # Physics Mode: 2nd-Order Quaternion Spring-Damper
                    substeps = substeps_in
                    sub_dt = dt / float(substeps)
                    k = max(1.0, stiffness * (1.15 - 0.65 * softness))
                    c = max(0.2, damping * (1.0 - 0.35 * inertia))
                    pivot_accel = cur_acc * (1.0 / max(dt * dt, 1e-4))
                    tp_prev = self._prev_target_pos
                    tq_prev = self._prev_target_quat

                    for s_idx in range(substeps):
                        frac = float(s_idx + 1) / float(substeps)
                        tp_sub = tp_prev + (step_pos - tp_prev) * frac
                        tq_sub = _mquat_slerp(tq_prev, step_quat, frac)

                        if en_trans:
                            acc = (tp_sub - self._sim_pos) * k - self._sim_vel * c + ext_f
                            self._sim_vel += acc * sub_dt
                            self._sim_pos += self._sim_vel * sub_dt
                        else:
                            self._sim_pos = om.MVector(tp_sub)

                        if en_rot:
                            q_err = (self._sim_quat.inverse() * tq_sub).normal()
                            rot_err = _mquat_to_rotvec(q_err)
                            aim_w = aim_axis.rotateBy(self._sim_quat)
                            inert_f = (-pivot_accel) * (0.18 / scale_norm)
                            if inert_f.length() > 18.0:
                                inert_f = inert_f.normal() * 18.0
                            trq = aim_w ^ (inert_f + ext_f * 0.55)
                            ang_acc = rot_err * k - self._sim_omega * c + trq
                            self._sim_omega += ang_acc * sub_dt
                            if self._sim_omega.length() > 24.0:
                                self._sim_omega = self._sim_omega.normal() * 24.0
                            self._sim_quat = (self._sim_quat * _rotvec_to_mquat(self._sim_omega * sub_dt)).normal()
                            q_sub_rel = (self._sim_quat * tq_sub.inverse()).normal()
                            q_sub_clamped = _clamp_cone_mquat(q_sub_rel, aim_axis, cone_rad)
                            self._sim_quat = (q_sub_clamped * tq_sub).normal()
                        else:
                            self._sim_quat = om.MQuaternion(tq_sub)

                # Floor collision clamp on live preview position AND FK rotation tip!
                if floor_on:
                    min_y = floor_y + max(0.0, col_rad)
                    if en_trans and self._sim_pos * up < min_y:
                        self._sim_pos += up * (min_y - self._sim_pos * up)
                        self._sim_vel -= up * min(0.0, self._sim_vel * up)
                    if en_rot:
                        aim_w = aim_axis.rotateBy(self._sim_quat)
                        tip_pos = self._sim_pos + aim_w * seg_len
                        if tip_pos * up < min_y:
                            lifted = tip_pos + up * (min_y - tip_pos * up) - self._sim_pos
                            if lifted.length() > EPS:
                                lift_dir = lifted.normal()
                                axis_c = aim_w ^ lift_dir
                                dot_c = max(-1.0, min(1.0, aim_w * lift_dir))
                                if axis_c.length() > EPS:
                                    q_lift = om.MQuaternion(math.acos(dot_c), axis_c.normal())
                                    self._sim_quat = (self._sim_quat * q_lift).normal()
                                    self._sim_omega *= 0.4 ** k_step

                if colliders:
                    contact = False
                    if en_trans:
                        for col in colliders:
                            pushed = col.push_out(self._sim_pos, thickness)
                            if pushed is not None:
                                self._sim_pos = pushed
                                contact = True
                    if en_rot:
                        self._sim_quat, hit = _collide_bone(
                            self._sim_pos, self._sim_quat, aim_axis, seg_len, colliders, thickness
                        )
                        contact = contact or hit
                    if contact:
                        keep = (0.4 * (1.0 - col_friction)) ** k_step
                        self._sim_omega *= keep
                        self._sim_vel *= keep

                self._prev_target_disp = om.MVector(cur_disp)
                self._prev_target_pos = om.MVector(step_pos)
                self._prev_target_quat = om.MQuaternion(step_quat)
            self._last_frame = cur_frame
            if prerolling and abs(cur_frame - start_frame) < 1e-4:
                self._start_state = self._state_rel_to_target()
                self._start_state_frame = start_frame

        # Apply amplitude, twist scale, and angular cone limit non-destructively (instant slider feedback!)
        if en_rot:
            q_rel = (self._sim_quat * t_quat.inverse()).normal()
            q_sw, q_tw = _mquat_swing_twist(q_rel, aim_axis)
            q_sw_w = _rotvec_to_mquat(_mquat_to_rotvec(q_sw) * amp)
            q_tw_w = _rotvec_to_mquat(_mquat_to_rotvec(q_tw) * (amp * twist_scale))
            q_rel_w = _clamp_cone_mquat((q_tw_w * q_sw_w).normal(), aim_axis, cone_rad)
            out_w_quat = (q_rel_w * t_quat).normal()
        else:
            out_w_quat = om.MQuaternion(t_quat)

        out_w_pos = (t_pos + (self._sim_pos - t_pos) * min(1.5, amp)) if en_trans else om.MVector(t_pos)

        # The amplitude blend above can pull the bone back inside a collider: resolve the final pose too
        if colliders:
            if en_trans:
                for col in colliders:
                    pushed = col.push_out(out_w_pos, thickness)
                    if pushed is not None:
                        out_w_pos = pushed
            if en_rot:
                out_w_quat, _ = _collide_bone(out_w_pos, out_w_quat, aim_axis, seg_len, colliders, thickness)

        # Build output world matrix & local matrix relative to effective parentInverseMatrix
        out_tm = om.MTransformationMatrix()
        out_tm.setScale(t_scale, om.MSpace.kWorld)
        out_tm.setRotation(out_w_quat)
        out_tm.setTranslation(out_w_pos, om.MSpace.kWorld)
        out_world_mat = out_tm.asMatrix()

        local_pos = om.MVector(om.MPoint(out_w_pos) * parent_inv_mat)
        # Rotations are measured against the parent without its stretch, which would shear them.
        # Strip Maya jointOrient (M_local_rot = R * JO -> R = M_local_rot * JO^-1)
        local_euler = (out_w_quat * clean_parent_q.inverse() * jo_inv_quat).normal().asEulerRotation()
        local_euler.reorderIt(rot_order)

        # Per-axis X/Y/Z scale, and channels that cannot move: both around the controller's own keys
        scaled = any(abs(v - 1.0) > 1e-4 for v in axis_scale)
        held_rot = en_rot and not all(free & bit for bit in FREE_ROT)
        held_pos = en_trans and not all(free & bit for bit in FREE_POS)
        if scaled or held_rot or held_pos:
            tgt_lpos = om.MTransformationMatrix(src_mat).translation(om.MSpace.kTransform)
            tgt_le = (src_quat * jo_inv_quat).normal().asEulerRotation()
            tgt_le.reorderIt(rot_order)
            local_euler = local_euler.closestSolution(tgt_le)
            move = local_pos - om.MVector(om.MPoint(t_pos) * parent_inv_mat)
            f_pos = [axis_scale[i] if free & FREE_POS[i] else 0.0 for i in range(3)]
            f_rot = [axis_scale[i] if free & FREE_ROT[i] else 0.0 for i in range(3)]
            local_pos = om.MVector(*[tgt_lpos[i] + move[i] * f_pos[i] for i in range(3)])
            local_euler = om.MEulerRotation(
                tgt_le.x + _wrap_near(local_euler.x - tgt_le.x, 0.0) * f_rot[0],
                tgt_le.y + _wrap_near(local_euler.y - tgt_le.y, 0.0) * f_rot[1],
                tgt_le.z + _wrap_near(local_euler.z - tgt_le.z, 0.0) * f_rot[2],
                rot_order,
            )
            # Tell the next controller where this one really is
            if en_rot:
                out_w_quat = (local_euler.asQuaternion() * jo_inv_quat.inverse() * clean_parent_q).normal()
            if en_trans:
                out_w_pos = om.MVector(om.MPoint(local_pos) * parent_inv_mat.inverse())
            out_tm.setRotation(out_w_quat)
            out_tm.setTranslation(out_w_pos, om.MSpace.kWorld)
            out_world_mat = out_tm.asMatrix()

        # Continuous Euler unwrapping inside live DG node
        rx = _wrap_near(local_euler.x, self._prev_euler[0])
        ry = _wrap_near(local_euler.y, self._prev_euler[1])
        rz = _wrap_near(local_euler.z, self._prev_euler[2])
        self._prev_euler = (rx, ry, rz)

        # Cache snapshot (keep bounded to 1000 frames)
        if len(self._cache) > 1000:
            self._cache.clear()
        self._cache[frame_key] = (
            om.MVector(self._sim_pos),
            om.MVector(self._sim_vel),
            om.MQuaternion(self._sim_quat),
            om.MVector(self._sim_omega),
            self._prev_euler,
            om.MVector(self._prev_target_disp),
        )

        # Volume-preserving squash & stretch along the aim axis, driven by speed and swing
        out_scale = [float(base_scale[0]), float(base_scale[1]), float(base_scale[2])]
        axial = 1.0
        if stretch > EPS:
            if solver_mode == MODE_KINETIC:
                along = 0.0 if self._leapt else abs((self._prev_target_disp * (1.0 / (scale_norm * frame_k))) * aim_axis.rotateBy(out_w_quat))
                ratio = 1.0 + along * 0.45 + self._sim_omega.length() * 0.18
            else:
                ratio = 1.0 + self._sim_vel.length() / scale_norm * 0.08 + self._sim_omega.length() * 0.03
            axial = max(0.45, min(2.2, 1.0 + (ratio - 1.0) * stretch))
        if not free & FREE_SCALE:
            axial = parent_axial
        else:
            # The parent's stretch is inherited: only add what this bone needs on top, or it multiplies down the chain
            own = axial / parent_axial
            side = 1.0 / math.sqrt(own)
            for i, ax in enumerate((abs(aim_axis.x), abs(aim_axis.y), abs(aim_axis.z))):
                out_scale[i] *= ax * own + (1.0 - ax) * side

        # Write outputs
        h_tr = data.outputValue(self.aOutTranslate)
        h_tr.set3Double(local_pos.x, local_pos.y, local_pos.z)
        h_tr.setClean()

        data.outputValue(self.aOutRotateX).setMAngle(om.MAngle(rx, om.MAngle.kRadians))
        data.outputValue(self.aOutRotateY).setMAngle(om.MAngle(ry, om.MAngle.kRadians))
        data.outputValue(self.aOutRotateZ).setMAngle(om.MAngle(rz, om.MAngle.kRadians))
        data.outputValue(self.aOutRotate).setClean()

        h_sc = data.outputValue(self.aOutScale)
        h_sc.set3Double(out_scale[0], out_scale[1], out_scale[2])
        h_sc.setClean()

        data.outputValue(self.aOutAxial).setDouble(axial)
        data.outputValue(self.aOutAxial).setClean()

        h_wm = data.outputValue(self.aOutWorldMatrix)
        h_wm.setMMatrix(out_world_mat)
        h_wm.setClean()
        data.setClean(plug)


def initializePlugin(mobject: om.MObject) -> None:
    plugin = om.MFnPlugin(mobject, PLUGIN_VENDOR, PLUGIN_VERSION, "Any")
    plugin.registerNode(
        NODE_NAME,
        NODE_ID,
        ApexOverlapSolverNode.creator,
        ApexOverlapSolverNode.initialize,
        om.MPxNode.kDependNode,
    )


def uninitializePlugin(mobject: om.MObject) -> None:
    plugin = om.MFnPlugin(mobject)
    plugin.deregisterNode(NODE_ID)
