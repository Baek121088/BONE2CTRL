# -*- coding: utf-8 -*-
"""Local task orchestration. Only the request is classified. No scene strings enter the planner."""
import json
import os
from . import local_cpu, local_plan, local_names, programs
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
STAGE = {"overlap":"other","picked_names":"names","clean":"names", "repair":"check", "info":"other", "advice":"other", "selected":"rig",
         "resize":"rig", "detect":"rig", "color":"rig", "switch":"rig"}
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

    def stop(self):
        if self.cpu:
            self.cpu.stop()

    def t(self, ko, en):
        return ko if self.ko else en

    def tell(self, text):
        self.job._heard("text", text)
        self.job._heard("end", "")

    def call(self, name, **kwargs):
        text, failed = self.job._tool(name, kwargs)
        if failed:
            raise RuntimeError(name + " · " + text)
        return json.loads(text)

    def scene(self):
        state = self.call("scene_status")
        self.status = state.get("working_on")
        if not isinstance(self.status, dict):
            raise RuntimeError(self.t("대상 캐릭터를 찾을 수 없습니다.", "Target character not found."))
        self.multi = len(state["characters"]) > 1
        return self.status

    def prepare(self):
        opt, job = self.options, self.job
        path = opt.get("file", "")
        if path:
            validate_path(path)
        elif not local_plan.motion_request(job.request,opt.get("local_task","auto")) and (
                opt.get("character") or opt.get("local_task") != "advice"):
            self.scene()
        self.tell("BONE2CTRL Local AI  ·  " + ("Qwen3 4B / CPU × %d" % self.cpu.threads if self.cpu else "Lite"))
        mode = opt.get("local_task", "auto")
        steps, flags = local_plan.choose(job.request, mode, self.cpu, self.status.get("has_rig",False), bool(path), self.ko, fast=job.model!="qwen")
        if "names" in steps and "rig" in steps and ("clean" not in steps) and (
                path.lower().endswith((".pmx",".pmd")) or not path and any(
                    p.lower().endswith((".pmx",".pmd")) for p in opt.get("paths",()))):
            steps.insert(steps.index("names")+1,"clean")
        if {"selected","picked_names"} & set(steps) and not opt.get("local_joints"):
            raise ValueError(self.t("본을 먼저 선택하세요.", "Select joints first."))
        if not path and self.status.get("animated_bones") and set(steps) & {"names","rig","selected","clean","picked_names"}:
            raise ValueError(self.t("애니메이션이 있는 본은 유지합니다.", "Animated joints are protected."))
        plan = []
        for s in steps:
            stage = STAGE.get(s,s)
            title = local_plan.label(s,self.ko)
            if plan and plan[-1]["stage"] == stage:
                plan[-1]["title"] += " · " + title
            else:
                plan.append(dict(stage=stage,title=title,status="pending"))
        job.main.call(lambda: job._set_plan(plan))
        preview = "\n".join("• "+row["title"] for row in plan)
        if "overlap" in steps:
            from .local_tools import overlap_targets
            ids = opt.get("local_chain") or []
            if ids:
                ids = job.main.call(lambda: overlap_targets(ids,flags["part"]))
                opt["local_chain"] = ids
            if not ids or not opt.get("local_range"):
                raise ValueError(self.t("체인의 맨 위 컨트롤러를 선택하세요.", "Select the chain roots."))
            labels = {"hair":"머리카락","tail":"꼬리","ear":"귀","skirt":"치마 · 옷","charm":"장식","flesh":"살집","other":"기타"}
            preview += self.t("\n선택 %d개와 하위 체인   ·   %g–%g 프레임", "\n%d roots and descendants   ·   %g–%g frames") % (
                len(ids),opt["local_range"][0],opt["local_range"][1])
            preview += self.t("\n%s   ·   강도 %g   ·   루프 %s", "\n%s   ·   strength %g   ·   loop %s") % (
                labels[flags["part"]] if self.ko else flags["part"],flags.get("strength",50),flags.get("loop","auto"))
            if flags.get("physics") is False: preview += "   ·   Physics OFF"
            for key, title in (("style","스타일"),("wind","바람"),("bounce","탄성"),("softness","부드러움"),("weight","무게")):
                if key in flags:
                    preview += "\n   %s   %g" % (title if self.ko else key.title(), flags[key])
        elif flags:
            names = {"arms_ik":"팔","legs_ik":"다리","spine_ik":"척추","control_size":"크기",
                     "fingers":"손가락","skirt":"치마","foot_roll":"풋 롤","squash_stretch":"스쿼시 및 스트레치",
                     "hands_follow_hips":"손 골반 추종","feet_follow_hips":"발 골반 추종",
                     "arms_keep_direction":"팔 방향 유지","auto_shoulder":"자동 어깨"}
            for key,value in flags.items():
                word = names.get(key,key) if self.ko else key.replace("_ik","").replace("_"," ").title()
                setting = ("IK" if value else "FK") if key.endswith("_ik") else (
                    ("ON" if value else "OFF") if isinstance(value,bool) else "× %g" % value)
                preview += "\n   %s   %s" % (word,setting)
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
        if set(steps) & {"overlap","import","rig","names","picked_names","clean","selected","resize","face","organize","repair","switch","color"}:
            confirm = opt.get("local_confirm")
            if not confirm or not job.main.call(lambda: confirm(preview)):
                job.main.call(job.stop)
                return [], {}
        self.tell(preview)
        return steps, flags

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

    def check(self, repair):
        self.report = self.call("check_rig")
        if repair and not self.multi and any(p["problem"]=="mesh_moves_twice" for p in self.report["problems"]):
            self.call("repair", kind="mesh_follow")
            self.report = self.call("check_rig")
        self.lines.append(self.t("검사 통과 %d개 · 확인 필요 %d개", "%d tests passed · %d open") %
                          (len(self.report["passed"]), len(self.report["problems"])))

    def run(self):
        steps, flags = self.prepare()
        if not steps:
            return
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
                        "경량 모드에서는 ＋로 캐릭터를 첨부하거나 씬에서 선택하고 ‘본 이름만 번역’ 또는 ‘전체 세팅’처럼 요청하세요.\n"
                        "자유롭게 질문하려면 아래 모델 설치 또는 모델 설정에서 Qwen3 4B를 불러온 뒤 선택하세요.",
                        "In Lite, attach a character with + or select one in the scene, then ask for a task like Translate bone names or Full setup.\n"
                        "To chat, load Qwen3 4B in the model options below and select it.")
                    self.lines.append(answer)
                    self.options["local_answer"]=answer
                else:
                    previous = self.options.get("local_chat") or []
                    question = self.job.request
                    if previous:
                        question = json.dumps({"previous_dialogue":previous[-2:],"question":question},ensure_ascii=False)
                    answer = self.cpu.infer("Give short, practical Maya rigging advice in %s. Read only. Never claim to "
                        "have acted. No code, links, system commands or instructions to run scripts. BONE2CTRL has "
                        "AI Assistance > Local task, Prepare > Bone Names, Quick Menu, FK Controls, Face and Picker. "
                        "Translate before building the rig. Selected FK needs selected joints. For existing body rigs use "
                        "Check, Resize or IK/FK matching, never remove a rig. Scene counts: %s" %
                        (self.job.language,json.dumps(view)),question,300)
                    if not answer:
                        raise RuntimeError("No answer from Qwen. Try a shorter question.")
                    self.options["local_answer"] = answer
                    self.lines.append(self.t("AI 조언 · 씬 변경 없음\n","AI advice · read only\n")+answer)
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
                d = self.call("selected_fk",factor=flags.get("control_size",1.0))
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
        serious = [p for p in self.report.get("problems",[]) if p.get("serious")]
        summary = "\n".join(self.lines)
        if serious:
            self.tell(summary)
            raise RuntimeError(" · ".join(p["what"] for p in serious)[:500])
        self.options["local_built"] = self.built
        self.job.main.call(lambda: self.job._finish(summary,self.report))
