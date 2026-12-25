"""Which meshes of a UE character are drawn, and from which side: two-layer cloth from its front only, shadow shapes not at all."""
from maya import cmds as c
import maya.api.OpenMaya as om
from . import ue_parts

MARK = 'ueSides'  # on the shape: looked at already. Somebody who changes the sides later keeps the change.


def _against(fn):
    """Do the faces point the other way than the normals of the character?"""
    points = fn.getPoints()
    normals, total = fn.getVertexNormals(False), 0
    for f in range(0, fn.numPolygons, max(1, fn.numPolygons//2000)):
        ids = fn.getPolygonVertices(f)
        a, b, d = (points[ids[k]] for k in range(3))
        flat = (b-a) ^ (d-a)
        total += 1 if flat*om.MVector(normals[ids[0]]) >= 0 else -1
    return total < 0


def mark(shape, front):
    if not c.objExists(shape+'.'+MARK):
        c.addAttr(shape, ln=MARK, at='bool')
    c.setAttr(shape+'.'+MARK, bool(front))
    if front:
        fn = om.MFnMesh(om.MGlobal.getSelectionListByName(shape).getDagPath(0))
        c.setAttr(shape+'.doubleSided', False)
        c.setAttr(shape+'.opposite', _against(fn))


SHADOW = 'ueShadow'  # on the shape: hidden once. Somebody who shows it again keeps it.


def shadow(shape):
    """Hide a mesh that is only the shape of a shadow."""
    c.addAttr(shape, ln=SHADOW, at='bool')
    c.setAttr(shape+'.'+SHADOW, True)
    c.hide(c.listRelatives(shape, parent=True, fullPath=True)[0])


def hide_shadows():
    """Shadow shapes (..._SMM with MI_..._FS and no picture) of characters imported before this was known."""
    out, users = [], {}
    for shader in c.ls(type='standardSurface') or []:
        if c.objExists(shader+'.ueMaterial'):
            only = (c.getAttr(shader+'.ueMaterial') or '').lower().endswith('_fs') \
                and not c.listConnections(shader+'.baseColor', source=True, destination=False)
            for sg in c.listConnections(shader+'.outColor', source=False, destination=True, type='shadingEngine') or []:
                for shape in c.ls(c.sets(sg, query=True) or [], objectsOnly=True, long=True, type='mesh'):
                    users.setdefault(shape, []).append(only)
    drawn = {s.split('|')[1] for s, rows in users.items() if not all(rows)}
    for shape in sorted(s for s, rows in users.items() if all(rows)):
        top = c.listRelatives(shape, parent=True, fullPath=True)[0]
        name = top.split('|')[-1].split(':')[-1].lower()
        if '_smm' not in name or shape.split('|')[1] not in drawn or c.objExists(shape+'.'+SHADOW) \
                or c.referenceQuery(shape, isNodeReferenced=True) or c.lockNode(shape, query=True, lock=True)[0]:
            continue
        try:
            if c.getAttr(top+'.visibility', settable=True):
                shadow(shape)
                out.append(top.split('|')[-1])
        except RuntimeError as exc:
            c.warning('BONE2CTRL %s: %s' % (shape, exc))
    if out:
        print('BONE2CTRL hides what is only the shape of a shadow: ' + ', '.join(out))
    return out


def _bind(shape):
    """The mesh before the skin and the morphs: a pose must not change the answer."""
    faces = c.polyEvaluate(shape, face=True)
    top = c.listRelatives(shape, parent=True, fullPath=True)[0]
    for s in c.listRelatives(top, shapes=True, fullPath=True, type='mesh') or []:
        if c.getAttr(s+'.intermediateObject') and c.polyEvaluate(s, face=True) == faces:
            return s
    return shape


def repair():
    """Characters imported before this was known."""
    fixed, opened, shapes = [], False, set()
    for shader in c.ls(type='standardSurface') or []:
        if c.objExists(shader+'.ueMaterial'):
            for sg in c.listConnections(shader+'.outColor', source=False, destination=True, type='shadingEngine') or []:
                shapes.update(c.ls(c.sets(sg, query=True) or [], objectsOnly=True, long=True, type='mesh'))
    try:
        for shape in sorted(shapes):
            try:
                if c.objExists(shape+'.'+MARK) or c.referenceQuery(shape, isNodeReferenced=True) \
                        or c.lockNode(shape, query=True, lock=True)[0] or not c.getAttr(shape+'.doubleSided') \
                        or c.getAttr(shape+'.doubleSided', lock=True):
                    continue
                fn = om.MFnMesh(om.MGlobal.getSelectionListByName(_bind(shape)).getDagPath(0))
                corners = fn.getTriangles()[1]
                both = ue_parts.layered([(p.x, p.y, p.z) for p in fn.getPoints()], list(corners))
                if not opened:
                    c.undoInfo(openChunk=True, chunkName='BONE2CTRL UE cloth sides')
                    opened = True
                front = len(both) >= ue_parts.LEAST*len(corners)/3. and bool(both)
                mark(shape, front)
                if front:
                    fixed.append(shape.split('|')[-1])
            except (RuntimeError, ValueError, TypeError) as exc:
                c.warning('BONE2CTRL %s: %s' % (shape, exc))
    finally:
        if opened:
            c.undoInfo(closeChunk=True)
    if fixed:
        print('BONE2CTRL draws the two-layer cloth from its front only: ' + ', '.join(fixed))
    return fixed
