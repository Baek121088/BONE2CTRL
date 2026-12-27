"""What the user assigned by hand, remembered for the next run of the built-in AI.

One small file on this computer (learned_rigs.json in the picker's settings folder). Nothing is sent anywhere.

A rig is recognised by its "marks": numbers made from the name, the parent and the curve of every controller
(rig_reader). On the same rig a remembered button is a fact. On another rig it is only a hint, and only when the
controller has a real name: "ctrl_012" of one character says nothing about "ctrl_012" of another one.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from kallos.picker.ai import lexicon

FILE_NAME = "learned_rigs.json"
SAME = 0.8          # this share of the marks has to be found again
HINT = 3.0
MIRROR_HINT = 4.0
MAX_RIGS = 60
MAX_MARKS = 1500


def _overlap(a: set, b: set) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / float(max(len(a), len(b)))


def _mirror(slot_id: str) -> str:
    return slot_id[:-1] + {"l": "r", "r": "l"}[slot_id[-1]] if slot_id[-2:] in ("_l", "_r") else ""


class Memory:
    def __init__(self, config_dir: Any) -> None:
        self.path = Path(config_dir) / FILE_NAME
        self.rigs: List[Dict[str, Any]] = self._load()

    # ---- file ----

    def _load(self) -> List[Dict[str, Any]]:
        """A damaged file, or damaged parts of it, count as nothing learned."""
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            rows = data["rigs"]
        except Exception:
            return []
        out = []
        for row in rows if isinstance(rows, list) else []:
            try:
                marks = [int(m) for m in row["marks"]]
                slots = {str(k): [str(n) for n in v] for k, v in row["slots"].items() if isinstance(v, list) and v}
            except Exception:
                continue
            if marks and slots:
                out.append({"marks": marks, "slots": slots})
        return out[:MAX_RIGS]

    def _save(self) -> bool:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            part = self.path.with_suffix(".tmp")
            part.write_text(json.dumps({"version": 1, "rigs": self.rigs}, ensure_ascii=False), encoding="utf-8")
            os.replace(str(part), str(self.path))
            return True
        except OSError:
            return False  # a read-only folder must not stop the picker

    @property
    def count(self) -> int:
        return sum(len(r["slots"]) for r in self.rigs)

    def clear(self) -> None:
        self.rigs = []
        try:
            self.path.unlink()
        except OSError:
            pass

    # ---- learn ----

    def _same(self, marks: Iterable[int]) -> Optional[Dict[str, Any]]:
        now = set(marks)
        best = max(self.rigs, key=lambda r: _overlap(set(r["marks"]), now), default=None)
        return best if best is not None and _overlap(set(best["marks"]), now) >= SAME else None

    def learn(self, marks: Iterable[int], slot_id: str, names: List[str]) -> bool:
        """The user put these controllers on this button. An empty list forgets the button."""
        marks = sorted(set(int(m) for m in marks))[:MAX_MARKS]
        if not marks or not slot_id:
            return False
        rig = self._same(marks)
        if rig is None:
            if not names:
                return False
            rig = {"marks": marks, "slots": {}}
        else:
            self.rigs.remove(rig)
            rig["marks"] = marks
        if names:
            rig["slots"][slot_id] = list(names)
        else:
            rig["slots"].pop(slot_id, None)
        if rig["slots"]:
            self.rigs.insert(0, rig)  # the rig used last comes first, the oldest one is dropped
        del self.rigs[MAX_RIGS:]
        return self._save()

    # ---- use ----

    def recall(self, marks: Iterable[int]) -> Dict[str, List[str]]:
        rig = self._same(sorted(set(marks))[:MAX_MARKS])
        return dict(rig["slots"]) if rig else {}

    def hints(self, known: Dict[str, List[str]]) -> List[Tuple[str, str, float]]:
        """[(slot, controller name, points)] from the other side of this rig and from other rigs."""
        out = []
        for slot, names in known.items():
            other = _mirror(slot)
            if other and other not in known:
                out += [(other, n, MIRROR_HINT) for n in names]
        seen = set()
        for rig in self.rigs:
            for slot, names in rig["slots"].items():
                if slot in seen or slot in known:
                    continue
                for n in names:
                    if _telling(n):
                        seen.add(slot)
                        out.append((slot, n, HINT))
        return out


def _telling(name: str) -> bool:
    """Has the name a word of its own, or is it only "ctrl_012"?"""
    info = lexicon.read(name)
    return any(len(w) > 2 and not w.isdigit() and lexicon.WORDS.get(w, ("", ""))[0] not in ("noise", "side")
               for w in info.tokens)
