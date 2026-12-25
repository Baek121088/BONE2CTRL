"""Core overlapping & secondary motion solvers for ApexOverlap.

Implements 4 distinct, production-hardened engines:
1. KineticProceduralSolver  — Non-dynamic Overlapper+ engine in Quaternion space with Teleport Guard.
2. QuatSpringDamperSolver   — Symplectic sub-stepped 2nd-order Quaternion + Translation harmonic spring.
3. VerletChainPBDSolver     — Position-Based Dynamics chain with Colliders, Pose Matching, Cone Limits,
                              Twist Follow-Through, and Volume-Preserving Squash & Stretch.
4. AttributeSpringSolver & KeyStaggerSolver — 1D channel spring and hierarchy keyframe time-offsetter.

All chain solvers support automatic Seamless Cycle Loop warmup + C1 boundary blending.

NOTE: the chain bake does NOT use engines 1-3. It records the `kallosOverlapSolver` live preview node
(see `live_preview.record_live_preview`), so preview and bake cannot drift apart. To change the overlap
motion, edit `plug-ins/kallos_overlap_solver.py`. Engine 4 is used by the key-offset / attribute tools.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

from ._np_compat import np

from ..constants import SolverMode
from ..presets import OverlapSettings
from .colliders import BaseCollider
from .math_utils import (
    EPS,
    FalloffRamp,
    clamp_quat_cone,
    evaluate_wind_force,
    quat_conjugate,
    quat_from_two_vectors,
    quat_identity,
    quat_multiply,
    quat_normalize,
    quat_rotate_vec,
    quat_slerp,
    quat_swing_twist,
    quat_to_rotvec,
    rotvec_to_quat,
    safe_normalize,
    unwrap_euler_sequence,
)


# ---------------------------------------------------------------------------
# Engine-Agnostic Chain Data Structures
# ---------------------------------------------------------------------------

@dataclass
class NodeChannelMask:
    """Flags indicating which transform channels are unlocked and writable."""

    tx: bool = True
    ty: bool = True
    tz: bool = True
    rx: bool = True
    ry: bool = True
    rz: bool = True
    sx: bool = False
    sy: bool = False
    sz: bool = False


@dataclass
class ChainNodeInfo:
    """Metadata for a single transform/joint/control in an overlap chain."""

    name: str
    rotate_order: str = "xyz"
    aim_axis: np.ndarray = field(default_factory=lambda: np.array([1.0, 0.0, 0.0], dtype=np.float64))
    segment_length: float = 10.0
    channels: NodeChannelMask = field(default_factory=NodeChannelMask)
    has_parent_in_chain: bool = False


@dataclass
class ChainAnimationData:
    """Sampled source animation for a chain of `M` nodes over `T` frames.

    Arrays have shapes:
    - `frames`: `(T,)`
    - `world_pos`: `(T, M, 3)`
    - `world_quat`: `(T, M, 4)`
    - `parent_world_pos`: `(T, M, 3)`
    - `parent_world_quat`: `(T, M, 4)`
    - `local_pos`: `(T, M, 3)`
    - `local_quat`: `(T, M, 4)`
    - `local_euler_deg`: `(T, M, 3)` (initial unwrapping reference)
    - `local_scale`: `(T, M, 3)`
    - `wind_dirs`: optional `(T, 3)` sampled from 3D viewport Wind Arrow rig
    - `wind_strengths`: optional `(T,)` sampled from 3D viewport Wind Arrow rig
    """

    nodes: List[ChainNodeInfo]
    frames: np.ndarray
    fps: float
    world_pos: np.ndarray
    world_quat: np.ndarray
    parent_world_pos: np.ndarray
    parent_world_quat: np.ndarray
    local_pos: np.ndarray
    local_quat: np.ndarray
    local_euler_deg: np.ndarray
    local_scale: np.ndarray
    # Relative transform from chain node `m-1` to node `m`'s effective parent space
    # (handles intermediate FKOffset / Zero / SDK groups & jointOrient cleanly!)
    parent_rel_pos: Optional[np.ndarray] = None    # (T, M, 3)
    parent_rel_quat: Optional[np.ndarray] = None   # (T, M, 4)
    parent_pos_quat: Optional[np.ndarray] = None   # (T, M, 4) raw parent+OPM quat (pre-jointOrient)
    parent_world_scale: Optional[np.ndarray] = None  # (T, M, 3) parent+OPM world scale
    local_pos_in_eff_parent: Optional[np.ndarray] = None  # (T, M, 3) exact offset in pq_eff frame
    wind_dirs: Optional[np.ndarray] = None
    wind_strengths: Optional[np.ndarray] = None

    @property
    def num_frames(self) -> int:
        return int(self.frames.shape[0])

    @property
    def num_nodes(self) -> int:
        return len(self.nodes)

    @property
    def dt(self) -> float:
        if self.num_frames >= 2:
            frame_step = abs(float(self.frames[1] - self.frames[0]))
            return max(1e-4, frame_step / max(1.0, float(self.fps)))
        return 1.0 / max(1.0, float(self.fps))


@dataclass
class ChainSolveResult:
    """Solved local transform curves ready for non-destructive Maya baking."""

    frames: np.ndarray
    local_pos: np.ndarray        # (T, M, 3)
    local_quat: np.ndarray       # (T, M, 4)
    local_euler_deg: np.ndarray  # (T, M, 3) continuously unwrapped!
    local_scale: np.ndarray      # (T, M, 3)
    world_pos: np.ndarray        # (T, M, 3)
    world_quat: np.ndarray       # (T, M, 4)


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------

def _world_to_local(
    w_pos: np.ndarray,
    w_quat: np.ndarray,
    p_pos: np.ndarray,
    p_quat: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    inv_pq = quat_conjugate(quat_normalize(p_quat))
    l_pos = quat_rotate_vec(inv_pq, w_pos - p_pos)
    l_quat = quat_normalize(quat_multiply(inv_pq, w_quat))
    return l_pos, l_quat


def _local_to_world(
    l_pos: np.ndarray,
    l_quat: np.ndarray,
    p_pos: np.ndarray,
    p_quat: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray]:
    w_pos = p_pos + quat_rotate_vec(p_quat, l_pos)
    w_quat = quat_normalize(quat_multiply(p_quat, l_quat))
    return w_pos, w_quat


def _effective_parent_world(
    data: ChainAnimationData,
    solved_world_pos: np.ndarray,
    solved_world_quat: np.ndarray,
    t: int,
    m: int,
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute node `m`'s effective parent world transform at frame `t`.

    Accounts for intermediate offset/zero/SDK groups (e.g., Advanced Skeleton / mGear)
    and jointOrient between chain node `m-1` and node `m`.
    """
    node = data.nodes[m]
    if node.has_parent_in_chain and m > 0:
        prev_p = solved_world_pos[t, m - 1]
        prev_q = solved_world_quat[t, m - 1]
        if data.parent_rel_pos is not None and data.parent_rel_quat is not None:
            return _local_to_world(
                data.parent_rel_pos[t, m],
                data.parent_rel_quat[t, m],
                prev_p,
                prev_q,
            )
        return prev_p, prev_q
    return data.parent_world_pos[t, m], data.parent_world_quat[t, m]


def _effective_target_world(
    data: ChainAnimationData,
    solved_world_pos: np.ndarray,
    solved_world_quat: np.ndarray,
    t: int,
    m: int,
) -> Tuple[np.ndarray, np.ndarray]:
    """Reconstruct node `m`'s rest target world pose using its already-solved parent."""
    p_pos, p_quat = _effective_parent_world(data, solved_world_pos, solved_world_quat, t, m)
    l_pos_eff = (
        data.local_pos_in_eff_parent[t, m]
        if data.local_pos_in_eff_parent is not None
        else data.local_pos[t, m]
    )
    return _local_to_world(l_pos_eff, data.local_quat[t, m], p_pos, p_quat)


def _apply_floor_clamp_single(
    sim_pos: np.ndarray,
    sim_vel: np.ndarray,
    sim_quat: np.ndarray,
    sim_omega: np.ndarray,
    aim_axis: np.ndarray,
    seg_len: float,
    settings: OverlapSettings,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Floor plane clamp matching `kallosOverlapSolver` MPxNode identically."""
    if not settings.floor_enabled:
        return sim_pos, sim_vel, sim_quat, sim_omega
    min_y = float(settings.floor_height) + max(0.0, float(settings.collider_radius))
    if settings.overlap_translation and sim_pos[1] < min_y:
        sim_pos = sim_pos.copy()
        sim_pos[1] = min_y
        if sim_vel[1] < 0.0:
            sim_vel = sim_vel.copy()
            sim_vel[1] = 0.0
    if settings.overlap_rotation:
        aim_w = quat_rotate_vec(sim_quat, aim_axis)
        tip_pos = sim_pos + aim_w * seg_len
        if tip_pos[1] < min_y:
            lifted = np.array([tip_pos[0], min_y, tip_pos[2]], dtype=np.float64) - sim_pos
            if float(np.linalg.norm(lifted)) > EPS:
                lift_dir = safe_normalize(lifted)
                q_lift = quat_from_two_vectors(aim_w, lift_dir)
                sim_quat = quat_normalize(quat_multiply(q_lift, sim_quat))
                sim_omega = sim_omega * 0.4
    return sim_pos, sim_vel, sim_quat, sim_omega


def _wind_at(
    data: ChainAnimationData,
    frame_idx: int,
    node_idx: int,
    settings: OverlapSettings,
    loop_period_sec: Optional[float],
) -> np.ndarray:
    t_sec = float(data.frames[frame_idx] - data.frames[0]) / max(1.0, data.fps)
    if data.wind_dirs is not None and data.wind_strengths is not None:
        w_dir = data.wind_dirs[frame_idx]
        w_str = float(data.wind_strengths[frame_idx])
    else:
        w_dir = np.asarray(settings.wind_direction, dtype=np.float64)
        w_str = float(settings.wind_strength)
    return evaluate_wind_force(
        time_sec=t_sec,
        node_phase=float(node_idx),
        direction=w_dir,
        strength=w_str,
        frequency=settings.wind_frequency,
        turbulence=settings.wind_turbulence,
        loop_period_sec=loop_period_sec,
    )


def _compute_squash_stretch_scale(
    base_scale: np.ndarray,
    aim_axis: np.ndarray,
    stretch_ratio: float,
    stretch_amount: float,
) -> np.ndarray:
    """Volume-preserving squash & stretch along `aim_axis`."""
    if stretch_amount <= EPS:
        return base_scale.copy()
    # Clamp ratio so geometry never inverts or blows up
    effective = 1.0 + (stretch_ratio - 1.0) * stretch_amount
    effective = max(0.45, min(2.2, effective))
    inv_sqrt = 1.0 / math.sqrt(effective)
    ax = np.abs(safe_normalize(aim_axis))
    # Blend axial vs transverse scale smoothly along dominant aim axis
    scale_mult = ax * effective + (1.0 - ax) * inv_sqrt
    return base_scale * scale_mult


def _build_loop_extended_data(
    data: ChainAnimationData,
    preroll_passes: int,
) -> Tuple[ChainAnimationData, int]:
    """Prepend `preroll_passes` seamless cyclic repetitions before the original clip.

    If `frames = [1..31]`, frame 31 matches frame 1 so the periodic base is `[1..30]` (len `N-1`).
    Returns `(extended_data, record_start_index)`.
    """
    n = data.num_frames
    if n <= 2 or preroll_passes <= 0:
        return data, 0

    # Periodic stride is N-1 when last frame wraps to first (standard Maya cycle 1..31 -> 30f loop)
    period = n - 1
    indices = []
    for _ in range(preroll_passes):
        indices.extend(range(period))
    record_start = len(indices)
    indices.extend(range(n))

    idx_arr = np.asarray(indices, dtype=np.int64)
    dt_frame = float(data.frames[1] - data.frames[0])
    start_f = float(data.frames[0]) - record_start * dt_frame
    ext_frames = start_f + np.arange(len(indices), dtype=np.float64) * dt_frame

    return (
        ChainAnimationData(
            nodes=data.nodes,
            frames=ext_frames,
            fps=data.fps,
            world_pos=data.world_pos[idx_arr],
            world_quat=data.world_quat[idx_arr],
            parent_world_pos=data.parent_world_pos[idx_arr],
            parent_world_quat=data.parent_world_quat[idx_arr],
            local_pos=data.local_pos[idx_arr],
            local_quat=data.local_quat[idx_arr],
            local_euler_deg=data.local_euler_deg[idx_arr],
            local_scale=data.local_scale[idx_arr],
            parent_rel_pos=data.parent_rel_pos[idx_arr] if data.parent_rel_pos is not None else None,
            parent_rel_quat=data.parent_rel_quat[idx_arr] if data.parent_rel_quat is not None else None,
            parent_pos_quat=data.parent_pos_quat[idx_arr] if data.parent_pos_quat is not None else None,
            parent_world_scale=data.parent_world_scale[idx_arr] if data.parent_world_scale is not None else None,
            local_pos_in_eff_parent=(
                data.local_pos_in_eff_parent[idx_arr] if data.local_pos_in_eff_parent is not None else None
            ),
            wind_dirs=data.wind_dirs[idx_arr] if data.wind_dirs is not None else None,
            wind_strengths=data.wind_strengths[idx_arr] if data.wind_strengths is not None else None,
        ),
        record_start,
    )


def _close_loop_seam(
    world_pos: np.ndarray,
    world_quat: np.ndarray,
    local_scale: np.ndarray,
    blend_frames: int,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Guarantee exact C0/C1 seamless closure where `state[-1] == state[0]`."""
    t_count, m_count = world_pos.shape[0], world_pos.shape[1]
    if t_count <= 2:
        return world_pos, world_quat, local_scale

    out_pos = world_pos.copy()
    out_quat = world_quat.copy()
    out_scale = local_scale.copy()

    # Smooth cosine-ramped residual distribution across the tail of the loop
    w_len = max(2, min(blend_frames, t_count - 1))
    for m in range(m_count):
        pos_err = out_pos[0, m] - out_pos[-1, m]
        scale_err = out_scale[0, m] - out_scale[-1, m]
        # Relative rotation error: q_err * q_end == q_start
        q_err = quat_normalize(quat_multiply(out_quat[0, m], quat_conjugate(out_quat[-1, m])))

        for k in range(w_len):
            idx = t_count - w_len + k
            # Cosine ease-in weight: 0 at start of blend window, 1 at final frame
            u = float(k + 1) / float(w_len)
            w = 0.5 * (1.0 - math.cos(math.pi * u))
            out_pos[idx, m] = out_pos[idx, m] + pos_err * w
            out_scale[idx, m] = out_scale[idx, m] + scale_err * w
            q_corr = quat_slerp(quat_identity(), q_err, w)
            out_quat[idx, m] = quat_normalize(quat_multiply(q_corr, out_quat[idx, m]))

        # Exact pin on final frame
        out_pos[-1, m] = out_pos[0, m]
        out_quat[-1, m] = out_quat[0, m]
        out_scale[-1, m] = out_scale[0, m]

    return out_pos, out_quat, out_scale


def _finalize_chain_result(
    data: ChainAnimationData,
    solved_world_pos: np.ndarray,
    solved_world_quat: np.ndarray,
    solved_scale: np.ndarray,
    settings: OverlapSettings,
) -> ChainSolveResult:
    """Convert solved world poses into hierarchical local transforms + continuous Euler curves."""
    t_count = data.num_frames
    m_count = data.num_nodes

    local_pos = np.zeros_like(data.local_pos)
    local_quat = np.zeros_like(data.local_quat)
    local_euler = np.zeros_like(data.local_euler_deg)

    axis_mult = np.array(
        settings.axis_scale[:3] if len(settings.axis_scale) >= 3 else [1.0, 1.0, 1.0],
        dtype=np.float64,
    )
    use_axis_mult = bool(np.any(np.abs(axis_mult - 1.0) > 1e-5))

    for m in range(m_count):
        node = data.nodes[m]
        for t in range(t_count):
            p_pos, p_quat = _effective_parent_world(data, solved_world_pos, solved_world_quat, t, m)

            lp, lq = _world_to_local(
                solved_world_pos[t, m],
                solved_world_quat[t, m],
                p_pos,
                p_quat,
            )
            if settings.overlap_translation:
                if (
                    data.local_pos_in_eff_parent is not None
                    and data.parent_pos_quat is not None
                    and data.parent_world_scale is not None
                ):
                    tp, _ = _local_to_world(
                        data.local_pos_in_eff_parent[t, m],
                        data.local_quat[t, m],
                        p_pos,
                        p_quat,
                    )
                    delta_w = solved_world_pos[t, m] - tp
                    jo_rel = quat_normalize(
                        quat_multiply(quat_conjugate(data.parent_world_quat[t, m]), data.parent_pos_quat[t, m])
                    )
                    cur_pos_q = quat_normalize(quat_multiply(p_quat, jo_rel))
                    ps = data.parent_world_scale[t, m]
                    safe_ps = np.where(np.abs(ps) > EPS, ps, 1.0)
                    lp = data.local_pos[t, m] + quat_rotate_vec(quat_conjugate(cur_pos_q), delta_w) / safe_ps
                if use_axis_mult:
                    lp = data.local_pos[t, m] + (lp - data.local_pos[t, m]) * axis_mult
                local_pos[t, m] = lp
            else:
                local_pos[t, m] = data.local_pos[t, m]
            local_quat[t, m] = lq if settings.overlap_rotation else data.local_quat[t, m]

        # Continuous gimbal-safe Euler unwrapping starting near source frame 0
        eulers_m = unwrap_euler_sequence(
            local_quat[:, m, :],
            rotate_order=node.rotate_order,
            initial_euler_deg=data.local_euler_deg[0, m],
        )
        if settings.overlap_rotation and use_axis_mult:
            eulers_m = data.local_euler_deg[:, m, :] + (eulers_m - data.local_euler_deg[:, m, :]) * axis_mult
        local_euler[:, m, :] = eulers_m

    return ChainSolveResult(
        frames=data.frames.copy(),
        local_pos=local_pos,
        local_quat=local_quat,
        local_euler_deg=local_euler,
        local_scale=solved_scale,
        world_pos=solved_world_pos,
        world_quat=solved_world_quat,
    )


# ---------------------------------------------------------------------------
# Solver 1: Kinetic Procedural Engine (Overlapper+ Non-Dynamic)
# ---------------------------------------------------------------------------

class KineticProceduralSolver:
    """Explosion-proof procedural quaternion lag + momentum overshoot + Teleport Guard.

    Cascades hierarchically from Root to Tip so child nodes organically inherit
    their parent's lagged world motion, producing lush, snappy overlapping waves.
    """

    def solve(
        self,
        data: ChainAnimationData,
        settings: OverlapSettings,
        colliders: Sequence[BaseCollider] = (),
        loop_period_sec: Optional[float] = None,
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        t_count = data.num_frames
        m_count = data.num_nodes
        dt = data.dt

        ramp = FalloffRamp(settings.normalized_ramp_points())
        ramp_vals = ramp.sample_chain(m_count)

        w_pos = data.world_pos.copy()
        w_quat = data.world_quat.copy()
        l_scale = data.local_scale.copy()

        max_cone_rad = math.radians(max(1.0, min(180.0, settings.cone_limit_deg)))

        for m in range(m_count):
            node = data.nodes[m]
            if m == 0 and settings.skip_root:
                continue

            weight = max(0.0, min(2.0, settings.amplitude * ramp_vals[m]))
            if weight <= EPS:
                continue

            # Same formula as the `kallosOverlapSolver` node at 24 fps (reference only, not used by the bake)
            soft = max(0.0, min(0.97, settings.softness))
            lag_frames = 0.22 + soft * 9.5
            follow_alpha = max(0.04, min(1.0, 1.0 - math.exp(-(dt * 24.0) / lag_frames)))
            inertia = max(0.0, min(0.85, settings.inertia * 0.78))
            seg_len = max(0.2, float(node.segment_length))
            scale_norm = max(1.0, seg_len if settings.adaptive_scale else 10.0)

            # Reconstruct target world pose using ALREADY-SOLVED parent transform (cascading wave!)
            target_pos = np.zeros((t_count, 3), dtype=np.float64)
            target_quat = np.zeros((t_count, 4), dtype=np.float64)
            for t in range(t_count):
                tp, tq = _effective_target_world(data, w_pos, w_quat, t, m)
                target_pos[t] = tp
                target_quat[t] = tq

            # Internal simulation state stays UNSCALED; `weight` is applied non-destructively to output!
            sim_pos = target_pos[0].copy()
            sim_vel = np.zeros(3, dtype=np.float64)
            sim_quat = target_quat[0].copy()
            sim_omega = np.zeros(3, dtype=np.float64)
            prev_disp = np.zeros(3, dtype=np.float64)

            for t in range(t_count):
                tp = target_pos[t]
                tq = target_quat[t]

                if t == 0:
                    sim_pos = tp.copy()
                    sim_vel[:] = 0.0
                    sim_quat = tq.copy()
                    sim_omega[:] = 0.0
                    prev_disp[:] = 0.0
                elif settings.teleport_guard > 0.0 and float(np.linalg.norm(tp - target_pos[t - 1])) > settings.teleport_guard:
                    sim_pos = tp.copy()
                    sim_vel[:] = 0.0
                    sim_quat = tq.copy()
                    sim_omega[:] = 0.0
                    prev_disp[:] = 0.0
                else:
                    cur_disp = tp - target_pos[t - 1]
                    cur_acc = cur_disp - prev_disp
                    ext_force = (
                        np.array([0.0, -settings.gravity, 0.0], dtype=np.float64)
                        + _wind_at(data, t, m, settings, loop_period_sec)
                    ) * ramp_vals[m]

                    # --- Translation procedural overlap + inertia ---
                    if settings.overlap_translation:
                        pred_p = sim_pos + sim_vel * inertia
                        next_p = pred_p + (tp - pred_p) * follow_alpha
                        sim_vel = (next_p - sim_pos) * (1.0 - 0.35 * follow_alpha)
                        sim_pos = next_p
                    else:
                        sim_pos = tp.copy()

                    # --- Rotation procedural overlap (pure Quaternion + whip + wind/gravity) ---
                    if settings.overlap_rotation:
                        q_pred = quat_normalize(quat_multiply(rotvec_to_quat(sim_omega * inertia), sim_quat))

                        whip_drive = (cur_disp * 0.55 + cur_acc * 0.70) / scale_norm
                        aim_world = quat_rotate_vec(tq, node.aim_axis)
                        whip_axis = np.cross(aim_world, -whip_drive)
                        whip_mag = min(0.55, float(np.linalg.norm(whip_axis)) * (0.25 + soft * 0.90))
                        if whip_mag > EPS:
                            q_whip = rotvec_to_quat(safe_normalize(whip_axis) * whip_mag)
                            q_pred = quat_normalize(quat_multiply(q_whip, q_pred))

                        q_lag = quat_slerp(q_pred, tq, follow_alpha)

                        if float(np.linalg.norm(ext_force)) > EPS:
                            torque_world = np.cross(aim_world, ext_force) * 0.045
                            torque_mag = float(np.linalg.norm(torque_world))
                            if torque_mag > EPS:
                                torque_clamped = safe_normalize(torque_world) * min(0.8, torque_mag)
                                q_lag = quat_normalize(quat_multiply(rotvec_to_quat(torque_clamped), q_lag))

                        delta_rv = quat_to_rotvec(quat_multiply(q_lag, quat_conjugate(sim_quat)))
                        rv_norm = float(np.linalg.norm(delta_rv))
                        if rv_norm > 0.65:
                            delta_rv = delta_rv * (0.65 / rv_norm)
                        sim_omega = delta_rv * (1.0 - 0.3 * follow_alpha)
                        sim_quat = q_lag
                    else:
                        sim_quat = tq.copy()

                    sim_pos, sim_vel, sim_quat, sim_omega = _apply_floor_clamp_single(
                        sim_pos, sim_vel, sim_quat, sim_omega, node.aim_axis, seg_len, settings
                    )
                    prev_disp = cur_disp

                # Apply amplitude * ramp, twist scale, and angular cone limit ONLY to output!
                if settings.overlap_rotation:
                    q_rel = quat_normalize(quat_multiply(quat_conjugate(tq), sim_quat))
                    q_swing, q_twist = quat_swing_twist(q_rel, node.aim_axis)
                    q_swing_scaled = rotvec_to_quat(quat_to_rotvec(q_swing) * weight)
                    q_twist_scaled = rotvec_to_quat(quat_to_rotvec(q_twist) * (weight * settings.twist_scale))
                    q_rel_scaled = quat_normalize(quat_multiply(q_swing_scaled, q_twist_scaled))
                    q_rel_clamped = clamp_quat_cone(q_rel_scaled, node.aim_axis, max_cone_rad, softness=0.0)
                    out_quat = quat_normalize(quat_multiply(tq, q_rel_clamped))
                else:
                    out_quat = tq

                out_pos = tp + (sim_pos - tp) * min(1.5, weight) if settings.overlap_translation else tp

                # Optional Squash & Stretch based on frame velocity
                if settings.stretch > EPS and t > 0:
                    vel_vec = (out_pos - w_pos[t - 1, m]) / max(scale_norm, EPS)
                    aim_w = quat_rotate_vec(out_quat, node.aim_axis)
                    stretch_ratio = 1.0 + abs(float(np.dot(vel_vec, aim_w))) * 0.45 + float(
                        np.linalg.norm(sim_omega)
                    ) * 0.18
                    l_scale[t, m] = _compute_squash_stretch_scale(
                        data.local_scale[t, m], node.aim_axis, stretch_ratio, settings.stretch
                    )

                w_pos[t, m] = out_pos
                w_quat[t, m] = out_quat

        return w_pos, w_quat, l_scale


# ---------------------------------------------------------------------------
# Solver 2: Quaternion Spring-Damper Engine (2nd-Order Harmonic Oscillator)
# ---------------------------------------------------------------------------

class QuatSpringDamperSolver:
    """Symplectic sub-stepped 2nd-order harmonic oscillator in Quaternion + World Position space."""

    def solve(
        self,
        data: ChainAnimationData,
        settings: OverlapSettings,
        colliders: Sequence[BaseCollider] = (),
        loop_period_sec: Optional[float] = None,
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        t_count = data.num_frames
        m_count = data.num_nodes
        dt = data.dt
        substeps = max(2, min(16, int(settings.substeps)))
        sub_dt = dt / float(substeps)

        ramp = FalloffRamp(settings.normalized_ramp_points())
        ramp_vals = ramp.sample_chain(m_count)

        w_pos = data.world_pos.copy()
        w_quat = data.world_quat.copy()
        l_scale = data.local_scale.copy()

        max_cone_rad = math.radians(max(1.0, min(180.0, settings.cone_limit_deg)))

        for m in range(m_count):
            node = data.nodes[m]
            if m == 0 and settings.skip_root:
                continue

            weight = max(0.0, min(2.0, settings.amplitude * ramp_vals[m]))
            if weight <= EPS:
                continue

            # Same formula as the `kallosOverlapSolver` node at 24 fps (reference only, not used by the bake)
            seg_len = max(0.2, float(node.segment_length))
            scale_norm = max(1.0, seg_len if settings.adaptive_scale else 10.0)
            stiff_k = max(1.0, settings.stiffness * (1.25 - 0.55 * ramp_vals[m]) * (1.15 - 0.65 * settings.softness))
            damp_c = max(0.2, settings.damping * (1.0 - 0.35 * settings.inertia))

            # Build cascaded target pose trajectory using solved parent
            target_pos = np.zeros((t_count, 3), dtype=np.float64)
            target_quat = np.zeros((t_count, 4), dtype=np.float64)
            for t in range(t_count):
                tp, tq = _effective_target_world(data, w_pos, w_quat, t, m)
                target_pos[t] = tp
                target_quat[t] = tq

            sim_pos = target_pos[0].copy()
            sim_vel = np.zeros(3, dtype=np.float64)
            sim_quat = target_quat[0].copy()
            sim_omega = np.zeros(3, dtype=np.float64)
            prev_disp = np.zeros(3, dtype=np.float64)

            for t in range(t_count):
                tp_prev = target_pos[t - 1] if t > 0 else target_pos[0]
                tp_curr = target_pos[t]
                tq_prev = target_quat[t - 1] if t > 0 else target_quat[0]
                tq_curr = target_quat[t]

                if t == 0:
                    sim_pos = tp_curr.copy()
                    sim_vel[:] = 0.0
                    sim_quat = tq_curr.copy()
                    sim_omega[:] = 0.0
                    prev_disp[:] = 0.0
                    w_pos[t, m] = sim_pos
                    w_quat[t, m] = sim_quat
                    continue

                # Teleport guard
                if settings.teleport_guard > 0.0:
                    if float(np.linalg.norm(tp_curr - tp_prev)) > settings.teleport_guard:
                        sim_pos = tp_curr.copy()
                        sim_vel[:] = 0.0
                        sim_quat = tq_curr.copy()
                        sim_omega[:] = 0.0
                        prev_disp[:] = 0.0
                        w_pos[t, m] = sim_pos
                        w_quat[t, m] = sim_quat
                        continue

                cur_disp = tp_curr - tp_prev
                cur_acc = cur_disp - prev_disp
                pivot_accel = cur_acc / max(dt * dt, 1e-4)

                ext_force = (
                    np.array([0.0, -settings.gravity, 0.0], dtype=np.float64)
                    + _wind_at(data, t, m, settings, loop_period_sec)
                ) * ramp_vals[m]

                for s in range(substeps):
                    frac = float(s + 1) / float(substeps)
                    tp_sub = tp_prev + (tp_curr - tp_prev) * frac
                    tq_sub = quat_slerp(tq_prev, tq_curr, frac)

                    # --- Translation 2nd-order spring ---
                    if settings.overlap_translation:
                        accel = stiff_k * (tp_sub - sim_pos) - damp_c * sim_vel + ext_force
                        sim_vel = sim_vel + accel * sub_dt
                        sim_pos = sim_pos + sim_vel * sub_dt
                    else:
                        sim_pos = tp_sub

                    # --- Rotation 2nd-order quaternion spring ---
                    if settings.overlap_rotation:
                        q_err = quat_multiply(tq_sub, quat_conjugate(sim_quat))
                        rot_err = quat_to_rotvec(q_err)

                        aim_world = quat_rotate_vec(sim_quat, node.aim_axis)
                        inertial_f = -pivot_accel * (0.18 / scale_norm)
                        inert_norm = float(np.linalg.norm(inertial_f))
                        if inert_norm > 18.0:
                            inertial_f = inertial_f * (18.0 / inert_norm)
                        total_f = inertial_f + ext_force * 0.55
                        torque = np.cross(aim_world, total_f)

                        ang_accel = stiff_k * rot_err - damp_c * sim_omega + torque
                        sim_omega = sim_omega + ang_accel * sub_dt
                        om_norm = float(np.linalg.norm(sim_omega))
                        if om_norm > 24.0:
                            sim_omega = sim_omega * (24.0 / om_norm)
                        sim_quat = quat_normalize(quat_multiply(rotvec_to_quat(sim_omega * sub_dt), sim_quat))
                        q_sub_rel = quat_normalize(quat_multiply(quat_conjugate(tq_sub), sim_quat))
                        q_sub_clamped = clamp_quat_cone(q_sub_rel, node.aim_axis, max_cone_rad, softness=0.0)
                        sim_quat = quat_normalize(quat_multiply(tq_sub, q_sub_clamped))
                    else:
                        sim_quat = tq_sub

                sim_pos, sim_vel, sim_quat, sim_omega = _apply_floor_clamp_single(
                    sim_pos, sim_vel, sim_quat, sim_omega, node.aim_axis, seg_len, settings
                )
                prev_disp = cur_disp

                # Blend amplitude, separate swing/twist, and enforce angular cone limit
                if settings.overlap_rotation:
                    q_rel = quat_normalize(quat_multiply(quat_conjugate(tq_curr), sim_quat))
                    q_swing, q_twist = quat_swing_twist(q_rel, node.aim_axis)
                    q_rel_weighted = quat_normalize(
                        quat_multiply(
                            rotvec_to_quat(quat_to_rotvec(q_swing) * weight),
                            rotvec_to_quat(quat_to_rotvec(q_twist) * (weight * settings.twist_scale)),
                        )
                    )
                    q_rel_clamped = clamp_quat_cone(q_rel_weighted, node.aim_axis, max_cone_rad, softness=0.0)
                    out_quat = quat_normalize(quat_multiply(tq_curr, q_rel_clamped))
                else:
                    out_quat = tq_curr

                out_pos = tp_curr + (sim_pos - tp_curr) * min(1.5, weight) if settings.overlap_translation else tp_curr

                if settings.stretch > EPS:
                    vel_mag = float(np.linalg.norm(sim_vel)) / max(scale_norm, EPS)
                    stretch_ratio = 1.0 + vel_mag * 0.08 + float(np.linalg.norm(sim_omega)) * 0.03
                    l_scale[t, m] = _compute_squash_stretch_scale(
                        data.local_scale[t, m], node.aim_axis, stretch_ratio, settings.stretch
                    )

                w_pos[t, m] = out_pos
                w_quat[t, m] = out_quat

        return w_pos, w_quat, l_scale


# ---------------------------------------------------------------------------
# Solver 3: Verlet PBD Chain (True Physics + Colliders + Pose Matching)
# ---------------------------------------------------------------------------

class VerletChainPBDSolver:
    """Position-Based Dynamics (Verlet) chain solver with:
    - Exact distance preservation (plus optional elastic Squash & Stretch)
    - Pose Matching / Guide Strength toward animator's keyed silhouette
    - Angular Cone Limits
    - Floor / Sphere / Capsule / Mesh Colliders with surface friction
    - Minimum-Twist Parallel-Transport orientation reconstruction + Twist Follow-Through
    """

    def solve(
        self,
        data: ChainAnimationData,
        settings: OverlapSettings,
        colliders: Sequence[BaseCollider] = (),
        loop_period_sec: Optional[float] = None,
    ) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        t_count = data.num_frames
        m_count = data.num_nodes
        dt = data.dt

        # For single-node chains (no child segment), fall back cleanly to Quaternion Spring
        if m_count < 1:
            return data.world_pos.copy(), data.world_quat.copy(), data.local_scale.copy()

        substeps = max(2, min(16, int(settings.substeps)))
        sub_dt = dt / float(substeps)
        pbd_iters = 6

        ramp = FalloffRamp(settings.normalized_ramp_points())
        # M+1 particles: particles 0..M-1 are the M nodes, particle M is the virtual tip!
        p_count = m_count + 1
        node_ramps = ramp.sample_chain(m_count)
        particle_ramps = node_ramps + [node_ramps[-1]]

        # Rest bone lengths between consecutive particles
        rest_lengths = np.zeros(m_count, dtype=np.float64)
        for m in range(m_count - 1):
            rest_lengths[m] = max(0.05, float(np.linalg.norm(data.world_pos[0, m + 1] - data.world_pos[0, m])))
        rest_lengths[m_count - 1] = max(0.05, float(data.nodes[-1].segment_length))

        # Build goal particle positions (T, M+1, 3) from animator's keyed animation
        goal_pts = np.zeros((t_count, p_count, 3), dtype=np.float64)
        goal_pts[:, :m_count, :] = data.world_pos
        last_aim = safe_normalize(data.nodes[-1].aim_axis)
        for t in range(t_count):
            tip_dir = quat_rotate_vec(data.world_quat[t, m_count - 1], last_aim)
            goal_pts[t, m_count] = data.world_pos[t, m_count - 1] + tip_dir * rest_lengths[m_count - 1]

        # Initialize particle state at frame 0
        pos = goal_pts[0].copy()
        prev_pos = goal_pts[0].copy()

        w_pos = data.world_pos.copy()
        w_quat = data.world_quat.copy()
        l_scale = data.local_scale.copy()

        # Convert intuitive parameters to frame-rate & substep-invariant PBD constants
        # Per-frame velocity damping converted cleanly to per-substep retention
        frame_drag = max(0.02, min(0.85, 0.06 + settings.damping * 0.045))
        substep_retention = (1.0 - frame_drag) ** (1.0 / float(substeps))
        # Pose retention rate (s^-1): higher stiffness / lower softness hugs keyed silhouette tighter
        pose_rate = max(0.0, settings.stiffness * (1.0 - 0.72 * settings.softness) * 0.35)
        max_cone_rad = math.radians(max(1.0, min(180.0, settings.cone_limit_deg)))
        # Gravity scaled to Maya centimeters (animator-friendly scale)
        grav_vec = np.array([0.0, -settings.gravity * 35.0, 0.0], dtype=np.float64)

        # Twist follow-through state per bone
        twist_state = [quat_identity() for _ in range(m_count)]

        for t in range(t_count):
            g_prev = goal_pts[t - 1] if t > 0 else goal_pts[0]
            g_curr = goal_pts[t]

            # Teleport guard on root particle
            if t > 0 and settings.teleport_guard > 0.0:
                if float(np.linalg.norm(g_curr[0] - g_prev[0])) > settings.teleport_guard:
                    pos = g_curr.copy()
                    prev_pos = g_curr.copy()

            for s in range(substeps):
                frac = float(s + 1) / float(substeps)
                g_sub = g_prev + (g_curr - g_prev) * frac

                # 1. Verlet integration
                for i in range(p_count):
                    if i == 0 and (settings.skip_root or not settings.overlap_translation):
                        pos[0] = g_sub[0].copy()
                        prev_pos[0] = g_sub[0].copy()
                        continue

                    r_w = particle_ramps[i]
                    wind_f = _wind_at(data, t, min(i, m_count - 1), settings, loop_period_sec) * 35.0
                    ext_a = (grav_vec + wind_f) * r_w

                    vel = (pos[i] - prev_pos[i]) * substep_retention
                    prev_pos[i] = pos[i].copy()
                    pos[i] = pos[i] + vel + ext_a * (sub_dt * sub_dt)

                    # 2. Pose Matching / Guide Strength (substep-invariant exponential pull!)
                    # Stronger near root (low ramp), looser near tip (high ramp)
                    eff_rate = pose_rate * max(0.15, 1.35 - 0.85 * r_w)
                    guide = 1.0 - math.exp(-eff_rate * sub_dt)
                    pos[i] = pos[i] + (g_sub[i] - pos[i]) * guide

                # 3. PBD Constraint Projection Loop (Distance + Cone Limit + Colliders)
                for _ in range(pbd_iters):
                    # Pin root
                    if settings.skip_root or not settings.overlap_translation:
                        pos[0] = g_sub[0].copy()

                    # Distance & elastic stretch constraints
                    stretch_compliance = max(0.0, min(0.85, settings.stretch * 0.55))
                    for m in range(m_count):
                        seg = pos[m + 1] - pos[m]
                        dist = float(np.linalg.norm(seg))
                        target_len = rest_lengths[m]
                        if dist > EPS:
                            corr = (dist - target_len) / dist
                            # Allow controlled elastic stretch when stretch > 0
                            stiff_factor = 1.0 - stretch_compliance
                            delta = seg * (corr * stiff_factor)
                            if m == 0 and (settings.skip_root or not settings.overlap_translation):
                                pos[m + 1] = pos[m + 1] - delta
                            else:
                                # Weighted inverse mass: root heavier, tip lighter
                                pos[m] = pos[m] + delta * 0.25
                                pos[m + 1] = pos[m + 1] - delta * 0.75

                    # Angular Cone Limit relative to animator's keyed segment direction
                    if max_cone_rad < math.pi - 1e-4:
                        for m in range(m_count):
                            keyed_dir = safe_normalize(g_sub[m + 1] - g_sub[m])
                            sim_seg = pos[m + 1] - pos[m]
                            seg_len = float(np.linalg.norm(sim_seg))
                            if seg_len > EPS:
                                sim_dir = sim_seg / seg_len
                                cos_ang = max(-1.0, min(1.0, float(np.dot(keyed_dir, sim_dir))))
                                ang = math.acos(cos_ang)
                                if ang > max_cone_rad:
                                    q_swing = quat_from_two_vectors(keyed_dir, sim_dir)
                                    rv = quat_to_rotvec(q_swing)
                                    rv_len = float(np.linalg.norm(rv))
                                    if rv_len > EPS:
                                        clamped_dir = quat_rotate_vec(
                                            rotvec_to_quat((rv / rv_len) * max_cone_rad), keyed_dir
                                        )
                                        pos[m + 1] = pos[m] + clamped_dir * seg_len

                    # Resolve all active colliders (Floor, Sphere, Capsule, Mesh)
                    if colliders:
                        start_idx = 1 if settings.skip_root else 0
                        for i in range(start_idx, p_count):
                            for col in colliders:
                                pos[i], _ = col.resolve_point(
                                    pos[i],
                                    prev_pos[i],
                                    point_radius=settings.collider_radius,
                                    friction=settings.collider_friction,
                                    frame_index=t,
                                )

            # 4. Reconstruct exact world transforms from simulated particle chain
            for m in range(m_count):
                node = data.nodes[m]
                if m == 0 and settings.skip_root:
                    w_pos[t, 0] = data.world_pos[t, 0]
                    w_quat[t, 0] = data.world_quat[t, 0]
                    continue

                weight = max(0.0, min(1.5, settings.amplitude * node_ramps[m]))

                # Position blend (pure FK rotation rigs keep parent-driven position unless translation overlap ON)
                ref_pos, ref_quat = _effective_target_world(data, w_pos, w_quat, t, m)
                if settings.overlap_translation:
                    blended_p = g_curr[m] + (pos[m] - g_curr[m]) * weight
                    # Hard-guarantee collider non-penetration even after ramp blending!
                    if colliders:
                        for col in colliders:
                            blended_p, _ = col.resolve_point(
                                blended_p,
                                prev_pos[m],
                                point_radius=settings.collider_radius,
                                friction=0.0,
                                frame_index=t,
                            )
                    w_pos[t, m] = blended_p
                else:
                    w_pos[t, m] = ref_pos

                # Aim bone's world aim axis toward simulated segment direction (shortest-arc swing -> 0 gimbal flip!)
                aim_local = safe_normalize(node.aim_axis)
                ref_aim_world = quat_rotate_vec(ref_quat, aim_local)
                sim_seg = pos[m + 1] - pos[m]
                sim_len = float(np.linalg.norm(sim_seg))
                if sim_len > EPS and settings.overlap_rotation:
                    sim_dir = sim_seg / sim_len
                    q_delta_swing = quat_from_two_vectors(ref_aim_world, sim_dir)
                    # Blend by amplitude * ramp and enforce cone limit to prevent 180-deg flip artifacts
                    q_delta_weighted = rotvec_to_quat(quat_to_rotvec(q_delta_swing) * weight)
                    q_swung = quat_normalize(quat_multiply(q_delta_weighted, ref_quat))
                    q_rel_v = quat_normalize(quat_multiply(quat_conjugate(ref_quat), q_swung))
                    q_rel_v = clamp_quat_cone(q_rel_v, aim_local, max_cone_rad, softness=0.08)
                    q_swung = quat_normalize(quat_multiply(ref_quat, q_rel_v))

                    # Twist follow-through lag around local aim axis
                    if settings.twist_scale > EPS:
                        _, q_ref_twist = quat_swing_twist(ref_quat, ref_aim_world)
                        twist_alpha = max(0.05, min(1.0, 1.0 - settings.softness * 0.75))
                        twist_state[m] = quat_slerp(twist_state[m], q_ref_twist, twist_alpha)
                        q_twist_lag = quat_multiply(twist_state[m], quat_conjugate(q_ref_twist))
                        q_twist_scaled = rotvec_to_quat(
                            quat_to_rotvec(q_twist_lag) * (weight * settings.twist_scale * 0.5)
                        )
                        q_swung = quat_normalize(quat_multiply(q_twist_scaled, q_swung))

                    w_quat[t, m] = q_swung
                else:
                    w_quat[t, m] = ref_quat

                # Squash & Stretch scale from actual elastic bone length ratio
                if settings.stretch > EPS:
                    ratio = sim_len / max(rest_lengths[m], EPS)
                    l_scale[t, m] = _compute_squash_stretch_scale(
                        data.local_scale[t, m], aim_local, ratio, settings.stretch
                    )

        return w_pos, w_quat, l_scale


# ---------------------------------------------------------------------------
# Solver 4A: Attribute Spring Solver (Any 1D Channel / BlendShape / Float Attr)
# ---------------------------------------------------------------------------

class AttributeSpringSolver:
    """2nd-order harmonic spring + procedural lag for arbitrary 1D animated attributes."""

    def solve_curve(
        self,
        frames: np.ndarray,
        values: np.ndarray,
        fps: float,
        settings: OverlapSettings,
    ) -> np.ndarray:
        n = len(frames)
        if n <= 1:
            return values.copy()

        dt = abs(float(frames[1] - frames[0])) / max(1.0, float(fps))
        substeps = max(2, min(16, int(settings.substeps)))
        sub_dt = dt / float(substeps)

        stiff_k = max(1.0, settings.stiffness * (1.2 - 0.6 * settings.softness))
        damp_c = max(0.2, settings.damping * (1.0 - 0.35 * settings.inertia))
        amp = max(0.0, min(2.0, settings.amplitude))

        # Seamless loop support via cyclic pre-roll
        if settings.loop_enabled and n > 2:
            period = n - 1
            passes = max(1, int(settings.loop_preroll_passes))
            ext_idx = list(range(period)) * passes + list(range(n))
            record_start = period * passes
            src = values[ext_idx]
        else:
            record_start = 0
            src = values

        total = len(src)
        sim_out = np.zeros(total, dtype=np.float64)
        x = float(src[0])
        v = 0.0

        for t in range(total):
            prev_target = float(src[t - 1]) if t > 0 else float(src[0])
            curr_target = float(src[t])

            if t > 0 and settings.teleport_guard > 0.0 and abs(curr_target - prev_target) > settings.teleport_guard:
                x = curr_target
                v = 0.0
                sim_out[t] = x
                continue

            for s in range(substeps):
                frac = float(s + 1) / float(substeps)
                tgt = prev_target + (curr_target - prev_target) * frac
                a = stiff_k * (tgt - x) - damp_c * v
                v += a * sub_dt
                x += v * sub_dt

            sim_out[t] = curr_target + (x - curr_target) * amp

        result = sim_out[record_start:].copy()

        # Seam closure for loops
        if settings.loop_enabled and n > 2:
            err = result[0] - result[-1]
            w_len = max(2, min(settings.loop_blend_frames, n - 1))
            for k in range(w_len):
                idx = n - w_len + k
                u = float(k + 1) / float(w_len)
                w = 0.5 * (1.0 - math.cos(math.pi * u))
                result[idx] += err * w
            result[-1] = result[0]

        return result


# ---------------------------------------------------------------------------
# Solver 4B: Smart Key Stagger / Time Offsetter (animBot-style)
# ---------------------------------------------------------------------------

class KeyStaggerSolver:
    """Progressively staggers existing chain local curves down the hierarchy with falloff & loop wrap."""

    def solve(
        self,
        data: ChainAnimationData,
        settings: OverlapSettings,
        skip_first: Optional[bool] = None,
    ) -> ChainSolveResult:
        if skip_first is None:
            skip_first = settings.skip_root
        t_count = data.num_frames
        m_count = data.num_nodes
        frames = data.frames

        ramp = FalloffRamp(settings.normalized_ramp_points())
        ramp_vals = ramp.sample_chain(m_count)

        out_pos = data.local_pos.copy()
        out_euler = data.local_euler_deg.copy()
        out_quat = data.local_quat.copy()
        out_scale = data.local_scale.copy()

        f_start = float(frames[0])
        f_end = float(frames[-1])
        loop_span = max(EPS, f_end - f_start)

        cum_offset = 0.0
        for m in range(m_count):
            if m == 0 and skip_first:
                continue
            cum_offset += settings.stagger_frames * (0.35 + 0.65 * ramp_vals[m])
            amp = settings.stagger_amplitude

            shifted_frames = frames - cum_offset
            if settings.stagger_loop_wrap and t_count > 2:
                shifted_frames = f_start + np.mod(shifted_frames - f_start, loop_span)
            else:
                shifted_frames = np.clip(shifted_frames, f_start, f_end)

            for axis in range(3):
                if settings.overlap_rotation:
                    base_mean = float(np.mean(data.local_euler_deg[:, m, axis]))
                    sampled = np.interp(shifted_frames, frames, data.local_euler_deg[:, m, axis])
                    out_euler[:, m, axis] = base_mean + (sampled - base_mean) * amp
                if settings.overlap_translation:
                    base_mean = float(np.mean(data.local_pos[:, m, axis]))
                    sampled = np.interp(shifted_frames, frames, data.local_pos[:, m, axis])
                    out_pos[:, m, axis] = base_mean + (sampled - base_mean) * amp

        return ChainSolveResult(
            frames=frames.copy(),
            local_pos=out_pos,
            local_quat=out_quat,
            local_euler_deg=out_euler,
            local_scale=out_scale,
            world_pos=data.world_pos.copy(),
            world_quat=data.world_quat.copy(),
        )


# ---------------------------------------------------------------------------
# Unified Solver Dispatcher (with Seamless Loop Wrapper)
# ---------------------------------------------------------------------------

def solve_chain(
    data: ChainAnimationData,
    settings: OverlapSettings,
    colliders: Sequence[BaseCollider] = (),
    progress_cb: Optional[Callable[[float], None]] = None,
) -> ChainSolveResult:
    """Run the selected ApexOverlap engine on `ChainAnimationData` with optional Seamless Loop."""
    mode = SolverMode(settings.solver_mode)
    if mode == SolverMode.STAGGER:
        if progress_cb:
            progress_cb(1.0)
        return KeyStaggerSolver().solve(data, settings)

    # Prepare seamless loop pre-roll if enabled
    loop_period_sec: Optional[float] = None
    if settings.loop_enabled and data.num_frames > 2:
        loop_period_sec = abs(float(data.frames[-1] - data.frames[0])) / max(1.0, data.fps)
        work_data, record_start = _build_loop_extended_data(data, max(1, int(settings.loop_preroll_passes)))
    else:
        work_data, record_start = data, 0

    if progress_cb:
        progress_cb(0.25)

    if mode == SolverMode.KINETIC:
        solver = KineticProceduralSolver()
    elif mode == SolverMode.SPRING:
        solver = QuatSpringDamperSolver()
    elif mode == SolverMode.VERLET:
        solver = VerletChainPBDSolver()
    else:
        solver = KineticProceduralSolver()

    ext_w_pos, ext_w_quat, ext_scale = solver.solve(
        work_data,
        settings,
        colliders=colliders,
        loop_period_sec=loop_period_sec,
    )

    if progress_cb:
        progress_cb(0.75)

    # Slice out the recorded clip after warmup pre-roll
    w_pos = ext_w_pos[record_start:]
    w_quat = ext_w_quat[record_start:]
    l_scale = ext_scale[record_start:]

    if settings.loop_enabled and data.num_frames > 2:
        w_pos, w_quat, l_scale = _close_loop_seam(
            w_pos, w_quat, l_scale, blend_frames=max(2, int(settings.loop_blend_frames))
        )

    result = _finalize_chain_result(data, w_pos, w_quat, l_scale, settings)
    if progress_cb:
        progress_cb(1.0)
    return result
