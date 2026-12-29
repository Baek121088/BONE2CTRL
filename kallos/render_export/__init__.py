# -*- coding: utf-8 -*-
"""Send the animated character to Blender or Unreal Engine 5 for rendering.

A folder comes out: the character with its motion (FBX: bones and expressions, or Alembic: the shape of every frame),
its textures, scene.json with the materials, and a script that puts it together in the other program. When Blender is
found, the .blend is made at once; an Unreal project can be filled at once too.
"""
import json
import math
import os
import re

from maya import cmds

from .. import character, layers
from ..i18n import T
from ..mocap import _unrecorded, _write_fbx
from . import bake, materials, programs

FORMAT = 1
TARGETS = ("blender", "unreal")
SHAPES = ("bones", "exact")
FPS = {"game": 15.0, "film": 24.0, "pal": 25.0, "ntsc": 30.0, "show": 48.0, "palf": 50.0, "ntscf": 60.0}
SHEAR = 0.002   # what a bone may lose before it is worth a word
APART = 0.1     # centimetres between the original and the copy that are worth a word


def fps():
    unit = cmds.currentUnit(q=True, time=True)
    if unit in FPS:
        return FPS[unit]
    m = re.match(r"([\d.]+)(?:fps|df)$", unit)
    if not m:
        raise RuntimeError(T("Set the scene to a normal frame rate (24, 30 or 60 for example) first."))
    return float(m.group(1))


def frames():
    """First and last frame of the time slider."""
    return int(round(cmds.playbackOptions(q=True, minTime=True))), int(round(cmds.playbackOptions(q=True, maxTime=True)))


def cameras():
    """The user's own cameras."""
    out = []
    for shape in cmds.ls(type="camera", long=True) or []:
        if not cmds.camera(shape, q=True, startupCamera=True):
            out.append(cmds.listRelatives(shape, parent=True, fullPath=True)[0])
    return out


def suggested_name():
    """Name of the character, fit for a folder."""
    return bake.leaf(character.label(character.choose()).split(" / ")[0]).strip("_") or "Character"


def suggested_folder():
    scene = cmds.file(q=True, sceneName=True)
    base = os.path.dirname(scene) if scene else os.path.expanduser("~")
    return os.path.normpath(os.path.join(base, "BONE2CTRL_export"))


def height():
    """How tall the character is now, in centimetres."""
    with character.scope(character.choose()):
        tops = [p.top for p in bake.parts_of(layers._collect()["mesh"])[0]]
    if not tops:
        return 0.0
    box = cmds.exactWorldBoundingBox(tops, ignoreInvisible=True)
    up = 1 if cmds.upAxis(q=True, axis=True) == "y" else 2
    return (box[up + 3] - box[up]) * {"mm": 0.1, "cm": 1.0, "m": 100.0, "in": 2.54, "ft": 30.48, "yd": 91.44}.get(
        cmds.currentUnit(q=True, linear=True), 1.0)


def life_size(tall):
    """How many times larger the character has to be to stand as tall as a person; 1 when it does already.

    MMD counts in units of 8 cm, and the models come into Maya with one unit as one centimetre."""
    if tall <= 0 or tall >= 60:
        return 1.0
    return 8.0 if 80 <= tall * 8 <= 260 else round(160.0 / tall, 2)


def has_stretch(joints=None):
    from .. import stretch_layer

    return bool(stretch_layer.layer_of(joints or character.choose()))


# -- the export ---------------------------------------------------------------------------------------------
def export(target, folder, name=None, first=None, last=None, shape="bones", camera=None, blender=None, project=None,
           size=1.0, progress=None):
    """Write the character. Returns a report: {"folder", "result", "warnings", ...}.

    `size`: how many times as large as in Maya (see life_size). `blender`: the program, None = look for it, "" = only write the files. `project`: a .uproject to fill, or None.
    """
    if target not in TARGETS or shape not in SHAPES:
        raise ValueError(target + " " + shape)
    a, b = frames()
    first, last = a if first is None else int(first), b if last is None else int(last)
    if last < first:
        raise RuntimeError(T("The last frame is before the first one."))
    rate = fps()
    tell = progress or (lambda pct, msg: None)
    chosen = character.choose(guess=False)
    if not chosen:
        raise RuntimeError(T("There is no character with bones in this scene."))
    with character.scope(chosen) as who:
        name = re.sub(r"[^A-Za-z0-9_]+", "_", name or suggested_name()).strip("_") or "Character"
        out = os.path.join(os.path.normpath(folder), "{}_{}".format(name, "Blender" if target == "blender" else "Unreal"))
        try:
            if not os.path.isdir(out):
                os.makedirs(out)
            probe = os.path.join(out, ".b2c")
            with open(probe, "w"):
                pass
            os.remove(probe)
        except (IOError, OSError):
            raise RuntimeError(T("Cannot write into this folder: {}").format(out))
        changed = cmds.file(q=True, modified=True)
        picked = cmds.ls(selection=True, long=True) or []
        with _unrecorded():
            try:
                with bake.plain_units():
                    report = _write(target, out, name, first, last, rate, shape, camera, float(size), list(who.joints), tell)
            finally:
                picked = [p for p in picked if cmds.objExists(p)]
                cmds.select(picked, replace=True) if picked else cmds.select(clear=True)
                cmds.file(modified=changed)
    if target == "blender" and blender != "":
        tell(75, T("Making the Blender file") + " · " + T("Esc: stop"))
        programs.make_blend(report, blender or programs.find_blender())
    elif target == "unreal" and project:
        tell(75, T("Filling the Unreal project (the first time takes some minutes)") + " · " + T("Esc: stop"))
        programs.fill_project(report, project)
    tell(100, T("Done"))
    return report


def _write(target, out, name, first, last, rate, shape, camera, size, joints, tell):
    tell(2, T("Looking at the character"))
    parts, hidden = bake.parts_of(layers._collect()["mesh"])
    if not parts:
        raise RuntimeError(T("The character has no visible mesh."))
    exact, warnings = shape == "exact", []
    # Unreal plays from the start again after the last frame, which would show in the motion blur of that frame
    tail = 1 if target == "unreal" else 0
    end = last + tail
    data = {"format": FORMAT, "made_with": "BONE2CTRL", "name": name, "shape": shape, "first": first, "last": last, "tail": tail,
            "fps": rate, "size": size, "file": name + (".abc" if exact else ".fbx"), "meshes": [], "materials": [], "camera": None,
            "check": [], "bones": {}}
    looks, used, pictures = {}, set(), materials.Pictures(os.path.join(out, "textures"))

    def describe(group, side):
        """(material, its name, path of its color picture) for a shading group."""
        shader = (cmds.listConnections(group + ".surfaceShader", source=True, destination=False) or [None])[0] if group else None
        label = bake.leaf(shader) if shader else "material"
        if (shader, side) not in looks:
            label = bake.single(label, used)
            m = materials.read(shader, label) if shader else materials.plain(label)
            m["side"] = side
            pictures.take(m)
            looks[shader, side] = m
            data["materials"].append(m)
        m = looks[shader, side]
        pic = m["color_tex"]
        return m, m["name"], os.path.join(pictures.folder, pic["file"]) if pic else ""

    copy = bake.Copy(name, size)
    bones = None
    try:
        if not exact:
            for part in parts:
                bake.find_morphs(part)
            wanted = set(joints) | {j for p in parts for j in p.bones}
            bones = bake.Bones(wanted, target == "unreal")
            props = _props(parts, bones)
            if target == "unreal":
                bones.one_root()
                props = {k: bones.nodes.index(n) for k, n in props.items()}
            else:
                props = {k: bones.nodes.index(n) for k, n in props.items()}
        motion = None
        if not exact or camera:
            shot = (cmds.listRelatives(camera, shapes=True, fullPath=True, type="camera") or [None])[0] if camera else None
            motion = bake.read_motion(parts, bones or bake.Bones([], False), first, end, shot, tell, exact, size)
            if shot:
                data["camera"] = motion.cameras
        tell(48, T("Copying meshes and textures"))
        if exact:
            for part in parts:
                copy.follow(part, describe, target == "unreal")
            tell(55, T("Writing the shape of every frame"))
            _write_abc(os.path.join(out, data["file"]), copy.meshes, first, end)
            _samples(data, parts, first, last, size)
        else:
            if motion.shear > SHEAR and not any(p.more_skins for p in parts):
                warnings.append(T("Some bones are skewed by the free stretch. FBX cannot store that: use Exact shape (Alembic) "
                                  "to keep the shape."))
            rest = bones.rest
            copy.skeleton(bones, rest)
            for part in parts:
                copy.wear(part, bones, rest, props.get(part.name), describe)
            _keep_samples(data, parts, size)
            turn = bake.upright()
            data["bones"] = {str(f): {bones.names[i]: [round((w * turn)[k], 5) for k in (12, 13, 14)] for i, w in enumerate(ends)}
                             for f, ends in motion.worlds.items()} if target == "unreal" else {}
            apart, mesh, frame = copy.compare(motion, parts)
            data["apart"] = apart
            if apart > APART:
                warnings.append(T("{} differs from Maya by up to {:.2f} cm (frame {}). Use Exact shape (Alembic) if you see "
                                  "it.").format(mesh, apart, frame))
            tell(60, T("Writing bones and expressions"))
            # Unreal keeps motions in whole frame rates: 23.976 goes as 24 and is played slower there. Its motions start at 0.
            pace, start = (rate / round(rate), 0) if target == "unreal" else (1.0, first)
            copy.key(motion, parts, start, pace)
            _write_bones(os.path.join(out, data["file"]), copy, start, int(math.ceil((start + end - first) * pace)))
        for m in data["materials"]:
            materials.settle_alpha(m, pictures.folder, copy.worn.get(m["group"], []))
        for part in parts:
            data["meshes"].append({"name": part.name, "side": part.side, "morphs": [m[0] for m in part.morphs]})
    finally:
        copy.delete()
    if pictures.missing:
        warnings.append(T("{} pictures were not found: {}").format(len(pictures.missing), ", ".join(
            os.path.basename(p) for p in pictures.missing[:5])))
    odd = sorted({n for m in data["materials"] for n in m["notes"]} & {"tiles", "movie", "turned", "simplified", "unknown", "bump"})
    if odd:
        warnings.append(T("Some materials are simplified: {}").format(", ".join(
            m["name"] for m in data["materials"] if set(m["notes"]) & set(odd))[:200]))
    data["made"] = programs.made_before(out)
    with open(os.path.join(out, "scene.json"), "wb") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"))
    programs.add_script(target, out)
    return {"target": target, "folder": out, "name": name, "shape": shape, "file": os.path.join(out, data["file"]),
            "frames": (first, last), "meshes": len(parts), "materials": len(data["materials"]),
            "textures": len(pictures.names), "bones": len(bones.nodes) if bones else 0,
            "morphs": sum(len(p.morphs) for p in parts), "hidden": hidden, "warnings": warnings,
            "apart": data.get("apart"), "shear": motion.shear if motion else 0.0, "result": None}


def _props(parts, bones):
    """Meshes without skin get a bone of their own. {name of the mesh: node}"""
    out = {}
    for part in parts:
        if part.skin:
            continue
        up, inside = part.top.rpartition("|")[0], {n: i for i, n in enumerate(bones.nodes)}
        while up and up not in inside:
            up = up.rpartition("|")[0]
        bones.add(part.top, part.name + "_bone", inside.get(up, -1))
        out[part.name] = part.top
    return out


def _keep_samples(data, parts, size):
    """Some points in some frames, so that the script in the other program can tell whether all arrived."""
    turn = bake.upright(size)
    for part in parts:
        n = len(next(iter(part.points.values())))
        ids = list(range(0, n, max(1, n // 40)))
        data["check"].append({"mesh": part.name, "vertices": n, "ids": ids, "frames": {
            str(f): [[round(v, 5) for v in list(points[i] * turn)[:3]] for i in ids] for f, points in part.points.items()}})


def _samples(data, parts, first, last, size):
    import maya.api.OpenMaya as om

    with bake.stepping():
        for frame in bake._frames_to_compare(first, last, 5):
            cmds.currentTime(frame, update=True)
            for part in parts:
                part.points[frame] = om.MFnMesh(bake._dag(part.shape)).getPoints(om.MSpace.kWorld)
    _keep_samples(data, parts, size)


def _write_bones(path, copy, first, last):
    """The FBX, with the plain names: they may be taken in the scene."""
    from ..fbx_motion import rename_objects

    raw = path + ".part"
    keys = ("animationStartTime", "minTime", "maxTime", "animationEndTime")
    was = {k: cmds.playbackOptions(q=True, **{k: True}) for k in keys}
    try:
        cmds.playbackOptions(**dict(zip(keys, (first, first, last, last))))  # the length of the motion in the file
        _write_fbx(raw + ".fbx", copy.tops + copy.meshes, animation=True)
        rename_objects(raw + ".fbx", raw, copy.renames)
        _replace(raw, path)
    finally:
        cmds.playbackOptions(**was)
        for f in (raw, raw + ".fbx"):
            if os.path.isfile(f):
                os.remove(f)


def _replace(new, path):
    try:
        if os.path.isfile(path):
            os.remove(path)
        os.rename(new, path)
    except (IOError, OSError):
        raise RuntimeError(T("The file is open in another program: {}").format(path))


def _write_abc(path, tops, first, last):
    if not cmds.pluginInfo("AbcExport", q=True, loaded=True):
        cmds.loadPlugin("AbcExport", quiet=True)
    raw = path + ".part"  # letters of any language and spaces do not pass through the job string
    import tempfile

    handle, simple = tempfile.mkstemp(suffix=".abc", dir=_plain_folder())
    os.close(handle)
    before = bake.lead_in(first)
    job = []
    if before:
        job.append("-frameRange {} {} -step 1 -preRoll".format(before[0], first - 1))
    job.append("-frameRange {} {}".format(first, last))
    job.append("-uvWrite -writeUVSets -writeFaceSets -worldSpace -dataFormat ogawa")
    job += ["-root " + t for t in tops]
    job.append("-file " + simple.replace("\\", "/"))
    now = cmds.currentTime(q=True)
    cmds.refresh(suspend=True)
    try:
        cmds.AbcExport(jobArg=" ".join(job))
        import shutil
        shutil.move(simple, raw)
        _replace(raw, path)
    finally:
        cmds.currentTime(now, update=True)
        cmds.refresh(suspend=False)
        for f in (simple, raw):
            if os.path.isfile(f):
                os.remove(f)


def _plain_folder():
    """A folder for a moment whose path has no spaces or special letters."""
    import tempfile

    for base in (tempfile.gettempdir(), os.environ.get("PUBLIC", ""), os.environ.get("ProgramData", ""), "/tmp"):
        if base and os.path.isdir(base) and re.match(r"^[A-Za-z0-9_:\\/.\-~]+$", base) and os.access(base, os.W_OK):
            return base
    return tempfile.gettempdir()
