"""glTF / MToon materials -> standardSurface + file textures.

Maya has no MToon shader, so MToon materials become a standardSurface wired
so the shadow side shows MToon's shade color (style "toon"), or a plain
base-color standardSurface (style "standard"). Every MToon parameter and
the original JSON are stored on the shader as string attributes
(``vrm_material`` / ``vrm_material_raw``) so nothing is lost and a later
exporter or a custom shader can use them.
"""

import ctypes
import math
import os

import maya.api.OpenMaya as om
import maya.cmds as cmds

from .util import safe_attr_names, set_string

_P2D = ("coverage", "translateFrame", "rotateFrame", "mirrorU", "mirrorV", "stagger", "wrapU", "wrapV",
        "repeatUV", "offset", "rotateUV", "noiseUV", "vertexUvOne", "vertexUvTwo", "vertexUvThree",
        "vertexCameraOne")
MAYA_READABLE = (".png", ".jpg", ".jpeg", ".tga", ".tif", ".tiff", ".exr", ".hdr", ".bmp", ".dds", ".psd")


class MaterialBuilder(object):
    def __init__(self, doc, image_paths, warnings, prefix, style="toon"):
        self.doc = doc
        self.style = style            # "toon": MToon shade/lit wiring ; "standard": plain standardSurface
        self.image_paths = image_paths
        self.warnings = warnings
        self.prefix = prefix
        self.file_nodes = {}          # (image, colorspace, transform key) -> file node
        self.texcoord_links = []      # (file node, TEXCOORD index)
        self.shading_groups = {}      # material index -> SG
        self.transparent = False      # any material ended up cutout / blend
        self._alpha_cache = {}

    # ------------------------------------------------------------ textures
    def file_node(self, ref, color_space):
        if ref is None or ref.image is None or ref.image not in self.image_paths:
            return None
        path = self.image_paths[ref.image]
        key = (ref.image, color_space, ref.offset, ref.uv_scale, ref.rotation, ref.tex_coord,
               ref.sampler.get("wrapS"), ref.sampler.get("wrapT"))
        if key in self.file_nodes:
            return self.file_nodes[key]
        if os.path.splitext(path)[1].lower() not in MAYA_READABLE:
            self.warnings.append("image %s is not a format Maya reads; linked anyway" % os.path.basename(path))
        img = self.doc.scene.images[ref.image]
        base = safe_attr_names([img.name])[0]
        fnode = cmds.shadingNode("file", asTexture=True, isColorManaged=True, name="%s_%s_file" % (self.prefix, base))
        p2d = cmds.shadingNode("place2dTexture", asUtility=True, name="%s_%s_p2d" % (self.prefix, base))
        for a in _P2D:
            cmds.connectAttr("%s.%s" % (p2d, a), "%s.%s" % (fnode, a), force=True)
        cmds.connectAttr(p2d + ".outUV", fnode + ".uvCoord", force=True)
        cmds.connectAttr(p2d + ".outUvFilterSize", fnode + ".uvFilterSize", force=True)
        cmds.setAttr(fnode + ".fileTextureName", path.replace("\\", "/"), type="string")
        cmds.setAttr(fnode + ".ignoreColorSpaceFileRules", 1)
        cmds.setAttr(fnode + ".colorSpace", color_space, type="string")
        # sampler wrap: 33071 clamp, 33648 mirrored repeat, 10497 repeat
        for gl_key, wrap, mirror in (("wrapS", "wrapU", "mirrorU"), ("wrapT", "wrapV", "mirrorV")):
            mode = ref.sampler.get(gl_key, 10497)
            cmds.setAttr("%s.%s" % (p2d, wrap), 0 if mode == 33071 else 1)
            cmds.setAttr("%s.%s" % (p2d, mirror), 1 if mode == 33648 else 0)
        # KHR_texture_transform (glTF top-left UV) expressed for Maya's flipped V:
        # u' = u*sx + ox ; v' = v*sy + (1 - sy - oy)
        sx, sy = ref.uv_scale
        ox, oy = ref.offset
        flip_v = self.doc.options.flip_v
        cmds.setAttr(p2d + ".repeatUV", sx, sy, type="double2")
        cmds.setAttr(p2d + ".offset", ox, (1.0 - sy - oy) if flip_v else oy, type="double2")
        if ref.rotation:
            cmds.setAttr(p2d + ".rotateUV", -math.degrees(ref.rotation) if flip_v else math.degrees(ref.rotation))
            self.warnings.append("texture %d: UV rotation pivot differs from glTF; value stored raw" % ref.texture)
        set_string(fnode, "vrm_texture", ({"texture": ref.texture, "image": ref.image,
                                                   "texCoord": ref.tex_coord, "sampler": ref.sampler,
                                                   "offset": ref.offset, "scale": ref.uv_scale,
                                                   "rotation": ref.rotation}))
        if ref.tex_coord:
            self.texcoord_links.append((fnode, ref.tex_coord))
        self.file_nodes[key] = fnode
        return fnode

    # ------------------------------------------------------------ alpha
    def texture_alpha_min(self, image_index):
        """Smallest alpha (0..255) in the image, or None when it cannot be read."""
        if image_index in self._alpha_cache:
            return self._alpha_cache[image_index]
        value = None
        path = self.image_paths.get(image_index)
        try:
            img = om.MImage()
            img.readFromFile(path)
            w, h = img.getSize()
            buf = (ctypes.c_ubyte * (w * h * 4)).from_address(int(img.pixels()))
            value = min(bytes(buf)[3::4]) if w and h else 255
        except Exception as exc:  # unreadable format (ktx2, webp...) -> keep the material transparent
            self.warnings.append("could not read alpha of %s: %s" % (os.path.basename(path or "?"), exc))
        self._alpha_cache[image_index] = value
        return value

    @staticmethod
    def _opacity(sh, value=None, plug=None, scalar=True):
        """Drive the standardSurface opacity."""
        if plug is None:
            cmds.setAttr(sh + ".opacity", value, value, value, type="double3")
        elif scalar:
            for c in "RGB":
                cmds.connectAttr(plug, "%s.opacity%s" % (sh, c), force=True)
        else:
            cmds.connectAttr(plug, sh + ".opacity", force=True)

    def apply_alpha(self, mat, sh, base_tex, alpha):
        """Map glTF alphaMode to Maya so the viewport only treats real transparency as transparent.

        OPAQUE / texture alpha that never goes below the threshold -> nothing connected (opaque pass).
        MASK  -> binary cutout: opacity = (alpha >= alphaCutoff) through a condition node.
        BLEND -> opacity = texture alpha * factor alpha.
        Returns "opaque" | "cutout" | "blend".
        """
        if mat.alpha_mode not in ("BLEND", "MASK"):
            return "opaque"
        amin = None
        if base_tex and mat.base_color_texture and mat.base_color_texture.image is not None:
            amin = self.texture_alpha_min(mat.base_color_texture.image)
        if mat.alpha_mode == "MASK":
            if not base_tex:
                v = 1.0 if alpha >= mat.alpha_cutoff else 0.0
                if v:
                    return "opaque"
                self._opacity(sh, value=0.0)
                self.transparent = True
                return "cutout"
            if amin is not None and (amin / 255.0) * alpha >= mat.alpha_cutoff:
                return "opaque"
            cond = cmds.shadingNode("condition", asUtility=True, name=sh + "_alphaCutout")
            cmds.connectAttr(base_tex + ".outAlpha", cond + ".firstTerm", force=True)
            cmds.setAttr(cond + ".secondTerm", mat.alpha_cutoff)
            cmds.setAttr(cond + ".operation", 3)                  # greater or equal
            cmds.setAttr(cond + ".colorIfTrue", 1, 1, 1, type="double3")
            cmds.setAttr(cond + ".colorIfFalse", 0, 0, 0, type="double3")
            self._opacity(sh, plug=cond + ".outColor", scalar=False)
            self.transparent = True
            return "cutout"
        # BLEND
        if not base_tex:
            if alpha >= 1.0:
                return "opaque"
            self._opacity(sh, value=alpha)
        else:
            if amin == 255 and alpha >= 1.0:
                return "opaque"
            self._opacity(sh, plug=base_tex + ".outAlpha")
        self.transparent = True
        return "blend"

    # ------------------------------------------------------------ toon (MToon approximation)
    def build_toon(self, mat, name, base_tex, rgb):
        """MToon -> standardSurface wired so the shadow side shows the shade color.

        MToon blends shade -> lit color by the light term; it never goes black.
        Rewritten as  shade + (lit - shade) * diffuse:
            emissionColor = shade = shadeMultiplyTexture * shadeColorFactor
            baseColor     = clamp(lit - shade),  lit = baseColorTexture * baseColorFactor
        so a lit face shows exactly the lit color and an unlit face the shade color.
        Only utility nodes that Viewport 2.0 evaluates are used (rampShader entries
        driven by textures render black in VP2). Returns (shader, emission sum node).
        """
        mt = mat.mtoon
        sh = cmds.shadingNode("standardSurface", asShader=True, name=name)
        cmds.setAttr(sh + ".base", 1.0)
        cmds.setAttr(sh + ".specular", 0.0)
        cmds.setAttr(sh + ".emission", 1.0)
        shade_tex = self.file_node(mt.get("shadeMultiplyTexture"), "sRGB")
        shade_rgb = list(mt.get("shadeColorFactor") or [0.0, 0.0, 0.0])[:3]
        shade = cmds.shadingNode("multiplyDivide", asUtility=True, name=name + "_shade")
        if shade_tex:
            cmds.connectAttr(shade_tex + ".outColor", shade + ".input1", force=True)
        else:
            cmds.setAttr(shade + ".input1", 1, 1, 1, type="double3")
        cmds.setAttr(shade + ".input2", *shade_rgb, type="double3")
        diff = cmds.shadingNode("plusMinusAverage", asUtility=True, name=name + "_litMinusShade")
        cmds.setAttr(diff + ".operation", 2)                      # subtract
        if base_tex:
            cmds.connectAttr(base_tex + ".outColor", diff + ".input3D[0]", force=True)
        else:
            cmds.setAttr(diff + ".input3D[0]", *rgb, type="double3")
        cmds.connectAttr(shade + ".output", diff + ".input3D[1]", force=True)
        clamp = cmds.shadingNode("clamp", asUtility=True, name=name + "_litClamp")
        cmds.setAttr(clamp + ".min", 0, 0, 0, type="double3")
        cmds.setAttr(clamp + ".max", 1, 1, 1, type="double3")
        cmds.connectAttr(diff + ".output3D", clamp + ".input", force=True)
        cmds.connectAttr(clamp + ".output", sh + ".baseColor", force=True)
        emit = cmds.shadingNode("plusMinusAverage", asUtility=True, name=name + "_emission")
        cmds.connectAttr(shade + ".output", emit + ".input3D[0]", force=True)
        cmds.connectAttr(emit + ".output3D", sh + ".emissionColor", force=True)
        return sh, emit

    # ------------------------------------------------------------ material
    def build(self, mat):
        name = "%s_%s" % (self.prefix, safe_attr_names([mat.name], "mat_")[0])
        rgb = mat.base_color_factor[:3]
        alpha = mat.base_color_factor[3] if len(mat.base_color_factor) > 3 else 1.0
        base_tex = self.file_node(mat.base_color_texture, "sRGB")
        if base_tex:
            cmds.setAttr(base_tex + ".colorGain", *rgb, type="double3")
            cmds.setAttr(base_tex + ".alphaGain", alpha)
        toon = mat.shading == "mtoon" and mat.mtoon and self.style == "toon"
        emit_sum = None
        if toon:
            sh, emit_sum = self.build_toon(mat, name, base_tex, rgb)
        else:
            sh = cmds.shadingNode("standardSurface", asShader=True, name=name)
        sg = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=sh + "SG")
        cmds.connectAttr(sh + ".outColor", sg + ".surfaceShader", force=True)

        if toon:
            color_attr = None
        elif mat.shading == "unlit":
            cmds.setAttr(sh + ".base", 0.0)
            cmds.setAttr(sh + ".specular", 0.0)
            cmds.setAttr(sh + ".emission", 1.0)
            color_attr = sh + ".emissionColor"
        else:
            cmds.setAttr(sh + ".base", 1.0)
            color_attr = sh + ".baseColor"
            if mat.shading == "mtoon":
                cmds.setAttr(sh + ".specular", 0.0)
            else:
                cmds.setAttr(sh + ".metalness", mat.metallic_factor)
                cmds.setAttr(sh + ".specularRoughness", mat.roughness_factor)
        if color_attr and base_tex:
            cmds.connectAttr(base_tex + ".outColor", color_attr, force=True)
        elif color_attr:
            cmds.setAttr(color_attr, *rgb, type="double3")

        transparency = self.apply_alpha(mat, sh, base_tex, alpha)

        # emissiveFactor 0 makes the texture irrelevant (VRoid always links a black placeholder)
        if mat.shading != "unlit" and any(mat.emissive_factor) and mat.emissive_strength:
            em_tex = self.file_node(mat.emissive_texture, "sRGB")
            k = mat.emissive_strength
            if emit_sum:   # toon: emission already carries the shade color, add on top
                target = emit_sum + ".input3D[1]"
            else:
                cmds.setAttr(sh + ".emission", 1.0)
                target = sh + ".emissionColor"
            if em_tex:
                cmds.connectAttr(em_tex + ".outColor", target, force=True)
                cmds.setAttr(em_tex + ".colorGain", *[c * k for c in mat.emissive_factor[:3]], type="double3")
            else:
                cmds.setAttr(target, *[c * k for c in mat.emissive_factor[:3]], type="double3")

        n_tex = self.file_node(mat.normal_texture, "Raw")
        if n_tex:
            bump = cmds.shadingNode("bump2d", asUtility=True, name=sh + "_normal")
            cmds.setAttr(bump + ".bumpInterp", 1)          # tangent-space normal map
            cmds.setAttr(bump + ".bumpDepth", mat.normal_texture.scale)
            cmds.connectAttr(n_tex + ".outAlpha", bump + ".bumpValue", force=True)
            cmds.connectAttr(bump + ".outNormal", sh + ".normalCamera", force=True)

        # MToon textures that have no standardSurface slot: create file nodes so they are not lost
        if mat.mtoon:
            for key in ("shadeMultiplyTexture", "shadingShiftTexture", "matcapTexture", "rimMultiplyTexture",
                        "outlineWidthMultiplyTexture", "uvAnimationMaskTexture"):
                tex = self.file_node(mat.mtoon.get(key), "sRGB" if key in ("shadeMultiplyTexture",
                                                                             "matcapTexture",
                                                                             "rimMultiplyTexture") else "Raw")
                if tex:
                    attr = "vrm_" + key
                    if not cmds.attributeQuery(attr, node=sh, exists=True):
                        cmds.addAttr(sh, longName=attr, attributeType="float3", usedAsColor=True)
                        for c in "RGB":
                            cmds.addAttr(sh, longName=attr + c, attributeType="float", parent=attr)
                    cmds.connectAttr(tex + ".outColor", "%s.%s" % (sh, attr), force=True)

        set_string(sh, "vrm_material", ({
            "index": mat.index, "name": mat.name, "shading": mat.shading, "source": mat.source,
            "mayaTransparency": transparency,
            "alphaMode": mat.alpha_mode, "alphaCutoff": mat.alpha_cutoff, "doubleSided": mat.double_sided,
            "baseColorFactor": mat.base_color_factor, "emissiveFactor": mat.emissive_factor,
            "emissiveStrength": mat.emissive_strength, "mtoon": mat.mtoon, "vrm0Shader": mat.vrm0_shader}))
        set_string(sh, "vrm_material_raw", ({"gltf": mat.raw, "vrm0": mat.vrm0_raw}))
        self.shading_groups[mat.index] = sg
        return sg

    def build_all(self):
        for mat in self.doc.scene.materials:
            self.build(mat)

    def link_uv_sets(self, built):
        """Point textures that use TEXCOORD_n (n>0) at the matching uv set of this mesh."""
        if not self.texcoord_links:
            return
        names = cmds.polyUVSet(built.shape, q=True, allUVSets=True) or []
        indices = cmds.polyUVSet(built.shape, q=True, allUVSetsIndices=True) or []
        logical = dict(zip(names, indices))
        for fnode, tc in self.texcoord_links:
            uv_name = built.uv_set_names.get(tc)
            if uv_name in logical:
                cmds.uvLink(make=True, uvSet="%s.uvSet[%d].uvSetName" % (built.shape, logical[uv_name]),
                            texture=fnode)
