"""Read a rig from the open Maya scene as plain data for the built-in AI.

The result ("evidence") is a dict of numbers and names only, so the AI itself never touches Maya and can be
tested on saved copies:

    controls  curve controllers: name, parents, world position, size, visibility, free channels, attributes
    joints    name, parent, current position and, where a skin remembers it, the bind position
    drives    [control, joint, kind, cost]: which control moves which joint, and how
              kind: "r" rotates, "t" moves, "ik" moves its IK handle, "pv" aims it, "spline", "switch"
    hik       {joint: HumanIK slot}

The scene is only read. Every query is made for many nodes at once: one call per node is far too slow.
"""

from __future__ import annotations

import gc
import heapq
import re
import zlib
from typing import Any, Dict, List, Optional, Tuple

# Sources behind these node types never lead from a joint back to a controller.
_STOP_TYPES = {
    "mesh", "blendShape", "dagPose", "objectSet", "shadingEngine", "time", "displayLayer", "nucleus",
    "groupId", "groupParts", "hairSystem", "nCloth", "camera", "file", "place2dTexture", "materialInfo", "script",
    "character", "animLayer", "ngst2SkinLayerData",
}
_DEFORMERS = {"skinCluster", "cluster", "tweak", "wire", "ffd", "softMod"}
_SKIP_IN = re.compile(
    r"inverseScale|[pP]arentInverseMatrix|drawOverride|instObjGroups|^message|\.?restRotate|^visibility|"
    r"worldUpMatrix|^scale|bindPreMatrix|lockWeights|influenceColor|^startJoint|^endEffector|^ikSolver|"
    r"constraint(Joint|Rotate|Translate)|identification|publishedNode|^hyperLayout|^objectColor"
)
_POLE_IN = re.compile(r"poleVector|pole|upv|upVector", re.I)
_WEIGHT_IN = re.compile(r"weight|^w\d+$|\.w\d+$|blend|envelope|ikBlend|switch", re.I)
_META = re.compile(r"^rt[A-Z]\w+$")
MAX_COST = 16.0


def _attr_of(plug: str) -> Tuple[str, str]:
    node, _, attr = plug.partition(".")
    return node, attr


_ATTRS: Dict[str, Optional[Tuple[bool, bool, bool, bool, bool]]] = {}


def _read_attr(attr: str) -> Optional[Tuple[bool, bool, bool, bool, bool]]:
    """What an input is for: (turns, moves, pole vector, weight, curve), or None for one that says nothing."""
    key = re.sub(r"\d+", "0", attr) if "[" in attr else attr
    if key not in _ATTRS:
        if len(_ATTRS) > 5000:
            _ATTRS.clear()
        low = key.lower()
        _ATTRS[key] = None if _SKIP_IN.search(key) else (
            low[:1] == "r" or low.startswith("offsetparent"), low[:1] == "t", bool(_POLE_IN.search(key)),
            bool(_WEIGHT_IN.search(key)), low.startswith("incurve"))
    return _ATTRS[key]


def _space(raw: str) -> str:
    return raw.rsplit(":", 1)[0] if ":" in raw else ""


class RigReader:
    """One read of the scene. `read()` returns the evidence dict."""

    def __init__(self) -> None:
        import maya.api.OpenMaya as om  # type: ignore
        import maya.cmds as cmds  # type: ignore

        self.cmds = cmds
        self.om = om
        self._vis: Dict[str, Tuple[bool, str]] = {}
        self._joint_set: set = set()

    # ---- helpers ----

    def _dag(self, path: str):
        sel = self.om.MSelectionList()
        sel.add(path)
        return sel.getDagPath(0)

    def _local_visible(self, path: str) -> Tuple[bool, str]:
        """Same rule as Maya2025Backend._is_node_visible_locally, plus why a node is hidden."""
        om = self.om
        try:
            fn = om.MFnDependencyNode(self._dag(path).node())
        except Exception:
            return False, "static"

        def plug_of(name):
            try:
                return fn.findPlug(name, False)
            except Exception:
                return None

        def reason(plug):
            src = plug.source()
            if src.isNull:
                return "static"
            kind = om.MFnDependencyNode(src.node()).typeName
            if kind == "displayLayer":
                return "layer"
            return "static" if kind.startswith("animCurveT") else "switch"

        plug = plug_of("intermediateObject")
        if plug is not None and plug.asBool():
            return False, "static"
        for name in ("visibility", "lodVisibility"):
            plug = plug_of(name)
            if plug is not None and not plug.asBool():
                return False, reason(plug)
        plug = plug_of("template")
        if plug is not None and plug.asBool():
            return False, "static"
        plug = plug_of("overrideEnabled")
        if plug is not None and plug.asBool():
            vis = plug_of("overrideVisibility")
            if vis is not None and not vis.asBool():
                return False, reason(vis)
            kind = plug_of("overrideDisplayType")
            if kind is not None and kind.asShort() == 1:
                return False, reason(kind)
        # Layers can hide a node even where its override is switched off
        plug = plug_of("drawOverride")
        if plug is not None and plug.isDestination:
            layer = om.MFnDependencyNode(plug.source().node())
            if layer.typeName == "displayLayer":
                if not layer.findPlug("visibility", False).asBool() \
                        or layer.findPlug("displayType", False).asShort() == 1:
                    return False, "layer"
        return True, ""

    def _visible(self, path: str) -> Tuple[bool, str]:
        """Visible with all its parents. When something is hidden for good, that reason wins over a switch."""
        hit = self._vis.get(path)
        if hit is None:
            hit = (True, "")
            parent = path.rsplit("|", 1)[0]
            if parent:
                hit = self._visible(parent)
            own = self._local_visible(path)
            if not own[0] and (hit[0] or hit[1] == "switch"):
                hit = own
            self._vis[path] = hit
        return hit

    # ---- controls ----

    def _control_shapes(self) -> Dict[str, List[str]]:
        """{transform: [curve shapes]} of the whole scene, without construction and deformed curves."""
        cmds = self.cmds
        shapes = cmds.ls(type="nurbsCurve", long=True, noIntermediate=True) or []
        out: Dict[str, List[str]] = {}
        if not shapes:
            return out
        for shp in shapes:
            out.setdefault(shp.rsplit("|", 1)[0], []).append(shp)
        out.pop("", None)
        # The guide an auto-rigger keeps in the scene (mGear and others) looks like a second rig
        guides = [p for p in out if any(n.rsplit(":", 1)[-1].lower() in ("guide", "guides") for n in p.split("|")[1:-1])]
        if len(guides) < len(out):
            for p in guides:
                out.pop(p)
        # Curves that steer an ikSpline handle or follow a deformer are rig parts, not controllers
        pairs = cmds.listConnections(shapes, s=True, d=True, c=True, p=False, sh=True) or []
        names = sorted(set(pairs[1::2]))
        flat = cmds.ls(names, showType=True) or [] if names else []
        types = dict(zip(flat[::2], flat[1::2]))
        to_long = dict(zip(cmds.ls(shapes) or [], cmds.ls(shapes, long=True) or []))
        for plug, node in zip(pairs[::2], pairs[1::2]):
            if types.get(node, "") in ("ikHandle", "skinCluster", "wire", "pointOnCurveInfo", "motionPath", "loft",
                                       "hairSystem", "follicle", "curveInfo", "curveFromMeshEdge", "extrude"):
                name = plug.split(".", 1)[0]
                out.pop(to_long.get(name, name).rsplit("|", 1)[0], None)
        return out

    def _control_info(self, path: str, shapes: List[str]) -> Dict[str, Any]:
        om, cmds = self.om, self.cmds
        dag = self._dag(path)
        fn = om.MFnTransform(dag)
        pivot = fn.rotatePivot(om.MSpace.kWorld)
        visible, why = self._visible(path)
        any_shape = False
        reference = False
        box = om.MBoundingBox()
        cvs = 0
        matrix = dag.inclusiveMatrix()
        for shp in shapes:
            state = self._visible(shp) if visible else (False, why)
            if not state[0]:
                why = why or state[1]
            any_shape = any_shape or state[0]
            sfn = om.MFnNurbsCurve(self._dag(shp))
            try:
                cvs += sfn.numCVs
                bb = sfn.boundingBox
            except RuntimeError:  # a shape without a curve in it
                continue
            bb.transformUsing(matrix)
            box.expand(bb.min)
            box.expand(bb.max)
            if sfn.findPlug("overrideEnabled", False).asBool() and \
                    sfn.findPlug("overrideDisplayType", False).asShort() == 2:
                reference = True
        if fn.findPlug("overrideEnabled", False).asBool() and fn.findPlug("overrideDisplayType", False).asShort() == 2:
            reference = True
        free = ""
        for letter, axis in (("t", "translate"), ("r", "rotate"), ("s", "scale")):
            for ax in "XYZ":
                plug = fn.findPlug(axis + ax, False)
                if plug.isDestination:
                    # A keyed channel is still an animator's channel
                    kind = om.MFnDependencyNode(plug.source().node()).typeName
                    if not kind.startswith(("animCurve", "animLayer", "animBlend", "pairBlend")):
                        continue
                elif plug.isLocked or not (plug.isKeyable or plug.isChannelBox):
                    continue
                free += letter
                break
        attrs = [a.split(".")[-1] for a in cmds.listAttr(path, userDefined=True) or []]
        meta = {}
        for a in attrs:
            if _META.match(a):
                try:
                    val = cmds.getAttr(path + "." + a)
                except Exception:
                    continue
                if isinstance(val, str) and len(val) < 4000:
                    meta[a] = val
        mid = box.center
        parts = [p for p in path.split("|") if p]
        shown = bool(visible and any_shape)
        return {
            "path": path,
            "name": parts[-1].rsplit(":", 1)[-1],
            "raw": parts[-1],
            "above": [p.rsplit(":", 1)[-1] for p in parts[:-1]],
            "vis": shown,
            "why": "" if shown else (why or "static"),
            "ref": reference,
            "joint": dag.node().hasFn(om.MFn.kJoint),
            "pos": [round(pivot.x, 5), round(pivot.y, 5), round(pivot.z, 5)],
            "mid": [round(mid.x, 5), round(mid.y, 5), round(mid.z, 5)],
            "size": [round(v, 5) for v in (box.width, box.height, box.depth)],
            "shapes": len(shapes),
            "cvs": cvs,
            "free": free,
            "attrs": attrs,
            "meta": meta,
        }

    # ---- what drives the joints ----

    def _graph(self, joints: List[str], ctrl_paths: set, extra: List[str]):
        """Incoming connections of everything upstream of the joints: {node: [(attr, source)]}."""
        cmds = self.cmds
        long_dag = cmds.ls(type="transform", long=True) or []
        to_long = dict(zip(cmds.ls(type="transform") or [], long_dag))
        dag_set = set(long_dag)
        handles = cmds.ls(type="ikHandle", long=True) or []

        incoming: Dict[str, List[Tuple[str, str]]] = {}
        types: Dict[str, str] = {}
        ik_of: Dict[str, List[str]] = {}
        ik_info: Dict[str, Tuple[str, str]] = {}

        def sources(plugs):
            """{node: node connected to it}, with full paths."""
            pairs = (cmds.listConnections(plugs, s=True, d=False, c=True) or []) if plugs else []
            return {to_long.get(p.partition(".")[0], p.partition(".")[0]): to_long.get(n, n)
                    for p, n in zip(pairs[::2], pairs[1::2])}

        starts = sources([h + ".startJoint" for h in handles])
        effectors = sources([h + ".endEffector" for h in handles])
        ends = sources([e + ".tx" for e in set(effectors.values())])
        for h in handles:
            start, eff = [starts.get(h, "")], [effectors.get(h, "")]
            if not start[0] or not eff[0]:
                continue
            last = eff[0].rsplit("|", 1)[0]
            end = [ends[eff[0]]] if ends.get(eff[0]) in self._joint_set else []
            node = last
            chain = []
            while node == start[0] or node.startswith(start[0] + "|"):
                chain.append(node)
                node = node.rsplit("|", 1)[0]
            for j in chain:
                ik_of.setdefault(j, []).append(h)
            ik_info[h] = (start[0], end[0] if end else last)

        todo = set(joints) | set(handles) | set(extra)
        done: set = set()
        known: set = set()
        for _wave in range(16):
            batch = [n for n in todo if n not in done]
            if not batch or len(done) > 60000:
                break
            done.update(batch)
            pairs = cmds.listConnections(batch, s=True, d=False, p=True, c=True, scn=True) or []
            rows = []
            fresh = set()
            for dst, src in zip(pairs[::2], pairs[1::2]):
                dnode, dattr = _attr_of(dst)
                if _read_attr(dattr) is None:
                    continue
                snode = src.partition(".")[0]
                snode = to_long.get(snode, snode)
                rows.append((to_long.get(dnode, dnode), dattr, snode))
                if snode not in done:
                    fresh.add(snode)
            unknown = [n for n in fresh if n not in types and n not in dag_set]
            if unknown:
                flat = cmds.ls(unknown, showType=True) or []
                if len(flat) == 2 * len(unknown):
                    types.update(zip(unknown, flat[1::2]))
            for dnode, dattr, snode in rows:
                kind = types.get(snode, "")
                if kind in _STOP_TYPES or kind.startswith("animCurveT"):
                    continue
                row = (_read_attr(dattr), snode)
                if (dnode, row) not in known:
                    known.add((dnode, row))
                    incoming.setdefault(dnode, []).append(row)
            todo = set()
            for n in fresh:
                kind = types.get(n, "")
                if kind in _STOP_TYPES or kind.startswith("animCurveT") or n in ctrl_paths:
                    continue
                todo.add(n)
            for n in batch:
                if n in dag_set:
                    up = n.rsplit("|", 1)[0]
                    while up and up not in ctrl_paths and up not in done and up not in todo:
                        todo.add(up)
                        up = up.rsplit("|", 1)[0]
        return incoming, types, ik_of, ik_info, dag_set

    def _drivers(self, joint: str, graph, ctrl_index: Dict[str, int]) -> List[Tuple[int, str, float]]:
        """Controllers that move one joint, nearest first: [(control, kind, cost)]."""
        incoming, types, ik_of, _info, dag_set = graph
        hits: Dict[Tuple[int, str], float] = {}
        if joint in ctrl_index:
            hits[(ctrl_index[joint], "own")] = 0.0
        heap = [(0.0, 0, joint, "")]
        seen: set = set()
        serial = 0
        reach: Dict[Tuple[str, str], float] = {}  # cheapest way to a node so far: a dearer one is not worth a step
        best: Optional[float] = None
        while heap:
            cost, _n, node, mode = heapq.heappop(heap)
            if cost > MAX_COST or (best is not None and cost > best + 6.0) or len(seen) > 500:
                break
            if (node, mode) in seen:
                continue
            seen.add((node, mode))
            if node != joint and node in ctrl_index:
                key = (ctrl_index[node], mode)
                if key not in hits:
                    hits[key] = round(cost, 2)
                    if mode != "switch" and best is None:
                        best = cost
                continue
            turned = False
            inside = node in dag_set
            for (moves, shifts, pole, weight, curve), src in incoming.get(node, ()):
                if src == joint or (types.get(src, "") in _DEFORMERS and mode != "spline"):
                    continue
                new_mode = mode
                if node == joint:
                    if moves:
                        new_mode = "r"
                        turned = True
                    elif shifts:
                        new_mode = "t"
                    else:
                        continue
                elif inside and (moves or (shifts and mode in ("t", "ik", "pv", "spline"))):
                    turned = True
                if pole and mode in ("ik", "r"):
                    new_mode = "pv"
                elif mode == "ik" and curve:
                    new_mode = "spline"
                elif weight and node != joint and mode != "spline":
                    new_mode = "switch"
                key = (src, new_mode)
                if reach.get(key, 1e9) > cost + 1.0:
                    reach[key] = cost + 1.0
                    serial += 1
                    heapq.heappush(heap, (cost + 1.0, serial, src, new_mode))
            if mode in ("", "r", "t"):
                for h in ik_of.get(node, ()):
                    turned = True
                    serial += 1
                    heapq.heappush(heap, (cost + 0.5, serial, h, "ik"))
            if mode == "switch" or turned:
                continue
            up = ""
            if node in dag_set or (node != joint and "|" in node):
                up = node.rsplit("|", 1)[0]
            if up:
                jointed = up in self._joint_set and up not in ctrl_index
                # A joint below a joint only inherits: that is not what drives it
                if node != joint or not jointed:
                    serial += 1
                    heapq.heappush(heap, (cost + (0.6 if jointed else 0.3), serial, up, mode or "r"))
            elif mode == "spline" and types.get(node) in ("nurbsCurve", "clusterHandle"):
                owner = self.cmds.listRelatives(node, parent=True, fullPath=True) or []
                if owner:
                    serial += 1
                    heapq.heappush(heap, (cost + 0.3, serial, owner[0], mode))
        return [(idx, kind, cost) for (idx, kind), cost in hits.items()]

    def _leader(self, path: str, holders: Dict[str, str], graph, ctrl_index: Dict[str, int],
                moved: Dict[int, int], parent: int) -> int:
        """The control that carries this one: its parent, or the one its offset group is constrained to."""
        group = holders.get(path)
        if group is None or not graph[4]:
            return parent
        rows = [r for r in self._drivers(group, graph, ctrl_index) if r[1] in ("r", "t") and r[0] in moved
                and r[0] != ctrl_index[path]]
        if not rows:
            return parent
        cost = min(r[2] for r in rows)
        first = {r[0] for r in rows if r[2] <= cost + 0.05}
        # Several at the same distance: a space switch, which carries the control only now and then
        return moved[first.pop()] if len(first) == 1 else parent

    # ---- joints ----

    def _rest_positions(self, joints: List[str]) -> Tuple[Dict[str, List[float]], set]:
        """Bind positions kept by the skins, and the set of skinned joints."""
        cmds, om = self.cmds, self.om
        rest: Dict[str, List[float]] = {}
        skinned: set = set()
        skins = cmds.ls(type="skinCluster") or []
        if not skins:
            return rest, skinned
        pairs = cmds.listConnections([s + ".matrix" for s in skins], s=True, d=False, c=True, p=False,
                                     type="joint") or []
        to_long = dict(zip(cmds.ls(joints) or [], joints)) if joints else {}
        per_skin: Dict[str, List[Tuple[int, str]]] = {}
        for plug, joint in zip(pairs[::2], pairs[1::2]):
            node, attr = _attr_of(plug)
            digits = re.search(r"\[(\d+)\]", attr)
            path = to_long.get(joint, joint)
            skinned.add(path)
            if digits:
                per_skin.setdefault(node, []).append((int(digits.group(1)), path))
        for skin, rows in sorted(per_skin.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            rows = [r for r in rows if r[1] not in rest]
            if not rows:
                continue
            sel = om.MSelectionList()
            sel.add(skin)
            plug = om.MFnDependencyNode(sel.getDependNode(0)).findPlug("bindPreMatrix", False)
            for index, path in rows:
                try:
                    m = om.MFnMatrixData(plug.elementByLogicalIndex(index).asMObject()).matrix().inverse()
                except Exception:
                    continue
                rest[path] = [round(m[12], 5), round(m[13], 5), round(m[14], 5)]
        return rest, skinned

    def _hik(self, to_index: Dict[str, int]) -> Dict[str, str]:
        cmds = self.cmds
        out: Dict[str, str] = {}
        try:
            nodes = cmds.ls(type="HIKCharacterNode") or []
        except Exception:
            nodes = []
        if not nodes:
            return out
        pairs = cmds.listConnections(nodes, s=True, d=False, c=True, p=False, type="joint") or []
        for plug, joint in zip(pairs[::2], pairs[1::2]):
            path = (cmds.ls(joint, long=True) or [""])[0]
            if path in to_index:
                out[str(to_index[path])] = _attr_of(plug)[1]
        return out

    # ---- characters ----

    @staticmethod
    def _unit(path: str) -> str:
        """In a namespace the character is the namespace; without one it is the top group."""
        parts = [p for p in path.split("|") if p]
        space = _space(parts[-1])
        return "ns:" + space if space else "top:" + parts[0]

    def marks(self, units: set) -> List[int]:
        """Numbers that recognise a rig: name, parent and curve of every controller, hidden ones included."""
        om = self.om
        shapes = self.cmds.ls(type="nurbsCurve", long=True, noIntermediate=True) or []
        out = set()
        for shp in shapes:
            path, _bar, _leaf = shp.rpartition("|")
            if not path or self._unit(path) not in units:
                continue
            try:
                cvs = om.MFnNurbsCurve(self._dag(shp)).numCVs
            except RuntimeError:
                cvs = 0
            parts = path.split("|")
            out.add(_mark(parts[-1], parts[-2], cvs))
        return sorted(out)

    def _pick_character(self, ctrls: List[str], joints: List[str], drives, wanted: List[str]) -> set:
        """Indexes of the controls of one character: the wanted one, or the one with the most controls."""
        parent: Dict[str, str] = {}

        def find(k):
            while parent.setdefault(k, k) != k:
                parent[k] = parent[parent[k]]
                k = parent[k]
            return k

        units = [self._unit(p) for p in ctrls]
        votes: Dict[Tuple[str, str], int] = {}
        for ci, ji, _kind, _cost in drives:
            pair = (units[ci], self._unit(joints[ji]))
            votes[pair] = votes.get(pair, 0) + 1
        for (a, b), n in votes.items():
            if n >= 2:
                parent[find(a)] = find(b)
        groups: Dict[str, List[int]] = {}
        for i, u in enumerate(units):
            groups.setdefault(find(u), []).append(i)
        if not groups:
            return set()
        chosen = None
        for w in wanted:
            key = find(self._unit(w))
            if key in groups:
                chosen = key
                break
        if chosen is None:
            driven = {ci for ci, _j, _k, _c in drives}
            chosen = max(sorted(groups), key=lambda k: (sum(1 for i in groups[k] if i in driven), len(groups[k])))
        out = set(groups[chosen])
        # Loose controls without a skeleton of their own (a face board beside the rig) stay with the only character
        big = [k for k, rows in groups.items() if len(rows) >= 12 and any(k == find(b) for _a, b in votes)]
        if big == [chosen]:
            for k, rows in groups.items():
                if not k.startswith("ns:"):
                    out.update(rows)
        return out

    # ---- entry ----

    def read(self, roots: Optional[List[str]] = None) -> Dict[str, Any]:
        cmds = self.cmds
        shape_map = self._control_shapes()
        wanted: List[str] = []
        for r in roots or []:
            wanted += cmds.ls(r, long=True) or []
        wanted = [w for w in wanted if w.startswith("|")]

        joints = cmds.ls(type="joint", long=True) or []
        space = _space(wanted[0].rsplit("|", 1)[-1]) if wanted else ""
        if space:
            near = {p: s for p, s in shape_map.items() if _space(p.rsplit("|", 1)[-1]) == space}
            if near:
                shape_map = near
                own = [j for j in joints if _space(j.rsplit("|", 1)[-1]) == space]
                joints = own if len(own) >= 10 else joints
        ctrls = list(shape_map)
        ctrl_index = {p: i for i, p in enumerate(ctrls)}
        self._joint_set = set(joints)
        holders = {}  # group above a control -> the control, when no control is its direct parent
        for p in ctrls:
            up = p.rsplit("|", 1)[0]
            if up and up not in ctrl_index:
                holders[p] = up
        graph = self._graph(joints, set(ctrls), list(set(holders.values()))) if ctrls and joints else \
            ({}, {}, {}, {}, set())
        drives = [(ci, ji, kind, cost) for ji, j in enumerate(joints)
                  for ci, kind, cost in self._drivers(j, graph, ctrl_index)] if ctrls else []

        keep = self._pick_character(ctrls, joints, drives, wanted)
        moved: Dict[int, int] = {}
        controls = []
        for i, path in enumerate(ctrls):
            if i in keep:
                moved[i] = len(controls)
                controls.append(self._control_info(path, shape_map[path]))
        by_path = {c["path"]: k for k, c in enumerate(controls)}
        for c in controls:
            up = c["path"].rsplit("|", 1)[0]
            while up and up not in by_path:
                up = up.rsplit("|", 1)[0]
            c["parent"] = by_path.get(up, -1)
            c["lead"] = self._leader(c["path"], holders, graph, ctrl_index, moved, c["parent"])
        drives = [(moved[ci], ji, kind, cost) for ci, ji, kind, cost in drives if ci in moved]

        # Joints of this character: the driven ones and everything in the same skeletons
        def top_joint(path):
            top = up = path
            while up:
                if up in self._joint_set:
                    top = up
                up = up.rsplit("|", 1)[0]
            return top

        tops = {top_joint(joints[ji]) for _c, ji, _k, _cost in drives}
        keep_j = [ji for ji, p in enumerate(joints) if not tops or top_joint(p) in tops]
        paths = [joints[ji] for ji in keep_j]
        jmap = {ji: k for k, ji in enumerate(keep_j)}
        jpos = {p: k for k, p in enumerate(paths)}
        rest, skinned = self._rest_positions(joints)
        om = self.om
        jrows = []
        for p in paths:
            dag = self._dag(p)
            m = dag.inclusiveMatrix()
            up = p.rsplit("|", 1)[0]
            while up and up not in jpos:
                up = up.rsplit("|", 1)[0]
            row: Dict[str, Any] = {
                "name": p.rsplit("|", 1)[-1].rsplit(":", 1)[-1],
                "parent": jpos.get(up, -1),
                "pos": [round(m[12], 5), round(m[13], 5), round(m[14], 5)],
                "skin": p in skinned,
            }
            if p in rest:
                row["rest"] = rest[p]
            fn = om.MFnDependencyNode(dag.node())
            if fn.hasAttribute("namae"):
                row["alt"] = fn.findPlug("namae", False).asString()
            label = fn.findPlug("type", False).asShort()
            if label:
                row["label"] = fn.findPlug("otherType", False).asString() if label == 18 else int(label)
                row["label_side"] = fn.findPlug("side", False).asShort()
            jrows.append(row)
        return {
            "version": 1,
            "marks": self.marks({self._unit(ctrls[i]) for i in keep}),
            "up": cmds.upAxis(q=True, axis=True),
            "root": wanted[0].rsplit("|", 1)[-1].rsplit(":", 1)[-1] if wanted else "",
            "namespace": _space(controls[0]["raw"]) if controls else "",
            "controls": controls,
            "joints": jrows,
            "drives": [[c, jmap[j], k, cost] for c, j, k, cost in drives if j in jmap],
            "handles": [[jpos[s], jpos[e]] for s, e in graph[3].values() if s in jpos and e in jpos],
            "hik": self._hik(jpos),
        }


def _mark(name: str, parent: str, cvs: int) -> int:
    text = "%s>%s:%d" % (parent.rsplit(":", 1)[-1], name.rsplit(":", 1)[-1], cvs)
    return zlib.crc32(text.encode("utf-8")) & 0xFFFFFFFF


def rig_marks(node: str) -> List[int]:
    """The marks of the character this node belongs to. Much quicker than reading the whole rig."""
    reader = RigReader()
    paths = reader.cmds.ls(node, long=True) or []
    return reader.marks({reader._unit(paths[0])}) if paths and paths[0].startswith("|") else []


def evidence_of_nodes(nodes: List[Any]) -> Dict[str, Any]:
    """Evidence without a skeleton, from a plain list of curves (RawCurveNode)."""
    controls, at = [], {}
    for n in nodes:
        parts = [p for p in n.full_path.split("|") if p]
        at["|".join(parts)] = len(controls)
        controls.append({
            "path": n.full_path, "name": parts[-1].rsplit(":", 1)[-1], "raw": parts[-1],
            "above": [p.rsplit(":", 1)[-1] for p in parts[:-1]], "vis": bool(n.visible),
            "why": "" if n.visible else "switch", "ref": False, "joint": False, "pos": list(n.world_pos),
            "mid": list(n.world_pos), "size": list(n.bbox_size), "shapes": n.curve_count, "cvs": 0, "free": "trs",
            "attrs": [], "meta": {}})
    for c in controls:
        parts = [p for p in c["path"].split("|") if p][:-1]
        while parts and "|".join(parts) not in at:
            parts.pop()
        c["parent"] = c["lead"] = at["|".join(parts)] if parts else -1
    return {"version": 1, "up": "y", "root": "", "namespace": _space(controls[0]["raw"]) if controls else "",
            "marks": sorted({_mark(c["name"], c["above"][-1] if c["above"] else "", 0) for c in controls}),
            "controls": controls, "joints": [], "drives": [], "handles": [], "hik": {}}


def read_rig(roots: Optional[List[str]] = None) -> Dict[str, Any]:
    """Evidence for the character of `roots` (scene nodes), or for the main character of the scene."""
    # Hundreds of thousands of small tuples: the garbage collector would walk them again and again
    was_on = gc.isenabled()
    gc.disable()
    try:
        return RigReader().read(roots)
    finally:
        if was_on:
            gc.enable()
