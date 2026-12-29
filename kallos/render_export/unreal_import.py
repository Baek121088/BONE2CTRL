# -*- coding: utf-8 -*-
"""Puts a character exported by BONE2CTRL together in Unreal Engine 5.

BONE2CTRL runs this by itself when a project was chosen. By hand: turn on the plugin "Python Editor Script Plugin", then
Tools > Execute Python Script and choose this file. Everything lands in /Game/BONE2CTRL/<name>. Running it again replaces
the character; materials, textures and level sequences that were changed in Unreal since then stay as they are.
"""
import contextlib
import hashlib
import json
import os
import struct
import sys
import tempfile
import traceback
import zlib

import unreal

HOME = "/Game/BONE2CTRL"
SHARED = HOME + "/Shared"
lib, mat_lib = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()
warnings, kept = [], []


def folder_of_this_file():
    for path in (globals().get("__file__"), sys.argv[0] if sys.argv else ""):
        if path and os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(path)), "scene.json")):
            return os.path.dirname(os.path.abspath(path))
    raise RuntimeError("scene.json is not next to unreal_import.py")


def give(thing, **values):
    """Set properties; ones that this version of the engine does not have are left out."""
    for k, v in values.items():
        try:
            thing.set_editor_property(k, v)
        except Exception as e:  # noqa
            unreal.log("BONE2CTRL: %s has no %s (%s)" % (type(thing).__name__, k, str(e)[:120]))
    return thing


@contextlib.contextmanager
def one_importer():
    """The engine has two importers. For a mesh that exists already it changes to the other one, which does not know our
    settings: every second time the expressions would be lost. So the other one is off for a moment."""
    switch, system = "Interchange.FeatureFlags.Import.%s", unreal.SystemLibrary
    was = {}
    for name in ("Enable", "FBX"):
        try:
            was[name] = system.get_console_variable_int_value(switch % name)
        except Exception:  # noqa - an older engine
            continue
        system.execute_console_command(None, "%s 0" % (switch % name))
    try:
        yield
    finally:
        for name, value in was.items():
            system.execute_console_command(None, "%s %d" % (switch % name, value))


# -- what the user has changed ------------------------------------------------------------------------------------
class Made(object):
    """Remembers the files of the assets as this script left them, so that later changes of the user are seen."""

    def __init__(self, place):
        self.book = os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir()), "BONE2CTRL.json")
        self.place, self.known = place, {}
        try:
            with open(self.book, encoding="utf-8") as f:
                self.known = json.load(f)
        except (OSError, ValueError):
            pass
        try:
            open_ones = {str(p.get_name()) for p in unreal.EditorLoadingAndSavingUtils.get_dirty_content_packages()}
        except Exception:  # noqa - an engine without this list
            open_ones = set()
        now = self.look()
        broken = self.known.get("unfinished", {}).get(place)  # stopped halfway: what is there comes from this script
        self.changed = {a for a in now if a in broken} if broken is not None else {
            a for a in now if a in open_ones or self.known.get(a) != now[a]}
        self.known.setdefault("unfinished", {})[place] = sorted(self.changed)
        self.write()

    def look(self):
        out = {}
        for path in lib.list_assets(self.place, recursive=True) if lib.does_directory_exist(self.place) else []:
            asset = str(path).split(".")[0]
            file = os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir()),
                                asset[len("/Game/"):] + ".uasset")
            try:
                with open(file, "rb") as f:
                    out[asset] = hashlib.sha1(f.read()).hexdigest()
            except OSError:
                pass
        return out

    def remember(self):
        now = self.look()
        self.known = {a: h for a, h in self.known.items() if not a.startswith(self.place + "/")}
        self.known.update({a: h for a, h in now.items() if a not in self.changed})
        self.known["unfinished"].pop(self.place, None)
        self.write()

    def write(self):
        try:
            with open(self.book, "w", encoding="utf-8") as f:
                json.dump(self.known, f, indent=1)
        except OSError as e:
            unreal.log_warning("BONE2CTRL: %s" % e)


made = None


def bring(path, place, name, factory, options=None):
    """Import one file. Returns the assets. A factory of our own keeps the import the same in all versions."""
    task = unreal.AssetImportTask()
    give(task, filename=path, destination_path=place, destination_name=name, automated=True, replace_existing=True,
         replace_existing_settings=True, save=False, factory=factory)
    if options:
        task.set_editor_property("options", options)
    tools.import_asset_tasks([task])
    return [a for a in (unreal.load_asset(str(p)) for p in task.get_editor_property("imported_object_paths")) if a]


# -- textures ---------------------------------------------------------------------------------------------------
def png(path, color):
    raw = b"".join(b"\0" + bytes(color) * 4 for _ in range(4))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 6, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def texture(path, place, name, use, directx=False):
    """`use`: color, data or normal."""
    found = bring(path, place, name, unreal.TextureFactory())
    if not found:
        return None
    t = found[0]
    kind = unreal.TextureCompressionSettings
    if use == "color":
        give(t, srgb=True, compression_settings=kind.TC_DEFAULT)
    elif use == "normal":
        give(t, srgb=False, compression_settings=kind.TC_NORMALMAP, flip_green_channel=not directx)
    else:
        give(t, srgb=False, compression_settings=kind.TC_MASKS)
    return t


def basics():
    """The pictures a slot has when the character has none."""
    out = {}
    for use, name, color in (("color", "T_B2C_White", (255, 255, 255, 255)), ("data", "T_B2C_WhiteData", (255, 255, 255, 255)),
                             ("normal", "T_B2C_Flat", (128, 128, 255, 255))):
        path = "%s/%s" % (SHARED, name)
        if not lib.does_asset_exist(path):
            file = os.path.join(tempfile.mkdtemp(prefix="b2c"), name + ".png")
            png(file, color)
            texture(file, SHARED, name, use, True)
            lib.save_asset(path)
        out[use] = unreal.load_asset(path)
    return out


# -- the parent materials --------------------------------------------------------------------------------------------
class Graph(object):
    def __init__(self, mat):
        self.mat, self.x, self.y = mat, -900, -600

    def add(self, kind, **values):
        n = mat_lib.create_material_expression(self.mat, getattr(unreal, "MaterialExpression" + kind), self.x, self.y)
        self.y += 90
        for k, v in values.items():
            n.set_editor_property(k, v)
        return n

    def wire(self, a, out, b, into):
        if not mat_lib.connect_material_expressions(a, out, b, into):
            raise RuntimeError("Material nodes do not fit: %s.%s > %s.%s" % (a.get_name(), out, b.get_name(), into))

    def two(self, kind, a, b, a_out="", b_out=""):
        n = self.add(kind)
        self.wire(a, a_out, n, "A")
        self.wire(b, b_out, n, "B")
        return n

    def lerp(self, a, b, alpha, b_out=""):
        n = self.two("LinearInterpolate", a, b, b_out=b_out)
        self.wire(alpha, "", n, "Alpha")
        return n

    def number(self, name, value):
        return self.add("ScalarParameter", parameter_name=name, default_value=value)

    def vector(self, name, value):
        return self.add("VectorParameter", parameter_name=name, default_value=unreal.LinearColor(*value))

    def picture(self, name, use, tex, uv):
        kind = {"color": unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, "data": unreal.MaterialSamplerType.SAMPLERTYPE_MASKS,
                "normal": unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL}[use]
        n = self.add("TextureSampleParameter2D", parameter_name=name, texture=tex, sampler_type=kind,
                     sampler_source=unreal.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)
        self.wire(uv, "", n, "UVs")
        return n

    def channel(self, name, tex, uv):
        """One number out of a picture: which channel, turned around, times a value."""
        pic = self.picture(name + "Texture", "data", tex, uv)
        both = self.add("AppendVector")
        self.wire(pic, "RGB", both, "A")
        self.wire(pic, "A", both, "B")
        pick, four = self.vector(name + "Channel", (1, 0, 0, 0)), self.add("AppendVector")
        self.wire(pick, "", four, "A")
        self.wire(pick, "A", four, "B")
        value = self.two("DotProduct", both, four)
        other = self.add("OneMinus")
        self.wire(value, "", other, "")
        return self.lerp(value, other, self.number(name + "Invert", 0.0)), self.number(name, 1.0)


def parent(kind, pictures):
    """M_B2C_Opaque, M_B2C_Cutout or M_B2C_Fade."""
    name = "M_B2C_" + kind
    path = "%s/%s" % (SHARED, name)
    if lib.does_asset_exist(path):
        return unreal.load_asset(path)
    m = tools.create_asset(name, SHARED, unreal.Material, unreal.MaterialFactoryNew())
    give(m, two_sided=True, used_with_skeletal_mesh=True, used_with_morph_targets=True, used_with_geometry_cache=True)
    if kind != "Opaque":
        give(m, blend_mode=unreal.BlendMode.BLEND_MASKED, opacity_mask_clip_value=0.5)
    g, prop = Graph(m), unreal.MaterialProperty

    def end(node, slot, out=""):
        if not mat_lib.connect_material_property(node, out, slot):
            raise RuntimeError("Material output does not fit: %s" % slot)

    # UV: set 0 or 1, times and plus
    pick = g.lerp(g.add("TextureCoordinate", coordinate_index=0), g.add("TextureCoordinate", coordinate_index=1), g.number("SecondUV", 0.0))
    tile, move = g.vector("Tiling", (1, 1, 0, 0)), g.vector("Offset", (0, 0, 0, 0))
    pairs = []
    for v in (tile, move):
        n = g.add("ComponentMask", r=True, g=True, b=False, a=False)
        g.wire(v, "", n, "")
        pairs.append(n)
    uv = g.two("Add", g.two("Multiply", pick, pairs[0]), pairs[1])
    g.x, g.y = -300, -900
    base = g.picture("ColorTexture", "color", pictures["color"], uv)
    end(g.two("Multiply", base, g.vector("Color", (1, 1, 1, 1)), "RGB"), prop.MP_BASE_COLOR)
    for slot, out in (("Metallic", prop.MP_METALLIC), ("Roughness", prop.MP_ROUGHNESS)):
        value, times = g.channel(slot, pictures["data"], uv)
        end(g.two("Multiply", value, times), out)
    end(g.number("Specular", 0.5), prop.MP_SPECULAR)
    glow = g.picture("GlowTexture", "color", pictures["color"], uv)
    end(g.two("Multiply", glow, g.vector("Glow", (0, 0, 0, 0)), "RGB"), prop.MP_EMISSIVE_COLOR)
    flat = g.add("Constant3Vector", constant=unreal.LinearColor(0, 0, 1, 1))
    end(g.lerp(flat, g.picture("NormalTexture", "normal", pictures["normal"], uv), g.number("NormalStrength", 1.0), "RGB"),
        prop.MP_NORMAL)
    if kind != "Opaque":
        g.x, g.y = 200, 200
        value, times = g.channel("Opacity", pictures["data"], uv)
        value = g.lerp(value, base, g.number("OpacityFromColor", 0.0), "A")
        value = g.two("Multiply", value, times)
        if kind == "Cutout":  # cut at 0.5: move the wanted limit there
            value = g.two("Add", g.two("Subtract", value, g.number("Cutoff", 0.3333)), g.add("Constant", r=0.5))
        else:
            soft = g.add("MaterialFunctionCall")
            soft.set_material_function(unreal.load_asset(
                "/Engine/Functions/Engine_MaterialFunctions02/Utility/DitherTemporalAA"))
            names = [str(n) for n in mat_lib.get_material_expression_input_names(soft)]
            g.wire(value, "", soft, next(n for n in names if n.lower().startswith("alpha")))
            value = soft
        end(value, prop.MP_OPACITY_MASK)
    mat_lib.recompile_material(m)
    lib.save_asset(path)
    return m


# -- the materials of the character -----------------------------------------------------------------------------------
def dress(data, folder, place):
    """{name in the file: material instance}"""
    pictures, done, out = basics(), {}, {}
    parents = {}

    def get(pic, use, directx=False):
        key = (pic["file"], use)
        if key not in done:
            stem = "T_" + os.path.splitext(pic["file"])[0] + {"color": "", "data": "_data", "normal": "_normal"}[use]
            there = "%s/Textures/%s" % (place, stem)
            if there in made.changed:
                kept.append(stem)
                done[key] = unreal.load_asset(there)
        if key not in done:
            done[key] = texture(os.path.join(folder, "textures", pic["file"]), place + "/Textures", stem, use, directx)
            if not done[key]:
                warnings.append("The picture %s was not imported." % pic["file"])
        return done[key] or pictures[use]

    for m in data["materials"]:
        mode = m["alpha_mode"]
        kind = {"opaque": "Opaque", "mask": "Cutout"}.get(mode, "Fade")
        parents[kind] = parents.get(kind) or parent(kind, pictures)
        name = "MI_" + m["name"]
        path = "%s/Materials/%s" % (place, name)
        mi = unreal.load_asset(path) if lib.does_asset_exist(path) else None
        if mi and path in made.changed:
            kept.append(name)
            out[m["name"]] = out[m.get("group", m["name"])] = mi
            continue
        if not mi:
            mi = tools.create_asset(name, place + "/Materials", unreal.MaterialInstanceConstant,
                                    unreal.MaterialInstanceConstantFactoryNew())
        mat_lib.set_material_instance_parent(mi, parents[kind])

        def number(key, value):
            mat_lib.set_material_instance_scalar_parameter_value(mi, key, float(value))

        def vector(key, value):
            mat_lib.set_material_instance_vector_parameter_value(mi, key, unreal.LinearColor(*(list(value) + [0.0] * 4)[:4]))

        def picture(key, tex):
            mat_lib.set_material_instance_texture_parameter_value(mi, key, tex)

        first = m["color_tex"] or m["alpha_tex"] or m["normal_tex"] or m["rough_tex"] or m["glow_tex"]
        if first:
            (ru, rv), (ou, ov) = first["repeat"], first["offset"]
            vector("Tiling", (ru, rv))
            vector("Offset", (ou, 1.0 - rv - ov))  # V starts at the top here
            number("SecondUV", 1.0 if first.get("uv", 0) == 1 else 0.0)
        color = m["color_tex"]
        if color:
            picture("ColorTexture", get(color, "color"))
        vector("Color", color["gain"] if color else m["color"])
        for slot, key in (("metal", "Metallic"), ("rough", "Roughness")):
            channel(m, slot, key, get, number, vector, picture)
        number("Specular", m["specular"])
        glow = m["glow_tex"]
        if glow and max(m["glow"]) > 0:
            picture("GlowTexture", get(glow, "color"))
        vector("Glow", [a * b for a, b in zip(m["glow"], glow["gain"])] if glow else m["glow"])
        if m["normal_tex"]:
            picture("NormalTexture", get(m["normal_tex"], "normal", m["normal_directx"]))
            number("NormalStrength", m["normal_depth"])
        else:
            number("NormalStrength", 0.0)
        if kind != "Opaque":
            alpha = m["alpha_tex"]
            if alpha and alpha["channel"] == "A" and color and alpha["file"] == color["file"] and not alpha["invert"]:
                number("OpacityFromColor", 1.0)
                number("Opacity", alpha["gain"][0])
            else:
                number("OpacityFromColor", 0.0)
                channel(m, "alpha", "Opacity", get, number, vector, picture)
            if kind == "Cutout":
                number("Cutoff", m["cutoff"])
        own = mi.get_editor_property("base_property_overrides")  # cloth of two layers: each is seen from its own side
        give(own, override_two_sided=m["side"] != "both", two_sided=m["side"] == "both")
        give(mi, base_property_overrides=own)
        mat_lib.update_material_instance(mi)
        out[m["name"]] = mi
        out[m.get("group", m["name"])] = mi
    return out


def channel(m, slot, key, get, number, vector, picture):
    pic = m[slot + "_tex"]
    if not pic:
        number(key, m[slot])
        return
    picture(key + "Texture", get(pic, "data"))
    vector(key + "Channel", {"R": (1, 0, 0, 0), "G": (0, 1, 0, 0), "B": (0, 0, 1, 0), "A": (0, 0, 0, 1),
                             "L": (0.3, 0.59, 0.11, 0)}[pic["channel"]])
    number(key + "Invert", 1.0 if pic["invert"] else 0.0)
    number(key, pic["gain"][0])


def worn(asset, place, data):
    """{slot: material} of the materials that the user has put on the character in place of ours."""
    ours, out = {"%s/Materials/MI_%s" % (place, m["name"]) for m in data["materials"]}, {}
    if isinstance(asset, unreal.SkeletalMesh):
        rows = [(slot_name(s), s.get_editor_property("material_interface")) for s in asset.get_editor_property("materials")]
    elif isinstance(asset, unreal.GeometryCache):
        rows = zip([str(n) for n in asset.get_editor_property("material_slot_names")], asset.get_editor_property("materials"))
    else:
        rows = []
    for name, mat in rows:
        path = str(mat.get_path_name()).split(".")[0] if mat else ""
        if path and path not in ours and not path.startswith("/Engine/"):
            out[name] = mat
            kept.append(path.rsplit("/", 1)[-1])
    return out


def slot_name(slot):
    return str(slot.get_editor_property("imported_material_slot_name") if hasattr(slot, "imported_material_slot_name")
               else slot.get_editor_property("material_slot_name"))


# -- the character ----------------------------------------------------------------------------------------------------
def import_bones(data, folder, place):
    """Skeletal mesh and animation. Returns (mesh, animation).

    One after the other: when both come at once and the mesh is there already, the engine leaves the old animation."""
    file = os.path.join(folder, data["file"]).replace("\\", "/")
    kinds = unreal.FBXImportType
    for_mesh = dict(import_morph_targets=True, use_t0_as_ref_pose=False, convert_scene=True, convert_scene_unit=True,
                    force_front_x_axis=False, import_uniform_scale=1.0, import_meshes_in_bone_hierarchy=False,
                    preserve_smoothing_groups=True, update_skeleton_reference_pose=True,
                    normal_import_method=unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)
    # preserve_local_transform: the values in the file already fit how this engine puts stretched bones together
    for_anim = dict(preserve_local_transform=True, convert_scene=True, convert_scene_unit=True, import_uniform_scale=1.0, import_bone_tracks=True,
                    animation_length=unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME, use_default_sample_rate=False,
                    custom_sample_rate=int(round(data["fps"])), snap_to_closest_frame_boundary=True, remove_redundant_keys=False,
                    delete_existing_morph_target_curves=True, do_not_import_curve_with_zero=False, import_custom_attribute=False)

    def one(name, kind, values, data_class, skeleton=None):
        """Import the mesh or the animation as an asset with this name."""
        path = "%s/%s" % (place, name)
        skin = kind == kinds.FBXIT_SKELETAL_MESH
        ui = unreal.FbxImportUI()
        give(ui, automated_import_should_detect_type=False, original_import_type=kind, mesh_type_to_import=kind,
             import_as_skeletal=skin, import_mesh=skin, import_animations=not skin, import_materials=False,
             import_textures=False, create_physics_asset=False, override_full_name=True)
        if skeleton:
            give(ui, skeleton=skeleton)
        give(ui.get_editor_property("skeletal_mesh_import_data"), **for_mesh)
        give(ui.get_editor_property("anim_sequence_import_data"), **for_anim)
        # An asset that is there is imported with the settings kept in it, not with these; write them there too.
        old = unreal.load_asset(path) if lib.does_asset_exist(path) else None
        if old:
            kept = old.get_editor_property("asset_import_data")
            if not isinstance(kept, data_class):
                kept = unreal.new_object(data_class, old)
                give(old, asset_import_data=kept)
            give(kept, **values)
            kept.scripted_add_filename(file, 0, "")  # without a file that is there the engine opens a window and waits
        with one_importer():
            bring(file, place, name, unreal.FbxFactory(), ui)
        return unreal.load_asset(path) if lib.does_asset_exist(path) else None

    mesh = one("SK_" + data["name"], kinds.FBXIT_SKELETAL_MESH, for_mesh, unreal.FbxSkeletalMeshImportData)
    if not isinstance(mesh, unreal.SkeletalMesh):
        raise RuntimeError("The mesh in the FBX was not imported.")
    anim = one("AS_" + data["name"], kinds.FBXIT_ANIMATION, for_anim, unreal.FbxAnimSequenceImportData,
               mesh.get_editor_property("skeleton"))
    if not isinstance(anim, unreal.AnimSequence):
        raise RuntimeError("The motion in the FBX was not imported.")
    whole = round(data["fps"])
    if abs(data["fps"] - whole) > 1e-4:  # 23.976 and the like: the frames are there one by one, only a little slower
        give(anim, rate_scale=data["fps"] / whole)
    return mesh, anim


def import_cache(data, folder, place):
    s = unreal.AbcImportSettings()
    s.set_editor_property("import_type", unreal.AlembicImportType.GEOMETRY_CACHE)
    give(s.get_editor_property("conversion_settings"), preset=unreal.AbcConversionPreset.MAYA,
         scale=unreal.Vector(1, -1, 1), rotation=unreal.Vector(90, 0, 0), flip_u=False, flip_v=True)
    give(s.get_editor_property("sampling_settings"), sampling_type=unreal.AlembicSamplingType.PER_FRAME,
         frame_start=data["first"], frame_end=data["last"] + data["tail"], skip_empty=True)
    give(s.get_editor_property("material_settings"), create_materials=False, find_materials=False)
    give(s.get_editor_property("normal_generation_settings"), recompute_normals=False)
    give(s.get_editor_property("geometry_cache_settings"), flatten_tracks=True, compressed_position_precision=0.001,
         compressed_texture_coordinates_number_of_bits=14)
    found = bring(os.path.join(folder, data["file"]), place, "GC_" + data["name"], unreal.AlembicImportFactory(), s)
    cache = next((a for a in found if isinstance(a, unreal.GeometryCache)), None)
    if not cache:
        raise RuntimeError("The Alembic file was not imported.")
    return cache


def put_on(asset, looks):
    """Our materials into the slots, by name. Returns the names of slots without one."""
    missing = []
    if isinstance(asset, unreal.SkeletalMesh):
        slots = asset.get_editor_property("materials")
        out = unreal.Array(unreal.SkeletalMaterial)
        for s in slots:
            name = slot_name(s)
            hit = looks.get(name) or looks.get(str(s.get_editor_property("material_slot_name")))
            if hit:
                s.set_editor_property("material_interface", hit)
            else:
                missing.append(name)
            out.append(s)
        asset.set_editor_property("materials", out)
        return missing
    names = [str(n) for n in asset.get_editor_property("material_slot_names")]
    old = list(asset.get_editor_property("materials"))
    new = unreal.Array(unreal.MaterialInterface)
    for i, mat in enumerate(old):
        hit = looks.get(names[i]) if i < len(names) else None
        if not hit:
            missing.append(names[i] if i < len(names) else str(i))
        new.append(hit or mat)
    asset.set_editor_property("materials", new)
    return missing


# -- the shot -------------------------------------------------------------------------------------------------------------
def to_unreal(p):
    return unreal.Vector(p[0], p[2], p[1])


def make_shot(data, place, asset, anim):
    """A level sequence with the character and, when it was exported, the camera of Maya."""
    first_name = name = "LS_" + data["name"]
    n = 1
    while "%s/%s" % (place, name) in made.changed:  # the user has worked on it
        n += 1
        name = "%s_%d" % (first_name, n)
    if n > 1:
        kept.append(first_name)
    if lib.does_asset_exist("%s/%s" % (place, name)):
        lib.delete_asset("%s/%s" % (place, name))
    shot = tools.create_asset(name, place, unreal.LevelSequence, unreal.LevelSequenceFactoryNew())
    fps = data["fps"]
    whole = int(round(fps))
    rate = unreal.FrameRate(whole, 1) if abs(fps - whole) < 1e-4 else unreal.FrameRate(whole * 1000, 1001)
    first, end = data["first"], data["last"] + 1
    shot.set_display_rate(rate)
    shot.set_playback_start(first)
    shot.set_playback_end(end)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

    def spawn(kind, label):
        actor = actors.spawn_actor_from_class(kind, unreal.Vector(0, 0, 0))
        actor.set_actor_label(label)
        return actor

    skin = isinstance(asset, unreal.SkeletalMesh)
    actor = spawn(unreal.SkeletalMeshActor if skin else unreal.GeometryCacheActor, data["name"])
    if skin:
        actor.skeletal_mesh_component.set_skinned_asset_and_update(asset)
    else:
        actor.get_geometry_cache_component().set_editor_property("geometry_cache", asset)
    who = shot.add_spawnable_from_instance(actor)
    who.set_display_name(data["name"])
    inner = None if skin else part_of(shot, who, actor.get_editor_property("geometry_cache_component"))
    actors.destroy_actor(actor)
    if skin and anim:
        track = who.add_track(unreal.MovieSceneSkeletalAnimationTrack)
        part = track.add_section()
        params = part.get_editor_property("params")
        params.set_editor_property("animation", anim)
        part.set_editor_property("params", params)
        part.set_range(first, end)
    elif not skin:
        track = inner.add_track(unreal.MovieSceneGeometryCacheTrack)
        part = track.add_section()
        params = part.get_editor_property("params")
        params.set_editor_property("geometry_cache_asset", asset)
        part.set_editor_property("params", params)
        part.set_range(first, end)
    if data["camera"]:
        add_camera(data, shot, spawn, actors, first, end)
    lib.save_loaded_asset(shot)
    return shot


def part_of(shot, who, component):
    """The line for a component below its actor. The engine makes one more line for the actor in the level: not needed."""
    inner = shot.add_possessable(component)
    level = inner.get_parent()
    inner.set_parent(who)
    if level.is_valid() and level != who:
        level.remove()
    return inner


def add_camera(data, shot, spawn, actors, first, end):
    cam = data["camera"]
    actor = spawn(unreal.CineCameraActor, cam["name"])
    lens = actor.get_cine_camera_component()
    film = lens.get_editor_property("filmback")
    wide, high = cam["film"]
    shape = cam["size"][0] * cam["pixel"] / float(cam["size"][1])
    across = {0: shape >= wide / high, 1: True, 2: False, 3: shape < wide / high}.get(cam["fit"], True)
    if across:  # the picture has the shape of the render, so the film has it too
        high = wide / shape
    else:
        wide = high * shape
    give(film, sensor_width=wide, sensor_height=high)
    lens.set_editor_property("filmback", film)
    limits = lens.get_editor_property("lens_settings")
    give(limits, min_focal_length=1.0, max_focal_length=5000.0, min_f_stop=0.1, max_f_stop=64.0)
    lens.set_editor_property("lens_settings", limits)
    focus = lens.get_editor_property("focus_settings")
    give(focus, focus_method=unreal.CameraFocusMethod.MANUAL if cam["dof"] else unreal.CameraFocusMethod.DISABLE,
         manual_focus_distance=cam["frames"][0]["focus"])
    lens.set_editor_property("focus_settings", focus)
    lens.set_editor_property("current_focal_length", cam["frames"][0]["focal"])
    lens.set_editor_property("current_aperture", cam["frames"][0]["fstop"])
    who = shot.add_spawnable_from_instance(actor)
    who.set_display_name(cam["name"])
    inner = part_of(shot, who, lens)
    actors.destroy_actor(actor)
    track = who.add_track(unreal.MovieScene3DTransformTrack)
    part = track.add_section()
    part.set_range(first, end)
    channels = list(part.get_all_channels())
    last = None
    for i, row in enumerate(cam["frames"]):
        m = row["matrix"]
        spot = to_unreal(m[12:15])
        look = to_unreal([-v for v in m[8:11]])   # a camera of Maya looks along -Z, one of Unreal along X
        turn = unreal.MathLibrary.make_rot_from_xz(look, to_unreal(m[4:7]))
        values = [spot.x, spot.y, spot.z, turn.roll, turn.pitch, turn.yaw, 1.0, 1.0, 1.0]
        if last:
            for k in (3, 4, 5):
                values[k] += 360.0 * round((last[k] - values[k]) / 360.0)
        last = values
        for c, v in zip(channels, values):
            c.add_key(unreal.FrameNumber(first + i), v)
    if len({row["focal"] for row in cam["frames"]}) > 1:
        zoom = inner.add_track(unreal.MovieSceneFloatTrack)
        zoom.set_property_name_and_path("CurrentFocalLength", "CurrentFocalLength")
        z = zoom.add_section()
        z.set_range(first, end)
        for i, row in enumerate(cam["frames"]):
            z.get_all_channels()[0].add_key(unreal.FrameNumber(first + i), row["focal"])
    cut = shot.add_track(unreal.MovieSceneCameraCutTrack).add_section()
    cut.set_range(first, end)
    cut.set_camera_binding_id(shot.get_binding_id(who))


# -- did all arrive? -----------------------------------------------------------------------------------------------------------
def compare(data, mesh, anim):
    """Largest distance of a bone from where it is in Maya, in centimetres."""
    build = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem).get_lod_build_settings(mesh, 0)
    if build.get_editor_property("recompute_normals"):
        warnings.append("The engine made its own normals.")
    if not anim:
        raise RuntimeError("The animation did not arrive.")
    frames = data["last"] + data["tail"] - data["first"] + 1
    count = unreal.AnimationLibrary.get_num_frames(anim)
    if frames > 1 and not frames - 1 <= count <= frames + 1:
        warnings.append("The animation has %d frames instead of %d." % (count, frames))
    morphs = {str(n) for n in mesh.get_all_morph_target_names()} if hasattr(mesh, "get_all_morph_target_names") else None
    if morphs is not None:
        lost = {n for m in data["meshes"] for n in m["morphs"]} - morphs
        if lost:
            warnings.append("Expressions that did not arrive: %s" % ", ".join(sorted(lost)[:8]))
    options, worst = unreal.AnimPoseEvaluationOptions(), 0.0
    give(options, optional_skeletal_mesh=mesh, evaluation_type=unreal.AnimDataEvalType.SOURCE)
    for f, bones in data["bones"].items():
        time = (int(f) - data["first"]) / round(data["fps"])
        pose = unreal.AnimPoseExtensions.get_anim_pose_at_time(anim, time, options)
        for name, p in bones.items():
            here = unreal.AnimPoseExtensions.get_bone_pose(pose, name, unreal.AnimPoseSpaces.WORLD).translation
            worst = max(worst, (here - to_unreal(p)).length())
    return worst


def main():
    global made
    folder = folder_of_this_file()
    with open(os.path.join(folder, "scene.json"), encoding="utf-8") as f:
        data = json.load(f)
    place = "%s/%s" % (HOME, data["name"])
    made = Made(place)
    looks = dress(data, folder, place)
    anim, apart, shot = None, None, None
    here = "%s/%s" % (place, ("GC_" if data["shape"] == "exact" else "SK_") + data["name"])
    looks.update(worn(unreal.load_asset(here) if lib.does_asset_exist(here) else None, place, data))
    if data["shape"] == "exact":
        asset = import_cache(data, folder, place)
    else:
        asset, anim = import_bones(data, folder, place)
    missing = put_on(asset, looks)
    if anim:
        apart = compare(data, asset, anim)
    elif data["shape"] != "exact":
        raise RuntimeError("The animation did not arrive.")
    lib.save_directory(SHARED, only_if_is_dirty=True, recursive=True)
    lib.save_directory(place, only_if_is_dirty=True, recursive=True)
    try:
        shot = make_shot(data, place, asset, anim).get_name()
    except Exception as e:  # noqa - the character is there without it
        traceback.print_exc()
        warnings.append("The level sequence could not be made: %s" % e)
    lib.save_directory(place, only_if_is_dirty=True, recursive=True)
    made.remember()
    return {"ok": True, "content": place, "apart": apart, "unmatched": missing, "warnings": warnings,
            "kept": sorted(set(kept)), "shot": str(shot) if shot else None,
            "engine": unreal.SystemLibrary.get_engine_version()}


try:
    answer = main()
    unreal.log("BONE2CTRL: done. " + answer["content"])
except Exception as e:  # noqa
    traceback.print_exc()
    answer = {"ok": False, "error": str(e) or type(e).__name__}
    unreal.log_error("BONE2CTRL: " + answer["error"])
if unreal.SystemLibrary.is_unattended():
    with open(os.path.join(folder_of_this_file(), "result.json"), "w", encoding="utf-8") as f:
        json.dump(answer, f, ensure_ascii=False)
