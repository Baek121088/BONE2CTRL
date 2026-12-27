"""Migrate old BONE2CTRL UE materials on toolbox launch and scene open."""
import os
from maya import cmds, utils
import maya.api.OpenMaya as om


def _candidate(shader):
    if not cmds.attributeQuery('ueMaterial', node=shader, exists=True):
        return None
    if cmds.referenceQuery(shader, isNodeReferenced=True) or cmds.lockNode(shader, query=True, lock=True)[0]:
        return None
    plug = shader + '.base'
    src = cmds.connectionInfo(plug, sourceFromDestination=True)
    if not src or not src.endswith('.outColorR') or cmds.getAttr(plug, lock=True):
        return None
    node = src.split('.')[0]
    if cmds.nodeType(node) != 'file':
        return None
    stem = os.path.splitext(os.path.basename(cmds.getAttr(node+'.fileTextureName') or ''))[0]
    if not (stem.lower().endswith('_dynao') or '_dynao' in node.lower()):
        return None
    return node, src, plug


def repair():
    fixed = []
    opened = False
    try:
        for shader in cmds.ls(type='standardSurface') or []:
            try:
                candidate = _candidate(shader)
                if not candidate:
                    continue
                node, src, plug = candidate
                name = 'ue_DynAO'
                dst = shader+'.'+name
                if cmds.objExists(dst) and not cmds.isConnected(node+'.outColor', dst):
                    if cmds.connectionInfo(dst, isDestination=True) or cmds.getAttr(dst, lock=True):
                        continue
                if not opened:
                    cmds.undoInfo(openChunk=True, chunkName='BONE2CTRL Fix UE DynAO')
                    opened = True
                if not cmds.attributeQuery(name, node=shader, exists=True):
                    cmds.addAttr(shader, ln=name, at='float3', usedAsColor=True)
                    for ch in 'RGB':
                        cmds.addAttr(shader, ln=name+ch, at='float', parent=name)
                if not cmds.isConnected(node+'.outColor', dst):
                    cmds.connectAttr(node+'.outColor', dst)
                cmds.disconnectAttr(src, plug)
                try:
                    cmds.setAttr(plug, 1.0)
                except RuntimeError:
                    cmds.connectAttr(src, plug)
                    raise
                fixed.append(shader)
            except RuntimeError as exc:
                cmds.warning('BONE2CTRL: %s (%s)' % (shader, exc))
    finally:
        if opened:
            cmds.undoInfo(closeChunk=True)
    if fixed:
        print('BONE2CTRL restored DynAO materials: ' + ', '.join(fixed))
    return fixed


class SceneRepair:
    def __init__(self):
        self.callback = om.MSceneMessage.addCallback(om.MSceneMessage.kAfterOpen, self._after_open)
        from .. import char_light, text_guard
        char_light.watch_exports()
        text_guard.watch()
        self._run()

    def _after_open(self, *_):
        if cmds.about(batch=True):
            self._run()
        else:
            utils.executeDeferred(self._run)

    def _run(self):
        if self.callback is not None:
            from . import maya_textures, ue_alpha, ue_eye, ue_sides
            from .. import text_guard
            text_guard.restore()
            maya_textures.leave_temp()
            repair()
            ue_eye.repair()
            ue_alpha.repair()
            ue_sides.repair()
            ue_sides.hide_shadows()
            from .. import char_light
            char_light.on_open()

    def close(self):
        if self.callback is not None:
            om.MMessage.removeCallback(self.callback)
            self.callback = None
