"""Maya 2025 hierarchy auto-detector, axis/scale analyzer, and animation sampler.

Handles:
- Standard joint chains
- FK NURBS control rigs with intermediate offset/zero/SDK groups (Advanced Skeleton, mGear, etc.)
- Constraint-linked hierarchies (parentConstraint / orientConstraint)
- Maya `jointOrient` and arbitrary `rotateOrder`
- Locked / driven channel detection
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set, Tuple

from ._np_compat import np

from ..constants import ROTATE_ORDERS
from .math_utils import (
    EPS,
    euler_to_quat,
    maya_matrix_to_pos_quat,
    quat_conjugate,
    quat_identity,
    quat_multiply,
    quat_normalize,
    quat_rotate_vec,
    safe_normalize,
)
from .solvers import ChainAnimationData, ChainNodeInfo, NodeChannelMask

_MAYA_TIME_UNIT_FPS: Dict[str, float] = {
    "game": 15.0,
    "film": 24.0,
    "pal": 25.0,
    "ntsc": 30.0,
    "show": 48.0,
    "palf": 50.0,
    "ntscf": 60.0,
    "millisec": 1000.0,
    "sec": 1.0,
    "min": 1.0 / 60.0,
    "hour": 1.0 / 3600.0,
}


def get_maya_fps() -> float:
    """Query Maya's current scene frame rate accurately across all Maya 2025 time units."""
    import maya.cmds as cmds

    unit = cmds.currentUnit(query=True, time=True)
    if unit in _MAYA_TIME_UNIT_FPS:
        return _MAYA_TIME_UNIT_FPS[unit]
    match = re.match(r"^(\d+(?:\.\d+)?)fps$", str(unit).lower())
    if match:
        return float(match.group(1))
    return 24.0


def get_timeline_range() -> Tuple[float, float]:
    """Return Maya's current playback slider `(minTime, maxTime)`."""
    import maya.cmds as cmds

    start = float(cmds.playbackOptions(query=True, minTime=True))
    end = float(cmds.playbackOptions(query=True, maxTime=True))
    return start, end


def _node_archetype(node: str) -> str:
    """Classify a Maya transform as 'joint', 'curve_ctrl', 'locator', 'mesh', or 'group'."""
    import maya.cmds as cmds

    nt = cmds.nodeType(node)
    if nt == "joint":
        return "joint"
    if nt != "transform":
        return "other"

    shapes = cmds.listRelatives(node, shapes=True, noIntermediate=True, fullPath=True) or []
    has_active_mesh = False
    for sh in shapes:
        st = cmds.nodeType(sh)
        # Skip Reference (2) or Template (1) display-override shapes (non-selectable proxy geo!)
        try:
            if cmds.getAttr(f"{sh}.overrideEnabled") and int(cmds.getAttr(f"{sh}.overrideDisplayType")) != 0:
                continue
        except Exception:
            pass
        if st in ("nurbsCurve", "bezierCurve"):
            return "curve_ctrl"
        if st == "locator":
            return "locator"
        if st in ("mesh", "nurbsSurface"):
            has_active_mesh = True

    if has_active_mesh:
        return "mesh"
    return "group"


def _is_animatable_control(node: str, preferred_archetype: Optional[str] = None) -> bool:
    """Distinguish real animator controls/joints from offset groups and visual proxy meshes."""
    import maya.cmds as cmds

    arch = _node_archetype(node)
    if arch == "other":
        return False

    short = node.rsplit("|", 1)[-1].lower()
    if any(short.endswith(suf) for suf in ("_geo", "_mesh", "_proxy", "_ref", "_viz", "_model")):
        if preferred_archetype != "mesh":
            return False

    # If we started from a curve control or joint, NEVER hijack traversal onto a polygon mesh!
    # Bones, guides and helper groups below the last control are not part of the strand either.
    if preferred_archetype == "curve_ctrl":
        return arch == "curve_ctrl"
    elif preferred_archetype == "locator":
        return arch in ("curve_ctrl", "locator")
    elif preferred_archetype == "joint":
        return arch == "joint"
    elif preferred_archetype == "mesh":
        if arch == "mesh":
            return True

    if arch in ("joint", "curve_ctrl", "locator"):
        return True

    # Empty transform: only treat as control if rotate channels are keyable/unlocked and not an offset group
    if arch == "group":
        if any(tag in short for tag in ("offset", "zero", "grp", "group", "sdk", "driven", "null", "extra", "pad", "con", "spc")):
            return False
        for ch in ("rx", "ry", "rz"):
            if cmds.getAttr(f"{node}.{ch}", keyable=True) and not cmds.getAttr(f"{node}.{ch}", lock=True):
                return True
    return False


MAX_BRANCH_CHAINS = 64
_CHAIN_SUFFIX_RE = re.compile(r"[\d_]+(?:ctrl|jnt|ctl|fk|ik)?$")


def _chain_name_prefix(node: str) -> str:
    """Strip numbering/suffix from a node's short name (e.g. demoTail_01_CTRL -> demotail)."""
    return _CHAIN_SUFFIX_RE.sub("", node.rsplit("|", 1)[-1].lower())


def _find_chain_children(
    node: str,
    visited: set,
    preferred_archetype: Optional[str] = None,
) -> List[str]:
    """Return EVERY logical control/joint directly downstream of `node`.

    Traverses through intermediate offset/zero/SDK groups (Advanced Skeleton / mGear style),
    strictly skips visual proxy/reference meshes when walking FK curve or joint chains,
    and falls back to the first constraint-driven target if no direct child exists.
    """
    import maya.cmds as cmds

    # BFS downward through offset groups to find immediate animatable control children
    queue = cmds.listRelatives(node, children=True, type="transform", fullPath=True) or []
    candidates: List[str] = []
    seen_local = set()

    while queue:
        cur = queue.pop(0)
        if cur in seen_local or cur in visited:
            continue
        seen_local.add(cur)
        nt = cmds.nodeType(cur)
        if nt.endswith("Constraint"):
            continue
        if _is_animatable_control(cur, preferred_archetype=preferred_archetype):
            candidates.append(cur)
        else:
            # Only descend through grouping transforms (don't descend into mesh geo hierarchies)
            cur_arch = _node_archetype(cur)
            if cur_arch != "mesh" or preferred_archetype == "mesh":
                sub = cmds.listRelatives(cur, children=True, type="transform", fullPath=True) or []
                queue.extend(sub)

    if candidates:
        # Prefer same archetype as root (never mix joints with curve controls)
        if len(candidates) > 1 and preferred_archetype:
            same_arch = [c for c in candidates if _node_archetype(c) == preferred_archetype]
            if same_arch:
                candidates = same_arch
        return candidates

    # Fallback: check outgoing constraint connections (for detached constraint-chained rigs)
    for con in dict.fromkeys(cmds.listConnections(node, source=False, destination=True, type="constraint") or []):
        # A pointConstraint drives translation only, an aim / orientConstraint rotation only
        for out in ("constraintRotateX", "constraintTranslateX"):
            if not cmds.attributeQuery(out, node=con, exists=True):
                continue
            for tgt in cmds.listConnections(f"{con}.{out}", source=False, destination=True) or []:
                long_tgt = (cmds.ls(tgt, long=True) or [tgt])[0]
                if (
                    long_tgt != node and long_tgt not in visited
                    and _is_animatable_control(long_tgt, preferred_archetype)
                ):
                    return [long_tgt]

    return []


def _pick_single_continuation(node: str, candidates: Sequence[str]) -> str:
    """Legacy single-path rule: matching naming prefix first (demoTail_01 -> demoTail_02), else first child."""
    base_prefix = _chain_name_prefix(node)
    for c in candidates:
        c_short = c.rsplit("|", 1)[-1].lower()
        if base_prefix and c_short.startswith(base_prefix):
            return c
    return candidates[0]


def _find_next_chain_child(
    node: str,
    visited: set,
    preferred_archetype: Optional[str] = None,
) -> Optional[str]:
    """Find the single logical next control/joint downstream of `node` (single-path walk)."""
    candidates = _find_chain_children(node, visited, preferred_archetype)
    if not candidates:
        return None
    if len(candidates) == 1:
        return candidates[0]
    return _pick_single_continuation(node, candidates)


def _select_branch_children(
    node: str,
    candidates: Sequence[str],
    visited: set,
    preferred_archetype: Optional[str],
) -> List[str]:
    """Decide which children of a fork are real strands (skirt panels) vs. helpers.

    - If only SOME children share the parent's naming prefix, those are the continuation(s)
      and the differently-named ones are treated as helpers (legacy behaviour).
    - Leaf helpers (children with nothing below them) are dropped when a sibling continues further.
    """
    picked = list(candidates)
    if len(picked) <= 1:
        return picked

    base_prefix = _chain_name_prefix(node)
    if base_prefix:
        matching = [c for c in picked if c.rsplit("|", 1)[-1].lower().startswith(base_prefix)]
        if matching and len(matching) < len(picked):
            picked = matching
    if len(picked) <= 1:
        return picked

    probe_visited = set(visited) | set(picked)
    deep = [c for c in picked if _find_chain_children(c, probe_visited, preferred_archetype) or _bone_beyond(c)]
    if deep and len(deep) < len(picked):
        picked = deep
    return picked


def _walk_single_chain(root: str, visited: set, preferred_archetype: Optional[str]) -> List[str]:
    chain = [root]
    visited.add(root)
    cur = root
    for _ in range(128):
        nxt = _find_next_chain_child(cur, visited, preferred_archetype=preferred_archetype)
        if not nxt:
            break
        chain.append(nxt)
        visited.add(nxt)
        cur = nxt
    return chain


def _walk_branch_chains(root: str, visited: set, preferred_archetype: Optional[str]) -> List[List[str]]:
    """Walk down from `root`, splitting into one chain per strand wherever the hierarchy forks.

    Every branch chain starts with its fork node (e.g. `[skirt_root, skirtA_01, skirtA_02, ...]`),
    so the fork acts as that strand's fixed anchor. A trunk above a fork is kept as its own chain.
    """
    visited.add(root)
    chains: List[List[str]] = []
    pending: List[List[str]] = [[root]]

    while pending:
        chain = pending.pop(0)
        cur = chain[-1]
        forked = False
        for _ in range(128):
            kids = _find_chain_children(cur, visited, preferred_archetype)
            if not kids:
                break
            nexts = _select_branch_children(cur, kids, visited, preferred_archetype)
            if len(nexts) == 1:
                chain.append(nexts[0])
                visited.add(nexts[0])
                cur = nexts[0]
                continue
            room = max(1, MAX_BRANCH_CHAINS - len(chains) - len(pending))
            nexts = nexts[:room]
            for k in nexts:
                visited.add(k)
            pending.extend([cur, k] for k in nexts)
            forked = True
            break
        # A lone fork node is fully represented by its branches; otherwise keep the chain.
        if len(chain) >= 2 or not forked:
            chains.append(chain)
    return chains


def _preferred_archetype_for(root: str) -> Optional[str]:
    """What the strand below `root` is made of. A group with controls below it stands for those controls."""
    pref_arch = _node_archetype(root)
    if pref_arch != "group":
        return pref_arch
    return "curve_ctrl" if _find_chain_children(root, set(), "curve_ctrl") else None


def _group_selection_by_ancestry(sel: Sequence[str]) -> List[List[str]]:
    """Split an ordered selection into DAG chains (each node joins the chain ending in its ancestor)."""
    groups: List[List[str]] = []
    for n in sel:
        target: Optional[List[str]] = None
        for g in groups:
            if _is_descendant_of(n, g[-1]):
                if target is None or g[-1].count("|") > target[-1].count("|"):
                    target = g
        if target is not None:
            target.append(n)
            continue
        # Branching off the middle of an existing chain -> new chain anchored at that ancestor
        anchor: Optional[str] = None
        for g in groups:
            for m in g[:-1]:
                if _is_descendant_of(n, m) and (anchor is None or m.count("|") > anchor.count("|")):
                    anchor = m
        groups.append([anchor, n] if anchor else [n])
    return groups


def _unique_selection(nodes: Optional[Sequence[str]] = None) -> List[str]:
    """`nodes` (default: what is selected in Maya) as unique long transform names, in order."""
    import maya.cmds as cmds

    if nodes is None:
        found = cmds.ls(selection=True, type="transform", long=True) or []
    else:
        found = cmds.ls([n for n in nodes if cmds.objExists(n)] or ["*__none__*"], type="transform", long=True) or []
    return list(dict.fromkeys(found))


def detect_chain_from_selection(auto_expand: bool = True) -> List[str]:
    """Resolve an ordered list of chain nodes from the user's current Maya selection.

    - If 1 node is selected and `auto_expand=True`, traverses down the hierarchy (including
      through Advanced Skeleton / mGear offset groups and constraints), ignoring reference/proxy meshes.
      At a fork only ONE strand is followed; use `detect_chains_from_selection` for every strand.
    - If multiple nodes are selected, preserves the user's exact selection order.
    """
    sel = _unique_selection()
    if not sel:
        return []
    if len(sel) > 1 or not auto_expand:
        return sel
    root = sel[0]
    return _walk_single_chain(root, set(), _preferred_archetype_for(root))


def detect_chains_from_selection(
    auto_expand: bool = True,
    detect_branches: bool = True,
    nodes: Optional[Sequence[str]] = None,
) -> List[List[str]]:
    """Resolve one or more chains (e.g. every skirt strand) from the Maya selection, or from `nodes`.

    - 1 node + auto_expand: walks down; with `detect_branches` every fork becomes separate strands.
    - Several nodes in one DAG line (A_01, A_02, A_03): that exact chain (legacy behaviour).
    - Several unrelated nodes (skirtA_01, skirtB_01, ...): each one starts its own strand and is
      auto-expanded down. If none of them can expand (detached / constraint-linked rigs), the
      selection order is used as one chain, unless their bones show that they are separate (two ears).
    - Rows selected across strands (A_01, B_01, A_02, B_02): grouped back into one chain per strand.
    """
    sel = _unique_selection(nodes)
    if not sel:
        return []

    ends = _limb_ik_controls() if auto_expand else set()
    if len(sel) == 1:
        root = sel[0]
        if not auto_expand or root in ends:
            return [[root]]
        pref = _preferred_archetype_for(root)
        if detect_branches:
            return _walk_branch_chains(root, set(), pref)
        return [_walk_single_chain(root, set(), pref)]

    groups = _group_selection_by_ancestry(sel)
    if len(groups) == 1:
        return [groups[0]]
    if all(len(g) == 1 for g in groups) and not auto_expand:
        return [sel]
    if not auto_expand:
        return groups

    visited = set(sel)
    chains: List[List[str]] = []
    for g in groups:
        if len(g) >= 2:
            chains.append(g)
            continue
        root = g[0]
        if root in ends:
            chains.append([root])
            continue
        visited.discard(root)
        pref = _preferred_archetype_for(root)
        if detect_branches:
            chains.extend(_walk_branch_chains(root, visited, pref))
        else:
            chains.append(_walk_single_chain(root, visited, pref))

    if all(len(c) == 1 for c in chains) and not ends.intersection(sel) and not _on_separate_bones(sel):
        # Nothing expands on its own -> detached/constraint-linked rig picked in order (legacy).
        return [sel]
    return chains


def flatten_chains(chains: Sequence[Sequence[str]]) -> List[str]:
    """Unique nodes of all chains, in order."""
    seen = set()
    flat: List[str] = []
    for chain in chains:
        for n in chain:
            if n not in seen:
                seen.add(n)
                flat.append(n)
    return flat


def shared_anchor_flags(chains: Sequence[Sequence[str]]) -> List[bool]:
    """For each chain, True if its FIRST node also belongs to another chain.

    Such a node is a fork (skirt root / trunk joint). It must stay a fixed anchor in that chain
    (behaves like `skip_root`), otherwise several solvers would fight over the same controller.
    """
    flags: List[bool] = []
    for k, chain in enumerate(chains):
        if not chain:
            flags.append(False)
            continue
        first = chain[0]
        flags.append(any(first in other for j, other in enumerate(chains) if j != k))
    return flags


def _is_descendant_of(child: str, potential_ancestor: str) -> bool:
    """Return True if `child` is beneath `potential_ancestor` in the Maya DAG."""
    if not child or not potential_ancestor or child == potential_ancestor:
        return False
    prefix = potential_ancestor if potential_ancestor.endswith("|") else potential_ancestor + "|"
    return child.startswith(prefix)


def _channel_block(node: str, attr: str) -> str:
    """Why `node.attr` cannot take keys: "locked", "constrained" or "connected". Empty when it can."""
    import maya.cmds as cmds

    plug = f"{node}.{attr}"
    if not cmds.objExists(plug) or cmds.getAttr(plug, lock=True):
        return "locked"
    sources = cmds.listConnections(plug, source=True, destination=False, skipConversionNodes=True) or []
    parent = {"r": "rotate", "t": "translate", "s": "scale"}.get(attr[0], "") if len(attr) == 2 else ""
    if parent:
        whole = cmds.connectionInfo(f"{node}.{parent}", sourceFromDestination=True)
        if whole:
            sources = sources + [whole.split(".", 1)[0]]
    for src in sources:
        nt = cmds.nodeType(src)
        # Curves over time and animation layers belong to the animator. animCurveU* are driven keys.
        if (
            nt.startswith(("animCurveT", "animBlendNode"))
            or nt in ("mute", "apexOverlapSolver", "kallosOverlapSolver")
        ):
            continue
        if nt == "pairBlend":
            if float(cmds.getAttr(f"{src}.weight")) < 1e-3:
                continue  # the constraint is switched off
            return "constrained"
        return "constrained" if nt.endswith("Constraint") else "connected"
    return ""


def _channel_writable(node: str, attr: str) -> bool:
    """Check whether `node.attr` can safely receive keyframes."""
    return not _channel_block(node, attr)


# ---------------------------------------------------------------------------
# What a bake will really do: decided once, shown in the window, used by preview and bake
# ---------------------------------------------------------------------------

DRIVEN, FIXED, SKIPPED = "driven", "fixed", "skipped"


@dataclass
class PlanEntry:
    """One controller: it gets overlap, is a fixed anchor, or is left alone for `reason`.

    reason: "locked", "constrained", "connected", "limb_ik" (FK control while the limb is in IK),
    "limb_fk" (IK control while it is in FK), "mesh" (a skinned body) or "not_control".
    """

    node: str
    status: str
    reason: str = ""
    partly: str = ""  # driven, but not on every axis: "constrained" or "connected"


def _switch_range(plug: str, start_frame: float, end_frame: float) -> Tuple[float, float]:
    """Lowest and highest value of an animated switch between two frames."""
    import maya.cmds as cmds

    times = [start_frame, end_frame]
    times += cmds.keyframe(plug, query=True, timeChange=True, time=(start_frame, end_frame)) or []
    values = [float(cmds.getAttr(plug, time=t)) for t in times]
    return min(values), max(values)


def _stored_controls(switch: str, attr: str) -> List[str]:
    """The controls whose names an arm or leg switch keeps. The rig may have been regrouped since."""
    import maya.cmds as cmds

    if not cmds.attributeQuery(attr, node=switch, exists=True):
        return []
    here = switch.split("|")

    def shared(node: str) -> int:
        count = 0
        for a, b in zip(node.split("|"), here):
            if a != b:
                break
            count += 1
        return count

    out = []
    for name in (cmds.getAttr(f"{switch}.{attr}") or "").split(","):
        if not name:
            continue
        found = cmds.ls(name, long=True) or cmds.ls(name.rsplit("|", 1)[-1], long=True, recursive=True) or []
        if found:  # two characters: the one closest to this switch
            out.append(max(found, key=shared))
    return out


def _limb_ik_controls() -> Set[str]:
    """Hand and foot IK controls. What hangs below them (heel, ball, toe) are pivots of the foot, not a strand."""
    import maya.cmds as cmds

    switches = cmds.ls("*.rtIkCtrl", objectsOnly=True, long=True, recursive=True) or []
    return {ctrl for switch in switches for ctrl in _stored_controls(switch, "rtIkCtrl")}


def _idle_limb_controls(start_frame: float, end_frame: float) -> Dict[str, str]:
    """Controls that move nothing, because their arm or leg is in the other FK / IK mode all the time."""
    import maya.cmds as cmds

    idle: Dict[str, str] = {}
    for switch in cmds.ls("*.rtFkCtrls", objectsOnly=True, long=True, recursive=True) or []:
        if not cmds.attributeQuery("FK_IK_Blend", node=switch, exists=True):
            continue
        low, high = _switch_range(f"{switch}.FK_IK_Blend", start_frame, end_frame)
        if low > 0.999:
            attrs, why = ("rtFkCtrls",), "limb_ik"
        elif high < 0.001:
            attrs, why = ("rtIkCtrl", "rtPvCtrl"), "limb_fk"
        else:
            continue
        for attr in attrs:
            idle.update((ctrl, why) for ctrl in _stored_controls(switch, attr))
    return idle


def _not_a_control(node: str) -> str:
    """"mesh" for a skinned body, "not_control" for cameras, lights, constraints ..., else empty."""
    import maya.cmds as cmds

    if _node_archetype(node) == "other":
        return "not_control"
    for shape in cmds.listRelatives(node, shapes=True, noIntermediate=True, fullPath=True) or []:
        nt = cmds.nodeType(shape)
        if nt == "camera" or "light" in nt.lower():
            return "not_control"
        if nt == "mesh" and cmds.ls(cmds.listHistory(shape, pruneDagObjects=True) or [], type="skinCluster"):
            return "mesh"
    return ""


def plan_chains(
    chains: Sequence[Sequence[str]],
    skip_root: bool,
    rotation: bool,
    translation: bool,
    start_frame: float,
    end_frame: float,
) -> List[PlanEntry]:
    """Decide for every controller of `chains` whether it gets overlap, and if not, why."""
    wanted = (("rx", "ry", "rz") if rotation else ()) + (("tx", "ty", "tz") if translation else ())
    anchors, movers = set(), []
    for chain, shared in zip(chains, shared_anchor_flags(chains)):
        for idx, node in enumerate(chain):
            if idx == 0 and len(chain) > 1 and (skip_root or shared):
                anchors.add(node)
            else:
                movers.append(node)
    movers_set = set(movers)
    idle = _idle_limb_controls(start_frame, end_frame)

    plan: List[PlanEntry] = []
    for node in flatten_chains(chains):
        if node not in movers_set:
            plan.append(PlanEntry(node, FIXED))
            continue
        why, partly = _not_a_control(node) or idle.get(node, ""), ""
        if not why:
            blocks = [_channel_block(node, a) for a in wanted]
            if blocks and all(blocks):
                why = next((b for b in blocks if b != "locked"), "locked")
            else:  # a locked axis is how the rig was made, nothing to report
                partly = next((b for b in blocks if b and b != "locked"), "")
        plan.append(PlanEntry(node, SKIPPED if why else DRIVEN, why, partly))
    return plan


def _get_joint_orient_quat(node: str) -> np.ndarray:
    """Return Maya joint's `jointOrient` as a unit quaternion (identity for non-joints)."""
    import maya.cmds as cmds

    if cmds.nodeType(node) != "joint":
        return quat_identity()
    try:
        jo = cmds.getAttr(f"{node}.jointOrient")[0]
        # Maya jointOrient is always evaluated in XYZ order
        return euler_to_quat(jo[0], jo[1], jo[2], rotate_order="xyz", degrees=True)
    except Exception:
        return quat_identity()


def _detect_dominant_axis(local_vec: np.ndarray) -> np.ndarray:
    """Return the closest cardinal axis or exact normalized vector pointing toward child."""
    v = safe_normalize(local_vec, fallback=np.array([1.0, 0.0, 0.0]))
    # If very close to a cardinal axis (within ~12 deg), snap cleanly; otherwise preserve exact direction
    abs_v = np.abs(v)
    idx = int(np.argmax(abs_v))
    if abs_v[idx] > 0.978:
        cardinal = np.zeros(3, dtype=np.float64)
        cardinal[idx] = 1.0 if v[idx] >= 0.0 else -1.0
        return cardinal
    return v


def axis_to_label(axis: np.ndarray) -> str:
    """Format an aim axis vector nicely for UI readout (e.g. '+X', '-Y', 'Custom')."""
    v = safe_normalize(axis)
    names = ("X", "Y", "Z")
    idx = int(np.argmax(np.abs(v)))
    if abs(v[idx]) > 0.95:
        return ("+" if v[idx] >= 0.0 else "-") + names[idx]
    return f"({v[0]:.1f},{v[1]:.1f},{v[2]:.1f})"


_OVERRIDE_AXIS_MAP: Dict[str, np.ndarray] = {
    "+X": np.array([1.0, 0.0, 0.0], dtype=np.float64),
    "-X": np.array([-1.0, 0.0, 0.0], dtype=np.float64),
    "+Y": np.array([0.0, 1.0, 0.0], dtype=np.float64),
    "-Y": np.array([0.0, -1.0, 0.0], dtype=np.float64),
    "+Z": np.array([0.0, 0.0, 1.0], dtype=np.float64),
    "-Z": np.array([0.0, 0.0, -1.0], dtype=np.float64),
}


def _driven_bone(ctrl: str) -> Optional[str]:
    """The joint that `ctrl` moves, or `ctrl` itself when it is a joint."""
    import maya.cmds as cmds

    if cmds.nodeType(ctrl) == "joint":
        return ctrl
    from ...squash_stretch import driven_joint_of_control

    return driven_joint_of_control(ctrl)


def _bone_beyond(ctrl: str) -> Optional[str]:
    """The joint after the one a control drives. The end joint of a strand moves nothing and has no control of its own,
    but it still tells where the last bone points and how long it is."""
    import maya.cmds as cmds

    if cmds.nodeType(ctrl) == "joint" or not cmds.attributeQuery("rtDrivenJoint", node=ctrl, exists=True):
        return None
    joint = _driven_bone(ctrl)
    kids = (cmds.listRelatives(joint, children=True, type="joint", fullPath=True) or []) if joint else []
    return kids[0] if len(kids) == 1 else None


def _on_separate_bones(nodes: Sequence[str]) -> bool:
    """True for e.g. two ears: controls whose bones are known and do not follow one another."""
    import maya.cmds as cmds

    bones = []
    for node in nodes:
        if cmds.nodeType(node) == "joint":
            bone = node if cmds.listRelatives(node, parent=True, type="joint") else None
        else:
            bone = _driven_bone(node)
        if not bone:
            return False
        bones.append((cmds.ls(bone, long=True) or [bone])[0])
    return not all(_is_descendant_of(b, a) for a, b in zip(bones, bones[1:]))


def _lone_bone_vector(ctrl: str) -> Optional[np.ndarray]:
    """World vector along the bone of a control that is a chain of its own (head, hand, foot)."""
    import maya.cmds as cmds

    joint = _driven_bone(ctrl)
    if not joint:
        return None

    def at(node: str) -> np.ndarray:
        return np.array(cmds.xform(node, q=True, ws=True, t=True), dtype=np.float64)

    kids = cmds.listRelatives(joint, children=True, type="joint", fullPath=True) or []
    parent = cmds.listRelatives(joint, parent=True, type="joint", fullPath=True) or []
    if len(kids) == 1:
        delta = at(kids[0]) - at(joint)
    elif parent:
        delta = at(joint) - at(parent[0])  # a head with eyes and hair continues the neck
    else:
        return None
    return delta if float(np.linalg.norm(delta)) > EPS else None


def inspect_chain_nodes(
    node_names: Sequence[str],
    aim_axis_override: str = "auto",
) -> List[ChainNodeInfo]:
    """Inspect rotateOrder, channel writability, aim axis, and segment lengths for a chain."""
    import maya.cmds as cmds

    long_names = [((cmds.ls(n, long=True) or [n])[0]) for n in node_names if cmds.objExists(n)]
    count = len(long_names)
    if count == 0:
        return []

    forced_axis = _OVERRIDE_AXIS_MAP.get(str(aim_axis_override).upper())

    world_positions = []
    world_quats = []
    for n in long_names:
        wm = cmds.getAttr(f"{n}.worldMatrix[0]")
        p, q, _ = maya_matrix_to_pos_quat(wm)
        world_positions.append(p)
        world_quats.append(q)

    infos: List[ChainNodeInfo] = []
    prev_aim = forced_axis.copy() if forced_axis is not None else np.array([1.0, 0.0, 0.0], dtype=np.float64)
    prev_len = 10.0

    for i, node in enumerate(long_names):
        ro_idx = int(cmds.getAttr(f"{node}.rotateOrder"))
        ro_name = ROTATE_ORDERS[ro_idx] if 0 <= ro_idx < len(ROTATE_ORDERS) else "xyz"

        mask = NodeChannelMask(
            tx=_channel_writable(node, "tx"),
            ty=_channel_writable(node, "ty"),
            tz=_channel_writable(node, "tz"),
            rx=_channel_writable(node, "rx"),
            ry=_channel_writable(node, "ry"),
            rz=_channel_writable(node, "rz"),
            sx=_channel_writable(node, "sx"),
            sy=_channel_writable(node, "sy"),
            sz=_channel_writable(node, "sz"),
        )

        # Compute aim axis & segment length toward next node (or inherit previous on tip!)
        if i < count - 1:
            world_delta = world_positions[i + 1] - world_positions[i]
            seg_len = float(np.linalg.norm(world_delta))
            if seg_len > EPS:
                local_dir = quat_rotate_vec(quat_conjugate(world_quats[i]), world_delta / seg_len)
                aim_axis = forced_axis.copy() if forced_axis is not None else _detect_dominant_axis(local_dir)
                prev_aim = aim_axis
                prev_len = seg_len
            else:
                aim_axis = prev_aim.copy()
                seg_len = prev_len
        else:
            aim_axis = forced_axis.copy() if forced_axis is not None else prev_aim.copy()
            seg_len = prev_len
            end = _bone_beyond(node)
            delta = None
            if end:
                delta = np.array(cmds.xform(end, q=True, ws=True, t=True), dtype=np.float64) - world_positions[i]
            elif count == 1:
                delta = _lone_bone_vector(node)
            if delta is not None:
                length = float(np.linalg.norm(delta))
                if length > EPS:
                    seg_len = length
                    if forced_axis is None:
                        aim_axis = _detect_dominant_axis(
                            quat_rotate_vec(quat_conjugate(world_quats[i]), delta / length))

        has_parent_in_chain = i > 0 and _is_descendant_of(node, long_names[i - 1])

        infos.append(
            ChainNodeInfo(
                name=node,
                rotate_order=ro_name,
                aim_axis=aim_axis,
                segment_length=max(1e-4, seg_len),
                channels=mask,
                has_parent_in_chain=has_parent_in_chain,
            )
        )

    return infos


def sample_chain_animation(
    node_names: Sequence[str],
    start_frame: float,
    end_frame: float,
    step: float = 1.0,
    wind_rig_node: str = "",
    aim_axis_override: str = "auto",
) -> ChainAnimationData:
    """Fast-sample a chain's world/parent/local transforms over `[start_frame, end_frame]`."""
    import maya.cmds as cmds

    infos = inspect_chain_nodes(node_names, aim_axis_override=aim_axis_override)
    m_count = len(infos)
    if m_count == 0:
        raise ValueError("No valid Maya transform nodes found in chain.")

    step = max(0.25, float(step))
    if end_frame < start_frame:
        start_frame, end_frame = end_frame, start_frame

    num_steps = int(round((end_frame - start_frame) / step)) + 1
    frames = np.array([start_frame + i * step for i in range(num_steps)], dtype=np.float64)
    t_count = len(frames)
    fps = get_maya_fps()

    world_pos = np.zeros((t_count, m_count, 3), dtype=np.float64)
    world_quat = np.zeros((t_count, m_count, 4), dtype=np.float64)
    parent_world_pos = np.zeros((t_count, m_count, 3), dtype=np.float64)
    parent_world_quat = np.zeros((t_count, m_count, 4), dtype=np.float64)
    local_pos = np.zeros((t_count, m_count, 3), dtype=np.float64)
    local_quat = np.zeros((t_count, m_count, 4), dtype=np.float64)
    local_euler_deg = np.zeros((t_count, m_count, 3), dtype=np.float64)
    local_scale = np.ones((t_count, m_count, 3), dtype=np.float64)
    parent_rel_pos = np.zeros((t_count, m_count, 3), dtype=np.float64)
    parent_rel_quat = np.tile(quat_identity(), (t_count, m_count, 1))
    parent_pos_quat = np.tile(quat_identity(), (t_count, m_count, 1))
    parent_world_scale = np.ones((t_count, m_count, 3), dtype=np.float64)
    local_pos_in_eff_parent = np.zeros((t_count, m_count, 3), dtype=np.float64)

    joint_orients = [_get_joint_orient_quat(info.name) for info in infos]

    use_wind_rig = bool(wind_rig_node and cmds.objExists(wind_rig_node))
    wind_dirs = np.zeros((t_count, 3), dtype=np.float64) if use_wind_rig else None
    wind_strengths = np.zeros(t_count, dtype=np.float64) if use_wind_rig else None

    saved_time = cmds.currentTime(query=True)
    cmds.refresh(suspend=True)
    try:
        for t_idx, frame in enumerate(frames):
            cmds.currentTime(float(frame), edit=True)

            for m_idx, info in enumerate(infos):
                n = info.name
                wm = cmds.getAttr(f"{n}.worldMatrix[0]")
                # In Maya 2025, `parentMatrix[0]` ALREADY includes `offsetParentMatrix`!
                pm = cmds.getAttr(f"{n}.parentMatrix[0]")

                wp, wq, _ = maya_matrix_to_pos_quat(wm)
                pp, pq_raw, ps = maya_matrix_to_pos_quat(pm)
                # Absorb jointOrient into effective parent orientation so local_quat == rotate!
                pq_eff = quat_normalize(quat_multiply(pq_raw, joint_orients[m_idx]))

                tr = cmds.getAttr(f"{n}.translate")[0]
                rt = cmds.getAttr(f"{n}.rotate")[0]
                sc = cmds.getAttr(f"{n}.scale")[0]

                world_pos[t_idx, m_idx] = wp
                world_quat[t_idx, m_idx] = wq
                parent_world_pos[t_idx, m_idx] = pp
                parent_world_quat[t_idx, m_idx] = pq_eff
                parent_pos_quat[t_idx, m_idx] = pq_raw
                parent_world_scale[t_idx, m_idx] = ps
                # Exact world-scale offset in effective parent frame (handles scale, OPM, jointOrient, rotatePivot!)
                local_pos_in_eff_parent[t_idx, m_idx] = quat_rotate_vec(quat_conjugate(pq_eff), wp - pp)
                local_pos[t_idx, m_idx] = tr
                local_euler_deg[t_idx, m_idx] = rt
                local_quat[t_idx, m_idx] = euler_to_quat(
                    rt[0], rt[1], rt[2], rotate_order=info.rotate_order, degrees=True
                )
                local_scale[t_idx, m_idx] = sc

                # Compute relative offset from chain node `m-1` to `m`'s effective parent space
                if info.has_parent_in_chain and m_idx > 0:
                    prev_wp = world_pos[t_idx, m_idx - 1]
                    prev_wq = world_quat[t_idx, m_idx - 1]
                    inv_prev_q = quat_conjugate(prev_wq)
                    parent_rel_pos[t_idx, m_idx] = quat_rotate_vec(inv_prev_q, pp - prev_wp)
                    parent_rel_quat[t_idx, m_idx] = quat_normalize(quat_multiply(inv_prev_q, pq_eff))

            if use_wind_rig and wind_dirs is not None and wind_strengths is not None:
                wm_wind = cmds.getAttr(f"{wind_rig_node}.worldMatrix[0]")
                _, wq_wind, _ = maya_matrix_to_pos_quat(wm_wind)
                # Wind arrow points along its local +Z axis
                wind_dirs[t_idx] = safe_normalize(quat_rotate_vec(wq_wind, np.array([0.0, 0.0, 1.0])))
                if cmds.attributeQuery("windStrength", node=wind_rig_node, exists=True):
                    wind_strengths[t_idx] = float(cmds.getAttr(f"{wind_rig_node}.windStrength"))
                else:
                    wind_strengths[t_idx] = 2.0
    finally:
        cmds.currentTime(saved_time, edit=True)
        cmds.refresh(suspend=False)

    return ChainAnimationData(
        nodes=infos,
        frames=frames,
        fps=fps,
        world_pos=world_pos,
        world_quat=world_quat,
        parent_world_pos=parent_world_pos,
        parent_world_quat=parent_world_quat,
        local_pos=local_pos,
        local_quat=local_quat,
        local_euler_deg=local_euler_deg,
        local_scale=local_scale,
        parent_rel_pos=parent_rel_pos,
        parent_rel_quat=parent_rel_quat,
        parent_pos_quat=parent_pos_quat,
        parent_world_scale=parent_world_scale,
        local_pos_in_eff_parent=local_pos_in_eff_parent,
        wind_dirs=wind_dirs,
        wind_strengths=wind_strengths,
    )
