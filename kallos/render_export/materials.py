# -*- coding: utf-8 -*-
"""What a Maya material looks like, in plain numbers and pictures that Blender and Unreal can rebuild.

Nothing in the scene is changed: the nodes of the character light are read through, not taken off.
"""
import json
import os
import re

from maya import cmds

from .. import char_light

PICTURES = ("file", "aiImage")
_PARTS = {"R": "R", "G": "G", "B": "B", "X": "R", "Y": "G", "Z": "B"}


def _from(plug):
    """Plug that feeds exactly this plug, or ""."""
    try:
        return char_light._source(plug)
    except (RuntimeError, ValueError):
        return ""


def _feeds(plug):
    """Like _from; also when all it has are connections of its three channels."""
    hit = _from(plug)
    if hit:
        return hit
    node, attr = plug.split(".", 1)
    try:
        children = cmds.attributeQuery(attr.split("[")[0], node=node, listChildren=True) or []
    except RuntimeError:
        children = []
    for child in children:
        hit = _from("{}.{}".format(plug.rsplit(".", 1)[0], child))
        if hit:
            return hit
    return ""


def _has(node, attr):
    return cmds.attributeQuery(attr, node=node, exists=True)


def _numbers(plug):
    try:
        value = cmds.getAttr(plug)
    except (RuntimeError, ValueError):
        return None
    if isinstance(value, list):
        value = value[0]
    return [float(v) for v in value] if isinstance(value, (list, tuple)) else float(value)


def _color(plug):
    v = _numbers(plug)
    return [1.0, 1.0, 1.0] if v is None else v if isinstance(v, list) else [v] * 3


def _scalar(plug, default=0.0):
    v = _numbers(plug)
    return default if v is None else sum(v) / len(v) if isinstance(v, list) else v


# -- pictures -----------------------------------------------------------------------------------
def _picture(node, attr):
    """The description of a texture node, seen from its output `attr`."""
    kind = cmds.nodeType(node)
    path = cmds.getAttr(node + (".fileTextureName" if kind == "file" else ".filename")) or ""
    out = {"node": node, "file": path, "channel": "RGB", "invert": False, "gain": [1.0, 1.0, 1.0],
           "repeat": [1.0, 1.0], "offset": [0.0, 0.0], "uv": _uv_set(node), "notes": []}
    if attr.startswith("outAlpha"):
        out["channel"] = "L" if kind == "file" and cmds.getAttr(node + ".alphaIsLuminance") else "A"
        out["gain"] = [_scalar(node + ".alphaGain", 1.0)] * 3 if _has(node, "alphaGain") else out["gain"]
    elif attr.startswith("outTransparency"):
        out["channel"], out["invert"] = "A", True
    elif attr[-1:] in "RGB" and attr[:-1] == "outColor":
        out["channel"] = attr[-1]
    if out["channel"] == "RGB" and _has(node, "colorGain"):
        out["gain"] = _color(node + ".colorGain")
    if _has(node, "invert") and cmds.getAttr(node + ".invert"):
        out["invert"] = not out["invert"]
    if kind == "file":
        if cmds.getAttr(node + ".uvTilingMode"):
            out["notes"].append("tiles")
        if cmds.getAttr(node + ".useFrameExtension"):
            out["notes"].append("movie")
        place = cmds.listConnections(node + ".uvCoord", source=True, destination=False, type="place2dTexture") or []
        if place:
            out["repeat"] = _numbers(place[0] + ".repeatUV")
            out["offset"] = _numbers(place[0] + ".offset")
            if abs(_scalar(place[0] + ".rotateUV")) > 1e-6 or abs(_scalar(place[0] + ".rotateFrame")) > 1e-6:
                out["notes"].append("turned")
    return out


def _uv_set(node):
    """Number of the UV set the texture is linked to; 0 = the first one, as nearly always."""
    try:
        for plug in cmds.uvLink(query=True, texture=node) or []:
            shape = plug.split(".")[0]
            sets = cmds.polyUVSet(shape, q=True, allUVSets=True) or []
            name = cmds.getAttr(plug)
            if name in sets and sets.index(name):
                return sets.index(name)
    except (RuntimeError, ValueError, TypeError):
        pass
    return 0


def _trace(plug, depth=12):
    """(picture or None, number(s) when there is no picture, cutoff or None) of what feeds a plug."""
    source = _feeds(plug)
    if not source or depth < 0:
        return None, _numbers(plug), None
    node, attr = source.split(".", 1)
    kind = cmds.nodeType(node)
    if kind in PICTURES:
        return _picture(node, attr), None, None
    if kind == "condition":  # alpha >= clip
        pic, value, _ = _trace(node + ".firstTerm", depth - 1)
        if pic:
            clip = _scalar(node + ".secondTerm")
            if cmds.getAttr(node + ".operation") in (4, 5):  # less than: the other way round
                pic["invert"], clip = not pic["invert"], 1.0 - clip
            return pic, None, clip
        return None, _numbers(source), None
    if kind == "reverse":
        side = attr[-1] if attr[-1] in "XYZ" and _from(node + ".input" + attr[-1]) else ""
        pic, value, cut = _trace(node + ".input" + side, depth - 1)
        if pic:
            pic["invert"] = not pic["invert"]
        return pic, _numbers(source), cut
    if kind == "multiplyDivide":
        side = attr[-1] if attr[-1:] in "XYZ" and attr != "output" else ""
        for a, b in (("input1", "input2"), ("input2", "input1")):
            pic, _, cut = _trace("{}.{}{}".format(node, a, side), depth - 1)
            if pic:
                op, by = cmds.getAttr(node + ".operation"), _color("{}.{}{}".format(node, b, side))
                if op == 1:
                    pic["gain"] = [g * v for g, v in zip(pic["gain"], by)]
                elif op == 2 and a == "input1" and all(by):
                    pic["gain"] = [g / v for g, v in zip(pic["gain"], by)]
                return pic, None, cut
        return None, _numbers(source), None
    if kind in ("clamp", "gammaCorrect", "remapColor", "colorCorrect", "aiColorCorrect", "remapValue", "remapHsv", "setRange",
                "luminance", "rgbToHsv", "unitConversion", "aiNormalMap", "bump2d"):
        for name in ("input", "value", "color", "inColor", "inputValue", "bumpValue"):
            if _has(node, name) and _feeds(node + "." + name):
                pic, _, cut = _trace(node + "." + name, depth - 1)
                if pic:
                    return pic, None, cut
        return None, _numbers(source), None
    if kind == "plusMinusAverage":  # the toon materials of VRM: lit color minus shade
        for name in ("input3D", "input1D", "input2D"):
            for i in cmds.getAttr("{}.{}".format(node, name), multiIndices=True) or []:
                pic, value, cut = _trace("{}.{}[{}]".format(node, name, i), depth - 1)
                return pic, value, cut
    for up in cmds.listHistory(node) or []:  # something else: the first picture on the way
        if cmds.nodeType(up) in PICTURES:
            pic = _picture(up, "outColor")
            pic["notes"].append("simplified")
            return pic, None, None
    return None, _numbers(source), None


# -- the material -------------------------------------------------------------------------------------
def plain(name):
    return {"name": name, "color": [0.6, 0.6, 0.6], "color_tex": None, "metal": 0.0, "metal_tex": None, "rough": 0.6,
            "rough_tex": None, "specular": 0.25, "normal_tex": None, "normal_depth": 1.0, "normal_directx": False,
            "glow": [0.0, 0.0, 0.0], "glow_tex": None, "alpha": 1.0, "alpha_tex": None, "alpha_mode": "opaque",
            "cutoff": 0.3333, "side": "both", "notes": []}


def _put(out, slot, plug, color=False):
    """Number and picture of one property."""
    pic, value, cut = _trace(plug)
    if pic:
        out[slot + "_tex"] = pic
        out[slot] = [1.0, 1.0, 1.0] if color else 1.0
    elif value is not None:
        three = value if isinstance(value, list) else [value] * 3
        out[slot] = list(three) if color else sum(three) / 3.0
    return cut


def _alpha(out, plug, transparency=False):
    pic, value, cut = _trace(plug)
    if pic:
        if transparency:
            pic["invert"] = not pic["invert"]
        if pic["channel"] == "RGB":
            pic["channel"] = "L"
        out["alpha_tex"], out["alpha"] = pic, 1.0
        out["alpha_mode"] = "blend" if cut is None else "mask"
        if cut is not None:
            out["cutoff"] = cut
    elif value is not None:
        v = sum(value) / 3.0 if isinstance(value, list) else value
        out["alpha"] = min(1.0, max(0.0, 1.0 - v if transparency else v))
        if out["alpha"] < 0.999:
            out["alpha_mode"] = "blend"


def _bump(out, shader):
    source = _from(shader + ".normalCamera") if _has(shader, "normalCamera") else ""
    if not source:
        return
    node = source.split(".")[0]
    kind = cmds.nodeType(node)
    if kind == "bump2d":
        if cmds.getAttr(node + ".bumpInterp") == 0:
            out["notes"].append("bump")  # a height map is no normal map
            return
        pic, _, _ = _trace(node + ".bumpValue")
        depth = _scalar(node + ".bumpDepth", 1.0)
    elif kind == "aiNormalMap":
        pic, _, _ = _trace(node + ".input")
        depth = _scalar(node + ".strength", 1.0)
        out["normal_directx"] = bool(cmds.getAttr(node + ".invertY"))
    else:
        return
    if pic:
        pic.update(channel="RGB", gain=[1.0, 1.0, 1.0], invert=False)
        out["normal_tex"], out["normal_depth"] = pic, depth


def _own_glow(shader):
    """(plug with the material's own glow, its weight), without what the character light adds."""
    weight, own, _ = char_light._names(shader)
    plug = shader + "." + own
    if char_light.lit(shader):
        total = _from(plug)
        if total and char_light._marked(total.split(".")[0]):
            glow = _from(total.split(".")[0] + ".input3D[1]").split(".")[0]
            if glow:
                weight = 1.0 if char_light._is_old(shader) else _scalar(glow + "." + char_light.MARK)
                return glow + ".input1", weight
    return plug, 1.0 if char_light._is_old(shader) else _scalar(shader + ".emission")


def _read_vrm(shader):
    if not _has(shader, "vrm_material"):
        return None
    try:
        return json.loads(cmds.getAttr(shader + ".vrm_material") or "{}")
    except ValueError:
        return None


def read(shader, name):
    """The material as a dictionary (see plain()). Unknown kinds give what can be found, never an error."""
    out, kind = plain(name), cmds.nodeType(shader)
    ue, vrm = _has(shader, "ueMaterial"), _read_vrm(shader)
    if kind in ("standardSurface", "aiStandardSurface"):
        out["normal_directx"] = bool(ue)
        _put(out, "color", shader + ".baseColor", True)
        if not char_light.lit(shader) and not _from(shader + ".base") and _scalar(shader + ".base", 1.0) < 1e-4:
            out["color"], out["color_tex"] = [0.0, 0.0, 0.0], None
        _put(out, "metal", shader + ".metalness")
        _put(out, "rough", shader + ".specularRoughness")
        out["specular"] = 0.5 * min(1.0, _scalar(shader + ".specular", 0.5)) if not _from(shader + ".specular") else 0.25
        plug, weight = _own_glow(shader)
        toon = bool(vrm) and vrm.get("shading") == "mtoon"
        if toon:  # the shade color is wired as a glow; only what comes on top of it is one
            total = _from(plug)
            first = total.split(".")[0] if total else ""
            plug = first + ".input3D[1]" if first and cmds.nodeType(first) == "plusMinusAverage" and 1 in (
                cmds.getAttr(first + ".input3D", multiIndices=True) or []) else ""
            out["notes"].append("toon")
        if plug and weight > 0:
            _put(out, "glow", plug, True)
            out["glow"] = [v * weight for v in out["glow"]]
        _alpha(out, shader + ".opacity")
        _bump(out, shader)
    elif kind in ("openPBRSurface", "openPBR_shader"):
        _put(out, "color", shader + ".baseColor", True)
        _put(out, "metal", shader + ".baseMetalness")
        _put(out, "rough", shader + ".specularRoughness")
        weight = _scalar(shader + ".emissionLuminance") / 1000.0
        if weight > 0:
            _put(out, "glow", shader + ".emissionColor", True)
            out["glow"] = [v * weight for v in out["glow"]]
        _alpha(out, shader + ".geometryOpacity")
        _bump(out, shader)
    elif kind in ("lambert", "blinn", "phong", "phongE", "anisotropic"):
        _put(out, "color", shader + ".color", True)
        plug, weight = _own_glow(shader) if kind in char_light.OLD else (shader + ".incandescence", 1.0)
        _put(out, "glow", plug, True)
        _alpha(out, shader + ".transparency", True)
        _bump(out, shader)
        if kind == "lambert":
            out["specular"], out["rough"] = 0.0, 1.0
        elif kind == "phong":
            out["rough"] = min(1.0, max(0.05, (2.0 / (_scalar(shader + ".cosinePower", 20.0) + 2.0)) ** 0.25))
        elif _has(shader, "eccentricity"):
            out["rough"] = min(1.0, max(0.05, _scalar(shader + ".eccentricity", 0.3) ** 0.5))
        if kind != "lambert":
            shine = _numbers(shader + ".specularColor")
            out["specular"] = 0.5 * min(1.0, max(shine)) if isinstance(shine, list) else 0.25
    elif kind == "usdPreviewSurface":
        for slot, attr, color in (("color", "diffuseColor", True), ("metal", "metallic", False), ("rough", "roughness", False),
                                  ("glow", "emissiveColor", True)):
            _put(out, slot, shader + "." + attr, color)
        _alpha(out, shader + ".opacity")
    elif kind == "surfaceShader":
        out["color"], out["specular"] = [0.0, 0.0, 0.0], 0.0
        _put(out, "glow", shader + ".outColor", True)
        _alpha(out, shader + ".outTransparency", True)
    else:
        out["notes"].append("unknown")
        for attr in ("baseColor", "color", "diffuseColor", "u_BaseColorTexture", "TEX_color_map"):
            if _has(shader, attr) and _feeds(shader + "." + attr):
                _put(out, "color", shader + "." + attr, True)
                break
        else:
            for up in cmds.listHistory(shader) or []:
                if cmds.nodeType(up) in PICTURES:
                    out["color_tex"], out["color"] = _picture(up, "outColor"), [1.0, 1.0, 1.0]
                    break
    for slot in ("metal", "rough", "alpha"):
        pic = out[slot + "_tex"]
        if pic and pic["channel"] == "RGB":
            pic["channel"] = "R"
    for slot in ("color", "glow"):
        pic = out[slot + "_tex"]
        if pic and pic["channel"] != "RGB":
            pic["channel"] = "RGB"
    return out


SLOTS = ("color_tex", "metal_tex", "rough_tex", "normal_tex", "glow_tex", "alpha_tex")
DATA = ("metal_tex", "rough_tex", "normal_tex", "alpha_tex")
_KINDS = ((b"\x89PNG", ".png"), (b"\xff\xd8\xff", ".jpg"), (b"BM", ".bmp"), (b"DDS ", ".dds"), (b"GIF8", ".gif"),
          (b"II*\0", ".tif"), (b"MM\0*", ".tif"), (b"8BPS", ".psd"), (b"\x76\x2f\x31\x01", ".exr"), (b"#?RADIANCE", ".hdr"))
FINE = (".png", ".jpg", ".jpeg", ".bmp", ".tga", ".tif", ".tiff", ".exr", ".hdr")  # both programs read these


def _kind(path):
    """The right ending of a picture file, whatever it is called: MMD models rename them."""
    with open(path, "rb") as f:
        head = f.read(16)
    for mark, ending in _KINDS:
        if head.startswith(mark):
            return ending
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    ending = os.path.splitext(path)[1].lower()
    return ".tga" if ending in (".tga", ".sph", ".spa", "") else ending


def _as_png(source, target):
    """Turn a picture that Blender or Unreal cannot read into a PNG. False when Maya cannot read it either."""
    try:
        from ..qt_compat import QtGui
        image = QtGui.QImage(source)
        if not image.isNull() and image.save(target, "PNG"):
            return True
    except Exception:  # noqa - no Qt in batch mode
        pass
    try:
        import maya.api.OpenMaya as om
        image = om.MImage()
        image.readFromFile(source)
        image.writeToFile(target, "png")
        return os.path.isfile(target)
    except (RuntimeError, ValueError):
        return False


class Pictures(object):
    """Copies textures into the folder of the export, each one once."""

    def __init__(self, folder):
        self.folder, self.done, self.names, self.missing = folder, {}, set(), []

    def path(self, raw):
        path = os.path.expandvars(raw or "")
        if path and not os.path.isfile(path):
            path = cmds.workspace(expandName=path) or path
        return os.path.normpath(path) if path else ""

    def add(self, raw):
        """Name of the copy, or None when there is no such picture."""
        import shutil

        path = self.path(raw)
        key = os.path.normcase(path)
        if key in self.done:
            return self.done[key]
        name = None
        if path and os.path.isfile(path):
            try:
                ending = _kind(path)
                stem = re.sub(r"[^A-Za-z0-9_]+", "_", os.path.splitext(os.path.basename(path))[0]).strip("_") or "texture"
                keep = ending in FINE
                name, n = stem + (ending if keep else ".png"), 1
                while name.lower() in self.names:
                    n += 1
                    name = "{}_{}{}".format(stem, n, ending if keep else ".png")
                if not os.path.isdir(self.folder):
                    os.makedirs(self.folder)
                target = os.path.join(self.folder, name)
                if keep:
                    shutil.copyfile(path, target)
                elif not _as_png(path, target):
                    name = None
            except (IOError, OSError):
                name = None
        if name:
            self.names.add(name.lower())
        elif raw not in self.missing:
            self.missing.append(raw)
        self.done[key] = name
        return name

    def take(self, material):
        """Replace the paths in a material by the copies; a slot without its picture goes back to a number."""
        for slot in SLOTS:
            pic = material[slot]
            if not pic:
                continue
            name = self.add(pic["file"])
            material["notes"] += [n for n in pic.pop("notes") if n not in material["notes"]]
            pic.pop("node")
            if not name:
                material[slot] = None
                if slot == "alpha_tex":
                    material["alpha_mode"] = "opaque"
                elif slot == "color_tex":
                    material["color"] = [0.6, 0.6, 0.6]
                elif slot in ("metal_tex", "glow_tex"):
                    material[slot[:-4]] = 0.0 if slot == "metal_tex" else [0.0, 0.0, 0.0]
                elif slot == "rough_tex":
                    material["rough"] = 0.6
                continue
            pic["file"] = name
        return material


# -- how transparent is it really ---------------------------------------------------------------------------
class _Pixels(object):
    """One channel of a picture, read at UV places."""

    def __init__(self, path):
        import ctypes
        import maya.api.OpenMaya as om

        self.image = om.MImage()
        self.image.readFromFile(path)
        self.width, self.height = self.image.getSize()
        self.data = (ctypes.c_ubyte * (self.width * self.height * 4)).from_address(self.image.pixels())

    def at(self, u, v, channel):
        x, y = int((u % 1.0) * self.width), int((v % 1.0) * self.height)  # MImage starts at the bottom, as UVs do
        i = (min(y, self.height - 1) * self.width + min(x, self.width - 1)) * 4
        return self.data[i + channel] / 255.0


def _places(shape, faces, count):
    """UVs spread over these faces: always the same ones."""
    import random
    import maya.api.OpenMaya as om

    fn, out, dice = om.MFnMesh(om.MSelectionList().add(shape).getDagPath(0)), [], random.Random(7)
    us, vs = fn.getUVs()
    if not len(us):
        return out
    step, each = max(1, len(faces) // count), max(2, min(24, count // max(1, len(faces))))
    for f in faces[::step]:
        n = fn.polygonVertexCount(f)
        try:
            ids = [fn.getPolygonUVid(f, k) for k in range(n)]
        except RuntimeError:  # a face without UVs
            continue
        for _ in range(each):
            w = [dice.random() + 1e-6 for _ in ids]
            total = sum(w)
            out.append((sum(us[i] * a for i, a in zip(ids, w)) / total, sum(vs[i] * a for i, a in zip(ids, w)) / total))
    return out


def settle_alpha(material, folder, worn):
    """A picture often has an alpha channel that is white where this material uses it. Then nothing is transparent.

    `worn`: [(mesh, faces)]. A renderer draws a solid or cut out surface faster and with fewer faults than a fading one.
    """
    pic = material["alpha_tex"]
    if not pic or material["alpha_mode"] != "blend" or pic["uv"]:
        return
    try:
        pixels = _Pixels(os.path.join(folder, pic["file"]))
        channel = {"R": 0, "G": 1, "B": 2, "A": 3}.get(pic["channel"])
        found = []
        for shape, faces in worn:
            for u, v in _places(shape, faces, 6000 // len(worn) + 1):
                u, v = u * pic["repeat"][0] + pic["offset"][0], v * pic["repeat"][1] + pic["offset"][1]
                a = pixels.at(u, v, channel) if channel is not None else sum(pixels.at(u, v, k) for k in range(3)) / 3.0
                found.append((1.0 - a if pic["invert"] else a) * pic["gain"][0])
    except (RuntimeError, ValueError, OSError):
        return
    if len(found) < 20:
        return
    solid, clear = sum(a > 0.98 for a in found), sum(a < 0.02 for a in found)
    if solid == len(found):
        material["alpha_mode"], material["alpha_tex"], material["alpha"] = "opaque", None, 1.0
    elif len(found) - solid - clear < 0.02 * len(found):
        material["alpha_mode"], material["cutoff"] = "mask", 0.5
