# -*- coding: utf-8 -*-
"""New versions from the releases on GitHub: look, download, install.

Looking sends nothing but the request itself. Nothing is downloaded or installed before the user clicks. A download counts
only when it comes from this project's releases and has the size and the SHA-256 that GitHub states for it.
"""

import hashlib
import importlib.util
import json
import os
import re
import shutil
import ssl
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile

from . import settings, ui_scale
from .i18n import T
from .ui_icons import IconButton
from .qt_compat import QtCore, QtGui, QtWidgets, is_valid, qt_enum

LATEST = "https://api.github.com/repos/Baek121088/BONE2CTRL/releases/latest"
FILES = "https://github.com/Baek121088/BONE2CTRL/releases/download/"
PAGE = "https://github.com/Baek121088/BONE2CTRL/releases/latest"
INSTALLER = "BONE2CTRL_Install.py"  # in every release zip; dropping it into Maya installs it
AGAIN = 6 * 3600  # seconds before GitHub is asked again
MOST = 300 * 1024 * 1024


def number(version):
    """"v0.0.6" -> (0, 0, 6); () when it is no version."""
    found = re.match(r"v?(\d+(?:\.\d+)*)$", str(version).strip())
    return tuple(int(n) for n in found.group(1).split(".")) if found else ()


def _open(url, timeout):
    request = urllib.request.Request(url, headers={"User-Agent": "BONE2CTRL"})
    return urllib.request.urlopen(request, timeout=timeout, context=ssl.create_default_context())


def look():
    """The newest release as {"version", "url", "size", "sha256"}; {} when it has no file that can be installed."""
    with _open(LATEST, 10) as stream:
        release = json.loads(stream.read(2000000).decode("utf-8"))
    version = str(release.get("tag_name") or "").lstrip("v")
    for asset in release.get("assets") or ():
        url, digest = str(asset.get("browser_download_url") or ""), str(asset.get("digest") or "")
        if number(version) and asset.get("name") == "BONE2CTRL_v{}.zip".format(version) and url.startswith(FILES) and \
                digest.startswith("sha256:") and 0 < int(asset.get("size") or 0) < MOST:
            return {"version": version, "url": url, "size": int(asset["size"]), "sha256": digest[7:].lower()}
    return {}


def download(release, folder, progress=lambda percent: None):
    """Download the zip into `folder`, check it and take the installer out. Returns the path of the installer."""
    path, done, seen = os.path.join(folder, "update.zip"), 0, hashlib.sha256()
    with _open(release["url"], 30) as stream, open(path, "wb") as out:
        while True:
            part = stream.read(256 * 1024)
            if not part:
                break
            done += len(part)
            if done > release["size"]:
                break
            seen.update(part)
            out.write(part)
            progress(int(100 * done / release["size"]))
    if done != release["size"] or seen.hexdigest() != release["sha256"]:
        raise ValueError("The downloaded file is damaged or is not the released one.")
    with zipfile.ZipFile(path) as pack, pack.open(INSTALLER) as source, open(os.path.join(folder, INSTALLER), "wb") as out:
        shutil.copyfileobj(source, out)
    return os.path.join(folder, INSTALLER)


def install(path):
    """What dropping the installer into the viewport does: it copies the files and opens the new window."""
    name = "bone2ctrl_update_installer"
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True
    try:
        spec.loader.exec_module(module)
        module.onMayaDroppedPythonFile()
    finally:
        sys.dont_write_bytecode = keep
        sys.modules.pop(name, None)
        shutil.rmtree(os.path.dirname(path), ignore_errors=True)


class Notice(QtWidgets.QFrame):
    """One small line at the top right of the window: the new version, a button, and a cross that hides this version."""
    _found = QtCore.Signal(object, bool)
    _percent = QtCore.Signal(int)
    _ready = QtCore.Signal(str, str)

    def __init__(self, window, version, below):
        """`below`: the widget under whose bottom edge the notice stands."""
        super(Notice, self).__init__(window)
        self.version, self.below, self.release, self._answer = version, below, {}, None
        self.setObjectName("UpdateNotice")
        self.setStyleSheet(
            "#UpdateNotice {background:#2e2e2e;border:1px solid #5c5c5c;border-radius:9px;}"
            "#UpdateNotice QLabel {background:transparent;border:0;color:#e6e6e6;}"
            "#UpdateNotice QPushButton {background:transparent;border:0;color:#7fb8ee;padding:2px 6px;min-width:0;}"
            "#UpdateNotice QPushButton:hover {background:#454545;border-radius:5px;}"
            "#UpdateNotice QPushButton:disabled {color:#a3a3a3;}")
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(12, 5, 5, 5)
        row.setSpacing(6)
        self.label = QtWidgets.QLabel()
        self.go = QtWidgets.QPushButton()
        self.go.clicked.connect(self._clicked)
        self.cross = IconButton("cross", self._hide_version, T("Hide this version"), 14)
        self.cross.setFixedWidth(26)
        for w in (self.label, self.go, self.cross):
            row.addWidget(w)
        self._found.connect(self._looked)
        self._percent.connect(lambda n: self.go.setText("{} %".format(n)))
        self._ready.connect(self._downloaded)
        window.installEventFilter(self)
        self.hide()

    # -- looking ---------------------------------------------------------------------------------------
    def look(self, asked=False, answer=None):
        """`asked`: the user wants to know now. Then `answer(text)` gets the outcome."""
        self._answer = answer
        last = settings.get("update_last") or {}
        if not asked:
            if not settings.get("updates"):
                return
            if 0 <= time.time() - last.get("time", 0) < AGAIN:
                self._show_found(last.get("release") or {}, False)
                return
        self._thread(self._look, asked)

    def _thread(self, fn, *args):
        def work():
            try:
                fn(*args)
            except RuntimeError:
                pass  # the window was closed in the meantime
        threading.Thread(target=work, daemon=True).start()

    def _look(self, asked):
        try:
            found = look()
        except Exception:
            found = None  # no internet: nothing to tell unless the user asked
        self._found.emit(found, asked)

    def _looked(self, found, asked):
        if found is not None:
            settings.set_value("update_last", {"time": time.time(), "release": found})
        self._show_found(found, asked)

    def _show_found(self, found, asked):
        newer = bool(found) and number(found["version"]) > number(self.version)
        if self._answer:
            self._answer(T("Could not reach GitHub.") if found is None else
                         T("Version {} is available.").format(found["version"]) if newer else T("This is the newest version."))
            self._answer = None
        if newer and (asked or settings.get("update_hidden") != found["version"]):
            self.release = found
            self._say(T("New version {}").format(found["version"]), T("Update"))

    # -- the notice ------------------------------------------------------------------------------------
    def _say(self, text, button):
        self.label.setText(text)
        self.go.setText(button)
        self.go.setEnabled(True)
        self.cross.setEnabled(True)
        self.show()
        self.place()

    def place(self):
        self.adjustSize()
        window, edge = self.parentWidget(), self.below.geometry()
        right, fresh = window.width() - ui_scale.px(10), getattr(getattr(window, "ai", None), "fresh", None)
        if fresh is not None:
            fresh.installEventFilter(self)  # it comes and goes with the page and the conversation
        if fresh is not None and fresh.isVisible():  # never on top of New chat
            right = fresh.mapTo(window, QtCore.QPoint(0, 0)).x() - ui_scale.px(8)
        self.move(max(10, right - self.width()), edge.bottom() + ui_scale.px(8))
        self.raise_()

    def eventFilter(self, obj, event):
        if self.isVisible() and event.type() in [
                qt_enum(QtCore.QEvent, "Type", name) for name in ("Resize", "Move", "Show", "Hide")]:
            QtCore.QTimer.singleShot(0, lambda: self.place() if is_valid(self) else None)
        return super(Notice, self).eventFilter(obj, event)

    def _hide_version(self):
        settings.set_value("update_hidden", self.release.get("version", ""))
        self.hide()

    # -- the update ------------------------------------------------------------------------------------
    def _clicked(self):
        if not self.release:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(PAGE))
            return
        self.go.setEnabled(False)
        self.cross.setEnabled(False)
        self.label.setText(T("Downloading"))
        self.go.setText("0 %")
        self.place()
        self._thread(self._download, dict(self.release))

    def _download(self, release):
        folder = tempfile.mkdtemp(prefix="bone2ctrl_update_")
        try:
            path = download(release, folder, self._percent.emit)
        except Exception as exc:
            shutil.rmtree(folder, ignore_errors=True)
            self._ready.emit("", str(exc))
            return
        try:
            self._ready.emit(path, "")
        except RuntimeError:
            shutil.rmtree(folder, ignore_errors=True)

    def _downloaded(self, path, error):
        if error:
            print("BONE2CTRL update: " + error)
            self.release = {}
            self._say(T("The update could not be downloaded"), T("Open page"))
            self.label.setToolTip(error)
            return
        if self.parentWidget()._loading_depth or self.parentWidget().ai.job is not None:  # never exchange the files while something works with them
            self.label.setText(T("Installs when the current work is done"))
            self.go.setText("")
            self.place()
            QtCore.QTimer.singleShot(1000, lambda: self._downloaded(path, "") if is_valid(self) else None)
            return
        QtCore.QTimer.singleShot(0, lambda: install(path))  # the window of this notice is closed on the way
