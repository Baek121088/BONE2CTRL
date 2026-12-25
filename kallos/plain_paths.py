# -*- coding: utf-8 -*-
"""Folders whose whole path is plain English letters.

On Windows, Maya cannot load a Python plug-in from a path with other letters in it, and some
renderers cannot read pictures from one. Such paths are common: an account name in Korean or
Japanese, or a Documents folder kept in OneDrive ("OneDrive/<Documents in the language of Windows>").
"""

import os
import shutil
import tempfile
import zlib


def _writable(folder):
    """The folder exists (or was just made) and takes a new file."""
    try:
        os.makedirs(folder, exist_ok=True)
        handle, name = tempfile.mkstemp(prefix="b2c_", dir=folder)
        os.close(handle)
        os.remove(name)
        return True
    except OSError:
        return False


def folders(name):
    """Places for `name`, best first: the temp folder, then folders every Windows account has."""
    out = [os.path.join(tempfile.gettempdir(), "bone2ctrl_" + name)]
    if os.name == "nt":
        drive = os.environ.get("SystemDrive") or "C:"
        # One folder per account, so nobody meets files that belong to somebody else.
        who = "{:08x}".format(zlib.crc32(os.path.expanduser("~").lower().encode("utf-8", "replace")) & 0xffffffff)
        for base in (os.environ.get("ProgramData") or drive + "\\ProgramData",
                     os.environ.get("PUBLIC") or drive + "\\Users\\Public"):
            out.append(os.path.join(base, "BONE2CTRL", who, name))
    return out


def folder(name):
    """The first usable folder with a plain path, or None."""
    for path in folders(name):
        if os.path.realpath(path).isascii() and _writable(path):
            return path
    return None


def _same(a, b):
    try:
        with open(a, "rb") as one, open(b, "rb") as two:
            return one.read() == two.read()
    except OSError:
        return False


def plugin(path):
    """`path`, or an equal copy of that plug-in file that Maya can load."""
    if os.name != "nt" or path.isascii():
        return path
    name = os.path.basename(path)
    for place in folders("plugins")[1:] + folders("plugins")[:1]:  # a folder that stays comes first
        copy = os.path.join(place, name)
        if not os.path.realpath(place).isascii() or not _writable(place):
            continue
        try:
            if not _same(path, copy):
                shutil.copyfile(path, copy)
            if _same(path, copy):
                return copy
        except OSError:
            continue
    return path
