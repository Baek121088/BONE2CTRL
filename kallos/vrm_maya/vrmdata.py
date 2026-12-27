"""VRM-specific data in Maya: metadata on the root, humanoid joint labels,
an expression controller that drives the blendShapes, and spring / collider /
look-at / constraint definitions stored as JSON with Maya node names."""

import maya.cmds as cmds

from ..math_utils import node_kind
from .util import safe_attr_names, set_string

# Maya joint label "type" enum
_JOINT_TYPE = [
    ("hips", 1), ("UpperLeg", 2), ("LowerLeg", 3), ("Foot", 4), ("Toes", 5), ("spine", 6), ("chest", 6),
    ("upperChest", 6), ("neck", 7), ("head", 8), ("Shoulder", 9), ("UpperArm", 10), ("LowerArm", 11),
    ("Hand", 12), ("Thumb", 14), ("Index", 19), ("Middle", 20), ("Ring", 21), ("Little", 22),
]


def label_humanoid(vrm, node_paths):
    for bone, node in vrm.humanoid.bones.items():
        path = node_paths.get(node)
        if path is None:
            continue
        set_string(path, "vrm_humanBone", bone)
        if cmds.nodeType(path) != "joint":
            continue
        side = 1 if bone.startswith("left") else 2 if bone.startswith("right") else 0
        jtype = 18
        for key, t in _JOINT_TYPE:
            if key in bone:
                jtype = t
                break
        cmds.setAttr(path + ".side", side)
        cmds.setAttr(path + ".type", jtype)
        if jtype == 18:
            cmds.setAttr(path + ".otherType", bone, type="string")


def build_expression_controller(vrm, root, morph_plugs, warnings, drive=True):
    """Transform with one 0..1 attribute per expression.

    morph_plugs: {(node index, morph index): 'blendShape.weight[i]'}.
    Each blendShape weight becomes sum(expression * bind weight) over the
    expressions that use it (direct connection when there is just one bind
    of weight 1).
    """
    if not vrm.expressions:
        return None
    ctrl = cmds.createNode("transform", name="VRM_Expressions", parent=root, skipSelect=True)
    ctrl = cmds.ls(ctrl, long=True)[0]
    for a in ("translate", "rotate", "scale"):
        for c in "XYZ":
            cmds.setAttr("%s.%s%s" % (ctrl, a, c), keyable=False, channelBox=False)
    cmds.setAttr(ctrl + ".visibility", keyable=False, channelBox=False)
    names = safe_attr_names([e.name for e in vrm.expressions], "expr_")
    drivers = {}
    for e, attr in zip(vrm.expressions, names):
        cmds.addAttr(ctrl, longName=attr, niceName=e.name, attributeType="double", min=0.0, max=1.0,
                     defaultValue=0.0, keyable=True)
        for b in e.morph_binds:
            plug = morph_plugs.get((b.node, b.index))
            if plug is None:
                warnings.append("expression %s: morph bind node %s index %d has no blendShape target"
                                % (e.name, b.node, b.index))
                continue
            drivers.setdefault(plug, []).append(("%s.%s" % (ctrl, attr), b.weight))
    if drive:
        for plug, srcs in drivers.items():
            if cmds.listConnections(plug, source=True, destination=False):
                continue
            if len(srcs) == 1 and srcs[0][1] == 1.0:
                cmds.connectAttr(srcs[0][0], plug, force=True)
                continue
            sums = cmds.createNode("plusMinusAverage", name="vrmExprSum", skipSelect=True) if len(srcs) > 1 else None
            for i, (src, w) in enumerate(srcs):
                out = src
                if w != 1.0:
                    m = cmds.createNode(node_kind("multDoubleLinear"), name="vrmExprWeight", skipSelect=True)
                    cmds.connectAttr(src, m + ".input1")
                    cmds.setAttr(m + ".input2", w)
                    out = m + ".output"
                if sums:
                    cmds.connectAttr(out, "%s.input1D[%d]" % (sums, i))
                else:
                    cmds.connectAttr(out, plug, force=True)
            if sums:
                cmds.connectAttr(sums + ".output1D", plug, force=True)
    set_string(ctrl, "vrm_expressions", ([{
        "name": e.name, "attr": a, "preset": e.preset, "isBinary": e.is_binary,
        "morphBinds": e.morph_binds, "materialColorBinds": e.material_color_binds,
        "textureTransformBinds": e.texture_transform_binds, "overrideBlink": e.override_blink,
        "overrideLookAt": e.override_look_at, "overrideMouth": e.override_mouth,
        "unsupportedMaterialValues": e.unsupported_material_values, "sourceName": e.source_name}
        for e, a in zip(vrm.expressions, names)]))
    return ctrl


def store_root_data(doc, root, node_paths):
    vrm = doc.vrm
    nodes_by_index = {i: p.split("|")[-1] for i, p in node_paths.items()}

    def nm(i):
        return nodes_by_index.get(i) if i is not None else None

    set_string(root, "vrm_kind", doc.kind)
    set_string(root, "vrm_spec_version", vrm.spec_version or "")
    set_string(root, "vrm_import", (doc.import_metadata()))
    set_string(root, "vrm_meta", (vrm.meta))
    set_string(root, "vrm_meta_raw", (vrm.meta_raw))
    set_string(root, "vrm_humanoid", ({b: nm(n) for b, n in vrm.humanoid.bones.items()}))
    set_string(root, "vrm_first_person", ({
        "firstPersonBone": nm(vrm.first_person.first_person_bone),
        "annotations": [{"node": nm(a.node), "type": a.type} for a in vrm.first_person.annotations]}))
    set_string(root, "vrm_look_at", (vrm.look_at))
    set_string(root, "vrm_spring_bone", ({
        "colliders": [dict(node=nm(c.node), shape=c.shape, offset=c.offset, radius=c.radius, tail=c.tail,
                           normal=c.normal, inside=c.inside) for c in vrm.colliders],
        "colliderGroups": [dict(name=g.name, colliders=g.colliders) for g in vrm.collider_groups],
        "springs": [dict(name=s.name, center=nm(s.center), colliderGroups=s.collider_groups,
                         vrm0VirtualTail=s.vrm0_virtual_tail,
                         joints=[dict(node=nm(j.node), hitRadius=j.hit_radius, stiffness=j.stiffness,
                                      gravityPower=j.gravity_power, gravityDir=j.gravity_dir,
                                      dragForce=j.drag_force) for j in s.joints]) for s in vrm.springs]}))
    set_string(root, "vrm_constraints", ([dict(node=nm(c.node), type=c.type, source=nm(c.source),
                                                      axis=c.axis, weight=c.weight) for c in vrm.constraints]))
    if vrm.animation:
        set_string(root, "vrm_animation_map", ({
            "humanoid": {k: nm(v) for k, v in vrm.animation.get("humanoid", {}).items()},
            "expressions": {k: nm(v) for k, v in vrm.animation.get("expressions", {}).items()},
            "lookAt": nm(vrm.animation.get("lookAt"))}))
    # the complete source glTF JSON (buffers stay in the source file, identified by sha256)
    set_string(root, "vrm_gltf_json", (doc.gltf))
    set_string(root, "vrm_warnings", (doc.warnings))
