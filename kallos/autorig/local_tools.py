# -*- coding: utf-8 -*-
"""Private Maya operations. No change to the CLI or HTTP tool registry."""
import json
import math
import re
from maya import cmds
from .. import character, orient_fk, part_fk, styler, limb_rig, bone_renamer
from . import local_names
from . import local_paths
from . import tools, check


def _selected(box, factor, **look):
    ids = box.options.get("local_joints") or []
    with box.scope():
        own = set(character.scan_joints())
        targets = cmds.ls(ids, long=True, type="joint") or [] if ids else []
        if not targets or len(targets) != len(ids) or not own.issuperset(targets):
            raise tools.ToolError("Select joints of this character only.")
        if character.animated(targets) or any(cmds.referenceQuery(j, isNodeReferenced=True) for j in targets):
            raise tools.ToolError("Animated or referenced joints cannot be changed here.")
        tools.quiet_select(targets)
        from . import features
        look.setdefault("shape", features.part_fk.usual_shape(targets))
        return orient_fk.create_controls(hierarchy=look.pop("children", False), **features.look_args(size=factor, **look))


def _resize(box, factor, color=False):
    with box.scope():
        rigs = character.rigs_of(character.scan_joints())
        if len(rigs) != 1:
            raise tools.ToolError("Choose one character with a body rig.")
        controls = check._controls(cmds.ls(rigs[0], long=True)[0])
        if color:  # hair and clothes as well
            controls = list(dict.fromkeys(list(controls) + [c for c in cmds.ls(part_fk.controls_of(), long=True)]))
        if not color:
            controls = [c for c in controls if not any(cmds.listConnections(s+".create",s=True,d=False)
                        for s in styler._editable_curve_shapes(c))]
        if not controls:
            raise tools.ToolError("No editable body controls.")
        cmds.select(controls, replace=True)
        if color:
            return {"colored": styler.auto_color_by_side(scope="selected")}
        return {"resized": styler.scale_controller_cvs(factor, scope="selected"), "factor": factor}


def _switch(box, arms_ik=None, legs_ik=None):
    targets = {"arm":arms_ik,"leg":legs_ik}
    with box.scope():
        rigs = character.rigs_of(character.scan_joints())
        if len(rigs) != 1:
            raise tools.ToolError("Choose one body rig.")
        rig = cmds.ls(rigs[0],long=True)[0]
        controls = check._controls(rig)
        if not controls or cmds.keyframe(controls,q=True,keyframeCount=True) or cmds.autoKeyframe(q=True,state=True):
            raise tools.ToolError("Turn off auto key. Animated controls are protected.")
        if not cmds.undoInfo(q=True,state=True):
            raise tools.ToolError("Enable Maya Undo before matching a pose.")
        joints = character.scan_joints()
        before = check.matrices(joints)
        height = max(1e-5, check._height(joints))

        def error():
            now = check.matrices(joints)
            return max(max(abs(m[i]-now[j][i]) / (height if i >= 12 else 20.0)
                           for i in (0,1,2,4,5,6,8,9,10,12,13,14)) for j,m in before.items())

        found, todo = set(), []
        for sw in limb_rig.list_fkik_switches():
            target = targets.get(sw["kind"])
            if target is None or not sw["node"].startswith(rig+"|"):
                continue
            found.add(sw["kind"])
            plug = sw["node"]+".FK_IK_Blend"
            if sw["blend"] not in (0.0,1.0) or not cmds.getAttr(plug,settable=True):
                raise tools.ToolError("A switch is locked or blended.")
            if sw["blend"] != float(target):
                todo.append((sw["node"],target))
        if any(v is not None and k not in found for k,v in targets.items()):
            raise tools.ToolError("Requested limb switches were not found.")
        # At rest the two solvers are often already aligned. Avoid changing any control then.
        for node,target in todo:
            limb_rig.set_fkik_blend(node,float(target))
        drift = error()
        if drift > 1e-5:
            for node,target in todo:
                limb_rig.set_fkik_blend(node,float(not target))
            for node,target in todo:
                if target:
                    limb_rig.snap_ik_to_fk(node)
                else:
                    limb_rig.snap_fk_to_ik(node)
            drift = error()
        if drift > 0.0005:
            raise tools.ToolError("IK/FK matching exceeded pose tolerance.")
        return {"switched":len(todo), "relative_error":drift}


def _picked_records(box):
    ids = box.options.get("local_joints") or []
    if not ids or len(ids)>3000:
        raise tools.ToolError("Select the joints to translate.")
    if character.rigs_of(character.scan_joints()):
        raise tools.ToolError("Rename before building a body rig.")
    nodes = set(cmds.ls(ids,long=True,type="joint") or [])
    records, standard = tools._bones(box)
    chosen = [r for r in records if r["long"] in nodes]
    if len(chosen)!=len(ids):
        raise tools.ToolError("The selected joints must belong to the current character.")
    leaves = [r["maya_name"] for r in records]
    if any(leaves.count(r["maya_name"]) != 1 for r in chosen):
        raise tools.ToolError("Duplicate joint paths. Select uniquely named bones.")
    return chosen, standard, set(leaves)


def _picked_labels(box):
    with box.scope():
        rows, standard, _ = _picked_records(box)
        labels = [local_names.parts(r["namae"] or r["short_name"])[0] for r in rows
                  if r["maya_name"] not in standard]
        return {"count":len(rows), "words":sorted(set(labels)-{""})}


def _picked_translate(box, words):
    with box.scope():
        rows, standard, used = _picked_records(box)
        lookup = {x["word"]:x["english"] for x in words if tools.NAME.fullmatch(x["english"])}
        mapping = {}
        for r in rows:
            old = r["maya_name"]
            word, numbers, side = local_names.parts(r["namae"] or r["short_name"])
            target = standard.get(old)
            if not target and word in lookup:
                target = lookup[word] + numbers + side
            if not target or target==old or not tools.NAME.fullmatch(target):
                continue
            if target in used:
                continue
            mapping[old] = target
            used.add(target)
        n = bone_renamer.apply_bone_mapping(mapping,rename_matching_controls=False)["renamed_joints"] if mapping else 0
        return {"renamed":n, "unchanged":len(rows)-n}


def overlap_targets(ids, part):
    from ..motion_ot.bridge import resolve
    return resolve(ids, part)


def _overlap(box, **flags):
    from ..motion_ot.bridge import apply_motion
    return apply_motion(box, **flags)


_PICKING = re.compile(r"\W*(?:select|hilite|pickWalk|selectMode|SelectTool)\b", re.I)


def _undo_request(box):
    """Takes back all steps of an earlier request, as long as nothing but selecting was done since."""
    done = []
    for chunk in reversed(box.options.get("local_undo") or []):
        if chunk.endswith(": import_model"):
            break  # the character stays
        passed = 0
        while cmds.undoInfo(q=True, undoName=True) != chunk:
            if passed > 40 or not _PICKING.match(cmds.undoInfo(q=True, undoName=True) or ""):
                for _i in range(passed):
                    cmds.redo()
                if done:
                    return {"undone": done, "all": False}
                raise tools.ToolError("Something else was changed since then, so it stays.")
            cmds.undo()
            passed += 1
        cmds.undo()
        done.append(chunk.split(": ")[-1])
    if not done:
        raise tools.ToolError("Nothing to take back.")
    box.detection = box.checked = None
    return {"undone": done, "all": True}


EXTRA = {n: dict(name=n, stage="rig", changes=True, fn=f)
         for n, f in (("selected_fk", _selected), ("resize_controls", _resize),
                      ("color_controls", _resize), ("switch_limbs", _switch))}


EXTRA["local_overlap"] = dict(name="local_overlap",stage="other",changes=True,fn=_overlap)
EXTRA["picked_labels"] = dict(name="picked_labels",stage="names",changes=False,fn=_picked_labels)
EXTRA["picked_translate"] = dict(name="picked_translate",stage="names",changes=True,fn=_picked_translate)


EXTRA["undo_request"] = dict(name="undo_request",stage="other",changes=True,fn=_undo_request)


class LocalBox(tools.Toolbox):
    # Separate allowlist. New external-provider tools do not become local capabilities implicitly.
    SHARED = frozenset(("scene_status", "import_model", "check_textures", "list_bones",
                        "translate_bones", "clean_duplicate_bones", "detect_rig", "build_rig",
                        "list_morphs", "build_face", "organize", "check_rig", "repair",
                        "diagnose_parts", "add_part_fk", "run_feature"))

    def spec(self, name):
        return tools.find_spec(name) if name in self.SHARED else EXTRA.get(name)

    def run(self, name, args):
        if not self.spec(name):
            return "Unsupported local action.", True
        if name == "repair" and args != {"kind": "mesh_follow"}:
            return "Unsupported local repair.", True
        if name == "import_model" and (not self.options.get("file") or args.get("path") != self.options["file"]):
            return "Choose the model file in AI Assistance.", True
        if name in ("check_textures", "check_rig", "repair", "import_model"):
            try:
                local_paths.check_scene_textures(self.options["import"].get("roots"))
            except (TypeError, ValueError, RuntimeError) as exc:
                return str(exc)[:300], True
        if name == "build_rig":
            # The preview explicitly distinguishes "keep names" from translation.
            self.asked_names = True
        if name not in EXTRA:
            depth = len(self.chunks)
            text, failed = super(LocalBox, self).run(name, args)
            if failed and name in ("add_part_fk", "run_feature") and len(self.chunks) > depth and \
                    cmds.undoInfo(q=True, undoName=True) == self.chunks[-1]:
                cmds.undo()
                self.chunks.pop()
            return text, failed
        if name == "undo_request":  # outside of an undo step of its own
            try:
                return json.dumps(_undo_request(self)), False
            except tools.ToolError as exc:
                return str(exc), True
        depth = len(self.chunks)
        try:
            if name in ("picked_labels","picked_translate","local_overlap"):
                return json.dumps(self._call(EXTRA[name],args)),False
            if name == "switch_limbs":
                if not args or any(k not in ("arms_ik","legs_ik") or type(v) is not bool for k,v in args.items()):
                    raise ValueError("Invalid limb switch")
                return json.dumps(self._call(EXTRA[name], args)), False
            if name == "color_controls":
                return json.dumps(self._call(EXTRA[name], {"factor":1.0,"color":True})), False
            factor = float(args["factor"])
            if not math.isfinite(factor) or not 0.1 <= factor <= 5.0:
                raise ValueError("Invalid scale")
            return json.dumps(self._call(EXTRA[name], dict(args, factor=factor))), False
        except Exception as exc:
            if len(self.chunks)>depth and cmds.undoInfo(q=True,undoName=True)==self.chunks[-1]:
                cmds.undo()
                self.chunks.pop()
            return str(exc)[:600], True
