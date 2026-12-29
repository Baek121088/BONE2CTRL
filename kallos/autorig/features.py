# -*- coding: utf-8 -*-
"""Every button of BONE2CTRL as something an AI can use: what it is called, what it needs and what it runs.

The tools of tools.py are the way to a finished rig. Everything else is here: one row per feature, with typed arguments,
for `list_features` / `run_feature` (all AIs) and for the local planner, which finds a row by the words in `say`.
There is no feature that runs code, saves or opens a scene. A file is only read or written where the user points to it in a
file window that BONE2CTRL opens.
"""

import os
import re

from maya import cmds

from .. import character, limb_rig, orient_fk, organizer, part_fk, part_sense, settings, styler
from ..math_utils import SHAPES, short_name
from .tools import ToolError, quiet_select

ROWS, BY_NAME = [], {}
MISSED = {  # button of the window: why no AI can press it
    "Copy AI prompt / Paste AI answer (bones, clean-up, Advanced Skeleton, face)": "made for people who use an AI chat by hand; "
    "the AI here reads and names bones and morphs itself",
    "Settings": "the choices of the user",
    "Bone names: tables and JSON files": "for editing the names by hand; the AI reads the bones and names them with its tools",
    "Picker: editing its buttons, files, presets and its own AI menu": "made with the mouse in the picker; picker.make fills it",
    "Overlap: collecting targets, live preview and playback": "for trying values by hand; overlap bakes with the values asked for",
    "Human IK tools (Import Model page)": "a window of its own with steps the user checks one by one",
    "File dialogs: choosing models, folders and reports": "the user chooses files",
    "API key, model and provider": "secrets and choices of the user",
}
SIDES = {"type": "string", "enum": ["L", "R"]}
AXIS = {"type": "string", "enum": ["X", "Y", "Z", "-X", "-Y", "-Z"]}
FACING = {"type": "string", "enum": ["X", "Y", "Z"]}
LIMBS = {"type": "string", "enum": ["left_arm", "right_arm", "left_leg", "right_leg", "arms", "legs", "all"]}
MODE = {"type": "string", "enum": ["IK", "FK"]}
SIDE_OF = {"type": "string", "enum": ["left", "right", "both"]}
COLOR = {"type": "string"}
COLORS = {"red": (1.0, .22, .22), "blue": (.22, .42, 1.0), "yellow": (1.0, .88, .18), "green": (.25, .85, .35),
          "orange": (1.0, .55, .1), "purple": (.65, .35, 1.0), "pink": (1.0, .5, .75), "cyan": (.25, .85, 1.0),
          "white": (1.0, 1.0, 1.0), "black": (.03, .03, .03), "gray": (.5, .5, .5), "brown": (.5, .28, .12)}
STRETCH = {"spine": ("spine", "C"), "neck": ("neck", "C"), "left_shoulder": ("shoulder", "L"),
           "right_shoulder": ("shoulder", "R"), "left_arm": ("arm", "L"), "right_arm": ("arm", "R"),
           "left_fingers": ("finger", "L"), "right_fingers": ("finger", "R"), "left_leg": ("leg", "L"), "right_leg": ("leg", "R")}
TARGETS = {  # arguments of every feature that works on chosen nodes
    "nodes": ({"type": "array", "items": {"type": "string"}}, "Names of bones or controls of the character", False),
    "parts": ({"type": "array", "items": {"type": "string", "enum": list(part_fk.CHOICES)}},
              "Everything of these parts instead: hair, skirt, cloth …", False),
    "side": (SIDES, "With parts: only the left or right one", False),
}


def num(low, high):
    return {"type": "number", "minimum": low, "maximum": high}


def feature(_name, _page, _ko, _en, _text, say="", on="", removes=False, reads=False, **fields):
    """`_ko`, `_en`: title. `say`: words of a request that mean this one. `on`: joints | controls | any it works on."""
    fields = dict(TARGETS, **fields) if on else fields
    properties, required = {}, []
    for key, (kind, about, needed) in fields.items():
        properties[key] = dict({"type": kind} if isinstance(kind, str) else kind, description=about)
        if needed:
            required.append(key)
    schema = {"type": "object", "properties": properties, "required": required, "additionalProperties": False}

    def keep(fn):
        row = dict(name=_name, page=_page, ko=_ko, en=_en, text=_text, on=on, removes=removes, reads=reads, schema=schema,
                   fn=fn, say=re.compile(say, re.I) if say else None)
        ROWS.append(row)
        BY_NAME[_name] = row
        return fn
    return keep


# -- what a feature works on ------------------------------------------------------------------------
def rgb(text):
    """"red" or "#ff8800" as three numbers."""
    word = str(text).strip().lower()
    if word in COLORS:
        return COLORS[word]
    m = re.fullmatch(r"#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})", word)
    if not m:
        raise ToolError("Give a color as #rrggbb or one of: " + ", ".join(COLORS))
    return tuple(int(v, 16) / 255.0 for v in m.groups())


def _own_controls():
    return [c for c in organizer.character_controllers() if cmds.objExists(c)]


def _targets(box, on, nodes=None, parts=None, side=""):
    joints = character.scan_joints()
    if nodes:
        found, pool = [], []
        if on != "controls":
            pool += joints
        if on != "joints":
            pool += _own_controls()
        by_name = {}
        for n in pool:
            for key in (n, short_name(n), short_name(n).split(":")[-1]):
                by_name.setdefault(key, []).append(n)
        for n in nodes:
            hit = list(dict.fromkeys(by_name.get(n, ())))
            if len(hit) != 1:
                raise ToolError("{} {} on this character. Use controls.list or list_bones for the names.".format(
                    n, "is there more than once" if hit else "is no " + {"joints": "bone", "controls": "control"}.get(
                        on, "bone or control")))
            found += hit
        return list(dict.fromkeys(found))
    if parts:
        found = part_fk.joints_of(parts, side) if on == "joints" else part_fk.controls_of(parts, side)
        if on == "any" and not found:
            found = part_fk.joints_of(parts, side)
        if not found:
            raise ToolError("Nothing found for: {}. Use diagnose_parts{}.".format(
                ", ".join(parts), "" if on == "joints" else ", then add_part_fk to make the controls"))
        return found
    picked = cmds.ls(box.options.get("picked") or [], long=True) or []
    own = set(joints) | set(_own_controls())
    found = [n for n in picked if n in own and (on == "any" or (cmds.nodeType(n) == "joint") == (on == "joints"))]
    if not found:
        raise ToolError("The user selected no {} of this character. Give nodes or parts, or tell the user what to select.".format(
            {"joints": "bones", "controls": "controls"}.get(on, "bones or controls")))
    return found


def _limbs(which="all"):
    """FK/IK switches of the character."""
    out = []
    for row in limb_rig.list_fkik_switches():
        if row["node"] not in character.only_mine([row["node"]]):
            continue
        bones = (limb_rig._get_meta_attr(row["node"], "rtBindJoints") or "").split(",")
        side = part_sense._side(bones[0]) if bones[0] else ""
        if not side and bones[0]:
            side = "L" if character.side_sign(bones[0]) > 0 else "R"
        name = {"L": "left_", "R": "right_"}.get(side, "") + row["kind"]
        if which in ("all", name, row["kind"] + "s"):
            out.append(row["node"])
    if not out:
        raise ToolError("This character has no IK/FK rig for: {}. Use build_rig or limb.build first.".format(which))
    return out


def _each(nodes, fn):
    """Runs fn on every node. What fails is reported, and only a complete failure is an error."""
    done, failed = [], []
    for n in nodes:
        try:
            if fn(n) is not False:
                done.append(short_name(n))
        except (RuntimeError, ValueError) as exc:
            failed.append("{}: {}".format(short_name(n), str(exc)[:160]))
    if failed and not done:
        raise ToolError("; ".join(failed)[:900])
    return dict({"done": done}, **({"failed": failed} if failed else {}))


def _feet(which="both"):
    out = []
    for row in limb_rig.list_ball_roll_controls():
        n = row["node"]
        if n in character.only_mine([n]):
            x = cmds.xform(n, q=True, worldSpace=True, rotatePivot=True)[0] - character.center_x()
            if which == "both" or (x > 0) == (which == "left"):
                out.append(n)
    if not out:
        raise ToolError("This character has no foot roll control. Use build_rig first.")
    return out


def _hands(which="both"):
    from .. import finger_roll
    out = []
    for n in character.only_mine(finger_roll.list_finger_rolls()):
        x = cmds.xform(n, q=True, worldSpace=True, rotatePivot=True)[0] - character.center_x()
        if which == "both" or (x > 0) == (which == "left"):
            out.append(n)
    if not out:
        raise ToolError("This character has no finger roll control. Use fingers.build first.")
    return out


def _spines():
    from .. import spine_rig
    found = [r["node"] for r in spine_rig.list_spine_rigs()]
    found = [n for n in character.only_mine(found)]
    if not found:
        raise ToolError("This character has no spine rig. Use build_rig or spine.build first.")
    return found


def _mode(options):
    keep = dict(settings.load())
    return {k: bool(keep[k]) for k in options}


def _ask_file(box, title, filters, save=False):
    """The user chooses the file. An AI never gives a path here."""
    if cmds.about(batch=True):
        raise ToolError("Choosing a file needs the Maya window.")
    got = cmds.fileDialog2(caption="BONE2CTRL · " + title, fileFilter=filters, fileMode=0 if save else 1, dialogStyle=2)
    if not got:
        raise ToolError("The user chose no file. Do not ask again.")
    return got[0]


def _sure(text):
    """For the few things Ctrl+Z cannot bring back."""
    if cmds.about(batch=True):
        raise ToolError("This needs the user's yes in the Maya window.")
    if cmds.confirmDialog(title="BONE2CTRL", message=text, icon="warning", button=["OK", "Cancel"], defaultButton="Cancel",
                          cancelButton="Cancel", dismissString="Cancel") != "OK":
        raise ToolError("The user said no. Do not ask again.")


def run(box, name, args):
    """Runs a feature on the character of this run. `args` are checked already."""
    row, args = BY_NAME[name], dict(args)
    box.asked_parts = args.get("parts") or ()
    with box.scope():
        if row["on"]:
            found = _targets(box, row["on"], **{k: args.pop(k) for k in list(args) if k in TARGETS})
            quiet_select(found)
            result = row["fn"](box, found, **args)
        else:
            result = row["fn"](box, **args)
        if name.endswith(".select") or name in ("fk.create_controls", "library.create"):
            box.now_selected = cmds.ls(selection=True, uuid=True) or []
    if isinstance(result, dict):
        return result
    return {"changed": result if isinstance(result, (int, float)) else True}


# -- FK Controls ------------------------------------------------------------------------------------
LOOK = {
    "shape": ({"type": "string", "enum": list(SHAPES)}, "Shape of the controls (default Cube on hair, clothes and other secondary bones, else Circle)", False),
    "facing": (FACING, "Bone axis the shape faces (default X)", False),
    "size": (num(.01, 100), "1.0 is normal", False),
    "line_width": (num(.5, 10), "Default 2", False),
    "color": (COLOR, "One color for all of them, #rrggbb or a word. Without it: by side", False),
    "follow_parent": ("boolean", "Follow the parent joint (default true)", False),
    "scale_constraint": ("boolean", "The control scales the bone too (default false)", False),
}


def look_args(shape="Circle", facing="X", size=1.0, line_width=2.0, color=None, follow_parent=True, scale_constraint=False):
    keep = settings.load()
    out = dict(shape=shape, normal=facing, size=float(size), line_width=float(line_width), follow_parent=follow_parent,
               scale_constraint=scale_constraint, left_tok=keep["left_tokens"], right_tok=keep["right_tokens"])
    if color:
        out.update(dict.fromkeys(("col_left", "col_mid", "col_right"), rgb(color)))
    return out


@feature("fk.create_controls", "FK Controls", "선택한 본에 FK 추가", "Create FK controls",
         "FK controls on chosen bones. For hair, clothes, tail and so on use the tool add_part_fk.", on="joints",
         children=("boolean", "Also on all bones below (default false)", False),
         skip_ik_fk=("boolean", "Skip bones of an IK/FK rig (default true)", False),
         skip_existing=("boolean", "Skip bones that have a control (default true)", False),
         skip_ends=("boolean", "Skip end bones that move nothing (default true)", False), **LOOK)
def _fk_create(box, found, children=False, skip_ik_fk=True, skip_existing=True, skip_ends=True, **look):
    if character.animated(found):
        raise ToolError("These bones are animated, so they stay as they are.")
    look.setdefault("shape", part_fk.usual_shape(found))
    return orient_fk.create_controls(hierarchy=children, skip_fkik=skip_ik_fk, skip_existing=skip_existing,
                                     skip_idle=skip_ends, **look_args(**look))


def _axis(text):
    return text[-1], -1 if text[0] == "-" else 1


@feature("fk.orient_joints", "FK Controls", "조인트 축 정렬", "Orient joints",
         "Turn the axes of bones along the chain. The skinned mesh keeps its shape. Before controls are built.",
         r"(?:조인트|본|뼈)?\s*(?:축|방향|오리엔트)\S{0,2}\s*(?:정렬|맞[추춰]|정리|잡아)|orient (?:the )?joints?|joint orient|축\s*정렬", on="joints",
         aim=(AXIS, "Axis along the bone (default X)", False), up=(AXIS, "Axis turned to world_up (default Y)", False),
         world_up=(AXIS, "Default Y", False), children=("boolean", "Bones below as well (default true)", False),
         skin_safe=("boolean", "Keep the mesh as it is (default true)", False))
def _fk_orient(box, found, aim="X", up="Y", world_up="Y", children=True, skin_safe=True):
    return orient_fk.orient_joints(_axis(aim), _axis(up), _axis(world_up), children, skin_safe)


@feature("fk.orient_to_world", "FK Controls", "조인트 축을 월드로", "Orient joints to world", "Axes of bones like the world axes.",
         r"(?:축|조인트|본).{0,8}월드|orient.{0,12}world", on="joints",
         children=("boolean", "Bones below as well (default true)", False), skin_safe=("boolean", "Default true", False))
def _fk_world(box, found, children=True, skin_safe=True):
    return orient_fk.orient_to_world(children, skin_safe)


@feature("fk.rotate_axes", "FK Controls", "조인트 축 회전", "Rotate joint axes", "Turn the local axes of bones by degrees.",
         r"축.{0,8}회전|rotate.{0,12}ax[ie]s", on="joints", x=(num(-360, 360), "Degrees", False),
         y=(num(-360, 360), "Degrees", False), z=(num(-360, 360), "Degrees", False))
def _fk_tweak(box, found, x=0, y=0, z=0):
    return orient_fk.tweak(x, y, z)


@feature("fk.show_axes", "FK Controls", "조인트 축 보기", "Show or hide joint axes", "Show or hide the axes of bones.",
         r"축.{0,6}(?:보|표시|숨|꺼|끄|켜)|(?:show|hide).{0,12}ax[ie]s", on="joints", show=("boolean", "Default true", False),
         children=("boolean", "Bones below as well (default true)", False))
def _fk_axes(box, found, show=True, children=True):
    return orient_fk.set_axis_display(show, children)


@feature("fk.add_squash_stretch", "FK Controls", "FK 스쿼시 & 스트레치 추가", "Squash & stretch on FK controls",
         "SquashStretch and VolumeKeep on FK controls (head, chest, tail, hair). For arms and legs use limb.stretch.",
         r"(?:fk|선택|머리|꼬리|귀|옷|치마).{0,14}(?:스쿼시|스트레치|늘어나)|squash.{0,20}fk", on="controls",
         axis=({"type": "string", "enum": ["auto", "X", "Y", "Z"]}, "Default auto", False),
         volume=(num(0, 1), "How much volume is kept (default 1)", False))
def _fk_ss(box, found, axis="auto", volume=1.0):
    from .. import squash_stretch
    done = squash_stretch.add_squash_stretch(axis=axis, volume=volume)
    return {"added": len(done["added"]), "skipped": [str(s)[:120] for s in done["skipped"]][:10]}


@feature("fk.remove_squash_stretch", "FK Controls", "FK 스쿼시 & 스트레치 제거", "Remove squash & stretch from FK controls",
         "Take it off FK controls again.", on="controls", removes=True, say=r"(?:fk|머리|꼬리|귀|옷|치마).{0,14}(?:스쿼시|스트레치).{0,10}(?:제거|삭제|지워|없애|빼)")
def _fk_ss_off(box, found):
    from .. import squash_stretch
    return squash_stretch.remove_squash_stretch()


# -- controls: find, set, select --------------------------------------------------------------------
@feature("controls.list", "Controls", "컨트롤러 목록", "List controls", "Controls of the character with the channels that can be set, "
         "their values and limits. Use `words` to filter by name.", r"컨트롤러?\s*(?:목록|리스트)|list controls", reads=True,
         words=("string", "Only names that contain these words", False))
def _list_controls(box, words=""):
    rows = []
    for c in _own_controls():
        if not short_name(c).endswith(("_guide", "_crv")) and all(w in short_name(c).lower() for w in words.lower().split()):
            rows.append(c)
    if words and not rows:
        return {"count": 0, "names": [short_name(c) for c in _own_controls()][:400]}
    out = []
    for c in rows[:60]:
        attrs = {}
        for a in (cmds.listAttr(c, keyable=True, scalar=True, userDefined=True) or [])[:40]:
            try:
                attrs[a] = round(float(cmds.getAttr(c + "." + a)), 3)
            except (RuntimeError, TypeError, ValueError):
                continue
        out.append(dict({"name": short_name(c)}, **({"channels": attrs} if attrs else {})))
    return {"count": len(rows), "controls": out, "every_control_also_has": "translateX … rotateZ unless locked"}


@feature("controls.set_values", "Controls", "컨트롤러 값 설정", "Set control values",
         "Every slider of BONE2CTRL: set channels of controls, such as Stretch, Softness, Pin, FootRoll, Fist, Follow, "
         "Adjust_…, LipNormalize, JawGain, FollowHead, and move or rotate a control. Names come from controls.list.",
         values=({"type": "array", "items": {"type": "object", "required": ["control", "channel", "value"], "properties": {
             "control": {"type": "string"}, "channel": {"type": "string"}, "value": {"type": "number"}}}}, "What to set", True),
         key=("boolean", "Also set a key at the current time (default false)", False))
def _set_values(box, values, key=False):
    plugs = []
    for v in values[:300]:
        node = _targets(box, "controls", nodes=[v["control"]])[0]
        if not re.fullmatch(r"[A-Za-z]\w*", v["channel"]) or v["channel"].startswith("rt"):
            raise ToolError("No such channel: " + v["channel"][:60])
        plug = node + "." + v["channel"]
        if not cmds.attributeQuery(v["channel"], node=node, exists=True) or not cmds.getAttr(plug, settable=True) or not (
                cmds.getAttr(plug, keyable=True) or cmds.getAttr(plug, channelBox=True)):
            raise ToolError("{} of {} cannot be set. See controls.list.".format(v["channel"], v["control"]))
        plugs.append((plug, float(v["value"])))
    for plug, value in plugs:
        cmds.setAttr(plug, value, clamp=True)
        if key:
            cmds.setKeyframe(plug)
    return {"set": {p.rpartition("|")[2]: round(cmds.getAttr(p), 4) for p, _v in plugs[:40]}, "keyed": key}


@feature("controls.select", "Controls", "선택하기", "Select", "Select bones or controls for the user: by name or by part.",
         r"(?:머리|헤어|옷|치마|꼬리|귀|날개|장식).{0,12}(?:선택해|골라)|select (?:the )?(?:hair|cloth|skirt|tail|ear)", on="any")
def _select(box, found):
    return {"selected": len(found), "names": [short_name(n) for n in found[:20]]}


@feature("organize.select", "Organize", "컨트롤러 모두 선택", "Select all controls", "Select every control.",
         r"(?:컨트롤러?|콘트롤러?).{0,6}(?:모두|전부|전체|다)\s*선택|(?:모든|전체)\s*(?:컨트롤러?|콘트롤러?).{0,4}선택|select all controls")
def _select_all(box):
    return organizer.select_all_controllers()


# -- Quick Menu -------------------------------------------------------------------------------------
@feature("quick.select", "Quick Menu", "메인 컨트롤러 선택", "Select Main", "Select the main control of the rig.",
         r"메인.{0,8}선택|select main")
def _quick_main(box):
    from .. import quick_rig
    from ..math_utils import resolve_path
    rigs = character.only_mine(quick_rig.list_quick_rigs())
    if not rigs:
        raise ToolError("This character has no Quick Rig.")
    mains = [resolve_path(quick_rig._read(r, "rtQuickRigMain"), r) or r for r in rigs]
    cmds.select([m for m in mains if cmds.objExists(m)], replace=True)
    return len(mains)


@feature("fingers.auto", "Quick Menu", "손가락 컨트롤러 만들기", "Finger controls", "Finger rings and finger roll of both hands, without "
         "building the rest of the rig.", r"손가락.{0,12}(?:만들|추가|생성|달아)|finger controls",
         rings=("boolean", "FK rings (default true)", False), roll=("boolean", "Finger roll control (default true)", False),
         size=(num(.1, 5), "Default 1", False))
def _fingers_auto(box, rings=True, roll=True, size=1.0):
    from .. import quick_rig
    done = quick_rig.build_auto_finger_controls(ctrl_size=size, include_fk=rings, include_roll=roll)
    return {"rings": done["fk_count"], "rolls": done["roll_count"]}


@feature("skirt.follow", "Quick Menu", "치마가 다리를 따라가게", "Skirt Follow", "The skirt follows the legs. FK controls on the skirt "
         "keep working on top of it. Works before and after add_part_fk.",
         r"(?:치마|스커트).{0,14}(?:따라|팔로|추종)|skirt follow")
def _skirt(box):
    from .. import skirt_follow
    node = skirt_follow.build()
    return {"control": short_name(node), "panels": len(cmds.listAttr(node, string="Adjust_*", userDefined=True) or [])}


@feature("skirt.remove_follow", "Quick Menu", "치마 따라가기 제거", "Remove Skirt Follow", "Remove the skirt drivers and their "
         "adjustment keys. FK controls stay.", removes=True, say=r"(?:치마|스커트).{0,14}(?:따라|팔로|추종).{0,10}(?:제거|삭제|지워|없애|빼)|remove skirt follow")
def _skirt_off(box):
    from .. import skirt_follow
    skirt_follow.remove()


@feature("foot_guides", "Quick Menu", "발 가이드", "Foot guides", "Coloured points on both soles that say where the foot rolls. show, "
         "then the user or controls move them, copy one side, apply (finished rig) or just build. reset puts them back.",
         r"발\s*가이드|foot guides?", action=({"type": "string", "enum": [
             "show", "look_at_soles", "copy_left_to_right", "copy_right_to_left", "apply", "reset", "remove"]}, "", True))
def _guides(box, action):
    from .. import foot_guide, quick_rig
    det = box.detection or quick_rig.detect_quick_rig()
    fn = {"show": lambda: foot_guide.create(det), "look_at_soles": lambda: foot_guide.view_soles(det),
          "copy_left_to_right": lambda: foot_guide.copy_side("L", det),
          "copy_right_to_left": lambda: foot_guide.copy_side("R", det), "apply": lambda: foot_guide.apply(det),
          "reset": lambda: foot_guide.reset(det), "remove": lambda: foot_guide.remove(det)}[action]
    fn()
    return {"state": foot_guide.state(det)}


# -- Arms & Legs ------------------------------------------------------------------------------------
@feature("limb.build", "Arms & Legs", "팔·다리 IK/FK 만들기", "Build an arm or leg", "IK/FK rig of single limbs, without the rest. The "
         "bones are found by themselves.", r"(?:왼|오른|한쪽).{0,3}(?:팔|다리).{0,14}(?:리깅|리그|컨트롤러?|ik).{0,8}(?:만들|추가|생성|해)",
         limb=(LIMBS, "", True), start_ik=("boolean", "Start in IK (default true)", False),
         foot_roll=("boolean", "Legs: foot roll (default true)", False), stretch=("boolean", "Default true", False),
         pole_follow=("boolean", "Default true", False), size=(num(.1, 5), "Default 1", False),
         ik_follows=({"type": "string", "enum": ["root", "parent", "world"]}, "Default root", False))
def _limb_build(box, limb, start_ik=True, foot_roll=True, stretch=True, pole_follow=True, size=1.0, ik_follows="root"):
    from .. import arm_follow
    names = {"left_arm": ["Left Arm"], "right_arm": ["Right Arm"], "left_leg": ["Left Leg"], "right_leg": ["Right Leg"],
             "arms": ["Left Arm", "Right Arm"], "legs": ["Left Leg", "Right Leg"],
             "all": ["Left Arm", "Right Arm", "Left Leg", "Right Leg"]}[limb]
    keep = _mode(("disconnect_existing", "adopt_existing_fk", "reuse_existing_fk"))
    built, missing = [], []
    try:
        there = _limbs(limb)
    except ToolError:
        there = []
    if there:
        raise ToolError("There is an IK/FK rig already: " + ", ".join(short_name(n) for n in there))
    for name in names:
        info = limb_rig.detect_mmd_limb(name)
        if not info:
            missing.append(name)
            continue
        done = limb_rig.build_fkik_limb(
            info["start"], info["mid"], info["end"], info.get("ball") or "", limb_name=name.replace(" ", ""), kind=info["kind"],
            include_ball_roll=foot_roll and info["kind"] == "leg", ctrl_size=size, default_ik=start_ik, ik_space=ik_follows,
            squash_stretch=stretch, pv_follow=pole_follow, **keep)
        if info["kind"] == "arm":
            arm_follow.add(done["switch_ctrl"])
        built.append(name)
    if not built:
        raise ToolError("No bones found for: " + ", ".join(missing))
    return {"built": built, "not_found": missing}


@feature("limb.switch", "Arms & Legs", "팔·다리 IK/FK 전환", "Switch IK / FK", "Change limbs to IK or FK and keep the pose.",
         r"(?:왼|오른|좌측|우측|left|right).{0,6}(?:팔|다리|손|발|arm|leg|hand|foot).{0,14}(?<![a-z])(?:ik|fk)(?![a-z])",
         limb=(LIMBS, "", True), to=(MODE, "", True), key=("boolean", "Set keys for the switch (default false)", False))
def _limb_switch(box, limb, to, key=False):
    from ..motion import match
    return _each(_limbs(limb), lambda n: match(n, to == "IK", "Switch + Key" if key else "Switch") and None)


@feature("limb.blend", "Arms & Legs", "IK/FK 섞기", "Blend IK and FK", "0 = FK, 1 = IK, without matching the pose.",
         limb=(LIMBS, "", True), value=(num(0, 1), "", True))
def _limb_blend(box, limb, value):
    return _each(_limbs(limb), lambda n: limb_rig.set_fkik_blend(n, value) and None)


@feature("limb.ik_follows", "Arms & Legs", "IK가 따라갈 대상", "What IK follows", "IK hands and feet follow the character root, "
         "their parent bone or the world.", r"ik.{0,8}(?:월드|루트|부모|따라)|ik follows?",
         space=({"type": "string", "enum": ["root", "parent", "world"]}, "", True))
def _limb_space(box, space):
    rep = limb_rig.repair_ik_root_follow(space=space, replace_existing=True)
    return {k: len(rep[k]) for k in ("repaired", "already_ok", "skipped", "errors")}


@feature("limb.follow_hips", "Arms & Legs", "손·발이 골반 따라가기", "Hands or feet follow the hips", "",
         r"(?:손|발).{0,6}(?:골반|엉덩이|힙)|(?:hands?|feet) follow.{0,6}hips", hands=("boolean", "Default false", False),
         feet=("boolean", "Default false", False))
def _hips(box, hands=False, feet=False):
    done, skipped = limb_rig.add_hips_follow_all(arms=hands, legs=feet)
    return {"limbs": done, "skipped": [str(s)[:120] for s in skipped]}


@feature("limb.arm_switches", "Arms & Legs", "팔 방향 유지 · 자동 어깨 추가", "Global and AutoShoulder", "Adds the Global and AutoShoulder "
         "switches to finished arms; both start at 0, set them with controls.set_values.", r"자동\s*어깨.{0,8}(?:추가|달)|auto ?shoulder")
def _arm_switches(box):
    from .. import arm_follow
    arms, skipped = arm_follow.add_all()
    if not arms:
        raise ToolError("No arm rigs found. Build the arms first.")
    return {"arms": arms, "skipped": [str(s)[:120] for s in skipped]}


@feature("limb.stretch", "Arms & Legs", "팔·다리 스트레치 추가", "Limb squash & stretch", "Adds or renews squash & stretch, softness and pin.",
         r"(?:팔|다리).{0,10}(?:스쿼시|스트레치|늘어나)|(?:arms?|legs?|limbs?).{0,10}stretch", limb=(LIMBS, "Default all", False),
         automatic=("boolean", "Stretch by itself when IK pulls too far (default true)", False))
def _limb_ss(box, limb="all", automatic=True):
    from .. import squash_stretch
    return _each(_limbs(limb), lambda n: squash_stretch.add_limb_squash_stretch(
        n, auto_stretch_default=1.0 if automatic else 0.0) and None)


@feature("limb.remove_stretch", "Arms & Legs", "팔·다리 스트레치 제거", "Remove limb stretch", "", removes=True, say=r"(?:팔|다리).{0,10}(?:스쿼시|스트레치).{0,10}(?:제거|삭제|지워|없애|빼)",
         limb=(LIMBS, "Default all", False))
def _limb_ss_off(box, limb="all"):
    from .. import squash_stretch
    return _each(_limbs(limb), lambda n: squash_stretch.remove_limb_squash_stretch(n) and None)


@feature("limb.pole_follow", "Arms & Legs", "무릎·팔꿈치 따라가기 추가", "Pole follow", "Knee and elbow controls follow the hand or foot.",
         r"(?:폴|무릎|팔꿈치).{0,10}(?:따라|팔로)|pole.{0,8}follow", limb=(LIMBS, "Default all", False))
def _pole(box, limb="all"):
    return _each(_limbs(limb), lambda n: limb_rig.add_pv_follow(n) and None)


@feature("limb.remove_pole_follow", "Arms & Legs", "무릎·팔꿈치 따라가기 제거", "Remove pole follow", "", removes=True, say=r"(?:폴|무릎|팔꿈치).{0,10}(?:따라|팔로).{0,10}(?:제거|삭제|지워|없애|빼)",
         limb=(LIMBS, "Default all", False))
def _pole_off(box, limb="all"):
    return _each(_limbs(limb), lambda n: limb_rig.remove_pv_follow(n) and None)


@feature("limb.reset_pole", "Arms & Legs", "무릎·팔꿈치 위치 초기화", "Reset pole", "Puts knee or elbow controls back in the plane of the limb.",
         r"(?:폴|무릎|팔꿈치).{0,10}(?:초기화|리셋|제자리)|reset.{0,6}pole", limb=(LIMBS, "", True),
         direction=(AXIS, "Where the knee or elbow points; without it: as the limb bends now", False))
def _pole_reset(box, limb, direction=None):
    from .. import motion as m

    def one(sw):
        pts = [m.pos(n) for n in m.meta(sw, "rtBindJoints").split(",")[:3]]
        hint = [(-1 if direction[0] == "-" else 1) * int(direction[-1] == x) for x in "XYZ"] if direction else None
        cmds.xform(m.meta(sw, "rtPvCtrl"), worldSpace=True, translation=m.pole(sw, pts, False, hint))
    return _each(_limbs(limb), one)


@feature("limb.space", "Arms & Legs", "손·발·폴 공간 전환", "Switch space", "The IK control or the pole now follows something else from the "
         "current frame on, without a jump. Sets keys.", r"공간\s*(?:전환|바꿔|변경)|switch space", limb=(LIMBS, "", True),
         control=({"type": "string", "enum": ["ik", "pole"]}, "Default ik", False),
         space=({"type": "string", "enum": ["world", "main", "chest", "head", "hips", "hand_or_foot", "original"]}, "", True))
def _limb_spaces(box, limb, space, control="ik"):
    from .. import motion as m
    own = _own_controls()

    def one(sw):
        node, ref = m.meta(sw, "rtIkCtrl" if control == "ik" else "rtPvCtrl"), None
        if space == "hand_or_foot":
            ref = m.meta(sw, "rtIkCtrl")
        elif space not in ("world", "original"):
            end = {"main": "Main_ctrl", "chest": "Chest_IK_ctrl", "head": "Head_ctrl", "hips": "Hips_ctrl"}[space]
            hits = [c for c in own if short_name(c).endswith(end)]
            if len(hits) != 1:
                raise ToolError("No {} control on this character.".format(space))
            ref = hits[0]
        m.switch_space(node, ref, original=space == "original")
    return _each(_limbs(limb), one)


@feature("foot.roll_only", "Arms & Legs", "풋 롤만 만들기", "Foot roll only", "A foot roll control without an IK/FK leg.",
         r"풋\s*롤만|발\s*롤만|foot roll only", foot=(SIDE_OF, "Default both", False))
def _foot_only(box, foot="both"):
    keep, done = _mode(("disconnect_existing", "adopt_existing_fk")), []
    for name in ("Left Leg", "Right Leg"):
        if foot in ("both", name.split()[0].lower()):
            info = limb_rig.detect_mmd_limb(name)
            if info:
                limb_rig.build_standalone_ball_roll(info["end"], info.get("ball") or "", prefix=name.replace(" ", ""), **keep)
                done.append(name)
    if not done:
        raise ToolError("No feet found.")
    return {"built": done}


@feature("foot.reset", "Arms & Legs", "발 롤 초기화", "Reset foot roll", "Foot roll values and pivots back to zero.",
         r"(?:풋|발)\s*롤.{0,6}(?:초기화|리셋|0)|reset foot", foot=(SIDE_OF, "Default both", False))
def _foot_reset(box, foot="both"):
    from ..motion import reset
    return _each(_feet(foot), lambda n: reset(n) and None)


@feature("foot.pivots", "Arms & Legs", "발 피벗 컨트롤러", "Foot pivot controls", "Show, hide or clean the shapes of the pivot controls.",
         r"발\s*피벗|foot pivots?", foot=(SIDE_OF, "Default both", False),
         action=({"type": "string", "enum": ["show", "hide", "clean_shapes"]}, "Default show", False))
def _foot_pivots(box, action="show", foot="both"):
    def one(n):
        if not limb_rig.foot_pivot_controls(n):
            raise ToolError("this foot has no pivot controls")
        if action == "clean_shapes":
            limb_rig.restyle_foot_pivot_controls(n)
        else:
            cmds.setAttr(n + ".PivotControls", action == "show")
    return _each(_feet(foot), one)


@feature("foot.lock", "Arms & Legs", "발 고정", "Lock the foot", "Keeps the foot, heel, ball or toe tip where it is from the current frame "
         "on, or lets go. Sets keys.", r"발.{0,8}(?:고정|잠[가궈그]|락\b|붙여|움직이지\s*않)|lock.{0,8}(?:foot|feet)", foot=(SIDE_OF, "", True),
         contact=({"type": "string", "enum": ["Full", "Heel", "Ball", "ToeTip", "release"]}, "Default Full", False))
def _foot_lock(box, foot, contact="Full"):
    from ..motion import switch_space
    if contact == "release":
        return _each(_feet(foot), lambda n: switch_space(n, original=True) and None)
    return _each(_feet(foot), lambda n: switch_space(n, None, contact) and None)


@feature("foot.shoes", "Arms & Legs", "신발 종류 · 롤 각도", "Shoes and roll angles", "How the sole bends: a kind of shoe, or the angles.",
         r"신발|하이힐|구두|\bshoes?\b|high heels?", foot=(SIDE_OF, "Default both", False),
         shoe=({"type": "string", "enum": ["Barefoot", "Sneakers", "Boots", "High Heels", "Rigid Shoes"]}, "Preset", False),
         break_angle=(num(0, 85), "Heel lifts to this angle before the toes bend", False),
         straight_angle=(num(10, 120), "The toes are straight again here", False),
         curve=({"type": "string", "enum": ["Linear", "Smooth", "Sharp", "Custom"]}, "", False))
def _shoes(box, foot="both", shoe=None, break_angle=None, straight_angle=None, curve=None):
    from .. import motion as m
    if shoe is None and break_angle is None and straight_angle is None and curve is None:
        raise ToolError("Give a shoe, an angle or a curve")

    def one(n):
        a, b = m.SHOES[shoe] if shoe else (cmds.getAttr(n + ".RollBreakAngle"), cmds.getAttr(n + ".ToeStraightAngle"))
        a, b = a if break_angle is None else break_angle, b if straight_angle is None else straight_angle
        if b - a < 1:
            raise ToolError("straight_angle has to be larger than break_angle")
        m.tag(n, "rtShoePreset", shoe if shoe and m.SHOES[shoe] == (a, b) else "Custom")
        cmds.setAttr(n + ".RollBreakAngle", a)
        cmds.setAttr(n + ".ToeStraightAngle", b)
        if curve and cmds.objExists(n + ".RollCurve"):
            cmds.setAttr(n + ".RollCurve", m.CURVES.index(curve))
    return _each(_feet(foot), one)


@feature("foot.shoe_rest", "Arms & Legs", "신발 접지점 저장 · 복원", "Save or restore the shoe layout", "",
         r"접지점", foot=(SIDE_OF, "Default both", False), action=({"type": "string", "enum": ["save", "restore"]}, "", True))
def _shoe_rest(box, action, foot="both"):
    from ..motion import shoe_rest
    return _each(_feet(foot), lambda n: shoe_rest(n, action == "save") and None)


@feature("foot.pose", "Arms & Legs", "발 포즈 복사 · 키", "Copy or key the foot pose", "Copy roll values to the other foot, or key them.",
         r"발\s*포즈", foot=({"type": "string", "enum": ["left", "right"]}, "The foot to copy from, or to key", True),
         action=({"type": "string", "enum": ["copy_to_other", "key"]}, "", True))
def _foot_pose(box, foot, action):
    from .. import motion as m
    n = _feet(foot)[0]
    if action == "key":
        m.key(n, m.ROLL + m.TR)
        for x in m.pivots(n).values():
            m.key(x, m.TR[3:])
        return
    dst = _feet("right" if foot == "left" else "left")[0]
    for a in m.ROLL:
        cmds.setAttr(dst + "." + a, cmds.getAttr(n + "." + a) * (-1 if "Twist" in a else 1))
    for k, v in m.pivots(n).items():
        for a in m.TR[3:]:
            cmds.setAttr(m.pivots(dst)[k] + "." + a, cmds.getAttr(v + "." + a) * (1 if a == "rx" else -1))


@feature("fingers.build", "Arms & Legs", "손가락 롤 만들기", "Build finger roll", "One control per hand that makes a fist, spreads and "
         "relaxes the fingers.", r"(?:손가락|핑거)\s*롤|finger roll", hand=(SIDE_OF, "Default both", False),
         size=(num(.1, 5), "Default 1", False))
def _finger_roll(box, hand="both", size=1.0):
    from .. import finger_roll
    done = []
    for name in ("Left Arm", "Right Arm"):
        if hand in ("both", name.split()[0].lower()):
            info = limb_rig.detect_mmd_limb(name)
            if info and info.get("end"):
                done.append(short_name(finger_roll.build_finger_roll(info["end"], size=size)["ctrl"]))
    if not done:
        raise ToolError("No hands found.")
    return {"built": done}


@feature("fingers.change", "Arms & Legs", "손가락 롤 초기화 · 뒤집기", "Reset or flip finger roll", "flip: when a fist bends the fingers "
         "backwards.", r"(?:손가락|주먹).{0,10}(?:초기화|리셋|뒤집|반대로 (?:굽|휘))", hand=(SIDE_OF, "Default both", False),
         action=({"type": "string", "enum": ["reset", "flip"]}, "", True))
def _finger_change(box, action, hand="both"):
    from .. import finger_roll
    fn = finger_roll.reset_finger_roll if action == "reset" else finger_roll.flip_finger_roll
    return _each(_hands(hand), lambda n: fn(n) and None)


@feature("fingers.remove", "Arms & Legs", "손가락 롤 제거", "Remove finger roll", "", removes=True, say=r"(?:손가락|핑거)\s*롤.{0,10}(?:제거|삭제|지워|없애|빼)|remove finger roll", hand=(SIDE_OF, "Default both", False))
def _finger_remove(box, hand="both"):
    from .. import finger_roll
    return _each(_hands(hand), lambda n: finger_roll.remove_finger_roll(n) and None)


@feature("fingers.pose", "Arms & Legs", "손 포즈", "Hand pose", "Put a saved hand pose on: Fist, V, Point, Heart, Microphone, Relax or one the "
         "user saved. A second pose can be mixed in.",
         r"주먹|브이|손가락\s*하트|가리키|손\s*(?:포즈|모양)|hand pose|\bfist\b|peace sign", hand=(SIDE_OF, "Default both", False),
         pose=("string", "An unknown name answers with the list", True), mix_with=("string", "", False),
         mix=(num(0, 1), "Share of mix_with", False), strength=(num(0, 1), "Default 1", False),
         key=("boolean", "Set keys (default false)", False))
def _hand_pose(box, pose, hand="both", mix_with=None, mix=0.0, strength=1.0, key=False):
    from .. import expressions as e, motion as m
    nodes = _hands(hand)
    known = e.library(True, nodes[0])[1]
    for p in (pose, mix_with or pose):
        if p not in known:
            raise ToolError("Hand poses: " + ", ".join(known))

    def one(n):
        e.blend(n, True, pose, mix_with or pose, mix, strength)
        if key:
            m.key(n, list(e.fingers(n)))
    return _each(nodes, one)


@feature("fingers.save_pose", "Arms & Legs", "손 포즈 저장", "Save hand pose", "Saves the grip of a hand under a new name.",
         r"손\s*(?:포즈|모양).{0,6}저장", hand=({"type": "string", "enum": ["left", "right"]}, "", True), name=("string", "", True))
def _hand_save(box, hand, name):
    from .. import expressions as e
    n = _hands(hand)[0]
    if name in e.library(True, n)[1]:
        raise ToolError("There is a pose with this name already.")
    e.save_pose(n, name[:60], True)


@feature("fingers.copy", "Arms & Legs", "손 포즈 반대 손에 복사", "Copy grip to the other hand", "",
         r"(?:손|손가락).{0,8}(?:반대|다른)\s*손|copy.{0,8}(?:grip|hand)",
         source=({"type": "string", "enum": ["left", "right"]}, "", True))
def _hand_copy(box, source):
    from .. import finger_roll
    finger_roll.copy_grip(_hands(source)[0], _hands("right" if source == "left" else "left")[0])


# -- Spine ------------------------------------------------------------------------------------------
@feature("spine.build", "Spine & Head", "척추 · 목 · 머리 만들기", "Build spine, neck & head", "Without the rest of the rig.",
         r"(?:척추|허리|스파인).{0,12}(?:만들|추가|생성|리깅|리그)|(?:목|헤드).{0,6}(?:컨트롤러?).{0,6}(?:만들|추가|생성)|build.{0,6}spine",
         start_ik=("boolean", "Default true", False), hips=("boolean", "Hips control (default true)", False),
         pelvis=("boolean", "Pelvis control (default true)", False), neck_head=("boolean", "Default true", False),
         only_neck_head=("boolean", "Nothing but neck and head", False), size=(num(.1, 5), "Default 1", False))
def _spine(box, start_ik=True, hips=True, pelvis=True, neck_head=True, only_neck_head=False, size=1.0):
    from .. import spine_rig
    if character.only_mine([r["node"] for r in spine_rig.list_spine_rigs()]):
        raise ToolError("This character has a spine rig already.")
    info = spine_rig.detect_spine()
    keep = _mode(("disconnect_existing", "reuse_existing_fk"))
    if only_neck_head:
        done = spine_rig.build_neck_head_rig(info.get("neck") or "", info.get("head") or "", ctrl_size=size,
                                             disconnect_existing=keep["disconnect_existing"])
    else:
        if not info["ok"]:
            raise ToolError("The spine was not found: " + "; ".join(info["warnings"])[:400])
        done = spine_rig.build_spine_rig(info["waist"], info["chest"], info.get("neck") or "", info.get("head") or "",
                                         ctrl_size=size, default_ik=start_ik, make_hips_ctrl=hips, make_pelvis_ctrl=pelvis,
                                         build_neck_head=neck_head, **keep)
    return {"built": short_name(done["root_grp"])}


@feature("spine.switch", "Spine & Head", "척추 IK/FK 전환", "Switch the spine", "Change the spine to IK or FK and keep the pose.",
         r"(?:척추|허리|스파인|spine).{0,10}\b(?:ik|fk)", to=(MODE, "", True))
def _spine_switch(box, to):
    from .. import spine_rig
    fn = spine_rig.snap_spine_ik_to_fk if to == "IK" else spine_rig.snap_spine_fk_to_ik
    return _each(_spines(), lambda n: fn(n) and None)


@feature("spine.upgrade", "Spine & Head", "척추 리그 업데이트 · 골반 추가", "Renew the spine rig", "Older rigs: the chest follows the hips. "
         "Adds a Pelvis control when there is none.", r"골반\s*컨트롤러?.{0,6}추가|pelvis control")
def _spine_new(box):
    from .. import spine_rig

    def one(n):
        spine_rig.upgrade_spine_chest_space(n)
        if not spine_rig.has_pelvis_ctrl(n):
            spine_rig.add_pelvis_ctrl(n)
    return _each(_spines(), one)


# -- Free stretch -----------------------------------------------------------------------------------
def _units(box, where, chosen):
    from .. import stretch_layer
    joints = character.scan_joints()
    if chosen:
        units = stretch_layer.picked(chosen, joints)
    else:
        want = {STRETCH[p] for p in where or STRETCH}
        units = [u for u, _on in stretch_layer.parts(joints) if (u.kind, u.side) in want]
    if not units:
        raise ToolError("Nothing there that can stretch. Build the rig first.")
    return units, joints


_WHERE = {"type": "array", "items": {"type": "string", "enum": list(STRETCH)}}
_CHAINS = {"nodes": TARGETS["nodes"], "parts": (TARGETS["parts"][0], "Free chains: hair, tail, ears … (they need FK controls)", False)}


def _chosen(box, nodes, parts):
    if nodes:
        return _targets(box, "any", nodes=nodes)
    return _targets(box, "controls", parts=parts) if parts else []


@feature("stretch.add", "Squash & Stretch", "자유 스트레치 추가", "Free squash & stretch", "Coloured balls that stretch parts of a finished rig. "
         "Without `where`: the whole body.", r"(?:자유|전신|몸|바디).{0,8}(?:스쿼시|스트레치|늘어나)|free stretch|stretchy",
         where=(_WHERE, "Body parts", False), **_CHAINS)
def _stretch(box, where=None, nodes=None, parts=None):
    from .. import stretch_layer
    units, joints = _units(box, where, _chosen(box, nodes, parts))
    have = {u.key for u, on in stretch_layer.parts(joints) if on}
    new = [u for u in units if u.key not in have]
    if new:
        stretch_layer.apply(new, joints)
    return {"added": len(new), "had_it": len(units) - len(new)}


@feature("stretch.remove", "Squash & Stretch", "자유 스트레치 제거", "Remove free stretch", "Without `where`: everywhere.", removes=True, say=r"(?:자유|전신|몸|바디).{0,8}(?:스쿼시|스트레치).{0,10}(?:제거|삭제|지워|없애|빼)|remove free stretch",
         where=(_WHERE, "Body parts", False), **_CHAINS)
def _stretch_off(box, where=None, nodes=None, parts=None):
    from .. import stretch_layer
    chosen = _chosen(box, nodes, parts)
    units = _units(box, where, chosen)[0] if where or chosen else None
    return stretch_layer.remove(units, joints=character.scan_joints())


@feature("stretch.balls", "Squash & Stretch", "스트레치 볼 조절", "Stretch balls", "Show, hide or reset the balls, their size, and how much volume "
         "is kept (0 none, 1 all).", r"(?:스트레치|색)\s*(?:볼|공)|stretch balls?",
         action=({"type": "string", "enum": ["show", "hide", "reset"]}, "", False), size=(num(.1, 10), "Factor", False),
         volume=(num(0, 2), "", False))
def _balls(box, action=None, size=None, volume=None):
    from .. import stretch_layer
    joints = character.scan_joints()
    nodes = stretch_layer.handles(joints=joints)
    if not nodes:
        raise ToolError("Nothing stretches yet. Use stretch.add first.")
    if action == "reset":
        stretch_layer.reset_handles(nodes)
    elif action:
        stretch_layer.show_handles(action == "show", joints)
    if size:
        stretch_layer.size_handles(nodes, size)
    if volume is not None:
        stretch_layer.set_volume(nodes, volume)
    return {"balls": len(nodes)}


@feature("stretch.select", "Squash & Stretch", "스트레치 볼 선택", "Select the stretch balls", "", r"(?:볼|공).{0,4}선택")
def _balls_select(box):
    from .. import stretch_layer
    nodes = stretch_layer.handles(joints=character.scan_joints())
    if not nodes:
        raise ToolError("Nothing stretches yet.")
    cmds.select(nodes, replace=True)
    return len(nodes)


# -- Control style and library ----------------------------------------------------------------------
@feature("style.set", "Control Style", "컨트롤러 색 · 굵기", "Color and line width", "Color or line width of controls.",
         r"(?:컨트롤러?|콘트롤러?|선|라인).{0,14}(?:빨간|빨강|빨갛|파란|파랑|파랗|노란|노랑|노랗|초록|녹색|주황|보라|분홍|핑크|하늘|흰|하얀|하얗|검은|검정|까맣|회색|갈색|굵|두껍|얇)|line width",
         on="controls", color=(COLOR, "#rrggbb or a word", False), line_width=(num(.5, 10), "", False))
def _style(box, found, color=None, line_width=None):
    if not color and line_width is None:
        raise ToolError("Give a color or a line_width")
    return styler.apply_controller_style(rgb(color or "yellow"), line_width or 2.0, "selected", bool(color), line_width is not None)


@feature("style.color_by_side", "Control Style", "좌우 색상", "Color by side", "Left, middle and right in their colors.", on="controls")
def _by_side(box, found):
    return styler.auto_color_by_side(scope="selected")


@feature("style.shape", "Control Style", "컨트롤러 모양 바꾸기", "Change the shape", "Another shape, size or turn of the curve. The control "
         "itself stays where it is.", r"(?:컨트롤러?|콘트롤러?).{0,12}(?:모양|원형|큐브|네모|사각|다이아|삼각|십자|화살표|핀)|control shape",
         on="controls", shape=({"type": "string", "enum": list(SHAPES)}, "", False), facing=(FACING, "With shape (default X)", False),
         scale=(num(.05, 20), "Factor for the size", False), rotate=(num(-360, 360), "Degrees", False),
         rotate_axis=(FACING, "Default X", False))
def _shape(box, found, shape=None, facing="X", scale=None, rotate=None, rotate_axis="X"):
    if not shape and scale is None and rotate is None:
        raise ToolError("Give shape, scale or rotate")
    for wanted, change in ((shape, lambda: styler.replace_controller_shape(shape, normal=facing)),
                           (scale, lambda: styler.scale_controller_cvs(scale)),
                           (rotate, lambda: styler.rotate_controller_cvs(rotate_axis, rotate))):
        if wanted is not None:
            quiet_select(found)
            change()
    return len(found)


@feature("style.edit_points", "Control Style", "커브 점 편집 모드", "Edit curve points", "Puts Maya into point editing of the controls, or back.",
         r"cv\s*(?:편집|수정)|커브\s*점|edit cvs?", on="controls", edit=("boolean", "Default true", False))
def _cvs(box, found, edit=True):
    n = styler.enter_cv_edit_mode() if edit else styler.exit_cv_edit_mode()
    box.now_selected = None  # the points stay selected
    return n


def _preset(name):
    from .. import ctrl_library
    rows = ctrl_library.list_all_presets()
    hit = [p for p in rows if name in (p["id"], p.get("name"))] or [
        p for p in rows if p.get("name", "").lower() == name.lower()]
    if not hit:
        raise ToolError("No such preset. Use library.list.")
    return hit[0]


@feature("library.list", "Control Library", "컨트롤러 라이브러리 목록", "List library shapes", "Ready-made control shapes.", reads=True,
         words=("string", "Filter", False))
def _library(box, words=""):
    from .. import ctrl_library
    return {"presets": [{"name": p.get("name"), "category": p.get("category"), "own": not p.get("builtin")}
                        for p in ctrl_library.list_all_presets(search=words)][:200]}


@feature("library.replace", "Control Library", "라이브러리 모양 적용", "Use a library shape", "Gives controls a shape from the library.",
         on="controls", preset=("string", "Name from library.list", True), scale=(num(.05, 20), "Default 1", False),
         facing=(FACING, "Default Y", False), with_color=("boolean", "Color and width of the preset too", False))
def _library_use(box, found, preset, scale=1.0, facing="Y", with_color=False):
    from .. import ctrl_library
    return ctrl_library.apply_preset_replace(_preset(preset), scale=scale, normal=facing, apply_color=with_color,
                                             apply_width=with_color)


@feature("library.create", "Control Library", "라이브러리 컨트롤러 만들기", "Create a library control", "New controls with a library shape at bones.",
         on="joints", preset=("string", "Name from library.list", True), scale=(num(.05, 20), "Default 1", False),
         facing=(FACING, "Default Y", False), drive_bone=("boolean", "The control moves the bone (default true)", False))
def _library_new(box, found, preset, scale=1.0, facing="Y", drive_bone=True):
    from .. import ctrl_library
    return len(ctrl_library.apply_preset_create(_preset(preset), scale=scale, normal=facing, constrain_joint=drive_bone))


@feature("library.save", "Control Library", "모양을 라이브러리에 저장", "Save a shape", "Saves the shape of one control under a new name.",
         r"라이브러리.{0,8}저장", on="controls", name=("string", "", True))
def _library_save(box, found, name):
    from .. import ctrl_library
    if any(p.get("name") == name for p in ctrl_library.list_all_presets()):
        raise ToolError("There is a preset with this name already.")
    return {"saved": ctrl_library.capture_selected_preset(name[:60])[0]["name"]}


@feature("library.manage", "Control Library", "라이브러리 이름 · 삭제 · 파일", "Manage the library", "Rename or delete a preset of the user, or "
         "write and read the library as a file the user chooses.",
         action=({"type": "string", "enum": ["rename", "delete", "export", "import"]}, "", True),
         preset=("string", "For rename and delete", False), new_name=("string", "For rename", False))
def _library_manage(box, action, preset=None, new_name=None):
    from .. import ctrl_library
    if action in ("rename", "delete"):
        p = _preset(preset or "")
        if p.get("builtin"):
            raise ToolError("Built-in presets stay as they are.")
        if action == "rename":
            if not new_name:
                raise ToolError("Give new_name")
            ctrl_library.rename_user_preset(p["id"], new_name[:60])
        else:
            _sure("Delete the control preset '{}'? This cannot be undone.".format(p["name"]))
            ctrl_library.delete_user_preset(p["id"])
        return
    path = _ask_file(box, "Control library", "JSON (*.json)", action == "export")
    return (ctrl_library.export_user_presets if action == "export" else ctrl_library.import_user_presets)(path)


# -- Mirror -----------------------------------------------------------------------------------------
@feature("mirror.controls", "Mirror", "컨트롤러 좌우 미러", "Mirror controls", "Makes the controls of one side on the other side, or only copies "
         "their shapes to the controls that are there. check changes nothing.",
         r"미러|좌우.{0,6}(?:대칭|복사|똑같|같게|맞[춰추게])|반대(?:쪽|편)(?:에|으로)?.{0,6}(?:복사|만들|똑같)|\bmirror\b",
         source=({"type": "string", "enum": ["left", "right"]}, "Default left", False),
         what=({"type": "string", "enum": ["controls", "shapes", "check"]}, "Default controls", False),
         axis=(FACING, "Mirror axis (default X)", False))
def _mirror(box, source="left", what="controls", axis="X"):
    from .. import mirror_ctrl
    pairs = [("_L", "_R"), ("hidari", "migi"), ("Left", "Right"), ("L_", "R_"), ("_l", "_r"), ("left", "right")]
    best, rows = None, []
    for a, b in pairs:
        a, b = (a, b) if source == "left" else (b, a)
        try:
            found, _groups = mirror_ctrl.scan_mirror_pairs(a, b)
        except RuntimeError:
            continue
        found = [r for r in found if r["target_joint"]]
        if len(found) > len(rows):
            best, rows = (a, b), found
    if not best:
        raise ToolError("No controls on the {} side with a bone on the other side.".format(source))
    if what == "check":
        return {"can_be_mirrored": len(rows), "names": [short_name(r["source_control"]) for r in rows[:40]]}
    if what == "shapes":
        return {"updated": len(mirror_ctrl.mirror_existing_shapes(best[0], best[1], mirror_axis=axis)["updated"])}
    done = mirror_ctrl.create_mirrored_controls(best[0], best[1], mirror_axis=axis)
    return {"created": len(done["created"]), "skipped": len(done["skipped"]),
            "failed": ["{}: {}".format(n, r)[:160] for n, r in done["failed"]][:20]}


# -- Face -------------------------------------------------------------------------------------------
def _face():
    from .. import facial_rig
    shapes = facial_rig.scene_blendshapes()
    if not shapes:
        raise ToolError("This character has no morphs.")
    return max(shapes, key=lambda b: len(facial_rig.get_blendshape_targets(b)))


@feature("face.eye_aim", "Face", "시선 컨트롤러 만들기", "Eye aim control", "A control the eyes look at.",
         r"시선|눈\s*(?:컨트롤러?|조준)|eye aim|look ?at control")
def _eye_aim(box):
    from .. import facial_rig
    return {"control": short_name(facial_rig.build_eye_aim_rig()["master_ctrl"])}


@feature("face.look", "Face", "카메라 바라보기", "Look at the camera", "The eyes look at the camera of the view, or are released. Sets keys.",
         r"(?:카메라|나를|날\s|저를|이쪽).{0,8}(?:보|봐|응시|바라|쳐다)|look at me|look at (?:the )?camera", at=({"type": "string", "enum": ["camera", "release"]}, "", True))
def _look(box, at):
    from .. import expressions as e, motion as m
    eyes = e.face.owned_by(_face(), cmds.ls("*.rtEyeSpan", objectsOnly=True, long=True) or [])
    if len(eyes) != 1:
        raise ToolError("Use face.eye_aim first.")
    if at == "release":
        m.switch_space(eyes[0], original=True)
        return
    cam = cmds.lookThru(q=True)
    cam = m.parent(cam) if cmds.nodeType(cam) == "camera" else cam
    m.switch_space(eyes[0], cam)
    cmds.xform(eyes[0], worldSpace=True, translation=m.pos(cam))
    m.key(eyes[0], m.TR[:3])


@feature("face.link_eyelids", "Face", "눈꺼풀을 시선에 연결", "Eyelids follow the gaze", "", r"눈꺼풀")
def _lids(box):
    from .. import expressions as e
    bs = _face()
    eyes = e.face.owned_by(bs, cmds.ls("*.rtEyeSpan", objectsOnly=True, long=True) or [])
    if len(eyes) != 1:
        raise ToolError("Use face.eye_aim first.")
    e.gaze_link(eyes[0], bs)


@feature("face.joint_controls", "Face", "얼굴 본 컨트롤러", "Facial joint controls", "Controls for brow, teeth and tongue bones.",
         r"(?:혀|이빨|치아|눈썹|얼굴)\s*(?:본|뼈|조인트).{0,10}컨트롤|facial joint", size=(num(.1, 5), "Default 1", False))
def _face_joints(box, size=1.0):
    from .. import facial_rig
    done = facial_rig.build_facial_joint_controls(size)
    return {k: v if isinstance(v, (int, str)) else len(v) for k, v in done.items()} if isinstance(done, dict) else True


@feature("face.select", "Face", "표정 컨트롤러 선택", "Select face controls", "", r"(?:얼굴|표정).{0,12}선택")
def _face_select(box):
    from .. import facial_rig
    facial_rig.select_facial_control_roots()
    return len(cmds.ls(selection=True) or [])


@feature("face.show_layer", "Face", "표정 컨트롤러 보이기 · 숨기기", "Show or hide face controls", "Switches between the two.",
         r"(?:얼굴|표정).{0,14}(?:숨|보이|꺼|켜)")
def _face_layer(box):
    from .. import layers
    shown = layers.toggle_face()
    if shown is None:
        raise ToolError("There is no face layer. Use organize first.")
    return {"shown": bool(shown)}


@feature("face.set_morphs", "Face", "표정 값 설정", "Set morphs", "Weights of morphs, 0 to 1. Names come from list_morphs.",
         values=({"type": "array", "items": {"type": "object", "required": ["morph", "value"], "properties": {
             "morph": {"type": "string"}, "value": {"type": "number"}}}}, "", True), key=("boolean", "Default false", False))
def _morphs(box, values, key=False):
    from .. import expressions as e, facial_rig
    bs = _face()
    known = set(facial_rig.get_blendshape_targets(bs))
    bad = [v["morph"] for v in values if v["morph"] not in known]
    if bad:
        raise ToolError("No such morphs: " + ", ".join(bad[:10]))
    return e.write(bs, {v["morph"]: v["value"] for v in values}, key)


@feature("face.all_morphs", "Face", "모든 표정 초기화 · 키 · 좌우 바꾸기", "All morphs: reset, key or mirror", "",
         r"표정.{0,10}(?:초기화|리셋|키\b|키 ?(?:찍|설정)|좌우)|(?:reset|key|mirror).{0,12}(?:morphs?|expressions?)",
         action=({"type": "string", "enum": ["reset", "key", "mirror"]}, "", True))
def _all_morphs(box, action):
    from .. import facial_rig
    return {"reset": facial_rig.reset_all_morphs, "key": facial_rig.key_all_morphs,
            "mirror": facial_rig.mirror_lr_morphs}[action](_face())


@feature("face.pose", "Face", "표정 포즈", "Expression", "Put an expression on: Happy, Angry, Sad, Shy, Surprise, Serious or one the user saved.",
         r"웃는|웃게|화난|화내|슬픈|슬프게|놀란|놀라게|부끄|진지|표정\s*포즈|(?:happy|angry|sad|shy|surprised?|serious) (?:face|expression)",
         pose=("string", "An unknown name answers with the list", True), mix_with=("string", "", False),
         mix=(num(0, 1), "Share of mix_with", False), strength=(num(0, 1), "Default 1", False),
         keep_vowels=("boolean", "Leave the mouth shapes of speech (default true)", False), key=("boolean", "Default false", False))
def _face_pose(box, pose, mix_with=None, mix=0.0, strength=1.0, keep_vowels=True, key=False):
    from .. import expressions as e
    bs = _face()
    known = e.library(False, bs)[1]
    for p in (pose, mix_with or pose):
        if p not in known:
            raise ToolError("Expressions of this character: " + (", ".join(known) or "none"))
    e.blend(bs, False, pose, mix_with or pose, mix, strength, keep_vowels)
    if key:
        e.write(bs, e.values(bs), True)


@feature("face.save_pose", "Face", "표정 포즈 저장", "Save the expression", "", r"표정.{0,8}저장", name=("string", "", True))
def _face_save(box, name):
    from .. import expressions as e
    bs = _face()
    if name in e.library(False, bs)[1]:
        raise ToolError("There is an expression with this name already.")
    e.save_pose(bs, name[:60])


@feature("face.clear_layout", "Face", "AI 표정 배치 지우기", "Clear the saved face layout", "Back to the automatic places. build_face afterwards.",
         removes=True, say=r"표정\s*배치.{0,8}(?:지워|초기화|삭제|제거)")
def _face_clear(box):
    from .. import facial_ai, facial_rig
    facial_ai.clear_plan(facial_rig.ALL_BS + _face())


# -- Organize ---------------------------------------------------------------------------------------
@feature("organize.zero", "Organize", "컨트롤러를 0으로", "Controls to zero", "Moves and turns back to 0. Without a target: every control.",
         r"(?:컨트롤러?|콘트롤러?|포즈|자세).{0,12}(?:0으로|영으로|초기화|리셋|원래대로)|reset.{0,8}(?:pose|controls)",
         nodes=TARGETS["nodes"], parts=TARGETS["parts"])
def _zero(box, nodes=None, parts=None):
    if nodes or parts:
        cmds.select(_targets(box, "controls", nodes=nodes, parts=parts), replace=True)
    return organizer.zero_controllers(scope="selected" if nodes or parts else "all")


@feature("organize.visibility", "Organize", "컨트롤러 보이기 · 숨기기", "Show or hide controls", "",
         r"(?:컨트롤러?|콘트롤러?).{0,10}(?:숨|안\s*보|보이게|보이기|보여\s*[줘주]|나타)|(?:show|hide).{0,8}controls?", show=("boolean", "", True))
def _visible(box, show):
    return organizer.set_controls_visibility(show)


@feature("organize.lock", "Organize", "채널 잠금", "Lock channels", "Locks scale and visibility, for FK also translate, or unlocks all.",
         r"채널|잠가|잠금|락\s*걸|(?:un)?lock.{0,10}(?:channels?|controls?|scale)", on="controls",
         what=({"type": "string", "enum": ["scale", "fk", "unlock"]}, "", True))
def _lock(box, found, what):
    return organizer.set_channels_lock({"scale": "lock_scale_vis", "fk": "lock_trs_fk", "unlock": "unlock_all"}[what])


@feature("organize.group", "Organize", "컨트롤러 그룹으로 묶기", "Group controls", "Puts chosen controls into one named group.",
         r"(?:컨트롤러?).{0,8}(?:그룹으로|묶)", on="controls", name=("string", "Name of the group (default Custom_Controls_grp)", False))
def _group(box, found, name="Custom_Controls_grp"):
    if not re.fullmatch(r"[A-Za-z_]\w{0,63}", name):
        raise ToolError("Names may only use A-Z, a-z, 0-9 and _")
    done = organizer.group_selected_controllers(name, master_name=settings.load()["org_master"])
    return {"moved": done["moved"], "group": short_name(done["group"])}


@feature("organize.clean", "Organize", "빈 그룹 정리", "Delete empty groups", "Only empty groups of rigs.", r"빈\s*그룹|empty groups?")
def _clean(box):
    return organizer.cleanup_empty_groups()


@feature("organize.remove_layers", "Organize", "레이어 제거", "Remove the layers", "Takes the display layers of BONE2CTRL away. Nothing in them is "
         "deleted.", removes=True, say=r"레이어.{0,6}(?:제거|삭제|지워|없애|빼)|remove (?:the )?(?:display )?layers")
def _layers_off(box):
    from .. import layers
    return layers.remove_all()


# -- Prepare ----------------------------------------------------------------------------------------
@feature("names.restore", "Bone Names", "원래 본 이름 복원", "Restore the original names", "Before the rig is built.",
         r"(?:원래|원본|기존).{0,6}(?:본\s*)?이름.{0,8}(?:복원|되돌|돌려|바꿔)|restore.{0,16}names")
def _restore(box):
    from .. import bone_renamer
    if character.rigs_of(character.scan_joints()):
        raise ToolError("The rig is built on the names now. Remove it first.")
    done = bone_renamer.restore_original_bone_names()
    return done if isinstance(done, dict) else {"restored": done}


@feature("twist.distribute", "Bone Names", "트위스트 분배", "Distribute twist", "Helper bones take a share of the twist of a bone.",
         r"트위스트|비틀(?:림|기)|\btwist\b", driver=("string", "Bone that turns", True),
         helpers=({"type": "array", "items": {"type": "string"}}, "Helper bones in order", True), axis=(FACING, "Default X", False),
         shares=({"type": "array", "items": {"type": "number"}}, "One number from 0 to 1 per helper; default even", False))
def _twist(box, driver, helpers, axis="X", shares=None):
    from ..motion import twist_setup
    bones = _targets(box, "joints", nodes=[driver] + helpers)
    twist_setup(bones[0], bones[1:], axis, shares)
    return len(bones) - 1


@feature("advanced_skeleton", "Bone Names", "Advanced Skeleton 준비", "Advanced Skeleton", "prepare: names, clean-up and skinning for "
         "Advanced Skeleton. fix_fit: elbows, wrists and twist of its FitSkeleton. fix_wrist: a finished AS rig.",
         r"advanced\s*skeleton|어드밴스드?\s*스켈레톤",
         action=({"type": "string", "enum": ["prepare", "fix_fit", "fix_wrist"]}, "Default prepare", False))
def _advanced(box, action="prepare"):
    from .. import as_support
    if action == "prepare":
        if character.rigs_of(character.scan_joints()):
            raise ToolError("This character has a rig of BONE2CTRL already.")
        done = as_support.prepare_for_advanced_skeleton(progress=box.progress,
                                                        custom_as_dir=settings.get("as_namematcher_dir") or None)
    elif action == "fix_fit":
        done = as_support.validate_and_fix_as_fitskeleton(progress=box.progress)
    else:
        done = as_support.repair_built_as_wrist(progress=box.progress)
    return {"report": [str(r)[:200] for r in done["report"]][:30]}


@feature("light", "Import", "캐릭터 조명", "Character light", "The soft light that shows materials as in the game.",
         r"조명|라이트|\blight\b", on_off=({"type": "string", "enum": ["on", "off"]}, "", True),
         shade=(num(0, 1), "Brightness of the dark side", False), brightness=(num(0, 2), "What the light adds", False))
def _light(box, on_off, shade=None, brightness=None):
    from .. import char_light
    n = char_light.turn_on() if on_off == "on" else char_light.turn_off()
    if on_off == "on" and shade is not None and brightness is not None:
        char_light.set_values(shade, brightness)
    return {"materials": n}


@feature("export.pmx", "Import", "PMX로 내보내기", "Export PMX", "The user chooses the file.", r"pmx.{0,8}(?:내보|저장|익스포트|export)|export.{0,8}pmx",
         joints=("boolean", "Default true", False), morphs=("boolean", "Default true", False),
         materials=("boolean", "Default true", False), textures=("boolean", "Copy textures too (default true)", False),
         whole_scene=("boolean", "Every mesh of the scene (default false)", False))
def _pmx(box, joints=True, morphs=True, materials=True, textures=True, whole_scene=False):
    from ..mmd_studio.maya_bridge import export_maya_to_pmx
    path = _ask_file(box, "PMX", "PMX (*.pmx)", True)
    if not whole_scene:
        from . import check
        cmds.select(check.meshes(character.scan_joints()), replace=True)
    export_maya_to_pmx(path, scale=1.0, include_joints=joints, include_morphs=morphs, include_materials=materials,
                       copy_textures=textures, export_all=whole_scene)
    return {"file": os.path.basename(path)}


# -- Motion -----------------------------------------------------------------------------------------
@feature("mocap.export", "Motion Capture", "모캡용 FBX 내보내기", "Export for RGBMoCap", "The user chooses the file.",
         r"(?:모캡|모션\s*캡처|rgbmocap).{0,10}(?:내보|익스포트|export)")
def _mocap_out(box):
    from .. import mocap
    path = _ask_file(box, "RGBMoCap", "FBX (*.fbx)", True)
    done = mocap.export_character(path, progress=box.progress)
    return {"file": os.path.basename(path), "added": done["added"]}


@feature("mocap.apply", "Motion Capture", "모캡을 컨트롤러에 적용", "Motion onto the controls", "Motion from an FBX file the user chooses.",
         r"(?:모캡|모션\s*캡처|모션|motion).{0,14}(?:적용|입혀|넣|불러|apply)", start=("integer", "First frame (default 1)", False),
         fingers=("boolean", "Default true", False))
def _mocap_in(box, start=1, fingers=True):
    from .. import mocap
    path = _ask_file(box, "Motion FBX", "FBX (*.fbx)")
    done = mocap.apply(path, start=start, fingers=fingers, progress=box.progress)
    return {k: done[k] for k in ("controls", "first", "last", "missing")}


@feature("export.program", "Blender · Unreal", "블렌더 · 언리얼로 내보내기", "Send to Blender or Unreal",
         "The animated character with materials, for rendering. alembic keeps free stretch exactly, fbx keeps bones. The folder and "
         "the Unreal project are those of the page Blender · Unreal.",
         r"(?:블[렌랜]더|언리얼|\bblender|\bunreal|\bue\s?5).{0,20}(?:내보|보내|넘겨|옮겨|익스포트|export|send)|"
         r"(?:export|send).{0,30}(?:blender|unreal|\bue\s?5)",
         program=({"type": "string", "enum": ["blender", "unreal"]}, "", True),
         file=({"type": "string", "enum": ["fbx", "alembic"]}, "Default: alembic with free stretch, else fbx", False))
def _program(box, program, file=None):
    from .. import render_export, settings
    kept = settings.get("export") or {}
    if file is None:
        file = "alembic" if render_export.has_stretch() else "fbx"
    done = render_export.export(program, kept.get("folder") or render_export.suggested_folder(),
                                shape="exact" if file == "alembic" else "bones", size=render_export.life_size(render_export.height()),
                                project=kept.get("project") or None, progress=box.progress)
    return {"folder": done["folder"], "opens_in": os.path.basename(done["result"] or ""), "frames": done["frames"], "file": file,
            "warnings": [w[:200] for w in done["warnings"]]}


OVERLAP = {"hair": "hair", "bangs": "hair", "skirt": "skirt", "cloth": "skirt", "sleeve": "skirt", "cape": "skirt",
           "ribbon": "skirt", "belt": "skirt", "ear": "ear", "tail": "tail", "accessory": "charm", "flesh": "flesh"}


def chain_tops(nodes):
    """The first bone or control of every chain in `nodes`."""
    inside = set(nodes)
    out = []
    for n in nodes:
        up = n.rpartition("|")[0]
        while up and up not in inside:
            up = up.rpartition("|")[0]
        if not up:
            out.append(n)
    return out


def part_chains(parts, side=""):
    """Tops of the chains of these parts: their controls when they have some, else the bones."""
    return chain_tops(part_fk.controls_of(parts, side) or part_fk.joints_of(parts, side))


@feature("overlap", "Overlap", "오버랩 애니메이션", "Overlap", "Hair, clothes, tail or ears swing after the animated body, on a new animation "
         "layer. The character has to be animated.", on="any", strength=(num(0, 100), "Default 50", False),
         loop=("boolean", "The end fits the start", False), style=(num(0, 100), "0 realistic, 100 cartoon", False),
         bounce=(num(0, 100), "", False), softness=(num(0, 100), "", False), weight=(num(0, 100), "", False),
         physics=("boolean", "Default true", False), first=("integer", "First frame", False), last=("integer", "Last frame", False))
def _overlap(box, found, loop=False, first=None, last=None, **use):
    from ..motion_ot import bridge
    kinds = {OVERLAP.get(k, "other") for k in box.asked_parts} or {"other"}
    a, b = bridge.play_range()
    box.options.update(chains_known=True, local_range=(a if first is None else first, b if last is None else last),
                       local_chain=cmds.ls(chain_tops(found), uuid=True))
    use = {k: float(v) if not isinstance(v, bool) else v for k, v in use.items()}
    return bridge.apply_motion(box, part=kinds.pop() if len(kinds) == 1 else "other", loop="on" if loop else "auto", **use)


# -- the window -------------------------------------------------------------------------------------
PAGES = {"import": "Import", "bones": "Bone Names", "fk": "FK Controls", "quick": "Quick Menu", "limbs": "Arms & Legs",
         "spine": "Spine & Head", "stretch": "Squash & Stretch", "face": "Face", "library": "Control Library", "mirror": "Mirror",
         "style": "Control Style", "organize": "Organize", "picker": "Picker", "overlap": "Overlap", "mocap": "Motion Capture",
         "export": "Blender · Unreal"}


@feature("picker.make", "Picker", "피커 만들기", "Make the picker", "Buttons for all controls of the character, placed by the built-in picker AI.",
         r"피커.{0,10}(?:만들|생성|추가|자동)|(?:make|create|build).{0,8}picker")
def _picker(box):
    make = box.options.get("make_picker")
    if not make:
        raise ToolError("The picker needs the BONE2CTRL window.")
    done = make(box.uuid)
    if not done["buttons"]:
        raise ToolError(str(done["message"])[:400])
    return {"buttons": done["buttons"], "message": str(done["message"])[:300]}


@feature("open_page", "Window", "메뉴 열기", "Open a page", "Shows a page of BONE2CTRL to the user when the run is over.",
         r"(?:메뉴|페이지|탭|창).{0,6}(?:열|이동|보여)|open.{0,14}(?:page|menu)",
         page=({"type": "string", "enum": list(PAGES)}, "", True))
def _open(box, page):
    box.options["open_page"] = page


# -- for the AIs ------------------------------------------------------------------------------------
def listing(page="", words=""):
    """The catalog for an AI. All pages at once would be long, so without a page it is names and titles only."""
    rows = [r for r in ROWS if (not page or r["page"] == page) and all(
        w in " ".join((r["name"], r["en"], r["ko"], r["text"])).lower() for w in words.lower().split())]
    if not page and not words:
        pages = {}
        for r in rows:
            pages.setdefault(r["page"], []).append("{}: {}".format(r["name"], r["en"]))
        return {"pages": pages, "next": "Call list_features again with a page or words to see the arguments."}
    out = []
    for r in rows:
        row = {"name": r["name"], "what": (r["en"] + ". " + r["text"]).strip()}
        args = {}
        for key, rule in r["schema"]["properties"].items():
            if key in TARGETS and r["on"]:
                continue
            kind = "/".join(rule["enum"]) if "enum" in rule else rule["type"]
            if rule["type"] == "array":
                item = rule["items"]
                kind = "list of " + ("/".join(item["enum"]) if "enum" in item else
                                     "{" + ", ".join(item["properties"]) + "}" if "properties" in item else item["type"])
            if "minimum" in rule:
                kind += " {:g}..{:g}".format(rule["minimum"], rule["maximum"])
            args[key] = (kind + (" (needed)" if key in r["schema"]["required"] else "") + ". " + rule["description"]).strip()
        if args:
            row["arguments"] = args
        if r["on"]:
            row["works_on"] = {"joints": "bones", "controls": "controls"}.get(r["on"], "bones or controls") + (
                ": give nodes (names) or parts (and side); without them the user's selection")
        if r["removes"]:
            row["only_when_asked"] = True
        out.append(row)
    if not out:
        raise ToolError("Nothing found. Pages: " + ", ".join(dict.fromkeys(r["page"] for r in ROWS)))
    return {"features": out, "parts": list(part_fk.CHOICES)}
