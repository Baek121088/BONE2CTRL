"""Overlap that is already in the scene, and how to look past it.

A second bake must not add overlap to overlap, and must not take the overlap of other strands away:

- An ApexOverlap layer is looked at channel by channel. `hide()` silences only the channels about to be
  simulated (temporary, `show()` puts them back); `retire()` takes them out of the old layer for good.
- Keys written on the base animation or on the animator's own layer replace the keys that were there. Those
  are kept in a small node (`remember()`), so the next bake starts from them again. When the animator has
  edited the baked keys since, the edited keys are the new original.
"""

from __future__ import annotations

import zlib
from contextlib import contextmanager
from typing import Dict, Iterator, List, NamedTuple, Optional, Sequence, Set, Tuple

try:
    import maya.cmds as cmds
except ImportError:  # the window can be opened outside Maya
    cmds = None

from ..constants import DEFAULT_ANIM_LAYER_PREFIX

# On every layer made here: "first last", the frames in which it is heard ("-inf"/"inf" = open end)
WINDOW_ATTR = "apexOverlapWindow"
ORIGINALS_NODE = "apexOverlap_Originals"


class Earlier(NamedTuple):
    layer: str
    plugs: List[str]    # the asked plugs that this layer keys
    whole: bool         # it keys nothing else
    window: Tuple[float, float]


def plug_key(plug: str) -> str:
    """The same text for every way to write one channel (`a.rx`, `|grp|a.rotateX`, alias names).

    By path, not by uuid: a character referenced twice has the same uuids in both copies.
    """
    import maya.api.OpenMaya as om

    try:
        found = om.MSelectionList().add(plug).getPlug(0)
    except (RuntimeError, TypeError):
        return ""
    if found.node().hasFn(om.MFn.kDagNode):
        node = om.MFnDagNode(found.node()).fullPathName()
    else:
        node = om.MFnDependencyNode(found.node()).absoluteName()
    return node + "." + found.partialName(False, True, False, False, False, True)


def is_overlap_layer(layer: str) -> bool:
    return (
        cmds.attributeQuery(WINDOW_ATTR, node=layer, exists=True)
        or layer.rsplit(":", 1)[-1].startswith(DEFAULT_ANIM_LAYER_PREFIX)
    )


def tag_layer(layer: str, window: Tuple[float, float]) -> None:
    if not cmds.attributeQuery(WINDOW_ATTR, node=layer, exists=True):
        cmds.addAttr(layer, longName=WINDOW_ATTR, dataType="string")
    cmds.setAttr(f"{layer}.{WINDOW_ATTR}", "{!r} {!r}".format(*map(float, window)), type="string")


def layer_window(layer: str) -> Tuple[float, float]:
    text = ""
    if cmds.attributeQuery(WINDOW_ATTR, node=layer, exists=True):
        text = cmds.getAttr(f"{layer}.{WINDOW_ATTR}") or ""
    try:
        first, last = map(float, text.split())
    except ValueError:
        first, last = float("-inf"), float("inf")
    return first, last


def find(plugs: Sequence[str]) -> List[Earlier]:
    """The audible ApexOverlap layers that key any of `plugs`."""
    layers = [
        lyr for lyr in cmds.ls(type="animLayer") or []
        if is_overlap_layer(lyr) and not cmds.animLayer(lyr, query=True, mute=True)
    ]
    if not layers:
        return []
    asked = {plug_key(p): p for p in plugs}
    out: List[Earlier] = []
    for lyr in layers:
        members = [plug_key(p) for p in cmds.animLayer(lyr, query=True, attribute=True) or []]
        mine = [asked[k] for k in members if k in asked]
        if mine:
            out.append(Earlier(lyr, mine, len(mine) == len([k for k in members if k]), layer_window(lyr)))
    return out


# ---------------------------------------------------------------------------
# Temporary: hear the animation without its overlap
# ---------------------------------------------------------------------------

def hide(plugs: Sequence[str]) -> List[Dict]:
    """Silence earlier overlap on `plugs` only. Returns what `show()` needs."""
    done: List[Dict] = []
    # The originals first: a curve below a layer keeps its place
    keys = {plug_key(p) for p in plugs}
    for item in _items():
        if item.key in keys and item.curve and item.stash and _is_untouched(item):
            for dst in cmds.listConnections(f"{item.curve}.output", source=False, destination=True, plugs=True) or []:
                cmds.connectAttr(f"{item.stash}.output", dst, force=True)
                done.append({"dst": dst, "src": f"{item.curve}.output"})
    for old in find(plugs):
        blends = []
        for plug in old.plugs:
            into = cmds.animLayer(old.layer, query=True, layeredPlug=plug)
            into = into[0] if isinstance(into, (list, tuple)) and into else into
            if into:
                blends.append(into.split(".", 1)[0])
        for blend in dict.fromkeys(blends):
            for attr, value in (("weightA", 1.0), ("weightB", 0.0)):
                dst = f"{blend}.{attr}"
                src = cmds.connectionInfo(dst, sourceFromDestination=True)
                done.append({"dst": dst, "src": src, "val": cmds.getAttr(dst)})
                if src:
                    cmds.disconnectAttr(src, dst)
                cmds.setAttr(dst, value)
    return done


def show(done: Sequence[Dict]) -> None:
    """Undo `hide()`."""
    for item in reversed(list(done)):
        dst, src = item.get("dst", ""), item.get("src", "")
        if not dst or not cmds.objExists(dst):
            continue
        if src and cmds.objExists(src):
            if not cmds.isConnected(src, dst):
                cmds.connectAttr(src, dst, force=True)
        elif "val" in item:
            cmds.setAttr(dst, item["val"])


@contextmanager
def hidden(plugs: Sequence[str]) -> Iterator[None]:
    done = hide(plugs)
    try:
        yield
    finally:
        show(done)


# ---------------------------------------------------------------------------
# For good: part of the bake
# ---------------------------------------------------------------------------

def retire(plugs: Sequence[str], window: Tuple[float, float], on_top: bool, target: str = "") -> None:
    """Stop earlier bakes of `plugs` from being heard next to the new one.

    `on_top`: the new keys go into a new layer above the old ones, which covers them inside `window`. An old
    bake that reaches beyond the window then stays, so a chain can be baked one frame range after the other.
    """
    for old in find(plugs):
        if old.layer == target:
            continue
        if on_top and (old.window[0] < window[0] or old.window[1] > window[1]):
            continue
        if old.whole:
            cmds.animLayer(old.layer, edit=True, mute=True)
            continue
        for plug in old.plugs:
            cmds.animLayer(old.layer, edit=True, removeAttribute=plug)


class _Item(NamedTuple):
    index: int
    curve: str      # the baked curve
    stash: str      # the keys before the bake
    key: str
    first: float
    last: float
    print_: str


def _items() -> List[_Item]:
    if not cmds.objExists(ORIGINALS_NODE):
        return []
    out = []
    for i in cmds.getAttr(f"{ORIGINALS_NODE}.note", multiIndices=True) or []:
        parts = (cmds.getAttr(f"{ORIGINALS_NODE}.note[{i}]") or "").split(" ")
        if len(parts) != 4:
            continue
        curve = cmds.listConnections(f"{ORIGINALS_NODE}.curve[{i}]", source=True, destination=False) or [""]
        stash = cmds.listConnections(f"{ORIGINALS_NODE}.stash[{i}]", source=True, destination=False) or [""]
        node = cmds.listConnections(f"{ORIGINALS_NODE}.node[{i}]", source=True, destination=False) or [""]
        key = plug_key(f"{node[0]}.{parts[0]}") if node[0] else ""
        out.append(_Item(i, curve[0], stash[0], key, float(parts[1]), float(parts[2]), parts[3]))
    return out


def _fingerprint(curve: str, first: float, last: float) -> str:
    span = (first, last)
    times = cmds.keyframe(curve, query=True, time=span, timeChange=True) or []
    values = cmds.keyframe(curve, query=True, time=span, valueChange=True) or []
    text = ",".join("{:.2f}:{:.3f}".format(t, v + 0.0) for t, v in zip(times, values))
    return "{:08x}".format(zlib.crc32(text.encode("ascii")) & 0xFFFFFFFF)


def _is_untouched(item: _Item) -> bool:
    return _fingerprint(item.curve, item.first, item.last) == item.print_


class Originals(object):
    """Keeps the keys that a bake onto existing keys is about to replace."""

    def __init__(self) -> None:
        self._by_key = {i.key: i for i in _items()}
        self._pending: Dict[str, Tuple[int, str, float, float]] = {}
        self.stacked: Set[str] = set()   # channels whose earlier bake was edited: overlap on top of overlap

    def before(
        self,
        plug: str,
        curve: Optional[str],
        window: Tuple[float, float],
        shot: Optional[Dict[float, float]] = None,
    ) -> None:
        """`curve`: what is keyed now. `shot`: the animation by frame, when the layer did not have it yet."""
        key = plug_key(plug)
        old = self._by_key.get(key)
        if old and old.curve and old.curve == curve and old.stash:
            if _is_untouched(old):
                self._pending[key] = (old.index, old.stash, min(old.first, window[0]), max(old.last, window[1]))
                return
            self.stacked.add(plug)
        if curve:
            stash = cmds.duplicate(curve, name="apexOriginal_" + curve.rsplit(":", 1)[-1])[0]
        else:
            stash = cmds.createNode(_curve_type(plug), name="apexOriginal_1", skipSelect=True)
            for frame, value in (shot or {0.0: float(cmds.getAttr(plug))}).items():
                cmds.setKeyframe(stash, time=frame, value=value)
        if not cmds.objExists(ORIGINALS_NODE):
            cmds.createNode("network", name=ORIGINALS_NODE, skipSelect=True)
            for name in ("curve", "stash", "node"):
                cmds.addAttr(ORIGINALS_NODE, longName=name, attributeType="message", multi=True)
            cmds.addAttr(ORIGINALS_NODE, longName="note", dataType="string", multi=True)
        if old:
            index = old.index
            if old.stash:
                cmds.delete(old.stash)
        else:
            used = [i.index for i in self._by_key.values()] + [p[0] for p in self._pending.values()]
            index = max(used, default=-1) + 1
        cmds.connectAttr(f"{stash}.message", f"{ORIGINALS_NODE}.stash[{index}]", force=True)
        self._pending[key] = (index, stash, window[0], window[1])

    def after(self, plug: str, curve: str) -> None:
        key = plug_key(plug)
        index, _stash, first, last = self._pending[key]
        if not cmds.isConnected(f"{curve}.message", f"{ORIGINALS_NODE}.curve[{index}]"):
            cmds.connectAttr(f"{curve}.message", f"{ORIGINALS_NODE}.curve[{index}]", force=True)
        node, attr = plug.rsplit(".", 1)
        if not cmds.isConnected(f"{node}.message", f"{ORIGINALS_NODE}.node[{index}]"):
            cmds.connectAttr(f"{node}.message", f"{ORIGINALS_NODE}.node[{index}]", force=True)
        note = "{} {!r} {!r} {}".format(attr, float(first), float(last), _fingerprint(curve, first, last))
        cmds.setAttr(f"{ORIGINALS_NODE}.note[{index}]", note, type="string")


def _curve_type(plug: str) -> str:
    kind = cmds.getAttr(plug, type=True)
    return {"doubleAngle": "animCurveTA", "doubleLinear": "animCurveTL"}.get(kind, "animCurveTU")
