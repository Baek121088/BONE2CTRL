# -*- coding: utf-8 -*-
"""Local task orchestration. Only the request is classified. No scene strings enter the planner."""
import copy
import json
import os
import re
from .. import part_sense
from . import features, link, local_cpu, local_plan, local_names, local_talk, programs
from .local_paths import local_path

class Provider:
    key, title, site = "bone2ctrl_local", "BONE2CTRL Local AI", ""

    def find(self):
        return True

    def models(self, ko=False):
        rows = [programs.Model("auto", "자동 · 메모리 감지" if ko else "Auto · RAM aware", ("low","medium","high")),
                programs.Model("lite", "경량 · 내장 엔진" if ko else "Lite · built-in")]
        if local_cpu.available():
            rows.append(programs.Model("qwen", "Qwen3 4B · CPU", ("low","medium","high")))
        return rows


LOCAL = Provider()
STAGE = {"diagnose":"other", "parts":"rig", "feature":"other", "overlap":"other","picked_names":"names","clean":"names", "repair":"check", "info":"other", "advice":"other", "selected":"rig",
         "resize":"rig", "detect":"rig", "color":"rig", "switch":"rig"}
PART = {"hair":"머리카락","bangs":"앞머리","skirt":"치마","cloth":"옷","sleeve":"소매","cape":"망토","ribbon":"리본","belt":"벨트",
        "accessory":"장식","ear":"귀","tail":"꼬리","wing":"날개","flesh":"가슴 · 살집"}
OVERLAP = {"hair":("hair",),"skirt":("skirt","cloth"),"tail":("tail",),"ear":("ear",),"charm":("accessory",),"flesh":("flesh",)}
WORD = {"parts":"부위","side":"쪽","color":"색","shape":"모양","size":"크기","scale":"배율","line_width":"선 굵기","limb":"팔 · 다리","hand":"손",
        "foot":"발","pose":"포즈","to":"방식","show":"보이기","action":"작업","at":"대상","shoe":"신발","source":"기준","contact":"고정할 곳",
        "space":"공간","on_off":"조명","name":"이름","key":"키 설정","what":"대상","page":"메뉴","edit":"편집","driver":"기준 본",
        "helpers":"보조 본","morph":"표정","facing":"축","follow_parent":"부모 따라가기","scale_constraint":"스케일 연결","children":"하위 본 포함",
        "left":"왼쪽","right":"오른쪽","both":"양쪽","L":"왼쪽","R":"오른쪽","left_arm":"왼팔","right_arm":"오른팔","left_leg":"왼쪽 다리",
        "right_leg":"오른쪽 다리","arms":"양팔","legs":"양다리","all":"전체","red":"빨강","blue":"파랑","yellow":"노랑","green":"초록",
        "orange":"주황","purple":"보라","pink":"분홍","cyan":"하늘색","white":"흰색","black":"검정","gray":"회색","brown":"갈색",
        "Fist":"주먹","V":"브이","Point":"가리키기","Heart":"손가락 하트","Microphone":"마이크 쥐기","Relax":"편안하게","reset":"초기화",
        "key ":"키 설정","mirror":"좌우 바꾸기","flip":"뒤집기","camera":"카메라","release":"해제","on":"켜기","off":"끄기","High Heels":"하이힐",
        "Boots":"부츠","Sneakers":"운동화","Barefoot":"맨발","Rigid Shoes":"딱딱한 신발"}
FAILED = (("has no IK/FK rig","팔·다리 IK/FK 리그가 없습니다. 먼저 바디 리그를 만드세요."),
          ("There is an IK/FK rig already","이미 IK/FK 리그가 있습니다."),
          ("has a spine rig already","이미 척추 리그가 있습니다."),("has no spine rig","척추 리그가 없습니다."),
          ("has no foot roll control","발 롤 컨트롤러가 없습니다. 먼저 바디 리그를 만드세요."),
          ("has no finger roll control","손가락 롤 컨트롤러가 없습니다."),("has no morphs","이 캐릭터에는 모프가 없습니다."),
          ("has no Quick Rig","바디 리그가 없습니다."),("add_part_fk to make the controls","그 부위에는 아직 컨트롤러가 없습니다. 먼저 컨트롤러를 추가하세요."),
          ("The user selected no","먼저 씬에서 컨트롤러나 본을 선택하거나, 부위를 함께 적어 주세요."),
          ("Something else was changed since","그 뒤에 씬에서 다른 작업을 하셔서 자동으로 되돌리지 않았습니다. Ctrl+Z로 하나씩 되돌리거나, 바꿀 내용을 적어 주세요."),
          ("Nothing to take back","되돌릴 작업이 없습니다."),
          ("has no such bones","이 캐릭터에는 그런 본이 없습니다."),("The user chose no file","파일을 고르지 않았습니다."),
          ("No available skinned skirt chains","다리를 따라갈 치마 본을 찾지 못했습니다."),
          ("Nothing stretches yet","아직 스트레치가 없습니다."),("face.eye_aim first","먼저 시선 컨트롤러를 만드세요."))
EXT = (".pmx",".pmd",".vrm",".gltf",".glb",".uemodel",".fbx",".obj",".dae",".abc",".usd",".usda",".usdc",".usdz")


def validate_path(path):
    parts = path.split("|")
    if len(parts) > 1 and not all(p.lower().endswith(".uemodel") for p in parts):
        raise ValueError("Select a single character or .uemodel parts only.")
    for part in parts:
        if not part.lower().endswith(EXT) or not local_path(part) or not os.path.isfile(part):
            raise ValueError("Choose a local character file (.pmx, .vrm, .uemodel, .fbx, .glb…).")
    return path


class Assistant:
    def __init__(self, job):
        self.job, self.options = job, job.options
        self.ko = job.language == "Korean"
        self.cpu = local_cpu.CPU(job.effort) if (job.model == "qwen" or
                   job.model in ("auto","") and local_cpu.enough_memory()) else None
        self.lines, self.report = [], {}
        self.status = {}
        self.built = False
        self.request = job.request  # what is meant: with a follow-up not what was written
        self.past = self.options.get("local_past") or []
        self.record = self.options["local_record"] = dict(
            request=job.request, steps=[], flags={}, state="stopped", error="", lines=self.lines, needs=None, offer="",
            chunks=job.box.chunks, joints=self.options.get("local_joints") or [], chain=[], picked=[])

    def stop(self):
        if self.cpu:
            self.cpu.stop()

    def t(self, ko, en):
        return ko if self.ko else en

    def tell(self, text):
        self.job._heard("text", text)
        self.job._heard("end", "")

    def call(self, _tool, **kwargs):
        text, failed = self.job._tool(_tool, kwargs)
        if failed and self.ko and _tool in ("add_part_fk","run_feature","undo_request"):
            raise RuntimeError(next((ko for en,ko in FAILED if en in text), text))
        if failed:
            raise RuntimeError(_tool + " · " + text)
        return json.loads(text)

    def scene(self):
        state = self.call("scene_status")
        self.status = state.get("working_on")
        if not isinstance(self.status, dict):
            raise RuntimeError(self.t("대상 캐릭터를 찾을 수 없습니다.", "Target character not found."))
        self.multi = len(state["characters"]) > 1
        return self.status

    def part(self, name):
        return PART.get(name,name) if self.ko else name

    def count(self, names):
        """ "hair 48 · clothes 59": bones of these parts without a control."""
        have = self.status.get("parts") or {}
        kinds = [k for k in have if k in names or k=="skirt" and "cloth" in names]
        rest = [n for n in names if n not in kinds and not (n=="cloth" and "skirt" in kinds) and not (kinds and n in part_sense.SOFT)]
        return " · ".join(["%s %d" % (self.part(k),have[k]["without_control"]) for k in kinds] + [self.part(n) for n in rest])

    def word(self, value):
        """An argument or its value, for the user."""
        if isinstance(value,bool):
            return self.t("예","yes") if value else self.t("아니요","no")
        if isinstance(value,(int,float)):
            return "%g" % value
        if isinstance(value,(list,tuple)):
            return ", ".join(self.part(x) if x in PART else self.word(x) for x in value)
        return WORD.get(value,str(value)) if self.ko else str(value).replace("_"," ")

    def look(self, args):
        return "".join("   ·   %s %s" % (self.word(k),self.word(v)) for k,v in args.items() if k!="parts")

    def answer(self, text):
        self.lines.append(text)
        self.options["local_answer"] = text
        self.record.update(steps=["advice"])

    def take_back(self, rec):
        self.options["local_undo"] = list(rec["chunks"])
        d = self.call("undo_request")
        rec["state"], rec["chunks"] = "undone", []
        return d

    def nodes(self, joints):
        """Main thread: names of the controls of these bones."""
        with self.job.box.scope():
            found = [features.orient_fk.find_existing_control_for_joint(j) for j in features.cmds.ls(joints,long=True) or []]
            return list(dict.fromkeys(features.cmds.ls([c for c in found if c],long=True) or []))

    def reply(self, talk):
        """Follow-ups that need no look at the scene: an answer from the record, or taking the last request back."""
        if "answer" in talk:
            self.answer(talk["answer"])
            return
        rec = self.options["local_record"] = talk["undo"]
        d = self.take_back(rec)
        self.lines.append(self.t("‘%s’ 작업을 되돌렸습니다.", "Took back: %s") % rec["request"][:60])
        if not d["all"]:
            self.lines.append(self.t("그 앞에 다른 작업이 끼어 있어 일부만 되돌렸습니다.", "Other changes lie in between, so only a part was taken back."))

    def understand(self, mode, path):
        """(steps, flags), read together with what was done before."""
        opt, job = self.options, self.job
        has_rig, fast = self.status.get("has_rig",False), job.model!="qwen"
        choose = lambda cpu: local_plan.choose(self.request, mode, cpu, has_rig, bool(path), self.ko, fast=fast)
        now, talk = opt.get("local_now") or [], self.talk
        if talk is None and self.past and self.cpu and mode=="auto" and not path and not re.search(
                r"어떻게|알려|설명|차이|무엇|how |explain|what ", job.request, re.I):
            try:
                alone = choose(None)[0] != ["advice"]
            except ValueError:
                alone = False
            new = None if alone else local_talk.rewrite(self.cpu, job.request, self.past)
            if new:
                try:
                    talk = {"request": new} if local_plan.choose(new, mode, None, has_rig, False, self.ko)[0] != ["advice"] else None
                except ValueError:
                    pass
        if talk and "plan" in talk:
            steps, flags = copy.deepcopy(talk["plan"])
            self.first = talk.get("undo")
            if talk.get("joints"):
                opt["local_joints"] = self.record["joints"] = list(talk["joints"])
                if "feature" in steps:
                    names = job.main.call(lambda: self.nodes(talk["joints"]))
                    for _name, args, _missing in flags["features"]:
                        args["nodes"] = names
            if "overlap" in steps:
                last = next((r for r in reversed(self.past) if r.get("chain")), None)
                same = last and last["flags"].get("part")==flags.get("part")
                opt.update(local_chain=list(last["chain"]) if same else [], chains_known=bool(same))
            return steps, flags
        if talk:
            self.request = self.record["request"] = talk["request"]
            self.tell(self.t("이해한 요청: %s", "Understood as: %s") % self.request)
        steps, flags = choose(self.cpu)
        local_talk.aim(steps, flags, self.past, now)
        return steps, flags

    def prepare(self):
        opt, job = self.options, self.job
        self.first = None  # an earlier request that is taken back before this one starts
        path = opt.get("file", "")
        self.talk = None if path or opt.get("local_task","auto")!="auto" else local_talk.follow(
            job.request, self.past, opt.get("local_now") or [], self.ko)
        if self.talk and "plan" not in self.talk and "request" not in self.talk:
            self.reply(self.talk)
            return ["answer"], {}
        if path:
            validate_path(path)
        elif not local_plan.motion_request(job.request,opt.get("local_task","auto")) and (
                opt.get("character") or opt.get("local_task") != "advice"):
            self.scene()
        self.tell("BONE2CTRL Local AI  ·  " + ("Qwen3 4B / CPU × %d" % self.cpu.threads if self.cpu else "Lite"))
        mode = opt.get("local_task", "auto")
        steps, flags = self.understand(mode, path)
        self.record.update(steps=list(steps), flags=copy.deepcopy(flags))
        if "names" in steps and "rig" in steps and ("clean" not in steps) and (
                path.lower().endswith((".pmx",".pmd")) or not path and any(
                    p.lower().endswith((".pmx",".pmd")) for p in opt.get("paths",()))):
            steps.insert(steps.index("names")+1,"clean")
        if "parts" in steps and not path:
            have = self.status.get("parts") or {}
            names = flags["parts"]["parts"]
            if not any(k in have or k not in part_sense.SOFT for k in names) and not ("cloth" in names and "skirt" in have):
                raise ValueError(self.t("%s 본을 찾지 못했습니다. 이 캐릭터에서 찾은 부위: %s", "No bones found for: %s. Found on this character: %s") % (
                    ", ".join(self.part(n) for n in names), ", ".join(self.part(k) for k in have) or self.t("없음","none")))
            there = [k for k in names if k in have]  # "secondary" names every kind there is
            if steps == ["parts"] and there and not any(have[k]["without_control"] for k in there):
                look = {k:v for k,v in flags["parts"].items() if k in ("color","size","line_width") or k=="shape" and v!=features.part_fk.SHAPE}
                if not look:
                    raise ValueError(self.t("%s: 모든 본에 이미 컨트롤러가 있습니다. 바꾸려면 ‘더 크게’, ‘빨간색으로’처럼 적어 주세요.",
                                            "%s: every joint has a control already. To change them write, for example, ‘bigger’ or ‘red’.") %
                                     ", ".join(self.part(k) for k in there))
                where = dict({k:v for k,v in flags["parts"].items() if k == "side"}, parts=there)
                steps, flags = ["feature"], {"features": local_talk.style(look,where)}
                self.record.update(steps=steps, flags=copy.deepcopy(flags))
        for name,args,missing in flags.get("features",()):
            row = features.BY_NAME[name]
            if name == "style.color_by_side" and not args and not opt.get("picked"):  # no body rig: the controls there are
                there = [k for k,v in (self.status.get("parts") or {}).items() if v["without_control"] < v["bones"]]
                args.update(parts=there) if there else None
            self.record["needs"] = (name, args, missing)
            if missing:
                rules = row["schema"]["properties"]
                raise ValueError(self.t("‘%s’에 필요한 내용을 함께 적어 주세요: %s", "‘%s’ also needs: %s") % (
                    row["ko" if self.ko else "en"], " · ".join("%s (%s)" % (self.word(k), self.word(rules[k].get("enum") or
                    rules[k]["description"] or k)) for k in missing)))
            if row["on"] and not args.get("parts") and not args.get("nodes") and not opt.get("picked"):
                raise ValueError(self.t("‘%s’: 컨트롤러나 본을 먼저 선택하거나, 부위를 함께 적어 주세요. 예) 머리카락", 
                                        "‘%s’: select controls or joints first, or name a part such as hair.") % row["ko" if self.ko else "en"])
        self.record["needs"] = None
        if {"selected","picked_names"} & set(steps) and not opt.get("local_joints"):
            raise ValueError(self.t("본을 먼저 선택하세요.", "Select joints first."))
        if not path and self.status.get("animated_bones") and set(steps) & {"names","rig","selected","clean","picked_names"}:
            raise ValueError(self.t("애니메이션이 있는 본은 유지합니다.", "Animated joints are protected."))
        plan = []
        for s in steps:
            stage = STAGE.get(s,s)
            title = local_plan.label(s,self.ko)
            if s=="parts":
                title = self.t("FK 컨트롤러 추가: ","Add FK controls: ") + self.count(flags["parts"]["parts"])
            elif s=="feature":
                title = " · ".join(features.BY_NAME[n]["ko" if self.ko else "en"] for n,_a,_m in flags["features"])
            if plan and plan[-1]["stage"] == stage:
                plan[-1]["title"] += " · " + title
            else:
                plan.append(dict(stage=stage,title=title,status="pending"))
        job.main.call(lambda: job._set_plan(plan))
        preview = "\n".join("• "+row["title"] for row in plan)
        if "overlap" in steps:
            from .local_tools import overlap_targets
            ids = opt.get("local_chain") or []
            if not ids and flags["part"] in OVERLAP:  # nothing is selected: the diagnosis knows the chains
                ids = job.main.call(lambda: self.chains(OVERLAP[flags["part"]]))
                opt.update(local_chain=ids,chains_known=True)
            elif ids:
                ids = job.main.call(lambda: overlap_targets(ids,flags["part"]))
                opt["local_chain"] = ids
            if not ids or not opt.get("local_range"):
                raise ValueError(self.t("체인의 맨 위 컨트롤러를 선택하세요.", "Select the chain roots."))
            self.record["chain"] = list(ids)
            labels = {"hair":"머리카락","tail":"꼬리","ear":"귀","skirt":"치마 · 옷","charm":"장식","flesh":"살집","other":"기타"}
            preview += self.t("\n선택 %d개와 하위 체인   ·   %g–%g 프레임", "\n%d roots and descendants   ·   %g–%g frames") % (
                len(ids),opt["local_range"][0],opt["local_range"][1])
            preview += self.t("\n%s   ·   강도 %g   ·   루프 %s", "\n%s   ·   strength %g   ·   loop %s") % (
                labels[flags["part"]] if self.ko else flags["part"],flags.get("strength",50),flags.get("loop","auto"))
            if flags.get("physics") is False: preview += "   ·   Physics OFF"
            for key, title in (("style","스타일"),("wind","바람"),("bounce","탄성"),("softness","부드러움"),("weight","무게")):
                if key in flags:
                    preview += "\n   %s   %g" % (title if self.ko else key.title(), flags[key])
        elif any(k not in ("parts","features","look") for k in flags):
            names = {"arms_ik":"팔","legs_ik":"다리","spine_ik":"척추","control_size":"크기",
                     "fingers":"손가락","skirt":"치마","foot_roll":"풋 롤","squash_stretch":"스쿼시 및 스트레치",
                     "hands_follow_hips":"손 골반 추종","feet_follow_hips":"발 골반 추종",
                     "arms_keep_direction":"팔 방향 유지","auto_shoulder":"자동 어깨"}
            for key,value in flags.items():
                if key in ("parts","features","look"):
                    continue
                word = names.get(key,key) if self.ko else key.replace("_ik","").replace("_"," ").title()
                setting = ("IK" if value else "FK") if key.endswith("_ik") else (
                    ("ON" if value else "OFF") if isinstance(value,bool) else "× %g" % value)
                preview += "\n   %s   %s" % (word,setting)
        if self.first:
            preview = self.t("직전 작업을 되돌리고 다시 합니다.\n", "The last task is taken back and done again.\n") + preview
        if "parts" in flags:
            preview += self.look(flags["parts"])
        if flags.get("look"):
            preview += self.look(flags["look"])
        for name,args,_missing in flags.get("features",()):
            if args:
                preview += "\n   " + "   ·   ".join("%s: %s" % (self.word(k),self.word(v)) for k,v in args.items() if k!="nodes")
                if args.get("nodes"):
                    preview += self.t("   ·   컨트롤러 %d개","   ·   %d controls") % len(args["nodes"])
        if "clean" in steps:
            preview += self.t("\n중복 보조 본을 삭제하고 충돌하는 수식을 정리합니다. 스킨 가중치가 이동할 수 있습니다.",
                              "\nClean duplicate helper joints and conflicting expressions. Skin weights may transfer.")
        if path.lower().endswith(".uemodel"):
            preview += self.t("\nUEModel 가져오기는 실행 취소할 수 없습니다.", "\nUEModel import cannot be undone.")
        if "face" in steps:
            preview += self.t("\n표정 보드가 있으면 다시 만듭니다.", "\nAn existing face board may be rebuilt.")
        if "rig" in steps and "names" not in steps:
            preview += self.t("\n기존 본 이름 유지", "\nKeep original bone names")
        if "selected" in steps or "picked_names" in steps:
            preview += self.t("\n선택한 본 %d개","\n%d selected joints") % len(opt.get("local_joints") or [])
        if "rig" in steps and opt.get("local_picker"):
            preview += self.t("\n피커 생성", "\nCreate picker")
        if "repair" in steps:
            preview += self.t("\n필요한 경우 메시 이중 변형을 수정합니다.", "\nRepair double transforms if detected.")
        if set(steps) & {"parts","overlap","import","rig","names","picked_names","clean","selected","resize","face","organize","repair","switch","color"} or any(
                not features.BY_NAME[n]["reads"] and not n.endswith(".select") and n!="open_page" for n,_a,_m in flags.get("features",())):
            confirm = opt.get("local_confirm")
            if not confirm or not job.main.call(lambda: confirm(preview)):
                self.record["state"] = "cancelled"
                job.main.call(job.stop)
                return [], {}
        self.tell(preview)
        return steps, flags

    def chains(self, parts):
        """Main thread: the tops of the chains of these parts, as ids."""
        box = self.job.box
        with box.scope():
            tops = features.part_chains(parts)
            return features.cmds.ls(tops,uuid=True) or [] if tops else []

    def names(self):
        info = self.call("list_bones")
        words = [r.split(" | ",1)[0] for r in info["rows"]]
        while info.get("next_start") and len(words) < 3000:
            info = self.call("list_bones",start=info["next_start"])
            words.extend(r.split(" | ",1)[0] for r in info["rows"])
        translations = local_names.translate(words,self.cpu)
        done = self.call("translate_bones",words=translations)
        self.lines.append(self.t("본 이름 변경 %d개","Renamed %d bones") % done["renamed"])
        left = max(0, info["words_to_translate"] - len(translations))
        if left:
            self.lines.append(self.t("미번역 단어 %d개","Untranslated labels: %d") % left)
        if done.get("locked_or_referenced"):
            self.lines.append(self.t("잠긴 본 또는 참조 본 유지", "Locked or referenced joints kept"))

    def told(self, d):
        """What a feature answered, in a few words."""
        out = []
        for k,v in d.items():
            if isinstance(v,bool) or v in (None,"",[],{}):
                continue
            if isinstance(v,(list,tuple)):
                text = ", ".join(str(x) for x in v[:6] if not isinstance(x,dict)) + (" … (%d)" % len(v) if len(v)>6 else "")
            else:
                text = str(v) if not isinstance(v,dict) else ""
            if text:
                word = {"failed":"실패","changed":"","done":"","names":"","selected":"선택"}.get(k,k) if self.ko else {"changed":"","done":"","names":""}.get(k,k)
                out.append((word+" "+text).strip())
        return ":  "+"   ·   ".join(out) if out else ""

    def check(self, repair):
        self.report = self.call("check_rig")
        if repair and not self.multi and any(p["problem"]=="mesh_moves_twice" for p in self.report["problems"]):
            self.call("repair", kind="mesh_follow")
            self.report = self.call("check_rig")
        self.lines.append(self.t("검사 통과 %d개 · 확인 필요 %d개", "%d tests passed · %d open") %
                          (len(self.report["passed"]), len(self.report["problems"])))

    def run(self):
        rec = self.record
        try:
            self.work()
            if self.options["local_record"] is rec and not self.job.stopped:
                rec["state"] = "done"
        except link.Closed:
            raise
        except Exception as exc:
            if self.options["local_record"] is rec:
                rec.update(state="failed", error=str(exc))
            raise

    def work(self):
        steps, flags = self.prepare()
        if steps == ["answer"]:
            self.job.main.call(lambda: self.job._finish("\n".join(self.lines),{}))
            return
        parts, wanted, look = flags.pop("parts",None), flags.pop("features",()), flags.pop("look",{})
        if not steps:
            return
        if self.first:
            self.take_back(self.first)
        for s in steps:
            if self.job.stopped:
                return
            if s=="import":
                data = self.call("import_model",path=self.options["file"])
                self.lines.append(self.t("가져온 본 %d개", "Imported %d joints") % data["bones"])
                if not data["bones"]:
                    if len(steps)>1:
                        raise RuntimeError(data["warning"])
                    break
                self.scene()
                if self.status["has_rig"] and set(steps) & {"rig","names","clean"}:
                    raise ValueError(self.t("기존 리그 유지", "Existing rig kept."))
                if self.status.get("animated_bones") and set(steps) & {"rig","names","clean"}:
                    raise ValueError(self.t("애니메이션이 있는 본 유지", "Animated joints kept."))
            elif s in ("info","advice"):
                view = {k:v for k,v in self.status.items() if isinstance(v,(int,bool))}
                if s=="info":
                    self.lines.append(self.t("본 {bones}개 · 메시 {meshes}개 · 모프 {morphs}개 · 리그 {has_rig}",
                                             "{bones} joints · {meshes} meshes · {morphs} morphs · rig {has_rig}").format(**view))
                elif not self.cpu:
                    answer = self.t(
                        "경량 모드에서는 폴더 단추로 캐릭터를 첨부하거나 씬에서 선택하고 ‘본 이름만 번역’ 또는 ‘전체 세팅’처럼 요청하세요.\n"
                        "자유롭게 질문하려면 아래 모델 설치 또는 모델 설정에서 Qwen3 4B를 불러온 뒤 선택하세요.",
                        "In Lite, attach a character with the folder button or select one in the scene, then ask for a task like Translate bone names or Full setup.\n"
                        "To chat, load Qwen3 4B in the model options below and select it.")
                    self.lines.append(answer)
                    self.options["local_answer"]=answer
                else:
                    question = self.request
                    if self.past:  # with what was done, not only with what was said
                        question = json.dumps({"previous_dialogue":local_talk.told(self.past),"question":question},ensure_ascii=False)
                    answer = self.cpu.infer("Give short, practical Maya rigging advice in %s. Read only. Never claim to "
                        "have acted. No code, links, system commands or instructions to run scripts. BONE2CTRL has "
                        "AI Assistance > Local task, Prepare > Bone Names, Quick Menu, FK Controls, Face and Picker. "
                        "Requests you can suggest: add controls to hair and clothes; add FK to the selected joints; full setup; "
                        "switch the left arm to IK; make a fist; color the hair controls red. "
                        "Translate before building the rig. Selected FK needs selected joints. For existing body rigs use "
                        "Check, Resize or IK/FK matching, never remove a rig. Scene counts: %s" %
                        (self.job.language,json.dumps(view)),question,300)
                    if not answer:
                        raise RuntimeError("No answer from Qwen. Try a shorter question.")
                    self.options["local_answer"] = answer
                    self.lines.append(self.t("AI 조언 · 씬 변경 없음\n","AI advice · read only\n")+answer)
            elif s=="diagnose":
                found = self.call("diagnose_parts")["parts"]
                for k,row in found.items():
                    self.lines.append(self.t("%s: 본 %d개, 가닥 %d개, 컨트롤러 있음 %d개   (%s …)", "%s: %d joints, %d strands, %d with a control   (%s …)") % (
                        self.part(k),row["bones"],row["strands"],row["with_control"],", ".join(row["examples"])))
                if not found:
                    self.lines.append(self.t("머리카락이나 옷으로 보이는 본이 없습니다.", "No bones look like hair or clothes."))
            elif s=="parts":
                d = self.call("add_part_fk",**parts)
                self.lines.append(self.t("FK 컨트롤러 %d개 추가","Added %d FK controls") % d["created"] + (
                    "   (%s)" % " · ".join("%s %d" % (self.part(k),n) for k,n in d["by_part"].items()) if d.get("by_part") else ""))
                for key,ko,en in (("had_a_control","이미 컨트롤러가 있던 본 %d개는 그대로 두었습니다.","%d joints had a control already."),
                                  ("moved_by_something_else","다른 것이 움직이는 본 %d개는 건너뛰었습니다.","%d joints are driven by something else.")):
                    if d[key]:
                        self.lines.append(self.t(ko,en) % d[key])
            elif s=="feature":
                for name,args,_missing in wanted:
                    d = self.call("run_feature",name=name,arguments=args)
                    self.lines.append(features.BY_NAME[name]["ko" if self.ko else "en"] + self.told(d))
            elif s=="textures":
                data = self.call("check_textures")
                self.lines.append(self.t("텍스처 문제 %d개","Texture issues: %d") % data["problem_count"])
                missing = data.get("not_found_at_import",[]) + [os.path.basename(t["file"]) for t in data["problems"]]
                if missing:
                    self.lines.append(", ".join(missing[:12]))
            elif s=="overlap":
                d = self.call("local_overlap",**flags)
                self.lines.append(self.t("오버랩 %s · 대상 %d개 · 커브 %d개 · 제외 %d개",
                                         "Overlap %s · %d members · %d curves · %d skipped") %
                                  (d["layer"],d["members"],d["curves"],d["skipped"]))
            elif s=="picked_names":
                words = self.call("picked_labels")["words"]
                d = self.call("picked_translate",words=local_names.translate(words,self.cpu))
                self.lines.append(self.t("선택한 본 %d개 변경 · %d개 유지","Selected joints: %d renamed · %d unchanged")
                                  % (d["renamed"],d["unchanged"]))
            elif s=="names":
                self.names()
            elif s=="clean":
                if self.status.get("has_rig"):
                    raise ValueError("Rig already present.")
                data = self.call("clean_duplicate_bones")
                self.lines.append(self.t("보조 본 정리 %d개", "Cleaned %d helper bones") % data.get("deleted_bones",0))
            elif s=="detect" or s=="rig":
                if s=="detect" or "detect" not in steps:
                    detection = self.call("detect_rig")
                    if s=="detect":
                        self.lines.extend(detection["found"] + detection["not_found"])
                if s=="rig":
                    if not detection["ready_to_build"]:
                        raise RuntimeError(self.t("골격 감지 결과를 먼저 확인하세요.","Check skeleton detection first."))
                    built = self.call("build_rig",**flags)
                    if not built["built"]:
                        raise RuntimeError("No controls built.")
                    self.built = True
                    self.lines.append(self.t("바디 리그 생성", "Body rig built"))
                    self.lines.extend(built.get("warnings",[])[:6])
            elif s=="selected":
                d = self.call("selected_fk",factor=flags.get("control_size",1.0),**look)
                self.lines.append(self.t("FK 컨트롤러 %d개 추가","Added %d FK controls") % d["created"])
            elif s=="switch":
                d = self.call("switch_limbs",**flags)
                self.lines.append(self.t("IK/FK 전환 %d개","Switched %d limbs") % d["switched"])
            elif s=="color":
                d = self.call("color_controls")
                self.lines.append(self.t("좌우 색상 적용 %d개","Colored %d controls") % d["colored"])
            elif s=="resize":
                d = self.call("resize_controls",factor=flags["control_size"])
                self.lines.append(self.t("컨트롤러 %d개 조절","Resized %d controls") % d["resized"])
            elif s=="face":
                if self.status.get("morphs"):
                    self.call("list_morphs")
                    d = self.call("build_face")
                    self.lines.append(self.t("표정 컨트롤러 %d개","Face controls: %d") % d["controls"])
                    if d.get("not_on_the_board"):
                        self.lines.append(self.t("제외된 모프 %d개", "Omitted morphs: %d") % sum(map(len,d["not_on_the_board"].values())))
                else:
                    self.lines.append(self.t("모프 없음 · 표정 건너뜀", "No morphs · face skipped"))
            elif s=="organize":
                d = self.call("organize")
                self.lines.append(self.t("레이어 %d개","Layers: %d") % len(d["layers"]))
            elif s=="check":
                self.check("repair" in steps)
        bare = {k:v["without_control"] for k,v in (self.status.get("parts") or {}).items() if v["without_control"] and k!="flesh"}
        if "rig" in steps and "parts" not in steps and bare:
            self.lines.append(self.t("컨트롤러가 없는 본: %s. 필요하면 ‘머리카락과 옷에 컨트롤러 추가’라고 보내세요.",
                                     "Joints without a control: %s. Ask ‘add controls to hair and clothes’ if you need them.") %
                              " · ".join("%s %d" % (self.part(k),n) for k,n in bare.items()))
            self.record["offer"] = self.t("머리카락과 옷에 컨트롤러 추가","Add controls to hair and clothes")
        serious = [p for p in self.report.get("problems",[]) if p.get("serious")]
        summary = "\n".join(self.lines)
        if serious:
            self.tell(summary)
            raise RuntimeError(" · ".join(p["what"] for p in serious)[:500])
        self.options["local_built"] = self.built
        self.job.main.call(lambda: self.job._finish(summary,self.report))
