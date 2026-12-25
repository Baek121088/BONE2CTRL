BONE2CTRL Beta v0.0.1 — Autodesk Maya 2022–2027 (Windows / macOS / Linux)
=========================================================================

MMD / VRM control rig toolbox with a built-in Animation Picker and Apex Overlap.

SUPPORTED MAYA VERSIONS
-----------------------
- Maya 2022 (Python 3.7 / PySide2 — default Python 3 mode, without -pythonver 2)
- Maya 2023 (Python 3.9 / PySide2)
- Maya 2024 (Python 3.10 / PySide2)
- Maya 2025 (Python 3.11 / PySide6)
- Maya 2026 (Python 3.11 / PySide6)
- Maya 2027 (Python 3.11+ / PySide6)

All 6 versions provide identical features and behavior.
No admin rights, no external pip packages (including NumPy), and no environment
variables are required.

INSTALLATION (DRAG & DROP)
--------------------------
1. In the release archive, open the folder matching your Maya version
   (Maya_2022, Maya_2023, Maya_2024, Maya_2025, Maya_2026, or Maya_2027).
2. Launch Maya (for Maya 2022, use the default Python 3 mode).
3. Drag the single file  BONE2CTRL_Install.py  into the Maya viewport.
   It contains the entire package, so it works even straight out of the zip.
   - Installs to: Documents/maya/<version>/scripts/BONE2CTRL
   - Adds a "BONE2CTRL" button to the current shelf
   - Opens BONE2CTRL automatically
4. You may delete the zip archive and installer file afterwards.

Alternative: unzip the matching Maya_20XX folder completely and drag
install_drag_and_drop.py into the Maya viewport (requires BONE2CTRL.py and the
package folder next to it).

Updating: drag BONE2CTRL_Install.py from the new version in the same way.
UI Languages: English / 한국어 / 日本語 / 中文 (top-right Settings button).
Both Picker and Apex Overlap follow the BONE2CTRL language setting.

LAUNCH FROM SCRIPT EDITOR
-------------------------
    import BONE2CTRL
    BONE2CTRL.show()

TOOLS & WORKFLOW
----------------
  Start      Quick Start
  1 Prepare  Import Model (PMX / PMD / X / VRM 0.x & 1.0 / VRMA / glTF / FBX /
             OBJ / USD / ABC / DAE / DXF / MA / MB), Bone Names, FK Controls
  2 Rig      Quick Menu (Auto Biped), Arms & Legs (IK/FK + Foot Roll + Finger
             Grip), Spine / Neck & Head, Face (Face Board + Morph Sliders),
             Control Library
  3 Finish   Mirror, Control Style, Organize
  4 Animate  Picker (AI-Assisted Animation Picker), Apex Overlap (Overlap,
             Spring/Verlet Physics, Colliders & Surface Jiggle)

UNDO / REDO
-----------
Ctrl+Z and Ctrl+Y (or Ctrl+Shift+Z) undo and redo both Maya scene edits and
BONE2CTRL slider/field values together. One slider drag records a single undo step.

UNINSTALL
---------
Delete  Documents/maya/<version>/scripts/BONE2CTRL  and remove the BONE2CTRL
shelf button.
