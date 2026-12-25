"""Cut the see-through parts of UE materials out: nets, lace, hair tips, tears."""
import json
from pathlib import Path
from maya import cmds as c
import maya.api.OpenMaya as om
from . import maya_textures as mt
from .maya_bridge import _read_image_alpha
from .ue_materials import blend, catalog

# Nearly every UE material is of the masked kind, skin and face too. Only those that really lose some of their area
# are changed, because Maya draws a material with opacity in its slower transparent pass.
LEAST = .001
# In the picture of a see-through material the parts that are kept are solid. Other games (Wuthering Waves) keep the
# painted shadow in the same channel: 0 in the shade and about .4 everywhere else. Cutting that takes the neck away.
SOLID, ENOUGH = .75, .25  # alpha that counts as solid, share of the kept surface that has to be solid
STEP, MOST = 6, 24  # distance of the points looked at in pixels of the image, points along one edge


def _inside(n, known={}):
    """The middles of the n*n small triangles a triangle can be divided into, as barycentric weights."""
    if n not in known:
        up = [(i+1/3., j+1/3.) for i in range(n) for j in range(n-i)]
        down = [(i+2/3., j+2/3.) for i in range(n) for j in range(n-i-1)]
        known[n] = [(x/n, y/n, 1-(x+y)/n) for x, y in up+down]
    return known[n]


def _base(shader):
    f = (c.listConnections(shader+'.baseColor', source=True, destination=False, type='file') or [None])[0]
    return f if f and c.objExists(f+'.mmdModernModel') else None


def _free(shader):
    """Nobody has set or connected the opacity yet."""
    if c.referenceQuery(shader, isNodeReferenced=True) or c.lockNode(shader, query=True, lock=True)[0]:
        return False
    plugs = [shader+'.opacity'] + [shader+'.opacity'+ch for ch in 'RGB']
    return not any(c.connectionInfo(p, isDestination=True) or c.getAttr(p, lock=True) for p in plugs) \
        and all(abs(v-1) < 1e-6 for v in c.getAttr(shader+'.opacity')[0])


def removed(shader, image, clip):
    """Share of the surface with this shader where the alpha of the image is below `clip`. 0 if the alpha is no opacity."""
    data = _read_image_alpha(image)
    if data is None:
        return 0.
    w, h, alpha = data
    limit, full, cut, solid, total = clip*255, SOLID*255, 0., 0., 0.
    for sg in c.listConnections(shader+'.outColor', source=False, destination=True, type='shadingEngine') or []:
        members = om.MSelectionList()
        for m in c.sets(sg, query=True) or []:
            members.add(m)
        for i in range(members.length()):
            path, comp = members.getComponent(i)
            if not path.hasFn(om.MFn.kMesh):
                continue
            fn = om.MFnMesh(path)
            us, vs = fn.getUVs()
            points = fn.getPoints()
            faces = om.MItMeshPolygon(path) if comp.isNull() else om.MItMeshPolygon(path, comp)
            while not faces.isDone():
                corners = faces.getVertices()
                if faces.hasUVs():
                    ids = [faces.getUVIndex(k) for k in range(len(corners))]
                    for k in range(1, len(ids)-1):
                        a, b, d = 0, k, k+1
                        p, q, r = (points[corners[x]] for x in (a, b, d))
                        area = ((q-p) ^ (r-p)).length()
                        total += area
                        u1, u2, u3 = us[ids[a]], us[ids[b]], us[ids[d]]
                        v1, v2, v3 = vs[ids[a]], vs[ids[b]], vs[ids[d]]
                        size = max((max(u1, u2, u3)-min(u1, u2, u3))*w, (max(v1, v2, v3)-min(v1, v2, v3))*h)
                        spots = _inside(min(MOST, max(2, int(size/STEP)+1)))
                        seen = [alpha[int((v1*x+v2*y+v3*z) % 1*h) % h*w + int((u1*x+u2*y+u3*z) % 1*w) % w]
                                for x, y, z in spots]
                        cut += area*sum(a < limit for a in seen)/len(spots)
                        solid += area*sum(a >= full for a in seen)/len(spots)
                faces.next()
    if solid < ENOUGH*(total-cut):
        return 0.
    return cut/total if total else 0.


def apply(shader, how):
    """Cut `shader` out if its material asks for it (`how` is from ue_materials.blend). The new node, or None."""
    f = _base(shader)
    if not how or not how['cut'] or not f or not _free(shader):
        return None
    # The answer is kept, so somebody who takes the cutout off later keeps it that way.
    share = removed(shader, c.getAttr(f+'.fileTextureName') or '', how['clip'])
    mt.metadata(shader, 'ueAlpha', '%.4f' % share)
    mt.metadata(shader, 'ueAlphaSolid', '1')
    if share < LEAST:
        return None
    node = c.shadingNode('condition', asUtility=True, skipSelect=True, name=shader.split(':')[-1]+'_alphaCut')
    c.connectAttr(f+'.outAlpha', node+'.firstTerm')
    c.setAttr(node+'.secondTerm', how['clip'])
    c.setAttr(node+'.operation', 3)  # greater or equal
    c.setAttr(node+'.colorIfTrue', 1, 1, 1, type='double3')
    c.setAttr(node+'.colorIfFalse', 0, 0, 0, type='double3')
    c.connectAttr(node+'.outColor', shader+'.opacity')
    return node


def sort_layers():
    """Maya's default order of transparent faces is wrong inside one mesh, so the depth is looked at instead."""
    c.setAttr('hardwareRenderingGlobals.transparencyAlgorithm', 3)
    c.setAttr('hardwareRenderingGlobals.transparencyQuality', 1.0)


def _wrong(shader):
    """The cutout made by an earlier version from an alpha that is no opacity, or None. Looked at once."""
    if not c.objExists(shader+'.ueAlpha') or c.objExists(shader+'.ueAlphaSolid') \
            or c.referenceQuery(shader, isNodeReferenced=True) or c.lockNode(shader, query=True, lock=True)[0]:
        return None
    f = _base(shader)
    nodes = c.listConnections(shader+'.opacity', source=True, destination=False, type='condition') or []
    if not f or not nodes or '_alphaCut' not in nodes[0] or c.getAttr(shader+'.opacity', lock=True) \
            or not c.isConnected(f+'.outAlpha', nodes[0]+'.firstTerm') \
            or c.referenceQuery(nodes[0], isNodeReferenced=True) or c.lockNode(nodes[0], query=True, lock=True)[0]:
        return None
    image = c.getAttr(f+'.fileTextureName') or ''
    if _read_image_alpha(image) is None:
        return None  # the picture is not there now: nobody can tell
    if removed(shader, image, c.getAttr(nodes[0]+'.secondTerm')) > 0:
        mt.metadata(shader, 'ueAlphaSolid', '1')
        return None
    return nodes[0]


def repair():
    """Characters imported before the cutout was known. Needs the material files next to the model."""
    fixed, filled, folders, opened = [], [], {}, False
    try:
        for shader in c.ls(type='standardSurface') or []:
            try:
                node = _wrong(shader)
                if node:
                    if not opened:
                        c.undoInfo(openChunk=True, chunkName='BONE2CTRL UE cutout')
                        opened = True
                    c.disconnectAttr(node+'.outColor', shader+'.opacity')
                    c.setAttr(shader+'.opacity', 1, 1, 1, type='float3')
                    if not c.listConnections(node+'.outColor', source=False, destination=True):
                        c.delete(node)
                    mt.metadata(shader, 'ueAlpha', '0.0000')
                    mt.metadata(shader, 'ueAlphaSolid', '1')
                    filled.append(shader)
                    continue
                if not c.objExists(shader+'.ueMaterial') or c.objExists(shader+'.ueAlpha'):
                    continue
                f = _base(shader)
                if not f or not _free(shader):
                    continue
                folder = Path(json.loads(c.getAttr(f+'.mmdModernModel'))).parent
                if folder not in folders:
                    folders[folder] = catalog(folder, ()) if folder.is_dir() else ({}, {})
                name = c.getAttr(shader+'.ueMaterial') or ''
                how = blend(folders[folder][1].get(name.lower()))
                if not how or not how['cut']:
                    continue
                if not opened:
                    c.undoInfo(openChunk=True, chunkName='BONE2CTRL UE cutout')
                    opened = True
                if apply(shader, how):
                    fixed.append(shader)
            except (RuntimeError, ValueError, TypeError, OSError) as exc:
                c.warning('BONE2CTRL %s: %s' % (shader, exc))
        if fixed:
            sort_layers()
    finally:
        if opened:
            c.undoInfo(closeChunk=True)
    if fixed:
        print('BONE2CTRL cut the see-through parts out: ' + ', '.join(fixed))
    if filled:
        print('BONE2CTRL brought back what was cut out by mistake: ' + ', '.join(filled))
    return fixed + filled
