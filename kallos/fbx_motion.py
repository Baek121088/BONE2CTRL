# -*- coding: utf-8 -*-
"""Reads the skeleton and its motion straight out of a binary FBX file.

Importing a motion file into Maya would bring in its meshes, textures and materials, write a .fbm folder
next to it and change the frame rate and the timeline of the scene. Only the bones are needed, so
they are read from the file and the scene is not touched.
"""
import bisect
import struct
import zlib

import maya.api.OpenMaya as om

from .i18n import T

_MAGIC = b"Kaydara FBX Binary"
_SECOND = 46186158000.0  # FBX time units
_WANTED = {
    "GlobalSettings", "Properties70", "P", "Objects", "Model", "Deformer", "TransformLink", "Pose", "PoseNode", "Node",
    "Matrix", "AnimationStack", "AnimationLayer", "AnimationCurveNode", "AnimationCurve", "KeyTime", "KeyValueFloat",
    "KeyAttrFlags", "KeyAttrDataFloat", "KeyAttrRefCount", "Connections", "C",
}
_NUMBERS = {b"Y": struct.Struct("<h"), b"C": struct.Struct("<b"), b"I": struct.Struct("<i"),
            b"L": struct.Struct("<q"), b"F": struct.Struct("<f"), b"D": struct.Struct("<d")}
_ARRAYS = {b"f": "f", b"d": "d", b"l": "q", b"i": "i", b"b": "b"}
_ORDERS = (om.MEulerRotation.kXYZ, om.MEulerRotation.kXZY, om.MEulerRotation.kYZX,
           om.MEulerRotation.kYXZ, om.MEulerRotation.kZXY, om.MEulerRotation.kZYX)
_CONSTANT, _LINEAR, _CUBIC = 2, 4, 8


class Unreadable(RuntimeError):
    """The file cannot be used; the message says why."""


class _Array(object):
    __slots__ = ("raw", "kind", "count", "packed")

    def __init__(self, raw, kind, count, packed):
        self.raw, self.kind, self.count, self.packed = raw, kind, count, packed

    def values(self):
        raw = zlib.decompress(self.raw) if self.packed else self.raw
        return struct.unpack("<{}{}".format(self.count, _ARRAYS[self.kind]), raw)


def _parse(data):
    """(name, properties, children) of every node in _WANTED; everything else is skipped unread."""
    version = struct.unpack_from("<I", data, 23)[0]
    head = struct.Struct("<QQQB" if version >= 7500 else "<IIIB")

    def prop(p):
        kind = data[p:p + 1]
        p += 1
        if kind in _NUMBERS:
            s = _NUMBERS[kind]
            return s.unpack_from(data, p)[0], p + s.size
        if kind in (b"S", b"R"):
            n = struct.unpack_from("<I", data, p)[0]
            return data[p + 4:p + 4 + n], p + 4 + n
        if kind not in _ARRAYS:
            raise ValueError("property type {!r}".format(kind))
        count, packed, size = struct.unpack_from("<III", data, p)
        return _Array(data[p + 12:p + 12 + size], kind, count, packed), p + 12 + size

    def nodes(p, stop):
        out = []
        while p + head.size <= stop:
            end, count, size, length = head.unpack_from(data, p)
            if not end:
                break
            if end <= p or end > len(data):
                raise ValueError("node offset")
            q = p + head.size + length
            name = data[p + head.size:q].decode("ascii", "replace")
            if name in _WANTED:
                props, at = [], q
                for _ in range(count):
                    value, at = prop(at)
                    props.append(value)
                out.append((name, props, nodes(q + size, end)))
            p = end
        return out

    return nodes(27, len(data))


def _child(node, name):
    return next((c for c in node[2] if c[0] == name), None)


def _settings(node):
    """Properties70 as {name: value or list of values}."""
    out = {}
    block = _child(node, "Properties70")
    for p in block[2] if block else ():
        vals = p[1][4:]
        out[p[1][0].decode("utf-8", "replace")] = vals[0] if len(vals) == 1 else list(vals)
    return out


def _label(raw):
    return raw.split(b"\0")[0].decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)


_BAKED = 0.07  # seconds: keys this close together are frames, not poses set by hand


class _Curve(object):
    """One animated number over time (seconds)."""

    def __init__(self, node):
        def values(name):
            c = _child(node, name)
            return c[1][0].values() if c and isinstance(c[1][0], _Array) else ()

        self.t = [k / _SECOND for k in values("KeyTime")]
        self.v = values("KeyValueFloat")
        flags, data, runs = values("KeyAttrFlags"), values("KeyAttrDataFloat"), values("KeyAttrRefCount")
        if not self.t or len(self.t) != len(self.v):
            raise ValueError("curve")
        self.how, self.slopes = [], []
        for i, n in enumerate(runs):  # one entry describes n keys in a row
            d = data[i * 4:i * 4 + 2] if len(data) >= i * 4 + 2 else (0.0, 0.0)
            self.how.extend([flags[i]] * n)
            self.slopes.extend([d] * n)
        if len(self.how) != len(self.t):
            self.how, self.slopes = [_LINEAR] * len(self.t), [(0.0, 0.0)] * len(self.t)

    def at(self, sec):
        t, v = self.t, self.v
        if sec <= t[0]:
            return v[0]
        if sec >= t[-1]:
            return v[-1]
        i = bisect.bisect_right(t, sec) - 1
        span = t[i + 1] - t[i]
        x = (sec - t[i]) / span if span > 0 else 0.0
        if self.how[i] & _CONSTANT:
            return v[i]
        if not self.how[i] & _CUBIC or x < 1e-6:
            return v[i] + (v[i + 1] - v[i]) * x
        a, b = self.slopes[i][0] * span, self.slopes[i][1] * span
        x2, x3 = x * x, x * x * x
        return (v[i] * (2 * x3 - 3 * x2 + 1) + a * (x3 - 2 * x2 + x) + v[i + 1] * (3 * x2 - 2 * x3) + b * (x3 - x2))


def _matrix(translate=(0, 0, 0), rotate=None, scale=None, order=0):
    m = om.MMatrix()
    if scale is not None:
        m = om.MMatrix([scale[0], 0, 0, 0, 0, scale[1], 0, 0, 0, 0, scale[2], 0, 0, 0, 0, 1])
    if rotate is not None and any(rotate):
        r = [v * 0.017453292519943295 for v in rotate]
        m = m * om.MEulerRotation(r[0], r[1], r[2], _ORDERS[order]).asMatrix()
    return m * om.MMatrix([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, translate[0], translate[1], translate[2], 1])


class Bone(object):
    """One bone, or a plain parent above the bones."""

    def __init__(self, uid, node):
        self.uid, self.name, self.is_bone = uid, _label(node[1][1]), node[1][2] in (b"LimbNode", b"Limb", b"Root")
        self.parent, self.kids, self.curves, self.bind = None, [], {}, None
        p = _settings(node)

        def vec(name, default):
            v = p.get(name)
            return [float(x) for x in v[:3]] if isinstance(v, list) and len(v) >= 3 else list(default)

        self.base = {"T": vec("Lcl Translation", (0, 0, 0)), "R": vec("Lcl Rotation", (0, 0, 0)),
                     "S": vec("Lcl Scaling", (1, 1, 1))}
        order = p.get("RotationOrder", 0)
        active = bool(p.get("RotationActive", 0))  # without it the FBX format ignores order, pre and post rotation
        self.order = int(order) if active and isinstance(order, int) and 0 <= order < 6 else 0
        none = (0, 0, 0)
        self.pre = _matrix(rotate=vec("PreRotation", none)) if active else om.MMatrix()
        self.post = _matrix(rotate=vec("PostRotation", none)).inverse() if active else om.MMatrix()
        self.pivots = [vec(k, none) for k in ("ScalingPivot", "ScalingOffset", "RotationPivot", "RotationOffset")]
        self.plain = not any(any(v) for v in self.pivots)

    def local(self, sec=None):
        """Local matrix at a time, or as stored in the file without its motion."""
        v = {k: list(b) for k, b in self.base.items()}
        if sec is not None:
            for (kind, axis), curve in self.curves.items():
                v[kind][axis] = curve.at(sec)
        turn = (self._between(sec) if sec is not None else None) or _matrix(rotate=v["R"], order=self.order)
        turn = self.post * turn * self.pre
        if self.plain:
            return _matrix(scale=v["S"]) * turn * _matrix(v["T"])
        sp, so, rp, ro = self.pivots
        neg = lambda a: [-x for x in a]
        return (_matrix(neg(sp)) * _matrix(scale=v["S"]) * _matrix(sp) * _matrix(so) * _matrix(neg(rp))
                * turn * _matrix(rp) * _matrix(ro) * _matrix(v["T"]))


    def _between(self, sec):
        """The shortest turn between two frames of baked motion, or None.

        Going from one set of three angles to the next one by one makes a detour, which shows in fast arms when
        the scene has another frame rate than the file."""
        turns = [(axis, c) for (kind, axis), c in self.curves.items() if kind == "R"]
        if not turns:
            return None
        t = max((c.t for _, c in turns), key=len)
        i = bisect.bisect_right(t, sec) - 1
        if i < 0 or i + 1 >= len(t) or not 1e-5 < sec - t[i] < t[i + 1] - t[i] - 1e-5 or t[i + 1] - t[i] > _BAKED:
            return None
        ends = []
        for at in (t[i], t[i + 1]):
            r = list(self.base["R"])
            for axis, c in turns:
                r[axis] = c.at(at)
            ends.append(om.MTransformationMatrix(_matrix(rotate=r, order=self.order)).rotation(asQuaternion=True))
        part = (sec - t[i]) / (t[i + 1] - t[i])
        if any(c.how[max(0, bisect.bisect_right(c.t, sec) - 1)] & _CONSTANT for _, c in turns):
            return None
        return om.MQuaternion.slerp(ends[0], ends[1], part).asMatrix()


class Motion(object):
    """Skeleton and motion of one FBX file, in centimetres with Y up."""

    def __init__(self, path):
        with open(path, "rb") as f:
            data = f.read()
        if not data.startswith(_MAGIC):
            text = data[:400].lstrip().startswith(b";") or b"FBXHeaderExtension" in data[:4000]
            raise Unreadable(T("This FBX was saved as text (ASCII). Save it as a binary FBX and try again.") if text
                             else T("This file is not an FBX file."))
        try:
            self._load({n[0]: n for n in _parse(data)})
        except Unreadable:
            raise
        except (ValueError, IndexError, KeyError, TypeError, struct.error, zlib.error):
            raise Unreadable(T("The FBX file is damaged or incomplete."))

    def _load(self, top):
        objects = top["Objects"][2]
        self.nodes = {n[1][0]: Bone(n[1][0], n) for n in objects if n[0] == "Model"}
        curves = {n[1][0]: n for n in objects if n[0] == "AnimationCurve"}
        groups = {n[1][0] for n in objects if n[0] == "AnimationCurveNode"}
        layers = [n[1][0] for n in objects if n[0] == "AnimationLayer"]
        stacks = [n[1][0] for n in objects if n[0] == "AnimationStack"]
        links = [c[1] for c in top["Connections"][2] if c[0] == "C"] if "Connections" in top else []

        # A file can hold several takes: the first one with motion is read, and of it the base layer.
        layer_of, stack_of, target, cluster_bone = {}, {}, {}, {}
        for c in links:
            kind, src, dst = c[0], c[1], c[2]
            if kind == b"OO":
                if src in self.nodes and dst in self.nodes:
                    self.nodes[src].parent = self.nodes[dst]
                    self.nodes[dst].kids.append(self.nodes[src])
                elif src in groups and dst in layers:
                    layer_of[src] = dst
                elif src in layers and dst in stacks:
                    stack_of[src] = dst
                elif src in self.nodes:
                    cluster_bone[dst] = self.nodes[src]
            elif kind == b"OP" and src in groups and dst in self.nodes:
                name = {b"Lcl Translation": "T", b"Lcl Rotation": "R", b"Lcl Scaling": "S"}.get(c[3])
                if name:
                    target[src] = (self.nodes[dst], name)
        used = [ly for st in stacks for ly in layers if stack_of.get(ly) == st] or layers
        with_motion = [ly for ly in used if any(layer_of.get(g) == ly for g in target)]
        self.layer = with_motion[0] if with_motion else None
        self.more_layers = len(with_motion) > 1
        for c in links:
            if c[0] == b"OP" and c[1] in curves and c[2] in target and layer_of.get(c[2], self.layer) == self.layer:
                axis = {b"d|X": 0, b"d|Y": 1, b"d|Z": 2}.get(c[3])
                if axis is not None:
                    bone, name = target[c[2]]
                    bone.curves[(name, axis)] = _Curve(curves[c[1]])

        for n in objects:  # where the bones were when the mesh was bound
            if n[0] == "Deformer" and n[1][0] in cluster_bone:
                link = _child(n, "TransformLink")
                if link:
                    cluster_bone[n[1][0]].bind = om.MMatrix(link[1][0].values())

        self.bones = [b for b in self.nodes.values() if b.is_bone]
        if not self.bones:
            raise Unreadable(T("There are no bones in this file."))
        times = [t for b in self.nodes.values() for c in b.curves.values() for t in (c.t[0], c.t[-1])]
        self.start, self.end = (min(times), max(times)) if times else (0.0, 0.0)
        self.animated = [b for b in self.nodes.values() if b.curves]

        gs = _settings(top["GlobalSettings"]) if "GlobalSettings" in top else {}
        up, usign = int(gs.get("UpAxis", 1)), int(gs.get("UpAxisSign", 1))
        front, fsign = int(gs.get("FrontAxis", 2)), int(gs.get("FrontAxisSign", 1))
        unit = float(gs.get("UnitScaleFactor", 1.0)) or 1.0
        x, y, z = [0.0] * 3, [0.0] * 3, [0.0] * 3
        y[up], z[front] = float(usign), float(fsign)
        x = [y[1] * z[2] - y[2] * z[1], y[2] * z[0] - y[0] * z[2], y[0] * z[1] - y[1] * z[0]]
        self.to_scene = om.MMatrix([x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, 0, 0, 0, 1]
                                   ) * _matrix(scale=(unit,) * 3)

    @property
    def seconds(self):
        return self.end - self.start

    def world(self, bones, sec=None):
        """{bone: world matrix} at a time (seconds), or in the pose stored without motion."""
        done = {}

        def of(b):
            if b not in done:
                done[b] = b.local(sec) * (of(b.parent) if b.parent else self.to_scene)
            return done[b]

        return {b: of(b) for b in bones}

    def rest(self, bones):
        """{bone: world matrix} before any motion: as bound to the mesh, otherwise as stored in the file."""
        stored = self.world(bones)
        if any(b.bind is None for b in bones):
            return stored
        return {b: b.bind * self.to_scene for b in bones}


# -- other names in a finished file -------------------------------------------------------------
def bone_paths(path):
    """{names from the top of the file down to the bone: id} of every bone."""
    out = {}
    for b in Motion(path).bones:
        names, n = [], b
        while n:
            names.insert(0, n.name)
            n = n.parent
        out[tuple(names)] = b.uid
    return out


def rename_bones(source, target, names):
    """Copy a binary FBX with other names for some bones: {id: new name}.

    The scene the file came from keeps its names, which its rig and its other files rely on.
    """
    _rename(source, target, lambda uid, _old: names.get(uid), (b"Model",))


def rename_objects(source, target, names):
    """Copy a binary FBX with other names for nodes and materials: {old name: new name}."""
    _rename(source, target, lambda _uid, old: names.get(old), (b"Model", b"Material"))


def _rename(source, target, new_name, kinds):
    with open(source, "rb") as f:
        data = f.read()
    version = struct.unpack_from("<I", data, 23)[0]
    head = struct.Struct("<QQQB" if version >= 7500 else "<IIIB")
    empty = b"\0" * head.size
    out, moved = [data[:27]], 0  # `moved`: how much later everything stands by now

    def node(p, inside):
        """Copy the node at p. Returns where the next one starts."""
        nonlocal moved
        end, count, size, length = head.unpack_from(data, p)
        body = p + head.size + length
        name = data[p + head.size:body]
        slot, first = len(out), moved
        out.append(None)
        if name == b"Objects" and not inside:
            q = body + size
            out.append(data[p + head.size:q])
            while q < end and data[q:q + head.size] != empty:
                q = node(q, True)
            out.append(data[q:end])
        elif name in kinds and inside:
            # type letter and id, then type letter and name
            wanted = None
            if data[body:body + 1] == b"L" and data[body + 9:body + 10] == b"S":
                old = struct.unpack_from("<I", data, body + 10)[0]
                was, _, kind = data[body + 14:body + 14 + old].partition(b"\0")
                wanted = new_name(struct.unpack_from("<q", data, body + 1)[0], was.decode("utf-8", "replace"))
            if wanted:
                new = wanted.encode("utf-8") + b"\0" + kind
                out.append(data[p + head.size:body + 10] + struct.pack("<I", len(new)) + new
                           + data[body + 14 + old:body + size])
                moved += len(new) - old
                size += len(new) - old
                grown = moved - first
                _shift(data, body + size - grown, end, head, moved, out)
            else:
                _shift(data, p + head.size, end, head, moved, out, name=length + size)
        else:
            _shift(data, p + head.size, end, head, moved, out, name=length + size)
        out[slot] = head.pack(end + moved, count, size, length)
        return end

    p = 27
    while data[p:p + head.size] != empty:
        p = node(p, False)
    out.append(empty)
    p += head.size
    # footer: 16 bytes id, zeros up to the next multiple of 16, then 144 bytes
    out.append(data[p:p + 16])
    here = p + 16 + moved
    out.append(b"\0" * (16 - here % 16))
    out.append(data[-144:])
    with open(target, "wb") as f:
        f.write(b"".join(out))


def _shift(data, p, end, head, by, out, name=0):
    """Copy what follows a node header; the nodes inside point to positions `by` bytes later."""
    if name:
        out.append(data[p:p + name])
        p += name
    empty = b"\0" * head.size
    while p < end:
        if data[p:p + head.size] == empty:
            out.append(data[p:end])
            return
        stop, count, size, length = head.unpack_from(data, p)
        out.append(head.pack(stop + by, count, size, length))
        _shift(data, p + head.size, stop, head, by, out, name=length + size)
        p = stop
