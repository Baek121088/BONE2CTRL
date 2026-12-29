# SPDX-License-Identifier: MIT
#
# Copyright (c) 2026 BAEK
#
# Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
# documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
# rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
# persons to whom the Software is furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
# Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
# WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
# COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
# OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""Puts a character exported by BONE2CTRL together in Blender. Needs Blender 4.2 or newer.

BONE2CTRL runs this by itself and saves a .blend. By hand: open this file in Blender's Scripting tab and press Run; the
character is then added to the scene that is open.

Only this file is under the MIT license, not the rest of BONE2CTRL.
"""
import json
import math
import os
import sys
import traceback

import bpy
from mathutils import Matrix, Vector

CM = 0.01
HAIR = 0.005  # centimetres between two layers of cloth
TO_BLENDER = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))  # Y up -> Z up
KEYS = ("objects", "materials", "actions", "armatures", "meshes", "images", "cameras")


def folder_of_this_file():
    path = globals().get("__file__") or ""
    if os.path.isfile(os.path.join(os.path.dirname(path), "scene.json")):
        return os.path.dirname(os.path.abspath(path))
    for text in bpy.data.texts:
        folder = os.path.dirname(bpy.path.abspath(text.filepath)) if text.filepath else ""
        if folder and os.path.isfile(os.path.join(folder, "scene.json")):
            return folder
    raise RuntimeError("Open blender_build.py from the exported folder (Text > Open), then run it.")


# -- import ------------------------------------------------------------------------------------------------
def bring_in(data, folder, scene):
    """Import the file. Returns {kind: new items}."""
    before = {k: set(getattr(bpy.data, k)) for k in KEYS}
    path = os.path.join(folder, data["file"])
    if data["shape"] == "exact":
        bpy.ops.wm.alembic_import(filepath=path, scale=CM, set_frame_range=False, validate_meshes=False)
    elif hasattr(bpy.ops.wm, "fbx_import") and bpy.app.version >= (4, 5, 0):
        bpy.ops.wm.fbx_import(filepath=path, use_custom_normals=True, ignore_leaf_bones=False, use_anim=True, anim_offset=0.0,
                              validate_meshes=False)
    else:
        if not hasattr(bpy.types, "IMPORT_SCENE_OT_fbx"):
            bpy.ops.preferences.addon_enable(module="io_scene_fbx")
        bpy.ops.import_scene.fbx(filepath=path, use_custom_normals=True, use_anim=True, anim_offset=0.0,
                                 automatic_bone_orientation=False, ignore_leaf_bones=False)
    return {k: [x for x in getattr(bpy.data, k) if x not in before[k]] for k in KEYS}


def gather(data, new, scene):
    """Everything into one collection with the name of the character, which other files can link."""
    home = bpy.data.collections.new(data["name"])
    scene.collection.children.link(home)
    for ob in new["objects"]:
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        home.objects.link(ob)
    return home


def base(name, known):
    """Blender adds .001 to a name that is taken."""
    if name in known:
        return name
    stem, _, tail = name.rpartition(".")
    return stem if tail.isdigit() and stem in known else None


# -- materials ----------------------------------------------------------------------------------------------
class Look:
    """Nodes for one material."""

    def __init__(self, mat, spec, folder, images, uvs):
        self.spec, self.folder, self.images, self.uvs, self.done = spec, folder, images, uvs, {}
        if bpy.app.version < (5, 0, 0):
            mat.use_nodes = True
        self.tree = mat.node_tree
        self.tree.nodes.clear()
        self.out = self.node("ShaderNodeOutputMaterial", 600, 0)
        self.bsdf = self.node("ShaderNodeBsdfPrincipled", 250, 0)
        self.tree.links.new(self.bsdf.outputs[0], self.out.inputs["Surface"])
        self.row = 300

    def node(self, kind, x, y, **values):
        n = self.tree.nodes.new(kind)
        n.location = (x, y)
        for k, v in values.items():
            setattr(n, k, v)
        return n

    def link(self, a, b):
        self.tree.links.new(a, b)

    def picture(self, pic, color):
        """Texture node; used once for color and alpha of the same file."""
        key = (pic["file"], color, tuple(pic["repeat"]), tuple(pic["offset"]), pic.get("uv", 0))
        if key in self.done:
            return self.done[key]
        same = (pic["file"], color)
        if same not in self.images:
            image = bpy.data.images.load(os.path.join(self.folder, "textures", pic["file"]), check_existing=False)
            image.colorspace_settings.name = "sRGB" if color and not image.is_float else (
                image.colorspace_settings.name if color else "Non-Color")
            image.alpha_mode = "CHANNEL_PACKED"
            self.images[same] = image
        tex = self.node("ShaderNodeTexImage", -550, self.row, image=self.images[same])
        self.row -= 320
        moved = pic["repeat"] != [1.0, 1.0] or any(pic["offset"])
        name = self.uvs[pic.get("uv", 0)] if 0 < pic.get("uv", 0) < len(self.uvs) else None
        if moved or name:
            coord = self.node("ShaderNodeUVMap", -950, tex.location.y)
            if name:
                coord.uv_map = name
            place = self.node("ShaderNodeMapping", -750, tex.location.y)
            place.inputs["Location"].default_value = (*pic["offset"], 0)
            place.inputs["Scale"].default_value = (*pic["repeat"], 1)
            self.link(coord.outputs[0], place.inputs[0])
            self.link(place.outputs[0], tex.inputs[0])
        self.done[key] = tex
        return tex

    def math(self, how, a, b):
        n = self.node("ShaderNodeMath", 50, self.row, operation=how)
        for slot, v in zip(n.inputs, (a, b)):
            if isinstance(v, (int, float)):
                slot.default_value = v
            else:
                self.link(v, slot)
        return n.outputs[0]

    def color(self, slot, color=True):
        """Socket or numbers of a color."""
        pic, number = self.spec[slot + "_tex"], self.spec[slot]
        if not pic:
            return None, number
        out = self.picture(pic, True).outputs["Color"]
        if pic["invert"]:
            n = self.node("ShaderNodeInvert", -200, self.row)
            self.link(out, n.inputs["Color"])
            out = n.outputs[0]
        gain = [g * v for g, v in zip(pic["gain"], number)] if slot == "glow" else pic["gain"]
        strength = max(1.0, *gain)
        if any(abs(g - 1.0) > 1e-4 for g in gain):
            n = self.node("ShaderNodeMix", -200, 300 if slot == "color" else -300, data_type="RGBA", blend_type="MULTIPLY",
                          clamp_result=False)
            n.inputs[0].default_value = 1.0
            sockets = [i for i in n.inputs if i.type == "RGBA"]
            self.link(out, sockets[0])
            sockets[1].default_value = (*gain, 1.0)
            out = next(o for o in n.outputs if o.type == "RGBA")
        return out, strength

    def number(self, slot):
        """Socket or value of a single number."""
        pic, number = self.spec[slot + "_tex"], self.spec[slot]
        if not pic:
            return number
        if pic["channel"] == "A":  # from the color picture when there is one, else from its own
            color = self.spec["color_tex"]
            shared = color and all(color.get(k) == pic.get(k) for k in ("file", "repeat", "offset", "uv"))
            out = self.picture(pic, bool(shared)).outputs["Alpha"]
        else:
            tex = self.picture(pic, False)
            if pic["channel"] == "L":
                n = self.node("ShaderNodeRGBToBW", -200, tex.location.y)
                self.link(tex.outputs["Color"], n.inputs[0])
                out = n.outputs[0]
            else:
                n = next((x for x in self.tree.nodes if x.type == "SEPARATE_COLOR" and x.inputs[0].links[0].from_node == tex), None)
                if not n:
                    n = self.node("ShaderNodeSeparateColor", -200, tex.location.y)
                    self.link(tex.outputs["Color"], n.inputs[0])
                out = n.outputs["RGB".index(pic["channel"])]
        if pic["invert"]:
            out = self.math("SUBTRACT", 1.0, out)
        gain = pic["gain"][0]
        return self.math("MULTIPLY", out, gain) if abs(gain - 1.0) > 1e-4 else out

    def put(self, name, value):
        slot = self.bsdf.inputs[name]
        if isinstance(value, (int, float)):
            slot.default_value = value
        elif isinstance(value, (list, tuple)):
            slot.default_value = (*value, 1.0)
        else:
            self.link(value, slot)

    def build(self, mat):
        s = self.spec
        socket, number = self.color("color")
        self.put("Base Color", socket or number)
        self.put("Metallic", self.number("metal"))
        self.put("Roughness", self.number("rough"))
        self.put("Specular IOR Level", s["specular"])
        socket, number = self.color("glow")
        if socket or max(number) > 0:
            self.put("Emission Color", socket or number)
            self.put("Emission Strength", 1.0)
        if s["normal_tex"]:
            tex = self.picture(s["normal_tex"], False)
            out = tex.outputs["Color"]
            if s["normal_directx"]:
                n = self.node("ShaderNodeRGBCurve", -200, tex.location.y, label="DirectX to OpenGL")
                green = n.mapping.curves[1]
                green.points[0].location, green.points[-1].location = (0.0, 1.0), (1.0, 0.0)
                n.mapping.update()
                self.link(out, n.inputs["Color"])
                out = n.outputs[0]
            n = self.node("ShaderNodeNormalMap", 50, tex.location.y)
            n.inputs["Strength"].default_value = s["normal_depth"]
            if 0 < s["normal_tex"].get("uv", 0) < len(self.uvs):
                n.uv_map = self.uvs[s["normal_tex"]["uv"]]
            self.link(out, n.inputs["Color"])
            self.put("Normal", n.outputs[0])
        alpha = self.number("alpha")
        if s["alpha_mode"] == "mask":
            alpha = self.math("GREATER_THAN", alpha, s["cutoff"])
        if s["side"] != "both":  # cloth made of two layers, each seen from one side
            back = self.node("ShaderNodeNewGeometry", -200, self.row).outputs["Backfacing"]
            alpha = self.math("MULTIPLY", self.math("SUBTRACT", 1.0, back), alpha)
        self.put("Alpha", alpha)
        mat.surface_render_method = "DITHERED"
        mat.use_backface_culling = False
        mat.diffuse_color = (*(s["color"] if not s["color_tex"] else (0.8, 0.8, 0.8)), 1.0)


def paint(data, folder, new):
    """Materials from scene.json in place of what the importer made."""
    specs = {}
    for m in data["materials"]:
        specs[m["name"]] = m
        specs.setdefault(m.get("group", m["name"]), m)
    ready, images, missing = {}, {}, []
    for ob in new["objects"]:
        if ob.type != "MESH":
            continue
        uvs = [u.name for u in ob.data.uv_layers] or ["UVMap"]
        for i, slot in enumerate(ob.material_slots):
            old = slot.material
            key = base(old.name, specs) if old else None
            if key is None:
                missing.append("%s[%d]" % (ob.name, i))
                continue
            name = specs[key]["name"]
            if name not in ready:
                mat = bpy.data.materials.new(name)
                Look(mat, specs[key], folder, images, uvs).build(mat)
                ready[name] = mat
            slot.material = ready[name]
        lift(ob, {name: s["side"] for name, s in specs.items() if s["name"] == name})
    for mat in new["materials"]:
        if mat.users == 0:
            bpy.data.materials.remove(mat)
    for name, mat in ready.items():
        mat.name = name
    for image in new["images"]:
        if image.users == 0:
            bpy.data.images.remove(image)
    return missing


def lift(ob, sides):
    """Cycles skips a layer that lies exactly behind another one, so a coat and its lining move apart by a hair."""
    ways = [sides.get(s.material.name.split(".")[0] if s.material else "", "both") for s in ob.material_slots]
    size = ob.matrix_world.to_scale()
    size = sum(abs(v) for v in size) / 3 or 1.0
    points = sorted({v for p in ob.data.polygons if p.material_index < len(ways) and ways[p.material_index] != "both"
                     for v in p.vertices})
    if points:
        group = ob.vertex_groups.new(name="layers")
        group.add(points, 1.0, "REPLACE")
        m = ob.modifiers.new("Layers", "DISPLACE")
        m.direction, m.mid_level, m.strength, m.vertex_group = "NORMAL", 0.0, HAIR * CM / size, group.name


# -- camera and light ----------------------------------------------------------------------------------------
def add_camera(cam, data, scene, home):
    """The camera of Maya, frame by frame."""
    lens = bpy.data.cameras.new(cam["name"])
    ob = bpy.data.objects.new(cam["name"], lens)
    home.objects.link(ob)
    lens.sensor_width, lens.sensor_height = cam["film"]
    wide, high = cam["size"][0] * cam["pixel"], cam["size"][1]
    across = {0: wide / high >= cam["film"][0] / cam["film"][1], 1: True, 2: False,
              3: wide / high < cam["film"][0] / cam["film"][1]}.get(cam["fit"], True)
    lens.sensor_fit = "HORIZONTAL" if across else "VERTICAL"
    lens.clip_start, lens.clip_end = max(cam["near"] * CM, 1e-4), cam["far"] * CM
    if cam["dof"]:
        lens.dof.use_dof = True
    turns = None
    for i, row in enumerate(cam["frames"]):
        f = data["first"] + i
        m = Matrix([row["matrix"][k:k + 4] for k in range(0, 16, 4)]).transposed()
        place, turn, _ = (TO_BLENDER @ m).decompose()
        ob.location = place * CM
        turns = turn.to_euler("XYZ", turns) if turns else turn.to_euler("XYZ")
        ob.rotation_euler = turns
        ob.keyframe_insert("location", frame=f)
        ob.keyframe_insert("rotation_euler", frame=f)
        lens.lens = row["focal"]
        side = cam["film"][0] if across else cam["film"][1]
        lens.shift_x, lens.shift_y = row["shift"][0] * 25.4 / side, row["shift"][1] * 25.4 / side
        lens.keyframe_insert("lens", frame=f)
        if cam["dof"]:
            lens.dof.focus_distance, lens.dof.aperture_fstop = row["focus"] * CM, row["fstop"]
            lens.dof.keyframe_insert("focus_distance", frame=f)
    scene.camera = ob
    scene.render.resolution_x, scene.render.resolution_y = cam["size"]
    scene.render.pixel_aspect_x = cam["pixel"]
    return ob


def size_of(data):
    points = [p for c in data["check"] for row in c["frames"].values() for p in row]
    low = [min(p[k] for p in points) * CM for k in range(3)]
    high = [max(p[k] for p in points) * CM for k in range(3)]
    return Vector((low[0], -high[2], low[1])), Vector((high[0], -low[2], high[1]))


def add_stage(data, scene, camera):
    """A light and a camera to look at the character with; a collection of its own, easy to delete."""
    stage = bpy.data.collections.new("Preview")
    scene.collection.children.link(stage)
    low, high = size_of(data)
    middle, tall = (low + high) / 2, max(high.z - low.z, 0.01)
    for name, turn, power in (("Key", (50, 0, 35), 3.0), ("Fill", (60, 0, -60), 1.2), ("Rim", (-50, 0, 20), 2.0)):
        light = bpy.data.lights.new(name, "SUN")
        light.energy, light.angle = power, math.radians(8)
        ob = bpy.data.objects.new(name, light)
        ob.rotation_euler = [math.radians(a) for a in turn]
        ob.location = middle + Vector((0, 0, tall))
        stage.objects.link(ob)
    if not camera:
        lens = bpy.data.cameras.new("Preview camera")
        lens.lens, lens.clip_start, lens.clip_end = 70, tall * 0.01, tall * 100
        ob = bpy.data.objects.new("Preview camera", lens)
        far = max(tall, (high.x - low.x) * 1.0) * 1.15 * 70 / 24
        ob.location = (middle.x, low.y - far, middle.z)
        ob.rotation_euler = (math.radians(90), 0, 0)
        stage.objects.link(ob)
        scene.camera = ob
        scene.render.resolution_x, scene.render.resolution_y = 1080, 1440
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    if bpy.app.version < (5, 0, 0):
        world.use_nodes = True
    back = next((n for n in world.node_tree.nodes if n.type == "BACKGROUND"), None)
    if back:
        back.inputs[0].default_value, back.inputs[1].default_value = (0.5, 0.5, 0.5, 1), 0.6


# -- did all arrive? ----------------------------------------------------------------------------------------------
def compare(data, new, scene):
    """Largest distance in centimetres between the points Maya wrote down and the same ones here."""
    worst, where = 0.0, None
    meshes = {o.name.split(".")[0]: o for o in new["objects"] if o.type == "MESH"}
    now = scene.frame_current
    lifted = [m for o in meshes.values() for m in o.modifiers if m.name == "Layers"]
    for m in lifted:
        m.show_viewport = False
    for f in sorted({int(f) for c in data["check"] for f in c["frames"]}):
        scene.frame_set(f)
        graph = bpy.context.evaluated_depsgraph_get()
        for c in data["check"]:
            points = c["frames"].get(str(f))
            if not points:
                continue
            ob = meshes.get(c["mesh"])
            if not ob:
                raise RuntimeError("The mesh %s did not arrive." % c["mesh"])
            shown = ob.evaluated_get(graph)
            mesh = shown.to_mesh()
            if len(mesh.vertices) != c["vertices"]:
                raise RuntimeError("The mesh %s arrived with %d points instead of %d." % (c["mesh"], len(mesh.vertices), c["vertices"]))
            for i, p in zip(c["ids"], points):
                here = shown.matrix_world @ mesh.vertices[i].co
                d = (here - TO_BLENDER @ Vector(p) * CM).length / CM
                if d > worst:
                    worst, where = d, (c["mesh"], f, i)
            shown.to_mesh_clear()
    for m in lifted:
        m.show_viewport = True
    scene.frame_set(now)
    return worst, where


def build(folder, blend=None):
    with open(os.path.join(folder, "scene.json"), encoding="utf-8") as f:
        data = json.load(f)
    scene = bpy.context.scene
    if blend:
        for ob in list(bpy.data.objects):
            bpy.data.objects.remove(ob)
        for c in list(bpy.data.collections):
            bpy.data.collections.remove(c)
        for kind in (bpy.data.meshes, bpy.data.materials, bpy.data.cameras, bpy.data.lights):
            for x in list(kind):
                kind.remove(x)
        scene.unit_settings.system, scene.unit_settings.scale_length = "METRIC", 1.0
    if blend or not [o for o in scene.objects if o.animation_data]:
        whole = int(round(data["fps"]))
        near = abs(data["fps"] * 1.001 - whole) < 0.002  # 23.976, 29.97, 59.94
        scene.render.fps, scene.render.fps_base = (whole, 1.001) if near and abs(data["fps"] - whole) > 1e-4 else (
            whole, whole / data["fps"])
        scene.frame_start, scene.frame_end = data["first"], data["last"]
        if data["first"] < 0:
            bpy.context.preferences.edit.use_negative_frames = True
    if blend:  # paths are kept relative to the file, so the folder can be moved
        bpy.ops.wm.save_as_mainfile(filepath=blend, check_existing=False)
    new = bring_in(data, folder, scene)
    home = gather(data, new, scene)
    missing = paint(data, folder, new)
    for ob in new["objects"]:
        if ob.type == "ARMATURE":
            ob.name = ob.data.name = data["name"] + "_bones"
            ob.show_in_front = False
            ob.data.display_type = "STICK"
            if ob.animation_data and ob.animation_data.action:
                ob.animation_data.action.name = data["name"] + "_motion"
    camera = add_camera(data["camera"], data, scene, home) if data["camera"] else None
    if blend:
        add_stage(data, scene, camera)
        scene.view_settings.view_transform = "Standard"  # colors as they are painted; AgX makes anime pale
    scene.frame_set(data["first"])
    apart, where = compare(data, new, scene)
    if blend:
        bpy.ops.file.make_paths_relative()
        for text in list(bpy.data.texts):
            bpy.data.texts.remove(text)
        bpy.ops.wm.save_as_mainfile(filepath=blend, check_existing=False, compress=True)
        for old in (blend + "1",):
            if os.path.isfile(old):
                os.remove(old)
    return {"ok": True, "apart": apart, "where": where, "unmatched": missing, "blender": bpy.app.version_string}


def main():
    own = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(own) < 2:
        print(build(folder_of_this_file()))
        return
    folder, blend = own[:2]
    try:
        answer = build(folder, blend)
    except Exception as e:
        traceback.print_exc()
        answer = {"ok": False, "error": str(e).strip().splitlines()[-1] if str(e).strip() else type(e).__name__}
    with open(os.path.join(folder, "result.json"), "w", encoding="utf-8") as f:
        json.dump(answer, f, ensure_ascii=False)


main()
