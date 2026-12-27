"""Build UEModel parts with a shared bind skeleton in Maya."""
from types import SimpleNamespace as NS
import math
from maya import cmds as c
import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma
from ..vrm_maya.util import node_mobject, dag_path
from ..vrm_maya.deformers import build_blendshape
from . import ue_parts, ue_sides
from .ue_materials import prepare, shadows
from .ue_shaders import Materials, clean


def vectors(a,m,scale=1):
    # UE X,Y,Z -> Maya X,Z,Y. Pre-v8 archives already mirror Y.
    depth = scale if m.version >= 8 else -scale
    return [(x*scale,z*scale,y*depth) for x,y,z in a]


def transform(node,m,t,q,s,scale,joint=True):
    x,y,z,w=map(float,q)
    rot=om.MQuaternion(-x,-z,-y,w) if m.version>=8 else om.MQuaternion(x,z,-y,w)
    fn=om.MFnTransform(node_mobject(node))
    fn.setTranslation(om.MVector(*vectors([t],m,scale)[0]),om.MSpace.kTransform)
    if joint:
        c.setAttr(node+'.segmentScaleCompensate',0)
        oma.MFnIkJoint(node_mobject(node)).setOrientation(rot.normal())
    else:
        fn.setRotation(rot.normal(),om.MSpace.kTransform)
    fn.setScale((float(s[0]),float(s[2]),float(s[1])))


def free_name(name):
    # A socket may be called like a bone ('pelvis' below 'pelvis'): two nodes with one name cannot be told apart later.
    n=clean(name)
    return n+'#' if c.objExists(n) else n


def skeleton(models,root,scale):
    joints,parents,attachments={},{},set()
    # Facial exports can carry corrected eye pivots absent in the body.
    for m in sorted(models,key=lambda m:'face' not in m.path.stem.lower()):
        for name,i,t,q,s in m.bones:
            parent=m.bones[i][0] if i>=0 else None
            if name in joints:
                if parents[name]!=parent:
                    raise ValueError('Incompatible joint hierarchy: '+name)
                continue
            j=c.createNode('joint',name=free_name(name),parent=joints.get(parent,root),skipSelect=True)
            transform(j,m,t,q,s,scale)
            c.setAttr(j+'.radius',.35*scale)
            joints[name]=j
            parents[name]=parent
    for m in models:
        for name,parent,t,q,s in m.sockets:
            if (name,parent) in attachments:
                continue
            attachments.add((name,parent))
            node=c.createNode('transform',name=free_name(name),parent=joints.get(parent,root))
            transform(node,m,t,q,s,scale,False)
        for source,target,name in m.virtual:
            if (name,source) not in attachments and source in joints and target in joints:
                node=c.createNode('transform',name=free_name(name),parent=joints[source])
                c.parentConstraint(joints[target],node,mo=False)
                attachments.add((name,source))
    return joints


def skin(m,l,obj,joints):
    w=l.weights
    nv=len(l.points)
    by_vertex = [[] for _ in range(nv)]
    for bone, vertex, value in w:
        if not (0 <= vertex < nv and bone < len(m.bones) and math.isfinite(value) and value >= 0):
            raise ValueError('Invalid skin data: '+obj)
        by_vertex[vertex].append((bone,value))
    used = sorted({bone for bone,_,_ in w})
    names=[joints[m.bones[i][0]] for i in used]
    sc=c.skinCluster(names,obj,tsb=True,normalizeWeights=0,obeyMaxInfluences=False,
                     maximumInfluences=max(len(names),4),name=obj+'_skin')[0]
    fn=oma.MFnSkinCluster(node_mobject(sc))
    physical={p.fullPathName():i for i,p in enumerate(fn.influenceObjects())}
    cols = {i:physical[dag_path(n).fullPathName()] for i,n in zip(used,names)}
    target=dag_path(c.listRelatives(obj,shapes=True,noIntermediate=True,fullPath=True)[0])
    indices=om.MIntArray(list(range(len(names))))
    for start in range(0,nv,2048):
        end=min(start+2048,nv)
        rows = []
        for influences in by_vertex[start:end]:
            row = [0.0] * len(names)
            total = sum(value for bone,value in influences)
            if total:
                for bone,value in influences:
                    row[cols[bone]] += value / total
            else:
                row[0] = 1.0
            rows.extend(row)
        comp=om.MFnSingleIndexedComponent()
        vertices=comp.create(om.MFn.kMeshVertComponent)
        comp.addElements(list(range(start,end)))
        fn.setWeights(target,vertices,indices,om.MDoubleArray(rows),False)
    c.setAttr(sc+'.normalizeWeights',1)
    return sc


def geometry(m,l,root,name,scale):
    n=clean(name)
    obj=c.createNode('transform',name=n+'#' if c.objExists(n) else n,parent=root)
    ids=list(l.indices)
    if m.version<8:
        ids[0::3], ids[2::3] = ids[2::3], ids[0::3]
    counts=[3]*(len(ids)//3)
    points=om.MPointArray(vectors(l.points,m,scale))
    fn=om.MFnMesh(om.MFnMesh().create(points,counts,ids,parent=node_mobject(obj)))
    if fn.numVertices!=len(l.points) or fn.numPolygons!=len(counts):
        raise ValueError('Maya changed topology: '+obj)
    fn.setName(obj+'Shape')
    for i,(label,uv) in enumerate(l.uvs):
        key='map%d'%(i+1)
        if i:
            fn.createUVSet(key)
        fn.setUVs([u for u,v in uv], [1-v if m.version>=8 else v for u,v in uv],key)
        fn.assignUVs(counts,ids,key)
    if l.uvs:
        fn.setCurrentUVSetName('map1')
    verts=list(range(fn.numVertices))
    if len(l.normals)==len(verts):
        fn.setVertexNormals(om.MVectorArray(vectors(l.normals,m)),verts)
    for label,colors in l.colors:
        key=fn.createColorSet(clean(label),False,rep=om.MFnMesh.kRGBA)
        fn.setCurrentColorSetName(key)
        fn.setVertexColors(om.MColorArray([tuple(c/255. for c in row) for row in colors]),verts)
    c.setAttr(fn.fullPathName()+'.displayColors',0)
    c.sets(obj,edit=True,forceElement='initialShadingGroup')
    return obj,fn.fullPathName()


def build(path,scale,roots,joints,morphs,cache_dir,ascii_cache,progress):
    notify=progress or (lambda *_:None)
    notify(2,'UEModel')
    models,warnings=prepare(path,roots)
    mats=Materials(cache_dir,ascii_cache)
    undo=c.undoInfo(q=True,state=True)
    c.undoInfo(stateWithoutFlush=False)
    root=None

    try:
        root=c.createNode('transform',name=clean(next((m for m in models if not m.shadow),models[0]).path.stem)+'_UE')
        notify(10,'UE skeleton')
        bones=skeleton(models,root,scale) if joints else {}
        meshes,hidden=[],[]
        spare=ue_parts.spare(models)
        for i,m in enumerate(models):
            notify(20+int(75*i/len(models)),m.path.name)
            for j,l,tail,front in [(j,)+piece for j,whole in enumerate(m.lods) for piece in ue_parts.pieces(whole)]:
                if not len(l.indices):
                    continue
                obj,shape=geometry(m,l,root,m.path.stem+tail+('_LOD%d'%j if j else ''),scale)
                meshes.append(obj)
                ue_sides.mark(shape,front)
                for name,ref,first,count in l.materials:
                    if count:
                        c.sets('%s.f[%d:%d]'%(obj,first//3,first//3+count-1),edit=True,forceElement=mats.group(m,name))
                if morphs and l.morphs:
                    targets=[]
                    for name,d in l.morphs:
                        d=sorted(d,key=lambda row:row[6])
                        offsets=vectors([row[:3] for row in d],m,scale)
                        targets.append(NS(name=name,default_weight=0,position_indices=[row[6] for row in d],
                                          position_deltas=[x for xyz in offsets for x in xyz]))
                    build_blendshape(NS(shape=shape,vmap=range(len(l.points)),data=NS(morph_targets=targets)),obj+'_morphs')
                if joints and len(l.weights):
                    skin(m,l,obj,bones)
                    c.setAttr(obj+'.inheritsTransform',False)  # the bones carry it already
                if j or id(m) in spare:
                    c.hide(obj)
                if m.shadow and not m.alone:
                    ue_sides.shadow(shape)
            if id(m) in spare:
                hidden.append((m.path.stem,spare[id(m)].path.stem))
            for name,points,indices in m.collisions:
                if len(indices):
                    col=NS(points=points,indices=indices,uvs=[],colors=[],normals=[])
                    c.hide(geometry(m,col,root,'UCX_'+name,scale)[0])
        notify(96,'UE materials')
        mats.finish()
        c.select(root,r=True)
        notify(100,'UEModel')
        return dict(root=root,meshes=meshes,bones=len(bones),textures=len(mats.files),warnings=warnings,
                    hidden=hidden,borrowed=sorted({str(p) for m in models for p in m.borrowed}),
                    bare=sorted({t for m in models for t in m.bare}),**shadows(models))
    except Exception:
        if root and c.objExists(root):
            c.delete(root)
        # Remove only nodes produced by this failed import.
        for node in mats.nodes:
            if c.objExists(node):
                c.delete(node)
        raise
    finally:
        c.undoInfo(stateWithoutFlush=undo)

