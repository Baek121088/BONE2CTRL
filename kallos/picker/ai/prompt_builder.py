"""Prompt construction for Arugs AI Agent, CLI Agent, and Chatbot workflows."""

from __future__ import annotations

import json
from typing import List

from kallos.picker.core.extractor import ExtractionResult
from kallos.picker.core.models import PresetDefinition


SYSTEM_PROMPT = """<task>
Map visible Autodesk Maya NURBS curve controllers onto predefined Arugs animation picker preset slots.
</task>

<rules>
1. Assign ONLY controller names that appear verbatim in `visible_controllers`.
2. Never invent, guess, or output hidden/unlisted controllers.
3. Ignore secondary controllers (tweak, bendy, ribbon, micro, corrective, twist-helper, cloth, hair, prop, facial detail).
4. Fill EVERY preset slot that has a matching visible controller: root, COG, hips, spine, chest, neck, head, clavicles, arms, hands, pole vectors, legs, feet, toes, IK/FK switches, and fingers. A standard biped rig fills 20–60 slots. Use `[]` only when no visible controller matches a slot.
5. Side convention (character anatomical perspective):
   - Character Left (`_l`) is typically +X in Maya front view and carries L / Left naming.
   - Character Right (`_r`) is typically -X in Maya front view and carries R / Right naming.
6. Preserve EVERY slot key in <output_template> (use `[]` for unmatched slots). Never drop or truncate keys.
7. Output ONLY one valid ```json code block matching <output_template>. No commentary outside the code block.
</rules>"""


def build_preset_schema(presets: List[PresetDefinition]) -> dict:
    """Create a compact slot reference dictionary for target presets."""
    schema = {}
    for preset in presets:
        schema[preset.preset_id] = [
            {
                "slot_id": slot.slot_id,
                "label": slot.label,
                "desc": slot.description,
                "side": slot.side,
                "category": slot.category,
                "hints": slot.hints[:4],
            }
            for slot in preset.slots
        ]
    return schema


def build_user_prompt(
    extraction: ExtractionResult,
    presets: List[PresetDefinition],
    user_instruction: str = "",
) -> str:
    """Build the structured user prompt for API and CLI agents."""
    # BONE2CTRL: the template lists EVERY slot. A one-slot example ({"root": [...]}) made models copy
    # its shape and return only the root.
    example_presets = {p.preset_id: {slot.slot_id: [] for slot in p.slots} for p in presets}

    instruction_text = (
        user_instruction.strip()
        or "Assign all primary visible controllers to the matching preset slots. Skip hidden and secondary controllers."
    )

    payload = {
        "user_instruction": instruction_text,
        "target_presets": build_preset_schema(presets),
        "rig_data": extraction.to_payload(),
    }

    return (
        "<user_instruction>\n"
        f"{instruction_text}\n"
        "</user_instruction>\n\n"
        "<summary>\n"
        f"Visible controllers: {len(extraction.visible_controllers)} | Target slots: {sum(len(p.slots) for p in presets)}.\n"
        'Populate every matching slot with exact controller name(s) from `visible_controllers` (e.g. `"head": ["Head_ctrl"]`).\n'
        "</summary>\n\n"
        "<output_template>\n"
        "```json\n"
        f"{json.dumps({'presets': example_presets}, indent=2)}\n"
        "```\n"
        "</output_template>\n\n"
        "<verification>\n"
        "Before emitting JSON, verify:\n"
        "- Every controller string exists verbatim in `rig_data.visible_controllers`.\n"
        "- Every key from <output_template> is present (`[]` if unmatched).\n"
        "- `_l` (+X) and `_r` (-X) controllers are not swapped.\n"
        "</verification>\n\n"
        "<input_data>\n"
        "```json\n"
        f"{json.dumps(payload, indent=2)}\n"
        "```\n"
        "</input_data>\n"
    )


def build_chatbot_prompt(
    extraction: ExtractionResult,
    presets: List[PresetDefinition],
    user_instruction: str = "",
) -> str:
    """Build a single self-contained prompt for external web chatbots (ChatGPT/Gemini/Claude)."""
    user_part = build_user_prompt(extraction, presets, user_instruction)
    return (
        f"{SYSTEM_PROMPT}\n\n"
        f"{user_part}"
    )
