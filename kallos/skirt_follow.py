"""Optional leg-driven skirt controls. Build native Maya DG nodes, no frame callbacks."""
import math
import re
from maya import cmds as c
import maya.api.OpenMaya as om
from . import character
from .math_utils import undoable, get_str_attr
from .i18n import T
from .stretch_layer import paused

TAG = 'b2cSkirtNodes'
CLOTH = ('skirt', 'dress', 'coattail', 'coathem', 'スカート', '裙', '치마')


def _names(j):
    return [re.sub('[^a-z0-9一-鿿ァ-ン가-힣]', '', n.lower())
            for n in (character.bone_name(j), get_str_attr(j,'mmdOrigName'),get_str_attr(j,'namae')) if n]


def _parent(j):
    return (c.listRelatives(j, p=True, f=True, type='joint') or [None])[0]


def _bind(j):
    for dest in c.listConnections(j+'.worldMatrix[0]',s=False,d=True,p=True,type='skinCluster') or []:
        if '.matrix[' in dest:
            return om.MMatrix(c.getAttr(dest.replace('.matrix[','.bindPreMatrix['))).inverse()
    return None


def _pos(matrix):
    return om.MVector(*list(matrix)[12:15])


def _leg_pair(root=None):
    if root:
        with character.scope_of(root):
            return _find_leg_pair(root)
    return _find_leg_pair()


def _find_leg_pair(root=None):
    sides={}
    for j in character.scan_joints():
        if root and not (j==root or j.startswith(root+'|')):
            continue
        for side in ('l','r'):
            direction='left' if side=='l' else 'right'
            if not any(n in ('thigh'+side,'upleg'+side,side+'thigh',direction+'upleg',
                              direction+'upperleg','jbip'+side+'upperleg','hip'+side)
                       or re.fullmatch(r'bip[0-9]*'+side+'thigh',n) for n in _names(j)):
                continue
            for k in c.listRelatives(j,c=True,type='joint',f=True) or []:
                if not any(n in ('calf'+side,'leg'+side,'knee'+side,side+'calf',direction+'leg',
                                  direction+'lowerleg','jbip'+side+'lowerleg','shin'+side)
                           or re.fullmatch(r'bip[0-9]*'+side+'calf',n) for n in _names(k)):
                    continue
                if _bind(j) is not None and _bind(k) is not None:
                    sides.setdefault(_parent(j),{})[side]=(j,k)
    pairs=[(p,v) for p,v in sides.items() if p and len(v)==2 and _bind(p) is not None]
    if len(pairs)>1 and not root:
        selected=c.ls(sl=True,l=True) or []
        pairs=[(p,v) for p,v in pairs if any(x==p or x.startswith(p+'|') for x in selected)]
    if len(pairs)!=1:
        raise RuntimeError(T('Select one skinned pelvis with left and right thigh and knee joints.'))
    return pairs[0]


def _is_cloth(j):
    return any(t in n for n in _names(j) for t in CLOTH)


def _chains(pelvis,legs,origin,x,y,z,length):
    groups={}
    for j in c.listRelatives(pelvis,ad=True,f=True,type='joint') or []:
        if not _is_cloth(j) or any(j.startswith(t+'|') for t,k in legs.values()):
            continue
        bind=_bind(j)
        if bind is None:
            continue
        root=j
        while _parent(root) and _parent(root)!=pelvis and _is_cloth(_parent(root)) and _bind(_parent(root)) is not None:
            root=_parent(root)
        delta=_pos(bind)-origin
        if abs(delta*y)>.45*length or abs(delta*x)>.8*length:
            continue
        groups.setdefault(root,[]).append((abs(delta*y-length*.245),j,bind,delta))
    for root,choices in sorted(groups.items()):
        _,j,bind,delta=min(choices,key=lambda row:row[0])
        if not _parent(j) or not c.listRelatives(j,c=True,type='joint'):
            continue
        # Never stack offsets on top of existing simulation, constraints or keyed chains.
        if any(c.referenceQuery(k,isNodeReferenced=True) or c.lockNode(k,q=True,lock=True)[0]
               or c.getAttr(k+'.offsetParentMatrix',lock=True)
               or not om.MMatrix(c.getAttr(k+'.offsetParentMatrix')).isEquivalent(om.MMatrix(),1.e-7)
               or any(c.connectionInfo(k+'.'+attr,isDestination=True)
                      for attr in ('offsetParentMatrix','rotate','rotateX','rotateY','rotateZ','translate','translateX','translateY','translateZ'))
               for k in (root,j)):
            continue
        a,b=delta*x,delta*z
        names=' '.join(_names(root))
        if 'front' in names:
            panel='Front'
        elif 'back' in names or 'tail' in names:
            panel='Back'
        elif 'side' in names or abs(b)<.42*abs(a):
            panel='Side'
        else:
            panel='Front' if b>=0 else 'Back'
        side='C' if abs(a)<length*.04 else ('L' if a>0 else 'R')
        # Convert bind-space axes to the garment joint parent's coordinates.
        parent_bind=om.MMatrix(c.getAttr(j+'.matrix')).inverse()*bind
        axes=[(v*parent_bind.inverse()).normal() for v in (x,y,z)]
        pivot=_pos(om.MMatrix(c.getAttr(j+'.matrix')))
        frame=om.MMatrix([v for row in axes for v in (*row,0.)]+[*pivot,1.])
        yield j,panel,side,frame


class Graph:
    def __init__(self,owner):
        self.owner=owner
        self.nodes=[]
        c.addAttr(owner,ln=TAG,at='message',multi=True)
        c.addAttr(owner,ln='garmentPelvis',at='message')

    def node(self,kind):
        n=c.createNode(kind,n='B2C_skirt_'+kind+'#',skipSelect=True)
        self.nodes.append(n)
        c.connectAttr(n+'.message',self.owner+'.'+TAG+'[%d]'%len(self.nodes))
        return n

    def attr(self,name,value,lo,hi):
        c.addAttr(self.owner,ln=name,at='double',min=lo,max=hi,dv=value,k=True)
        return self.owner+'.'+name

    @staticmethod
    def put(value,dst):
        if isinstance(value,str):
            c.connectAttr(value,dst)
        else:
            c.setAttr(dst,value)

    def mul(self,a,b):
        n=self.node('multiplyDivide')
        self.put(a,n+'.input1X')
        self.put(b,n+'.input2X')
        return n+'.outputX'

    def add(self,*values):
        n=self.node('plusMinusAverage')
        for i,value in enumerate(values):
            self.put(value,n+'.input1D[%d]'%i)
        return n+'.output1D'

    def limit(self,a,lo=0,hi=110):
        n=self.node('clamp')
        self.put(a,n+'.inputR')
        c.setAttr(n+'.minR',lo)
        c.setAttr(n+'.maxR',hi)
        return n+'.outputR'

    def maximum(self,a,b):
        n=self.node('condition')
        c.setAttr(n+'.operation',2)
        for src,attr in [(a,'firstTerm'),(b,'secondTerm'),(a,'colorIfTrueR'),(b,'colorIfFalseR')]:
            self.put(src,n+'.'+attr)
        return n+'.outColorR'

    def convert(self,src,factor):
        n=self.node('unitConversion')
        c.setAttr(n+'.conversionFactor',factor)
        c.connectAttr(src,n+'.input')
        return n+'.output'

    def signal(self,thigh,knee,pelvis,side):
        tb,kb,pb=map(_bind,(thigh,knee,pelvis))
        down=(_pos(kb)-_pos(tb)).normal()
        forward=(self.x ^ -down).normal()
        lateral=(-down ^ forward).normal()
        frame=om.MMatrix([v for row in (lateral,-down,forward) for v in (*row,0.)]+[0,0,0,1])
        mm=self.node('multMatrix')
        c.connectAttr(thigh+'.worldMatrix[0]',mm+'.matrixIn[0]')
        c.connectAttr(pelvis+'.worldInverseMatrix[0]',mm+'.matrixIn[1]')
        c.setAttr(mm+'.matrixIn[2]',*list(pb*frame.inverse()),type='matrix')
        v=self.node('vectorProduct')
        c.setAttr(v+'.operation',3)
        c.setAttr(v+'.normalizeOutput',1)
        c.setAttr(v+'.input1',*(down*tb.inverse()).normal())
        c.connectAttr(mm+'.matrixSum',v+'.matrix')
        # Sagittal angle ignores thigh twist. Gate near vertical to avoid flips.
        angle=self.node('angleBetween')
        c.setAttr(angle+'.vector1',0,-1,0)
        c.setAttr(angle+'.vector2',0,0,0)
        for a in 'YZ':
            c.connectAttr(v+'.output'+a,angle+'.vector2'+a)
        degrees=self.convert(angle+'.angle',180./math.pi)
        out={}
        for panel,sign in [('Front',1),('Back',-1)]:
            gate=self.limit(self.mul(v+'.outputZ',sign*5.),0,1)
            out[panel]=self.mul(self.limit(degrees),gate)
        # Only outward abduction pushes a side panel.
        out['Side']=self.limit(self.mul(v+'.outputX',65 if side=='L' else -65),0,65)
        return out

    def drive(self,j,frame,swing,spread):
        rot=self.node('composeMatrix')
        for a,value in [('X',swing),('Z',spread)]:
            c.connectAttr(self.convert(value,math.pi/180.),rot+'.inputRotate'+a)
        mm=self.node('multMatrix')
        c.setAttr(mm+'.matrixIn[0]',*list(frame.inverse()),type='matrix')
        c.connectAttr(rot+'.outputMatrix',mm+'.matrixIn[1]')
        c.setAttr(mm+'.matrixIn[2]',*list(frame),type='matrix')
        c.connectAttr(mm+'.matrixSum',j+'.offsetParentMatrix')


def controllers():
    return [n for n in c.ls(type='transform',l=True) or [] if c.attributeQuery(TAG,node=n,exists=True)]


def _owner(pelvis):
    for n in controllers():
        if c.isConnected(pelvis+'.message',n+'.garmentPelvis'):
            return n


def _delete(owner):
    if not c.attributeQuery(TAG,node=owner,exists=True):
        raise RuntimeError(T('Select one SkirtFollow_ctrl.'))
    nodes=c.listConnections(owner+'.'+TAG,s=True,d=False) or []
    targets=[]
    for n in nodes:
        if c.nodeType(n)=='multMatrix':
            targets.extend(p for p in c.listConnections(n+'.matrixSum',s=False,d=True,p=True) or []
                           if p.endswith('.offsetParentMatrix'))
    c.delete(nodes+[owner])
    for plug in targets:
        if c.objExists(plug) and not c.connectionInfo(plug,isDestination=True):
            c.setAttr(plug,*list(om.MMatrix()),type='matrix')


@undoable
@paused()
def build(rig=None):
    root=character.rig_root(rig) if rig else None
    if rig and not root:
        raise RuntimeError(T('Select one skinned pelvis with left and right thigh and knee joints.'))
    pelvis,legs=_leg_pair(root)
    existing=_owner(pelvis)
    if existing:
        c.select(existing,r=True)
        return existing
    hips=[_pos(_bind(legs[k][0])) for k in ('l','r')]
    knees=[_pos(_bind(legs[k][1])) for k in ('l','r')]
    origin=(hips[0]+hips[1])*.5
    up=origin-(knees[0]+knees[1])*.5
    length=up.length()
    x=(hips[0]-hips[1]).normal()
    z=(x ^ up).normal()
    y=(z ^ x).normal()
    if length<1.e-6 or z.length()<.9:
        raise RuntimeError(T('Invalid bind pose.'))
    chains=list(_chains(pelvis,legs,origin,x,y,z,length))
    if not chains:
        raise RuntimeError(T('No available skinned skirt chains under this pelvis.'))
    if not rig:
        for r in c.ls('*.rtQuickRig',o=True,l=True) or []:
            root=character.rig_root(r)
            if root and (pelvis==root or pelvis.startswith(root+'|')):
                rig=r
                break
    owner=c.createNode('transform',n='SkirtFollow_ctrl',skipSelect=True,**({'parent':rig} if rig else {}))
    try:
        g=Graph(owner)
        for a in ('tx','ty','tz','rx','ry','rz','sx','sy','sz','v'):
            c.setAttr(owner+'.'+a,lock=True,keyable=False,channelBox=False)
        c.connectAttr(pelvis+'.message',owner+'.garmentPelvis')
        g.x=x
        strength=g.attr('Follow',1.,0.,1.)
        gains={p:g.attr(p,v,0.,1.6) for p,v in [('Front',.96),('Back',.72),('Side',.85)]}
        cross=g.attr('CrossFollow',.72,0.,1.)
        sig={k.upper():g.signal(t,b,pelvis,k.upper()) for k,(t,b) in legs.items()}
        shared={}
        for j,panel,side,frame in chains:
            near,far=('R','L') if side=='R' else ('L','R')
            def response(p):
                key=(side,p)
                if key not in shared:
                    value=sig[near][p]
                    if p!='Side':
                        other=sig[far][p] if side=='C' else g.mul(sig[far][p],cross)
                        value=g.maximum(value,other)
                    shared[key]=g.mul(value,gains[p])
                return shared[key]
            if panel=='Front':
                swing=g.mul(response('Front'),-1)
            elif panel=='Back':
                swing=response('Back')
            else:
                swing=g.mul(g.add(response('Back'),g.mul(response('Front'),-1)),.36)
            lateral=response('Side')
            label='Adjust_'+re.sub('[^a-zA-Z0-9_]','_',j.split('|')[-1])
            while c.attributeQuery(label,node=owner,exists=True):
                label+='_'
            local=g.attr(label,0.,-65.,65.)
            spread=g.mul(lateral,1. if panel=='Side' else .36)
            if panel=='Side':
                spread=g.add(spread,g.mul(response('Front'),.14))
            swing=g.mul(strength,swing)
            spread=g.mul(strength,spread)
            if panel=='Side':
                spread=g.add(spread,local)
            else:
                swing=g.add(swing,g.mul(local,-1 if panel=='Front' else 1))
            g.drive(j,frame,g.limit(swing,-125,125),g.mul(spread,-1 if side=='R' else 1))
        c.select(owner,r=True)
        return owner
    except Exception:
        _delete(owner)
        raise


@undoable
@paused()
def remove(owner=None):
    if owner is None:
        nodes=character.only_mine(controllers())
        selected=[n for n in nodes if n in (c.ls(sl=True,l=True) or [])]
        if len(selected or nodes)!=1:
            raise RuntimeError(T('Select one SkirtFollow_ctrl.'))
        owner=(selected or nodes)[0]
    _delete(owner)

