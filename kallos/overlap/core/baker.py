"""Non-destructive Maya 2025 baker: Animation Layers, Cycle Infinity, Euler Filter, RDP Simplifier, Single-Undo.

The overlap motion itself is never computed here. The bake plays the Live Preview and writes what the
controllers did (`record_live_preview`), so the baked motion is the previewed motion.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from ._np_compat import np

from ..constants import (
    BakeTarget,
    DEFAULT_ANIM_LAYER_PREFIX,
    DEFAULT_SELECTION_SET_PREFIX,
    SolverMode,
)
from ..presets import OverlapSettings
from ..i18n import msg
from . import earlier_bakes
from .hierarchy import DRIVEN, PlanEntry, get_maya_fps, sample_chain_animation, shared_anchor_flags
from .live_preview import (
    POS_ATTRS,
    ROT_ATTRS,
    ChainRecording,
    RecordedChannel,
    _undo_paused,
    is_live_preview_active,
    record_live_preview,
    replaced_plugs,
    settings_plan,
    stop_live_preview,
)
from .math_utils import euler_filter, rdp_simplify_keys
from .solvers import AttributeSpringSolver, KeyStaggerSolver

# Outside a baked range the overlap fades back into the original animation over this time
FADE_SECONDS = 8.0 / 24.0


@dataclass
class BakeReport:
    """Summary returned after a bake operation."""

    node_count: int = 0
    keys_written: int = 0
    keys_before_simplify: int = 0
    max_overlap_deg: float = 0.0
    max_overlap_units: float = 0.0
    layer_name: str = ""
    selection_set: str = ""
    elapsed_sec: float = 0.0
    baked_nodes: List[str] = field(default_factory=list)
    plan: List[PlanEntry] = field(default_factory=list)
    stacked: int = 0    # channels whose earlier bake was edited by hand: this one lies on top of it


@dataclass
class _Span:
    """The frames around the baked range in which the overlap fades out. Empty when nothing lies beyond it."""

    before: List[float] = field(default_factory=list)
    after: List[float] = field(default_factory=list)


def _prepare_target_layer(
    plugs: Sequence[str],
    settings: OverlapSettings,
    chain_label: str = "",
    existing: Optional[str] = None,
) -> Optional[str]:
    """The layer to key: `existing` (see `_existing_target`), or a new Maya animation layer.

    Only `plugs`, the channels about to be keyed, join the layer: an override layer freezes every
    unkeyed channel it contains, e.g. the walk translation of a controller baked for rotation.
    Returns None when the scene has no animation layers and the keys go straight onto the node.
    """
    import maya.cmds as cmds

    if existing is not None:
        if existing and existing != cmds.animLayer(query=True, root=True):
            _add_plugs_to_layer(existing, plugs)
        # With layers in the scene the base has to be named, or Maya keys whichever layer is selected
        return existing or None

    is_override = settings.bake_target != BakeTarget.NEW_LAYER_ADDITIVE.value
    suffix = f"_{chain_label}" if chain_label else ""
    desired_name = settings.layer_name.strip() or f"{DEFAULT_ANIM_LAYER_PREFIX}{suffix}"

    # Ensure unique layer name
    base_name = desired_name
    counter = 1
    while cmds.objExists(desired_name):
        desired_name = f"{base_name}_{counter:02d}"
        counter += 1

    layer = cmds.animLayer(desired_name, override=is_override, passthrough=is_override)
    _add_plugs_to_layer(layer, plugs)
    # Ensure BaseAnimation & all other layers are unselected, select our target layer
    for lyr in cmds.ls(type="animLayer") or []:
        cmds.animLayer(lyr, edit=True, selected=(lyr == layer))
    return layer


def _add_plugs_to_layer(layer: str, plugs: Sequence[str]) -> None:
    import maya.cmds as cmds

    for plug in plugs:
        cmds.animLayer(layer, edit=True, attribute=plug)


def _find_curves(node: str, attr: str, layer: Optional[str]) -> List[str]:
    """The animation curve(s) of `node.attr` on `layer` (or on the node itself without layers)."""
    import maya.cmds as cmds

    if layer:
        return cmds.animLayer(layer, query=True, findCurveForPlug=f"{node}.{attr}") or []
    return cmds.keyframe(node, attribute=attr, query=True, name=True) or []


def _simplify_curve(curve: str, frames: np.ndarray, tolerance: float) -> int:
    """Drop keys the curve does not need, keeping every frame within `tolerance`. Returns keys left.

    Works on the curve as written, so it is right for additive layers (which store offsets) as well.
    """
    import maya.cmds as cmds

    values = np.array([cmds.keyframe(curve, query=True, eval=True, time=(f, f))[0] for f in frames])
    keep = set(rdp_simplify_keys(frames, values, tolerance=tolerance, preserve_extrema=True))
    for idx, frame in enumerate(frames):
        if idx not in keep:
            cmds.cutKey(curve, time=(float(frame), float(frame)), clear=True)

    # The reduction assumes straight lines but the keys use smooth tangents: put back what drifted
    for _ in range(len(frames)):
        now = np.array([cmds.keyframe(curve, query=True, eval=True, time=(f, f))[0] for f in frames])
        drift = [int(i) for i in np.nonzero(np.abs(now - values) > tolerance)[0] if int(i) not in keep]
        if not drift:
            break
        for idx in drift:
            cmds.setKeyframe(
                curve, time=float(frames[idx]), value=float(values[idx]), inTangentType="auto", outTangentType="auto"
            )
        keep.update(drift)
    return len(keep)


def _write_channel_keys(
    node: str,
    attr: str,
    frames: np.ndarray,
    values: np.ndarray,
    layer: Optional[str],
    simplify: bool,
    tolerance: float,
    loop_enabled: bool,
) -> Tuple[int, int]:
    """Key `node.attr` so that it EVALUATES to `values`, returning `(written, raw_count)`.

    `setKeyframe(value=..., animLayer=...)` takes the final channel value and works out what the layer
    has to store, for override and additive layers alike. Never pass it an offset.
    """
    import maya.cmds as cmds

    first, last = float(frames[0]), float(frames[-1])
    kept = []  # borders where the animator's own curve goes on beyond the baked frames
    for curve in _find_curves(node, attr, layer):
        times = cmds.keyframe(curve, query=True, timeChange=True) or [first]
        kept = [t for t, more in ((first, times[0] < first), (last, times[-1] > last)) if more]
        for t in kept:
            cmds.setKeyframe(curve, insert=True, time=(t,))  # keeps the shape of the curve outside
        cmds.cutKey(
            curve,
            time=(first + 1e-3 if first in kept else first, last - 1e-3 if last in kept else last),
            clear=True,
        )

    kwargs = {"animLayer": layer} if layer else {}
    for frame, value in zip(frames, values):
        if float(frame) in kept:
            continue
        cmds.setKeyframe(
            node,
            attribute=attr,
            time=float(frame),
            value=float(value),
            inTangentType="auto",
            outTangentType="auto",
            **kwargs,
        )

    curves = _find_curves(node, attr, layer)
    for t in kept:
        side = "outTangentType" if t == first else "inTangentType"
        cmds.keyTangent(curves[0], edit=True, time=(t, t), lock=False)
        cmds.keyTangent(curves[0], edit=True, time=(t, t), **{side: "auto"})
    written = len(frames)
    if simplify and len(frames) > 3 and tolerance > 0.0 and curves:
        written = _simplify_curve(curves[0], frames, tolerance)

    if loop_enabled:
        # `setInfinity` ignores curve names, so the curves are set directly
        for curve in curves:
            cmds.setAttr(f"{curve}.preInfinity", 3)
            cmds.setAttr(f"{curve}.postInfinity", 3)

    return written, len(frames)


def _fade_span(rec: ChainRecording, settings: OverlapSettings) -> _Span:
    """Frames before and after the range that still belong to the shot."""
    import maya.cmds as cmds

    span = _Span()
    if settings.loop_enabled:
        return span
    first, last = float(rec.frames[0]), float(rec.frames[-1])
    shot = [cmds.playbackOptions(query=True, **{k: True}) for k in ("ast", "aet", "min", "max")]
    shot += cmds.keyframe(list(rec.rotate_orders) or [c.node for c in rec.channels], q=True, timeChange=True) or []
    count = max(1, int(round(FADE_SECONDS * get_maya_fps())))
    before, after = (min(count, int(math.floor(d + 1e-6))) for d in (first - min(shot), max(shot) - last))
    span.before = [first - i for i in range(max(0, before), 0, -1)]
    span.after = [last + i for i in range(1, max(0, after) + 1)]
    return span


def _sample_outside(rec: ChainRecording, span: _Span) -> Dict[int, Dict[float, float]]:
    """What each channel does in the fade frames (and at both ends of the range) without the new overlap."""
    import maya.cmds as cmds

    times = []
    if span.before:
        times += span.before + [float(rec.frames[0])]
    if span.after:
        times += span.after + [float(rec.frames[-1])]
    return {
        i: {t: float(cmds.getAttr(f"{ch.node}.{ch.attr}", time=t)) for t in times}
        for i, ch in enumerate(rec.channels)
    }


def _with_fade(ch: RecordedChannel, frames: np.ndarray, span: _Span, outside: Dict[float, float], turn: float):
    """`(frames, values)` with the overlap at both ends of the range fading into the original animation."""
    if not (span.before or span.after):
        return frames, ch.values

    def eased(times: Sequence[float], edge: float, value: float) -> List[float]:
        gap = value - outside[edge]
        turns = turn * round(gap / turn) if turn else 0.0  # the same rotation, counted another time round
        reach = abs(times[0] - edge) if times[0] < edge else abs(times[-1] - edge)
        return [
            outside[t] + turns + (gap - turns) * 0.5 * (1.0 + math.cos(math.pi * abs(t - edge) / reach))
            for t in times
        ]

    head = eased(span.before, float(frames[0]), float(ch.values[0])) if span.before else []
    tail = eased(span.after, float(frames[-1]), float(ch.values[-1])) if span.after else []
    all_frames = np.array(span.before + [float(f) for f in frames] + span.after, dtype=np.float64)
    return all_frames, np.array(head + [float(v) for v in ch.values] + tail, dtype=np.float64)


def _silence_outside(layer: str, span: _Span) -> None:
    """Switch an override layer off where it holds no keys, or it would freeze the animation there."""
    import maya.cmds as cmds

    keys = []
    if span.before:
        keys += [(span.before[0] - 1.0, 0.0), (span.before[0], 1.0)]
    if span.after:
        keys += [(span.after[-1], 1.0), (span.after[-1] + 1.0, 0.0)]
    for time_, value in keys:
        cmds.setKeyframe(layer, attribute="weight", time=time_, value=value)
    if keys:
        cmds.keyTangent(layer, attribute="weight", edit=True, outTangentType="step")


def _record_stagger(
    chains: Sequence[Sequence[str]],
    settings: OverlapSettings,
    start_frame: float,
    end_frame: float,
    progress_cb: Optional[Callable[[float], None]] = None,
) -> ChainRecording:
    """Key Offset mode: shift each controller's own keys in time (no simulation, so no preview)."""
    rec = ChainRecording(frames=np.zeros(0), plan=settings_plan(chains, settings, start_frame, end_frame))
    rec.replaces = replaced_plugs(rec.plan, settings)
    driven = {entry.node for entry in rec.plan if entry.status == DRIVEN}
    done = set()
    with _undo_paused(), earlier_bakes.hidden(rec.replaces):
        for c_idx, (chain, anchored) in enumerate(zip(chains, shared_anchor_flags(chains))):
            skip_first = (settings.skip_root or anchored) and len(chain) > 1
            data = sample_chain_animation(
                chain, start_frame, end_frame, aim_axis_override=settings.aim_axis_override
            )
            out = KeyStaggerSolver().solve(data, settings, skip_first=skip_first)
            rec.frames = data.frames
            for m, info in enumerate(data.nodes):
                if info.name not in driven or info.name in done:
                    continue
                done.add(info.name)
                rec.rotate_orders[info.name] = info.rotate_order
                for enabled, attrs, new, old in (
                    (settings.overlap_rotation, ROT_ATTRS, out.local_euler_deg, data.local_euler_deg),
                    (settings.overlap_translation, POS_ATTRS, out.local_pos, data.local_pos),
                ):
                    for axis, attr in enumerate(attrs):
                        if enabled and getattr(info.channels, attr):
                            rec.channels.append(
                                RecordedChannel(info.name, attr, new[:, m, axis], old[:, m, axis])
                            )
            if progress_cb:
                progress_cb((c_idx + 1) / float(len(chains)))
    return rec


def _tidy_rotations(rec: ChainRecording, apply_filter: bool) -> None:
    """Bring rotation curves next to the original keys and remove Euler flips. The pose never changes."""
    import maya.cmds as cmds

    half_turn = math.pi if cmds.currentUnit(query=True, angle=True) == "rad" else 180.0
    by_plug = {(c.node, c.attr): c for c in rec.channels}
    for node, order in rec.rotate_orders.items():
        rot = [by_plug[(node, a)] for a in ROT_ATTRS if (node, a) in by_plug]
        # The equivalent Euler solution changes all three axes, so a locked axis rules it out
        if apply_filter and len(rot) == 3:
            first = [ch.source[0] for ch in rot]
            values = np.vstack([first, np.stack([ch.values for ch in rot], axis=1)])
            fixed = euler_filter(values, order, half_turn)[1:]
            for axis, ch in enumerate(rot):
                ch.values = fixed[:, axis]
            continue
        for ch in rot:
            turns = round(float(ch.source[0] - ch.values[0]) / (2.0 * half_turn))
            ch.values = ch.values + turns * 2.0 * half_turn


def _close_loop(rec: ChainRecording, blend_frames: int) -> None:
    """Remove the last trace of mismatch between the final and first frame of the settled cycle.

    Only the overlap is closed. If the original animation itself does not loop, it is left alone.
    """
    count = len(rec.frames)
    if count <= 2:
        return
    span = max(2, min(int(blend_frames), count - 1))
    ease = 0.5 * (1.0 - np.cos(np.pi * np.arange(1, span + 1) / float(span)))
    for ch in rec.channels:
        offset = ch.values - ch.source
        ch.values = ch.values.copy()
        ch.values[-span:] += (offset[0] - offset[-1]) * ease


SKIP_REASONS = {
    "locked": ("채널 잠김", "channels locked", "チャンネルがロック中", "通道已锁定"),
    "constrained": ("컨스트레인이 움직임", "driven by a constraint", "コンストレイントが制御中", "由约束驱动"),
    "connected": (
        "익스프레션 등이 움직임", "driven by an expression or connection", "エクスプレッションなどが制御中", "由表达式等驱动"),
    "limb_ik": ("팔다리가 IK 상태", "limb is in IK", "手足が IK 状態", "肢体处于 IK 状态"),
    "limb_fk": ("팔다리가 FK 상태", "limb is in FK", "手足が FK 状態", "肢体处于 FK 状态"),
    "mesh": ("컨트롤러가 아닌 메시", "a mesh, not a control", "コントローラーではなくメッシュ", "是网格，不是控制器"),
    "not_control": ("컨트롤러가 아님", "not a control", "コントローラーではない", "不是控制器"),
}


def skip_text(plan: Sequence[PlanEntry], names: int = 2, attr: str = "reason") -> str:
    """"name (why), name (why) +3" for the controllers that get no overlap although they were picked.

    `attr="partly"`: those that get it on some axes only.
    """
    left = [e for e in plan if getattr(e, attr)]
    parts = ["{} ({})".format(e.node.rsplit("|", 1)[-1], msg(*SKIP_REASONS[getattr(e, attr)])) for e in left[:names]]
    return ", ".join(parts) + (" +{}".format(len(left) - names) if len(left) > names else "")


def nothing_to_move(plan: Sequence[PlanEntry]) -> str:
    text = msg("오버랩을 줄 수 있는 컨트롤러가 없습니다", "No controller here can get overlap",
               "オーバーラップを適用できるコントローラーがありません", "没有可以添加重叠的控制器")
    why = skip_text(plan)
    return f"{text}: {why}" if why else text


def bake_chain_overlap(
    node_names: Sequence[str],
    settings: OverlapSettings,
    start_frame: float,
    end_frame: float,
    collider_nodes: Sequence[str] = (),
    chain_label: str = "",
    progress_cb: Optional[Callable[[float], None]] = None,
    open_undo_chunk: bool = True,
) -> BakeReport:
    """Bake one chain. See `bake_chains_overlap`."""
    return bake_chains_overlap(
        [list(node_names)],
        settings,
        start_frame,
        end_frame,
        collider_nodes=collider_nodes,
        chain_label=chain_label,
        progress_cb=progress_cb,
        open_undo_chunk=open_undo_chunk,
    )


def bake_chains_overlap(
    chains: Sequence[Sequence[str]],
    settings: OverlapSettings,
    start_frame: float,
    end_frame: float,
    collider_nodes: Sequence[str] = (),
    chain_label: str = "",
    progress_cb: Optional[Callable[[float], None]] = None,
    open_undo_chunk: bool = True,
) -> BakeReport:
    """Bake one or SEVERAL chains (e.g. every skirt strand) exactly as the Live Preview shows them.

    - One undo chunk for everything (a single Ctrl+Z / Undo button reverts all strands).
    - "New layer" bake targets put every strand into ONE shared ApexOverlap layer.
    - A first node shared with another chain (skirt root / fork joint) is kept as a fixed anchor.
    - `open_undo_chunk=False` means the caller already opened one.
    """
    import maya.cmds as cmds

    t0 = time.perf_counter()
    clean = [[n for n in chain if cmds.objExists(n)] for chain in chains]
    clean = [c for c in clean if c]
    if not clean:
        return BakeReport()

    # Playback advancing the time in the middle of the recording would corrupt it
    was_playing = bool(cmds.play(query=True, state=True))
    if was_playing:
        cmds.play(state=False)
    try:
        if is_live_preview_active():
            stop_live_preview()

        def _record_prog(p: float) -> None:
            if progress_cb:
                progress_cb(0.02 + 0.68 * p)

        if settings.solver_mode == SolverMode.STAGGER.value:
            rec = _record_stagger(clean, settings, start_frame, end_frame, _record_prog)
        else:
            rec = record_live_preview(
                clean,
                settings,
                start_frame,
                end_frame,
                collider_nodes=collider_nodes,
                progress_cb=_record_prog,
            )
            _tidy_rotations(rec, settings.euler_filter)
            if settings.loop_enabled:
                _close_loop(rec, settings.loop_blend_frames)

        if not rec.channels:
            raise ValueError(nothing_to_move(rec.plan))
        report = _write_recording(rec, settings, chain_label, progress_cb, open_undo_chunk)
    finally:
        if was_playing:
            cmds.play(state=True)

    if progress_cb:
        progress_cb(1.0)
    report.elapsed_sec = time.perf_counter() - t0
    return report


def _existing_target(target: BakeTarget) -> Optional[str]:
    """The layer that is already there and will be keyed: "" without layers, None for a new layer."""
    import maya.cmds as cmds

    root = cmds.animLayer(query=True, root=True) or ""
    if target == BakeTarget.BASE_ANIMATION:
        return root
    if target == BakeTarget.ACTIVE_LAYER:
        # The layer highlighted in the layer editor. "bestAnimLayer" only knows layers the controllers are in.
        lit = [n for n in cmds.ls(type="animLayer") or [] if n != root and cmds.animLayer(n, query=True, selected=True)]
        if len(lit) == 1:
            return lit[0]
        active = cmds.animLayer(query=True, bestAnimLayer=True)
        if isinstance(active, (list, tuple)):
            active = active[0] if active else None
        if active and active != root:
            return str(active)
    return None


def _frozen_by_joining(layer: Optional[str], plugs: Sequence[str]) -> Dict[str, Dict[float, float]]:
    """Channels that are new to the animator's own override layer, with their animation over the whole shot.

    Such a layer holds the first and last baked pose outside the keys, and its weight is not ours to key.
    """
    import maya.cmds as cmds

    if not layer or layer == cmds.animLayer(query=True, root=True) or not cmds.getAttr(f"{layer}.override"):
        return {}
    members = {earlier_bakes.plug_key(p) for p in cmds.animLayer(layer, query=True, attribute=True) or []}
    low = min(cmds.playbackOptions(query=True, ast=True), cmds.playbackOptions(query=True, min=True))
    high = max(cmds.playbackOptions(query=True, aet=True), cmds.playbackOptions(query=True, max=True))
    times = [low + i for i in range(int(round(high - low)) + 1)]
    return {
        p: {t: float(cmds.getAttr(p, time=t)) for t in times}
        for p in plugs if earlier_bakes.plug_key(p) not in members
    }


def _with_whole_shot(frames: np.ndarray, values: np.ndarray, shot: Dict[float, float]):
    first, last = float(frames[0]), float(frames[-1])
    head = [t for t in sorted(shot) if t < first - 1e-3]
    tail = [t for t in sorted(shot) if t > last + 1e-3]
    return (
        np.array(head + [float(f) for f in frames] + tail, dtype=np.float64),
        np.array([shot[t] for t in head] + [float(v) for v in values] + [shot[t] for t in tail], dtype=np.float64),
    )


def _write_recording(
    rec: ChainRecording,
    settings: OverlapSettings,
    chain_label: str,
    progress_cb: Optional[Callable[[float], None]],
    open_undo_chunk: bool,
) -> BakeReport:
    """Key every recorded channel inside a single Maya undo chunk."""
    import maya.cmds as cmds

    report = BakeReport(baked_nodes=list(dict.fromkeys(c.node for c in rec.channels)), plan=rec.plan)
    report.node_count = len(report.baked_nodes)
    if not rec.channels:
        return report
    plugs = [f"{c.node}.{c.attr}" for c in rec.channels]
    target = BakeTarget(settings.bake_target)
    full_turn = 2.0 * math.pi if cmds.currentUnit(query=True, angle=True) == "rad" else 360.0

    if open_undo_chunk:
        cmds.undoInfo(openChunk=True, chunkName="ApexOverlapBake")
    cmds.refresh(suspend=True)
    try:
        span = _fade_span(rec, settings)
        window = (
            span.before[0] if span.before else float("-inf"),
            span.after[-1] if span.after else float("inf"),
        )
        existing = _existing_target(target)
        ours = bool(existing) and earlier_bakes.is_overlap_layer(existing)
        if ours and earlier_bakes.layer_window(existing) != window:
            existing, ours = None, False  # that layer is silent in some of these frames
        on_top = existing is None
        # The preview played without earlier bakes of these channels, so they must not add to (or hide) the
        # new keys either. Has to happen before keying: Maya solves each key against the audible layers.
        earlier_bakes.retire(rec.replaces, window, on_top, target=existing or "")
        # Joining a layer freezes a channel until it is keyed, so look at the animation first
        outside = _sample_outside(rec, span)
        joins = {} if ours else _frozen_by_joining(existing, plugs)
        layer = _prepare_target_layer(plugs, settings, chain_label, existing)
        report.layer_name = layer or "BaseAnimation"
        if on_top and layer:
            earlier_bakes.tag_layer(layer, window)
        # Keys that are about to be replaced on the animator's own curves
        originals = earlier_bakes.Originals() if not (on_top or ours) else None

        for idx, ch in enumerate(rec.channels):
            if ch.attr in ROT_ATTRS:
                tolerance = settings.simplify_tolerance
            elif ch.attr in POS_ATTRS:
                tolerance = settings.simplify_tolerance * 0.1
            else:
                tolerance = 0.005
            frames, values = _with_fade(
                ch, rec.frames, span, outside[idx], full_turn if ch.attr in ROT_ATTRS else 0.0
            )
            if plugs[idx] in joins:
                frames, values = _with_whole_shot(frames, values, joins[plugs[idx]])
            if originals:
                found = _find_curves(ch.node, ch.attr, layer)
                originals.before(plugs[idx], found[0] if found else None, (float(frames[0]), float(frames[-1])),
                                 joins.get(plugs[idx]))
            written, raw = _write_channel_keys(
                ch.node,
                ch.attr,
                frames,
                values,
                layer=layer,
                simplify=settings.smart_simplify,
                tolerance=tolerance,
                loop_enabled=settings.loop_enabled,
            )
            report.keys_written += written
            report.keys_before_simplify += raw
            if originals:
                now = _find_curves(ch.node, ch.attr, layer)
                if now:
                    originals.after(plugs[idx], now[0])
            peak = float(np.max(np.abs(ch.values - ch.source)))
            if ch.attr in ROT_ATTRS:
                report.max_overlap_deg = max(report.max_overlap_deg, peak * 360.0 / full_turn)
            elif ch.attr in POS_ATTRS:
                report.max_overlap_units = max(report.max_overlap_units, peak)
            if progress_cb:
                progress_cb(0.70 + 0.28 * ((idx + 1) / float(len(rec.channels))))

        # After keying: Maya solves each key with the weight the layer has at the current frame
        if on_top and layer and cmds.getAttr(f"{layer}.override"):
            _silence_outside(layer, span)
        if originals:
            report.stacked = len(originals.stacked)

        if settings.create_selection_set:
            set_base = f"{DEFAULT_SELECTION_SET_PREFIX}_{chain_label}" if chain_label else DEFAULT_SELECTION_SET_PREFIX
            report.selection_set = cmds.sets(report.baked_nodes, name=set_base)
    finally:
        cmds.refresh(suspend=False)
        if open_undo_chunk:
            cmds.undoInfo(closeChunk=True)
    return report


def get_selected_channelbox_attrs() -> List[Tuple[str, str]]:
    """Return `[(node, attr), ...]` selected in Maya's Main Channel Box."""
    import maya.cmds as cmds
    import maya.mel as mel

    sel_nodes = cmds.ls(selection=True) or []
    if not sel_nodes:
        return []

    try:
        main_cb = mel.eval("$tmp = $gChannelBoxName")
        attrs = cmds.channelBox(main_cb, query=True, selectedMainAttributes=True) or []
    except Exception:
        attrs = []

    pairs: List[Tuple[str, str]] = []
    for node in sel_nodes:
        for attr in attrs:
            plug = f"{node}.{attr}"
            if cmds.objExists(plug) and not cmds.getAttr(plug, lock=True):
                pairs.append((node, attr))
    return pairs


def bake_attribute_spring(
    node_attrs: Sequence[Tuple[str, str]],
    settings: OverlapSettings,
    start_frame: float,
    end_frame: float,
) -> BakeReport:
    """Apply 2nd-order harmonic spring to arbitrary Maya scalar attributes (Channel Box)."""
    import maya.cmds as cmds

    t0 = time.perf_counter()
    if not node_attrs:
        return BakeReport()
    if is_live_preview_active():
        stop_live_preview()

    if end_frame < start_frame:
        start_frame, end_frame = end_frame, start_frame

    num_steps = int(round(end_frame - start_frame)) + 1
    frames = np.array([start_frame + i for i in range(num_steps)], dtype=np.float64)
    fps = get_maya_fps()

    solver = AttributeSpringSolver()
    plugs = [f"{node}.{attr}" for node, attr in node_attrs]
    rec = ChainRecording(frames=frames, replaces=plugs)
    raw_vals = [np.zeros(len(frames), dtype=np.float64) for _ in node_attrs]
    saved_time = cmds.currentTime(query=True)
    cmds.refresh(suspend=True)
    try:
        with _undo_paused():
            try:
                with earlier_bakes.hidden(plugs):
                    for t_idx, frame in enumerate(frames):
                        cmds.currentTime(float(frame), edit=True)
                        for p_idx, plug in enumerate(plugs):
                            val = cmds.getAttr(plug)
                            if isinstance(val, (int, float)):
                                raw_vals[p_idx][t_idx] = float(val)
            finally:
                cmds.currentTime(saved_time, edit=True)  # not a step to undo
    finally:
        cmds.refresh(suspend=False)
    for (node, attr), arr in zip(node_attrs, raw_vals):
        rec.channels.append(RecordedChannel(node, attr, solver.solve_curve(frames, arr, fps, settings), arr))

    report = _write_recording(rec, settings, "AttrSpring", None, True)
    report.elapsed_sec = time.perf_counter() - t0
    return report
