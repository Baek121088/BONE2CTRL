"""BONE2CTRL Picker (based on Arugs) — AI-Assisted Animation Picker Plugin for Autodesk Maya 2025."""

__title__ = "BONE2CTRL Picker"
__version__ = "1.0.0"
__file_extension__ = ".argus"


def show(dockable: bool = False):
    """Launch or focus the Arugs Picker window in Maya 2025 (or standalone)."""
    from kallos.picker.ui.main_window import show_arugs_window

    return show_arugs_window(dockable=dockable)
