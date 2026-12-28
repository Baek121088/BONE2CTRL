"""Maya adapters. No scene writes until all source tracks have been sampled."""
import math
from collections import OrderedDict
from contextlib import contextmanager, nullcontext
import maya.cmds as c
import maya.api.OpenMaya as om
from .solver import E, Q, V, Pose, solve


def relative(node, parent=False):
    flags = {'parent': True} if parent else {'children': True}
    return [n for n in c.listRelatives(node, fullPath=True, **flags) or []
            if c.objectType(n, isAType='transform')]


def control(n):
    return c.nodeType(n) == 'joint' or any(c.nodeType(s) in ('nurbsCurve', 'bezierCurve','locator','nurbsSurface')
        for s in c.listRelatives(n, shapes=True, noIntermediate=True, fullPath=True) or [])


def hierarchy(names):
    # Full path strings alone sort siblings alphabetically and change branch distances.
    def order(n):
        path=dag(n)
        route=[]
        while path.length()>1:
            obj=path.node()
            path.pop()
            route.append(next((j for j in range(path.childCount()) if path.child(j)==obj),0))
        return (path.fullPathName(),*reversed(route))
    return sorted(set(names),key=order)


def selection(up=False, down=False, seeds=None):
    roots = seeds if seeds is not None else c.ls(sl=True, long=True, objectsOnly=True)
    found = set()
    for n in roots:
        if not c.objExists(n) or not c.objectType(n, isAType='transform'):
            continue
        n=dag(n).fullPathName()
        found.add(n)
        if up:
            above = relative(n, True)
            while above and not control(above[0]):
                above = relative(above[0], True)
            found.update(above)
        if down:
            found.update(t for t in c.listRelatives(n, allDescendents=True, fullPath=True) or []
                         if c.objectType(t,isAType='transform') and control(t))
    return hierarchy(found)


def dag(name):
    listing = om.MSelectionList()
    listing.add(name)
    return listing.getDagPath(0)


def readable(plug, layer):
    if c.getAttr(plug, lock=True) or not c.getAttr(plug, keyable=True):
        return False
    inputs = c.listConnections(plug, source=True, destination=False, skipConversionNodes=False) or []
    for node in inputs:
        kind = c.nodeType(node)
        if kind.startswith('animBlendNode'):
            if not layer:
                raise ValueError('기존 레이어가 있는 채널입니다. 새 레이어를 사용하세요.  ' + plug)
        elif kind not in ('animCurveTA','animCurveTL','animCurveTU'):
            return False
        elif not layer and c.referenceQuery(node, isNodeReferenced=True):
            raise ValueError('레퍼런스 키에는 새 레이어를 사용하세요.  ' + plug)
    return True


def setup(names, opt, start, end):
    if start >= end or (opt.loop and end-start < 3):
        raise ValueError('시작과 끝 프레임을 확인하세요. 루프는 최소 4프레임입니다.')
    if c.currentUnit(query=True, angle=True) != 'deg':
        raise ValueError('Maya 각도 단위를 Degree로 설정하세요.')
    names = hierarchy([dag(n).fullPathName() for n in names])
    if not names:
        raise ValueError('먼저 본이나 컨트롤러를 목록에 담고 체크하세요.')
    parents, channels, keys, skipped = {}, {}, {}, []
    for n in names:
        if not c.objExists(n) or dag(n).isInstanced():
            raise ValueError('대상을 다시 담으세요. 삭제되었거나 인스턴스입니다.  ' + n)
        p = n.rpartition('|')[0]
        while p and p not in parents:
            p = p.rpartition('|')[0]
        parents[n] = p or None
        channels[n], keys[n] = [], set()
        if not p and opt.skip_root:
            continue
        attrs = ['r'+a for a, yes in zip('xyz', opt.axes) if yes]
        for a in attrs:
            plug = n+'.'+a
            if not readable(plug, opt.layer):
                skipped.append(plug)
                continue
            times = c.keyframe(plug, q=True, time=(start,end), timeChange=True) or []
            if not opt.layer and any(abs(t-round(t))>1e-5 for t in times):
                raise ValueError('소수 프레임 키가 있습니다. 새 레이어를 사용하세요.  '+plug)
            keys[n].update(int(round(t))-start for t in times)
            channels[n].append(a)
    if not any(channels.values()):
        raise ValueError('쓸 수 있는 채널이 없습니다. 첫 본 제외, 축, 잠금 및 드라이버를 확인하세요.')
    return parents, channels, keys, skipped


def contact_paths(opt,channels):
    if not opt.collision:return {}
    if not opt.colliders:raise ValueError('충돌 대상을 먼저 등록하세요. / Register colliders first.')
    paths={}
    for uid in opt.colliders:
        found=c.ls(uid,long=True) or []
        if len(found)!=1 or dag(found[0]).isInstanced():
            raise ValueError('충돌 대상을 다시 등록하세요. / Reload colliders.')
        n=found[0]
        if any(attrs and (n==k or n.startswith(k+'|')) for k,attrs in channels.items()):
            raise ValueError('움직일 체인과 충돌 대상을 분리하세요. / Separate colliders from the driven chain. '+n)
        paths[n]=om.MFnTransform(dag(n))
    return paths

def sample(names, parents, start, end, progress, obstacles=None, contacts=None):
    tracks = OrderedDict((n, []) for n in names)
    paths = {n:dag(n) for n in names}
    funcs = {n:om.MFnTransform(p) for n,p in paths.items()}
    def position(fn):
        return V(fn.rotatePivot(om.MSpace.kWorld))
    segments = {}
    for t in range(start, end+1):
        progress(.37*(t-start)/(end-start), '원본 키 읽기  %d'%t)
        c.currentTime(t, edit=True)
        if obstacles:
            pts={n:position(fn) for n,fn in obstacles.items()}
            pairs=[(n.rpartition('|')[0],n) for n in pts if n.rpartition('|')[0] in pts]
            linked={n for pair in pairs for n in pair}
            contacts.append([(pts[a],pts[b]) for a,b in pairs]+[(v,v) for n,v in pts.items() if n not in linked])
        for n, fn in funcs.items():
            matrix = paths[n].inclusiveMatrix()
            determinant = matrix.det3x3()
            if abs(determinant) <= 1.e-12:
                raise ValueError('0 스케일 계층을 확인하세요.  '+n)
            if determinant < 0:
                # Central inversion preserves relative rotations in mirrored FK hierarchies.
                matrix = om.MMatrix([-matrix[i] if i < 12 and i%4 != 3 else matrix[i]
                                     for i in range(16)])
            world = om.MTransformationMatrix(matrix).rotation(asQuaternion=True)
            r = c.getAttr(n+'.rotate')[0]
            rot = E(*[math.radians(v) for v in r], c.getAttr(n+'.rotateOrder'))
            axis = fn.rotateOrientation(om.MSpace.kTransform)
            pose = Pose(position(fn), world, rot, axis, c.getAttr(n+'.scale')[0])
            if tracks[n] and rot.order != tracks[n][0].rot.order:
                raise ValueError('회전 순서가 바뀌는 구간입니다.  '+n)
            tracks[n].append(pose)
        if t == start:
            for n in names:
                current = tracks[n][0]
                children = [k for k in names if parents[k]==n]
                candidates = [tracks[k][0].pos - current.pos for k in children]
                if not children:
                    candidates.extend(position(om.MFnTransform(dag(k)))-current.pos for k in relative(n))
                if parents[n]:
                    candidates.append(current.pos-tracks[parents[n]][0].pos)
                vec = next((v for v in candidates if v.length()>1e-5), V(5,0,0))
                segments[n] = vec.rotateBy(current.world.inverse())
    return tracks, segments


@contextmanager
def transaction():
    if not c.undoInfo(q=True, state=True):
        raise ValueError('실행 취소 기능을 켜고 다시 시도하세요.')
    import uuid
    chunk = 'OT10_Bake_' + uuid.uuid4().hex
    c.undoInfo(openChunk=True,chunkName=chunk)
    try:
        yield
    except BaseException:
        c.undoInfo(closeChunk=True)
        if c.undoInfo(q=True, undoName=True)==chunk:
            c.undo()
        raise
    else:
        c.undoInfo(closeChunk=True)


def write(results, opt, start, end, progress):
    total = sum(len(v) for v in results.values()) * (end-start+1)
    done = 0
    layer = None
    if opt.layer:
        layer = c.animLayer('Overlap_01', override=True, passthrough=True)
        c.animLayer(layer, e=True, attribute=[n+'.'+a for n,values in results.items() for a in values])
        for t,w in [(start-1,0),(start,1),(end,1),(end+1,0)]:
            c.setKeyframe(layer+'.weight',time=t,value=w,inTangentType='linear',outTangentType='linear')
    for n, values in results.items():
        for a, data in values.items():
            plug = n+'.'+a
            for t, v in enumerate(data,start):
                if done % 48 == 0:
                    progress(.50+.49*done/total,'키 베이크  %d / %d'%(done,total))
                if not math.isfinite(v):
                    raise ValueError('유효하지 않은 값  '+plug)
                kwargs = dict(animLayer=layer,noResolve=True) if layer else {}
                if not c.setKeyframe(plug,time=t,value=v,insertBlend=False,
                                     inTangentType='linear',outTangentType='linear', **kwargs):
                    raise ValueError('키를 쓸 수 없습니다.  '+plug)
                done += 1
            if layer and not c.animLayer(layer,q=True,findCurveForPlug=plug):
                raise ValueError('레이어 연결 실패  '+plug)
    return layer, done


def bake(names, start, end, opt, progress=lambda v,s:None, previous=None, preview=False, outer=False):
    if opt.strength <= 0:
        raise ValueError('강도가 0입니다. 베이크할 변화가 없습니다.')
    if c.play(q=True,state=True):
        c.play(state=False)
    fps = om.MTime(1,om.MTime.kSeconds).asUnits(om.MTime.uiUnit())
    if not c.undoInfo(q=True,state=True):
        raise ValueError('실행 취소를 켜주세요.')
    with (nullcontext() if outer else transaction()):
        if previous:
            discard(previous)
        opt.down=(0.,0.,-1.) if c.upAxis(q=True,axis=True)=='z' else (0.,-1.,0.)
        parents, channels, keys, skipped = setup(names,opt,start,end)
        result=_run(names,start,end,opt,progress,parents,channels,keys,skipped,fps)
        if preview:
            layer = c.rename(result[0],'OT_Preview_01')
            result=(layer,*result[1:])
        return result


def _run(names,start,end,opt,progress,parents,channels,keys,skipped,fps):
    old_time = c.currentTime(q=True)
    # Interactive Maya 2025 has no query mode for refresh. Avoid changing a
    # suspension owned by another tool when its state cannot be established.
    try:
        suspended = c.refresh(q=True,suspend=True)
    except (TypeError,RuntimeError):
        suspended = True
    try:
        if not suspended:
            c.refresh(suspend=True)
        contacts=[]
        tracks, segments = sample(list(parents),parents,start,end,progress,contact_paths(opt,channels),contacts)
        counter = [0]
        def tick():
            counter[0] += 16
            progress(.37+.12*min(1,counter[0]/(len(names)*(end-start+1))), '관성과 지연 계산')
        results = solve(tracks,parents,segments,keys,channels,fps,opt,tick,contacts)
        # Leave invariant channels untouched, including keyed static controls.
        for n, values in results.items():
            for a, data in list(values.items()):
                k = 'xyz'.index(a[1])
                if all(abs(v-(math.degrees(p.rot[k]) if a[0]=='r' else p.scale[k]))<1.e-6
                       for v,p in zip(data,tracks[n])):
                    del values[a]
        results = {n:v for n,v in results.items() if v}
        if not results:
            raise ValueError('변화가 없습니다. 원본 움직임, 강도 및 회전 축을 확인하세요.')
        progress(.5, '레이어 준비' if opt.layer else '키 준비')
        layer, count = write(results,opt,start,end,progress)
        progress(1., '완료')
        return layer, count, len(results), skipped
    finally:
        if not suspended:
            c.refresh(suspend=False)
        c.currentTime(old_time,edit=True)





def fingerprint(layer):
    import hashlib
    # A user-edited preview must be kept. Only discard our exact temporary result.
    curves=c.animLayer(layer,q=True,animCurves=True) or []
    curves+=c.listConnections(layer+'.weight',s=True,d=False,type='animCurve') or []
    return (c.ls(layer,uuid=True)[0],layer,tuple(sorted(c.animLayer(layer,q=True,attribute=True) or [])),
            hashlib.sha256(repr(tuple((curve,tuple(c.keyframe(curve,q=True,tc=True) or []),
                tuple(c.keyframe(curve,q=True,vc=True) or []),
                tuple(c.keyTangent(curve,q=True,itt=True) or []),tuple(c.keyTangent(curve,q=True,ott=True) or []),
                tuple(tuple(c.keyTangent(curve,q=True,**{flag:True}) or []) for flag in ('ix','iy','ox','oy')))
                  for curve in sorted(curves))).encode("utf8")).digest())


def discard(previous):
    layers=c.ls(previous[0],type='animLayer') or []
    if not layers:
        return
    layer=layers[0]
    if c.referenceQuery(layer,isNodeReferenced=True) or not layer.startswith('OT_Preview_') or c.animLayer(layer,q=True,children=True) or c.getAttr(layer+'.lock') or fingerprint(layer)!=previous:
        raise ValueError('수정된 미리보기를 보호했습니다. 미리보기 유지를 누른 뒤 다시 시도하세요.')
    c.delete(layer)
