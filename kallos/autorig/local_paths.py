# -*- coding: utf-8 -*-
"""Do not probe network locations supplied by scene metadata or the file field."""
import ctypes
import os
import re
import sys


def local_path(value, drives=None):
    if not isinstance(value, str) or "\0" in value:
        return False
    text = value.strip().replace("\\", "/")
    if text.startswith("//") or "://" in text:
        return False
    if len(text) >= 2 and text[1] == ":":
        if not re.fullmatch("[A-Za-z]", text[0]) or not text[2:].startswith("/"):
            return False
        if sys.platform == "win32":
            drive = text[0].upper() + ":\\"
            if drives is None:
                drives = {}
            if drive not in drives:
                drives[drive] = ctypes.windll.kernel32.GetDriveTypeW(drive) in (2, 3, 5, 6)
            if not drives[drive]:
                return False
        text = text[2:]
    return ":" not in text and not re.search(r"\$[{A-Za-z_]|%[A-Za-z_]\w*%", text)


def check_scene_textures(roots):
    import json
    from maya import cmds
    drives = {}

    def verify(path):
        if not local_path(os.fspath(path), drives):
            raise ValueError("로컬 텍스처 경로만 지원합니다. / Local texture paths only.")

    for root in roots or ():
        verify(root)
    for node in cmds.ls(type="file") or []:
        verify(cmds.getAttr(node + ".fileTextureName") or "")
        for field in ("mmdModernModel", "mmdModernOriginal", "mmdModernOverride"):
            if cmds.attributeQuery(field, node=node, exists=True):
                value = json.loads(cmds.getAttr(node + "." + field) or '""')
                if value:
                    verify(value)

