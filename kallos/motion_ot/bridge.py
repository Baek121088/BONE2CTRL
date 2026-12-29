"""Local-AI adapter. Inputs originate in the confirmed BONE2CTRL plan."""
import math
import re
from maya import cmds as c
from . import scene
from .solver import Options

KINDS={'hair':r'hair|머리카락|헤어|髪|发|ponytail','skirt':r'skirt|cloth|ribbon|cape|치마|옷자락|스커트|裙',
       'tail':r'tail|꼬리|尻尾|尾巴','ear':r'ear(?!ring)|귀(?!걸이)|耳','charm':r'pendant|charm|earring|목걸이|장식|귀걸이',
       'flesh':r'jiggle|flesh|muscle|biceps|살집|근육'}
BODY=re.compile(r'(^|[_\W])(root|hips?|pelvis|spine\d*|chest|head|body|world|global|master|skeleton|골반|全ての親)([_\W]|$)',re.I)

def play_range():
    from maya import mel
    if not c.about(batch=True):
        slider=mel.eval('$b2cOtRange = $gPlayBackSlider')
        if slider and c.timeControl(slider,q=True,rangeVisible=True):
            a,b=c.timeControl(slider,q=True,rangeArray=True)
            return math.ceil(a),math.ceil(b)-1
    return math.ceil(c.playbackOptions(q=True,minTime=True)),math.floor(c.playbackOptions(q=True,maxTime=True))

def _name(n):
    return n.rsplit('|',1)[-1].rsplit(':',1)[-1]

def resolve(ids,part,known=False):
    """known: the diagnosis named these chains, so their names are not judged again."""
    roots=c.ls(ids,long=True,type='transform') if ids else []
    if not roots or len(roots)!=len(ids):
        raise ValueError('체인의 시작 본이나 컨트롤러를 선택하세요. / Select chain roots.')
    if known:
        return ids
    picked=[]
    for root in roots:
        tree=scene.selection(False,True,[root])
        if BODY.search(_name(root)) or any(BODY.search(_name(n)) for n in tree[1:]):
            candidates=[n for n in tree[1:] if part in KINDS and re.search(KINDS[part],_name(n),re.I)]
            if not candidates:
                raise ValueError('부위별 체인을 직접 선택하세요. / Select the specific chains.')
            picked.extend(n for n in candidates if not any(n.startswith(a+'|') for a in candidates))
        else:
            picked.append(root)
    return c.ls(list(dict.fromkeys(picked)),uuid=True) or []

def existing(nodes,active_only=False):
    names=set(nodes)
    root=c.animLayer(q=True,root=True)
    for layer in c.ls(type='animLayer') or []:
        if layer==root or (active_only and c.getAttr(layer+'.mute')):continue
        attrs=c.animLayer(layer,q=True,attribute=True) or []
        connected={a.split('.',1)[0] for a in attrs}
        if connected and names.intersection(c.ls(list(connected),long=True) or []):
            return True
    if active_only:return False
    # Old scene data belongs to the artist, even if its source tool is gone.
    for node in c.ls('*.b2cOverlap',objectsOnly=True,recursive=True) or []:
        if not c.objExists(node+'.member'):continue
        members=c.listConnections(node+'.member',s=True,d=False) or []
        if members and names.intersection(c.ls(members,long=True) or []):return True
    return False

def apply_motion(box,part='other',strength=50.,loop='auto',style=40.,wind=0.,
                 bounce=None,softness=None,weight=50.,physics=True):
    if part not in set(KINDS)|{'other'} or loop not in ('auto','on') or wind or type(physics)!=bool:
        raise ValueError('지원하지 않는 오버래핑 옵션입니다.')
    if any(not 0<=v<=100 for v in (strength,style,bounce,softness,weight) if v is not None):
        raise ValueError('조절값은 0~100 사이여야 합니다.')
    ids=box.options.get('local_chain') or []
    if set(resolve(ids,part,box.options.get('chains_known')))!=set(ids):
        raise ValueError('대상이 바뀌었습니다. 체인을 다시 확인하세요.')
    roots=c.ls(ids,long=True,type='transform')
    names=scene.selection(False,True,roots)
    if existing(names):
        raise ValueError('기존 레이어를 보호했습니다. 오버랩에서 직접 확인하세요. / Existing animation layers kept.')
    start,end=box.options['local_range']
    if int(start)!=start or int(end)!=end:raise ValueError('정수 프레임을 선택하세요.')
    smooth,scale,overshoot,limit={'hair':(8,1,10,105),'skirt':(6,.8,7,38),
        'tail':(7.5,1.15,9,55),'ear':(6,.8,9,38),'charm':(5,.6,6,40),
        'flesh':(5,1,6,6)}.get(part,(6,1,7,65))
    opts=Options(skip_root=False,layer=True,physics=physics,loop=loop=='on',
                 smoothness=smooth if softness is None else 2+.07*softness,
                 timing=3 if softness is None else .1+.059*softness,
                 scale=scale*(.8+style*.005),limit=limit,strength=strength,
                 overshoot=overshoot if bounce is None else bounce/10.,
                 inertia=50+weight,gravity=weight*2)
    layer,count,members,skips=scene.bake(names,int(start),int(end),opts,
        lambda x,msg:box.progress(x*100,msg),outer=True)
    return dict(layer=layer,members=members,curves=count//(int(end-start)+1),skipped=len(skips))

