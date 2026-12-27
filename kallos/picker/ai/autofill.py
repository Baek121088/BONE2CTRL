"""One run of the built-in AI: from the rig in the scene to the answers for the presets.

Used by the Auto Assign button, by the AI window and by the AI Assistance page. Nothing is changed here: the picker
puts the answers on its pages itself, so that it is one undo step.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

from kallos.picker.ai import builtin
from kallos.picker.core.extractor import ExtractionResult, extraction_of_evidence

MIN_BUTTONS = 3  # fewer are chance hits


class Fill:
    """Result: `answers` {preset id: builtin.Assignment}, or the reason why there is none."""

    def __init__(self, answers: Dict[str, builtin.Assignment], extraction: ExtractionResult, main: str) -> None:
        self.answers = answers
        self.extraction = extraction
        self.first = answers[main]
        self.best = max(len(a.slots) for a in answers.values())

    @property
    def nothing(self) -> bool:
        return not self.extraction.visible_controllers

    @property
    def usable(self) -> bool:
        return self.best >= MIN_BUTTONS


def run(backend: Any, presets: List[Any], roots: Iterable[str], hidden: bool = False, memory: Any = None) -> Fill:
    """Read the character of `roots` (or the main one of the scene) and fill the slots of `presets`."""
    evidence = backend.read_rig([r for r in roots if r])
    answers: Dict[str, builtin.Assignment] = {}
    same: Dict[tuple, builtin.Assignment] = {}
    for preset in presets:
        key = tuple(s.slot_id for s in preset.slots)
        if key not in same:
            same[key] = builtin.assign(evidence, preset.slots, include_hidden=hidden, memory=memory)
        answers[preset.preset_id] = same[key]
    first = answers[presets[0].preset_id]
    return Fill(answers, extraction_of_evidence(evidence, first.slots.get("root", [""])[0], hidden),
                presets[0].preset_id)
