"""Images, textures and glTF / VRM 1.0 materials.

VRM 0.x MToon data lives in the VRM extension, so it is merged afterwards by
``vrm.vrm0.apply_vrm0_materials``.
"""

import copy
import os
import re

from .ir import Image, Material, TextureRef

_MIME_EXT = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "image/ktx2": ".ktx2",
    "image/vnd-ms.dds": ".dds",
}

# Defaults from the VRMC_materials_mtoon 1.0 schema.
MTOON_DEFAULTS = {
    "transparentWithZWrite": False,
    "renderQueueOffsetNumber": 0,
    "shadeColorFactor": [0.0, 0.0, 0.0],
    "shadeMultiplyTexture": None,
    "shadingShiftFactor": 0.0,
    "shadingShiftTexture": None,
    "shadingToonyFactor": 0.9,
    "giEqualizationFactor": 0.9,
    "matcapFactor": [1.0, 1.0, 1.0],
    "matcapTexture": None,
    "parametricRimColorFactor": [0.0, 0.0, 0.0],
    "rimMultiplyTexture": None,
    "rimLightingMixFactor": 1.0,
    "parametricRimFresnelPowerFactor": 5.0,
    "parametricRimLiftFactor": 0.0,
    "outlineWidthMode": "none",
    "outlineWidthFactor": 0.0,
    "outlineWidthMultiplyTexture": None,
    "outlineColorFactor": [0.0, 0.0, 0.0],
    "outlineLightingMixFactor": 1.0,
    "uvAnimationMaskTexture": None,
    "uvAnimationScrollXSpeedFactor": 0.0,
    "uvAnimationScrollYSpeedFactor": 0.0,
    "uvAnimationRotationSpeedFactor": 0.0,
}
MTOON_TEXTURE_KEYS = ("shadeMultiplyTexture", "shadingShiftTexture", "matcapTexture", "rimMultiplyTexture",
                      "outlineWidthMultiplyTexture", "uvAnimationMaskTexture")
# Names used by VRM 1.0-beta exporters.
MTOON_BETA_ALIASES = {
    "shadeFactor": "shadeColorFactor",
    "litMultiplyTexture": None,
    "rimFactor": "parametricRimColorFactor",
    "rimFresnelPowerFactor": "parametricRimFresnelPowerFactor",
    "rimLiftFactor": "parametricRimLiftFactor",
    "rimLightingMixFactor": "rimLightingMixFactor",
    "outlineFactor": "outlineColorFactor",
}


def _safe_file_stem(name):
    stem = re.sub(r"[^0-9A-Za-z_.-]+", "_", name or "").strip("._")
    return stem or "image"


def build_images(gltf, warnings):
    images = []
    used = set()
    for i, im in enumerate(gltf.get("images", [])):
        mime = im.get("mimeType")
        uri = im.get("uri")
        ext = _MIME_EXT.get(mime)
        if ext is None and uri and not uri.startswith("data:"):
            ext = os.path.splitext(uri)[1].lower() or None
        if ext is None and uri and uri.startswith("data:"):
            ext = _MIME_EXT.get(uri[5:].split(";")[0])
        if ext is None:
            ext = ".bin"
            warnings.append("image %d has unknown type; extension guessed after extraction" % i)
        stem = "%03d_%s" % (i, _safe_file_stem(im.get("name") or (os.path.splitext(os.path.basename(uri))[0]
                                                                     if uri and not uri.startswith("data:") else "")))
        fname = stem + ext
        while fname.lower() in used:
            stem += "_"
            fname = stem + ext
        used.add(fname.lower())
        images.append(Image(i, im.get("name") or stem, mime, uri, im.get("bufferView"), fname, raw=im))
    return images


def image_bytes(container, image):
    if image.buffer_view is not None:
        mv, _ = container.buffer_view(image.buffer_view)
        return bytes(mv)
    if image.uri:
        return container.read_uri(image.uri)
    return b""


def sniff_extension(data):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data[:12] == b"\xabKTX 20\xbb\r\n\x1a\n":
        return ".ktx2"
    if data[:4] == b"DDS ":
        return ".dds"
    return None


def texture_source(gltf, tex_index):
    """Pick the image of a texture, preferring formats Maya can read."""
    textures = gltf.get("textures", [])
    if tex_index is None or tex_index < 0 or tex_index >= len(textures):
        return None
    tex = textures[tex_index]
    if tex.get("source") is not None:
        return tex["source"]
    ext = tex.get("extensions") or {}
    for name in ("EXT_texture_webp", "KHR_texture_basisu", "MSFT_texture_dds", "EXT_texture_avif"):
        if name in ext and ext[name].get("source") is not None:
            return ext[name]["source"]
    return None


def texture_ref(gltf, info):
    if not isinstance(info, dict) or info.get("index") is None:
        return None
    t = int(info["index"])
    textures = gltf.get("textures", [])
    sampler = {}
    if 0 <= t < len(textures) and textures[t].get("sampler") is not None:
        samplers = gltf.get("samplers", [])
        s = textures[t]["sampler"]
        if 0 <= s < len(samplers):
            sampler = dict(samplers[s])
    sampler.setdefault("wrapS", 10497)
    sampler.setdefault("wrapT", 10497)
    ref = TextureRef(texture=t, image=texture_source(gltf, t), tex_coord=int(info.get("texCoord", 0)),
                     scale=float(info.get("scale", info.get("strength", 1.0))), sampler=sampler, raw=info)
    tt = (info.get("extensions") or {}).get("KHR_texture_transform")
    if tt:
        ref.offset = tuple(tt.get("offset", (0.0, 0.0)))
        ref.rotation = float(tt.get("rotation", 0.0))
        ref.uv_scale = tuple(tt.get("scale", (1.0, 1.0)))
        if "texCoord" in tt:
            ref.tex_coord = int(tt["texCoord"])
    return ref


def parse_mtoon1(gltf, ext):
    """VRMC_materials_mtoon (1.0 or 1.0-beta) -> normalized parameter dict."""
    data = copy.deepcopy(MTOON_DEFAULTS)
    for key, value in ext.items():
        target = MTOON_BETA_ALIASES.get(key, key)
        if target is None or target not in data:
            continue
        data[target] = value
    if "giIntensityFactor" in ext and "giEqualizationFactor" not in ext:
        data["giEqualizationFactor"] = 1.0 - float(ext["giIntensityFactor"])
    for key in MTOON_TEXTURE_KEYS:
        data[key] = texture_ref(gltf, data[key]) if data[key] else None
    data["specVersion"] = ext.get("specVersion")
    return data


def build_materials(gltf, warnings):
    materials = []
    for i, m in enumerate(gltf.get("materials", [])):
        ext = m.get("extensions") or {}
        pbr = m.get("pbrMetallicRoughness") or {}
        mat = Material(index=i, name=m.get("name") or "material_%d" % i, shading="pbr", raw=m)
        mat.alpha_mode = m.get("alphaMode", "OPAQUE")
        mat.alpha_cutoff = float(m.get("alphaCutoff", 0.5))
        mat.double_sided = bool(m.get("doubleSided", False))
        mat.base_color_factor = list(pbr.get("baseColorFactor", [1.0, 1.0, 1.0, 1.0]))
        mat.base_color_texture = texture_ref(gltf, pbr.get("baseColorTexture"))
        mat.metallic_factor = float(pbr.get("metallicFactor", 1.0))
        mat.roughness_factor = float(pbr.get("roughnessFactor", 1.0))
        mat.metallic_roughness_texture = texture_ref(gltf, pbr.get("metallicRoughnessTexture"))
        mat.normal_texture = texture_ref(gltf, m.get("normalTexture"))
        mat.occlusion_texture = texture_ref(gltf, m.get("occlusionTexture"))
        mat.emissive_factor = list(m.get("emissiveFactor", [0.0, 0.0, 0.0]))
        mat.emissive_texture = texture_ref(gltf, m.get("emissiveTexture"))
        if "KHR_materials_emissive_strength" in ext:
            mat.emissive_strength = float(ext["KHR_materials_emissive_strength"].get("emissiveStrength", 1.0))
        if "VRMC_materials_hdr_emissiveMultiplier" in ext:
            mat.emissive_strength *= float(ext["VRMC_materials_hdr_emissiveMultiplier"].get("emissiveMultiplier", 1.0))
        if "KHR_materials_unlit" in ext:
            mat.shading = "unlit"
        if "VRMC_materials_mtoon" in ext:
            mat.shading = "mtoon"
            mat.source = "vrm1"
            mat.mtoon = parse_mtoon1(gltf, ext["VRMC_materials_mtoon"])
        materials.append(mat)
    return materials
