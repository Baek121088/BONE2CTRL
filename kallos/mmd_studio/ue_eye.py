"""Avoid projecting the shared eye overlay atlas onto the cornea shell."""
import json
import re
from pathlib import Path
from maya import cmds as c


def shared_overlay(name, path):
    match = re.fullmatch(r'MI_(.+)_Cornea(\d+)_(.+)', name, re.I)
    if not match:
        return False
    expected = 'T_%s_EyeTrans%s_%s_D' % match.groups()
    return Path(path).stem.lower() == expected.lower()


def _candidate(shader):
    if not c.objExists(shader+'.ueMaterial') or not c.objExists(shader+'.mmdModernTextures'):
        return None
    name = c.getAttr(shader+'.ueMaterial') or ''
    if '_cornea' not in name.lower() or c.referenceQuery(shader, isNodeReferenced=True):
        return None
    f = c.connectionInfo(shader+'.mmdModernTextures', sourceFromDestination=True).split('.')[0]
    if not f or c.nodeType(f) != 'file' or not c.isConnected(f+'.outColor', shader+'.baseColor'):
        return None
    if c.objExists(f+'.mmdModernOverride') or not c.objExists(f+'.mmdModernOriginal'):
        return None
    original = json.loads(c.getAttr(f+'.mmdModernOriginal'))
    if not shared_overlay(name, original) or c.lockNode(shader, q=True, lock=True)[0]:
        return None
    current = c.getAttr(f+'.fileTextureName') or ''
    if not shared_overlay(name, current):
        return None
    if c.getAttr(shader+'.opacity', lock=True):
        return None
    for ch in 'RGB':
        dest = shader+'.opacity'+ch
        if c.getAttr(dest, lock=True) or not c.isConnected(f+'.outAlpha', dest):
            return None
    return f+'.outAlpha'


def repair():
    fixed = []
    opened = False
    try:
        for shader in c.ls(type='standardSurface') or []:
            try:
                src = _candidate(shader)
                if not src:
                    continue
                if not opened:
                    c.undoInfo(openChunk=True, chunkName='BONE2CTRL Repair UE Cornea')
                    opened = True
                detached = []
                try:
                    for ch in 'RGB':
                        dest = shader+'.opacity'+ch
                        c.disconnectAttr(src, dest)
                        detached.append(dest)
                    c.setAttr(shader+'.opacity', 0, 0, 0, type='float3')
                except RuntimeError:
                    for dest in detached:
                        c.connectAttr(src, dest)
                    raise
                fixed.append(shader)
            except (RuntimeError, ValueError, TypeError) as exc:
                c.warning('BONE2CTRL %s: %s' % (shader, exc))
    finally:
        if opened:
            c.undoInfo(closeChunk=True)
    return fixed


def onMayaDroppedPythonFile(*args):
    fixed = repair()
    print('BONE2CTRL UE corneas repaired: %d %s' % (len(fixed), ', '.join(fixed)))
    if not c.about(batch=True):
        c.inViewMessage(amg='BONE2CTRL | UE corneas repaired: %d' % len(fixed),
                        pos='midCenter', fade=True)


if __name__ == '__main__':
    onMayaDroppedPythonFile()
