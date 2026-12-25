# -*- coding: utf-8 -*-
"""
BONE2CTRL - Drag & Drop Installer (Maya 2022 - 2027)                   Beta v0.0.2

  1. Unzip the whole archive anywhere.
  2. Drag this file (install_drag_and_drop.py) into the Maya viewport.
  3. BONE2CTRL is copied to  Documents/maya/<version>/scripts/BONE2CTRL,
     a 'BONE2CTRL' button is added to the current shelf, and BONE2CTRL opens.
  4. The unzipped folder can be deleted afterwards.

  1. 압축을 통째로 풉니다.  2. 이 파일을 Maya 뷰포트에 드래그 앤 드롭합니다.
  3. scripts/BONE2CTRL 에 설치되고 현재 Shelf에 'BONE2CTRL' 버튼이 생기며 창이 열립니다.

Works on any Windows / macOS / Linux computer with Maya 2022 - 2027 (Python 3): no admin
rights, no pip packages, no environment variables. Installing writes only to the user's own
Maya scripts folder.
"""

import importlib
import json
import os
import shutil
import stat
import sys
import time

from maya import cmds, mel

VERSION = "0.0.2"
VERSION_LABEL = "Beta v0.0.2"
INSTALL_FOLDER_NAME = "BONE2CTRL"
PACKAGE = "kallos"
ENTRY = "BONE2CTRL.py"
SHELF_LABEL = "BONE2CTRL"
OLD_SHELF_LABEL = "KALLOS"  # name of this tool up to KALLOS Beta v0.0.4
SHELF_ANNOTATION = "BONE2CTRL " + VERSION_LABEL + " - MMD / VRM control rig toolbox · Picker · Apex Overlap"
ICON = os.path.join(PACKAGE, "resources", "bone2ctrl_icon.png")
TOP_LEVEL_FILES = (
    ENTRY,
    "__init__.py",
    "install_drag_and_drop.py",
    "README.txt",
    "CHANGELOG_v0.0.2.txt",
)

MESSAGES = {
    "en": {
        "no_path": "Cannot find the location of install_drag_and_drop.py. Drag the file into the Maya viewport.",
        "missing": "'BONE2CTRL.py' and the 'kallos' folder must be next to this installer.\n\n"
                   "Easiest fix: drag the single file 'BONE2CTRL_Install.py' into the Maya viewport\n"
                   "(it contains everything), or unzip the whole archive first and try again.",
        "failed": "BONE2CTRL could not be installed.\n\n{err}",
        "fail_title": "BONE2CTRL install failed",
        "no_write": "These files could not be written:\n{path}\n\n{err}\n\n"
                    "Please check:\n"
                    "- The disk has free space and the folder is not read-only.\n"
                    "- Windows Security > Ransomware protection > Controlled folder access, or an antivirus program, "
                    "does not block Maya.\n"
                    "- Close every other Maya, then try again.",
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
        "no_write": "파일을 쓰지 못했습니다:\n{path}\n\n{err}\n\n"
                    "확인해 주세요:\n"
                    "- 디스크에 빈 공간이 있고 폴더가 읽기 전용이 아닌지\n"
                    "- Windows 보안 > 랜섬웨어 방지 > 제어된 폴더 액세스나 백신이 Maya를 막고 있지 않은지\n"
                    "- 다른 Maya를 모두 닫고 다시 시도해 주세요.",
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
        "no_write": "ファイルを書き込めませんでした:\n{path}\n\n{err}\n\n"
                    "次の点を確認してください:\n"
                    "- ディスクに空きがあり、フォルダーが読み取り専用でないこと\n"
                    "- Windows セキュリティ > ランサムウェアの防止 > コントロールされたフォルダー アクセスや"
                    "ウイルス対策ソフトが Maya を止めていないこと\n"
                    "- ほかの Maya をすべて閉じてから、もう一度実行してください。",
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
        "no_write": "无法写入文件：\n{path}\n\n{err}\n\n"
                    "请检查：\n"
                    "- 磁盘有可用空间，且文件夹不是只读\n"
                    "- Windows 安全中心 > 勒索软件防护 > 受控制文件夹的访问权限，或杀毒软件，没有阻止 Maya\n"
                    "- 关闭其他所有 Maya 后再试一次。",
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


_NEW, _OLD = ".b2c_new", ".b2c_old"  # endings of files that exist only while installing


def _package_files(src_dir):
    """Every file to install, as paths relative to `src_dir`."""
    out = [f for f in TOP_LEVEL_FILES if os.path.isfile(os.path.join(src_dir, f))]
    for dirpath, dirnames, filenames in os.walk(os.path.join(src_dir, PACKAGE)):
        dirnames[:] = [d for d in dirnames if d != "__pycache__"]
        rel = os.path.relpath(dirpath, src_dir)
        out.extend(os.path.join(rel, f) for f in filenames
                   if f != ".DS_Store" and not f.endswith((".pyc", ".pyo", _NEW, _OLD)))
    return out


def _same_file(a, b):
    try:
        with open(a, "rb") as one, open(b, "rb") as two:
            return one.read() == two.read()
    except (IOError, OSError):
        return False


def _remove(path):
    """Delete a file if possible. A file in use stays; the next install tries again."""
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        os.remove(path)
    except OSError:
        pass


def _rename(old, new, patience):
    """Rename a file. Antivirus and OneDrive hold a new file for a moment: wait for them, `patience[0]` seconds in all."""
    while True:
        try:
            return os.rename(old, new)
        except OSError:
            if patience[0] <= 0 or not os.path.exists(old):
                raise
            time.sleep(0.1)
            patience[0] -= 0.1


def _swap(changed):
    """Put every `<name>.b2c_new` in its place, or none of them. Returns (the file in the way, error), or None.

    Windows does not let anybody overwrite a library that Maya has loaded, but it can be renamed.
    """
    moved, patience = [], [3.0]
    for path in changed:
        old = None
        try:
            if os.path.isfile(path):
                number = 0
                while os.path.exists("{}.{}{}".format(path, number, _OLD)):
                    number += 1
                old = "{}.{}{}".format(path, number, _OLD)
                _rename(path, old, patience)
            moved.append((path, old))
            _rename(path + _NEW, path, patience)
        except OSError as exc:
            patience = [3.0]
            for back, before in reversed(moved):
                try:
                    if os.path.isfile(back):
                        _rename(back, back + _NEW, patience)
                    if before:
                        _rename(before, back, patience)
                except OSError:
                    pass  # the other files still go back
            return path, exc
    for _path, old in moved:
        if old:
            _remove(old)
    return None


def _copy(src_dir, dst_dir):
    """Install the files. All of them are written next to the old ones first, so when the disk is full or
    something forbids writing, the version that was there stays as it was."""
    src_pkg = os.path.join(src_dir, PACKAGE)
    if not os.path.isdir(src_pkg) or not os.path.isfile(os.path.join(src_dir, ENTRY)):
        raise RuntimeError(_msg("missing"))
    if os.path.realpath(src_dir) == os.path.realpath(dst_dir):
        return dst_dir

    files = _package_files(src_dir)
    changed, path = [], dst_dir
    try:
        for rel in files:
            source, path = os.path.join(src_dir, rel), os.path.join(dst_dir, rel)
            if _same_file(source, path):
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            changed.append(path)
            shutil.copyfile(source, path + _NEW)
        problem = _swap(changed)
    except (IOError, OSError) as exc:
        problem = path, exc
    if problem:
        for left in changed:
            _remove(left + _NEW)
        raise RuntimeError(_msg("no_write").format(path=problem[0], err=problem[1]))

    # Files that only an older version had
    keep = set(os.path.normcase(os.path.join(dst_dir, rel)) for rel in files)
    for fname in os.listdir(dst_dir):
        if fname.endswith((_NEW, _OLD)) or (
                fname.startswith("CHANGELOG_v") and fname.endswith(".txt") and fname not in TOP_LEVEL_FILES):
            _remove(os.path.join(dst_dir, fname))
    for dirpath, _dirnames, filenames in os.walk(os.path.join(dst_dir, PACKAGE), topdown=False):
        for fname in filenames:
            path = os.path.join(dirpath, fname)
            if os.path.normcase(path) not in keep:
                _remove(path)
        try:
            os.rmdir(dirpath)  # only works on an empty folder
        except OSError:
            pass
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
    first = sys.path[0] if sys.path else None
    try:
        install_with_dialog()
    finally:
        # Maya keeps a dropped file loaded and would run this copy again when a newer one is dropped.
        sys.modules.pop(__name__, None)
        # Maya removes the first folder of sys.path after this: it must be the one Maya itself has put there.
        if first in sys.path:
            sys.path.remove(first)
            sys.path.insert(0, first)


if __name__ == "__main__":
    install(launch=True, show_dialog=True)
