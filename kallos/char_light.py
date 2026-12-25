# -*- coding: utf-8 -*-
"""Character light: faces and clothes stay readable from every side, as in MMD.

Maya's materials turn black where no light arrives. MMD adds an even brightness to every material and only a part of
the picture depends on the light. The same is done here inside the materials: color * (shade + light * angle).
No light is added to the scene, so the viewport mode, the user's own lights and the render settings stay as they are.

One `network` node holds the numbers for all materials. Every node added carries MARK, and what was there before
stays connected to it, so turning the light off gives the old material back even after nodes were renamed.
"""
import contextlib
import json

from maya import cmds
import maya.api.OpenMaya as om

from . import settings

NODE = "BONE2CTRL_Light"
MARK = "b2cLight"
NEW = ("standardSurface", "aiStandardSurface")
OLD = ("lambert", "blinn", "phong", "phongE")
# Maya's default light has an intensity of pi, and the old materials do not divide by it as the newer ones do.
OLD_LIGHT = 0.4
listener = None  # called after the light was switched, by the button in the window
DEFAULTS = ("lambert1", "standardSurface1", "openPBR_shader1")


@contextlib.contextmanager
def _chunk(name):
    cmds.undoInfo(openChunk=True, chunkName="BONE2CTRL " + name)
    try:
        yield
    finally:
        cmds.undoInfo(closeChunk=True)


def _marked(node):
    return cmds.attributeQuery(MARK, node=node, exists=True)


def _source(plug):
    """What is connected to exactly this plug ("" = nothing)."""
    if not cmds.connectionInfo(plug, isExactDestination=True):
        return ""
    return cmds.connectionInfo(plug, sourceFromDestination=True)


def _owner(plug):
    return plug.split(".")[0]


def _is_old(shader):
    return cmds.nodeType(shader) in OLD


# -- the numbers -------------------------------------------------------------------------------------
def controls():
    """Nodes with the numbers. More than one when a lit scene was imported into another one."""
    return [n for n in cmds.ls(type="network") or [] if _marked(n)]


def _write(node, shade, light):
    for attr, value in (("shade", shade), ("light", light), ("lightOld", light * OLD_LIGHT)):
        cmds.setAttr(node + "." + attr, value)


def _need_control():
    for node in controls():
        if not cmds.referenceQuery(node, isNodeReferenced=True):
            return node
    node = cmds.createNode("network", name=NODE, skipSelect=True)
    for attr in (MARK, "shade", "light", "lightOld"):
        cmds.addAttr(node, longName=attr, attributeType="double")
    _write(node, settings.get("light_shade"), settings.get("light_strength"))
    return node


def set_values(shade, light):
    """Brightness of the side without light, and what the light adds to it."""
    with _chunk("Character light brightness"):
        for node in controls():
            if not cmds.referenceQuery(node, isNodeReferenced=True):
                _write(node, shade, light)


# -- which materials ---------------------------------------------------------------------------------
def shaders():
    """Every material of a kind this can light."""
    return [s for s in cmds.ls(materials=True) or [] if cmds.nodeType(s) in NEW + OLD]


def _ours(shader):
    """Imported with BONE2CTRL."""
    return any(cmds.attributeQuery(a, node=shader, exists=True) for a in ("ueMaterial", "vrm_material", "namae"))


def _open(shader):
    return shader not in DEFAULTS and not cmds.referenceQuery(shader, isNodeReferenced=True) \
        and not cmds.lockNode(shader, query=True, lock=True)[0]


def _own_light(shader):
    """Unlit and toon materials of VRM already carry their shade color."""
    if _is_old(shader):
        return False
    if cmds.attributeQuery("vrm_material", node=shader, exists=True):
        try:
            kind = json.loads(cmds.getAttr(shader + ".vrm_material") or "{}").get("shading")
        except ValueError:
            kind = ""
        if kind in ("mtoon", "unlit") and cmds.getAttr(shader + ".emission") and _source(shader + ".emissionColor"):
            return True
    return not _source(shader + ".base") and not cmds.getAttr(shader + ".base")


def materials():
    """Materials of the characters that the light is for: imported with BONE2CTRL or on a skinned mesh."""
    skinned = set()
    for skin in cmds.ls(type="skinCluster") or []:
        for shape in cmds.skinCluster(skin, query=True, geometry=True) or []:
            for sg in cmds.listConnections(shape, type="shadingEngine", source=False, destination=True) or []:
                skinned.update(cmds.listConnections(sg + ".surfaceShader", source=True, destination=False) or [])
    return [s for s in shaders() if (s in skinned or _ours(s)) and _open(s) and not _own_light(s)]


def lit(shader):
    source = _source(shader + "." + _names(shader)[0])
    return bool(source) and _marked(_owner(source))


def _names(shader):
    """Attributes for: weight of the light, own glow, color."""
    return ("diffuse", "incandescence", "color") if _is_old(shader) else ("base", "emissionColor", "baseColor")


def _why_not(shader):
    """Reason why this material could not be given back later, or None."""
    weight, glow, _color = _names(shader)
    plugs = [shader + "." + a for a in (weight, glow) + (() if _is_old(shader) else ("emission",))]
    if any(cmds.getAttr(p, lock=True) for p in plugs):
        return "locked"
    if any(_source(shader + "." + glow + ch) for ch in "RGB"):
        return glow + " is connected channel by channel"
    if len(plugs) > 2 and _source(plugs[2]):
        return "emission is connected"
    return None


# -- one material ------------------------------------------------------------------------------------
def _helper(kind, shader, use):
    node = cmds.shadingNode(kind, asUtility=True, skipSelect=True, name="{}_{}".format(shader.split(":")[-1], use))
    cmds.addAttr(node, longName=MARK, attributeType="double")
    return node


def _move(source, dest):
    """dest gets what source has: its connection or its value."""
    was = _source(source)
    if was:
        cmds.connectAttr(was, dest, force=True)
        return
    value = cmds.getAttr(source)
    if not isinstance(value, list):
        cmds.setAttr(dest, value)
        return
    cmds.setAttr(dest, *value[0], type="double3")
    node, attr = source.split(".", 1)
    if "[" in attr:
        return
    for kid, ch in zip(cmds.attributeQuery(attr, node=node, listChildren=True) or [], "XYZ"):
        part = _source(node + "." + kid)
        if part:  # a texture on one channel only
            cmds.connectAttr(part, dest + ch, force=True)


def _give_back(source, dest):
    now = _source(dest)
    if now:
        cmds.disconnectAttr(now, dest)
    _move(source, dest)


def _weight(shader, attr, node, light):
    """shader.attr = what it was * light. The same for the shade comes out of outputY."""
    mult = _helper("multiplyDivide", shader, "light")
    for ch, plug in (("X", light), ("Y", "shade")):
        _move(shader + "." + attr, mult + ".input1" + ch)
        cmds.connectAttr(node + "." + plug, mult + ".input2" + ch)
    cmds.connectAttr(mult + ".outputX", shader + "." + attr, force=True)
    return mult


def _light(shader, node):
    weight, own, color = _names(shader)
    mult = _weight(shader, weight, node, "lightOld" if _is_old(shader) else "light")
    fill, glow = _helper("multiplyDivide", shader, "fill"), _helper("multiplyDivide", shader, "glow")
    total = _helper("plusMinusAverage", shader, "shade")
    _move(shader + "." + color, fill + ".input1")
    if _is_old(shader):
        # incandescence shines through transparent parts, so it is multiplied by the opacity.
        veil, clear = _helper("multiplyDivide", shader, "veil"), _source(shader + ".transparency")
        if clear.endswith(".outTransparency"):
            # Arnold reads outTransparency the other way round when it goes into another node.
            for ch in "XYZ":
                cmds.connectAttr(_owner(clear) + ".outAlpha", veil + ".input1" + ch)
        else:
            opacity = _helper("reverse", shader, "opacity")
            _move(shader + ".transparency", opacity + ".input")
            cmds.connectAttr(opacity + ".output", veil + ".input1")
        for ch in "XYZ":
            cmds.connectAttr(node + ".shade", veil + ".input2" + ch)
        cmds.connectAttr(veil + ".output", fill + ".input2")
        amount = 1.0
    else:
        for ch in "XYZ":
            cmds.connectAttr(mult + ".outputY", fill + ".input2" + ch)
        amount = cmds.getAttr(shader + ".emission")
        cmds.setAttr(shader + ".emission", 1)
    cmds.connectAttr(fill + ".output", total + ".input3D[0]")
    # What the material sent out before is added on top.
    cmds.setAttr(glow + "." + MARK, amount)
    _move(shader + "." + own, glow + ".input1")
    cmds.setAttr(glow + ".input2", amount, amount, amount, type="double3")
    cmds.connectAttr(glow + ".output", total + ".input3D[1]")
    cmds.connectAttr(total + ".output3D", shader + "." + own, force=True)


def _before(node, seen):
    """The nodes of the light that feed this one."""
    seen.append(node)
    for n in cmds.listConnections(node, source=True, destination=False) or []:
        if n not in seen and _marked(n) and cmds.nodeType(n) != "network":
            _before(n, seen)
    return seen


def _agree(source, dest):
    """Is dest still fed by the same texture or value as source?"""
    was, now = _source(source), _source(dest)
    if was or now:
        return was == now
    node, attr = source.split(".", 1)
    parts = [(_source(node + "." + kid), _source(dest + ch))
             for kid, ch in zip(cmds.attributeQuery(attr, node=node, listChildren=True) or [], "XYZ")]
    if any(a or b for a, b in parts):
        return all(a == b for a, b in parts)
    return all(abs(a - b) < 1e-5 for a, b in zip(cmds.getAttr(source)[0], cmds.getAttr(dest)[0]))


def _up_to_date(shader):
    _weight_name, own, color = _names(shader)
    source = _source(shader + "." + own)
    if not source or not _marked(_owner(source)):
        return True  # rewired by hand: not ours to change
    fill = _owner(_source(_owner(source) + ".input3D[0]"))
    if not _agree(shader + "." + color, fill + ".input1"):
        return False
    if not _is_old(shader):
        return True
    veil, clear = _owner(_source(fill + ".input2")), _source(shader + ".transparency")
    if clear.endswith(".outTransparency"):
        return _source(veil + ".input1X") == _owner(clear) + ".outAlpha"
    opacity = _source(veil + ".input1")
    return bool(opacity) and _agree(shader + ".transparency", _owner(opacity) + ".input")


def _put_back(shader):
    weight, own, _color = _names(shader)
    mult = _owner(_source(shader + "." + weight))
    source = _source(shader + "." + own)
    gone = [mult]
    if source and _marked(_owner(source)):  # else: rewired by hand since then
        total = _owner(source)
        glow = _owner(_source(total + ".input3D[1]"))
        gone += [n for n in _before(total, []) if n != mult]
        _give_back(glow + ".input1", shader + "." + own)
        if not _is_old(shader):
            cmds.setAttr(shader + ".emission", cmds.getAttr(glow + "." + MARK))
    _give_back(mult + ".input1X", shader + "." + weight)
    for node in gone:
        if cmds.objExists(node):
            cmds.delete(node)


# -- the switch --------------------------------------------------------------------------------------
def _tell():
    if listener is not None:
        listener()


def is_on():
    return any(lit(s) and _open(s) for s in shaders())


def is_locked():
    """A referenced character brings a light that cannot be changed here."""
    return any(lit(s) and not _open(s) for s in shaders())


def refresh():
    """After textures were connected again: let the light use what the materials use now."""
    old = [s for s in shaders() if lit(s) and _open(s) and not _up_to_date(s)]
    if old:
        with _chunk("Character light"):
            node = _need_control()
            for shader in old:
                _put_back(shader)
                _light(shader, node)
    return old


def state():
    """What the switch shows: the scene, or the setting while there is nothing to light."""
    if is_on():
        return True
    return bool(settings.get("character_light")) and not materials()


def turn_on(which=None):
    """Light the given materials (default: those of every character). Number of materials lit now."""
    _after_export()
    allowed = materials()
    todo = [s for s in (allowed if which is None else which) if s in allowed and not lit(s)]
    if not todo:
        return 0
    done = 0
    with _chunk("Character light"):
        node = None
        for shader in todo:
            reason = _why_not(shader)
            if reason:
                print("BONE2CTRL character light: {} left as it is ({})".format(shader, reason))
                continue
            node = node or _need_control()
            _light(shader, node)
            done += 1
    _tell()
    return done


def turn_off():
    """Give every material back what it had. Number of materials."""
    _after_export()
    todo = [s for s in shaders() if lit(s) and _open(s)]
    if not todo:
        return 0
    done = 0
    with _chunk("Character light off"):
        for shader in todo:
            try:
                _put_back(shader)
                done += 1
            except (RuntimeError, ValueError, TypeError) as exc:
                cmds.warning("BONE2CTRL {}: {}".format(shader, exc))
        for node in controls():
            if not cmds.referenceQuery(node, isNodeReferenced=True) and \
                    not cmds.listConnections(node, source=False, destination=True):
                cmds.delete(node)
    _tell()
    return done


def after_import(before):
    """Light what was just imported, unless it is switched off. `before`: shaders() before the import."""
    if settings.get("character_light") or is_on():
        turn_on([s for s in shaders() if s not in before])


def on_open():
    """Follow textures changed by hand, and light characters imported by an older version.

    A scene with lights of its own is left as it is.
    """
    refresh()
    if settings.get("character_light") and not cmds.ls(lights=True) and not is_on():
        turn_on([s for s in shaders() if _ours(s)])


# -- export ------------------------------------------------------------------------------------------
# FBX, OBJ ... cannot store the nodes of the light and would write black materials. While such a file is written the
# materials are as they were before. The nodes stay in the scene, so nothing changes for undo.
_watching = []
_export = {"file": "", "held": []}


def _hold(shader):
    """Show the material without the light. Returns what is needed to put the light back."""
    weight, own, _color = _names(shader)
    mult, total = _source(shader + "." + weight), _source(shader + "." + own)
    if not (total and _marked(_owner(total))):
        return None
    glow = _owner(_source(_owner(total) + ".input3D[1]"))
    _give_back(glow + ".input1", shader + "." + own)
    _give_back(_owner(mult) + ".input1X", shader + "." + weight)
    if not _is_old(shader):
        cmds.setAttr(shader + ".emission", cmds.getAttr(glow + "." + MARK))
    return shader, ((mult, shader + "." + weight), (total, shader + "." + own))


@contextlib.contextmanager
def _unrecorded():
    undo = cmds.undoInfo(query=True, state=True)
    cmds.undoInfo(stateWithoutFlush=False)
    try:
        yield
    finally:
        cmds.undoInfo(stateWithoutFlush=undo)


def _export_check(target, _data=None):
    _export["file"] = target.rawFullName()
    return True


def _before_export(_data=None):
    if _export["file"].lower().endswith((".ma", ".mb")):
        return
    with _unrecorded():
        for shader in shaders():
            if lit(shader) and _open(shader):
                held = _hold(shader)
                if held:
                    _export["held"].append(held)


def _after_export(_data=None):
    held, _export["held"] = _export["held"], []
    if not held:
        return
    with _unrecorded():
        for shader, plugs in held:
            if not all(cmds.objExists(p) for pair in plugs for p in pair):
                continue  # another scene was opened
            for source, dest in plugs:
                cmds.connectAttr(source, dest, force=True)
            if not _is_old(shader):
                cmds.setAttr(shader + ".emission", 1)


def watch_exports():
    """Once per Maya session."""
    if not _watching:
        scene = om.MSceneMessage
        _watching.extend((scene.addCheckFileCallback(scene.kBeforeExportCheck, _export_check),
                          scene.addCallback(scene.kBeforeExport, _before_export),
                          scene.addCallback(scene.kAfterExport, _after_export)))
