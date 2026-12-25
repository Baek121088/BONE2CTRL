"""VRM 1.0 (VRMC_vrm and companion extensions) and 1.0-beta -> unified model.

Handled extensions: VRMC_vrm, VRMC_springBone (+ VRMC_springBone_extended_collider,
VRMC_springBone_limit kept raw), VRMC_node_constraint, VRMC_materials_mtoon
(materials.py), VRMC_materials_hdr_emissiveMultiplier, and the 1.0-beta
variants (array-style humanBones / expressions, VRMC_node_collider).
"""

from .model import (Collider, ColliderGroup, Expression, FirstPerson, FirstPersonAnnotation, Humanoid, LookAt,
                    MaterialColorBind, MorphBind, NodeConstraint, RangeMap, Spring, SpringJoint,
                    TextureTransformBind, VrmModel)
from .names import EXPRESSION_PRESETS, THUMB_RENAME

_OVERRIDE = ("none", "block", "blend")


def _valid(n, count):
    return isinstance(n, int) and 0 <= n < count


# ----------------------------------------------------------------- humanoid
def parse_humanoid(h, nodes, warnings):
    hum = Humanoid(raw=h)
    bones = h.get("humanBones") or {}
    items = []
    if isinstance(bones, dict):
        items = [(k, (v or {}).get("node")) for k, v in bones.items()]
    elif isinstance(bones, list):     # 1.0-beta
        items = [(b.get("bone"), b.get("node")) for b in bones]
    beta_thumbs = any(k in ("leftThumbIntermediate", "rightThumbIntermediate") for k, _ in items)
    for name, node in items:
        if not name or not _valid(node, len(nodes)):
            continue
        new = THUMB_RENAME.get(name, name) if beta_thumbs else name
        if new in hum.bones:
            warnings.append("humanoid bone %s defined twice; first kept" % new)
            continue
        hum.bones[new] = node
        hum.source_names[new] = name
    return hum


# ----------------------------------------------------------------- expressions
def _expression(name, preset, d, scene):
    e = Expression(name=name, preset=preset, is_binary=bool(d.get("isBinary", False)), source_name=name, raw=d)
    nodes = scene.nodes
    for b in d.get("morphTargetBinds", []):
        node = b.get("node")
        mesh = nodes[node].mesh if _valid(node, len(nodes)) else None
        e.morph_binds.append(MorphBind(node, mesh, int(b.get("index", 0)), float(b.get("weight", 0.0))))
    for b in d.get("materialColorBinds", []):
        e.material_color_binds.append(MaterialColorBind(int(b.get("material", -1)), b.get("type", "color"),
                                                        list(b.get("targetValue", [0, 0, 0, 0]))))
    for b in d.get("textureTransformBinds", []):
        e.texture_transform_binds.append(TextureTransformBind(int(b.get("material", -1)),
                                                              list(b.get("scale", [1.0, 1.0])),
                                                              list(b.get("offset", [0.0, 0.0]))))
    for attr, key, beta_key in (("override_blink", "overrideBlink", "ignoreBlink"),
                                ("override_look_at", "overrideLookAt", "ignoreLookAt"),
                                ("override_mouth", "overrideMouth", "ignoreMouth")):
        v = d.get(key)
        if v in _OVERRIDE:
            setattr(e, attr, v)
        elif d.get(beta_key):
            setattr(e, attr, "block")
    return e


def parse_expressions(ex, scene):
    out = []
    if isinstance(ex, dict):
        for name, d in (ex.get("preset") or {}).items():
            out.append(_expression(name, name if name in EXPRESSION_PRESETS else None, d or {}, scene))
        for name, d in (ex.get("custom") or {}).items():
            out.append(_expression(name, None, d or {}, scene))
    elif isinstance(ex, list):        # 1.0-beta
        used = set()
        for i, d in enumerate(ex):
            preset = d.get("preset")
            preset = preset if preset in EXPRESSION_PRESETS else None
            name = d.get("name") or preset or "expression_%d" % i
            if preset and preset in used:
                preset = None
            used.add(preset or name)
            out.append(_expression(name, preset, d, scene))
    return out


# ----------------------------------------------------------------- first person / look at
def parse_first_person(fp, nodes):
    first = FirstPerson(raw=fp)
    for a in fp.get("meshAnnotations", []):
        node = a.get("node")
        if _valid(node, len(nodes)):
            t = a.get("type") or a.get("firstPersonType") or "auto"
            first.annotations.append(FirstPersonAnnotation(node, t))
    return first


def parse_look_at(la, space):
    look = LookAt(raw=la)
    look.type = la.get("type") or la.get("lookAtType") or "bone"
    off = la.get("offsetFromHeadBone") or [0.0, 0.06, 0.0]
    look.offset_from_head_bone = space.point(off)
    default_out = 1.0 if look.type == "expression" else 10.0
    for attr, key, beta in (("horizontal_inner", "rangeMapHorizontalInner", "lookAtHorizontalInner"),
                            ("horizontal_outer", "rangeMapHorizontalOuter", "lookAtHorizontalOuter"),
                            ("vertical_down", "rangeMapVerticalDown", "lookAtVerticalDown"),
                            ("vertical_up", "rangeMapVerticalUp", "lookAtVerticalUp")):
        d = la.get(key) or la.get(beta) or {}
        inp = d.get("inputMaxValue", d.get("xRange", 90.0))
        outp = d.get("outputScale", d.get("yRange", default_out))
        setattr(look, attr, RangeMap(max(float(inp), 0.01), float(outp), d.get("curve")))
    return look


# ----------------------------------------------------------------- spring bones
def _shape(node, shape, space, raw):
    if "sphere" in shape:
        s = shape["sphere"]
        return Collider(node, "sphere", space.point(s.get("offset", [0, 0, 0])),
                        space.length(float(s.get("radius", 0.0))), inside=bool(s.get("inside", False)), raw=raw)
    if "capsule" in shape:
        s = shape["capsule"]
        return Collider(node, "capsule", space.point(s.get("offset", [0, 0, 0])),
                        space.length(float(s.get("radius", 0.0))), tail=space.point(s.get("tail", [0, 0, 0])),
                        inside=bool(s.get("inside", False)), raw=raw)
    if "plane" in shape:
        s = shape["plane"]
        return Collider(node, "plane", space.point(s.get("offset", [0, 0, 0])),
                        normal=space.direction(s.get("normal", [0, 0, 1])), raw=raw)
    return None


def parse_springs(gltf, scene, space, warnings):
    nodes = scene.nodes
    sb = (gltf.get("extensions") or {}).get("VRMC_springBone") or {}
    colliders, groups, springs = [], [], []
    index_map = {}
    for ci, c in enumerate(sb.get("colliders", [])):
        node = c.get("node")
        if not _valid(node, len(nodes)):
            warnings.append("spring collider %d has invalid node" % ci)
            continue
        ext = (c.get("extensions") or {}).get("VRMC_springBone_extended_collider")
        col = _shape(node, (ext or {}).get("shape") or {}, space, c) if ext else None
        if col is None:
            col = _shape(node, c.get("shape") or {}, space, c)
        if col is None:
            warnings.append("spring collider %d has no known shape" % ci)
            continue
        index_map[ci] = len(colliders)
        colliders.append(col)

    # 1.0-beta: colliders live on nodes (VRMC_node_collider)
    beta_groups = {}
    for n in nodes:
        nc = (n.raw.get("extensions") or {}).get("VRMC_node_collider")
        if not nc:
            continue
        idx = []
        for shape in nc.get("shapes", []):
            col = _shape(n.index, shape, space, shape)
            if col is not None:
                colliders.append(col)
                idx.append(len(colliders) - 1)
        beta_groups[n.index] = len(groups)
        groups.append(ColliderGroup("collider_%s" % n.name, idx, raw=nc))

    for gi, g in enumerate(sb.get("colliderGroups", [])):
        idx = [index_map[c] for c in g.get("colliders", []) if c in index_map]
        groups.append(ColliderGroup(g.get("name") or "colliderGroup_%d" % gi, idx, raw=g))
    group_offset = len(beta_groups)

    for si, s in enumerate(sb.get("springs", [])):
        joints = []
        for j in s.get("joints", []):
            node = j.get("node")
            if not _valid(node, len(nodes)):
                continue
            joints.append(SpringJoint(node, space.length(float(j.get("hitRadius", 0.0))),
                                      float(j.get("stiffness", 1.0)), float(j.get("gravityPower", 0.0)),
                                      space.direction(j.get("gravityDir", [0.0, -1.0, 0.0])),
                                      float(j.get("dragForce", 0.5)), raw=j))
        cgs = []
        for g in s.get("colliderGroups", []):
            if sb.get("colliderGroups") is not None and isinstance(g, int) and 0 <= g < len(sb["colliderGroups"]):
                cgs.append(g + group_offset)
            elif g in beta_groups:        # beta: spring lists collider nodes
                cgs.append(beta_groups[g])
        center = s.get("center")
        springs.append(Spring(s.get("name") or "spring_%d" % si, joints, cgs,
                              center if _valid(center, len(nodes)) else None, raw=s))
    return colliders, groups, springs, sb


def parse_constraints(scene, space):
    out = []
    for n in scene.nodes:
        c = ((n.raw.get("extensions") or {}).get("VRMC_node_constraint") or {}).get("constraint") or {}
        for kind, axis_key in (("roll", "rollAxis"), ("aim", "aimAxis"), ("rotation", None)):
            if kind in c:
                d = c[kind]
                axis = d.get(axis_key) if axis_key else None
                out.append(NodeConstraint(n.index, kind, d.get("source"), space.axis_name(axis),
                                          float(d.get("weight", 1.0)), raw=d))
    return out


def parse_vrm1(gltf, scene, space, warnings, is_beta=False):
    ext = gltf["extensions"]["VRMC_vrm"]
    model = VrmModel(kind="vrm1", spec_version=str(ext.get("specVersion", "1.0")), is_beta=is_beta,
                     exporter=(gltf.get("asset") or {}).get("generator"))
    model.raw_extensions = {k: v for k, v in (gltf.get("extensions") or {}).items() if k.startswith("VRMC_")}
    model.meta_raw = ext.get("meta") or {}
    model.meta = dict(model.meta_raw)
    model.humanoid = parse_humanoid(ext.get("humanoid") or {}, scene.nodes, warnings)
    model.expressions = parse_expressions(ext.get("expressions") or {}, scene)
    model.first_person = parse_first_person(ext.get("firstPerson") or {}, scene.nodes)
    model.look_at = parse_look_at(ext.get("lookAt") or {}, space)
    model.colliders, model.collider_groups, model.springs, _ = parse_springs(gltf, scene, space, warnings)
    model.constraints = parse_constraints(scene, space)
    if is_beta:
        warnings.append("VRM 1.0-beta file: loaded with beta compatibility rules")
    return model


def parse_vrma(gltf, scene, space, warnings):
    """VRMC_vrm_animation: maps humanoid bones / expressions / lookAt to nodes."""
    ext = gltf["extensions"]["VRMC_vrm_animation"]
    model = VrmModel(kind="vrma", spec_version=str(ext.get("specVersion", "1.0")),
                     raw_extensions={"VRMC_vrm_animation": ext})
    hb = ((ext.get("humanoid") or {}).get("humanBones") or {})
    humanoid = {k: v.get("node") for k, v in hb.items() if _valid((v or {}).get("node"), len(scene.nodes))}
    expressions = {}
    for group in ("preset", "custom"):
        for k, v in ((ext.get("expressions") or {}).get(group) or {}).items():
            if _valid((v or {}).get("node"), len(scene.nodes)):
                expressions[k] = v["node"]
    model.animation = {"humanoid": humanoid, "expressions": expressions,
                       "lookAt": (ext.get("lookAt") or {}).get("node")}
    model.constraints = parse_constraints(scene, space)
    model.humanoid = Humanoid(bones=dict(humanoid), source_names={k: k for k in humanoid}, raw=hb)
    return model
