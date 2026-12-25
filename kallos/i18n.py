# -*- coding: utf-8 -*-
"""Interface language (English / 한국어 / 日本語 / 简体中文).

Source strings are English and double as lookup keys:  T("Build rig").
Translations live in translations.py as  {english: (korean, japanese, chinese)}.
A missing entry falls back to English, so the UI never shows a blank.
"""

from . import settings

LANGUAGES = (
    ("en", "English"),
    ("ko", "한국어"),
    ("ja", "日本語"),
    ("zh", "简体中文"),
)
_INDEX = {"ko": 0, "ja": 1, "zh": 2}
_STATE = {"lang": None}


def _detect_maya_language():
    try:
        from maya import cmds

        code = (cmds.about(uiLanguage=True) or "").lower()
    except Exception:
        code = ""
    for prefix, lang in (("ko", "ko"), ("ja", "ja"), ("zh", "zh")):
        if code.startswith(prefix):
            return lang
    return "en"


def language():
    if _STATE["lang"] is None:
        lang = settings.get("language") or _detect_maya_language()
        _STATE["lang"] = lang if lang in dict(LANGUAGES) else "en"
    return _STATE["lang"]


def set_language(lang):
    lang = lang if lang in dict(LANGUAGES) else "en"
    _STATE["lang"] = lang
    settings.set_value("language", lang)


def T(text):
    """Translate an English source string into the current language."""
    lang = language()
    if lang == "en" or not text:
        return text
    from .translations import TR

    row = TR.get(text)
    if not row:
        return text
    val = row[_INDEX[lang]]
    return val or text


def missing(keys, lang):
    """Keys without a translation for `lang` (used by tests)."""
    from .translations import TR

    idx = _INDEX[lang]
    return [k for k in keys if not (TR.get(k) and TR[k][idx])]
