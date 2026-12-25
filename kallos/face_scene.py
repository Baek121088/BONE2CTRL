# -*- coding: utf-8 -*-
"""Reads the face morphs of a character out of the scene for face_motion.

Everything is taken from the undeformed shape, so the pose, the current morph weights and where the character
stands do not matter. The result is kept until the morphs change.
"""

import math

from maya import cmds
import maya.api.OpenMaya as om

from . import face_motion, face_names

_PAIRS = (("Left", "Right"), ("left", "right"), ("LEFT", "RIGHT"), ("左", "右"), ("hidari", "migi"),
          ("_L", "_R"), ("_l", "_r"), ("L_", "R_"), ("l_", "r_"), (".L", ".R"), (".l", ".r"))
_cache = {}


def _weights(bs):
    """{name of the morph: weight index} in weight order, spelled like facial_rig.get_blendshape_targets."""
    found = {}
    aliases = cmds.aliasAttr(bs, q=True) or []
    for name, plug in zip(aliases[::2], aliases[1::2]):
        if plug.startswith("weight["):
            found[int(plug[7:-1])] = name
    for i in cmds.getAttr(bs + ".weight", multiIndices=True) or []:
        found.setdefault(i, "weight[{}]".format(i))
    return {found[i]: i for i in sorted(found)}


def _data(plug):
    try:
        obj = plug.asMObject()
    except RuntimeError:
        return None
    return None if obj.isNull() else obj


def _child(plug, node, name):
    return plug.child(node.attribute(name))


def _mesh_points(plug):
    """[(x, y, z)]. Plain numbers: an MPoint taken out of an array dies with the array."""
    obj = _data(plug)
    if obj is None or not obj.hasFn(om.MFn.kMeshData):
        return None
    points = om.MFnMesh(obj).getPoints(om.MSpace.kObject)
    return [(p.x, p.y, p.z) for p in points] or None


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _add(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)


def _unit(a):
    size = _dot(a, a) ** 0.5
    return (a[0] / size, a[1] / size, a[2] / size) if size > 1e-9 else (0.0, 0.0, 0.0)


def _through(a, m, w):
    return tuple(a[0] * m[k] + a[1] * m[4 + k] + a[2] * m[8 + k] + w * m[12 + k] for k in (0, 1, 2))


def _stored(item, node):
    """{vertex: (dx, dy, dz)} of a target."""
    offsets, parts = _data(_child(item, node, "inputPointsTarget")), _data(_child(item, node, "inputComponentsTarget"))
    if offsets is None or parts is None:
        return {}
    offsets = [(p.x, p.y, p.z) for p in om.MFnPointArrayData(offsets).array()]
    lists, at, out = om.MFnComponentListData(parts), 0, {}
    for k in range(lists.length() if hasattr(lists, "length") else len(lists)):
        part = lists.get(k)
        if not part.hasFn(om.MFn.kSingleIndexedComponent):
            continue
        for v in om.MFnSingleIndexedComponent(part).getElements():
            if at < len(offsets):
                out[v] = offsets[at]
            at += 1
    return out


def _skin(shape):
    for node in cmds.listHistory(shape, pruneDagObjects=True) or []:
        if cmds.nodeType(node) == "skinCluster":
            return node
    return None


def _middle(skin):
    """(left direction, a point of the middle plane) from the left and right joints in the pose the mesh was
    bound in."""
    spots = {}
    joints = cmds.skinCluster(skin, q=True, influence=True) or []
    links = cmds.listConnections(skin + ".matrix", source=True, destination=False, connections=True, plugs=False) or []
    index = {}
    for plug, joint in zip(links[::2], links[1::2]):
        index[cmds.ls(joint, long=True)[0]] = int(plug.rsplit("[", 1)[1].rstrip("]"))
    for joint in joints:
        i = index.get(cmds.ls(joint, long=True)[0])
        if i is None:
            continue
        m = om.MMatrix(cmds.getAttr("{}.bindPreMatrix[{}]".format(skin, i))).inverse()
        spots[joint.rsplit("|", 1)[-1].rsplit(":", 1)[-1]] = (m[12], m[13], m[14])
    pairs = []
    for name, p in spots.items():
        for a, b in _PAIRS:
            other = spots.get(name.replace(a, b)) if a in name else None
            if other is not None:
                pairs.append((p, other))
                break
    return _average(pairs)


def _average(pairs, least=1):
    """(sum of the unit steps from right to left, mean middle, how many)."""
    way, middle, n = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), 0
    for a, b in pairs:
        step = _unit(_add(a, b, -1.0))
        if step != (0.0, 0.0, 0.0):
            way = _add(way, step)
            middle = _add(middle, _add(a, b), 0.5)
            n += 1
    return (way, (middle[0] / n, middle[1] / n, middle[2] / n), n) if n >= least else None


def _named_middle(moves, read):
    """The same from morphs called left and right."""
    halves = {}
    for name, deltas in moves.items():
        r = read[name]
        if r.side and deltas:
            total, at = 0.0, (0.0, 0.0, 0.0)
            for p, d in deltas.values():
                size = _dot(d, d) ** 0.5
                total += size
                at = _add(at, p, size)
            if total > 1e-9:
                halves.setdefault((r.stem, r.variant), {})[r.side] = _add((0.0, 0.0, 0.0), at, 1.0 / total)
    pairs = [(h["L"], h["R"]) for h in halves.values() if len(h) == 2]
    if not pairs:
        return None
    # gaze morphs called left and right move the same eyes: only pairs that lie apart count
    far = max(_dot(_add(a, b, -1.0), _add(a, b, -1.0)) for a, b in pairs) ** 0.5
    return _average([(a, b) for a, b in pairs if _dot(_add(a, b, -1.0), _add(a, b, -1.0)) ** 0.5 > 0.2 * far], 2)


def _shape_middle(moves, up, centre):
    """The same from the shape alone, for a face without joints and without left and right names. A face is
    symmetric from left to right only, and what the morphs move lies at the front of the head."""
    side = (1.0, 0.0, 0.0)
    deep = (side[1] * up[2] - side[2] * up[1], side[2] * up[0] - side[0] * up[2], side[0] * up[1] - side[1] * up[0])
    spots = {}
    for deltas in moves.values():
        peak = max([_dot(d, d) for _p, d in deltas.values()] or [0.0])
        for v, (p, d) in deltas.items():
            if _dot(d, d) > 0.04 * peak:
                spots[v] = (_dot(p, side), _dot(p, deep))
    n = float(len(spots))
    if n < 50:
        return None
    x0, y0 = (sum(q[k] for q in spots.values()) / n for k in (0, 1))
    spots = [(x - x0, y - y0) for x, y in spots.values()]
    xx, yy, xy = (sum(x * x for x, _ in spots), sum(y * y for _, y in spots), sum(x * y for x, y in spots))
    turn = 0.5 * math.atan2(2.0 * xy, xx - yy)
    found = []
    for a in (turn, turn + math.pi / 2):
        along = [x * math.cos(a) + y * math.sin(a) for x, y in spots]
        wide = (sum(q * q for q in along) / n) ** 0.5
        lean = abs(sum(q ** 3 for q in along) / n) / (wide ** 3 + 1e-12)
        found.append((wide, lean, (math.cos(a), math.sin(a))))
    usual = max(found, key=lambda f: abs(f[2][0]))
    other = found[1] if usual is found[0] else found[0]
    if usual[1] < 0.1 and usual[0] > 0.7 * other[0]:
        best = usual
    else:
        best = found[0] if found[0][0] > 1.3 * found[1][0] else min(found, key=lambda f: f[1])
    left = _add(_add((0.0, 0.0, 0.0), side, best[2][0]), deep, best[2][1])
    front = (left[1] * up[2] - left[2] * up[1], left[2] * up[0] - left[0] * up[2], left[0] * up[1] - left[1] * up[0])
    middle = _add(_add((0.0, 0.0, 0.0), side, x0), deep, y0)
    ahead = _dot(_add(middle, centre, -1.0), front) if centre else 0.0
    # which way it looks: the usual way unless the shape says clearly that it looks the other way
    if (ahead < 0.0) if abs(ahead) > 0.3 * best[0] else (left[0] < 0.0):
        left = (-left[0], -left[1], -left[2])
    if left[0] > 0.94:
        left = (1.0, 0.0, 0.0)  # stands the usual way
    # half of the points lie on each side, however far a single morph reaches
    along = sorted(x * left[0] + y * _dot(left, deep) for x, y in spots)
    return left, _add(middle, left, (along[len(along) // 2] + along[(len(along) - 1) // 2]) * 0.5), 1


def _collect(nodes):
    """({morph: {vertex: (point, delta)}} in world space of the bind pose, a skinCluster or None, the middle of
    the shapes)."""
    moves, skin, first, centre = {}, None, 0, (0.0, 0.0, 0.0)
    for bs in nodes:
        node = om.MFnDependencyNode(om.MSelectionList().add(bs).getDependNode(0))
        weights = _weights(bs)
        for name in weights:
            moves.setdefault(name, {})
        shapes = dict(zip(cmds.blendShape(bs, q=True, geometryIndices=True) or [],
                          cmds.blendShape(bs, q=True, geometry=True) or []))
        targets = node.findPlug("inputTarget", False)
        for g in targets.getExistingArrayAttributeIndices():
            shape = shapes.get(g)
            if not shape:
                continue
            points = None
            if node.hasAttribute("originalGeometry"):
                points = _mesh_points(node.findPlug("originalGeometry", False).elementByLogicalIndex(g))
            if points is None:
                points = _mesh_points(_child(node.findPlug("input", False).elementByLogicalIndex(g), node,
                                             "inputGeometry"))
            if points is None:
                continue
            mine = _skin(shape)
            if mine:
                space = om.MMatrix(cmds.getAttr(mine + ".geomMatrix"))
                skin = skin or mine
            else:
                space = om.MMatrix(cmds.getAttr(shape + ".worldMatrix[0]"))
            plain = space.isEquivalent(om.MMatrix(), 1e-6)
            groups = _child(targets.elementByLogicalIndex(g), node, "inputTargetGroup")
            there = set(groups.getExistingArrayAttributeIndices())
            for name, w in weights.items():
                if w not in there:
                    continue
                items = _child(groups.elementByLogicalIndex(w), node, "inputTargetItem")
                steps = items.getExistingArrayAttributeIndices()
                if not steps:
                    continue
                item = items.elementByLogicalIndex(6000 if 6000 in steps else max(steps))
                live = _mesh_points(_child(item, node, "inputGeomTarget"))
                if live is not None and len(live) == len(points):
                    # a target mesh that is still in the scene is the truth
                    deltas = {v: _add(live[v], p, -1.0) for v, p in enumerate(points) if live[v] != p}
                else:
                    deltas = _stored(item, node)
                into = moves[name]
                for v, d in deltas.items():
                    if v < len(points):
                        into[first + v] = (points[v], d) if plain else (
                            _through(points[v], space, 1.0), _through(d, space, 0.0))
            first += len(points)
            total = [sum(p[k] for p in points) for k in (0, 1, 2)]
            centre = _add(centre, total if plain else _through(total, space, float(len(points))))
    return moves, skin, _add((0.0, 0.0, 0.0), centre, 1.0 / first) if first else None


def _frame(moves, skin, read, centre=None):
    """Turn world space into x = the character's left, y = up, z = front, with x = 0 in the middle."""
    up = (0.0, 0.0, 1.0) if cmds.upAxis(q=True, axis=True) == "z" else (0.0, 1.0, 0.0)
    found = (_middle(skin) if skin else None) or _named_middle(moves, read) or _shape_middle(moves, up, centre)
    left, middle = (1.0, 0.0, 0.0), None
    if found:
        way = _add(found[0], up, -_dot(found[0], up))
        if _dot(way, way) ** 0.5 > 0.3 * found[2]:
            left, middle = _unit(way), found[1]
            if left[0] > 0.99:
                left = (1.0, 0.0, 0.0)
    if middle is None:
        xs = [_dot(p, left) for deltas in moves.values() for p, _d in deltas.values()]
        shift = (min(xs) + max(xs)) * 0.5 if xs else 0.0
    else:
        shift = _dot(middle, left)
    front = (left[1] * up[2] - left[2] * up[1], left[2] * up[0] - left[0] * up[2], left[0] * up[1] - left[1] * up[0])
    return lambda p, d: ((_dot(p, left) - shift, _dot(p, up), _dot(p, front)),
                         (_dot(d, left), _dot(d, up), _dot(d, front)))


def _info(nodes):
    from . import facial_ai

    out = {}
    for bs in nodes:
        for name, meta in (facial_ai.morph_info(bs) or {}).items():
            if isinstance(meta, dict):
                out.setdefault(name, meta)
    return out


def readings(nodes):
    """[face_motion.Reading] for every morph of these blendShapes, same names joined."""
    nodes = [b for b in nodes if b and cmds.objExists(b)]
    info = _info(nodes)
    names = []
    for bs in nodes:
        names += [n for n in _weights(bs) if n not in names]
    key = (tuple(cmds.ls(nodes, uuid=True)), tuple(names), repr(sorted((n, repr(m)) for n, m in info.items())),
           tuple(cmds.getAttr(b + ".inputTarget", size=True) for b in nodes))
    if key in _cache:
        return _cache[key]
    read = {n: face_names.read(n, info.get(n, {}).get("jp", "")) for n in names}
    try:
        moves, skin, centre = _collect(nodes)
        turn = _frame(moves, skin, read, centre)
        points, deltas = {}, {n: {} for n in names}
        for n, found in moves.items():
            for v, (p, d) in found.items():
                points[v], deltas[n][v] = turn(p, d)
    except (RuntimeError, ValueError, TypeError) as exc:
        cmds.warning("Face morphs could not be measured, names are used instead: {}".format(exc))
        points, deltas = {}, {n: {} for n in names}
    got = face_motion.read_face(points, [(n, info.get(n, {}).get("jp", ""), info.get(n, {}).get("panel", 0), deltas[n])
                                         for n in names])
    if len(_cache) > 7:
        _cache.clear()
    _cache[key] = got
    return got


def forget():
    """Measure again next time, for example after a morph was sculpted."""
    _cache.clear()
