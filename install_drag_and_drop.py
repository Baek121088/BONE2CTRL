# -*- coding: utf-8 -*-
"""
BONE2CTRL - Drag & Drop Installer (Maya 2022 - 2027)                   Beta v0.0.1

  1. Unzip the whole archive anywhere.
  2. Drag this file (install_drag_and_drop.py) into the Maya viewport.
  3. BONE2CTRL is copied to  Documents/maya/<version>/scripts/BONE2CTRL,
     a 'BONE2CTRL' button is added to the current shelf, and BONE2CTRL opens.
  4. The unzipped folder can be deleted afterwards.

  1. 압축을 통째로 풉니다.  2. 이 파일을 Maya 뷰포트에 드래그 앤 드롭합니다.
  3. scripts/BONE2CTRL 에 설치되고 현재 Shelf에 'BONE2CTRL' 버튼이 생기며 창이 열립니다.

Works on any Windows / macOS / Linux computer with Maya 2022 - 2027 (Python 3): no admin
rights, no pip packages, no environment variables. Nothing outside the user's own
Maya scripts folder is touched.
"""

import importlib
import json
import os
import shutil
import sys

from maya import cmds, mel

VERSION = "0.0.1"
VERSION_LABEL = "Beta v0.0.1"
INSTALL_FOLDER_NAME = "BONE2CTRL"
PACKAGE = "kallos"
ENTRY = "BONE2CTRL.py"
SHELF_LABEL = "BONE2CTRL"
OLD_SHELF_LABEL = "KALLOS"  # name of this tool up to KALLOS Beta v0.0.4
SHELF_ANNOTATION = "BONE2CTRL " + VERSION_LABEL + " - MMD / VRM control rig toolbox · Picker · Apex Overlap"
ICON = os.path.join(PACKAGE, "resources", "bone2ctrl_icon.png")
TOP_LEVEL_FILES = (
    ENTRY,
    "install_drag_and_drop.py",
    "README.txt",
    "CHANGELOG_v0.0.1.txt",
)

MESSAGES = {
    "en": {
        "no_path": "Cannot find the location of install_drag_and_drop.py. Drag the file into the Maya viewport.",
        "missing": "'BONE2CTRL.py' and the 'kallos' folder must be next to this installer.\n\n"
                   "Easiest fix: drag the single file 'BONE2CTRL_Install.py' into the Maya viewport\n"
                   "(it contains everything), or unzip the whole archive first and try again.",
        "failed": "BONE2CTRL could not be installed.\n\n{err}",
        "fail_title": "BONE2CTRL install failed",
        "old_maya": "BONE2CTRL supports Maya 2022 - 2027 (Python 3 / PySide2 & PySide6). This Maya is {v}.",
        "py2_maya": "BONE2CTRL requires Python 3 mode (Maya 2022 - 2027).\n"
                    "Current Maya ({v}) is running in Python 2 mode.\n"
                    "Please launch Maya 2022+ in default Python 3 mode (without -pythonver 2).",
        "title": "BONE2CTRL installed",
        "done": "BONE2CTRL {v} is installed.\n\nLocation:\n{path}\n\n"
                "A 'BONE2CTRL' button was added to the shelf '{shelf}'.\n"
                "You can delete the unzipped folder now.\n\n"
                "Language and other options: the ⚙ Settings button at the top right of BONE2CTRL.",
        "current": "current tab",
        "ok": "OK",
    },
    "ko": {
        "no_path": "install_drag_and_drop.py의 위치를 찾을 수 없습니다. 파일을 Maya 뷰포트에 드래그 앤 드롭해 주세요.",
        "missing": "설치 파일 옆에 'BONE2CTRL.py'와 'kallos' 폴더가 함께 있어야 합니다.\n\n"
                   "가장 쉬운 방법: 'BONE2CTRL_Install.py' 파일 하나만 Maya 뷰포트에 드래그하세요\n"
                   "(모든 파일이 들어 있습니다). 또는 압축을 통째로 푼 뒤 다시 실행하세요.",
        "failed": "BONE2CTRL을 설치하지 못했습니다.\n\n{err}",
        "fail_title": "BONE2CTRL 설치 실패",
        "old_maya": "BONE2CTRL은 Maya 2022 ~ 2027 (Python 3 / PySide2 · PySide6)을 지원합니다. 현재 Maya: {v}",
        "py2_maya": "BONE2CTRL은 Python 3 모드가 필요합니다 (Maya 2022 ~ 2027).\n"
                    "현재 Maya({v})가 Python 2 모드로 실행 중입니다.\n"
                    "-pythonver 2 옵션 없이 기본 Python 3 모드로 Maya를 실행해 주세요.",
        "title": "BONE2CTRL 설치 완료",
        "done": "BONE2CTRL {v} 설치가 완료되었습니다.\n\n설치 경로:\n{path}\n\n"
                "Shelf '{shelf}'에 'BONE2CTRL' 버튼이 추가되었습니다.\n"
                "이제 압축을 풀었던 폴더는 삭제해도 됩니다.\n\n"
                "언어와 기타 옵션: BONE2CTRL 오른쪽 위의 ⚙ 설정 버튼.",
        "current": "현재 탭",
        "ok": "확인",
    },
    "ja": {
        "no_path": "install_drag_and_drop.py の場所が分かりません。ファイルを Maya のビューポートにドラッグ & ドロップしてください。",
        "missing": "インストーラーの隣に 'BONE2CTRL.py' と 'kallos' フォルダーが必要です。\n\n"
                   "いちばん簡単な方法: 'BONE2CTRL_Install.py' 1 ファイルだけを Maya のビューポートにドラッグしてください\n"
                   "(すべてのファイルが入っています)。またはアーカイブ全体を展開してから再実行してください。",
        "failed": "BONE2CTRL をインストールできませんでした。\n\n{err}",
        "fail_title": "BONE2CTRL のインストール失敗",
        "old_maya": "BONE2CTRL は Maya 2022 ～ 2027 (Python 3 / PySide2・PySide6) に対応しています。現在の Maya: {v}",
        "py2_maya": "BONE2CTRL には Python 3 モードが必要です (Maya 2022 ～ 2027)。\n"
                    "現在の Maya ({v}) は Python 2 モードで起動しています。\n"
                    "-pythonver 2 を外して標準の Python 3 モードで Maya を起動してください。",
        "title": "BONE2CTRL のインストール完了",
        "done": "BONE2CTRL {v} をインストールしました。\n\nインストール先:\n{path}\n\n"
                "シェルフ「{shelf}」に 'BONE2CTRL' ボタンを追加しました。\n"
                "展開したフォルダーは削除してかまいません。\n\n"
                "言語などの設定: BONE2CTRL 右上の ⚙ 設定ボタン。",
        "current": "現在のタブ",
        "ok": "OK",
    },
    "zh": {
        "no_path": "找不到 install_drag_and_drop.py 的位置。请把文件拖放到 Maya 视口中。",
        "missing": "安装程序旁边必须有 'BONE2CTRL.py' 和 'kallos' 文件夹。\n\n"
                   "最简单的方法：只把 'BONE2CTRL_Install.py' 这一个文件拖到 Maya 视口中\n"
                   "（它包含全部文件），或者完整解压后重新运行。",
        "failed": "无法安装 BONE2CTRL。\n\n{err}",
        "fail_title": "BONE2CTRL 安装失败",
        "old_maya": "BONE2CTRL 支持 Maya 2022 - 2027 (Python 3 / PySide2 与 PySide6)。当前 Maya: {v}",
        "py2_maya": "BONE2CTRL 需要 Python 3 模式 (Maya 2022 - 2027)。\n"
                    "当前 Maya ({v}) 正在以 Python 2 模式运行。\n"
                    "请不要使用 -pythonver 2 参数，以默认 Python 3 模式启动 Maya。",
        "title": "BONE2CTRL 安装完成",
        "done": "BONE2CTRL {v} 已安装。\n\n安装位置：\n{path}\n\n"
                "已在工具架“{shelf}”上添加 'BONE2CTRL' 按钮。\n"
                "现在可以删除解压出来的文件夹。\n\n"
                "语言及其他选项：BONE2CTRL 右上角的 ⚙ 设置按钮。",
        "current": "当前标签",
        "ok": "确定",
    },
}


def _lang():
    """Language saved in the BONE2CTRL settings, else Maya's UI language."""
    for var in ("kallosSettings", "rtToolboxSettings"):
        try:
            if cmds.optionVar(exists=var):
                lang = json.loads(cmds.optionVar(q=var) or "{}").get("language")
                if lang in MESSAGES:
                    return lang
        except Exception:
            pass
    try:
        code = (cmds.about(uiLanguage=True) or "").lower()
    except Exception:
        code = ""
    for lang in ("ko", "ja", "zh"):
        if code.startswith(lang):
            return lang
    return "en"


def _msg(key):
    return MESSAGES[_lang()][key]


def _source_dir():
    if "__file__" in globals():
        return os.path.dirname(os.path.abspath(__file__))
    raise RuntimeError(_msg("no_path"))


def _check_maya():
    ver_str = ""
    try:
        ver_str = str(cmds.about(version=True) or "")
    except Exception:
        ver_str = ""
    if sys.version_info[0] < 3:
        raise RuntimeError(_msg("py2_maya").format(v=ver_str or "unknown"))
    try:
        major = int(str(cmds.about(apiVersion=True))[:4])
    except Exception:
        return
    if major < 2022:
        raise RuntimeError(_msg("old_maya").format(v=ver_str or str(major)))


def _copy_tree(src_root, dst_root):
    """Python 3.7+ compatible recursive copy that merges into existing directories cleanly."""
    skip_dirs = set(["__pycache__"])
    skip_files = set([".DS_Store"])
    for dirpath, dirnames, filenames in os.walk(src_root):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        rel = os.path.relpath(dirpath, src_root)
        target_dir = dst_root if rel == "." else os.path.join(dst_root, rel)
        if not os.path.isdir(target_dir):
            os.makedirs(target_dir)
        for fname in filenames:
            if fname in skip_files or fname.endswith((".pyc", ".pyo")):
                continue
            shutil.copy2(os.path.join(dirpath, fname), os.path.join(target_dir, fname))


def _copy(src_dir, dst_dir):
    src_pkg = os.path.join(src_dir, PACKAGE)
    if not os.path.isdir(src_pkg) or not os.path.isfile(os.path.join(src_dir, ENTRY)):
        raise RuntimeError(_msg("missing"))
    if os.path.realpath(src_dir) == os.path.realpath(dst_dir):
        return dst_dir

    if not os.path.isdir(dst_dir):
        os.makedirs(dst_dir)
    for fname in TOP_LEVEL_FILES:
        sp = os.path.join(src_dir, fname)
        if os.path.isfile(sp):
            shutil.copy2(sp, os.path.join(dst_dir, fname))

    # Replace the package cleanly so files removed in this version do not linger.
    dst_pkg = os.path.join(dst_dir, PACKAGE)
    if os.path.isdir(dst_pkg):
        try:
            shutil.rmtree(dst_pkg)
        except OSError:
            # A loaded plug-in file can be locked on Windows: overwrite in place instead.
            pass
    _copy_tree(src_pkg, dst_pkg)
    return dst_dir


def _forget_old_modules():
    """Drop BONE2CTRL modules loaded from an older copy so the new files are imported."""
    for name in list(sys.modules):
        if name in ("BONE2CTRL", "KALLOS", PACKAGE, "kallos_ui_undo_bridge") or name.startswith(PACKAGE + "."):
            sys.modules.pop(name, None)


def _shelf_command():
    return (
        "import os, sys\n"
        "from maya import cmds\n"
        "p = os.path.join(cmds.internalVar(userScriptDir=True), '{0}')\n"
        "if p not in sys.path:\n"
        "    sys.path.insert(0, p)\n"
        "import BONE2CTRL\n"
        "BONE2CTRL.show()\n"
    ).format(INSTALL_FOLDER_NAME)


def _save_shelves():
    """Write the shelves to disk so the button survives a Maya crash."""
    try:
        mel.eval("saveAllShelves $gShelfTopLevel")
    except Exception:
        pass


def _install_shelf_button(dst_dir):
    cmd = _shelf_command()
    icon = os.path.join(dst_dir, ICON).replace("\\", "/")
    image = icon if os.path.isfile(icon) else "commandButton.png"
    overlay = "" if os.path.isfile(icon) else SHELF_LABEL
    try:
        top = mel.eval("$tmp = $gShelfTopLevel")
        shelf = cmds.tabLayout(top, query=True, selectTab=True)
    except Exception:
        return None

    # Reuse an existing BONE2CTRL button, or the button of the old KALLOS, on any shelf tab:
    # the old one would open the old version, so every one of them is switched over.
    found = []
    for tab in cmds.tabLayout(top, query=True, childArray=True) or []:
        try:
            buttons = cmds.shelfLayout(tab, query=True, childArray=True) or []
        except Exception:
            continue
        for btn in buttons:
            try:
                if not cmds.shelfButton(btn, query=True, exists=True) or \
                        cmds.shelfButton(btn, query=True, label=True) not in (SHELF_LABEL, OLD_SHELF_LABEL):
                    continue
                cmds.shelfButton(btn, edit=True, label=SHELF_LABEL, command=cmd,
                                 annotation=SHELF_ANNOTATION, sourceType="python",
                                 image1=image, imageOverlayLabel=overlay)
                found.append(tab)
            except Exception:
                pass
    if found:
        _save_shelves()
        return shelf if shelf in found else found[0]

    cmds.shelfButton(
        parent=shelf,
        label=SHELF_LABEL,
        annotation=SHELF_ANNOTATION,
        image1=image,
        imageOverlayLabel=overlay,
        sourceType="python",
        command=cmd,
    )
    _save_shelves()
    return shelf


def install(target_scripts_dir=None, launch=True, show_dialog=True, source_dir=None):
    _check_maya()
    src_dir = source_dir or _source_dir()
    scripts_dir = target_scripts_dir or cmds.internalVar(userScriptDir=True)
    dst_dir = os.path.join(scripts_dir, INSTALL_FOLDER_NAME)
    _copy(src_dir, dst_dir)

    # The installed folder must win over any other copy on sys.path.
    norm_dst = os.path.normcase(os.path.abspath(dst_dir))
    sys.path[:] = [p for p in sys.path if os.path.normcase(os.path.abspath(p or ".")) != norm_dst]
    sys.path.insert(0, dst_dir)
    _forget_old_modules()

    shelf = _install_shelf_button(dst_dir) if launch else None

    if launch:
        mod = importlib.import_module("BONE2CTRL")
        mod.show(reload_modules=False)

    if show_dialog:
        try:
            msg = _msg("done").format(v=VERSION_LABEL, path=dst_dir, shelf=shelf or _msg("current"))
            cmds.confirmDialog(title=_msg("title"), message=msg, button=[_msg("ok")])
        except Exception:
            pass
    return dst_dir


def install_with_dialog(source_dir=None):
    """Install and show any failure in a dialog (not only in the Script Editor)."""
    try:
        return install(launch=True, show_dialog=True, source_dir=source_dir)
    except Exception as exc:
        import traceback

        traceback.print_exc()
        try:
            cmds.confirmDialog(title=_msg("fail_title"), message=_msg("failed").format(err=exc),
                               button=[_msg("ok")])
        except Exception:
            pass
        return None


def onMayaDroppedPythonFile(*_args):
    install_with_dialog()


if __name__ == "__main__":
    install(launch=True, show_dialog=True)
