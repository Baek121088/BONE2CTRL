"""Which character is meant when a scene holds more than one, and what must survive a rig build.

* scope      - while a character is active, every joint scan sees only that character's bones
* fix_meshes - skinned meshes must not follow their group on top of their bones
* save_driver / restore_drivers - keys and other inputs a rig pushes aside come back afterwards
"""

import contextlib
import functools
import re

from maya import cmds
import maya.api.OpenMaya as om

from .i18n import T
from .math_utils import get_str_attr, nodes_with_attr, resolve_path, resolve_path_list, short_name, top_joint_ancestor, unique_name

_SCOPE = None
_PEOPLE = None  # what find() returned, while nothing can change the scene
_PICKED = None  # top joint of the character chosen in the window
_COPY_SUFFIX = re.compile(r"_?\d+")
_CHANNELS = [a + x for a in ("translate", "rotate") for x in ("", "X", "Y", "Z")]


# -- scope ---------------------------------------------------------------------------
class _Scope(object):
    def __init__(self, joints):
        self.joints = joints
        self.names = set(joints)
        self.suffix = _copy_suffix(joints)
        self.renamed = {} if self.suffix else _renamed(joints)
        self.center = None
        self.skinned = None
        self.handles = None
        self.kept = {}  # what other modules worked out about these joints


def _copy_suffix(joints):
    """The ending Maya gave to every bone of a second copy ("thigh_l1", "Thigh_L_1"), or ""."""
    names = [short_name(j) for j in joints]
    found = [m.group(0) for m in (re.search(r"_\d+$", n) or re.search(r"\d$", n) for n in names) if m]
    if len(names) < 10 or len(found) < 0.9 * len(names):
        return ""
    for suffix in sorted(set(found), key=found.count, reverse=True)[:3]:
        # "_1" beats "1": both match every name of a "..._1" copy.
        for s in (suffix if suffix.startswith("_") else "_" + suffix, suffix.lstrip("_")):
            if sum(n.endswith(s) for n in names) >= 0.9 * len(names):
                return s
    return ""


def _renamed(joints):
    """{short name: name in the file} for bones numbered because another character had the name first."""
    own = {short_name(j) for j in joints}
    mine = set(joints)
    others = {short_name(j) for j in cmds.ls(type="joint", long=True) or [] if j not in mine}
    out = {}
    for name in own if others else ():
        for cut in (1, 2, 3):
            if _COPY_SUFFIX.fullmatch(name[-cut:]) and name[:-cut] in others and name[:-cut] not in own:
                out[name] = name[:-cut]
                break
    return out


@contextlib.contextmanager
def scope(joints):
    """Limit joint scans to `joints` (long names). An active scope is kept: the outermost wins."""
    global _SCOPE
    if _SCOPE is not None:
        yield _SCOPE
        return
    _SCOPE = _Scope(list(joints))
    try:
        yield _SCOPE
    finally:
        _SCOPE = None


@contextlib.contextmanager
def unlimited():
    """Look at the whole scene for a while, also inside a tool that works on one character."""
    global _SCOPE
    outer, _SCOPE = _SCOPE, None
    try:
        yield
    finally:
        _SCOPE = outer


@contextlib.contextmanager
def scope_of(node):
    """Limit joint scans to the character that joint `node` belongs to."""
    if _SCOPE is not None or not node or not cmds.objExists(node):
        yield
        return
    long = cmds.ls(node, long=True)[0]
    with scope(next((c for c in find() if long in set(c)), None) or [long]):
        yield


def scoped(fn):
    """Run a detector on the character the user means."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if _SCOPE is not None:
            return fn(*args, **kwargs)
        with scope(choose()):
            return fn(*args, **kwargs)
    return wrapper


def _handle(node):
    return om.MObjectHandle(om.MSelectionList().add(node).getDependNode(0))


def _path(handle):
    """Long name of a joint that may have been renamed or moved, or None once it is deleted."""
    if handle is None or not handle.isValid() or not handle.isAlive():
        return None
    return om.MFnDagNode(handle.object()).fullPathName()


@contextlib.contextmanager
def renaming():
    """Bones are renamed, moved or deleted in here: the active scope keeps following them."""
    mine = _SCOPE
    if mine is None or mine.handles is not None:
        yield
        return
    mine.handles = {h.hashCode(): h for h in map(_handle, mine.joints)}
    try:
        yield
    finally:
        now = [p for p in map(_path, mine.handles.values()) if p]
        mine.__init__(now)


def owns(joint):
    """Is this one of the active character's bones? True for every bone without an active one."""
    if _SCOPE is None:
        return True
    if _SCOPE.handles is not None:
        return _handle(joint).hashCode() in _SCOPE.handles
    return joint in _SCOPE.names


def active():
    """Is a tool working on one character right now?"""
    return _SCOPE is not None


def scan_joints():
    if _SCOPE is not None:
        return list(_SCOPE.joints)
    return cmds.ls(type="joint", long=True) or []


def skinned_cache(compute):
    if _SCOPE is None:
        return compute()
    if _SCOPE.skinned is None:
        _SCOPE.skinned = compute()
    return _SCOPE.skinned


def scope_get(key):
    return _SCOPE.kept.get(key) if _SCOPE is not None else None


def scope_cache(key, compute):
    """compute(), done once per character while a tool works on it."""
    if _SCOPE is None or _SCOPE.handles is not None:
        return compute()
    if key not in _SCOPE.kept:
        _SCOPE.kept[key] = compute()
    return _SCOPE.kept[key]


def bone_name(joint):
    """Short name as the model file had it: without a namespace or the ending of a second copy."""
    name = short_name(joint)
    if _SCOPE is not None:
        name = _SCOPE.renamed.get(name, name)
    name = name.split(":")[-1]
    if _SCOPE is not None and _SCOPE.suffix and name.endswith(_SCOPE.suffix) and len(name) > len(_SCOPE.suffix):
        return name[:-len(_SCOPE.suffix)]
    return name


def center_x():
    """World X of the active character's middle (0 without one, as for a freshly imported model)."""
    if _SCOPE is None or not _SCOPE.joints:
        return 0.0
    if _SCOPE.center is None:
        top = max(_roots(_SCOPE.joints).items(), key=lambda kv: len(kv[1]))[0]
        _SCOPE.center = cmds.xform(top, q=True, ws=True, t=True)[0]
    return _SCOPE.center


def side_sign(joint):
    """1.0 for a left limb, -1.0 for a right one, wherever the character stands or looks."""
    with scope_of(joint):
        low = bone_name(joint).lower()
        namae = get_str_attr(joint, "namae", "")
        for sign, tag, words, kanji in ((1.0, "l", ("left", "hidari"), "左"), (-1.0, "r", ("right", "migi"), "右")):
            if (low.endswith("_" + tag) or low.startswith(tag + "_") or "_%s_" % tag in low
                    or any(w in low for w in words) or kanji in namae):
                return sign
        return 1.0 if cmds.xform(joint, q=True, ws=True, t=True)[0] >= center_x() else -1.0


# -- finding characters ----------------------------------------------------------------
def _roots(joints):
    """{top joint: [joints below it, itself included]}"""
    known, top, out = set(joints), {}, {}
    for j in sorted(joints, key=lambda n: n.count("|")):
        up = j.rsplit("|", 1)[0]
        while up and up not in known:
            up = up.rsplit("|", 1)[0]
        top[j] = top[up] if up else j
        out.setdefault(top[j], []).append(j)
    return out


def _influences(cluster):
    return cmds.ls(cmds.skinCluster(cluster, q=True, influence=True) or [], long=True) or []


def _rig_groups():
    return nodes_with_attr("rtQuickRig")


def _looks_like_character(joints, worn):
    from . import limb_rig

    if len(joints) < 10:
        return False
    global _SCOPE
    outer, _SCOPE = _SCOPE, None
    try:
        with scope(joints) as active:
            active.skinned = worn & active.names  # which bones carry a skin is enough here
            legs = [limb_rig.detect_mmd_limb(p) for p in ("Left Leg", "Right Leg")]
            return all(legs) or (any(legs) and bool(limb_rig.detect_mmd_limb("Left Arm")
                                                    or limb_rig.detect_mmd_limb("Right Arm")))
    finally:
        _SCOPE = outer


def having(attr):
    """Transforms with this attribute, in the order of the scene. Asking every node takes a second in a big scene."""
    hit = set(nodes_with_attr(attr))
    return [n for n in cmds.ls(type="transform", long=True) or [] if n in hit] if hit else []


@contextlib.contextmanager
def same_people(people):
    """The scene does not change in here: find() is this and does not have to look again."""
    global _PEOPLE
    outer, _PEOPLE = _PEOPLE, people
    try:
        yield
    finally:
        _PEOPLE = outer


def find():
    """[[joint, ...], ...]: the bones of each character. One entry when the scene is not ambiguous."""
    from . import limb_rig

    if _PEOPLE:
        return [list(p) for p in _PEOPLE]
    inside = tuple(g + "|" for g in _rig_groups())
    joints = [j for j in cmds.ls(type="joint", long=True) or []
              if not limb_rig._is_rig_internal_joint(j) and not (inside and j.startswith(inside))]
    roots = _roots(joints)
    if len(roots) < 2:
        return [joints]
    # Several root bones of one model share a skin.
    top_of = {j: r for r, below in roots.items() for j in below}
    group = {r: r for r in roots}

    def head(r):
        while group[r] != r:
            r = group[r]
        return r

    worn = set()
    for cluster in cmds.ls(type="skinCluster") or []:
        bones = [i for i in _influences(cluster) if i in top_of]
        worn.update(bones)
        tops = {head(top_of[i]) for i in bones}
        for r in list(tops)[1:]:
            group[head(r)] = head(list(tops)[0])
    clusters = {}
    for r in roots:
        clusters.setdefault(head(r), []).append(r)
    people = [rs for rs in clusters.values() if _looks_like_character([j for r in rs for j in roots[r]], worn)]
    if len(people) < 2:
        return [joints]
    # Loose bones (a prop, a second root) belong to the only character in the same top group.
    for rs in clusters.values():
        if rs in people:
            continue
        near = [p for p in people if any(a.split("|")[1] == b.split("|")[1] for a in p for b in rs)]
        if len(near) == 1:
            near[0].extend(rs)
    skinned = {top_of[j] for j in worn}
    people.sort(key=lambda rs: not any(r in skinned for r in rs))
    return [[j for r in rs for j in roots[r]] for rs in people]


def rig_root(rig):
    """Top joint of the character a Quick Rig group was built on (renames and regrouping are fine)."""
    if cmds.attributeQuery("rtQuickRigRootNode", node=rig, exists=True):
        hit = cmds.listConnections(rig + ".rtQuickRigRootNode", source=True, destination=False) or []
        if hit:
            return cmds.ls(hit[0], long=True)[0]
    path = resolve_path(get_str_attr(rig, "rtQuickRigRoot"), rig)
    return cmds.ls(path, long=True)[0] if path and len(cmds.ls(path) or []) == 1 else None


def rigs_of(joints):
    joints = set(joints)
    return [g for g in _rig_groups() if rig_root(g) in joints]


def _joints_meant(node, depth=0):
    """Joints a selected node points at: bones, a skinned mesh, a rig control or a foot guide."""
    if depth > 3:
        return []
    if cmds.objectType(node, isAType="shape"):
        node = cmds.listRelatives(node, parent=True, fullPath=True)[0]
    if cmds.nodeType(node) == "joint":
        return [node]
    for attr in ("rtGuideOwner", "rtGuidePart", "rtStretchJoint"):
        if cmds.attributeQuery(attr, node=node, exists=True):
            owner = cmds.listConnections(node + "." + attr, source=True, destination=False) or []
            return _joints_meant(cmds.ls(owner[0], long=True)[0], depth + 1) if owner else []
    for rig in _rig_groups():
        if node == rig or node.startswith(rig + "|"):
            return [rig_root(rig)] if rig_root(rig) else []
    top = "|" + node.split("|")[1]
    for attr in ("rtBindJoints", "rtSpineJoints"):  # rigs built part by part
        for owner in cmds.ls("*." + attr, "*:*." + attr, objectsOnly=True, long=True) or []:
            if owner.startswith(top + "|"):
                hits = [j for j in resolve_path_list(get_str_attr(owner, attr), owner) if cmds.objExists(j)]
                if hits:
                    return cmds.ls(hits[0], long=True)
    out = []
    for shape in cmds.listRelatives(node, shapes=True, noIntermediate=True, fullPath=True, type="mesh") or []:
        for cluster in cmds.ls(cmds.listHistory(shape, pruneDagObjects=True) or [], type="skinCluster"):
            out += _influences(cluster)
    if not out and cmds.listRelatives(node, shapes=True, fullPath=True, type="nurbsCurve"):
        ties = cmds.listConnections(node, source=False, type="constraint") or []  # a single FK control
        out = cmds.ls(cmds.listConnections(ties, source=False, type="joint") or [], long=True) if ties else []
    return out


def thinned(nodes, limit=None):
    """At most about `limit` of the nodes, spread over all of them."""
    return nodes[::max(1, len(nodes) // limit)] if limit else nodes


def selected(people=None, limit=None):
    """Bones of the character the selection points at, or None (nothing, both or something else)."""
    people = people if people is not None else find()
    if len(people) < 2:
        return None
    hit = []
    for node in thinned(cmds.ls(selection=True, long=True, objectsOnly=True, dagObjects=False) or [], limit):
        if not cmds.objectType(node, isAType="dagNode"):
            continue
        meant = set(_joints_meant(node))
        for p in people:
            if p not in hit and (meant & set(p) or any(j.startswith(node + "|") for j in p)):
                hit.append(p)
    return hit[0] if len(hit) == 1 else None


def top_of(joints):
    return min(joints, key=lambda j: (j.count("|"), j)) if joints else None


def pick(joints):
    """The character chosen in the window: meant whenever the selection does not say otherwise."""
    global _PICKED
    _PICKED = _handle(top_of(joints)) if joints else None


def picked(people=None):
    path = _path(_PICKED)
    if not path:
        return None
    people = people if people is not None else find()
    return next((p for p in people if path in p), None) if len(people) > 1 else None


def meant(people=None):
    """The selected character, else the one chosen in the window, else None."""
    people = people if people is not None else find()
    return selected(people) or picked(people)


def only_mine(nodes):
    """Without the rig nodes of other characters. All of them while no character is meant."""
    people = find()
    who = set(meant(people) or [])
    if not who:
        return list(nodes)
    owners = [(n, set(_joints_meant(cmds.ls(n, long=True)[0]))) for n in nodes]
    return [n for n, joints in owners if not joints or joints & who]


def choose(guess=True, people=None):
    """Bones of the character to work on. Asks for one when that is unclear.

    `guess`: with nothing selected, the only character without a rig is meant."""
    people = people if people else find()
    if len(people) < 2:
        return people[0]
    who = meant(people)
    if who:
        return who
    # A bare motion-capture skeleton next to one skinned character is not what gets rigged.
    skins = {j for c in cmds.ls(type="skinCluster") or [] for j in _influences(c)}
    worn = [p for p in people if skins & set(p)]
    if len(worn) == 1:
        return worn[0]
    free = [p for p in people if not rigs_of(p)]
    if guess and len(free) == 1:
        return free[0]
    raise RuntimeError(T("There are {} characters in the scene. Choose one at the top of the window, or click its "
                         "body or any bone, then try again.").format(len(people)))


def bones_of(root):
    """The character that top joint `root` belongs to."""
    if not root or not cmds.objExists(root):
        return []
    with unlimited(), scope_of(root):
        return scan_joints()


def label(joints):
    """A name the user can recognise in the Outliner."""
    top = sorted(joints, key=lambda j: j.count("|"))[0]
    return top.split("|")[1] if top.count("|") > 1 else short_name(top)


def labels(people):
    """One label each. Characters in the same top group are told apart by what is below it."""
    paths = [(top_of(p) or "|").split("|")[1:] for p in people]
    out = [label(p) if p else "" for p in people]
    for name in {n for n in out if out.count(n) > 1}:
        same = [i for i, n in enumerate(out) if n == name]
        depth = next((d for d in range(1, min(len(paths[i]) for i in same))
                      if len({paths[i][d] for i in same}) == len(same)), None)
        for k, i in enumerate(same):
            out[i] = "{} / {}".format(name, paths[i][depth]) if depth else "{} #{}".format(name, k + 1)
    return out


# -- skinned meshes ----------------------------------------------------------------------
def fix_meshes(joints):
    """Stop skinned meshes from following their group on top of their bones.

    The bones already carry the mesh. When the group above both is moved, a mesh that also
    inherits the group's transform moves twice. Returns the meshes that were visibly off.
    """
    joints = set(cmds.ls(list(joints), long=True) or [])
    tops = {j.split("|")[1] for j in joints}
    moved, done = [], set()
    for cluster in cmds.ls(type="skinCluster") or []:
        if not joints & set(_influences(cluster)):
            continue
        rest = cmds.getAttr(cluster + ".geomMatrix")
        for shape in cmds.ls(cmds.skinCluster(cluster, q=True, geometry=True) or [], long=True):
            mesh = shape.rsplit("|", 1)[0]
            if (mesh in done or mesh.count("|") < 2 or mesh.split("|")[1] not in tops
                    or not cmds.getAttr(mesh + ".inheritsTransform")):
                continue
            done.add(mesh)
            now = cmds.xform(mesh, q=True, ws=True, m=True)
            size = max([abs(v) for v in cmds.getAttr(shape + ".boundingBoxSize")[0]] + [1.0e-3])
            off = max(abs(a - b) * (1.0 if i >= 12 else size) for i, (a, b) in enumerate(zip(now, rest)))
            try:
                cmds.setAttr(mesh + ".inheritsTransform", False)
            except RuntimeError:
                continue  # locked or referenced read-only: leave it alone
            try:
                cmds.xform(mesh, m=rest)
            except RuntimeError:
                pass
            got = cmds.xform(mesh, q=True, ws=True, m=True)
            if max(abs(a - b) * (1.0 if i >= 12 else size) for i, (a, b) in enumerate(zip(got, rest))) > size * 1.0e-3:
                cmds.setAttr(mesh + ".inheritsTransform", True)  # keyed or locked channels
                cmds.warning("{}: transform is locked or keyed, left as it is.".format(short_name(mesh)))
            elif off > size * 1.0e-4:
                moved.append(mesh)
    return moved


# -- keys and other inputs a rig pushes aside ------------------------------------------------
_KEEP = "rtSavedDrivers"
_RIG_GROUP = re.compile(r"(_RIG_grp|QuickRig_grp)\d*(\||$)")
_OLD = "!"  # kept, but newer motion took its place: never reconnected on its own


def animated(joints):
    """Joints that move on their own: keyed (also through a blend or a layer) or following another skeleton."""
    kinds = ("animCurve", "pairBlend", "animBlendNodeBase")
    own = set(joints)
    out = []
    for j in joints:
        src = cmds.listConnections([j + "." + a for a in _CHANNELS], source=True, destination=False,
                                   skipConversionNodes=True) or []
        for n in set(src):
            if cmds.nodeType(n) == "pairBlend":
                if cmds.listConnections(n, source=True, destination=False, type="animCurve"):
                    out.append(j)
                    break
            elif any(cmds.objectType(n, isAType=k) for k in kinds):
                out.append(j)
                break
            elif cmds.objectType(n, isAType="constraint") and not _from_rig(n) and not own.issuperset(_targets(n)):
                out.append(j)  # moved by something outside the character, such as a motion-capture skeleton
                break
    return out


def _stores(root=None):
    out = []
    for n in cmds.ls("*." + _KEEP, "*:*." + _KEEP, objectsOnly=True) or []:
        tops = cmds.ls(cmds.listConnections(n + "." + _KEEP, source=True, destination=False) or [], long=True)
        if root is None or root in tops:
            out.append(n)
    return out


def _entries(store):
    for i in cmds.getAttr(store + ".entry", multiIndices=True) or []:
        e = "{}.entry[{}]".format(store, i)
        src = cmds.listConnections(e + ".source", source=True, destination=False) or []
        dst = cmds.listConnections(e + ".target", source=True, destination=False) or []
        plugs = (cmds.getAttr(e + ".plugs") or "|").split("|")
        yield e, src[0] if src else None, cmds.ls(dst[0], long=True)[0] if dst else None, plugs[0], plugs[1]


def _overlaps(a, b):
    return a == b or a[:-1] == b or b[:-1] == a


def _targets(constraint):
    try:
        found = getattr(cmds, cmds.nodeType(constraint))(constraint, q=True, targetList=True) or []
    except Exception:
        return []
    return cmds.ls(found, long=True) or []


def _from_rig(node):
    """True for a constraint that belongs to a control rig, not to the imported character."""
    from . import limb_rig
    from .math_utils import is_curve_control

    if not cmds.objectType(node, isAType="constraint"):
        return False
    return any(is_curve_control(t) or limb_rig._is_rig_internal_joint(t) or _RIG_GROUP.search(t)
               for t in _targets(node))


def save_driver(source, joint, channel):
    """Remember that `source` (a plug) drove joint.channel. Call before disconnecting."""
    node, attr = source.split(".", 1)
    if cmds.nodeType(node) == "pairBlend" and any(
            _from_rig(n) for n in cmds.listConnections(node, source=True, destination=False, type="constraint") or []):
        # Keys under an old control: the keys are the user's, the control goes away.
        attr = attr.replace("outRotate", "inRotate").replace("outTranslate", "inTranslate") + "1"
        below = cmds.listConnections(node + "." + attr, source=True, destination=False, plugs=True) or []
        if not below:
            return
        source = below[0]
        node, attr = source.split(".", 1)
    if _from_rig(node):
        return
    joint = cmds.ls(joint, long=True)[0]
    root = top_joint_ancestor(joint) or joint
    store = (_stores(root) or [None])[0]
    if store is None:
        # On its own, not on the rig: it must outlive a rig group that is deleted by hand.
        store = cmds.createNode("network", name=unique_name("BONE2CTRL_savedKeys"), skipSelect=True)
        cmds.addAttr(store, longName=_KEEP, attributeType="message")
        cmds.addAttr(store, longName="entry", attributeType="compound", numberOfChildren=3, multi=True)
        cmds.addAttr(store, longName="source", attributeType="message", parent="entry")
        cmds.addAttr(store, longName="target", attributeType="message", parent="entry")
        cmds.addAttr(store, longName="plugs", dataType="string", parent="entry")
        cmds.connectAttr(root + ".message", store + "." + _KEEP)
    index = 0
    for e, _src, dst, _a, ch in list(_entries(store)):
        index = max(index, int(e[e.rindex("[") + 1:-1]) + 1)
        if dst == joint and _overlaps(ch, channel):
            cmds.removeMultiInstance(e, b=True)
    e = "{}.entry[{}]".format(store, index)
    cmds.connectAttr(node + ".message", e + ".source")
    cmds.connectAttr(joint + ".message", e + ".target")
    cmds.setAttr(e + ".plugs", attr + "|" + channel, type="string")


def restore_drivers(root=None):
    """Reconnect what was pushed aside. Returns the number of joints that got their inputs back.

    A channel that something else drives by now (baked keys, another rig) is not touched, and
    whatever cannot be reconnected stays in the store: deleting the store would delete the keys.
    """
    back = set()
    for store in _stores(root):
        for e, src, dst, attr, channel in list(_entries(store)):
            if not src or not dst:
                cmds.removeMultiInstance(e, b=True)
                continue
            if attr.startswith(_OLD):
                continue
            plugs = [dst + "." + channel]
            plugs += [dst + "." + channel + x for x in "XYZ"] if channel[-1] not in "XYZ" else [dst + "." + channel[:-1]]
            now = [n for p in plugs for n in cmds.listConnections(p, source=True, destination=False) or []]
            if now:
                if not any(_from_rig(n) for n in now):
                    cmds.setAttr(e + ".plugs", _OLD + attr + "|" + channel, type="string")
                continue
            try:
                cmds.connectAttr(src + "." + attr, dst + "." + channel)
                cmds.removeMultiInstance(e, b=True)
                back.add(dst)
            except RuntimeError as exc:
                cmds.warning("Could not reconnect {}.{}: {}".format(short_name(dst), channel, exc))
        if not list(_entries(store)):
            cmds.delete(store)
    return len(back)


def kept_keys():
    """Number of joints whose keys are set aside right now."""
    return len({dst for store in _stores() for _e, src, dst, attr, _ch in _entries(store)
                if src and dst and not attr.startswith(_OLD)
                and (cmds.objectType(src, isAType="animCurve") or cmds.objectType(src, isAType="animBlendNodeBase"))})
