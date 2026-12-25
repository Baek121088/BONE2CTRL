# -*- coding: utf-8 -*-
"""API keys. On Windows they are encrypted for the signed-in user (DPAPI). Elsewhere they last until Maya closes."""

import base64
import json
import os
import sys

from maya import cmds

_SESSION = {}
ENV = {"openrouter": "OPENROUTER_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "custom": "OPENAI_API_KEY"}


def _file():
    return os.path.join(cmds.internalVar(userPrefDir=True), "bone2ctrl_keys.json")


def _crypt(data, protect):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    buffer = ctypes.create_string_buffer(data, len(data))
    source, out = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char))), Blob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    fn.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                   wintypes.DWORD, ctypes.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    if not fn(ctypes.byref(source), None, None, None, None, 0x1, ctypes.byref(out)):  # 0x1: never show a window
        raise OSError("Windows could not {} the key".format("encrypt" if protect else "decrypt"))
    try:
        return ctypes.string_at(out.data, out.size)
    finally:
        free = ctypes.WinDLL("kernel32").LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(out.data)


def _read():
    try:
        with open(_file(), "r", encoding="ascii") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def can_store():
    return sys.platform == "win32"


def save(service, key):
    """An empty key removes the stored one."""
    key = (key or "").strip()
    _SESSION.pop(service, None)
    if key:
        _SESSION[service] = key
    if not can_store():
        return
    stored = _read()
    stored.pop(service, None)
    if key:
        stored[service] = base64.b64encode(_crypt(key.encode("utf-8"), True)).decode("ascii")
    if stored or os.path.exists(_file()):
        with open(_file(), "w", encoding="ascii") as f:
            json.dump(stored, f)


def load(service):
    if service in _SESSION:
        return _SESSION[service]
    stored = _read().get(service)
    if stored and can_store():
        try:
            _SESSION[service] = _crypt(base64.b64decode(stored), False).decode("utf-8")
            return _SESSION[service]
        except (OSError, ValueError):
            pass  # copied from another computer or user
    return os.environ.get(ENV.get(service, ""), "").strip()


def where(service):
    """'saved', 'environment' or ''."""
    if service in _SESSION or service in _read():
        return "saved" if load(service) else ""
    return "environment" if load(service) else ""
