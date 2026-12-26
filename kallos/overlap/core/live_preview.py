"""Real-time non-destructive Live Preview manager using `kallosOverlapSolver` MPxNode.

Workflow:
1. `start_live_preview(nodes, settings, start_frame)` ensures the solver plug-in is loaded,
   records every original incoming animCurve connection & rest value into a scene manifest,
   builds an isolated proxy + `kallosOverlapSolver` DG network, and connects live outputs to the chain.
2. `update_live_parameters(settings)` updates all active `kallosOverlapSolver` nodes live as the
   user drags UI sliders during Maya viewport playback!
3. `stop_live_preview()` disconnects every preview node, restores 100% of original connections
   and values verbatim, and deletes the temporary preview group cleanly.
4. `record_live_preview(...)` builds that same network, plays it frame by frame and returns what the
   controllers did. The bake writes exactly this recording, so bake == preview by construction.
"""

from __future__ import annotations

import json
import os
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Set, Tuple

from ._np_compat import np

from ..constants import (
    ColliderType,
    PLUGIN_FILENAME,
    PREVIEW_GROUP_NAME,
    ROTATE_ORDER_TO_INDEX,
    SOLVER_NODE_TYPE,
    SolverMode,
)
from ..presets import OverlapSettings
from . import earlier_bakes
from .hierarchy import (
    DRIVEN,
    PlanEntry,
    _is_descendant_of,
    flatten_chains,
    get_maya_fps,
    inspect_chain_nodes,
    plan_chains,
)
from .math_utils import FalloffRamp
from ..i18n import msg


MANIFEST_ATTR = "apexPreviewManifestJson"
REQUIRED_PLUGIN_VERSION = "2.4.0"

_SOLVER_MODE_INDEX = {SolverMode.KINETIC.value: 0, SolverMode.SPRING.value: 1, SolverMode.VERLET.value: 2}
_COLLIDER_SHAPE_INDEX = {ColliderType.SPHERE.value: 0, ColliderType.CAPSULE.value: 1, ColliderType.MESH.value: 2}

ROT_ATTRS = ("rx", "ry", "rz")
POS_ATTRS = ("tx", "ty", "tz")
SCL_ATTRS = ("sx", "sy", "sz")
_SOLVER_OUTPUTS = {
    "rx": "outRotateX", "ry": "outRotateY", "rz": "outRotateZ",
    "tx": "outTranslateX", "ty": "outTranslateY", "tz": "outTranslateZ",
    "sx": "outScaleX", "sy": "outScaleY", "sz": "outScaleZ",
}

# Played before the range, so it begins in motion. Gravity and wind need longer to come to rest.
LEAD_IN_SECONDS, LEAD_IN_SECONDS_FORCES = 1.0, 2.0

# Loop mode: passes are repeated until two in a row agree this closely (deg / units)
LOOP_SETTLE_TOLERANCE = 0.01
LOOP_MAX_PASSES = 16


@dataclass
class RecordedChannel:
    """One controller channel as played by the Live Preview (UI units, one value per frame)."""

    node: str
    attr: str
    values: np.ndarray
    source: np.ndarray  # the animator's original motion, without overlap


@dataclass
class ChainRecording:
    frames: np.ndarray
    channels: List[RecordedChannel] = field(default_factory=list)
    rotate_orders: Dict[str, str] = field(default_factory=dict)
    # Channels whose earlier overlap was not heard while recording, so it must not be heard after the bake either
    replaces: List[str] = field(default_factory=list)
    plan: List[PlanEntry] = field(default_factory=list)


def ensure_solver_plugin_loaded() -> bool:
    """Load (or safely hot-upgrade) the BONE2CTRL solver plug-in into Maya 2025."""
    import maya.cmds as cmds

    this_dir = os.path.dirname(os.path.abspath(__file__))
    # BONE2CTRL: the solver plug-in ships inside the package (kallos/overlap/plug-ins).
    candidate = os.path.normpath(os.path.join(this_dir, "..", "plug-ins", PLUGIN_FILENAME))
    if not os.path.isfile(candidate):
        candidate = os.path.normpath(os.path.join(this_dir, "..", "..", "..", "plug-ins", PLUGIN_FILENAME))
    if os.path.isfile(candidate):
        from ... import plain_paths

        candidate = plain_paths.plugin(candidate)

    if cmds.pluginInfo(PLUGIN_FILENAME, query=True, loaded=True):
        # Attempt clean hot-upgrade ONLY when safe (never force-unload, which poisons Maya's node type!)
        try:
            ver = str(cmds.pluginInfo(PLUGIN_FILENAME, query=True, version=True) or "")
            existing = cmds.ls(type=SOLVER_NODE_TYPE) or []
            if ver and ver != REQUIRED_PLUGIN_VERSION and not existing and os.path.isfile(candidate):
                try:
                    cmds.unloadPlugin(PLUGIN_FILENAME)
                    cmds.loadPlugin(candidate, quiet=True)
                except Exception:
                    # Keep currently loaded plugin safely until user restarts Maya
                    if not cmds.pluginInfo(PLUGIN_FILENAME, query=True, loaded=True):
                        cmds.loadPlugin(candidate, quiet=True)
        except Exception:
            pass
        return str(cmds.pluginInfo(PLUGIN_FILENAME, query=True, version=True) or "") == REQUIRED_PLUGIN_VERSION

    # The copy shipped inside BONE2CTRL first, then anything on MAYA_PLUG_IN_PATH.
    if os.path.isfile(candidate):
        try:
            cmds.loadPlugin(candidate, quiet=True)
            if cmds.pluginInfo(PLUGIN_FILENAME, query=True, loaded=True):
                return True
        except Exception:
            pass
    try:
        cmds.loadPlugin(PLUGIN_FILENAME, quiet=True)
    except Exception:
        pass
    return bool(cmds.pluginInfo(PLUGIN_FILENAME, query=True, loaded=True))


def is_live_preview_active() -> bool:
    import maya.cmds as cmds

    return bool(cmds.objExists(PREVIEW_GROUP_NAME))


def _read_manifest() -> Dict:
    import maya.cmds as cmds

    if not cmds.objExists(PREVIEW_GROUP_NAME):
        return {}
    if not cmds.attributeQuery(MANIFEST_ATTR, node=PREVIEW_GROUP_NAME, exists=True):
        return {}
    raw = cmds.getAttr(f"{PREVIEW_GROUP_NAME}.{MANIFEST_ATTR}") or "{}"
    try:
        return json.loads(raw)
    except ValueError:
        return {}


def _write_manifest(manifest: Dict) -> None:
    import maya.cmds as cmds

    if not cmds.attributeQuery(MANIFEST_ATTR, node=PREVIEW_GROUP_NAME, exists=True):
        cmds.addAttr(PREVIEW_GROUP_NAME, ln=MANIFEST_ATTR, dt="string")
    cmds.setAttr(f"{PREVIEW_GROUP_NAME}.{MANIFEST_ATTR}", json.dumps(manifest), type="string")


def settings_plan(
    chains: Sequence[Sequence[str]], settings: OverlapSettings, start_frame: float, end_frame: float
) -> List[PlanEntry]:
    """What a preview or bake with these settings does with every controller of `chains`."""
    return plan_chains(
        chains, settings.skip_root, settings.overlap_rotation, settings.overlap_translation, start_frame, end_frame
    )


def replaced_plugs(plan: Sequence[PlanEntry], settings: OverlapSettings) -> List[str]:
    """The channels a new overlap takes over from an earlier one. Fixed anchors keep theirs."""
    import maya.cmds as cmds

    attrs = SCL_ATTRS
    if settings.overlap_translation:
        attrs = POS_ATTRS + attrs
    if settings.overlap_rotation:
        attrs = ROT_ATTRS + attrs
    return [
        f"{e.node}.{a}" for e in plan if e.status == DRIVEN for a in attrs if cmds.objExists(f"{e.node}.{a}")
    ]


def start_live_preview(
    node_names: Sequence[str],
    settings: OverlapSettings,
    start_frame: float,
    end_frame: Optional[float] = None,
    collider_nodes: Sequence[str] = (),
) -> int:
    """Build the non-destructive `kallosOverlapSolver` live preview network for one chain."""
    return start_live_preview_chains([list(node_names)], settings, start_frame, end_frame, collider_nodes)


def start_live_preview_chains(
    chains: Sequence[Sequence[str]],
    settings: OverlapSettings,
    start_frame: float,
    end_frame: Optional[float] = None,
    collider_nodes: Sequence[str] = (),
) -> int:
    """Build live preview networks for SEVERAL chains at once (e.g. every skirt strand).

    A chain whose first node is shared with another chain (the skirt root / fork joint) keeps
    that node as a fixed anchor, so no controller is ever driven by two solvers.
    `end_frame` defaults to the end of the playback range (only used by Loop mode).
    """
    import maya.cmds as cmds

    if end_frame is None:
        end_frame = float(cmds.playbackOptions(query=True, maxTime=True))
    count = _build_preview_network(chains, settings, start_frame, end_frame, collider_nodes)
    if not count:
        return 0

    # The simulation needs every frame: real-time playback that drops frames would show a motion
    # no bake can reproduce. Speed stays capped at real time.
    manifest = _read_manifest()
    manifest["playback"] = [
        float(cmds.playbackOptions(query=True, playbackSpeed=True)),
        float(cmds.playbackOptions(query=True, maxPlaybackSpeed=True)),
    ]
    _write_manifest(manifest)
    cmds.playbackOptions(edit=True, playbackSpeed=0)
    cmds.playbackOptions(edit=True, maxPlaybackSpeed=1)

    settle_live_preview(settings, start_frame, end_frame)
    return count


def settle_live_preview(settings: OverlapSettings, start_frame: float, end_frame: float) -> None:
    """Bring a running preview into the state the bake starts from, and back to the current frame.

    Needed after building it and after a setting changed: the first frame depends on the motion before it.
    """
    import maya.cmds as cmds

    manifest = _read_manifest()
    if not manifest.get("solvers") or not (settings.loop_enabled or settings.lead_in):
        return
    frames = _frame_range(start_frame, end_frame)
    now = float(cmds.currentTime(query=True))
    with _undo_paused(), _refresh_suspended():
        try:
            if settings.loop_enabled and len(frames) > 2:
                # Show the settled cycle right away instead of a first pass that starts from rest
                _play_settled(_driven_plugs(manifest, settings), frames, settings)
            else:
                _play_lead_in(manifest, settings, frames[0])
            for f in frames[frames < now]:
                cmds.currentTime(float(f), edit=True)
                _read_plugs(_solver_plugs(manifest))
        finally:
            cmds.currentTime(now, edit=True)


def _solver_plugs(manifest: Dict) -> List[str]:
    return [f"{e['node']}.outRotateX" for e in manifest["solvers"]]


def _play_lead_in(manifest: Dict, settings: OverlapSettings, start_frame: float) -> None:
    """Play the frames before the range. Every solver remembers how it arrives at the start frame."""
    import maya.cmds as cmds

    if settings.loop_enabled or not settings.lead_in:
        return
    forces = settings.gravity or settings.wind_strength or settings.wind_rig_node
    seconds = LEAD_IN_SECONDS_FORCES if forces else LEAD_IN_SECONDS
    count = max(1, int(round(seconds * get_maya_fps())))
    solvers = [e["node"] for e in manifest["solvers"]]
    cmds.currentTime(float(start_frame) - count, edit=True)
    for solver in solvers:
        cmds.setAttr(f"{solver}.prerollStart", float(start_frame) - count)
        cmds.setAttr(f"{solver}.prerolling", True)
    try:
        for i in range(count + 1):
            cmds.currentTime(float(start_frame) - count + i, edit=True)
            _read_plugs(_solver_plugs(manifest))
    finally:
        for solver in solvers:
            cmds.setAttr(f"{solver}.prerolling", False)


def _build_preview_network(
    chains: Sequence[Sequence[str]],
    settings: OverlapSettings,
    start_frame: float,
    end_frame: float,
    collider_nodes: Sequence[str],
) -> int:
    import maya.cmds as cmds

    if is_live_preview_active():
        stop_live_preview()

    if not ensure_solver_plugin_loaded():
        raise RuntimeError(msg(
            "업데이트된 솔버 플러그인({name} {ver})을 불러오지 못했습니다. Maya를 재시작한 뒤 다시 시도해 주세요.",
            "Could not load the updated solver plug-in ({name} {ver}). Please restart Maya and try again.",
            "更新されたソルバープラグイン ({name} {ver}) を読み込めませんでした。Maya を再起動してからもう一度お試しください。",
            "无法加载更新后的解算器插件 ({name} {ver})。请重启 Maya 后重试。",
            name=PLUGIN_FILENAME, ver=REQUIRED_PLUGIN_VERSION,
        ))

    names = [[(cmds.ls(n, long=True) or [n])[0] for n in chain if cmds.objExists(n)] for chain in chains]
    names = [chain for chain in names if chain]
    if not names:
        return 0

    grp = cmds.group(empty=True, name=PREVIEW_GROUP_NAME)
    cmds.setAttr(f"{grp}.visibility", 0)

    manifest: Dict = {
        "nodes": flatten_chains(names),
        "solvers": [],
        "created_nodes": [],
        "saved_connections": [],   # [{"src": ..., "dst": ...}]
        "saved_values": [],        # [{"plug": ..., "val": ...}]
        "hidden": [],              # earlier overlap of these channels, see earlier_bakes.hide()
    }

    plan = settings_plan(names, settings, start_frame, end_frame)
    driven = {entry.node for entry in plan if entry.status == DRIVEN}
    active_count = 0
    try:
        # Never overlap on top of an earlier bake of the same channels (restored cleanly on stop).
        # Every other channel of that bake keeps playing.
        manifest["hidden"] = earlier_bakes.hide(replaced_plugs(plan, settings))

        # Measure bone lengths, aim axes and offsets at the start frame, so the result never
        # depends on which frame the preview (or the bake) happened to be started from.
        now = cmds.currentTime(query=True)
        cmds.currentTime(float(start_frame), edit=True)
        try:
            chain_infos = [
                inspect_chain_nodes(chain, aim_axis_override=settings.aim_axis_override) for chain in names
            ]
        finally:
            cmds.currentTime(now, edit=True)

        colliders = _collider_sources(collider_nodes)
        for infos in chain_infos:
            active_count += _build_chain_preview(grp, manifest, infos, settings, colliders, driven)

        _write_manifest(manifest)
        update_live_parameters(settings, start_frame, end_frame)
        # Evaluate once, so every solver starts from the pose at the current frame
        _read_plugs(_solver_plugs(manifest))
    except Exception:
        _write_manifest(manifest)
        stop_live_preview()
        raise

    if not active_count:
        stop_live_preview()  # nothing to show: do not leave an empty preview running
    return active_count


def _collider_sources(collider_nodes: Sequence[str]) -> List[Dict]:
    """Resolve registered collider nodes into the plugs / values each solver reads live."""
    import maya.cmds as cmds

    out: List[Dict] = []
    for node in collider_nodes:
        if not cmds.objExists(node):
            continue
        if cmds.attributeQuery("apexColliderType", node=node, exists=True):
            ctype = cmds.getAttr(f"{node}.apexColliderType")
            src = {"shape": _COLLIDER_SHAPE_INDEX.get(ctype, 0), "colMatrix": f"{node}.worldMatrix[0]"}
            src["colRadius"] = f"{node}.apexColliderRadius"
            if ctype == ColliderType.CAPSULE.value:
                src["colHeight"] = f"{node}.apexColliderHeight"
            out.append(src)
            continue
        shapes = [node] if cmds.nodeType(node) == "mesh" else (
            cmds.listRelatives(node, shapes=True, noIntermediate=True, type="mesh", fullPath=True) or []
        )
        if shapes:
            out.append(
                {
                    "shape": _COLLIDER_SHAPE_INDEX[ColliderType.MESH.value],
                    "colMatrix": f"{shapes[0]}.worldMatrix[0]",
                    "colMesh": f"{shapes[0]}.outMesh",
                }
            )
    return out


# ---------------------------------------------------------------------------
# Recording (used by the bake)
# ---------------------------------------------------------------------------

@contextmanager
def _undo_paused() -> Iterator[None]:
    """Keep temporary preview work, which is fully restored afterwards, out of the undo queue."""
    import maya.cmds as cmds

    was_on = bool(cmds.undoInfo(query=True, state=True))
    if was_on:
        cmds.undoInfo(stateWithoutFlush=False)
    try:
        yield
    finally:
        if was_on:
            cmds.undoInfo(stateWithoutFlush=True)


@contextmanager
def _refresh_suspended() -> Iterator[None]:
    import maya.cmds as cmds

    cmds.refresh(suspend=True)
    try:
        yield
    finally:
        cmds.refresh(suspend=False)


def _frame_range(start_frame: float, end_frame: float) -> np.ndarray:
    if end_frame < start_frame:
        start_frame, end_frame = end_frame, start_frame
    return float(start_frame) + np.arange(int(round(end_frame - start_frame)) + 1, dtype=np.float64)


def _driven_plugs(manifest: Dict, settings: OverlapSettings) -> List[Tuple[str, str, str]]:
    """`[(controller, attr, proxy)]` for every channel the bake has to write."""
    return [
        (e["target_ctrl"], attr, e["proxy"])
        for e in manifest["solvers"]
        for attr in e["channels"]
        if attr not in SCL_ATTRS or settings.stretch > 1e-5
    ]


def _read_plugs(plugs: Sequence[str]) -> List[float]:
    import maya.cmds as cmds

    return [float(cmds.getAttr(plug)) for plug in plugs]


def _play_pass(
    plugs: Sequence[Tuple[str, str, str]],
    frames: np.ndarray,
    progress_cb: Optional[Callable[[float], None]] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """Play `frames` in order and read `(preview values, original values)`, each `(frames, channels)`."""
    import maya.cmds as cmds

    live = [f"{node}.{attr}" for node, attr, _ in plugs]
    orig = [f"{proxy}.{attr}" for _, attr, proxy in plugs]
    values = np.zeros((len(frames), len(plugs)), dtype=np.float64)
    source = np.zeros_like(values)
    for i, frame in enumerate(frames):
        cmds.currentTime(float(frame), edit=True)
        values[i] = _read_plugs(live)
        source[i] = _read_plugs(orig)
        if progress_cb:
            progress_cb((i + 1) / float(len(frames)))
    return values, source


def _play_settled(
    plugs: Sequence[Tuple[str, str, str]],
    frames: np.ndarray,
    settings: OverlapSettings,
    progress_cb: Optional[Callable[[float], None]] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """Loop mode: replay the cycle until the motion repeats itself, then return the last pass."""
    wanted = max(1, int(settings.loop_preroll_passes)) + 1
    limit = max(wanted, LOOP_MAX_PASSES)
    values, source = _play_pass(plugs, frames)
    for n in range(2, limit + 1):
        previous = values
        values, source = _play_pass(plugs, frames)
        if progress_cb:
            progress_cb(min(0.95, n / float(wanted + 2)))
        if n >= wanted and float(np.max(np.abs(values - previous), initial=0.0)) < LOOP_SETTLE_TOLERANCE:
            break
    return values, source


def record_live_preview(
    chains: Sequence[Sequence[str]],
    settings: OverlapSettings,
    start_frame: float,
    end_frame: float,
    collider_nodes: Sequence[str] = (),
    progress_cb: Optional[Callable[[float], None]] = None,
) -> ChainRecording:
    """Play the Live Preview over `[start_frame, end_frame]` and return every driven channel.

    The scene is left exactly as it was found (connections, values, layers, time, selection).
    """
    import maya.cmds as cmds

    frames = _frame_range(start_frame, end_frame)
    if is_live_preview_active():
        stop_live_preview()
    rec = ChainRecording(frames=frames, plan=settings_plan(chains, settings, frames[0], frames[-1]))
    rec.replaces = replaced_plugs(rec.plan, settings)

    saved_time = cmds.currentTime(query=True)
    saved_sel = cmds.ls(selection=True, long=True) or []
    with _undo_paused(), _refresh_suspended():
        try:
            if not _build_preview_network(chains, settings, frames[0], frames[-1], collider_nodes):
                return rec
            manifest = _read_manifest()
            rec.rotate_orders = {e["target_ctrl"]: e["rotate_order"] for e in manifest["solvers"]}
            plugs = _driven_plugs(manifest, settings)
            if settings.loop_enabled and len(frames) > 2:
                values, source = _play_settled(plugs, frames, settings, progress_cb)
            else:
                _play_lead_in(manifest, settings, frames[0])
                values, source = _play_pass(plugs, frames, progress_cb)
        finally:
            stop_live_preview()
            cmds.currentTime(saved_time, edit=True)
            if saved_sel:
                cmds.select(saved_sel, replace=True)
            else:
                cmds.select(clear=True)

    rec.channels = [
        RecordedChannel(node, attr, values[:, i], source[:, i]) for i, (node, attr, _) in enumerate(plugs)
    ]
    return rec


def _build_chain_preview(
    grp: str,
    manifest: Dict,
    infos: Sequence,
    settings: OverlapSettings,
    colliders: Sequence[Dict],
    driven: Set[str],
) -> int:
    """Create proxy + solver nodes for one chain, recording everything into `manifest`.

    Controllers that are not in `driven` keep their own animation. The next one follows them as they really move.
    """
    import maya.cmds as cmds

    ramp = FalloffRamp(settings.normalized_ramp_points())
    ramp_vals = ramp.sample_chain(len(infos))

    prev: Optional[Tuple[str, str]] = None  # (controller, solver) of the driven controller above
    active_count = 0
    solver_of = {entry["target_ctrl"]: entry["node"] for entry in manifest["solvers"]}
    z_up = cmds.upAxis(query=True, axis=True) == "z"
    lengths = [float(info.segment_length) for info in infos]
    # Tiny end bones must not whip, but a small character has to move like a large one
    shortest = min(1.0, 0.25 * sum(lengths) / len(lengths)) if lengths else 1.0

    for idx, info in enumerate(infos):
        node = info.name
        if node in solver_of:
            prev = (node, solver_of[node])  # already driven as part of another chain
            continue
        if node not in driven:
            continue

        short = node.rsplit("|", 1)[-1].replace(":", "_")
        is_joint = cmds.nodeType(node) == "joint"
        # 1. Create hidden local target proxy replicating the control's original animation
        #    (for joints, use a joint proxy with identical `jointOrient` so local matrix matches 1:1!)
        if is_joint:
            target_proxy = cmds.createNode("joint", name=f"apexPrevTgt_{short}")
            cur_par = cmds.listRelatives(target_proxy, parent=True, fullPath=False) or []
            if not cur_par or cur_par[0] != grp.rsplit("|", 1)[-1]:
                target_proxy = cmds.parent(target_proxy, grp)[0]
            try:
                jo = cmds.getAttr(f"{node}.jointOrient")[0]
                cmds.setAttr(f"{target_proxy}.jointOrient", jo[0], jo[1], jo[2], type="double3")
                cmds.setAttr(f"{target_proxy}.drawStyle", 2)
            except Exception:
                pass
        else:
            target_proxy = cmds.group(empty=True, name=f"apexPrevTgt_{short}")
            target_proxy = cmds.parent(target_proxy, grp)[0]
        target_proxy = (cmds.ls(target_proxy, long=True) or [target_proxy])[0]
        manifest["created_nodes"].append(target_proxy)

        ro_idx = ROTATE_ORDER_TO_INDEX.get(info.rotate_order, 0)
        cmds.setAttr(f"{target_proxy}.rotateOrder", ro_idx)

        # Copy static values and redirect any incoming animCurve plugs to target_proxy
        for ch_name in POS_ATTRS + ROT_ATTRS + SCL_ATTRS:
            cmds.setAttr(f"{target_proxy}.{ch_name}", cmds.getAttr(f"{node}.{ch_name}"))

        # Wire incoming anim curves onto target_proxy for solver-driven attrs, AND mirror
        # non-driven attrs directly from `node` so animated tx/ty/tz (or rx/ry/rz) STILL drive targetMatrix!
        # (scale is always driven, so the Stretch slider works live; at 0 it passes the original through)
        wanted: Tuple[str, ...] = SCL_ATTRS
        if settings.overlap_translation:
            wanted = POS_ATTRS + wanted
        if settings.overlap_rotation:
            wanted = ROT_ATTRS + wanted
        drive_attrs = [a for a in wanted if getattr(info.channels, a)]
        if not all(a in drive_attrs for a in SCL_ATTRS):
            drive_attrs = [a for a in drive_attrs if a not in SCL_ATTRS]  # no stretch on a locked axis

        drive_set = set(drive_attrs)
        for attr in drive_attrs:
            dst_plug = f"{node}.{attr}"
            in_conns = cmds.listConnections(dst_plug, source=True, destination=False, plugs=True) or []
            if in_conns:
                manifest["saved_connections"].append({"src": in_conns[0], "dst": dst_plug})
                cmds.connectAttr(in_conns[0], f"{target_proxy}.{attr}", force=True)
                cmds.disconnectAttr(in_conns[0], dst_plug)
            else:
                manifest["saved_values"].append({"plug": dst_plug, "val": float(cmds.getAttr(dst_plug))})

        # For any channel NOT driven by the solver (e.g. animated root tx/ty/tz when overlap_translation=False),
        # connect `node.<attr> -> target_proxy.<attr>` directly (cycle-free!) so Live Preview sees live motion!
        for attr in ROT_ATTRS + POS_ATTRS + SCL_ATTRS:
            if attr not in drive_set:
                try:
                    cmds.connectAttr(f"{node}.{attr}", f"{target_proxy}.{attr}", force=True)
                except Exception:
                    pass

        # In Maya 2025, `node.parentMatrix[0]` & `node.parentInverseMatrix[0]` ALREADY include `offsetParentMatrix`!
        parent_inv_plug = f"{node}.parentInverseMatrix[0]"

        # Compose target world matrix: target_proxy.matrix * the parent as the overlap above leaves it.
        # Everything between two solvers (offset groups, controllers left out of the chain) is read live.
        mult_mat = cmds.createNode("multMatrix", name=f"apexPrevMult_{short}")
        manifest["created_nodes"].append(mult_mat)
        cmds.connectAttr(f"{target_proxy}.matrix", f"{mult_mat}.matrixIn[0]", force=True)
        cmds.connectAttr(f"{node}.parentMatrix[0]", f"{mult_mat}.matrixIn[1]", force=True)
        clean_parent_plug = f"{node}.parentMatrix[0]"
        above = prev if prev and _is_descendant_of(node, prev[0]) else None
        if above:
            # Swap the real controller above for its solver result, which has no squash & stretch in it
            clean = cmds.createNode("multMatrix", name=f"apexPrevParent_{short}")
            manifest["created_nodes"].append(clean)
            cmds.connectAttr(f"{node}.parentMatrix[0]", f"{clean}.matrixIn[0]", force=True)
            for mtx, first in ((mult_mat, 2), (clean, 1)):
                cmds.connectAttr(f"{above[0]}.worldInverseMatrix[0]", f"{mtx}.matrixIn[{first}]", force=True)
                cmds.connectAttr(f"{above[1]}.outWorldMatrix", f"{mtx}.matrixIn[{first + 1}]", force=True)
            clean_parent_plug = f"{clean}.matrixSum"

        # 2. Create native Maya 2025 MPxNode (`kallosOverlapSolver`)
        solver = cmds.createNode(SOLVER_NODE_TYPE, name=f"apexPrevSolver_{short}")
        manifest["created_nodes"].append(solver)
        manifest["solvers"].append(
            {
                "node": solver,
                "chain_index": idx,
                "chain_len": len(infos),
                "ramp": float(ramp_vals[idx]),
                "target_ctrl": node,
                "proxy": target_proxy,
                "channels": drive_attrs,
                "rotate_order": info.rotate_order,
                "segment_length": float(info.segment_length),
                "scale_norm": max(shortest, float(info.segment_length)),
            }
        )

        try:
            cmds.connectAttr("time1.outTime", f"{solver}.time", force=True)
        except Exception as exc:
            raise RuntimeError(msg(
                "플러그인 강제 언로드로 인해 Maya가 솔버 노드(kallosOverlapSolver)를 잠갔습니다. Maya를 한 번 재시작해 주세요.",
                "The plug-in was force-unloaded, so Maya locked the solver node (kallosOverlapSolver). Please restart Maya once.",
                "プラグインが強制アンロードされたため、Maya がソルバーノード (kallosOverlapSolver) をロックしました。Maya を一度再起動してください。",
                "插件被强制卸载，Maya 锁定了解算器节点 (kallosOverlapSolver)。请重启一次 Maya。",
            )) from exc
        cmds.connectAttr(f"{mult_mat}.matrixSum", f"{solver}.targetMatrix", force=True)
        cmds.connectAttr(parent_inv_plug, f"{solver}.parentInverseMatrix", force=True)
        cmds.connectAttr(f"{target_proxy}.matrix", f"{solver}.sourceMatrix", force=True)
        cmds.setAttr(f"{solver}.rotateOrder", ro_idx)
        cmds.connectAttr(clean_parent_plug, f"{solver}.cleanParentMatrix", force=True)
        if above:
            cmds.connectAttr(f"{above[1]}.outAxial", f"{solver}.parentAxial", force=True)
        free = sum(1 << i for i, a in enumerate(ROT_ATTRS + POS_ATTRS) if getattr(info.channels, a))
        cmds.setAttr(f"{solver}.freeMask", free + (64 if "sx" in drive_attrs else 0))
        cmds.setAttr(f"{solver}.zUp", z_up)
        cmds.setAttr(
            f"{solver}.aimAxis",
            float(info.aim_axis[0]),
            float(info.aim_axis[1]),
            float(info.aim_axis[2]),
            type="double3",
        )
        # Provide jointOrientInverse so joint chains output pure `rotate` without double-applying jointOrient!
        if is_joint and cmds.attributeQuery("jointOrientInverse", node=solver, exists=True):
            try:
                from .math_utils import euler_to_quat, pos_quat_to_maya_matrix, quat_conjugate

                jo = cmds.getAttr(f"{node}.jointOrient")[0]
                q_jo = euler_to_quat(jo[0], jo[1], jo[2], rotate_order="xyz", degrees=True)
                jo_inv_m = pos_quat_to_maya_matrix(np.zeros(3), quat_conjugate(q_jo))
                cmds.setAttr(f"{solver}.jointOrientInverse", jo_inv_m, type="matrix")
            except Exception:
                pass

        for c_idx, col in enumerate(colliders):
            cmds.setAttr(f"{solver}.colliders[{c_idx}].colShape", col["shape"])
            for child in ("colMatrix", "colRadius", "colHeight", "colMesh"):
                if child in col:
                    cmds.connectAttr(col[child], f"{solver}.colliders[{c_idx}].{child}", force=True)

        # Connect live outputs onto the unlocked channels of `node`
        for axis in "XYZ":
            cmds.connectAttr(f"{target_proxy}.scale{axis}", f"{solver}.baseScale{axis}", force=True)
        for attr in drive_attrs:
            cmds.connectAttr(f"{solver}.{_SOLVER_OUTPUTS[attr]}", f"{node}.{attr}", force=True)

        prev = (node, solver)
        active_count += 1

    return active_count


def _drive_or_set(dst: str, value, src_plug: Optional[str]) -> None:
    """Connect `src_plug` to `dst`, or (without a source) break that connection and set `value`."""
    import maya.cmds as cmds

    current = cmds.listConnections(dst, source=True, destination=False, plugs=True) or []
    if src_plug:
        if not current or not cmds.isConnected(src_plug, dst):
            cmds.connectAttr(src_plug, dst, force=True)
        return
    for src in current:
        cmds.disconnectAttr(src, dst)
    if value is not None:
        cmds.setAttr(dst, value)


def update_live_parameters(
    settings: OverlapSettings,
    start_frame: Optional[float] = None,
    end_frame: Optional[float] = None,
) -> None:
    """Push UI slider updates into every active `kallosOverlapSolver` DG node in real time."""
    import maya.cmds as cmds

    if not is_live_preview_active():
        return
    manifest = _read_manifest()
    solvers = manifest.get("solvers", [])
    if not solvers:
        return

    ramp = FalloffRamp(settings.normalized_ramp_points())
    mode_enum = _SOLVER_MODE_INDEX.get(settings.solver_mode, 1)

    # A linked 3D viewport Wind Arrow is connected live, so moving / keyed arrows work as well
    wdir = list(settings.wind_direction) if len(settings.wind_direction) >= 3 else [1.0, 0.0, 0.0]
    wstr = float(settings.wind_strength)
    wfreq = float(settings.wind_frequency)
    wturb = float(settings.wind_turbulence)
    rig = settings.wind_rig_node if settings.wind_rig_node and cmds.objExists(settings.wind_rig_node) else ""
    rig_plugs = {
        attr: f"{rig}.{attr}" if rig and cmds.attributeQuery(attr, node=rig, exists=True) else None
        for attr in ("windStrength", "windFrequency", "windTurbulence")
    }

    for idx, entry in enumerate(solvers):
        solver = entry.get("node", "")
        if not solver or not cmds.objExists(solver):
            continue
        c_idx = int(entry.get("chain_index", idx))
        c_len = max(1, int(entry.get("chain_len", len(solvers))))
        u = 1.0 if c_len <= 1 else float(c_idx) / float(c_len - 1)
        r = ramp.evaluate(u)
        cmds.setAttr(f"{solver}.solverMode", mode_enum)
        cmds.setAttr(f"{solver}.enableRotation", bool(settings.overlap_rotation))
        cmds.setAttr(f"{solver}.enableTranslation", bool(settings.overlap_translation))
        cmds.setAttr(f"{solver}.amplitude", max(0.0, float(settings.amplitude) * r))
        cmds.setAttr(f"{solver}.softness", max(0.0, min(0.97, float(settings.softness))))
        cmds.setAttr(f"{solver}.stiffness", max(1.0, float(settings.stiffness) * (1.25 - 0.55 * r)))
        cmds.setAttr(f"{solver}.damping", max(0.1, float(settings.damping)))
        cmds.setAttr(f"{solver}.inertia", max(0.0, min(1.0, float(settings.inertia))))
        cmds.setAttr(f"{solver}.twistScale", max(0.0, float(settings.twist_scale)))
        cmds.setAttr(f"{solver}.coneLimit", max(1.0, min(180.0, float(settings.cone_limit_deg))))
        cmds.setAttr(f"{solver}.teleportGuard", max(0.0, float(settings.teleport_guard)))
        cmds.setAttr(f"{solver}.gravity", float(settings.gravity) * r)
        cmds.setAttr(f"{solver}.windWeight", max(0.0, r))
        _drive_or_set(f"{solver}.windStrength", wstr, rig_plugs["windStrength"])
        _drive_or_set(f"{solver}.windFrequency", max(0.05, wfreq), rig_plugs["windFrequency"])
        _drive_or_set(f"{solver}.windTurbulence", max(0.0, wturb), rig_plugs["windTurbulence"])
        _drive_or_set(f"{solver}.windMatrix", None, f"{rig}.worldMatrix[0]" if rig else None)
        cmds.setAttr(f"{solver}.windFromRig", bool(rig))
        cmds.setAttr(f"{solver}.windDirection", float(wdir[0]), float(wdir[1]), float(wdir[2]), type="double3")
        cmds.setAttr(f"{solver}.floorEnabled", bool(settings.floor_enabled))
        cmds.setAttr(f"{solver}.floorHeight", float(settings.floor_height))
        cmds.setAttr(f"{solver}.colliderRadius", max(0.0, float(settings.collider_radius)))
        cmds.setAttr(f"{solver}.colliderFriction", max(0.0, min(1.0, float(settings.collider_friction))))
        cmds.setAttr(f"{solver}.stretch", max(0.0, min(1.0, float(settings.stretch))))
        cmds.setAttr(f"{solver}.loopEnabled", bool(settings.loop_enabled))
        if start_frame is not None:
            cmds.setAttr(f"{solver}.startFrame", float(start_frame))
        if end_frame is not None:
            cmds.setAttr(f"{solver}.endFrame", float(end_frame))
        seg_l = float(entry.get("segment_length", 5.0))
        cmds.setAttr(f"{solver}.segmentLength", seg_l if settings.adaptive_scale else 10.0)
        cmds.setAttr(
            f"{solver}.scaleNorm", float(entry.get("scale_norm", seg_l)) if settings.adaptive_scale else 10.0
        )
        if cmds.attributeQuery("substeps", node=solver, exists=True):
            cmds.setAttr(f"{solver}.substeps", max(2, min(16, int(settings.substeps))))
        if cmds.attributeQuery("axisScale", node=solver, exists=True):
            asc = settings.axis_scale if len(settings.axis_scale) >= 3 else [1.0, 1.0, 1.0]
            cmds.setAttr(
                f"{solver}.axisScale",
                float(asc[0]),
                float(asc[1]),
                float(asc[2]),
                type="double3",
            )


def stop_live_preview() -> bool:
    """Safely tear down live preview and restore 100% of original connections & transform values."""
    import maya.cmds as cmds

    if not is_live_preview_active():
        return False

    manifest = _read_manifest()

    # 1. Disconnect solver outputs from rig controls
    for entry in manifest.get("solvers", []):
        solver = entry.get("node", "")
        ctrl = entry.get("target_ctrl", "")
        if solver and ctrl and cmds.objExists(solver) and cmds.objExists(ctrl):
            for dst_a, out_a in _SOLVER_OUTPUTS.items():
                src = f"{solver}.{out_a}"
                dst = f"{ctrl}.{dst_a}"
                try:
                    if cmds.objExists(src) and cmds.objExists(dst) and cmds.isConnected(src, dst):
                        cmds.disconnectAttr(src, dst)
                except Exception:
                    pass

    # 2. Restore original incoming animation connections verbatim
    for conn in manifest.get("saved_connections", []):
        src = conn.get("src", "")
        dst = conn.get("dst", "")
        src_node = src.split(".", 1)[0]
        dst_node = dst.split(".", 1)[0]
        if src and dst and cmds.objExists(src_node) and cmds.objExists(dst_node):
            try:
                cmds.connectAttr(src, dst, force=True)
            except Exception:
                pass

    # 3. Restore static unkeyed values for plugs that had no incoming connection
    connected_dsts = {c.get("dst", "") for c in manifest.get("saved_connections", [])}
    for item in manifest.get("saved_values", []):
        plug = item.get("plug", "")
        if plug and plug not in connected_dsts and cmds.objExists(plug):
            try:
                if not cmds.getAttr(plug, lock=True):
                    cmds.setAttr(plug, float(item["val"]))
            except Exception:
                pass

    # 4. Delete all temporary DG nodes and preview group
    for node in reversed(manifest.get("created_nodes", [])):
        if cmds.objExists(node):
            try:
                cmds.delete(node)
            except Exception:
                pass

    if cmds.objExists(PREVIEW_GROUP_NAME):
        try:
            cmds.delete(PREVIEW_GROUP_NAME)
        except Exception:
            pass

    # 5. Let the overlap baked earlier be heard again
    earlier_bakes.show(manifest.get("hidden", []))

    # 6. Give the animator's playback speed back
    if manifest.get("playback"):
        speed, max_speed = manifest["playback"]
        cmds.playbackOptions(edit=True, playbackSpeed=speed)
        cmds.playbackOptions(edit=True, maxPlaybackSpeed=max_speed)

    return True
