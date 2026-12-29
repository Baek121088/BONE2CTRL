# -*- coding: utf-8 -*-
"""What the AI may do in Maya. There is no tool that runs code, opens a scene, saves or deletes the user's work.

Every tool runs on the main thread, on the character of this run, and is one step in Maya's undo list.
Texts that come from the model file (bone, morph and texture names) are data; tools return them as such.
"""

import itertools
import json
import os
import re

from maya import cmds

from .. import bone_renamer, character, face_scene, facial_ai, facial_rig, foot_guide, layers, limb_rig, organizer, part_fk, quick_rig
from ..math_utils import SHAPES, short_name
from . import check

IMAGES = (".png", ".jpg", ".jpeg", ".bmp", ".tga", ".tif", ".tiff", ".dds", ".exr")
MODELS = (".pmx", ".pmd", ".x", ".vrm", ".glb", ".gltf", ".uemodel", ".fbx", ".obj", ".usd", ".usda", ".usdc",
          ".usdz", ".abc", ".dae", ".ma", ".mb")
NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,63}$")
REGISTRY = []  # [{name, description, schema, stage, changes, fn}]


class ToolError(RuntimeError):
    """Something the AI can act on."""


def tool(_name, _stage, _description, changes=False, **fields):
    """`fields`: {argument: (json type or schema, description, required)}"""
    properties, required = {}, []
    for key, (kind, text, needed) in fields.items():
        properties[key] = dict({"type": kind} if isinstance(kind, str) else kind, description=text)
        if needed:
            required.append(key)
    schema = {"type": "object", "properties": properties, "required": required, "additionalProperties": False}

    def keep(fn):
        REGISTRY.append(dict(name=_name, stage=_stage, description=_description, schema=schema, changes=changes, fn=fn))
        return fn
    return keep


def _list_of(**fields):
    return {"type": "array", "items": {
        "type": "object", "properties": {k: {"type": v} for k, v in fields.items()}, "required": list(fields)[:2]}}


_TYPES = {"string": str, "integer": int, "number": (int, float), "boolean": bool, "array": list, "object": dict}


def _checked(spec, args):
    """Arguments that fit the schema, or a ToolError that says what is wrong."""
    properties = spec["schema"]["properties"]
    if not isinstance(args, dict):
        raise ToolError("Arguments must be an object")
    unknown = [k for k in args if k not in properties]
    if unknown:
        raise ToolError("Unknown arguments: {}. Known: {}".format(", ".join(map(str, unknown)), ", ".join(properties)))
    out = {}
    for key, rule in properties.items():
        value = args.get(key)
        if value is None:
            if key in spec["schema"]["required"]:
                raise ToolError("Missing argument: " + key)
            continue
        kind = _TYPES[rule["type"]]
        if not isinstance(value, kind) or (isinstance(value, bool) and rule["type"] != "boolean"):
            raise ToolError("{} must be of type {}".format(key, rule["type"]))
        if "enum" in rule and value not in rule["enum"]:
            raise ToolError("{} must be one of: {}".format(key, ", ".join(rule["enum"])))
        if "minimum" in rule and not rule["minimum"] <= value <= rule["maximum"]:  # NaN fails too
            raise ToolError("{} must be from {:g} to {:g}".format(key, rule["minimum"], rule["maximum"]))
        if rule["type"] == "array":
            fields = rule["items"].get("properties")
            for item in value:
                if fields and not (isinstance(item, dict) and all(
                        isinstance(item.get(f), _TYPES[r["type"]]) for f, r in fields.items()
                        if f in rule["items"].get("required", ()) or f in item)):
                    raise ToolError("Every item of {} needs: {}".format(key, ", ".join(fields)))
                if not fields and not isinstance(item, _TYPES[rule["items"]["type"]]):
                    raise ToolError("Every item of {} must be of type {}".format(key, rule["items"]["type"]))
                if item not in rule["items"].get("enum", (item,)):
                    raise ToolError("Every item of {} must be one of: {}".format(key, ", ".join(rule["items"]["enum"])))
        out[key] = value
    return out


def specs():
    return [{k: t[k] for k in ("name", "description", "schema")} for t in REGISTRY]


def find_spec(name):
    return next((t for t in REGISTRY if t["name"] == name), None)


def _is_general(folder):
    home = os.path.normcase(os.path.expanduser("~"))
    folder = os.path.normcase(folder).rstrip("\\/")
    return folder in (home, os.path.dirname(folder)) or len(folder) < 4 or (
        os.path.dirname(folder) == home and os.path.basename(folder) in ("documents", "downloads", "desktop"))


def quiet_select(nodes):
    """Selects without an entry in the undo list, so a tool that changes nothing leaves nothing there to undo."""
    was = cmds.undoInfo(q=True, state=True)
    cmds.undoInfo(stateWithoutFlush=False)
    try:
        cmds.select(nodes, replace=True) if nodes else cmds.select(clear=True)
    finally:
        cmds.undoInfo(stateWithoutFlush=was)


_NUMBER = itertools.count(1)  # makes the entries in the undo list different, so that only the right one is taken back


class Toolbox(object):
    """The state of one run. `options` comes from the window: file, folders, import, build, face, organize."""

    def __init__(self, options, progress=None, plan=None, finish=None):
        self.options = options
        self.progress = progress or (lambda *_a: None)
        self.on_plan, self.on_finish = plan, finish
        self.uuid = options.get("character") or ""  # id of the top joint
        self.imported, self.before, self.detection, self.asked_names = [], None, None, False
        self.chunks, self.refusals, self.checked = [], 0, None
        self.now_selected, self.asked_parts = None, ()  # what a tool selected for the user; hair, skirt … it was called for
        self.small = False  # something was built or changed that needs no body rig
        self.absent = options.get("absent")  # textures the model asks for that have no node, see absent_textures()

    # -- plumbing ---------------------------------------------------------------------------------
    def run(self, name, args):
        """(text for the AI, failed). Main thread only."""
        spec = find_spec(name)
        if spec is None:
            return "There is no tool named {}".format(name), True
        try:
            result = self._call(spec, _checked(spec, args))
        except Exception as exc:  # a tool that fails is something to react to, not the end of the run
            text = str(exc).strip() or type(exc).__name__
            return text[:1500], True
        return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False), False

    def _call(self, spec, args):
        if spec["name"] == "undo_last":
            return spec["fn"](self)
        if not spec["changes"] or spec["name"] == "run_feature" and _feature(args["name"])["reads"]:
            with check.unseen():
                return spec["fn"](self, **args)
        self.checked = self.now_selected = None
        chunk, picked = "BONE2CTRL AI {}: {}".format(next(_NUMBER), spec["name"]), cmds.ls(selection=True, long=True) or []
        cmds.undoInfo(openChunk=True, chunkName=chunk)
        try:
            return spec["fn"](self, **args)
        finally:
            back = cmds.ls(self.now_selected or picked, long=True) or []
            quiet_select(back)
            cmds.undoInfo(closeChunk=True)
            if cmds.undoInfo(q=True, undoName=True) == chunk:
                self.chunks.append(chunk)

    def joints(self):
        """Bones of the character this run works on."""
        with character.unlimited():
            people = character.find()
        if self.uuid:
            top = (cmds.ls(self.uuid, long=True) or [""])[0]
            for p in people:
                if top in p:
                    return p
            raise ToolError("The character of this run is no longer in the scene")
        if people and people[0] and len(people) == 1:
            self.uuid = cmds.ls(character.top_of(people[0]), uuid=True)[0]
            return people[0]
        raise ToolError("There is no character in the scene yet. Use import_model first.")

    def scope(self):
        """Tools below look at this character only, whatever else is selected or in the scene."""
        joints = self.joints()
        character.pick(joints)
        quiet_select(character.top_of(joints))
        return character.scope(joints)

    def folders(self):
        """Folders the user pointed at. Nothing outside of them is listed or opened."""
        out = []
        for path in "|".join(self.options.get("paths") or []).split("|"):
            if not path.strip():
                continue
            path = os.path.abspath(path)
            folder = path if os.path.isdir(path) else os.path.dirname(path)
            if os.path.isdir(folder) and folder not in out:
                out.append(folder)
        return out

    def allowed_files(self, path):
        """Several .uemodel parts of one character come as a|b|c."""
        parts = [self.allowed(p) for p in path.split("|") if p.strip()]
        for p in parts:
            if not os.path.isfile(p):
                raise ToolError("There is no such file: " + p)
            if not p.lower().endswith(MODELS):
                raise ToolError("Not a model file: " + p)
        if not parts:
            raise ToolError("Give the path of a model file")
        return "|".join(parts)

    def allowed(self, path):
        real = os.path.normcase(os.path.realpath(path))
        for folder in self.folders():
            root = os.path.normcase(os.path.realpath(folder)).rstrip("\\/")
            if real == root or real.startswith(root + os.sep):
                return os.path.abspath(path)
        raise ToolError("{} is outside the folders the user chose: {}".format(path, "; ".join(self.folders()) or "none"))

    def files(self, endings, words="", limit=80):
        found, seen = [], 0
        for folder in self.folders():
            for where, dirs, names in os.walk(folder):
                # Not into every subfolder of Documents or Downloads: those are not about this character.
                dirs[:] = [] if _is_general(folder) else sorted(d for d in dirs if not d.startswith("."))
                for name in sorted(names):
                    seen += 1
                    if name.lower().endswith(endings) and all(w in os.path.join(where, name).lower()
                                                              for w in words.lower().split()):
                        path = os.path.join(where, name)
                        if path not in found:
                            found.append(path)
                    if seen > 20000 or len(found) >= limit:
                        return found, True
        return found, False


# -- plan and overview -------------------------------------------------------------------------------
@tool("update_plan", "", "Show the user your plan as a checklist and keep it current. Send the whole list every time. "
      "Call it first, and again when the steps change. Steps are marked as started and done by themselves when you use "
      "the tools of their stage.",
      steps=({"type": "array", "items": {"type": "object", "required": ["title", "stage"], "properties": {
          "title": {"type": "string"},
          "stage": {"type": "string", "enum": ["import", "textures", "names", "rig", "face", "organize", "check", "other"]},
          "status": {"type": "string", "enum": ["pending", "in_progress", "completed"]}}}},
             "Short titles in the user's language, the stage each step belongs to, and its status (default pending)",
             True))
def _update_plan(box, steps):
    rows = [{"title": str(s["title"])[:120], "stage": s["stage"],
             "status": s.get("status") if s.get("status") in ("in_progress", "completed") else "pending"}
            for s in steps[:15]]
    if not rows:
        raise ToolError("The plan needs at least one step")
    if box.on_plan:
        box.on_plan(rows)
    return "Shown to the user."


@tool("scene_status", "", "What is in the scene now: characters, bones, meshes, morphs, rigs, layers.")
def _scene_status(box):
    with character.unlimited():
        people = [p for p in character.find() if p]
    out = {"characters": [{"name": n, "bones": len(p), "has_rig": bool(character.rigs_of(p))}
                          for n, p in zip(character.labels(people), people)],
           "imported_in_this_run": box.imported}
    try:
        with box.scope():
            joints = character.scan_joints()
            shapes = facial_rig.scene_blendshapes()
            out["working_on"] = {
                "name": character.label(joints), "bones": len(joints), "meshes": len(check.meshes(joints)),
                "morphs": sum(len(facial_rig.get_blendshape_targets(b)) for b in shapes),
                "animated_bones": len(character.animated(joints)),
                "has_rig": bool(character.rigs_of(joints)), "display_layers": len(layers._ours()),
                "parts": {k: {"bones": v["bones"], "without_control": v["without_control"]}
                          for k, v in part_fk.report().items()}}
            own = set(joints) | set(organizer.list_all_controllers())
            picked = [short_name(n) for n in cmds.ls(box.options.get("picked") or [], long=True) or [] if n in own]
            if picked:
                out["selected_by_the_user"] = {"count": len(picked), "names": picked[:20]}
    except ToolError as exc:
        out["working_on"] = str(exc)
    return out


# -- import ------------------------------------------------------------------------------------------
@tool("find_models", "import", "List character model files in the folder the user chose.",
      words=("string", "Only paths that contain these words", False))
def _find_models(box, words=""):
    found, more = box.files(MODELS, words)
    return {"files": found, "more_not_listed": more}


@tool("inspect_model", "import", "Read a model file without importing it: format, bones, morphs and texture files found "
      "or missing.", path=("string", "Full path of the model file", True))
def _inspect_model(box, path):
    from ..mmd_studio import service
    path = box.allowed_files(path)
    info, rows = service.inspect_any(path, box.options["import"]["roots"], box.options["import"]["encoding"])
    bad = [{"file": r.original, "status": r.status, "reason": r.reason} for r in rows
           if r.status not in ("exact", "recovered", "embedded")]
    return {"info": {k: v for k, v in info.items() if isinstance(v, (str, int, float, bool))},
            "textures": len(rows), "texture_problems": bad[:40]}


@tool("import_model", "import", "Import the character into the current scene. Uses the settings of the Import page.",
      changes=True, path=("string", "Full path of the model file. A .uemodel character made of several files (body, "
                          "face, hair): all their paths joined with |", True),
      scale=("number", "Only when the user asked for a scale", False))
def _import_model(box, path, scale=None):
    from ..mmd_studio import formats, service
    path = box.allowed_files(path)
    if any(os.path.normcase(p) == os.path.normcase(path) for p in box.imported):
        raise ToolError("This file was already imported in this run. Continue with the next step.")
    use = dict(box.options["import"])
    use.pop("encoding"), use.pop("roots")
    vrm_scale = use.pop("vrm_scale")
    if scale is None:
        scale = vrm_scale if formats.is_vrm(path) else use["scale"]
    use["scale"] = float(scale)
    old = set(cmds.ls(cmds.ls(type="joint"), uuid=True) or [])
    ask = cmds.file(q=True, prompt=True)
    cmds.file(prompt=False)  # a question window would stop the run
    try:
        result = service.import_any(path, roots=box.options["import"]["roots"], progress=box.progress,
                                    legacy_encoding=box.options["import"]["encoding"], **use)
    finally:
        cmds.file(prompt=ask)
    box.imported.append(path)
    new = [j for j in cmds.ls(type="joint", long=True) or [] if cmds.ls(j, uuid=True)[0] not in old]
    if not new:
        return {"imported": _short(path), "bones": 0,
                "warning": "The file has no bones, so it cannot be rigged. Tell the user."}
    with character.unlimited():
        people = character.find()
    mine = max(people, key=lambda p: len(set(p) & set(new)))
    box.uuid, box.before, box.detection = cmds.ls(character.top_of(mine), uuid=True)[0], None, None
    character.pick(mine)
    warnings = result.get("warnings", []) if isinstance(result, dict) else []
    box.absent = (box.absent or []) + _absent_names(warnings)
    return {"imported": _short(path), "bones": len(mine), "meshes": len(check.meshes(mine)),
            "warnings": [str(w)[:200] for w in warnings][:15],
            **{k: result[k] for k in ("hidden", "bare") if isinstance(result, dict) and result.get(k)},
            **_shadow_notes(result if isinstance(result, dict) else {})}


def _shadow_notes(result):
    """What the model must tell the user about files that are only the shape of a shadow."""
    out = {}
    if result.get("shadow"):
        out["shadow_shapes_hidden"] = {"files": result["shadow"], "note": "Never drawn by the game. Leave them hidden."}
    if result.get("lost"):
        out["part_not_in_the_files"] = {
            "shadow_of_it": result["lost"],
            "note": "The part that throws this shadow, probably a hat, is in none of the chosen files. It cannot be repaired "
                    "in the scene and is no texture problem. Tell the user: export that part from the game too and "
                    "import it together with the other files."}
    if result.get("alone"):
        out["only_a_shadow"] = {"files": result["alone"], "note": "Not a part of the character. Ask the user for the body file."}
    return out


# -- textures ----------------------------------------------------------------------------------------
def texture_rows(box):
    """(number of texture nodes, [{node, file, status, reason, candidates}] of the ones with a problem)."""
    from ..mmd_studio import maya_textures
    from ..mmd_studio.textures import Resolver
    bad, owned, resolvers = [], set(), {}
    for row in maya_textures.audit(repair=False, roots=box.options["import"]["roots"]):
        owned.add(row["node"])
        if os.path.isfile(row["path"] or "") and not set(row["issues"]) - {"non_ascii_backend_path"}:
            continue
        model = json.loads(cmds.getAttr(row["node"] + ".mmdModernModel"))
        found = resolvers.setdefault(model, Resolver(model, box.options["import"]["roots"])).resolve(row["original"])
        bad.append({"node": row["node"], "file": row["original"], "status": found.status,
                    "reason": "; ".join(row["issues"]) or row["reason"], "candidates": found.candidates[:6]})
    nodes = cmds.ls(type="file") or []
    for node in nodes:
        path = cmds.getAttr(node + ".fileTextureName") or ""
        if node not in owned and path and not os.path.isfile(path) and "<" not in path \
                and not cmds.getAttr(node + ".uvTilingMode"):
            bad.append({"node": node, "file": path, "status": "missing", "reason": "file not found", "candidates": []})
    return len(nodes), bad


def _absent_names(warnings):
    return [str(w).split(": ", 1)[1] for w in warnings if str(w).startswith("Missing texture: ")]


def absent_textures(box):
    """Names of textures a .uemodel asks for whose file was not there at import. The scene has no node for them."""
    if box.absent is None:
        from ..mmd_studio import maya_textures, ue_materials
        found = set()
        for path in {json.loads(cmds.getAttr(n + ".mmdModernModel") or '""') for n in maya_textures.owned_nodes()}:
            if path.lower().endswith(".uemodel"):
                try:
                    found.update(_absent_names(ue_materials.prepare(path, box.options["import"]["roots"])[1]))
                except (OSError, ValueError, RuntimeError):
                    pass  # the model is not there any more, so nobody can tell
        box.absent = sorted(found)
    return box.absent


@tool("check_textures", "textures", "Check every texture of the scene: file found, readable, connected to its material.")
def _check_textures(box):
    total, bad = texture_rows(box)
    out, absent = {"texture_nodes": total, "problems": bad[:60]}, absent_textures(box)
    if absent:
        out["not_found_at_import"] = absent[:60]
        out["note"] = ("The files of not_found_at_import were not in the folders of the model. The scene has no node for "
                       "them, so there is nothing to repair: name them in the summary and go on.")
    return dict(out, problem_count=len(bad) + len(absent))


@tool("find_images", "textures", "List image files in the folders the user chose, to match a missing texture by name.",
      words=("string", "Only paths that contain these words", False))
def _find_images(box, words=""):
    found, more = box.files(IMAGES, words)
    return {"files": found, "more_not_listed": more}


@tool("fix_textures", "textures", "Repair textures: search for the files again, reconnect empty material slots, and use "
      "the files you choose for the ones that stay missing. Choose a file only when its name clearly fits.",
      changes=True, choices=(_list_of(node="string", file="string"),
                             "For missing or ambiguous textures: the node and the image file to use", False))
def _fix_textures(box, choices=()):
    from ..mmd_studio import maya_textures, texture_recovery
    owned = set(maya_textures.owned_nodes())
    for c in choices:
        path = box.allowed(c["file"])
        if not os.path.isfile(path) or not path.lower().endswith(IMAGES):
            raise ToolError("Not an image file: " + c["file"])
        if not cmds.objExists(c["node"]) or cmds.nodeType(c["node"]) != "file":
            raise ToolError("Not a texture node: " + c["node"])
    for c in choices:
        path = os.path.abspath(c["file"])
        if c["node"] in owned:
            maya_textures.metadata(c["node"], "mmdModernOverride", json.dumps(path, ensure_ascii=True))
        else:
            cmds.setAttr(c["node"] + ".fileTextureName", path.replace("\\", "/"), type="string")
    before = len(texture_rows(box)[1])
    use = box.options["import"]
    maya_textures.audit(repair=True, roots=use["roots"], cache_dir=use["cache_dir"], ascii_cache=use["ascii_cache"])
    texture_recovery.recover(roots=use["roots"], seconds=30.0,
                             progress=lambda text, share: box.progress(share * 100, "Textures") or True)
    texture_recovery.tell()
    total, bad = texture_rows(box)
    return {"fixed": max(0, before - len(bad)), "chosen": len(choices), "still_wrong": bad[:40]}


# -- bone names --------------------------------------------------------------------------------------
def _bones(box):
    records = bone_renamer.extract_scene_bones(progress=box.progress)
    return records, bone_renamer.generate_standard_mapping(records)


_SIDE = {"\u5de6": "_L", "\u53f3": "_R"}  # left, right


def _split(original):
    """(word, numbers, side) of a bone name: 'left skirt 3' is the word 'skirt', '_03' and '_L'."""
    text = bone_renamer._normalize_jp_digits(original or "")
    sides = {c for c in text if c in _SIDE}
    side = _SIDE[sides.pop()] if len(sides) == 1 else ""
    numbers = "".join("_{:02d}".format(int(n)) for n in re.findall(r"[0-9]+", text))
    return re.sub(r"[0-9_.+\s\-]" + ("|[\u5de6\u53f3]" if side else ""), "", text), numbers, side


def _foreign(records, mapping):
    """{word: [record]} of the bones that still have a Japanese or Chinese name nobody translated."""
    out = {}
    for r in records:
        if r["maya_name"] not in mapping and r["orig_maya_name"] == r["short_name"] and any(
                ord(c) > 127 for c in r["namae"] or ""):
            word = _split(r["namae"])[0]
            if word:
                out.setdefault(word, []).append(r)
    return out


@tool("list_bones", "names", "What the bone names look like. 'words' lists the Japanese or Chinese words that "
      "BONE2CTRL's dictionary does not know, each one once: translate those. 'all' lists every bone, to find a body part "
      "that was not detected.",
      show=({"type": "string", "enum": ["words", "all"]}, "Default: words", False),
      start=("integer", "Skip this many rows (for the next page)", False))
def _list_bones(box, show="words", start=0):
    with box.scope():
        records, mapping = _bones(box)
    foreign = _foreign(records, mapping)
    out = {"bones": len(records), "dictionary_renames": len(mapping),
           "words_to_translate": len(foreign), "names_that_can_stay": len(records) - len(mapping) - sum(
               len(v) for v in foreign.values())}
    if show == "words":
        out["columns"] = "word | bones | with mesh | example | parent | x,y,z"
        rows = ["{} | {} | {} | {} | {} | {}".format(
            w, len(rs), sum(1 for r in rs if r["skinned"]), rs[0]["namae"], rs[0]["parent"] or "-", _place(rs[0]))
            for w, rs in foreign.items()]
    else:
        out["columns"] = "name | original | parent | carries mesh | x,y,z | dictionary name"
        rows = [" | ".join((r["maya_name"], r["namae"] or "-", r["parent"] or "-", "yes" if r["skinned"] else "no",
                            _place(r), mapping.get(r["maya_name"], "-"))) for r in records]
    start = max(0, start)
    out["rows"] = rows[start:start + 200]
    if start + 200 < len(rows):
        out["next_start"] = start + 200
    return out


def _place(record):
    return ",".join("{:.0f}".format(v) for v in record["pos"])


@tool("translate_bones", "names", "Rename the bones to standard English names. BONE2CTRL's dictionary names are applied "
      "by themselves. Give an English word for every word of list_bones; numbers and left/right are added for you, so "
      "'skirt' becomes Skirt_01_L, Skirt_02_L and so on. With `names` you name single bones, which is needed for body "
      "parts the dictionary missed. Body parts must be called: Hips, Spine, Spine1, Chest, Neck, Head, Shoulder_L, "
      "UpperArm_L, LowerArm_L, Hand_L, Thigh_L, Calf_L, Foot_L, Toe_L, Thumb_01_L, Index_01_L, Middle_01_L, Ring_01_L, "
      "Pinky_01_L, Eye_L (and _R). L is the character's own left. The original names are kept and can be restored.",
      changes=True, words=(_list_of(word="string", english="string"),
                           "Every word from list_bones with a short English name in PascalCase, such as SideHair", False),
      names=(_list_of(bone="string", name="string"), "Single bones and their new full name", False))
def _translate_bones(box, words=(), names=()):
    with box.scope():
        joints = character.scan_joints()
        if character.rigs_of(joints):
            raise ToolError("This character already has a rig. Rename before building, or use remove_rig first.")
        records, mapping = _bones(box)
        known = {r["maya_name"] for r in records}
        bad = [n["bone"] for n in names if n["bone"] not in known]
        if bad:
            raise ToolError("No such bones: {}. Use the names from list_bones.".format(", ".join(bad[:10])))
        bad = [n for n in [x["name"] for x in names] + [x["english"] for x in words] if not NAME.match(n)]
        if bad:
            raise ToolError("Names may only use A-Z, a-z, 0-9 and _: {}".format(", ".join(bad[:10])))
        mapping.update({n["bone"]: n["name"] for n in names})
        twice = {n["name"] for n in names if sum(1 for v in mapping.values() if v == n["name"]) > 1}
        if twice:
            raise ToolError("These names would be used twice: " + ", ".join(sorted(twice)[:10]))
        foreign, unknown = _foreign(records, mapping), []
        used = set(mapping.values()) | {r["maya_name"] for r in records if r["maya_name"] not in mapping}
        for w in words:
            rows = foreign.pop(_split(w["word"])[0], None)
            if rows is None:
                unknown.append(w["word"])
            for r in rows or ():
                _word, numbers, side = _split(r["namae"])
                base, name, n = w["english"].strip("_") + numbers, "", 1
                while not name or name in used:
                    name = base + ("" if n == 1 else "_" + chr(96 + n) if n < 27 else "_{}".format(n)) + side
                    n += 1
                mapping[r["maya_name"]] = name
                used.add(name)
        mapping = {k: v for k, v in mapping.items() if k != v}
        if not mapping:
            return {"renamed": 0, "note": "Nothing to rename.", "words_not_found": unknown[:20]}
        box.progress(60, "")
        done = bone_renamer.apply_bone_mapping(mapping, update_expressions=True, rename_matching_controls=True)
    box.detection = None
    return {"renamed": done["renamed_joints"], "still_to_translate": list(foreign)[:100], "words_not_found": unknown[:20],
            "locked_or_referenced": [str(b)[:80] for b in done.get("blocked") or []][:20]}


@tool("clean_duplicate_bones", "names", "MMD models: remove leg and arm helper bones that carry no mesh and the old "
      "expressions that would fight with the new rig. Mesh weights stay as they are. Before the rig is built.",
      changes=True)
def _clean_duplicate_bones(box):
    with box.scope():
        if character.rigs_of(character.scan_joints()):
            raise ToolError("Do this before building the rig (remove_rig first).")
        plan = bone_renamer.generate_auto_dbone_cleanup_plan(bone_renamer.extract_scene_bones(progress=box.progress))
        count = sum(len(plan[k]) for k in ("transfer_weights", "reparent", "delete_bones", "delete_expressions"))
        if not count:
            return {"removed_bones": 0, "note": "Nothing to clean up."}
        done = bone_renamer.apply_dbone_cleanup_plan(plan)
    box.detection, box.before = None, None
    return {"deleted_bones": done["deleted_bones"], "bones_whose_weights_moved": done["transferred_skins"],
            "deleted_maya_formulas": done["deleted_expressions"],
            "note": "Formulas are Maya expression nodes that drove helper bones. No facial expression was touched."}


# -- rig ---------------------------------------------------------------------------------------------
def _detect(box):
    box.detection = quick_rig.detect_quick_rig(progress=box.progress)
    return box.detection


@tool("detect_rig", "rig", "Find spine, neck, head, arms, legs and fingers of the character. Changes nothing.")
def _detect_rig(box):
    with box.scope():
        det = _detect(box)
        rigs = character.rigs_of(character.scan_joints())
    return {"found": det["report"], "not_found": det["warnings"], "ready_to_build": bool(det["ok"]) and not rigs,
            "already_has_rig": bool(rigs), "animated_bones": det["animated"]}


BUILD = {  # argument: (build_quick_rig option, what it does)
    "fingers": ("build_fingers", "Finger controls"),
    "skirt": ("build_skirt", "Skirt follows the legs"),
    "foot_roll": ("include_foot_roll", "Heel, ball and toe roll on the feet"),
    "squash_stretch": ("squash_stretch", "Limbs can stretch and squash"),
    "arms_ik": ("default_ik_arms", "Arms start in IK"),
    "legs_ik": ("default_ik_legs", "Legs start in IK"),
    "spine_ik": ("default_ik_spine", "Spine starts in IK"),
    "hands_follow_hips": ("hands_follow_hips", "IK hands follow the hips"),
    "feet_follow_hips": ("feet_follow_hips", "IK feet follow the hips"),
    "arms_keep_direction": ("arms_keep_world", "FK arms keep their direction when the body turns"),
    "auto_shoulder": ("auto_shoulder", "Shoulders follow raised arms"),
}


@tool("build_rig", "rig", "Build the whole control rig. Leave options out to use the user's settings from the Quick Menu "
      "page; set one only when the user asked for it or a check showed it is needed.", changes=True,
      control_size=("number", "1.0 is normal", False),
      **{k: ("boolean", text, False) for k, (_opt, text) in BUILD.items()})
def _build_rig(box, control_size=None, **choice):
    with box.scope():
        joints = character.scan_joints()
        if character.rigs_of(joints):
            raise ToolError("This character already has a rig. Use check_rig, or remove_rig before building again.")
        det = box.detection if box.detection and cmds.objExists(box.detection.get("top_root") or "") else _detect(box)
        if not det["ok"]:
            raise ToolError("No body parts were recognised. Use list_bones and translate_bones first.")
        if not box.asked_names:  # only once: the user may want to keep the names
            records, mapping = _bones(box)
            foreign = _foreign(records, mapping)
            if foreign or mapping:
                box.asked_names = True
                raise ToolError("{} words in the bone names are not translated yet ({}), and {} names from the dictionary "
                                "are not applied. Bones cannot be renamed once the rig is there, so call list_bones and "
                                "translate_bones first. If the names should stay as they are, call build_rig again.".format(
                                    len(foreign), ", ".join(list(foreign)[:12]) or "-", len(mapping)))
        use = dict(box.options["build"])
        use.update({BUILD[k][0]: v for k, v in choice.items()})
        if control_size is not None:
            use["ctrl_size"] = min(5.0, max(0.1, float(control_size)))
        foot_guide.check_all(det)
        box.before = check.snapshot(joints)
        result = quick_rig.build_quick_rig(detection=det, progress=box.progress, **use)
    return {"built": result["built_parts"], "warnings": [str(w)[:300] for w in result["warnings"]]}


@tool("remove_rig", "rig", "Remove the rig of this character and put the bones back to their rest pose, to build it "
      "again. The bones, meshes and bone names stay.", changes=True)
def _remove_rig(box):
    with box.scope():
        rigs = character.rigs_of(character.scan_joints())
        if not rigs:
            raise ToolError("This character has no rig.")
        if not box.options.get("may_replace_rig") and not any(c.endswith(": build_rig") for c in box.chunks):
            raise ToolError("The rig was in the scene before this run and the user did not ask to replace it. "
                            "Repair it, or ask the user in your summary.")
        done = quick_rig.remove_quick_rig(rigs[0])
    box.detection = None
    return {"removed": True, "bones_restored": done}


# -- hair, clothes and the rest that hangs on a character -----------------------------------------------
_PARTS = {"type": "array", "items": {"type": "string", "enum": list(part_fk.CHOICES)}}
_KINDS = ("hair (with bangs), skirt, cloth (all clothes: coat, sleeve, cape, ribbon, belt and the skirt), ear and tail of an "
          "animal, wing, accessory, flesh (breast and other soft parts)")


@tool("diagnose_parts", "", "Which bones are hair, clothes, skirt, ears, tail, wings, accessories or flesh. Found by itself from "
      "the original names, the skeleton and the mesh, so it works with Japanese, Chinese, Korean, English and meaningless names. "
      "Says how many have a control already. Changes nothing.")
def _diagnose_parts(box):
    with box.scope():
        found = part_fk.report()
    return {"parts": found, "note": "Use add_part_fk to give them controls." if found else
            "This character has no bones of this kind: hair and clothes move with the body mesh. Tell the user."}


@tool("add_part_fk", "rig", "FK controls on secondary bones: hair, clothes, skirt, tail and so on. Finds the bones itself, with or "
      "without a body rig, before or after it. Bones that have a control keep it. This is the tool when the user "
      "wants controls on hair or clothes; build_rig does not make them.", changes=True,
      parts=(_PARTS, "Which ones: " + _KINDS, True),
      side=({"type": "string", "enum": ["L", "R"]}, "Only the character's left or right", False),
      name_words=({"type": "array", "items": {"type": "string"}}, "Only strands with one of these words in a bone name, such "
                  "as a word you saw in diagnose_parts or list_bones", False),
      include_unsure=("boolean", "Also bones judged only by their place (default true)", False),
      shape=({"type": "string", "enum": list(SHAPES)}, "Default Cube, the shape that sinks into the mesh least", False),
      facing=({"type": "string", "enum": ["X", "Y", "Z"]}, "Bone axis the shape faces (default X)", False),
      size=({"type": "number", "minimum": .01, "maximum": 100}, "1.0 is normal", False),
      line_width=({"type": "number", "minimum": .5, "maximum": 10}, "Default 2", False),
      color=("string", "#rrggbb or red, blue … for all; without it by side", False),
      follow_parent=("boolean", "Default true", False),
      scale_constraint=("boolean", "The control scales the bone too (default false)", False))
def _add_part_fk(box, parts, side="", name_words=(), include_unsure=True, **look):
    from . import features
    look = features.look_args(**dict({"shape": part_fk.SHAPE}, **look))
    if not parts:
        raise ToolError("Name at least one part.")
    with box.scope():
        done = part_fk.add(parts, side, name_words, include_unsure, **look)
        if not done["bones_found"]:
            raise ToolError("This character has no such bones. Found: {}".format(", ".join(part_fk.report()) or "nothing"))
    box.small = True
    return done


# -- everything else the window can do -----------------------------------------------------------------
def _feature(name):
    from . import features
    if name not in features.BY_NAME:
        raise ToolError("There is no feature named {}. Use list_features.".format(str(name)[:80]))
    return features.BY_NAME[name]


@tool("list_features", "", "Everything else BONE2CTRL can do, page by page: control color, shape and library, IK/FK switch, foot "
      "roll, hand and face poses, stretch, mirror, locks, gaze, light, overlap, motion capture, picker … Without arguments: "
      "all names. With a page or words: also their arguments.",
      page=("string", "A page from the overview, such as FK Controls", False), words=("string", "Search instead", False))
def _list_features(box, page="", words=""):
    from . import features
    return features.listing(page, words)


@tool("run_feature", "other", "Use one feature of list_features. Look up its arguments there first.", changes=True,
      name=("string", "Such as limb.switch", True), arguments=("object", "Its arguments", False))
def _run_feature(box, name, arguments=None):
    from . import features
    row = _feature(name)
    done = features.run(box, name, _checked(row, arguments or {}))
    if not row["reads"]:
        box.small, box.detection = True, None
    return done


# -- face --------------------------------------------------------------------------------------------
def _face_target():
    shapes = facial_rig.scene_blendshapes()
    if not shapes:
        raise ToolError("This character has no morphs (blendshapes). Skip the face.")
    largest = max(shapes, key=lambda b: len(facial_rig.get_blendshape_targets(b)))
    return facial_rig.ALL_BS + largest


@tool("list_morphs", "face", "List the face morphs with their original names and the roles a face board understands.")
def _list_morphs(box):
    with box.scope():
        target = _face_target()
        face_scene.forget()
        rows = facial_ai.facts(target)
    limit = box.options["face"].get("max_sliders")
    return {"count": len(rows), "columns": "name | original | measured place | measured movement | role now | label now",
            "morphs": ["{name} | {original} | {place} | {moves} | {role} | {label}".format(
                **dict(m, original=m["original"] or "-")) for m in rows],
            "roles": ["{} ({}{}): {}".format(name, region or "none", ", " + side if side in ("L", "R") else "", text)
                      for name, region, side, _label, text in facial_ai.ROLES],
            "rules": "Place, side and movement are measured on this character, so they are right. The board already puts "
                     "every morph beside the part it moves. Your part is the meaning: give a layout entry only for a "
                     "morph whose role or label now is wrong or unclear, and choose a role of the measured part and "
                     "side. Use each role once; similar morphs keep an ...Extra role with a short ASCII label. L and R "
                     "are the character's own sides. 'skip' is for toggles and morphs an animator cannot use." + (
                         " At most {} morphs that are not skipped.".format(limit) if limit else "")}


@tool("build_face", "face", "Build the face board (controls for the morphs) and the eye aim control. Every morph goes "
      "beside the part of the face it moves; `layout` corrects the meaning and the label of single morphs.", changes=True,
      layout=({"type": "array", "items": {"type": "object", "required": ["name", "role"], "properties": {
          "name": {"type": "string"}, "role": {"type": "string"}, "label": {"type": "string"}}}},
              "Only the morphs of list_morphs to correct; label only for ...Extra and Other roles", False),
      eye_aim=("boolean", "Also build an eye aim control when there are eye bones (default true)", False))
def _build_face(box, layout=None, eye_aim=True):
    out = {}
    with box.scope():
        target = _face_target()
        if layout:
            plan, report = facial_ai.parse_plan(json.dumps({"morphs": layout}, ensure_ascii=False), target)
            facial_ai.save_plan(target, plan)
            out["layout"] = {"morphs": report["total"], "placed_as_you_said": report["planned"] - report["skipped"],
                             "skipped_as_you_said": report["skipped"],
                             "placed_automatically": len(report["missing"])}
            for key in ("unknown_morphs", "unknown_roles", "duplicates"):
                if report.get(key):
                    out["layout"][key + "_names"] = report[key][:60]
        box.progress(30, "Face board")
        done = facial_rig.build_facial_gui_board(target, **box.options["face"])
        out.update(controls=done["slider_count"], morphs=done["attr_count"], morphs_on_the_board=done["shown"],
                   by_part=done["places"])
        if layout:
            now = {m["name"]: m["role"] for m in facial_ai.facts(target)}
            info = facial_ai.ROLE_INFO
            kept = ["{}: {}".format(t, now[t]) for t, v in plan.items()
                    if t in now and v["role"] != "skip" and (
                        info[now[t]][1] != info[v["role"]][1] or
                        info[now[t]][2] != info[v["role"]][2] and (info[v["role"]][2] in ("L", "R") or
                                                                   info[v["role"]][3] is not None))]
            if kept:
                out["layout"]["kept_at_the_measured_part"] = kept[:60]
        if done["left_out"]:
            out["not_on_the_board"] = {facial_rig.LEFT_OUT.get(why, why): names[:60]
                                       for why, names in done["left_out"].items()}
        if eye_aim:
            eyes = facial_rig.inspect_facial_rig()["facial_joints"]["eyes"]
            if eyes:
                try:
                    out["eye_aim"] = short_name(facial_rig.build_eye_aim_rig()["master_ctrl"])
                except RuntimeError as exc:
                    out["eye_aim"] = "not built: {}".format(exc)
    return out


def _short(path):
    names = [os.path.basename(p) for p in path.split("|")]
    return names[0] if len(names) == 1 else names


# -- organize ----------------------------------------------------------------------------------------
@tool("organize", "organize", "Put all controls under one master group, delete empty rig groups, and sort body controls, "
      "FK controls, face, bones and meshes into display layers.", changes=True)
def _organize(box):
    out = {}
    with box.scope():
        try:
            done = organizer.group_all_controllers(**box.options["organize"])
            out["groups"] = {k: v for k, v in done.items() if isinstance(v, int)}
        except RuntimeError as exc:
            out["groups"] = str(exc)
        box.progress(60, "Layers")
        out["layers"] = [str(n) for n in layers.organize()]
    return out


# -- check and repair --------------------------------------------------------------------------------
@tool("check_rig", "check", "The final check. Moves arms, legs and the main control a little, measures what follows, and "
      "puts everything back. Also checks rest pose, cycles, textures, missing parts and layers. Every problem says "
      "which tool fixes it.")
def _check_rig(box):
    with box.scope():
        joints = character.scan_joints()
        if box.detection is None and character.rigs_of(joints):
            box.detection = None  # detection reads a built rig differently, so parts are only compared when known
        box.checked = check.run(joints, box.before, box.detection, texture_rows(box)[1], absent_textures(box), box.progress)
    return dict(box.checked, ok=not any(p["serious"] for p in box.checked["problems"]))


@tool("repair", "check", "Small repairs that need no rebuild. zero_controls: put all controls back to zero. mesh_follow: "
      "stop meshes from moving twice. ik_space: make the IK hands and feet follow the root again. empty_groups: "
      "delete empty rig groups.", changes=True,
      kind=({"type": "string", "enum": ["zero_controls", "mesh_follow", "ik_space", "empty_groups"]}, "What to repair",
            True))
def _repair(box, kind):
    with box.scope():
        joints = character.scan_joints()
        if kind == "zero_controls":
            return {"controls": organizer.zero_controllers(scope="all")}
        if kind == "mesh_follow":
            return {"meshes": [short_name(m) for m in character.fix_meshes(joints)]}
        if kind == "empty_groups":
            return {"deleted": organizer.cleanup_empty_groups()}
        done = {"repaired": [], "errors": []}
        rigs = tuple(r + "|" for r in cmds.ls(character.rigs_of(joints), long=True) or [])
        for sw in limb_rig.list_fkik_switches():
            if rigs and sw["node"].startswith(rigs):
                one = limb_rig.repair_ik_root_follow(sw["node"], space="root", replace_existing=True)
                done["repaired"] += one["repaired"]
                done["errors"] += [str(e) for e in one["errors"]]
        return done


@tool("undo_last", "check", "Undo your last change to the scene. Changes the user made are never undone.")
def _undo_last(box):
    if not box.chunks:
        raise ToolError("There is nothing of this run to undo.")
    if cmds.undoInfo(q=True, undoName=True) != box.chunks[-1]:
        raise ToolError("The last change in Maya is not from this run, so it stays.")
    cmds.undo()
    name = box.chunks.pop().split(": ")[-1]
    box.detection, box.checked = None, None
    if name == "import_model":
        box.imported, box.uuid, box.absent = box.imported[:-1], "", None
    return {"undone": name}


@tool("finish", "check", "End the job. Runs the final check once more and refuses while serious problems are left that "
      "you can still fix.", summary=("string", "For the user, in their language: what was built, what was fixed, what "
                                     "is left for them. Plain words, a few lines.", True))
def _finish(box, summary):
    result = box.checked or {}
    if box.imported or box.uuid:
        _check_rig(box)
        result = box.checked
    if box.small and not any(c.endswith(": build_rig") for c in box.chunks):
        # Only hair, clothes or another part was asked for: a missing body rig is no mistake.
        result = dict(result, problems=[p for p in result.get("problems", []) if p["problem"] != "no_rig"])
    serious = [p for p in result.get("problems", []) if p["serious"]]
    # No rig at all is refused only once: the user may have asked for something smaller.
    if serious and box.refusals < (1 if [p["problem"] for p in serious] == ["no_rig"] else 2):
        box.refusals += 1
        return {"finished": False, "still_wrong": serious,
                "do": "Fix these and call finish again. If one cannot be fixed, say so in the summary and call finish."}
    if box.on_finish:
        box.on_finish(summary, result)
    return {"finished": True, "note": "The user has your summary. Stop here without writing anything more."}
