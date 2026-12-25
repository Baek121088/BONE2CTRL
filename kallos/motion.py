"""BONE2CTRL animation tools. All persistent solvers use native Maya nodes."""

import math

from maya import cmds as c
from maya.api.OpenMaya import MMatrix, MTransformationMatrix, MVector

from . import limb_rig as limb
from .limb_rig import _add_meta_attr as tag
from .limb_rig import _get_meta_attr as meta
from .limb_rig import world_pos as pos

TR = ["t" + a for a in "xyz"] + ["r" + a for a in "xyz"]
ROLL = "FootRoll BallRoll ToeRoll ToeWiggle HeelRoll FootBank HeelTwist ToeTwist".split()
SHOES = {
    "Barefoot": (42, 80),
    "Sneakers": (35, 70),
    "Boots": (12, 48),
    "High Heels": (20, 55),
    "Rigid Shoes": (0, 70),
}
CURVES = ["Linear", "Smooth", "Sharp", "Custom"]


def long(n):
    hits = c.ls(n, long=True) or []
    if len(hits) != 1:
        raise ValueError("Select one unambiguous node: " + str(n))
    return hits[0]


def parent(n):
    return long(n).rsplit("|", 1)[0]


def matrix(n, attr="worldMatrix[0]"):
    return MMatrix(c.getAttr(n + "." + attr)) if n else MMatrix()


def rot(m):
    return MTransformationMatrix(m).rotation(asQuaternion=True)


def key(n, attrs, before=False, step=False):
    now = c.currentTime(q=True)
    for a in attrs:
        p = n + "." + a
        if not c.objExists(p) or c.getAttr(p, lock=True) or not c.getAttr(p, settable=True):
            continue
        if before and c.keyframe(p, q=True, time=(now - 1, now - 1), kc=True):
            continue
        t = now - int(before)
        c.setKeyframe(
            p,
            time=t,
            value=c.getAttr(p, time=t) if before else c.getAttr(p),
            **({"ott": "step"} if step else {}),
        )


def pivots(foot):
    return {meta(n, "rtFootPivot"): n for n in limb.foot_pivot_controls(foot)}


def reset(foot, keyed=False):
    controls = [(foot, ROLL)] + [(x, TR[3:]) for x in pivots(foot).values()]
    for n, attrs in controls:
        for a in attrs:
            if c.objExists(n + "." + a) and c.getAttr(n + "." + a, settable=True):
                c.setAttr(n + "." + a, 0)
        if keyed:
            key(n, attrs)


def roll_curve(foot, source, prefix):
    c.addAttr(foot, ln="RollCurve", at="enum", en=":".join(CURVES), k=True)
    choice = c.createNode("choice", n=prefix + "_rollCurve")
    c.connectAttr(foot + ".RollCurve", choice + ".selector")
    c.connectAttr(source, choice + ".input[0]")
    for i, mode in enumerate(CURVES[1:], 1):
        ramp = c.createNode("remapValue", n=prefix + "_roll" + mode)
        c.connectAttr(source, ramp + ".inputValue")
        for j, (x, y) in enumerate([(0, 0), (1, 1)] + ([(0.35, 0.78)] if i == 2 else [])):
            v = ramp + ".value[%d].value_" % j
            c.setAttr(v + "Position", x)
            c.setAttr(v + "FloatValue", y)
            c.setAttr(v + "Interp", 2)
        c.connectAttr(ramp + ".outValue", choice + ".input[%d]" % i)
        if i == 3:
            tag(foot, "rtCustomRoll", ramp)
    return choice + ".output"


def pole(sw, pts, use_previous=True, hint=None):
    pv = meta(sw, "rtPvCtrl")
    start, mid, end = map(MVector, pts)
    axis = (end - start).normal()
    length = (mid - start).length() + (end - mid).length()

    def project(v):
        return v - axis * (axis * v)

    bend = project(mid - start)
    prev = project(MVector(pos(pv)) - mid)
    kind = meta(sw, "rtKind")
    ref = meta(sw, "rtIkGrp")
    default = MVector(0, 0, 1 if kind == "leg" else -1).rotateBy(rot(matrix(ref)))
    # Near extension retain the existing bend plane. A real FK bend must win.
    options = [MVector(hint)] if hint else []
    if use_previous and bend.length() < length * 0.003:
        options.append(prev)
    options.extend([bend, default, MVector.kYaxisVector, MVector.kXaxisVector])
    direction = next(project(v).normal() for v in options if project(v).length() > 1e-7)
    scale = c.getAttr(pv + ".PoleDistance") if c.objExists(pv + ".PoleDistance") else 1
    return list(mid + direction * max(length * 0.65, 1e-3) * scale)


def solve_toe(foot, fk, ik):
    wig = pivots(foot).get("ToeWiggle")
    if wig and min(len(fk), len(ik)) > 3:
        q = rot(matrix(ik[3])).inverse() * rot(matrix(fk[3]))
        new = rot(matrix(wig)) * q
        c.xform(wig, ws=True, rotation=[math.degrees(x) for x in new.asEulerRotation()])


def match(sw, to_ik, mode):
    fk = meta(sw, "rtFkJoints").split(",")
    ik = meta(sw, "rtIkJoints").split(",")
    foot = meta(sw, "rtIkCtrl")
    pv = meta(sw, "rtPvCtrl")
    controls = [(sw, ["FK_IK_Blend"])]
    controls.extend((n, TR + ["Length"]) for n in meta(sw, "rtFkCtrls").split(","))
    controls.extend(
        [(pv, TR[:3] + ["Pin", "PoleTwist"]), (foot, TR + ROLL + ["UpperLength", "LowerLength", "Softness"])]
    )
    controls.extend((n, TR[3:]) for n in pivots(foot).values())
    if to_ik and space_lock(foot):
        raise ValueError("Unlock foot before matching IK.")
    keyed = mode == "Switch + Key"
    if keyed:
        for n, attrs in controls:
            key(n, attrs, True, n == sw)
    if to_ik:
        for i, a in enumerate(["UpperLength", "LowerLength"]):
            fc = meta(sw, "rtFkCtrls").split(",")[i]
            if c.objExists(foot + "." + a) and c.objExists(fc + ".Length"):
                c.setAttr(foot + "." + a, c.getAttr(fc + ".Length"))
        if c.objExists(pv + ".Pin"):
            c.setAttr(pv + ".Pin", 0)
        limb.snap_ik_to_fk(sw, mode != "Match")
    else:
        limb.snap_fk_to_ik(sw, mode != "Match")
    if keyed:
        for n, attrs in controls:
            key(n, attrs, step=n == sw)
    pairs = list(zip(fk, ik))
    error = max((MVector(pos(a)) - MVector(pos(b))).length() for a, b in pairs)
    angle = max(
        math.degrees(2 * math.acos(min(1, abs((rot(matrix(a)).inverse() * rot(matrix(b))).w))))
        for a, b in pairs
    )
    report = "Δ %.4f   /   %.2f°" % (error, angle)
    if error > 0.01 or angle > 1:
        c.warning("IK/FK " + report)
    return report


def product(items):
    mm = c.createNode("multMatrix", n="kallosSpaceMatrix#")
    for i, item in enumerate(items):
        dst = mm + ".matrixIn[%d]" % i
        if isinstance(item, str):
            c.connectAttr(item, dst)
        else:
            c.setAttr(dst, *list(item), type="matrix")
    return mm + ".matrixSum"


def switch_space(node, target=None, lock="", keyed=True, original=False):
    """Immutable offset per event. Keep earlier keyed spaces intact, including repeat visits."""
    node = long(node)
    target = long(target) if target else None
    if target and (
        target == node
        or target.startswith(node + "|")
        or node in (c.listHistory(target, allConnections=True) or [])
    ):
        raise ValueError("Choose a target independent of this control.")
    op = node + ".offsetParentMatrix"
    selector = node + ".KallosSpace"
    choice = c.connectionInfo(op, sfd=True).split(".")[0]
    if choice and (not c.objExists(selector) or c.nodeType(choice) != "choice"):
        raise ValueError("Offset matrix already driven.")
    if lock and lock != "Full" and lock not in pivots(node):
        raise ValueError("No matching foot pivot.")
    if original and not choice:
        return 0
    if not choice:
        c.addAttr(node, ln="KallosSpace", at="long", min=0, k=True)
        choice = c.createNode("choice", n="kallosSpaces#")
        c.connectAttr(product([matrix(node, "offsetParentMatrix")]), choice + ".input[0]")
        c.connectAttr(selector, choice + ".selector")
        c.connectAttr(choice + ".output", op)
    if keyed:
        key(node, ["KallosSpace"], True, True)
        key(node, TR, True)
    old = matrix(node)
    prior = space_lock(node)
    index = int(prior.split(":")[-1]) if prior else 0
    if not original:
        index = max(c.getAttr(choice + ".input", mi=True)) + 1
        ref = [target + ".worldMatrix[0]"] if target else []
        ref.append(parent(node) + ".worldInverseMatrix[0]" if parent(node) else MMatrix())
        base = matrix(node, "matrix").inverse() * old * matrix(target).inverse()
        if lock in ("Heel", "Ball", "ToeTip"):
            contact = long(pivots(node)[lock])
            chain = []
            if not contact.startswith(node + "|"):
                raise ValueError("Pivot is outside the foot hierarchy.")
            while contact != node:
                chain.append(contact + ".matrix")
                contact = parent(contact)
            chain.append(node + ".matrix")
            anchor = matrix(pivots(node)[lock]) * matrix(target).inverse()
            # Cancel only translation. Orientation remains animator driven.
            fixed = matrix(node, "offsetParentMatrix")
            fixed[12] = fixed[13] = fixed[14] = 0
            diff = c.createNode("plusMinusAverage", n="kallosContact#")
            c.setAttr(diff + ".operation", 2)
            for i, m in enumerate(([anchor] + ref, chain + [fixed])):
                dm = c.createNode("decomposeMatrix")
                c.connectAttr(product(m), dm + ".inputMatrix")
                c.connectAttr(dm + ".outputTranslate", diff + ".input3D[%d]" % i)
            cm = c.createNode("composeMatrix")
            c.connectAttr(diff + ".output3D", cm + ".inputTranslate")
            result = product([fixed, cm + ".outputMatrix"])
        elif lock == "Full":
            result = product([node + ".inverseMatrix", old * matrix(target).inverse()] + ref)
        else:
            result = product([base] + ref)
        c.connectAttr(result, choice + ".input[%d]" % index)
        if lock:
            previous = int(prior.split(":")[-1]) if prior else c.getAttr(selector)
            tag(node, "rtContact%d" % index, lock + ":" + str(previous))
    c.setAttr(selector, index)
    if original:
        if not c.getAttr(node + ".rx", lock=True):
            c.xform(node, ws=True, rotation=[math.degrees(a) for a in rot(old).asEulerRotation()])
        c.xform(node, ws=True, t=list(old)[12:15])
    if keyed:
        key(node, ["KallosSpace"], step=True)
        key(node, TR)
    return index


def _dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def detect(points):
    a, b = points["end"], points.get("ball")
    p = pos(a)
    length = sum(_dist(pos(points[k]), pos(points[j])) for k, j in [("start", "mid"), ("mid", "end")])
    unit = limb.char_unit(a)
    q = pos(b) if b else [p[0], max(p[1] * 0.4, 2 * unit), p[2] + max(length * 0.12, 6 * unit)]
    t = limb._estimate_toe_tip(p, q, max(math.hypot(q[0] - p[0], q[2] - p[2]), 5 * unit), b or "")
    info = limb._detect_foot_contact_points(a, b or "", p, q, t, 1 if p[0] >= 0 else -1)
    return info, q


CONTACT = {"Heel": "p_heel", "ToeTip": "p_toe_piv", "BankIn": "p_bank_in", "BankOut": "p_bank_out"}


def guides(owner):
    return {
        meta(g, "rtGuideKey"): g
        for g in c.listConnections(owner + ".message", s=False, d=True, type="transform") or []
        if c.objExists(g + ".rtGuideKey") and c.isConnected(owner + ".message", g + ".rtGuideOwner")
    }


def make_guides(owner, points=None):
    existing = guides(owner)
    if existing:
        c.select(list(existing.values()))
        return
    if points:
        info, q = detect(points)
        coords = {k: info[v] for k, v in CONTACT.items()}
        coords["Ball"] = q
    else:
        check_neutral(owner)
        coords = {k: pos(v) for k, v in pivots(owner).items() if k != "ToeWiggle"}
    size = _dist(coords["Heel"], coords["ToeTip"]) * 0.06
    for k, v in coords.items():
        g = c.spaceLocator(n="Kallos_" + k + "_Guide#")[0]
        c.addAttr(g, ln="rtGuideOwner", at="message")
        c.connectAttr(owner + ".message", g + ".rtGuideOwner")
        tag(g, "rtGuideKey", k)
        tag(g, "rtGuideRest", ",".join(map(str, v)))
        c.xform(g, ws=True, t=v)
        shape = c.listRelatives(g, s=True)[0]
        c.setAttr(shape + ".localScale", size, size, size)
        c.setAttr(shape + ".overrideEnabled", 1)
        c.setAttr(shape + ".overrideColor", 17 if k == "Ball" else 18)
        c.setAttr(g + ".displayHandle", 1)
    c.select(list(guides(owner).values()))


def guide_action(owner, action, other=None, height=0):
    items = guides(owner)
    if not items:
        raise ValueError("Create guides first.")
    if action == "Discard":
        c.delete(list(items.values()))
        return
    if action == "Mirror" and not guides(other):
        make_guides(other)
    for k, g in items.items():
        v = pos(g)
        if action == "Reset":
            v = list(map(float, meta(g, "rtGuideRest").split(",")))
        if action == "Ground" and k != "Ball":
            v[1] = height
        if action == "Mirror":
            g = guides(other)[k]
            v[0] *= -1
        c.xform(g, ws=True, t=v)


def guide_contact(ankle, info):
    gs = guides(ankle)
    for k, v in CONTACT.items():
        if k in gs:
            info[v] = pos(gs[k])
    if "Heel" in gs:
        info["ground_y"] = info["p_heel"][1]
    if "Ball" in gs:
        info["guideBall"] = pos(gs["Ball"])
    return info


def apply_guides(foot):
    gs = guides(foot)
    if not gs:
        raise ValueError("Create guides first.")
    controls = pivots(foot)
    check_neutral(foot)
    for k, ctrl in controls.items():
        g = gs["Ball" if k == "ToeWiggle" else k]
        off = parent(parent(ctrl))
        children = c.listRelatives(ctrl, c=True, type="transform", f=True) or []
        saved = {x: pos(x) for x in children}
        c.xform(off, ws=True, t=pos(g))
        for x, p in saved.items():
            c.xform(x, ws=True, t=p)
    limb.refresh_toe_contact(foot)
    guide_action(foot, "Discard")


def diagnostics(det):
    lines = []
    skinned = limb._get_skinned_joint_set()
    for side, part in det["legs"].items():
        if not part:
            continue
        bend = limb._limb_bend_angle(*(pos(part[a]) for a in ("start", "mid", "end")))
        info, _ = detect(part)
        lines.append(
            "%s   %.2f°%s   •   %s   •   %s"
            % (
                side,
                bend,
                "  ! PV" if bend < 8 else "",
                "mesh" if info["from_mesh"] else "estimated",
                "toe weighted"
                if part.get("ball") and info["ball_skinned"] and long(part["ball"]) in skinned
                else "! check toe weights",
            )
        )
    from . import expressions

    if c.ls(type="blendShape"):
        rows = expressions.mapping("__ALL__")
        lines.append("Morphs   %d   •   Review   %d" % (len(rows), sum(r[2] == "Other" for r in rows)))
    lines.append(
        "D bones   %d"
        % sum(1 for j in c.ls(type="joint") if any(s in j for s in ("足D", "ひざD", "足首D", "_D_", "_MMD_")))
    )
    return lines


def twist_setup(driver, joints, axis, weights=None):
    """Distribute the driver's local axial delta only to free helper channels."""
    driver = long(driver)
    joints = [long(n) for n in joints]
    if not joints or any(driver == n or driver.startswith(n + "|") for n in joints):
        raise ValueError("Choose independent twist helpers after the driver.")
    channel = ".rotate" + axis
    plugs = [j + channel for j in joints]
    if any(c.getAttr(p, lock=True) or c.connectionInfo(p, isDestination=True) for p in plugs):
        raise ValueError("Twist channel locked or driven. Existing connections kept.")
    if weights is None:
        weights = [(i + 1) / (len(joints) + 1) for i in range(len(joints))]
    if len(weights) != len(joints) or any(not 0 <= v <= 1 for v in weights):
        raise ValueError("One ratio per helper, 0–1.")
    src = driver + channel
    delta = c.createNode("addDoubleLinear", n="kallosTwistDelta#")
    c.connectAttr(src, delta + ".input1")
    c.setAttr(delta + ".input2", -c.getAttr(delta + ".input1"))
    for j, p, w in zip(joints, plugs, weights):
        if not c.objExists(j + ".TwistRatio"):
            c.addAttr(j, ln="TwistRatio", at="double", min=0, max=1, dv=w, k=True)
        c.setAttr(j + ".TwistRatio", w)
        mult = c.createNode("multDoubleLinear", n="kallosTwistRatio#")
        c.connectAttr(delta + ".output", mult + ".input1")
        c.connectAttr(j + ".TwistRatio", mult + ".input2")
        offset = c.createNode("addDoubleLinear", n="kallosTwistRest#")
        c.connectAttr(p, offset + ".input2")
        rest = c.getAttr(offset + ".input2")
        c.disconnectAttr(p, offset + ".input2")
        c.setAttr(offset + ".input2", rest)
        c.connectAttr(mult + ".output", offset + ".input1")
        c.connectAttr(offset + ".output", p)


def shoe_rest(foot, save=False):
    """Capture neutral pivots in control space so placement survives a root move."""
    import json

    from maya.api.OpenMaya import MPoint

    check_neutral(foot)
    label = "rtShoeRest"
    if save:
        inverse = matrix(foot).inverse()
        coords = {k: list(MPoint(*pos(v)) * inverse)[:3] for k, v in pivots(foot).items() if k != "ToeWiggle"}
        tag(
            foot,
            label,
            json.dumps(
                {
                    "points": coords,
                    "angles": [c.getAttr(foot + "." + k) for k in ("RollBreakAngle", "ToeStraightAngle")],
                }
            ),
        )
        return
    saved = meta(foot, label)
    if not saved:
        raise ValueError("Save a neutral shoe layout first.")
    if guides(foot):
        raise ValueError("Finish or discard the current guides first.")
    data = json.loads(saved)
    make_guides(foot)
    items = guides(foot)
    for k, v in data["points"].items():
        c.xform(items[k], ws=True, t=list(MPoint(*v) * matrix(foot))[:3])
    apply_guides(foot)
    for name, v in zip(("RollBreakAngle", "ToeStraightAngle"), data["angles"]):
        c.setAttr(foot + "." + name, v)


def check_neutral(foot):
    if space_lock(foot):
        raise ValueError("Unlock foot first.")
    controls = pivots(foot)
    if not controls:
        raise ValueError("Build foot pivots first.")
    if any(
        abs(c.getAttr(n + "." + a)) > 1e-5
        for n, attrs in [(foot, ROLL)] + [(x, TR[3:]) for x in controls.values()]
        for a in attrs
    ):
        raise ValueError("Reset foot roll and pivots before editing guides.")


def space_lock(n):
    if not c.objExists(n + ".KallosSpace"):
        return ""
    return meta(n, "rtContact%d" % c.getAttr(n + ".KallosSpace"))
