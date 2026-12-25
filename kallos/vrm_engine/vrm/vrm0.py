"""VRM 0.x (specVersion 0.0, UniVRM 0.x exporters) -> unified model.

Conversions follow the reference loaders (three-vrm / UniVRM migration):
* VRM 0.x stores some vectors in Unity space: collider offsets and the
  first-person bone offset have their Z negated to get glTF space.
* blend shape bind weights 0..100 -> 0..1; thumb bones are renamed.
* MToon 0.x material properties -> MToon 1.0 parameters (colors gamma 2.2
  -> linear, shading toony/shift remap, outline cm -> m, UV scroll Y flipped).
The original JSON of every item stays available in ``raw``.
"""

from ..materials import texture_ref, texture_source, MTOON_DEFAULTS
from ..mathutil import srgb_gamma_to_linear
from .model import (Collider, ColliderGroup, Expression, FirstPerson, FirstPersonAnnotation, Humanoid, LookAt,
                    MaterialColorBind, MorphBind, RangeMap, Spring, SpringJoint, TextureTransformBind, VrmModel)
from .names import (THUMB_RENAME, VRM0_AVATAR_PERMISSION, VRM0_FIRST_PERSON_FLAG, VRM0_MATERIAL_COLOR,
                    VRM0_PRESETS)


def _vec3(d, default=(0.0, 0.0, 0.0)):
    if isinstance(d, dict):
        return [float(d.get("x", default[0])), float(d.get("y", default[1])), float(d.get("z", default[2]))]
    if isinstance(d, (list, tuple)) and len(d) >= 3:
        return [float(d[0]), float(d[1]), float(d[2])]
    return list(default)


def _valid_node(n, nodes):
    return n is not None and isinstance(n, int) and 0 <= n < len(nodes)


def _mesh_nodes(scene):
    out = {}
    for n in scene.nodes:
        if n.mesh is not None:
            out.setdefault(n.mesh, []).append(n.index)
    return out


# ----------------------------------------------------------------- meta
def parse_meta(gltf, m):
    meta = {
        "name": m.get("title") or "",
        "version": m.get("version") or "",
        "authors": [m["author"]] if m.get("author") else [],
        "contactInformation": m.get("contactInformation") or "",
        "references": [m["reference"]] if m.get("reference") else [],
        "thumbnailImage": None,
        "avatarPermission": VRM0_AVATAR_PERMISSION.get(m.get("allowedUserName"), "onlyAuthor"),
        "allowExcessivelyViolentUsage": m.get("violentUssageName") == "Allow",
        "allowExcessivelySexualUsage": m.get("sexualUssageName") == "Allow",
        # VRM 0.x has a single allow/disallow flag; "Allow" carries no restriction -> corporation.
        "commercialUsage": "corporation" if m.get("commercialUssageName") == "Allow" else "personalNonProfit",
        "otherLicenseUrl": m.get("otherLicenseUrl") or "",
        "otherPermissionUrl": m.get("otherPermissionUrl") or "",
        "licenseName": m.get("licenseName") or "",
    }
    lic = meta["licenseName"]
    meta["allowRedistribution"] = lic not in ("", "Redistribution_Prohibited")
    if lic.startswith("CC"):
        meta["creditNotation"] = "unnecessary" if lic == "CC0" else "required"
        meta["modification"] = "prohibited" if "ND" in lic else "allowModificationRedistribution"
    tex = m.get("texture")
    if isinstance(tex, int) and tex >= 0:
        meta["thumbnailImage"] = texture_source(gltf, tex)
    return meta


# ----------------------------------------------------------------- humanoid
def parse_humanoid(h, nodes, warnings):
    hum = Humanoid(raw=h)
    for b in h.get("humanBones", []):
        name = b.get("bone")
        node = b.get("node")
        if not name or not _valid_node(node, nodes):
            continue
        new = THUMB_RENAME.get(name, name)
        if new in hum.bones:
            warnings.append("humanoid bone %s defined twice; first kept" % new)
            continue
        hum.bones[new] = node
        hum.source_names[new] = name
    return hum


# ----------------------------------------------------------------- expressions
def parse_expressions(gltf, bsm, scene, warnings):
    mesh_nodes = _mesh_nodes(scene)
    mat_by_name = {}
    for m in scene.materials:
        mat_by_name.setdefault(m.name, m.index)
    out, used = [], set()
    for g in bsm.get("blendShapeGroups", []):
        preset_raw = (g.get("presetName") or "unknown").lower()
        preset = VRM0_PRESETS.get(preset_raw)
        name = preset or g.get("name") or preset_raw
        if preset and preset in used:          # duplicated preset -> keep as custom
            preset = None
            name = g.get("name") or preset_raw
        base, k = name, 1
        while name in used:
            name = "%s_%d" % (base, k)
            k += 1
        used.add(name)
        e = Expression(name=name, preset=preset, is_binary=bool(g.get("isBinary", False)),
                       source_name=g.get("name"), raw=g)
        for b in g.get("binds", []):
            mesh, index = b.get("mesh"), b.get("index")
            if mesh is None or index is None or mesh < 0 or index < 0:
                continue
            w = 0.01 * float(b.get("weight", 100.0))
            for node in mesh_nodes.get(mesh, [None]):
                e.morph_binds.append(MorphBind(node, mesh, int(index), w))
        for mv in g.get("materialValues", []):
            mat = mat_by_name.get(mv.get("materialName"))
            prop = mv.get("propertyName")
            tv = list(mv.get("targetValue") or [])
            if mat is None:
                e.unsupported_material_values.append(mv)
                warnings.append("expression %s: material %r not found" % (name, mv.get("materialName")))
            elif prop in VRM0_MATERIAL_COLOR and len(tv) >= 3:
                e.material_color_binds.append(MaterialColorBind(mat, VRM0_MATERIAL_COLOR[prop], (tv + [1.0])[:4]))
            elif prop == "_MainTex_ST" and len(tv) >= 4:
                scale = [tv[0], tv[1]]
                e.texture_transform_binds.append(TextureTransformBind(mat, scale, [tv[2], 1.0 - tv[3] - tv[1]]))
            else:
                e.unsupported_material_values.append(mv)
        out.append(e)
    return out


# ----------------------------------------------------------------- first person / look at
def parse_first_person(fp, scene, space):
    mesh_nodes = _mesh_nodes(scene)
    first = FirstPerson(raw=fp)
    bone = fp.get("firstPersonBone")
    first.first_person_bone = bone if _valid_node(bone, scene.nodes) else None
    for a in fp.get("meshAnnotations", []):
        t = VRM0_FIRST_PERSON_FLAG.get(a.get("firstPersonFlag"), "auto")
        for node in mesh_nodes.get(a.get("mesh"), []):
            first.annotations.append(FirstPersonAnnotation(node, t))

    look = LookAt(raw=fp)
    look.type = "expression" if fp.get("lookAtTypeName") == "BlendShape" else "bone"
    off = _vec3(fp.get("firstPersonBoneOffset"), (0.0, 0.06, 0.0)) if fp.get("firstPersonBoneOffset") is not None \
        else [0.0, 0.06, 0.0]
    look.offset_from_head_bone = space.point([off[0], off[1], -off[2]])
    default_out = 1.0 if look.type == "expression" else 10.0
    for attr, key in (("horizontal_inner", "lookAtHorizontalInner"), ("horizontal_outer", "lookAtHorizontalOuter"),
                      ("vertical_down", "lookAtVerticalDown"), ("vertical_up", "lookAtVerticalUp")):
        d = fp.get(key) or {}
        setattr(look, attr, RangeMap(max(float(d.get("xRange", 90.0)), 0.01),
                                     float(d.get("yRange", default_out)), d.get("curve")))
    return first, look


# ----------------------------------------------------------------- spring bones
def parse_springs(sa, scene, space, warnings):
    nodes = scene.nodes
    colliders, groups = [], []
    for gi, cg in enumerate(sa.get("colliderGroups", [])):
        node = cg.get("node")
        idx = []
        if not _valid_node(node, nodes):
            warnings.append("collider group %d has invalid node" % gi)
        else:
            for c in cg.get("colliders", []):
                o = _vec3(c.get("offset"))
                colliders.append(Collider(node, "sphere", space.point([o[0], o[1], -o[2]]),
                                          space.length(float(c.get("radius", 0.0))), raw=c))
                idx.append(len(colliders) - 1)
        groups.append(ColliderGroup("colliderGroup_%d" % gi, idx, raw=cg))

    springs = []
    for bi, bg in enumerate(sa.get("boneGroups", [])):
        settings = dict(
            hit_radius=space.length(float(bg.get("hitRadius", 0.0))),
            stiffness=float(bg.get("stiffiness", bg.get("stiffness", 1.0))),
            gravity_power=float(bg.get("gravityPower", 0.0)),
            gravity_dir=space.direction(_vec3(bg.get("gravityDir"), (0.0, -1.0, 0.0))),
            drag_force=float(bg.get("dragForce", 0.5)),
        )
        center = bg.get("center")
        center = center if _valid_node(center, nodes) else None
        cgs = [g for g in bg.get("colliderGroups", []) if isinstance(g, int) and 0 <= g < len(groups)]
        base_name = bg.get("comment") or "spring_%d" % bi
        chain_no = 0
        for root in bg.get("bones", []):
            if not _valid_node(root, nodes):
                continue
            # VRM 0.x simulates the root and every descendant, each aiming at its first child.
            # Split the tree into VRM 1.0 style chains: follow first children, branch at the rest.
            stack = [root]
            while stack:
                start = stack.pop()
                chain, n = [], start
                while n is not None:
                    chain.append(n)
                    kids = nodes[n].children
                    stack.extend(reversed(kids[1:]))
                    n = kids[0] if kids else None
                name = base_name if chain_no == 0 else "%s_%d" % (base_name, chain_no)
                chain_no += 1
                springs.append(Spring(name, [SpringJoint(j, raw={}, **settings) for j in chain], list(cgs),
                                      center, vrm0_virtual_tail=True, raw=bg))
    return colliders, groups, springs


# ----------------------------------------------------------------- materials
def _gamma_rgb(v, default):
    v = list(v) if v else list(default)
    return [srgb_gamma_to_linear(float(x)) for x in v[:3]]


def apply_vrm0_materials(gltf, materials, props_list, warnings):
    """Merge VRM 0.x materialProperties into the glTF materials (in place)."""
    by_name = {}
    for p in props_list:
        by_name.setdefault(p.get("name"), p)
    pairs = []
    for i, mat in enumerate(materials):
        p = None
        if i < len(props_list) and props_list[i].get("name") == mat.name:
            p = props_list[i]
        elif mat.name in by_name:
            p = by_name[mat.name]
        elif i < len(props_list):
            p = props_list[i]
        if p is not None:
            pairs.append((mat, p))

    transparent_q, zwrite_q = set(), set()
    for mat, p in pairs:
        mat.vrm0_raw = p
        shader = p.get("shader") or ""
        mat.vrm0_shader = shader
        mat.source = "vrm0"
        fp = p.get("floatProperties") or {}
        vp = p.get("vectorProperties") or {}
        tp = p.get("textureProperties") or {}
        kw = p.get("keywordMap") or {}
        st = vp.get("_MainTex") or [0.0, 0.0, 1.0, 1.0]
        offset = (float(st[0]), 1.0 - float(st[3]) - float(st[1]))
        uv_scale = (float(st[2]), float(st[3]))

        def tex(name, scale=1.0):
            t = tp.get(name)
            if t is None or t < 0:
                return None
            ref = texture_ref(gltf, {"index": t, "scale": scale})
            ref.offset, ref.uv_scale = offset, uv_scale
            return ref

        if shader == "VRM/MToon":
            if "_ALPHABLEND_ON" in kw or "_ALPHATEST_ON" in kw:
                transparent = bool(kw.get("_ALPHABLEND_ON", False))
                cutout = bool(kw.get("_ALPHATEST_ON", False))
                zwrite = fp.get("_ZWrite") == 1
            else:
                bm = int(fp.get("_BlendMode", 0))
                transparent, cutout, zwrite = bm in (2, 3), bm == 1, bm == 3
            mat.shading = "mtoon"
            mat.alpha_mode = "BLEND" if transparent else ("MASK" if cutout else "OPAQUE")
            mat.alpha_cutoff = float(fp.get("_Cutoff", 0.5))
            mat.double_sided = int(fp.get("_CullMode", 2)) == 0
            color = list(vp.get("_Color") or [1.0, 1.0, 1.0, 1.0])
            mat.base_color_factor = _gamma_rgb(color, (1, 1, 1)) + [float((color + [1.0])[3])]
            mat.base_color_texture = tex("_MainTex")
            mat.normal_texture = tex("_BumpMap", float(fp.get("_BumpScale", 1.0)))
            mat.emissive_factor = _gamma_rgb(vp.get("_EmissionColor"), (0, 0, 0))
            mat.emissive_texture = tex("_EmissionMap")
            s = float(fp.get("_ShadeShift", 0.0))
            t = float(fp.get("_ShadeToony", 0.9))
            toony = t + (1.0 - t) * (0.5 + 0.5 * s)
            mode = int(fp.get("_OutlineWidthMode", 0))
            mt = dict(MTOON_DEFAULTS)
            mt.update({
                "specVersion": "0.x-migrated",
                "transparentWithZWrite": bool(transparent and zwrite),
                "shadeColorFactor": _gamma_rgb(vp.get("_ShadeColor"), (0.97, 0.81, 0.86)),
                "shadeMultiplyTexture": tex("_ShadeTexture"),
                "shadingToonyFactor": toony,
                "shadingShiftFactor": -s - (1.0 - toony),
                "giEqualizationFactor": 1.0 - float(fp.get("_IndirectLightIntensity", 0.1)),
                "matcapTexture": tex("_SphereAdd"),
                "matcapFactor": [1.0, 1.0, 1.0],
                "parametricRimColorFactor": _gamma_rgb(vp.get("_RimColor"), (0, 0, 0)),
                "rimMultiplyTexture": tex("_RimTexture"),
                "rimLightingMixFactor": float(fp.get("_RimLightingMix", 0.0)),
                "parametricRimFresnelPowerFactor": float(fp.get("_RimFresnelPower", 1.0)),
                "parametricRimLiftFactor": float(fp.get("_RimLift", 0.0)),
                "outlineWidthMode": ("none", "worldCoordinates", "screenCoordinates")[mode] if 0 <= mode <= 2
                else "none",
                "outlineWidthFactor": 0.01 * float(fp.get("_OutlineWidth", 0.0)),
                "outlineWidthMultiplyTexture": tex("_OutlineWidthTexture"),
                "outlineColorFactor": _gamma_rgb(vp.get("_OutlineColor"), (0, 0, 0)),
                "outlineLightingMixFactor": float(fp.get("_OutlineLightingMix", 1.0))
                if int(fp.get("_OutlineColorMode", 0)) == 1 else 0.0,
                "uvAnimationMaskTexture": tex("_UvAnimMaskTexture"),
                "uvAnimationScrollXSpeedFactor": float(fp.get("_UvAnimScrollX", 0.0)),
                "uvAnimationScrollYSpeedFactor": -float(fp.get("_UvAnimScrollY", 0.0)),
                "uvAnimationRotationSpeedFactor": float(fp.get("_UvAnimRotation", 0.0)),
                "renderQueue": p.get("renderQueue"),
            })
            mat.mtoon = mt
            if transparent:
                (zwrite_q if zwrite else transparent_q).add(p.get("renderQueue", 3000))
        elif shader.startswith("VRM/Unlit"):
            mat.shading = "unlit"
            transparent = shader in ("VRM/UnlitTransparent", "VRM/UnlitTransparentZWrite")
            mat.alpha_mode = "BLEND" if transparent else ("MASK" if shader == "VRM/UnlitCutout" else "OPAQUE")
            mat.alpha_cutoff = float(fp.get("_Cutoff", 0.5))
            color = list(vp.get("_Color") or [1.0, 1.0, 1.0, 1.0])
            mat.base_color_factor = _gamma_rgb(color, (1, 1, 1)) + [float((color + [1.0])[3])]
            mat.base_color_texture = tex("_MainTex") or mat.base_color_texture
        elif shader == "VRM_USE_GLTFSHADER":
            pass
        else:
            warnings.append("material %s: VRM 0.x shader %r is not converted; glTF material used" % (mat.name, shader))

    tq, zq = sorted(transparent_q), sorted(zwrite_q)
    for mat, p in pairs:
        if mat.mtoon is None or mat.alpha_mode != "BLEND":
            continue
        q = p.get("renderQueue", 3000)
        if mat.mtoon["transparentWithZWrite"]:
            mat.mtoon["renderQueueOffsetNumber"] = min(max(zq.index(q), 0), 9)
        else:
            mat.mtoon["renderQueueOffsetNumber"] = min(max(tq.index(q) - len(tq) + 1, -9), 0)


# ----------------------------------------------------------------- entry
def parse_vrm0(gltf, scene, space, warnings):
    ext = gltf["extensions"]["VRM"]
    model = VrmModel(kind="vrm0", spec_version=str(ext.get("specVersion", "0.0")),
                     exporter=ext.get("exporterVersion"), raw_extensions={"VRM": ext})
    model.meta_raw = ext.get("meta") or {}
    model.meta = parse_meta(gltf, model.meta_raw)
    model.humanoid = parse_humanoid(ext.get("humanoid") or {}, scene.nodes, warnings)
    model.expressions = parse_expressions(gltf, ext.get("blendShapeMaster") or {}, scene, warnings)
    model.first_person, model.look_at = parse_first_person(ext.get("firstPerson") or {}, scene, space)
    model.colliders, model.collider_groups, model.springs = parse_springs(
        ext.get("secondaryAnimation") or {}, scene, space, warnings)
    apply_vrm0_materials(gltf, scene.materials, ext.get("materialProperties") or [], warnings)
    return model
