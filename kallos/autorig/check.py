# -*- coding: utf-8 -*-
"""The final check: moves the finished rig a little, measures what follows, and puts everything back.

Nothing is left behind: values return exactly, animated controls are not touched, and Maya's undo list does
not see any of it.
"""

import contextlib
import json
import math

from maya import cmds
import maya.api.OpenMaya as om

from .. import character, facial_rig, layers, limb_rig, organizer
from ..limb_rig import _get_meta_attr as read_meta  # paths in it stay right after regrouping
from ..math_utils import short_name

TURN = ("tx", "ty", "tz", "rx", "ry", "rz")


def problem(kind, text, fix="", serious=True, names=()):
    """`names`: what it is about, shown to the user as it is."""
    return {"problem": kind, "serious": serious, "what": text, "fix": fix, "names": list(names)}


@contextlib.contextmanager
def unseen():
    """No undo entries, no automatic keys, same selection."""
    keys, picked = cmds.autoKeyframe(q=True, state=True), cmds.ls(selection=True, long=True) or []
    was = cmds.undoInfo(q=True, state=True)
    cmds.undoInfo(stateWithoutFlush=False)
    try:
        cmds.autoKeyframe(state=False)
        yield
    finally:
        cmds.autoKeyframe(state=keys)
        cmds.select(picked, replace=True) if picked else cmds.select(clear=True)
        cmds.undoInfo(stateWithoutFlush=was)


@contextlib.contextmanager
def _kept(plugs):
    values = {p: cmds.getAttr(p) for p in plugs if cmds.getAttr(p, settable=True)}
    try:
        yield values
    finally:
        for p, v in values.items():
            cmds.setAttr(p, v)


def matrices(joints):
    return {j: om.MMatrix(cmds.getAttr(j + ".worldMatrix[0]")) for j in joints if cmds.objExists(j)}


def _spot(node):
    return om.MVector(*cmds.xform(node, q=True, ws=True, t=True))


def meshes(joints):
    """Meshes worn by these bones."""
    joints, out = set(joints), []
    for cluster in cmds.ls(type="skinCluster") or []:
        if joints & set(character._influences(cluster)):
            out += cmds.ls(cmds.skinCluster(cluster, q=True, geometry=True) or [], long=True, type="mesh")
    return sorted(set(out))


def _points(mesh):
    """Some points all over a mesh, dense enough to catch a small part that stays behind."""
    points = om.MFnMesh(om.MSelectionList().add(mesh).getDagPath(0)).getPoints(om.MSpace.kWorld)
    # Copies: an item of a point array points into memory that is gone when the array is.
    return [om.MVector(points[i]) for i in range(0, len(points), max(1, len(points) // 20000))]


def cycles():
    return sorted({p.split(".")[0] for p in cmds.cycleCheck(all=True, list=True) or []})


def snapshot(joints):
    """What the rig must not change. Taken right before it is built."""
    return {"joints": matrices(joints), "cycles": cycles()}


def _height(joints):
    ys = [_spot(j).y for j in joints[::max(1, len(joints) // 60)]]
    return max(max(ys) - min(ys), 1e-3) if ys else 1.0


def _controls(rig):
    inside = rig + "|"
    return [c for c in organizer.list_all_controllers() if c.startswith(inside)]


def rest_values(controls):
    """{plug: value} of the controls that are not at zero, and whether some are animated."""
    off, keyed = {}, False
    for ctrl in controls:
        for attr in TURN:
            plug = ctrl + "." + attr
            if cmds.listConnections(plug, source=True, destination=False, type="animCurve"):
                keyed = True
            elif cmds.getAttr(plug, settable=True) and abs(cmds.getAttr(plug)) > 1e-5:
                off[plug] = cmds.getAttr(plug)
    return off, keyed


def _saved_rest(rig, joints):
    """Local values stored with the rig, for a rig that was built before this run."""
    try:
        rest = json.loads(read_meta(rig, "rtQuickRigRest") or "{}")
    except ValueError:
        rest = {}
    worst, name = 0.0, ""
    for j in joints:
        saved = rest.get(short_name(j))
        if not saved:
            continue
        for a, b in zip(saved[0], cmds.getAttr(j + ".translate")[0]):
            if abs(a - b) > worst:
                worst, name = abs(a - b), short_name(j)
        for a, b in zip(saved[1], cmds.getAttr(j + ".rotate")[0]):
            turn = abs(math.remainder(a - b, 360.0)) if hasattr(math, "remainder") else abs(a - b)
            if turn * 0.1 > worst:
                worst, name = turn * 0.1, short_name(j)
    return worst, name


def _limb(sw, height):
    """Problems of one arm or leg: does the hand follow in IK, and does the chain turn in FK?"""
    name = read_meta(sw, "rtLimbName") or short_name(sw)
    bones = [b for b in (read_meta(sw, "rtBindJoints") or "").split(",") if b and cmds.objExists(b)]
    ctrl, blend = read_meta(sw, "rtIkCtrl"), sw + ".FK_IK_Blend"
    if len(bones) < 3 or not cmds.objExists(blend) or not ctrl or not cmds.objExists(ctrl):
        return [problem("limb_broken", "{}: parts of this limb's rig are missing".format(name),
                        "remove_rig, then build_rig")]
    out = []
    if not cmds.getAttr(blend, settable=True):
        return out  # animated or driven: left alone
    with _kept([blend] + [ctrl + "." + a for a in TURN]) as values:
        plugs = [ctrl + "." + a for a in TURN[:3]]
        if all(p in values for p in plugs):
            cmds.setAttr(blend, 1.0)
            start, before, at = _spot(bones[0]), _spot(bones[2]), _spot(ctrl)
            step = (start - before) * 0.12
            cmds.xform(ctrl, ws=True, t=list(at + step))
            off = (_spot(bones[2]) - before - step).length()
            if off > max(step.length() * 0.1, height * 1e-3):
                out.append(problem("ik_does_not_follow", "{}: the {} misses its IK control by {:.2f}".format(
                    name, short_name(bones[2]), off), "remove_rig, then build_rig"))
            for p in plugs:
                cmds.setAttr(p, values[p])
        fk = [c for c in (read_meta(sw, "rtFkCtrls") or "").split(",") if c and cmds.objExists(c)]
        if fk:
            turn = [fk[0] + "." + a for a in TURN[3:]]
            with _kept(turn) as angles:
                if angles:
                    cmds.setAttr(blend, 0.0)
                    before = _spot(bones[2])
                    for p in angles:
                        cmds.setAttr(p, angles[p] + 12.0)
                    if (_spot(bones[2]) - before).length() < height * 1e-3:
                        out.append(problem("fk_does_not_turn", "{}: the FK controls do not move the bones".format(name),
                                           "remove_rig, then build_rig"))
    return out


def _main(rig, joints, worn, height):
    main = read_meta(rig, "rtQuickRigMain")
    if not main or not cmds.objExists(main) or main == rig or not cmds.getAttr(main + ".tx", settable=True):
        return []
    step = om.MVector(height * 0.1, 0, 0)
    bones, skins = matrices(joints), {m: _points(m) for m in worn}
    with _kept([main + "." + a for a in TURN]):
        at = _spot(main)
        cmds.xform(main, ws=True, t=list(at + step))
        lazy = [short_name(j) for j, m in matrices(joints).items()
                if (om.MVector(m[12] - bones[j][12], m[13] - bones[j][13], m[14] - bones[j][14]) - step).length()
                > height * 0.01]
        bad = [short_name(m) for m in worn if any(
            (b - a - step).length() > height * 0.02 for a, b in zip(skins[m], _points(m)))]
    out = []
    if bad and lazy:  # a bone without mesh, such as the view centre of an MMD model, may stay where it is
        out.append(problem("bones_stay_behind", "{} bones do not follow the Main control: {}".format(
            len(lazy), ", ".join(lazy[:8])), "remove_rig, then build_rig"))
    elif bad:
        out.append(problem("mesh_moves_twice", "{} meshes do not move together with the bones: {}".format(
            len(bad), ", ".join(bad[:6])), "repair with kind='mesh_follow'"))
    return out


def run(joints, before=None, detection=None, textures=None, absent=(), progress=None):
    """{"problems": [...], "passed": [...]}. Serious problems have to be fixed before the job is done."""
    tell = progress or (lambda *_a: None)
    out, passed = [], []

    def step(name, found):
        out.extend(found)
        if not found:
            passed.append(name)

    height = _height(joints)
    rigs = character.rigs_of(joints)
    with unseen():
        if not rigs:
            step("rig", [problem("no_rig", "This character has no rig", "detect_rig, then build_rig")])
        else:
            rig = cmds.ls(rigs[0], long=True)[0]
            tell(10, "controls")
            controls = _controls(rig)
            off, keyed = rest_values(controls)
            step("controls at zero", [problem(
                "controls_not_at_zero", "{} controls are not at zero: {}".format(
                    len({p.rsplit(".", 1)[0] for p in off}),
                    ", ".join(sorted({short_name(p.rsplit(".", 1)[0]) for p in off})[:6])),
                "repair with kind='zero_controls'", serious=False)] if off else [])
            limbs = [s["node"] for s in limb_rig.list_fkik_switches() if s["node"].startswith(rig + "|")]
            with _kept(off):
                for plug in off:
                    cmds.setAttr(plug, 0.0)
                tell(25, "rest pose")
                if not keyed:
                    if before and before.get("joints"):
                        now, worst, name = matrices(before["joints"]), 0.0, ""
                        for j, m in now.items():
                            gap = max([abs(m[i] - before["joints"][j][i]) for i in (12, 13, 14)] + [
                                abs(m[i] - before["joints"][j][i]) * height * 0.05 for i in range(11)])
                            if gap > worst:
                                worst, name = gap, short_name(j)
                    else:
                        worst, name = _saved_rest(rig, joints)
                    step("rest pose", [problem(
                        "rest_pose_changed", "The rig moves the character at rest: {} by {:.3f} (height {:.0f})".format(
                            name, worst, height), "remove_rig, then build_rig")] if worst > height * 1e-3 else [])
                tell(40, "arms and legs")
                step("arms and legs", [p for sw in limbs for p in _limb(sw, height)])
                tell(65, "main control")
                step("main control", _main(rig, joints, meshes(joints), height) if not keyed else [])
            tops = {j.split("|")[1] for j in joints}
            loose = [m for m in {s.rsplit("|", 1)[0] for s in meshes(joints)}
                     if m.count("|") > 1 and m.split("|")[1] in tops and cmds.getAttr(m + ".inheritsTransform")]
            step("mesh groups", [problem(
                "mesh_moves_twice", "{} meshes would move twice when the character's group is moved: {}".format(
                    len(loose), ", ".join(short_name(m) for m in loose[:6])), "repair with kind='mesh_follow'",
                serious=False)] if loose else [])
            tell(80, "parts")
            if detection:
                kinds = [read_meta(sw, "rtKind") for sw in limbs]
                want = {"arm": sum(1 for x in detection["arms"].values() if x),
                        "leg": sum(1 for x in detection["legs"].values() if x)}
                step("all parts", [problem(
                    "limb_missing", "{} of {} {}s have controls".format(kinds.count(k), n, k),
                    "remove_rig, then build_rig") for k, n in want.items() if kinds.count(k) < n] + [
                    problem("not_detected", w, "Rename the bones of this part to standard names if the model has it "
                            "(translate_bones), then rebuild", serious=False) for w in detection.get("warnings", [])])
            loose = [c for c in organizer.scan_rig_organization().get("standalone_ctrls", [])]
            step("groups", [problem("loose_controls", "{} controls lie outside the groups".format(len(loose)),
                                    "organize", serious=False)] if loose else [])
            step("layers", [] if layers._ours() else [
                problem("no_layers", "Controls, bones and meshes have no display layers yet", "organize", serious=False)])
        tell(90, "cycles")
        new = [n for n in cycles() if n not in set((before or {}).get("cycles", ()))]
        step("cycles", [problem("cycle", "Nodes that depend on themselves: " + ", ".join(
            short_name(n) for n in new[:8]), "remove_rig, then build_rig" if rigs else "",
            serious=before is not None)] if new else [])
    if textures is not None:
        found = []
        if textures:
            files = [t["file"].replace("\\", "/").split("/")[-1] for t in textures]
            found.append(problem("textures", "{} textures are missing or unclear: {}".format(
                len(files), ", ".join(files[:6])), "check_textures, then fix_textures", serious=False, names=files))
        if absent:
            found.append(problem("textures", "{} texture files were not there at import: {}".format(
                len(absent), ", ".join(absent[:20])), "Nothing to repair. Name them in the summary.",
                serious=False, names=absent))
        step("textures", found)
    shapes = facial_rig.scene_blendshapes()
    morphs = sum(len(facial_rig.get_blendshape_targets(b)) for b in shapes)
    boards = cmds.ls("*.rtRoles", "*:*.rtRoles", objectsOnly=True) or []
    if morphs >= 4:
        step("face", [] if boards else [problem("no_face_board", "{} morphs have no face controls".format(morphs),
                                                "list_morphs, then build_face", serious=False)])
    tell(100, "done")
    return {"problems": out, "passed": passed}
