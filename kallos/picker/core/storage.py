"""Persistence for .argus picker files, user settings, and session auto-restore."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from kallos.picker.core.models import PickerDocument


ARGUS_EXTENSION = ".argus"
OPTIONVAR_LAST_FILE = "arugs_last_saved_picker_file"


def get_config_dir() -> Path:
    """Return the local per-user config directory (~/.arugs)."""
    path = Path.home() / ".arugs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def ensure_argus_extension(file_path: Union[str, Path]) -> Path:
    """Ensure a target file path ends with .argus."""
    p = Path(file_path)
    if p.suffix.lower() != ARGUS_EXTENSION:
        p = p.with_suffix(ARGUS_EXTENSION)
    return p


def save_argus_file(document: PickerDocument, file_path: Union[str, Path]) -> Path:
    """Write a PickerDocument to disk as a formatted .argus JSON file."""
    target = ensure_argus_extension(file_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = document.to_dict()
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return target


def load_argus_file(file_path: Union[str, Path]) -> PickerDocument:
    """Load and validate a .argus file into a PickerDocument."""
    source = Path(file_path)
    if not source.is_file():
        raise FileNotFoundError(f"Picker file not found: {source}")
    data = json.loads(source.read_text(encoding="utf-8"))
    return PickerDocument.from_dict(data)


class SessionStore:
    """Tracks last saved .argus file per session, recent files, and AI settings.

    Uses Maya optionVar when available (for current Maya session/preferences)
    and mirrors to ~/.arugs/session.json so state works seamlessly everywhere.
    """

    def __init__(self, config_dir: Optional[Path] = None) -> None:
        self.config_dir = config_dir or get_config_dir()
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.session_file = self.config_dir / "session.json"
        self.settings_file = self.config_dir / "settings.json"

    def _read_json(self, path: Path) -> Dict[str, Any]:
        if not path.is_file():
            return {}
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _write_json(self, path: Path, data: Dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---- Session last-saved .argus tracking ----

    def set_last_saved_file(self, file_path: Union[str, Path], scene_path: str = "") -> None:
        """Record the last saved .argus file for automatic reopen."""
        resolved = str(Path(file_path).resolve())
        state = self._read_json(self.session_file)
        state["last_saved_file"] = resolved
        if scene_path:
            scene_map = state.setdefault("scene_files", {})
            scene_map[str(scene_path)] = resolved

        recent: List[str] = [p for p in state.get("recent_files", []) if p != resolved]
        recent.insert(0, resolved)
        state["recent_files"] = recent[:10]
        self._write_json(self.session_file, state)

        # Mirror to Maya optionVar if running inside Maya
        try:
            import maya.cmds as cmds  # type: ignore

            cmds.optionVar(sv=(OPTIONVAR_LAST_FILE, resolved))
        except Exception:
            pass

    def get_last_saved_file(self, scene_path: str = "") -> Optional[Path]:
        """Return the last saved .argus path if it still exists on disk."""
        state = self._read_json(self.session_file)

        # 1. Check per-scene mapping if a Maya scene is open
        if scene_path:
            mapped = state.get("scene_files", {}).get(str(scene_path))
            if mapped and Path(mapped).is_file():
                return Path(mapped)

        # 2. Check Maya optionVar for current session
        try:
            import maya.cmds as cmds  # type: ignore

            if cmds.optionVar(exists=OPTIONVAR_LAST_FILE):
                ov_path = str(cmds.optionVar(q=OPTIONVAR_LAST_FILE))
                if ov_path and Path(ov_path).is_file():
                    return Path(ov_path)
        except Exception:
            pass

        # 3. Fallback to session.json
        last_file = state.get("last_saved_file")
        if last_file and Path(last_file).is_file():
            return Path(last_file)
        return None

    def get_recent_files(self) -> List[str]:
        state = self._read_json(self.session_file)
        return [p for p in state.get("recent_files", []) if Path(p).is_file()]

    # ---- User AI / Agent / UI Settings ----

    def default_settings(self) -> Dict[str, Any]:
        return {
            "auto_reopen_last_file": True,
            "api_provider": "gemini",  # gemini | openai | anthropic | openai_compatible
            "api_key": "",
            "api_model": "gemini-3.8-flash",
            "api_base_url": "",
            "cli_agent": "codex",  # codex | claude | antigravity | custom
            "cli_custom_command": "",
            "cli_timeout_sec": 300,
            "show_template_guides": True,
            "sync_maya_selection": True,
            "button_opacity": 0.90,
            "builtin_extras": True,  # built-in AI: also make buttons for controllers without a slot
            "fill_hidden": True,  # built-in AI: also fill controllers hidden by an IK / FK switch
            "viewport_to_front": True,
        }

    def load_settings(self) -> Dict[str, Any]:
        merged = self.default_settings()
        merged.update(self._read_json(self.settings_file))
        return merged

    def save_settings(self, settings: Dict[str, Any]) -> None:
        current = self.load_settings()
        current.update(settings)
        self._write_json(self.settings_file, current)
