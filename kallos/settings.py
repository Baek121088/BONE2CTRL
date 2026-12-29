# -*- coding: utf-8 -*-
"""Persistent toolbox settings (one JSON optionVar, survives Maya restarts)."""

import json

from maya import cmds

_VAR = "kallosSettings"

DEFAULTS = {
    "language": "",              # "" = follow Maya's UI language on first start
    "theme": "max",              # "max" (3ds Max dark) or "maya" (Maya default)
    "show_help": True,           # page descriptions and helper notes
    "expand_advanced": False,    # open "Advanced" sections by default
    "remember_page": True,
    "last_page": "ai",
    # rig build safety
    "reuse_existing_fk": True,
    "adopt_existing_fk": True,
    "disconnect_existing": True,
    # naming
    "left_tokens": "_L, L_, hidari",
    "right_tokens": "_R, R_, migi",
    "org_master": "RIG_MASTER_grp",
    "org_controls": "Controls_grp",
    "org_constraints": "Constraints_grp",
    # character light: on for every import, brightness of the shade and strength of the light
    "character_light": True,
    "light_shade": 0.9,
    "light_strength": 0.5,
    # AI page: provider, model and effort per provider, address, last folder (keys: autorig/keys.py)
    "ai": {},
    # new versions on GitHub: look when the window opens, the last answer, the version the user has hidden
    "updates": True,
    "update_last": {},
    "update_hidden": "",
    # size of the window in percent, for each screen; a screen that is not here gets the size that fits it (ui_scale.py)
    "ui_scale": {},
    # export to Blender and Unreal: the Blender the user has chosen ("" = look for it), what was chosen last
    "blender_path": "",
    "export": {},
    # Advanced Skeleton NameMatcher custom folder override (empty = auto-detect)
    "as_namematcher_dir": "",
}

_CACHE = {}


def load():
    if _CACHE:
        return dict(_CACHE)
    data = dict(DEFAULTS)
    try:
        if cmds.optionVar(exists=_VAR):
            stored = json.loads(cmds.optionVar(q=_VAR) or "{}")
            if isinstance(stored, dict):
                data.update({k: v for k, v in stored.items() if k in DEFAULTS})
    except Exception:
        pass
    _CACHE.clear()
    _CACHE.update(data)
    return dict(data)


def get(key):
    return load().get(key, DEFAULTS.get(key))


def save(values):
    data = load()
    data.update({k: v for k, v in values.items() if k in DEFAULTS})
    _CACHE.clear()
    _CACHE.update(data)
    try:
        cmds.optionVar(sv=(_VAR, json.dumps(data, ensure_ascii=False)))
    except Exception:
        pass
    return dict(data)


def set_value(key, value):
    return save({key: value})


def reset():
    _CACHE.clear()
    try:
        cmds.optionVar(remove=_VAR)
    except Exception:
        pass
    return load()
