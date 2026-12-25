"""ApexOverlap — Next-Gen Overlapping & Secondary Motion Plugin for Autodesk Maya 2025."""

from __future__ import annotations

from .constants import TOOL_NAME, TOOL_VERSION
from .presets import OverlapSettings, PresetManager


def launch(lang: str = "ko", dockable: bool = False, dock_sidebar: bool = False):
    """Open ApexOverlap as a clean floating Maya 2025 tool window."""
    from .ui.main_window import show_window

    return show_window(lang=lang, dockable=dockable, dock_sidebar=dock_sidebar)


def restore(lang: str = "ko"):
    """Called by Maya when it restores a saved layout containing the ApexOverlap panel."""
    from .ui.main_window import restore_window

    return restore_window(lang=lang)


__all__ = ["TOOL_NAME", "TOOL_VERSION", "OverlapSettings", "PresetManager", "launch", "restore"]
