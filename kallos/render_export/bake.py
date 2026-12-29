# -*- coding: utf-8 -*-
"""The character as it moves, on a clean copy that a file format can hold.

read_motion : every bone and morph on every frame, and the meshes on a few frames to compare with
Copy        : new bones and meshes without the rig. The originals are only looked at.

Nothing of the scene is rewired, so locked, referenced and constrained characters work like any other, and a stop
halfway leaves nothing but the copy, which is deleted.
"""
import array
import contextlib
import math
import re

import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma
from maya import cmds

from ..i18n import T
from ..mocap import _Temporary, _shown

MARK = "b2cx_"
_XYZ = om.MEulerRotation.kXYZ
SIMULATED = ("nucleus", "hairSystem", "bulletRigidBodyShape", "bulletSolverShape", "rigidSolver", "bifrostGraphShape")


def leaf(node):
    """Name without groups and namespaces, in letters every program reads."""
    name = re.sub(r"[^A-Za-z0-9_]", "_", node.rsplit("|", 1)[-1].rsplit(":", 1)[-1])
    return name if re.match(r"[A-Za-z_]", name) else "_" + name


def single(name, used):
    out, n = name, 1
    while out.lower() in used:
        n += 1
        out = "{}_{}".format(name, n)
    used.add(out.lower())
    return out


def _dag(node):
    return om.MSelectionList().add(node).getDagPath(0)


def _node(node):
    return om.MSelectionList().add(node).getDependNode(0)


def _matrix_plug(node, attr="worldMatrix"):
    plug = om.MFnDependencyNode(_node(node)).findPlug(attr, False)
    return plug.elementByLogicalIndex(_dag(node).instanceNumber() if attr == "worldMatrix" else 0)


def _matrix(plug):
    return om.MFnMatrixData(plug.asMObject()).matrix()


def sized(m, size):
    """The place of a bone in a character that is `size` times as large. The bone itself gets no scale."""
    if size == 1.0:
        return m
    out = om.MMatrix(m)
    for k in (12, 13, 14):
        out[k] = m[k] * size
    return out


def upright(size=1.0):
    """Scene -> the axes and size both programs are told about: Y up, centimetres. Scenes can also have Z up."""
    if cmds.upAxis(q=True, axis=True) == "y":
        return _larger(size)
    return om.MMatrix([size, 0, 0, 0, 0, 0, -size, 0, 0, size, 0, 0, 0, 0, 0, 1])


@contextlib.contextmanager
def plain_units():
    """Centimetres and degrees for a moment: commands speak the units of the scene, files and matrices do not."""
    was = cmds.currentUnit(q=True, linear=True), cmds.currentUnit(q=True, angle=True)
    try:
        if was != ("cm", "deg"):
            cmds.currentUnit(linear="cm", angle="deg")
        yield
    finally:
        if was != ("cm", "deg"):
            cmds.currentUnit(linear=was[0], angle=was[1])


def _larger(size):
    return om.MMatrix([size, 0, 0, 0, 0, size, 0, 0, 0, 0, size, 0, 0, 0, 0, 1])


# -- what belongs to the character ---------------------------------------------------------------------
class Part(object):
    """One visible mesh."""

    def __init__(self, shape):
        self.shape = shape
        self.top = shape.rsplit("|", 1)[0]
        self.name = leaf(self.top)
        history = cmds.listHistory(shape, pruneDagObjects=True) or []
        skins = [n for n in history if cmds.nodeType(n) == "skinCluster"]
        self.skin = skins[0] if skins else None
        self.more_skins = len(skins) > 1
        self.blends = [n for n in history if cmds.nodeType(n) == "blendShape"]
        self.bones = [p.fullPathName() for p in oma.MFnSkinCluster(_node(self.skin)).influenceObjects()] if self.skin else []
        self.side = "both" if cmds.getAttr(shape + ".doubleSided") else "front"
        # Inside out in the copy: a mirrored mesh, or one that shows the other side on purpose. The copy is turned around.
        self.turned = _matrix(_matrix_plug(self.top)).det3x3() < 0
        if self.side == "front" and cmds.getAttr(shape + ".opposite"):
            self.turned = not self.turned
        self.points = {}  # frame: where the vertices are
        self.morphs = []  # (name, weight plug, blendShape, index)


def parts_of(tops):
    """The visible meshes below these transforms, each with a name of its own."""
    out, used, hidden = [], set(), []
    for top in sorted(set(cmds.ls(tops, long=True))):
        for shape in cmds.listRelatives(top, shapes=True, noIntermediate=True, fullPath=True, type="mesh") or []:
            if not cmds.polyEvaluate(shape, face=True):
                continue
            if not _shown(top) or not cmds.getAttr(shape + ".visibility"):
                hidden.append(leaf(top))
                continue
            part = Part(shape)
            part.name = single(part.name, used)
            out.append(part)
    return out, hidden


def layered(mesh):
    """Faces that lie exactly on another one with the opposite direction, like the lining of a coat.

    Seen from both sides it would be left to chance which of the two shows, so each gets only its own side."""
    points = [(round(p[0], 4), round(p[1], 4), round(p[2], 4)) for p in mesh.getPoints()]
    counts, corners = mesh.getVertices()
    at, there = 0, {}
    for i, n in enumerate(counts):
        there.setdefault(frozenset(points[v] for v in corners[at:at + n]), []).append(i)
        at += n
    out = set()
    for same in there.values():
        if len(same) > 1:
            way = [mesh.getPolygonNormal(i) for i in same]
            out.update(i for k, i in enumerate(same) if any(way[k] * w < -0.5 for w in way))
    return out


# -- the motion ------------------------------------------------------------------------------------------
@contextlib.contextmanager
def stepping():
    """Go through time without drawing, and come back."""
    from ..mocap import _stepping

    with _stepping():
        yield


def split(m):
    """(translation, quaternion, scale) of a matrix; the shear is left out."""
    t = om.MTransformationMatrix(m)
    return t.translation(om.MSpace.kTransform), t.rotation(asQuaternion=True), t.scale(om.MSpace.kTransform)


def join(t, q, s):
    out = om.MTransformationMatrix()
    out.setTranslation(om.MVector(t), om.MSpace.kTransform)
    out.setRotation(q)
    out.setScale(s, om.MSpace.kTransform)
    return out.asMatrix()


def _over(a, b):
    return a / b if abs(b) > 1e-7 else a


def solid(m):
    """A matrix that can be turned around: things hidden with size 0 get a very small one."""
    rows = [om.MVector(m[i], m[i + 1], m[i + 2]) for i in (0, 4, 8)]
    flat = [i for i in range(3) if rows[i].length() < 1e-5]
    if not flat:
        return m
    for i in flat:
        a, b = rows[(i + 1) % 3], rows[(i + 2) % 3]
        way = a ^ b
        if way.length() < 1e-12:
            other = a if a.length() > b.length() else b
            way = min((other ^ axis for axis in (om.MVector.kXaxisVector, om.MVector.kYaxisVector, om.MVector.kZaxisVector)),
                      key=lambda v: -v.length()) if other.length() > 1e-9 else [
                          om.MVector.kXaxisVector, om.MVector.kYaxisVector, om.MVector.kZaxisVector][i]
        rows[i] = om.MVector(way).normal() * 1e-5
    out = []
    for i, r in enumerate(rows):
        out += [r.x, r.y, r.z, 0.0]
    return om.MMatrix(out + [m[12], m[13], m[14], 1.0])


def rigid(m):
    """The same place and direction without any size."""
    x = om.MVector(m[0], m[1], m[2]).normal()
    y = om.MVector(m[4], m[5], m[6])
    y = (y - x * (x * y)).normal()
    z = x ^ y
    return om.MMatrix([x.x, x.y, x.z, 0, y.x, y.y, y.z, 0, z.x, z.y, z.z, 0, m[12], m[13], m[14], 1])


class Bones(object):
    """The bones with their parents, and how a program puts a parent and a child together.

    Blender multiplies matrices. Unreal keeps place, turn and size apart and multiplies the sizes axis by axis, which is
    something else as soon as a parent is stretched. The values are chosen so that every bone still ends where it is in Maya.
    """

    def __init__(self, joints, unreal):
        self.unreal = unreal
        self.nodes = sorted(joints, key=lambda j: (j.count("|"), j))
        inside, self.parent = {n: i for i, n in enumerate(self.nodes)}, []
        for n in self.nodes:
            up = n.rpartition("|")[0]
            while up and up not in inside:
                up = up.rpartition("|")[0]
            self.parent.append(inside.get(up, -1))
        used = set()
        self.names = [single(leaf(n), used) for n in self.nodes]
        self.used = used
        self.plain = None  # what each bone is multiplied with, so that it has size 1 where the mesh is bound

    def add(self, node, name, parent):
        """A bone for something that is no joint: a prop without skin."""
        self.nodes.append(node)
        self.names.append(single(name, self.used))
        self.parent.append(parent)
        return len(self.nodes) - 1

    def one_root(self):
        """Unreal takes a single root only."""
        if self.parent.count(-1) < 2:
            return
        self.nodes.insert(0, None)
        self.names.insert(0, single("root", self.used))
        self.parent = [-1] + [p + 1 for p in self.parent]

    def set_rest(self, parts, start, size):
        """Where the bones are bound. The files know no size there, so it moves from the bones into the mesh."""
        self.raw = rest_pose(parts, self, start, size)
        ends = [rigid(m) for m in self.raw]
        self.plain = [e * m.inverse() for e, m in zip(ends, self.raw)]
        self.plain = [None if k.isEquivalent(om.MMatrix(), 1e-9) else k for k in self.plain]
        self.rest = [m if k is None else e for m, e, k in zip(self.raw, ends, self.plain)]
        self.rest = self.local(self.rest)[1]

    def sizeless(self, worlds):
        return [m if k is None else k * m for m, k in zip(worlds, self.plain)]

    def local(self, worlds):
        """([(place, turn, size)] below the parent, [world matrix that comes out of it])."""
        rows, ends, state = [], [], []
        for w, p in zip(worlds, self.parent):
            if self.unreal:
                t, q, s = split(w)
                if p < 0:
                    row = (t, q, s)
                else:
                    pt, pq, ps = state[p]
                    d = (t - pt).rotateBy(pq.inverse())
                    row = (om.MVector(*[_over(d[k], ps[k]) for k in range(3)]), q * pq.inverse(),
                           [_over(s[k], ps[k]) for k in range(3)])
                state.append((t, q, s))
                ends.append(join(t, q, s))
            else:
                row = split(w if p < 0 else w * ends[p].inverse())
                ends.append(join(*row) if p < 0 else join(*row) * ends[p])
            rows.append(row)
        return rows, ends


class Motion(object):
    def __init__(self, bones, first, last):
        self.bones, self.first, self.last = bones, first, last
        self.rows = [array.array("d") for _ in bones.nodes]  # ten numbers per frame
        self.morphs = {}   # weight plug: values
        self.worlds = {}   # frame to compare: matrices that the file can hold
        self.shear, self.worst = 0.0, None
        self.cameras = {}


def _frames_to_compare(first, last, count=7):
    n = last - first
    return sorted({first + int(round(n * i / float(count - 1))) for i in range(count)}) if n else [first]


def read_motion(parts, bones, first, last, camera=None, tell=None, exact=False, size=1.0):
    """Go through the frames once. `exact`: only the camera is wanted, the meshes go to a point cache."""
    bones.plain = None
    motion, tell = Motion(bones, first, last), tell or (lambda pct, msg: None)
    plugs = [None if n is None else _matrix_plug(n) for n in bones.nodes]
    weights = {}
    for part in parts:
        for _, plug, blend, _ in part.morphs:
            if plug not in weights:
                sel = om.MSelectionList().add(plug)
                sel.add(blend + ".envelope")
                weights[plug] = (sel.getPlug(0), sel.getPlug(1))
                motion.morphs[plug] = array.array("d")
    dags = [_dag(p.shape) for p in parts]
    look = _frames_to_compare(first, last)
    unit = om.MMatrix()

    def worlds():
        now = [unit if p is None else solid(sized(_matrix(p), size)) for p in plugs]
        if bones.plain is None:
            bones.set_rest(parts, now, size)
        return bones.sizeless(now)

    def compare(frame, ends):
        for part, dag in zip(parts, dags):
            part.points[frame] = om.MFnMesh(dag).getPoints(om.MSpace.kWorld)
        motion.worlds[frame] = ends

    with stepping():
        for frame in lead_in(first):
            cmds.currentTime(frame, update=True)
        for i, frame in enumerate([first] + list(range(first, last + 1))):  # the first twice: nothing is left over from before
            cmds.currentTime(frame, update=True)
            if not i:
                continue
            now = [] if exact else worlds()
            if camera:
                _look_through(camera, motion, size)
            if not exact:
                rows, ends = bones.local(now)
                for store, (t, q, s) in zip(motion.rows, rows):
                    store.extend((t[0], t[1], t[2], q[0], q[1], q[2], q[3], s[0], s[1], s[2]))
                off = max([max(abs(a[k] - b[k]) for k in range(11)) for a, b in zip(now, ends)] or [0.0])
                if off > motion.shear:
                    motion.shear, motion.worst = off, frame
                for plug, (value, envelope) in weights.items():
                    motion.morphs[plug].append(value.asDouble() * envelope.asDouble())
                if frame in look:
                    compare(frame, ends)
            if not i % 20:
                tell(5 + int(40.0 * i / (last - first + 1)), T("Reading the motion"))
        if motion.shear > 1e-4 and motion.worst not in motion.worlds:
            cmds.currentTime(motion.worst, update=True)
            compare(motion.worst, bones.local(worlds())[1])
    return motion


def lead_in(first):
    """Frames a simulation has to run through before the first one."""
    known = set(cmds.allNodeTypes())
    kinds = [k for k in SIMULATED if k in known]
    if not kinds or not cmds.ls(type=kinds):
        return []
    start = cmds.playbackOptions(q=True, animationStartTime=True)
    for n in cmds.ls(type="nucleus") or [] if "nucleus" in known else []:
        start = min(start, cmds.getAttr(n + ".startFrame"))
    return list(range(int(math.floor(start)), first)) if start < first else []


def _look_through(shape, motion, size):
    row = motion.cameras.setdefault("frames", [])
    top = cmds.listRelatives(shape, parent=True, fullPath=True)[0]
    row.append({"matrix": list(sized(_matrix(_matrix_plug(top)), size) * upright()), "focal": cmds.getAttr(shape + ".focalLength"),
                "shift": [cmds.getAttr(shape + ".horizontalFilmOffset"), cmds.getAttr(shape + ".verticalFilmOffset")],
                "focus": cmds.getAttr(shape + ".focusDistance") * size, "fstop": cmds.getAttr(shape + ".fStop")})
    if "film" not in motion.cameras:
        motion.cameras.update(
            film=[cmds.getAttr(shape + ".horizontalFilmAperture") * 25.4, cmds.getAttr(shape + ".verticalFilmAperture") * 25.4],
            fit=cmds.getAttr(shape + ".filmFit"), near=cmds.getAttr(shape + ".nearClipPlane") * size,
            far=cmds.getAttr(shape + ".farClipPlane") * size, dof=bool(cmds.getAttr(shape + ".depthOfField")),
            ortho=bool(cmds.getAttr(shape + ".orthographic")), name=leaf(top),
            size=[cmds.getAttr("defaultResolution.width"), cmds.getAttr("defaultResolution.height")],
            pixel=cmds.getAttr("defaultResolution.pixelAspect"))


# -- morphs ---------------------------------------------------------------------------------------------
def find_morphs(part):
    """Fill part.morphs with the targets that move this mesh."""
    used = set()
    for blend in part.blends:
        slot = _slot(blend, part.shape)
        if slot is None:
            continue
        for i in cmds.getAttr(blend + ".weight", multiIndices=True) or []:
            if not cmds.objExists("{}.inputTarget[{}].inputTargetGroup[{}]".format(blend, slot, i)):
                continue
            plug = "{}.weight[{}]".format(blend, i)
            name = cmds.aliasAttr(plug, q=True) or "{}_{}".format(leaf(blend), i)
            part.morphs.append((single(leaf(name), used), plug, blend, (slot, i)))


def _slot(blend, shape):
    shapes = cmds.ls(cmds.blendShape(blend, q=True, geometry=True) or [], long=True)
    places = cmds.blendShape(blend, q=True, geometryIndices=True) or []
    if shape in shapes and len(shapes) == len(places):
        return places[shapes.index(shape)]
    return places[0] if len(places) == 1 else None


def _child(plug, node, name):
    return plug.child(node.attribute(name))


def morph_moves(part, morph, count):
    """({vertex: (x, y, z)}) of a target at full weight."""
    _, _, blend, (slot, index) = morph
    fn = om.MFnDependencyNode(_node(blend))
    target = fn.findPlug("inputTarget", False).elementByLogicalIndex(slot)
    group = _child(target, fn, "inputTargetGroup").elementByLogicalIndex(index)
    items = _child(group, fn, "inputTargetItem")
    if 6000 not in items.getExistingArrayAttributeIndices():
        return {}
    item = items.elementByLogicalIndex(6000)
    moves, live = {}, _child(item, fn, "inputGeomTarget")
    if live.isDestination:
        base = om.MFnMesh(_child(_input(fn, slot), fn, "inputGeometry").asMObject()).getPoints()
        shape = om.MFnMesh(live.asMObject()).getPoints()
        for i in range(min(len(base), len(shape), count)):
            d = shape[i] - base[i]
            if d.length() > 1e-7:
                moves[i] = (d[0], d[1], d[2])
    else:
        try:
            held = _child(item, fn, "inputPointsTarget").asMObject()  # keeps the memory the points stand in
            points = om.MPointArray()
            om.MFnPointArrayData(held).copyTo(points)
            comps = om.MFnComponentListData(_child(item, fn, "inputComponentsTarget").asMObject())
        except (RuntimeError, ValueError):  # a target without any move
            return {}
        ids = []
        for i in range(comps.length()):
            ids.extend(om.MFnSingleIndexedComponent(comps.get(i)).getElements())
        for i, p in zip(ids, points):
            if i < count and (abs(p[0]) > 1e-9 or abs(p[1]) > 1e-9 or abs(p[2]) > 1e-9):
                moves[i] = (p[0], p[1], p[2])
    for painted in (_child(target, fn, "baseWeights"), _child(group, fn, "targetWeights")):
        for k in painted.getExistingArrayAttributeIndices():
            if k in moves:
                w = painted.elementByLogicalIndex(k).asFloat()
                if abs(w - 1.0) > 1e-6:
                    moves[k] = tuple(v * w for v in moves[k])
    return moves


def _input(fn, slot):
    return fn.findPlug("input", False).elementByLogicalIndex(slot)


# -- the copy ---------------------------------------------------------------------------------------------
class Copy(object):
    """Clean bones and meshes. `renames`: names in the scene -> names for the file."""

    def __init__(self, name, size=1.0):
        self.name, self.size, self.temp, self.renames = name, size, _Temporary(), {}
        self.meshes, self.tops, self.looks = [], [], {}
        self.worn = {}  # shading group of the copy: [(mesh, faces)]

    def add(self, nodes):
        self.temp.add(nodes)

    def delete(self):
        self.temp.delete()

    # -- materials
    def look(self, group, side, describe):
        """The shading group of the copy for a shading group of the scene."""
        key = (group, side)
        if key not in self.looks:
            shader, name, picture = describe(group, side)
            node = cmds.shadingNode("lambert", asShader=True, skipSelect=True, name=MARK + name)
            own = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=name)
            cmds.connectAttr(node + ".outColor", own + ".surfaceShader")
            self.add([node, own])
            info = cmds.listConnections(own, type="materialInfo") or []
            self.add(info) if info else None
            if picture:
                tex = cmds.shadingNode("file", asTexture=True, skipSelect=True, isColorManaged=True, name=MARK + name + "_tex")
                cmds.setAttr(tex + ".fileTextureName", picture.replace("\\", "/"), type="string")
                cmds.connectAttr(tex + ".outColor", node + ".color")
                self.add([tex])
            else:
                cmds.setAttr(node + ".color", *[min(1.0, max(0.0, v)) for v in shader["color"]], type="double3")
            self.renames[node], self.looks[key] = name, own
            shader["group"] = cmds.ls(own)[0]  # Alembic knows materials by the name of this one
        return self.looks[key]

    def dress(self, part, shape, describe, faces_too=False, pieces=None):
        """Give the copy of a mesh the materials of the mesh. `faces_too`: name the faces even when all have the same one;
        Alembic forgets the material otherwise. `pieces`: {face of the mesh: its faces in the copy} for those that were cut."""
        dag = _dag(part.shape)
        mesh = om.MFnMesh(dag)
        groups, faces = mesh.getConnectedShaders(dag.instanceNumber())
        names = [om.MFnDependencyNode(g).name() for g in groups]
        two = layered(mesh) if part.side == "both" else ()
        used = {}
        for i, k in enumerate(faces):
            used.setdefault((names[k] if k >= 0 else None, "front" if i in two else part.side), []).append(i)
        target = _dag(shape)
        for (group, side), ids in used.items():
            own = self.look(group, side, describe)
            self.worn.setdefault(own, []).append((part.shape, ids))
            if len(used) == 1 and not faces_too:
                cmds.sets(shape, edit=True, forceElement=own)
                continue
            comp = om.MFnSingleIndexedComponent()
            piece = comp.create(om.MFn.kMeshPolygonComponent)
            comp.addElements([n for i in ids for n in pieces[i]] if pieces else ids)
            cmds.sets(om.MSelectionList().add((target, piece)).getSelectionStrings(), edit=True, forceElement=own)
        return sorted({self.looks[key] for key in used})

    # -- for a point cache
    def follow(self, part, describe, small_faces=False):
        """A mesh that shows the original at every time, in world space. `small_faces`: triangles and quads only."""
        if not self.tops:  # below a group the names are free, whatever else is in the scene
            self.tops = cmds.ls(cmds.createNode("transform", name=MARK + "cache", skipSelect=True), long=True)
            self.add(self.tops)
        top = cmds.ls(cmds.createNode("transform", name=part.name, parent=self.tops[0], skipSelect=True), long=True)[0]
        shape = cmds.ls(cmds.createNode("mesh", name=part.name + "Shape", parent=top, skipSelect=True), long=True)[0]
        # worldMesh would be shorter, but its points are those of the shape, with the place written next to them
        there = cmds.createNode("multMatrix", skipSelect=True)
        moved = cmds.createNode("transformGeometry", skipSelect=True)
        self.add([there, moved])
        cmds.connectAttr("{}.worldMatrix[{}]".format(part.shape, _dag(part.shape).instanceNumber()), there + ".matrixIn[0]")
        cmds.setAttr(there + ".matrixIn[1]", *list(upright(self.size)), type="matrix")
        cmds.connectAttr(there + ".matrixSum", moved + ".transform")
        cmds.connectAttr(part.shape + ".outMesh", moved + ".inputGeometry")
        source = moved + ".outputGeometry"
        cmds.connectAttr(source, shape + ".inMesh")
        cmds.polyEvaluate(shape, vertex=True)
        if part.turned == _same_way(shape, part.shape):
            cmds.disconnectAttr(source, shape + ".inMesh")
            around = cmds.createNode("polyNormal", skipSelect=True)
            self.add([around])
            cmds.setAttr(around + ".normalMode", 0)
            cmds.setAttr(around + ".userNormalMode", 1)
            cmds.setAttr(around + ".inputComponents", 1, "f[*]", type="componentList")
            cmds.connectAttr(source, around + ".inputPolymesh")
            source = around + ".output"
            cmds.connectAttr(source, shape + ".inMesh")
        pieces, big = None, []
        if small_faces:
            corners = om.MFnMesh(_dag(part.shape)).getVertices()[0]
            big = [i for i, n in enumerate(corners) if n > 4]
        if big:
            cut = cmds.createNode("polyTriangulate", skipSelect=True)
            self.add([cut])
            cmds.setAttr(cut + ".inputComponents", len(big), *["f[{}]".format(i) for i in big], type="componentList")
            cmds.disconnectAttr(source, shape + ".inMesh")
            cmds.connectAttr(source, cut + ".inputPolymesh")
            cmds.connectAttr(cut + ".output", shape + ".inMesh")
            cmds.polyEvaluate(shape, vertex=True)
            pieces = _pieces(shape, part.shape, big)
        cmds.polyEvaluate(shape, vertex=True)
        self.dress(part, shape, describe, True, pieces)
        self.meshes.append(top)

    # -- for bones
    def skeleton(self, bones, rest):
        self.joints = []
        for i, name in enumerate(bones.names):
            p = bones.parent[i]
            node = cmds.createNode("joint", name=MARK + name if p < 0 else name, skipSelect=True,
                                   **({} if p < 0 else {"parent": self.joints[p]}))
            node = cmds.ls(node, long=True)[0]
            if p < 0:
                self.add([node])
                self.tops.append(node)
                self.renames[node.strip("|")] = name
            cmds.setAttr(node + ".segmentScaleCompensate", 0)
            self.joints.append(node)
        for node, (t, q, s) in zip(self.joints, bones.local(rest)[0]):
            e = q.asEulerRotation()
            for attr, v in (("t", t), ("r", [math.degrees(a) for a in (e.x, e.y, e.z)]), ("s", s)):
                cmds.setAttr(node + "." + attr, *v)

    def wear(self, part, bones, rest, own, describe):
        """The mesh as it was bound, on the bones of the copy."""
        top = cmds.createNode("transform", name=MARK + part.name, skipSelect=True)
        top = cmds.ls(top, long=True)[0]
        self.add([top])
        shown = om.MFnMesh(_dag(part.shape))
        source, place = _bound_mesh(part, shown.numVertices)
        fn = om.MFnMesh()
        fn.copy(source, _node(top))
        fn.setName(MARK + part.name + "Shape")
        shape = cmds.listRelatives(top, shapes=True, fullPath=True)[0]
        if own is not None:  # a prop: its bone stands where the mesh stands
            place = _larger(self.size) * bones.raw[own]
        else:
            place = place * _larger(self.size)
        if not place.isEquivalent(om.MMatrix(), 1e-9):
            cmds.xform(top, matrix=list(place))
            cmds.makeIdentity(top, apply=True, translate=True, rotate=True, scale=True, normal=0, preserveNormals=True)
        if part.turned == _same_way(shape, part.shape):
            cmds.polyNormal(shape, normalMode=0, userNormalMode=1, constructionHistory=False)
        self.dress(part, shape, describe)
        self._morphs(part, shape, place, shown.numVertices)
        self._skin(part, shape, bones, rest, own, shown.numVertices)
        self.meshes.append(top)
        self.renames[top.strip("|")] = part.name
        part.copy = cmds.listRelatives(top, shapes=True, noIntermediate=True, fullPath=True)[0]

    def _morphs(self, part, shape, place, count):
        turn = om.MMatrix([place[i] if i % 4 < 3 and i < 12 else float(i == 15) for i in range(16)])
        same = turn.isEquivalent(om.MMatrix(), 1e-9)
        found = []
        for morph in part.morphs:
            moves = morph_moves(part, morph, count)
            if moves:
                found.append((morph, moves))
        part.morphs = [m for m, _ in found]
        part.copy_blend = None
        if not found:
            return
        blend = cmds.blendShape(shape, name=MARK + part.name + "_morphs", origin="local")[0]
        self.add([blend])
        fn = om.MFnDependencyNode(_node(blend))
        groups = _child(fn.findPlug("inputTarget", False).elementByLogicalIndex(0), fn, "inputTargetGroup")
        for i, ((name, _, _, _), moves) in enumerate(found):
            ids, points = sorted(moves), om.MPointArray()
            for k in ids:
                v = om.MVector(*moves[k])
                points.append(om.MPoint(v if same else v * turn))
            comp = om.MFnSingleIndexedComponent()
            piece = comp.create(om.MFn.kMeshVertComponent)
            comp.addElements(ids)
            comps = om.MFnComponentListData()
            data = comps.create()
            comps.add(piece)
            item = _child(groups.elementByLogicalIndex(i), fn, "inputTargetItem").elementByLogicalIndex(6000)
            _child(item, fn, "inputPointsTarget").setMObject(om.MFnPointArrayData().create(points))
            _child(item, fn, "inputComponentsTarget").setMObject(data)
            cmds.setAttr("{}.weight[{}]".format(blend, i), 0.0)
            cmds.aliasAttr(name, "{}.weight[{}]".format(blend, i))
        part.copy_blend = blend

    def _skin(self, part, shape, bones, rest, own, count):
        where = {n: i for i, n in enumerate(bones.nodes)}
        ids = [own] if own is not None else [where[b] for b in part.bones]
        skin = cmds.deformer(shape, type="skinCluster", name=MARK + part.name + "_skin")[0]
        self.add([skin])
        part.copy_skin, part.copy_bones = skin, ids
        cmds.setAttr(skin + ".normalizeWeights", 0)
        cmds.setAttr(skin + ".skinningMethod", 0)
        for k, i in enumerate(ids):
            cmds.connectAttr(self.joints[i] + ".worldMatrix[0]", "{}.matrix[{}]".format(skin, k))
            cmds.setAttr("{}.bindPreMatrix[{}]".format(skin, k), *list(rest[i].inverse()), type="matrix")
        new = oma.MFnSkinCluster(_node(skin))
        target = _dag(cmds.listRelatives(shape.rsplit("|", 1)[0], shapes=True, noIntermediate=True, fullPath=True)[0])
        columns = om.MIntArray(list(range(len(ids))))
        old = oma.MFnSkinCluster(_node(part.skin)) if own is None else None
        source = _dag(part.shape)
        step = max(64, 2000000 // max(1, len(ids)))
        for start in range(0, count, step):
            some = list(range(start, min(count, start + step)))
            comp = om.MFnSingleIndexedComponent()
            piece = comp.create(om.MFn.kMeshVertComponent)
            comp.addElements(some)
            rows = old.getWeights(source, piece)[0] if old else om.MDoubleArray(len(some), 1.0)
            new.setWeights(target, piece, columns, rows, False)

    # -- is it the same?
    def compare(self, motion, parts):
        """Largest distance between the copy and the original on the frames that were kept, and its mesh and frame."""
        worst = (0.0, None, motion.first)
        for frame, worlds in sorted(motion.worlds.items()):
            for part in parts:
                for k, i in enumerate(part.copy_bones):
                    plug = "{}.matrix[{}]".format(part.copy_skin, k)
                    source = cmds.connectionInfo(plug, sourceFromDestination=True)
                    if source:
                        cmds.disconnectAttr(source, plug)
                    cmds.setAttr(plug, *list(worlds[i]), type="matrix")
                for i, (_, plug, _, _) in enumerate(part.morphs):
                    cmds.setAttr("{}.weight[{}]".format(part.copy_blend, i), motion.morphs[plug][frame - motion.first])
                here, there = om.MFnMesh(_dag(part.copy)).getPoints(om.MSpace.kWorld), part.points[frame]
                step = max(1, len(there) // 15000)
                for i in range(0, len(there), step):
                    d = here[i].distanceTo(there[i] * self.size)
                    if d > worst[0]:
                        worst = (d, part.name, frame)
        for part in parts:  # back on the bones
            for k, i in enumerate(part.copy_bones):
                cmds.connectAttr(self.joints[i] + ".worldMatrix[0]", "{}.matrix[{}]".format(part.copy_skin, k), force=True)
            for i in range(len(part.morphs)):
                cmds.setAttr("{}.weight[{}]".format(part.copy_blend, i), 0.0)
            part.points = {}
        return worst

    # -- keys
    def key(self, motion, parts, start, pace=1.0):
        """Set the keys. `start`: the first frame in the file. `pace`: how long a frame lasts there, in frames of the scene."""
        frames = motion.last - motion.first + 1
        unit = om.MTime.uiUnit()
        times = om.MTimeArray([om.MTime((start + i) * pace, unit) for i in range(frames)])
        for node, row in zip(self.joints, motion.rows):
            always = node in self.tops
            turns, last = [], None
            for i in range(frames):
                x, y, z, w = row[i * 10 + 3:i * 10 + 7]
                e = om.MQuaternion(x, y, z, w).asEulerRotation()
                last = e.closestSolution(last) if last is not None else e
                turns.append(last)
            for k, a in enumerate("XYZ"):
                self._curve(node + ".translate" + a, "animCurveTL", times, row[k::10], always)
                self._curve(node + ".rotate" + a, "animCurveTA", times, [t[k] for t in turns], always)
                self._curve(node + ".scale" + a, "animCurveTU", times, row[7 + k::10], always)
        for part in parts:
            for i, (_, plug, _, _) in enumerate(part.morphs):
                self._curve("{}.weight[{}]".format(part.copy_blend, i), "animCurveTU", times, motion.morphs[plug], False)

    def _curve(self, plug, kind, times, values, always):
        values = list(values)
        if not always and max(values) - min(values) < 1e-7:
            cmds.setAttr(plug, math.degrees(values[0]) if kind == "animCurveTA" else values[0])
            return
        node = cmds.createNode(kind, skipSelect=True)
        flat = oma.MFnAnimCurve.kTangentLinear
        oma.MFnAnimCurve(_node(node)).addKeys(times, values, flat, flat)
        cmds.connectAttr(node + ".output", plug, force=True)
        self.add([node])


def _pieces(copy, shape, big):
    """{face of the shape: faces of the copy}, after the big faces were cut into triangles."""
    a, b = om.MFnMesh(_dag(copy)), om.MFnMesh(_dag(shape))

    def faces(mesh):
        at, (counts, corners) = 0, mesh.getVertices()
        for n in counts:
            yield frozenset(corners[at:at + n])
            at += n

    cut, whole, out = set(big), {}, {}
    of_point = {}
    for i, f in enumerate(faces(b)):
        out[i] = []
        if i in cut:
            for v in f:
                of_point.setdefault(v, set()).add(i)
        else:
            whole.setdefault(f, []).append(i)
    for k, f in enumerate(faces(a)):
        same = whole.get(f)
        if same:
            out[same.pop(0)].append(k)
        else:
            out[min(set.intersection(*[of_point[v] for v in f]))].append(k)
    return out


def _same_way(copy, shape):
    """Do the corners go around in the same direction in both? Maya sometimes turns mirrored meshes by itself."""
    a, b = om.MFnMesh(_dag(copy)), om.MFnMesh(_dag(shape))
    for i in range(b.numPolygons):
        here, there = list(a.getPolygonVertices(i)), list(b.getPolygonVertices(i))
        if len(set(there)) == len(there) and there[0] in here:
            return here[(here.index(there[0]) + 1) % len(here)] == there[1]
    return True


def _bound_mesh(part, count):
    """(mesh before skin and morphs, its place when it was bound)."""
    if not part.skin:
        return om.MFnDependencyNode(_node(part.shape)).findPlug("outMesh", False).asMObject(), om.MMatrix()
    place = om.MMatrix(cmds.getAttr(part.skin + ".geomMatrix"))
    hits = cmds.deformableShape(part.shape, originalGeometry=True) or []
    for hit in [h for h in hits if h]:
        data = om.MSelectionList().add(hit).getPlug(0).asMObject()
        if om.MFnMesh(data).numVertices == count:
            return data, place
    for s in cmds.listRelatives(part.top, shapes=True, fullPath=True, type="mesh") or []:
        if cmds.getAttr(s + ".intermediateObject") and cmds.polyEvaluate(s, vertex=True) == count:
            return om.MFnDependencyNode(_node(s)).findPlug("outMesh", False).asMObject(), place
    raise RuntimeError(T("The mesh {} was changed after it was bound to the bones, so it cannot be sent with bones. Use "
                         "Exact shape (Alembic).").format(part.name))


def rest_pose(parts, bones, start, size=1.0):
    """World matrices of the bones where the meshes were bound to them. `start`: where they are in the first frame."""
    rest = [None] * len(bones.nodes)
    where = {n: i for i, n in enumerate(bones.nodes) if n}
    for part in parts:
        if part.skin:
            fn = oma.MFnSkinCluster(_node(part.skin))
            for path in fn.influenceObjects():
                i = where[path.fullPathName()]
                if rest[i] is None:
                    m = om.MMatrix(cmds.getAttr("{}.bindPreMatrix[{}]".format(part.skin, fn.indexForInfluenceObject(path))))
                    if abs(m.det4x4()) > 1e-12:
                        rest[i] = sized(m.inverse(), size)
    for i, p in enumerate(bones.parent):  # bones without skin keep their place below the parent
        if rest[i] is None:
            m = start[i] if p < 0 else start[i] * start[p].inverse() * rest[p]
            if min(om.MVector(m[k], m[k + 1], m[k + 2]).length() for k in (0, 4, 8)) < 1e-3:  # hidden with size 0 here
                m = om.MMatrix([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, m[12], m[13], m[14], 1])
            rest[i] = m
    return [solid(m) for m in rest]
