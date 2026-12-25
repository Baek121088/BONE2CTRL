# -*- coding: utf-8 -*-
"""
BONE2CTRL.py - Maya 2022-2027 (Python 3 / PySide2 & PySide6)  Beta v0.0.2

MMD / VRM control rig toolbox with a built-in Picker and Apex Overlap.
Supports:
  - Direct import: `import BONE2CTRL; BONE2CTRL.show()`
  - Shelf exec(open(...).read()) without `__file__` defined
  - Drag & drop into the Maya viewport (`onMayaDroppedPythonFile`)
"""

import importlib
import os
import sys

from maya import cmds, mel

INSTALL_FOLDER_NAME = "BONE2CTRL"
VERSION = "0.0.2"
VERSION_LABEL = "Beta v0.0.2"
_LOADED_MTIMES = {}


def _resolve_dir():
    if "__file__" in globals():
        here = os.path.dirname(os.path.abspath(__file__))
        if os.path.isdir(os.path.join(here, "kallos")):
            return here
    try:
        installed = os.path.join(cmds.internalVar(userScriptDir=True), INSTALL_FOLDER_NAME)
        if os.path.isdir(os.path.join(installed, "kallos")):
            return installed
    except Exception:
        pass
    for p in sys.path:
        if p and os.path.isdir(os.path.join(p, "kallos")) and os.path.isfile(os.path.join(p, "BONE2CTRL.py")):
            return p
    raise RuntimeError("Could not locate the 'kallos' package folder next to BONE2CTRL.py.")


def _norm(path):
    return os.path.normcase(os.path.abspath(path))


def _load_package(reload_modules=True):
    if sys.version_info[0] < 3:
        raise RuntimeError(
            "BONE2CTRL requires Maya 2022 - 2027 running in Python 3 mode (without -pythonver 2)."
        )
    pkg_parent = _resolve_dir()
    # An older KALLOS install ships the same package name: this folder must win, and modules
    # already loaded from another folder must be dropped.
    here = _norm(pkg_parent)
    sys.path[:] = [p for p in sys.path if _norm(p or ".") != here]
    sys.path.insert(0, pkg_parent)
    loaded = getattr(sys.modules.get("kallos"), "__file__", None)
    if loaded and _norm(os.path.dirname(os.path.dirname(loaded))) != here:
        reload_modules = True

    if not reload_modules:
        for name, mod in list(sys.modules.items()):
            if not (name == "kallos" or name.startswith("kallos.")):
                continue
            fpath = getattr(mod, "__file__", None)
            if fpath and fpath.endswith(".py") and os.path.isfile(fpath):
                prev = _LOADED_MTIMES.get(name)
                if prev is not None and os.path.getmtime(fpath) != prev:
                    reload_modules = True
                    break

    if reload_modules:
        # Fresh import of the whole package (embedded tools included).
        for name in [n for n in sys.modules if n == "kallos" or n.startswith("kallos.")]:
            sys.modules.pop(name, None)

    ui_mod = importlib.import_module("kallos.ui_window")
    for name, mod in list(sys.modules.items()):
        if name == "kallos" or name.startswith("kallos."):
            fpath = getattr(mod, "__file__", None)
            if fpath and fpath.endswith(".py") and os.path.isfile(fpath):
                _LOADED_MTIMES[name] = os.path.getmtime(fpath)
    return ui_mod


def show(reload_modules=False):
    """Open BONE2CTRL. Pass reload_modules=True only while developing the package."""
    ui_mod = _load_package(reload_modules=reload_modules)
    return ui_mod.show()


_DROP_HELP = {
    "en": "This file cannot install BONE2CTRL on its own.\n\n"
          "Drag the single file 'BONE2CTRL_Install.py' into the Maya viewport instead.",
    "ko": "이 파일만으로는 BONE2CTRL을 설치할 수 없습니다.\n\n"
          "'BONE2CTRL_Install.py' 파일 하나를 Maya 뷰포트에 드래그하세요.",
    "ja": "このファイルだけでは BONE2CTRL をインストールできません。\n\n"
          "代わりに 'BONE2CTRL_Install.py' 1 ファイルを Maya のビューポートにドラッグしてください。",
    "zh": "仅凭此文件无法安装 BONE2CTRL。\n\n"
          "请改为把 'BONE2CTRL_Install.py' 这一个文件拖到 Maya 视口中。",
}


def onMayaDroppedPythonFile(*_args):
    """Dropping BONE2CTRL.py itself runs the full installer next to it."""
    try:
        folder = _resolve_dir()
    except RuntimeError:
        code = (cmds.about(uiLanguage=True) or "").lower()[:2]
        cmds.confirmDialog(title="BONE2CTRL", message=_DROP_HELP.get(code, _DROP_HELP["en"]), button=["OK"])
        return
    first = sys.path[0] if sys.path else None
    sys.modules.pop("install_drag_and_drop", None)
    sys.path.insert(0, folder)
    try:
        import install_drag_and_drop

        install_drag_and_drop.install_with_dialog(source_dir=folder)
    finally:
        # Maya removes the first folder of sys.path after this: it must be the one Maya itself has put there.
        if first in sys.path:
            sys.path.remove(first)
            sys.path.insert(0, first)


if __name__ == "__main__":
    show()
