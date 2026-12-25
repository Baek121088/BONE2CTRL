# -*- coding: utf-8 -*-
"""AI layout for the Face Board: prompt → JSON plan → deterministic board.

Where a morph belongs is measured from the points it moves (face_motion), so no AI is needed for
that. An AI chat can improve the meaning and the short names of morphs with unusual names:

1. build_prompt() lists every morph (name, original name, measured place and movement, current
   role) and the fixed ROLES vocabulary the board understands.
2. The user pastes the prompt into any AI chat and copies back its JSON answer.
3. parse_plan() validates the JSON; save_plan() stores it on the blendShape node.
4. facial_rig.build_facial_gui_board() then places every morph by its role, so the same
   plan always gives the same board (rebuilds keep using the saved plan).

JSON answer:  {"morphs": [{"name": "mabataki", "role": "Blink"},
                          {"name": "hitomi_s", "role": "EyeExtra", "label": "PupilSmall"},
                          {"name": "kesu", "role": "skip"}]}
"""

import json
import re

from maya import cmds

from .i18n import T
from . import brow_layout

PLAN_ATTR = "rtFacialAIPlan"
MORPH_INFO_ATTR = "mmdMorphInfo"  # written by the MMD Studio PMX importer: {alias: {"jp", "panel"}}
PANELS = {1: "eyebrow", 2: "eye", 3: "mouth", 4: "other"}

# role, board region, side, label the board matches on (None = AI label), what it means
ROLES = (
    # --- brows ---
    *brow_layout.ROLES,
    ("BrowUp", "Brow", "C", "BrowUp", "both brows raise (center up/down slider, pairs with BrowDown)"),
    ("BrowDown", "Brow", "C", "BrowDn", "both brows lower"),
    ("BrowAngry", "Brow", "C", "Angry", "angry brows (怒り)"),
    ("BrowSad", "Brow", "C", "Sad", "worried / troubled brows (困る)"),
    ("BrowSerious", "Brow", "C", "Serious", "serious brows (真面目)"),
    ("BrowJoy", "Brow", "C", "Joy", "happy brows (にこり)"),
    ("BrowForward", "Brow", "C", "BrowFwd", "brows forward (前)"),
    ("BrowUp_L", "Brow", "L", "BrowUp_L", "left brow raise"),
    ("BrowUp_R", "Brow", "R", "BrowUp_R", "right brow raise"),
    ("BrowDown_L", "Brow", "L", "BrowDn_L", "left brow lower"),
    ("BrowDown_R", "Brow", "R", "BrowDn_R", "right brow lower"),
    ("BrowExtra", "Brow", "C", None, "any other brow morph (give a short label)"),
    # --- eyes ---
    ("Blink", "Eye", "C", "Blink", "both eyes close (まばたき) — center eye box, drag down"),
    ("EyeWide", "Eye", "C", "EyeWide", "both eyes open wide / surprised (びっくり) — center box, drag up"),
    ("EyeSmile", "Eye", "C", "Smile", "smiling closed eyes ^^ (笑い) — center box, sideways"),
    ("EyeHalf", "Eye", "C", "HalfEye", "half-closed / squint / jitome (じと目) — center box, other side"),
    ("Wink_L", "Eye", "L", "Wink_L", "close the character's LEFT eye (MMD ウィンク / ウィンク左)"),
    ("Wink_R", "Eye", "R", "Wink_R", "close the character's RIGHT eye (MMD ウィンク右)"),
    ("Wink2_L", "Eye", "L", "Wink2_L", "smiling close of the left eye (MMD ウィンク２)"),
    ("Wink2_R", "Eye", "R", "Wink2_R", "smiling close of the right eye (MMD ｳｨﾝｸ２右)"),
    ("EyeWide_L", "Eye", "L", "EyeWide_L", "left eye opens wide"),
    ("EyeWide_R", "Eye", "R", "EyeWide_R", "right eye opens wide"),
    ("EyeExtra", "Eye", "C", None, "any other eye morph: pupils, highlights, angry/sad eyes, lower lid… (short label)"),
    ("EyeExtra_L", "Eye", "L", None, "other left-eye-only morph (label ends with _L)"),
    ("EyeExtra_R", "Eye", "R", None, "other right-eye-only morph (label ends with _R)"),
    # --- nose / cheeks ---
    ("Blush", "NoseCheek", "C", "Blush", "cheek blush (照れ)"),
    ("Sneer_L", "NoseCheek", "L", "Sneer_L", "nose / upper lip sneer left"),
    ("Sneer_R", "NoseCheek", "R", "Sneer_R", "nose / upper lip sneer right"),
    ("CheekPuff_L", "NoseCheek", "L", "Puff_L", "cheek puff left"),
    ("CheekPuff_R", "NoseCheek", "R", "Puff_R", "cheek puff right"),
    ("NoseExtra", "NoseCheek", "C", None, "any other nose / cheek morph (short label)"),
    # --- mouth ---
    ("JawOpen","Mouth","C","JawOpen","jaw opening independent of speech"),
    ("EyeSquint_L","Eye","L","Squint_L","squint left"),
    ("EyeSquint_R","Eye","R","Squint_R","squint right"),
    ("A", "Mouth", "C", "A", "vowel A (あ)"),
    ("I", "Mouth", "C", "I", "vowel I (い)"),
    ("U", "Mouth", "C", "U", "vowel U (う)"),
    ("E", "Mouth", "C", "E", "vowel E (え)"),
    ("O", "Mouth", "C", "O", "vowel O (お)"),
    ("MouthUp", "Mouth", "C", "MouthUp", "whole mouth moves up (口角上げ both sides) — mouth box up"),
    ("MouthDown", "Mouth", "C", "MouthDn", "whole mouth moves down / corners down both sides"),
    ("MouthLeft", "Mouth", "C", "Mouth_L", "mouth shifts to the character's left"),
    ("MouthRight", "Mouth", "C", "Mouth_R", "mouth shifts to the character's right"),
    ("MouthWide", "Mouth", "C", "Wide", "mouth stretches wide (口横広げ)"),
    ("MouthNarrow", "Mouth", "C", "Narrow", "mouth narrows / pucker (口横狭め)"),
    ("MouthSmile", "Mouth", "C", "Grin", "smiling mouth (にやり / にっこり)"),
    ("Smile_L", "Mouth", "L", "Smile_L", "left mouth corner up"),
    ("Smile_R", "Mouth", "R", "Smile_R", "right mouth corner up"),
    ("Frown_L", "Mouth", "L", "Frown_L", "left mouth corner down"),
    ("Frown_R", "Mouth", "R", "Frown_R", "right mouth corner down"),
    ("MouthExtra", "Mouth", "C", None, "any other mouth shape: ω, ▲, ∧, pout, lip bite… (short label)"),
    # --- teeth / tongue ---
    ("TongueOut", "TeethTongue", "C", "Tongue", "tongue out (ぺろっ)"),
    ("TeethExtra", "TeethTongue", "C", None, "teeth / fangs / tongue shapes (short label)"),
    ("PupilSmall","Eye","C","PupilSmall","contract pupils"),
    ("PupilBig","Eye","C","PupilBig","dilate pupils"),
    ("LowerLid","Eye","C","LowerLid","lower eyelid"),
    ("CheekPuff","NoseCheek","C","CheekPuff","both cheeks"),
    ("Sneer","NoseCheek","C","Sneer","nose wrinkle"),
    ("CornerUp","Mouth","C","CornerUp","raise both corners"),
    ("CornerDown","Mouth","C","CornerDn","lower both corners"),
    ("Pout","Mouth","C","Pout","pout"),
    ("Wa","Mouth","C","Wa","open smile"),
    ("M","Mouth","C","M","closed lips"),
    ("JawForward","Mouth","C","JawFwd","jaw forward"),
    *((base+"_"+side,region,side,label+"_"+side,meaning) for side in "LR"
      for base,region,label,meaning in (
          ("LookUp","Eye","LookUp","gaze up"), ("LookDown","Eye","LookDn","gaze down"),
          ("LookIn","Eye","LookIn","gaze inward"), ("LookOut","Eye","LookOut","gaze outward"),
          ("CheekSquint","NoseCheek","CheekSq","cheek raise"),
          ("Stretch","Mouth","Wide","stretch mouth"), ("Jaw","Mouth","Jaw","jaw shift"),
          ("LipUp","Mouth","LipUp","raise upper lip"), ("LipDown","Mouth","LipDn","lower lip"),
          ("Press","Mouth","Press","lip press"), ("Dimple","Mouth","Dimple","dimple"))),
    ("Speech","Mouth","C",None,"additional vowel or viseme"),
    ("Effect","Other","C",None,"visual effect, tears or highlight toggle"),
    # --- rest ---
    ("Other", "Other", "C", None, "real expression that fits nowhere above (side panel, short label)"),
    ("skip", None, None, None, "no slider: mesh on/off toggles, debug, physics, duplicates, glasses, cheek lines…"),
)
ROLE_INFO = {r[0]: r for r in ROLES}
_ROLE_LOWER = {r[0].lower(): r[0] for r in ROLES}
REGION_ORDER = ("Brow", "Eye", "NoseCheek", "Mouth", "TeethTongue", "Other")


# ---------------------------------------------------------------------------
# morph facts
# ---------------------------------------------------------------------------
def _bs_list(bs_target):
    from .facial_rig import blendshapes_of

    return blendshapes_of(bs_target)


def plan_host(bs_target):
    """blendShape node that stores the plan (the largest one when combining all)."""
    nodes = _bs_list(bs_target)
    return nodes[0] if nodes else None


def morph_info(bs_node):
    """{alias: {"jp": japanese name, "panel": 1..4}} saved by the PMX importer, if any."""
    if bs_node and cmds.attributeQuery(MORPH_INFO_ATTR, node=bs_node, exists=True):
        try:
            return json.loads(cmds.getAttr(bs_node + "." + MORPH_INFO_ATTR) or "{}")
        except ValueError:
            pass
    return {}


def collect_morphs(bs_target):
    """[(alias, jp, panel, auto_region, auto_label)] in blendShape order, no duplicates."""
    from .facial_rig import classify_morph_name, friendly_morph_label, get_blendshape_targets

    rows, seen = [], set()
    for bs in _bs_list(bs_target):
        info = morph_info(bs)
        for t in get_blendshape_targets(bs):
            if t in seen:
                continue
            seen.add(t)
            meta = info.get(t, {})
            jp = meta.get("jp", "")
            panel_name = PANELS.get(meta.get("panel"), meta.get("panel", ""))
            rows.append((t, jp, panel_name,
                         classify_morph_name(t, jp_hint=jp, panel_hint=panel_name),
                         friendly_morph_label(t, jp_hint=jp)))
    return rows


PLACES = {"Brow": "brow", "Eye": "eye", "Cheek": "nose/cheek", "Mouth": "mouth", "Teeth": "teeth/tongue",
          "Whole": "whole face"}


def facts(bs_target):
    """[{name, original, place, moves, role, label}] as measured, for an AI to read."""
    from . import expressions, face_scene

    nodes = _bs_list(bs_target)
    table = expressions.seats(nodes, load_plan(bs_target))
    info = face_scene._info(nodes)
    out = []
    for name, seat in table.items():
        r = seat.reading
        place = "body" if r.body else "moves nothing" if r.still else PLACES.get(r.place, "unknown")
        if r.place:
            place += {"L": ", left", "R": ", right"}.get(r.side, ", both sides")
        moves = " ".join(r.motion) or "-"
        if r.same:
            moves += " (same as {})".format(r.same)
        elif r.opposite:
            moves += " (opposite of {})".format(r.opposite)
        out.append(dict(name=name, original=info.get(name, {}).get("jp", ""), place=place, moves=moves,
                        role=seat.role, label=seat.label))
    return out


# ---------------------------------------------------------------------------
# prompt
# ---------------------------------------------------------------------------
def build_prompt(bs_target, max_sliders=0):
    rows = facts(bs_target)
    if not rows:
        raise RuntimeError(T("No blendshape node."))
    role_lines = []
    region = None
    for name, reg, side, _lbl, meaning in ROLES:
        if reg != region:
            region = reg
            role_lines.append("[{}]".format(reg or "none"))
        role_lines.append("  {:<12} {}".format(name, meaning))
    morph_lines = ["# | morph name (Maya) | original name | measured place | measured movement | current role | current label"]
    for i, m in enumerate(rows):
        morph_lines.append("{} | {} | {} | {} | {} | {} | {}".format(
            i, m["name"], m["original"] or "-", m["place"], m["moves"], m["role"], m["label"]))
    limited = max_sliders and max_sliders < len(rows)
    return PROMPT_TEMPLATE.format(
        count=len(rows),
        limit=" Keep at most {} non-skip morphs; skip the least useful ones first.".format(max_sliders) if limited else "",
        check_limit="\n- Non-skip count is <= {}.".format(max_sliders) if limited else "",
        roles="\n".join(role_lines), morphs="\n".join(morph_lines))


PROMPT_TEMPLATE = """<task>
Assign every blendShape morph ({count} total) in <morphs> to one ROLE from <roles> so a Maya facial control board places each morph in the right region.
</task>

<board_layout>
- Brows: anatomical side and location are separate. From the nose toward each temple: Inner, Mid, Outer. Whole-brow controls and bilateral emotions have their own slots.
- Eye: two side boxes plus a center box. The user chooses which side is shown on screen left. Never invert the anatomical role to simulate this.
- NoseCheek: nose, blush and cheek controls.
- Mouth: JawOpen controls the central handle. A I U E O are independent speech controls.
- Everything else stands beside the head at the height of the part it moves. Numbered variants share one handle.
</board_layout>

<measured>
"measured place" and "measured movement" come from the points each morph moves on this character. The place and the side are facts: choose a role of that part and side. What you decide is the meaning (which role) and a clear short label.
</measured>

<brow_rules>
Read the original PMX Japanese name first, then the alias. Do not infer the side from list order, numbering, or screen X.
Left, _L, 左, hidari, 왼쪽, 좌 mean _L. Right, _R, 右, migi, 오른쪽, 우 mean _R. No side means bilateral, with no suffix.
Use Inner for 眉頭, 眉内, front, inner, 눈썹 앞머리. Use Mid for 眉山, arch, peak, 눈썹산. Use Outer for 眉尻, 眉尾, tail, outer, 눈썹 꼬리.
Up and Down describe motion, never location. 眉頭上左 is BrowInnerUp_L, 右眉尻下 is BrowOuterDown_R, browInnerUp is BrowInnerUp.
A whole eyebrow raise uses BrowUp_L or BrowUp_R. Bare 前 or 眉前 is BrowForward (depth), not Inner.
Uncertain shapes use BrowExtra, BrowExtra_L or BrowExtra_R. Never fill the opposite side just because a role is taken.
</brow_rules>

<rules>
1. Use exact morph names from <morphs>. Every morph must appear exactly once.
2. "role" must be an exact role name from <roles>. Use each specific role at most once; put additional similar morphs on the matching *Extra role with a short "label".
3. Left / right always refers to the CHARACTER's own anatomical left / right. In MMD, ウィンク / ウィンク２ without 右 is the LEFT eye, and ウィンク右 / ｳｨﾝｸ２右 is the RIGHT eye (左 = left, 右 = right).
4. "label" (required only for *Extra and Other roles): ASCII `[A-Za-z0-9_]`, max 12 characters, ending in `_L` or `_R` for one-sided morphs (e.g. "PupilSmall", "Pout", "Fang", "Tears").
5. Use "skip" for non-facial morphs: mesh on/off toggles, debug/physics morphs, exact duplicates, glasses, hair/body morphs, line or shadow overlays.{limit}
6. "current role" is what the board uses without your answer. Keep it when the names give no better meaning; correct it when the original name or the movement says something else.
7. Output ONLY one ```json code block matching <output_schema>. No prose outside the JSON block.
</rules>

<output_schema>
{{"morphs": [{{"name": "<exact_morph_name>", "role": "<role_name>", "label": "<optional_extra_label>"}}]}}
</output_schema>

<examples>
<example>
<input>
0 | mabataki | まばたき | eye, both sides | Close | Blink | Blink
1 | wink2 | ウィンク２ | eye, left | Close | EyeExtra_L | Wink2
2 | hitomi_s | 瞳小 | eye, both sides | Small | EyeExtra | PupilSmall
3 | kesu | 眼鏡消 | whole face, both sides | Back | Other | Hide
</input>
<output>
```json
{{"morphs": [{{"name": "mabataki", "role": "Blink"}}, {{"name": "wink2", "role": "Wink2_L"}}, {{"name": "hitomi_s", "role": "EyeExtra", "label": "PupilSmall"}}, {{"name": "kesu", "role": "skip"}}]}}
```
</output>
</example>
</examples>

<verification>
Before emitting JSON, verify:
- Total items in "morphs" equals {count} and no morph is duplicated or missing.{check_limit}
- Every specific (non-*Extra, non-Other, non-skip) role is used at most once.
</verification>

<roles>
{roles}
</roles>

<morphs>
{morphs}
</morphs>
"""


# ---------------------------------------------------------------------------
# plan parsing / storage
# ---------------------------------------------------------------------------
def _extract_json(text):
    text = (text or "").strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        text = m.group(1).strip()
    if not text.startswith(("{", "[")):
        i = min([p for p in (text.find("{"), text.find("[")) if p >= 0] or [-1])
        if i < 0:
            raise RuntimeError(T("No JSON found in the AI answer."))
        text = text[i:]
    try:
        return json.loads(text)
    except ValueError as exc:
        raise RuntimeError(T("The AI answer is not valid JSON: {}").format(exc))


def _clean_label(label):
    lbl = re.sub(r"[^A-Za-z0-9_]", "", str(label or ""))[:14]
    return lbl


def parse_plan(text, bs_target):
    """Validate an AI answer. Returns (plan, report) where plan = {morph: {"role", "label"}}."""
    data = _extract_json(text)
    if isinstance(data, dict) and "morphs" in data:
        items = data["morphs"]
    elif isinstance(data, list):
        items = data
    elif isinstance(data, dict):
        items = [{"name": k, "role": v} if isinstance(v, str) else dict(v, name=k) for k, v in data.items()]
    else:
        raise RuntimeError(T("Unexpected JSON shape: use {\"morphs\": [...]}."))

    from .expressions import profile

    rows = collect_morphs(bs_target)
    known = [row[0] for row in rows]
    # only the Classic layout corrects an answer about brows by the name; the other layouts measured the place
    hints = {t: brow_layout.infer(t, jp, label, reg) for t, jp, _, reg, label in rows
             } if profile(bs_target) == "Classic" else {}
    by_lower = {k.lower(): k for k in known}
    plan, unknown_morphs, unknown_roles, dup_roles, twice = {}, [], [], [], []
    used_specific = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        name = str(it.get("name") or it.get("morph") or "").strip()
        morph = name if name in known else by_lower.get(name.lower())
        if not morph:
            unknown_morphs.append(name)
            continue
        if morph in plan:
            twice.append(morph)
            continue
        role_raw = str(it.get("role") or "").strip()
        role = _ROLE_LOWER.get(role_raw.lower())
        label = _clean_label(it.get("label"))
        if not role:
            unknown_roles.append("{} → {}".format(morph, role_raw))
            role = "Other"
        if hints.get(morph):
            role = brow_layout.resolve({"role": role}, hints[morph])
        info = ROLE_INFO[role]
        if info[3] is not None:  # specific role: the board slot can take one morph
            if role in used_specific:
                dup_roles.append("{} ({} / {})".format(role, used_specific[role], morph))
                region_extra = {"Brow": "BrowExtra", "Eye": "EyeExtra", "NoseCheek": "NoseExtra",
                                "Mouth": "MouthExtra", "TeethTongue": "TeethExtra"}.get(info[1], "Other")
                side_tag = "_" + info[2] if info[2] in ("L", "R") else ""
                role = region_extra + side_tag if region_extra + side_tag in ROLE_INFO else region_extra
                label = label or _clean_label(info[3] + "2")
            else:
                used_specific[role] = morph
        plan[morph] = {"role": role, "label": label}
    for morph, kept in load_plan(bs_target).items():
        if kept.get("manual") and morph in known:
            plan[morph] = kept  # what the user placed by hand stays
    missing = [m for m in known if m not in plan]
    report = {
        "total": len(known),
        "planned": len(plan),
        "shown": sum(1 for v in plan.values() if v["role"] != "skip"),
        "skipped": sum(1 for v in plan.values() if v["role"] == "skip"),
        "missing": missing,
        "unknown_morphs": unknown_morphs,
        "unknown_roles": unknown_roles,
        "duplicates": dup_roles,
        "twice": twice,
        "by_region": {},
    }
    for v in plan.values():
        reg = ROLE_INFO[v["role"]][1]
        if reg:
            report["by_region"][reg] = report["by_region"].get(reg, 0) + 1
    if not plan:
        raise RuntimeError(T("The JSON did not match any morph of this blendshape node."))
    return plan, report


def report_lines(report):
    lines = [T("{} of {} morphs planned · {} sliders · {} skipped").format(
        report["planned"], report["total"], report["shown"], report["skipped"])]
    if report["by_region"]:
        lines.append("  " + " · ".join("{} {}".format(T(REGION_NAMES.get(r, r)), report["by_region"][r])
                                       for r in REGION_ORDER if r in report["by_region"]))
    if report["missing"]:
        lines.append("⚠ " + T("Not in the answer (automatic placement): {}").format(", ".join(report["missing"][:20])))
    if report["unknown_morphs"]:
        lines.append("⚠ " + T("Unknown morph names ignored: {}").format(", ".join(report["unknown_morphs"][:20])))
    if report["unknown_roles"]:
        lines.append("⚠ " + T("Unknown roles → Other: {}").format(", ".join(report["unknown_roles"][:20])))
    if report.get("twice"):
        lines.append("⚠ " + T("Listed twice, first answer kept: {}").format(", ".join(report["twice"][:20])))
    if report["duplicates"]:
        lines.append("⚠ " + T("Roles used twice → moved to Extra: {}").format(", ".join(report["duplicates"][:20])))
    return lines


REGION_NAMES = {"Brow": "Brows", "Eye": "Eyes", "NoseCheek": "Nose / cheeks", "Mouth": "Mouth",
                "TeethTongue": "Teeth / tongue", "Other": "Other"}


def save_plan(bs_target, plan):
    host = plan_host(bs_target)
    if not host:
        raise RuntimeError(T("No blendshape node."))
    if not cmds.attributeQuery(PLAN_ATTR, node=host, exists=True):
        cmds.addAttr(host, longName=PLAN_ATTR, dataType="string")
    cmds.setAttr(host + "." + PLAN_ATTR, json.dumps(plan, ensure_ascii=False), type="string")
    return host


def load_plan(bs_target):
    host = plan_host(bs_target)
    if host and cmds.attributeQuery(PLAN_ATTR, node=host, exists=True):
        try:
            plan = json.loads(cmds.getAttr(host + "." + PLAN_ATTR) or "{}")
            return {k: v for k, v in plan.items() if isinstance(v, dict) and v.get("role") in ROLE_INFO}
        except ValueError:
            pass
    return {}


def clear_plan(bs_target):
    host = plan_host(bs_target)
    if host and cmds.attributeQuery(PLAN_ATTR, node=host, exists=True):
        cmds.deleteAttr(host + "." + PLAN_ATTR)
        return True
    return False


# ---------------------------------------------------------------------------
# what the board builder needs
# ---------------------------------------------------------------------------
def board_inputs(plan, targets, default_label, default_classify):
    """Turn a plan into (ordered shown targets, label_of, classify, region override, side override)."""
    label, region, side = {}, {}, {}
    for t, v in plan.items():
        name, reg, sd, lbl, _m = ROLE_INFO[v["role"]]
        if v["role"] == "skip":
            continue
        text = lbl or v.get("label") or default_label(t)
        if not lbl and sd in ("L", "R") and not text.upper().endswith("_" + sd):
            text = text + "_" + sd
        label[t], region[t], side[t] = text, reg, sd
    planned = [t for t in targets if t in label]
    planned.sort(key=lambda t: REGION_ORDER.index(region[t]))
    rest = [t for t in targets if t not in plan]  # not mentioned by the AI: automatic placement
    shown = planned + rest

    def label_of(t):
        return label.get(t) or default_label(t)

    def classify(t):
        reg = region.get(t)
        if reg is None:
            return default_classify(t)
        return reg if reg in ("Brow", "Eye", "Mouth") else "Other"

    return shown, label_of, classify, region, side
