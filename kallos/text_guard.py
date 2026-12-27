"""Keeps Japanese and Chinese texts of a scene readable in .ma files.

Maya writes a .ma file in the encoding of the computer. A text with a character that this encoding does not have is
saved as "??" or cut off: on a Korean Windows many Chinese and some Japanese bone, material and morph names are lost
that way. Before a scene is saved, each such text gets a copy in plain ASCII beside it; after the scene is opened, imported or
referenced, the texts that lost characters are put back from it.
"""

import re
from contextlib import contextmanager
from urllib.parse import quote, unquote

import maya.api.OpenMaya as om
import maya.cmds as cmds
import maya.utils as utils

from .math_utils import nodes_with_attr

_COPY = "_ascii"
# every text attribute of the tool that can hold a name in its own language
_ATTRS = ("namae", "namae_en", "mmdOrigName", "mmdOrigNamespace", "mmdMorphInfo", "rtFacialAIPlan",
          "rtJointBrowAttrs", "rtJointBrowMap", "apexChainLibraryJson")
_PLAIN = "".join(chr(i) for i in range(32, 127) if chr(i) not in '%"\\')
_watching = []
_waiting = []


def _nodes(attr):
    return nodes_with_attr(attr)


def _rows():
    for attr in _ATTRS:
        for node in _nodes(attr):
            yield node, attr
    for node in cmds.ls(type="file") or []:
        yield node, "fileTextureName"


def _text(node, attr):
    try:
        return cmds.getAttr(node + "." + attr) or ""
    except (RuntimeError, ValueError, TypeError):
        return ""


def _foreign(text):
    return any(ord(ch) > 126 for ch in text)


def _is_damaged(text, whole, edited=False):
    """Whether `text` is what a .ma file made of `whole`.

    Maya turns the characters of such a text into "?", or into a plain letter close to them, or cuts the text off
    after as many bytes as it had characters. `edited`: the user may have shortened it, so only "?" counts.
    """
    def same(part):
        lost = "[?]{1,2}" if edited else "[ -~]{1,2}"
        return re.match("".join("(?:%s|%s)" % (re.escape(ch), lost) if ord(ch) > 126 else re.escape(ch) for ch in part)
                        + r"\Z", text) is not None

    if text == whole or not _foreign(whole):
        return False
    if len(text) <= 2 * len(whole) and same(whole):
        return True
    size = len(whole.encode("utf-16-le", "replace")) // 2
    width = sum(2 if ord(ch) > 126 else 1 for ch in text)
    return not edited and size - 2 <= width <= size + 1 and any(
        same(whole[:n]) for n in range(max(1, len(text) - 2), min(len(text), len(whole) - 1) + 1))


@contextmanager
def _unrecorded():
    """Neither an undo step nor a reason to ask for saving."""
    state = cmds.undoInfo(query=True, state=True)
    changed = cmds.file(query=True, modified=True)
    cmds.undoInfo(stateWithoutFlush=False)
    try:
        yield
    finally:
        cmds.undoInfo(stateWithoutFlush=state)
        if not changed:
            cmds.file(modified=False)


def _write(node, attr, value):
    space = cmds.getAttr(node + ".colorSpace") if attr == "fileTextureName" else None
    cmds.setAttr(node + "." + attr, value, type="string")
    if space is not None:  # a new path may choose another one
        cmds.setAttr(node + ".colorSpace", space, type="string")


def restore(edited=False):
    """Put back the texts that lost characters in a .ma file. Returns how many. `edited`: see _is_damaged."""
    found = []
    for attr in _ATTRS + ("fileTextureName",):
        for node in _nodes(attr + _COPY):
            whole = unquote(_text(node, attr + _COPY))
            if whole and _is_damaged(_text(node, attr), whole, edited):
                found.append((node, attr, whole))
    done = 0
    if found:
        with _unrecorded():
            for node, attr, whole in found:
                try:
                    _write(node, attr, whole)
                    done += 1
                except (RuntimeError, ValueError):
                    pass  # locked
    return done


def keep():
    """Write the ASCII copies, before the scene is saved."""
    restore(edited=True)
    todo = []
    for node, attr in _rows():
        text = _text(node, attr)
        has = cmds.attributeQuery(attr + _COPY, node=node, exists=True)
        if not has and not _foreign(text):
            continue
        copy = quote(text, safe=_PLAIN) if _foreign(text) else ""
        if (_text(node, attr + _COPY) if has else None) != copy and not cmds.referenceQuery(node, isNodeReferenced=True):
            todo.append((node, attr + _COPY, copy, has))
    if not todo:
        return
    with _unrecorded():
        for node, attr, copy, has in todo:
            try:
                if not has:
                    cmds.addAttr(node, longName=attr, dataType="string", hidden=True)
                cmds.setAttr(node + "." + attr, copy, type="string")
            except (RuntimeError, ValueError):
                pass  # locked


def _safely(call):
    def run(*_args):
        try:
            call()
        except Exception as exc:  # opening and saving a scene must never fail because of this
            print("BONE2CTRL names: %s" % exc)
    return run


def _soon():
    if cmds.about(batch=True):
        restore()
    elif not _waiting:
        _waiting.append(1)

        def run():
            _waiting.clear()
            _safely(restore)()
        utils.executeDeferred(run)


def watch():
    """Once per Maya session."""
    if not _watching:
        m = om.MSceneMessage
        _watching.append(m.addCallback(m.kBeforeSave, _safely(keep)))
        for kind in (m.kAfterOpen, m.kAfterImport, m.kAfterCreateReference, m.kAfterLoadReference):
            _watching.append(m.addCallback(kind, _safely(_soon)))
