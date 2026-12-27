# -*- coding: utf-8 -*-
"""Math, DAG, naming, and NURBS curve helpers for Rigging Toolbox."""

import functools
import math

from maya import cmds

EPS = 1e-5

IDENT4 = [
    [1.0, 0.0, 0.0, 0.0],
    [0.0, 1.0, 0.0, 0.0],
    [0.0, 0.0, 1.0, 0.0],
    [0.0, 0.0, 0.0, 1.0],
]
IDENT3 = [
    [1.0, 0.0, 0.0],
    [0.0, 1.0, 0.0],
    [0.0, 0.0, 1.0],
]


# ---------------------------------------------------------------------------
# Vector & Matrix Helpers (Maya row-vector convention: world = local * parent)
# ---------------------------------------------------------------------------
def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def add(a, b):
    return [a[0] + b[0], a[1] + b[1], a[2] + b[2]]


def sub(a, b):
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]]


def mul_s(a, s):
    return [a[0] * s, a[1] * s, a[2] * s]


def vlen(a):
    return math.sqrt(dot(a, a))


def norm(a):
    n = vlen(a)
    if n < 1e-12:
        return [1.0, 0.0, 0.0]
    return [a[0] / n, a[1] / n, a[2] / n]


def dist(a, b):
    return vlen(sub(a, b))


def rows(m16):
    return [list(m16[i * 4 : i * 4 + 4]) for i in range(4)]


def flat(m):
    return [v for r in m for v in r]


def mat_mul(a, b):
    n = len(a)
    return [
        [sum(a[i][k] * b[k][j] for k in range(n)) for j in range(n)]
        for i in range(n)
    ]


def inv4(m):
    """4x4 inverse (Gauss-Jordan)."""
    n = 4
    a = [list(m[i]) + IDENT4[i] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(a[r][c]))
        if abs(a[p][c]) < 1e-12:
            raise ValueError("Cannot invert matrix (zero scale?)")
        a[c], a[p] = a[p], a[c]
        d = a[c][c]
        a[c] = [v / d for v in a[c]]
        for r in range(n):
            if r != c:
                f = a[r][c]
                a[r] = [v - f * w for v, w in zip(a[r], a[c])]
    return [row[n:] for row in a]


def rot3(m4):
    """4x4 -> orthonormalized 3x3 rotation (removes scale / shear)."""
    x = norm(m4[0][:3])
    z = norm(cross(x, m4[1][:3]))
    y = cross(z, x)
    return [x, y, z]


def rx(d):
    c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
    return [[1.0, 0.0, 0.0], [0.0, c, s], [0.0, -s, c]]


def ry(d):
    c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
    return [[c, 0.0, -s], [0.0, 1.0, 0.0], [s, 0.0, c]]


def rz(d):
    c, s = math.cos(math.radians(d)), math.sin(math.radians(d))
    return [[c, s, 0.0], [-s, c, 0.0], [0.0, 0.0, 1.0]]


def euler_xyz(r):
    """Extract (x, y, z) degrees from R = Rx * Ry * Rz (jointOrient order)."""
    sb = max(-1.0, min(1.0, -r[0][2]))
    b = math.asin(sb)
    if abs(math.cos(b)) > 1e-6:
        a = math.atan2(r[1][2], r[2][2])
        g = math.atan2(r[0][1], r[0][0])
    else:
        a = math.atan2(-r[2][1], r[1][1])
        g = 0.0
    return [math.degrees(a), math.degrees(b), math.degrees(g)]


def transpose3(m):
    return [[m[j][i] for j in range(3)] for i in range(3)]


# Maya rotateOrder enum -> axis application order (row-vector: first applied is leftmost)
_ROT_ORDERS = ("xyz", "yzx", "zxy", "xzy", "yxz", "zyx")


def euler_to_matrix(rot_deg, order=0):
    """3x3 rotation matrix for Maya Euler angles (degrees) and rotateOrder enum."""
    mats = {"x": rx(rot_deg[0]), "y": ry(rot_deg[1]), "z": rz(rot_deg[2])}
    seq = _ROT_ORDERS[int(order) % 6]
    out = mats[seq[0]]
    for ax in seq[1:]:
        out = mat_mul(out, mats[ax])
    return out


def compose(r3, pos):
    return [
        r3[0] + [0.0],
        r3[1] + [0.0],
        r3[2] + [0.0],
        list(pos) + [1.0],
    ]


def mirror_point(pt, axis="X"):
    """Mirror a 3D point across the plane perpendicular to axis ('X'|'Y'|'Z')."""
    if axis == "X":
        return [-pt[0], pt[1], pt[2]]
    if axis == "Y":
        return [pt[0], -pt[1], pt[2]]
    if axis == "Z":
        return [pt[0], pt[1], -pt[2]]
    return list(pt)


def behavior_mirror_matrix(m4, axis="X"):
    """Compute a right-handed Behavior Mirror 4x4 matrix across the symmetry plane.

    In Maya, behavior mirror flips position across the plane AND reflects all three
    axes then negates all three (equivalent to a 180-deg flip that preserves det=+1
    so rotating L and R controls by identical local Euler values produces symmetric
    mirrored poses).
    """
    r = rot3(m4)
    pos = mirror_point(m4[3][:3], axis)
    # Reflect each basis vector across symmetry plane, then negate to keep det = +1
    # (Reflection has det=-1; negating all 3 basis vectors multiplies det by (-1)^3=-1 -> det=+1!)
    mx = mul_s(mirror_point(r[0], axis), -1.0)
    my = mul_s(mirror_point(r[1], axis), -1.0)
    mz = mul_s(mirror_point(r[2], axis), -1.0)
    return compose([mx, my, mz], pos)


def build_orient(aim, primary, secondary, up_world, fallback_up=None):
    """Compute a right-handed 3x3 orientation matrix aiming primary at aim."""
    a = norm(aim)

    def proj(u):
        p = sub(u, mul_s(a, dot(u, a)))
        return p if vlen(p) > 1e-4 else None

    sec, fell = proj(up_world), False
    if sec is None:
        fell = True
        if fallback_up is not None:
            sec = proj(fallback_up)
        if sec is None:
            for ax in ([0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 0.0, 0.0]):
                sec = proj(ax)
                if sec is not None:
                    break
    if sec is None:
        sec = cross(a, [1.0, 0.0, 0.0])
        if vlen(sec) < 1e-6:
            sec = cross(a, [0.0, 1.0, 0.0])

    sec = norm(sec)
    (pi, ps), (si, ss) = primary, secondary
    ti = 3 - pi - si
    vec = [None, None, None]
    vec[pi] = mul_s(a, ps)
    vec[si] = mul_s(sec, ss)
    if (si - pi) % 3 == 1:
        vec[ti] = cross(vec[pi], vec[si])
    else:
        vec[ti] = cross(vec[si], vec[pi])
    return [vec[0], vec[1], vec[2]], sec, fell


# ---------------------------------------------------------------------------
# DAG & Selection Helpers
# ---------------------------------------------------------------------------
def short_name(n):
    return n.split("|")[-1].split(":")[-1]


def leaf_name(n):
    return n.split("|")[-1]


def namespace_of(node):
    leaf = leaf_name(node)
    if ":" not in leaf:
        return ""
    return leaf.rsplit(":", 1)[0]


def dag_depth(n):
    return n.count("|")


def parent_of(n):
    p = cmds.listRelatives(n, parent=True, fullPath=True)
    return p[0] if p else None


def top_joint_ancestor(n):
    """Return the top-most joint above `n` (the skeleton root, e.g. MMD 全ての親), or None."""
    top = None
    cur = n
    while True:
        par = cmds.listRelatives(cur, parent=True, fullPath=True)
        if not par:
            break
        cur = par[0]
        if cmds.nodeType(cur) == "joint":
            top = cur
    return top


def world_matrix(n):
    return rows(cmds.xform(n, q=True, ws=True, m=True))


def world_pos(n):
    return list(cmds.xform(n, q=True, ws=True, t=True))


def joint_children(n):
    return cmds.listRelatives(n, children=True, type="joint", fullPath=True) or []


def ensure_matrix_nodes():
    """decomposeMatrix and its relatives come from a plug-in that can be switched off."""
    try:
        if not cmds.pluginInfo("matrixNodes", q=True, loaded=True):
            cmds.loadPlugin("matrixNodes", quiet=True)
    except Exception:
        pass


def nodes_with_attr(attr):
    """All DAG/DG nodes carrying `attr` (any namespace). Uses Maya's native attribute
    pattern lookup instead of looping attributeQuery over every transform (much faster
    on large MMD scenes)."""
    try:
        found = cmds.ls("*." + attr, objectsOnly=True, long=True, recursive=True) or []
    except Exception:
        found = []
    return list(dict.fromkeys(found))


def _namespaces(owner):
    """Namespaces a rig may have been brought in under, the innermost first: 'a:b:ctrl' -> 'a:b:', 'a:'."""
    parts = leaf_name(owner).split(":")[:-1] if owner else []
    return [":".join(parts[:i]) + ":" for i in range(len(parts), 0, -1)]


def _add_namespace(stored, prefix):
    return "|".join(prefix + p if p else p for p in stored.split("|"))


def resolve_name(stored, owner):
    """Node or plug stored by its name on `owner`. A rig that was referenced or imported has a namespace since then."""
    for prefix in _namespaces(owner) if stored else []:
        name = _add_namespace(stored, prefix)
        if cmds.objExists(name):
            return name
    return stored


def resolve_data(data, owner):
    """The same for everything in stored JSON lists and dicts whose texts are all node names."""
    if not _namespaces(owner):
        return data
    if isinstance(data, dict):
        return {k: resolve_data(v, owner) for k, v in data.items()}
    if isinstance(data, list):
        return [resolve_data(v, owner) for v in data]
    if isinstance(data, str):
        return resolve_path(data, owner) if data.startswith("|") else resolve_name(data, owner)
    return data


def resolve_path(stored, owner=None):
    """Current long path of a node stored as a (possibly stale) long DAG path.

    `owner` is the node the path was stored on. With a namespace on it, the same rig is meant and not another
    character of the scene whose nodes have the stored names, so that is tried first.

    Rig metadata stores long paths; re-parenting the rig (Organizer, a biped Main
    control, manual outliner moves) makes them stale. Fall back to the longest unique
    tail of the stored path, e.g. 'Leg_L_RIG_grp|...|Leg_L_IK_ctrl'.
    """
    if not stored:
        return stored
    for prefix in _namespaces(owner):
        name = _add_namespace(stored, prefix)
        found = resolve_path(name)
        if found != name or len(cmds.ls(name) or []) == 1:
            return found
    try:
        hits = cmds.ls(stored, long=True) or []
    except Exception:
        hits = []
    if len(hits) == 1:
        return hits[0]
    parts = [p for p in stored.split("|") if p]
    if hits or len(parts) < 1:
        return stored
    for i in range(len(parts)):
        try:
            hits = cmds.ls("|".join(parts[i:]), long=True) or []
        except Exception:
            hits = []
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            break
    return stored


def resolve_path_list(raw, owner=None):
    """Comma separated stored paths -> resolved list (DAG paths only are resolved)."""
    out = []
    for item in (raw or "").split(","):
        item = item.strip()
        if item:
            out.append(resolve_path(item, owner) if "|" in item else item)
    return out


def get_str_attr(node, attr, default=""):
    if node and cmds.objExists(node) and cmds.attributeQuery(attr, node=node, exists=True):
        try:
            return cmds.getAttr("{}.{}".format(node, attr)) or default
        except Exception:
            return default
    return default


def set_str_attr(node, attr, value):
    if not cmds.attributeQuery(attr, node=node, exists=True):
        cmds.addAttr(node, longName=attr, dataType="string")
    cmds.setAttr("{}.{}".format(node, attr), str(value), type="string")


def lock_hide(node, attrs=("tx", "ty", "tz", "rx", "ry", "rz", "sx", "sy", "sz")):
    """Lock + hide channels (missing or already-connected channels are skipped)."""
    for a in attrs:
        plug = "{}.{}".format(node, a)
        try:
            if cmds.objExists(plug):
                cmds.setAttr(plug, lock=True, keyable=False, channelBox=False)
        except Exception:
            pass


def is_referenced(node):
    try:
        return cmds.referenceQuery(node, isNodeReferenced=True)
    except Exception:
        return False


def is_curve_control(node):
    if not cmds.objExists(node):
        return False
    shapes = cmds.listRelatives(node, shapes=True, fullPath=True) or []
    for shape in shapes:
        try:
            if cmds.nodeType(shape) == "nurbsCurve":
                return True
        except Exception:
            pass
    return False


def selected_joints():
    sel = cmds.ls(selection=True, long=True, type="joint") or []
    if not sel:
        raise RuntimeError("Select joints first.")
    return sel


def collect_joints(joints, hierarchy):
    """Selected joints (+ descendants), deduplicated, top-down order."""
    out, seen = [], set()
    for j in joints:
        group = [j]
        if hierarchy:
            group += (
                cmds.listRelatives(j, allDescendents=True, type="joint", fullPath=True)
                or []
            )
        for n in group:
            if n not in seen:
                seen.add(n)
                out.append(n)
    out.sort(key=dag_depth)
    return out


def unique_name(base_name):
    if not cmds.objExists(base_name):
        return base_name
    index = 1
    while cmds.objExists("{}{}".format(base_name, index)):
        index += 1
    return "{}{}".format(base_name, index)


def safe_name_exists(name):
    return bool(cmds.ls(name, long=True)) or cmds.objExists(name)


def undoable(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        cmds.undoInfo(openChunk=True, chunkName=fn.__name__)
        try:
            return fn(*args, **kwargs)
        finally:
            cmds.undoInfo(closeChunk=True)

    return wrapper


_RENAMED_NODES = {  # Maya 2026 calls them by the new names only
    "addDoubleLinear": "addDL", "multDoubleLinear": "multDL", "pointMatrixMult": "pointMatrixMultDL",
}
_node_kinds = {}


def node_kind(kind):
    """The name this Maya has for a node type."""
    if kind not in _RENAMED_NODES:
        return kind
    if not _node_kinds:
        known = set(cmds.allNodeTypes() or [])
        _node_kinds.update((old, new if new in known and old not in known else old)
                           for old, new in _RENAMED_NODES.items())
    return _node_kinds[kind]


def in_root_namespace(fn):
    """Builders look their new nodes up by the short name, so another current namespace is put aside meanwhile."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        current = cmds.namespaceInfo(currentNamespace=True, absoluteName=True)
        if current == ":":
            return fn(*args, **kwargs)
        cmds.namespace(set=":")
        try:
            return fn(*args, **kwargs)
        finally:
            if cmds.namespace(exists=current):
                cmds.namespace(set=current)

    return wrapper


def bone_length(j):
    pos = world_matrix(j)[3][:3]
    for k in joint_children(j):
        d = vlen(sub(world_matrix(k)[3][:3], pos))
        if d > EPS:
            return d
    par = parent_of(j)
    if par:
        d = vlen(sub(world_matrix(par)[3][:3], pos))
        if d > EPS:
            return d
    return char_unit(j)


def _skin_mesh_bounds(joints):
    """[(min, max)] * 3 of the meshes skinned to `joints` (hidden ones too), or None."""
    import maya.api.OpenMaya as om
    import maya.api.OpenMayaAnim as oma

    wanted = set(joints)
    box = None
    for sc in cmds.ls(type="skinCluster") or []:
        try:
            fn = oma.MFnSkinCluster(om.MSelectionList().add(sc).getDependNode(0))
            geos = fn.getOutputGeometry()
            if not len(geos) or not geos[0].hasFn(om.MFn.kMesh):
                continue
            dag = om.MDagPath.getAPathTo(geos[0])
            if not any(i.fullPathName() in wanted for i in fn.influenceObjects()):
                continue
            bb = om.MFnMesh(dag).boundingBox
            bb.transformUsing(dag.inclusiveMatrix())
        except Exception:
            continue
        if box is None:
            box = om.MBoundingBox(bb)
        else:
            box.expand(bb)
    if box is None:
        return None
    return [(box.min[k], box.max[k]) for k in range(3)]


def skeleton_bounds(joint):
    """World [(min, max)] * 3 of the character `joint` belongs to.

    Weapon, vine and other prop bones can reach far below the floor or above the head
    (common in .uemodel skeletons). Wherever the joints leave the skinned mesh by
    more than 5 %, the mesh is used instead. Ordinary skeletons keep their joint bounds.
    """
    long = (cmds.ls(joint, long=True) or [None])[0] if joint else None
    if not long:
        return None
    top = top_joint_ancestor(long) or long
    joints = [top] + (cmds.listRelatives(top, allDescendents=True, type="joint", fullPath=True) or [])
    pts = [world_pos(j) for j in joints]
    bounds = [(min(p[k] for p in pts), max(p[k] for p in pts)) for k in range(3)]
    mesh = _skin_mesh_bounds(joints)
    if not mesh:
        return bounds
    slack = 0.05 * max(hi - lo for lo, hi in mesh)
    out = []
    for (lo, hi), (mlo, mhi) in zip(bounds, mesh):
        out.append((mlo if lo < mlo - slack else lo, mhi if hi > mhi + slack else hi))
    # A head-only mesh on a full skeleton says nothing about the body: keep the joints.
    if out[1][1] - out[1][0] < 0.3 * (bounds[1][1] - bounds[1][0]):
        return bounds
    return out


def char_unit(joint):
    """Size of 1 cm on a 175 cm character, for the skeleton `joint` belongs to.

    Models are imported at any scale (MMD 1x is ~20 units tall, 8x ~160). Multiply every
    absolute distance / minimum size by this so rigs keep the same proportions.
    """
    bounds = skeleton_bounds(joint)
    if not bounds:
        return 1.0
    span = [hi - lo for lo, hi in bounds]
    height = max(span[1], 0.6 * span[0], 0.6 * span[2])
    return height / 175.0 if height > 1e-5 else 1.0


def has_token(name, tokens):
    """True if any comma-separated token appears in name ('_L' won't match '_Lower')."""
    for tok in [t.strip() for t in tokens.split(",") if t.strip()]:
        start = 0
        while True:
            i = name.find(tok, start)
            if i < 0:
                break
            end = i + len(tok)
            nxt = name[end] if end < len(name) else ""
            if not (tok[-1].isalpha() and nxt.islower()):
                return True
            start = i + 1
    return False


# ---------------------------------------------------------------------------
# NURBS Curve Shape Library
# ---------------------------------------------------------------------------
SHAPES = [
    "Circle",
    "Cube",
    "Square",
    "Diamond",
    "Triangle",
    "Cross",
    "Arrow",
    "Four Arrows",
    "Pin",
    "Foot",
]


def _four_arrows():
    base = [
        (-0.2, 0.3),
        (-0.2, 0.7),
        (-0.5, 0.7),
        (0.0, 1.2),
        (0.5, 0.7),
        (0.2, 0.7),
        (0.2, 0.3),
    ]
    pts = []
    for k in range(4):
        for x, y in base:
            for _ in range(k):
                x, y = y, -x
            pts.append((x, y))
        pts.append(pts[0])
    return [(x, y, 0.0) for x, y in pts]


def shape_points(name):
    if name == "Square":
        p = [(-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)]
    elif name == "Diamond":
        return [
            (0, 1, 0), (1, 0, 0), (0, -1, 0), (-1, 0, 0), (0, 1, 0),
            (0, 0, 1), (0, -1, 0), (0, 0, -1), (0, 1, 0),
            (1, 0, 0), (0, 0, 1), (-1, 0, 0), (0, 0, -1), (1, 0, 0),
        ]
    elif name == "Triangle":
        p = [(-1, -0.75), (1, -0.75), (0, 1), (-1, -0.75)]
    elif name == "Cross":
        p = [
            (-0.35, 1), (0.35, 1), (0.35, 0.35), (1, 0.35), (1, -0.35),
            (0.35, -0.35), (0.35, -1), (-0.35, -1), (-0.35, -0.35),
            (-1, -0.35), (-1, 0.35), (-0.35, 0.35), (-0.35, 1),
        ]
    elif name == "Arrow":
        p = [
            (-0.4, -1), (-0.4, 0.3), (-0.9, 0.3), (0, 1.3),
            (0.9, 0.3), (0.4, 0.3), (0.4, -1), (-0.4, -1),
        ]
    elif name == "Four Arrows":
        return _four_arrows()
    elif name == "Cube":
        return [
            (-1, -1, -1), (1, -1, -1), (1, -1, 1), (-1, -1, 1),
            (-1, -1, -1), (-1, 1, -1), (1, 1, -1), (1, -1, -1),
            (1, 1, -1), (1, 1, 1), (1, -1, 1), (1, 1, 1),
            (-1, 1, 1), (-1, -1, 1), (-1, 1, 1), (-1, 1, -1),
        ]
    elif name == "Pin":
        return [
            (0, 0, 0), (0, 1.2, 0),
            (-0.35, 1.55, 0), (0, 1.9, 0), (0.35, 1.55, 0), (0, 1.2, 0),
            (0, 1.55, -0.35), (0, 1.9, 0), (0, 1.55, 0.35), (0, 1.2, 0),
        ]
    elif name == "Foot":
        # Footprint control hull in XZ plane (Y=0), forward along +Z: round heel,
        # slim arch, wide round toe box. make_curve builds it as a smooth closed
        # cubic; the B-spline sits inside this hull (~ -0.55..1.35 in Z).
        return [
            (0.0, 0.0, -0.68), (0.36, 0.0, -0.60), (0.46, 0.0, -0.18),
            (0.42, 0.0, 0.30), (0.58, 0.0, 0.85), (0.50, 0.0, 1.38),
            (0.17, 0.0, 1.55), (-0.17, 0.0, 1.55), (-0.50, 0.0, 1.38),
            (-0.58, 0.0, 0.85), (-0.42, 0.0, 0.30), (-0.46, 0.0, -0.18),
            (-0.36, 0.0, -0.60),
        ]
    else:
        raise ValueError("Unknown curve shape: {}".format(name))
    return [(x, y, 0.0) for x, y in p]


def make_curve(shape, normal="X", radius=1.0, name=None):
    """Create a NURBS curve of given radius whose plane normal is local 'X'|'Y'|'Z'."""
    if shape == "Circle":
        nv = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[normal]
        node = cmds.circle(
            normal=nv, radius=radius, degree=3, sections=8, constructionHistory=False
        )[0]
    elif shape == "Foot":
        pts = [(x * radius, y * radius, z * radius) for x, y, z in shape_points(shape)]
        n = len(pts)
        node = cmds.curve(degree=3, periodic=True, point=pts + pts[:3], knot=list(range(-2, n + 3)))
    elif shape in ("Cube", "Diamond", "Pin"):
        pts = [(x * radius, y * radius, z * radius) for x, y, z in shape_points(shape)]
        node = cmds.curve(degree=1, point=pts)
    else:
        pts = []
        for u, v, w in shape_points(shape):
            if normal == "Z":
                p = (u, v, w)
            elif normal == "X":
                p = (w, u, v)
            else:
                p = (v, w, u)
            pts.append((p[0] * radius, p[1] * radius, p[2] * radius))
        node = cmds.curve(degree=1, point=pts)
    if name:
        node = cmds.rename(node, name)
    return node


def set_curve_color(node, rgb):
    for s in cmds.listRelatives(node, shapes=True, fullPath=True) or []:
        try:
            cmds.setAttr(s + ".overrideEnabled", 1)
            cmds.setAttr(s + ".overrideRGBColors", 1)
            cmds.setAttr(s + ".overrideColorRGB", rgb[0], rgb[1], rgb[2])
        except Exception:
            pass


def set_curve_width(node, width):
    for s in cmds.listRelatives(node, shapes=True, type="nurbsCurve", fullPath=True) or []:
        try:
            cmds.setAttr(s + ".lineWidth", float(width))
        except Exception:
            pass


def set_outliner_color(node, rgb):
    try:
        cmds.setAttr(node + ".useOutlinerColor", True)
        cmds.setAttr(node + ".outlinerColor", rgb[0], rgb[1], rgb[2])
    except Exception:
        pass
