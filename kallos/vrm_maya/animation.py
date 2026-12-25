"""glTF animation -> Maya animCurves (keys at the source times, in seconds)."""

import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma
import maya.cmds as cmds

from .util import node_mobject

_TANGENT = {"LINEAR": oma.MFnAnimCurve.kTangentLinear, "STEP": oma.MFnAnimCurve.kTangentStep,
            "CUBICSPLINE": oma.MFnAnimCurve.kTangentAuto}


def _key(plug_name, times, values, interp):
    plug = om.MSelectionList()
    plug.add(plug_name)
    p = plug.getPlug(0)
    fn = oma.MFnAnimCurve()
    fn.create(p)
    tin = _TANGENT.get(interp, oma.MFnAnimCurve.kTangentLinear)
    tout = tin
    if interp == "STEP":
        tin = oma.MFnAnimCurve.kTangentLinear
    fn.addKeys([om.MTime(t, om.MTime.kSeconds) for t in times], values, tin, tout)
    return fn.name()


def build_animation(doc, anim, node_paths, morph_targets_by_node, warnings):
    """Key one glTF animation. morph_targets_by_node: {node index: [blendShape weight plugs]}."""
    start, end = None, None
    rotation_curves = []
    cubic = False
    for ch in anim.channels:
        path = node_paths.get(ch.node)
        if path is None or not ch.times:
            continue
        stride = 3 if ch.interpolation == "CUBICSPLINE" else 1
        cubic = cubic or stride == 3
        comps = ch.components
        vals = ch.values
        n = len(ch.times)
        # CUBICSPLINE stores (in-tangent, value, out-tangent); keep the values, Maya auto tangents
        keys = [vals[(i * stride + (1 if stride == 3 else 0)) * comps:(i * stride + (1 if stride == 3 else 0)) * comps
                     + comps] for i in range(n)]
        start = min(ch.times[0], start) if start is not None else ch.times[0]
        end = max(ch.times[-1], end) if end is not None else ch.times[-1]
        if ch.path == "translation":
            for c, ax in enumerate("XYZ"):
                _key("%s.translate%s" % (path, ax), ch.times, [k[c] for k in keys], ch.interpolation)
        elif ch.path == "scale":
            for c, ax in enumerate("XYZ"):
                _key("%s.scale%s" % (path, ax), ch.times, [k[c] for k in keys], ch.interpolation)
        elif ch.path == "rotation":
            eulers, prev = [], None
            for k in keys:
                e = om.MQuaternion(*k).normal().asEulerRotation()
                if prev is not None:
                    e = e.closestSolution(prev)
                eulers.append(e)
                prev = e
            for c, ax in enumerate("xyz"):
                rotation_curves.append(_key("%s.rotate%s" % (path, ax.upper()), ch.times,
                                            [getattr(e, ax) for e in eulers], ch.interpolation))
        elif ch.path == "weights":
            plugs = morph_targets_by_node.get(ch.node, [])
            for t, plug in enumerate(plugs):
                if t >= comps:
                    break
                if cmds.listConnections(plug, source=True, destination=False):
                    warnings.append("morph weight %s is driven by an expression; animation key skipped" % plug)
                    continue
                _key(plug, ch.times, [k[t] for k in keys], ch.interpolation)
    if cubic:
        warnings.append("CUBICSPLINE animation keyed with Maya auto tangents (source tangents kept in file)")
    if rotation_curves:
        # glTF interpolates rotations as quaternions
        try:
            cmds.rotationInterpolation(rotation_curves, convert="quaternionSlerp")
        except RuntimeError:
            pass
    if start is not None:
        fps = om.MTime(1.0, om.MTime.kSeconds).asUnits(om.MTime.uiUnit())
        cmds.playbackOptions(minTime=start * fps, maxTime=end * fps,
                             animationStartTime=start * fps, animationEndTime=end * fps)
