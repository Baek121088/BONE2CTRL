"""The picker of a scene, kept without asking.

Every change is written to two places, and the newer one is opened again with the scene:

    in the scene itself     goes along when the scene is saved, copied or given to someone else
    in <user>/.arugs/scenes one file for each scene path, so nothing is lost when the scene was not saved
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import time
import zlib
from pathlib import Path
from typing import Any, Dict, Optional

SCENE_KEY = "bone2ctrlPicker"
_CONTENT = ("pages", "namespace", "root_controller", "name")


def _pack(record: Dict[str, Any]) -> str:
    raw = json.dumps(record, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(zlib.compress(raw, 6)).decode("ascii")


def _good(record: Any) -> Optional[Dict[str, Any]]:
    if isinstance(record, dict) and isinstance(record.get("picker"), dict) \
            and isinstance(record.get("time"), (int, float)):
        return record
    return None


def _unpack(text: str) -> Optional[Dict[str, Any]]:
    try:
        return _good(json.loads(zlib.decompress(base64.b64decode(text)).decode("utf-8"))) if text else None
    except Exception:
        return None


class SceneStore:
    def __init__(self, backend: Any, config_dir: Path) -> None:
        self._backend = backend
        self._folder = Path(config_dir) / "scenes"
        self._last: Optional[Dict[str, Any]] = None  # what this window has read or written last
        self._place = ""
        self.time = 0.0

    def _file(self, scene: str) -> Path:
        key = os.path.normcase(os.path.normpath(scene)).encode("utf-8")
        return self._folder / (hashlib.sha1(key).hexdigest()[:20] + ".json")

    def read(self) -> Optional[Dict[str, Any]]:
        """{"time", "file", "picker"} of the open scene, or None."""
        rows = [_unpack(self._backend.read_scene_note(SCENE_KEY))]
        scene = self._backend.get_current_scene_path()
        if scene:
            try:
                rows.append(_good(json.loads(self._file(scene).read_text(encoding="utf-8"))))
            except (OSError, ValueError):
                pass
        rows = [r for r in rows if r]
        return max(rows, key=lambda r: r["time"]) if rows else None

    def seen(self, picker: Dict[str, Any], stamp: float) -> None:
        """This is what the window shows now: it is not written again until it changes."""
        self._last, self.time = copy.deepcopy(picker), stamp
        self._place = self._backend.get_current_scene_path()

    def put_in_scene(self, file: str = "") -> None:
        """Before the scene is saved: a picker that came from the disk is not in the scene yet."""
        if self._last is None or not self.time:
            return
        there = _unpack(self._backend.read_scene_note(SCENE_KEY))
        if there is None or any(there["picker"].get(k) != self._last.get(k) for k in _CONTENT):
            self._backend.write_scene_note(SCENE_KEY, _pack({
                "time": self.time, "scene": self._place, "file": file, "picker": self._last}))

    def write(self, picker: Dict[str, Any], file: str = "") -> None:
        scene = self._backend.get_current_scene_path()
        if picker == self._last and scene == self._place:
            return
        old = self._last or {}
        changed = any(old.get(k) != picker.get(k) for k in _CONTENT)
        if not changed and scene == self._place and not scene:
            return
        self.seen(picker, time.time())
        record = {"time": self.time, "scene": scene, "file": file, "picker": picker}
        if changed:  # another tab alone does not make the scene "changed"
            self._backend.write_scene_note(SCENE_KEY, _pack(record))
        if scene:
            target = self._file(scene)
            part = target.with_suffix(".part")
            try:
                self._folder.mkdir(parents=True, exist_ok=True)
                part.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
                os.replace(str(part), str(target))
            except OSError:
                pass  # a full or locked disk: the scene has it as well
