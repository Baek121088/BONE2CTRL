"""Frame-based point follower. Time in frames, distances in Maya cm."""
from math import floor
import maya.api.OpenMaya as om
V=om.MVector

def _slope(a,b):
    if a*b<=0:
        return 0.
    return (1. if a>0 else -1.)*min(abs(a+b)*.5,3*abs(a),3*abs(b))

def interpolate_target(before,left,right,after,t,first=None):
    # Cubic Hermite samples with flat tangents at changes in direction.
    a,b,c=left-before,right-left,after-right
    m=first if first is not None else V(*[_slope(a[j],b[j]) for j in range(3)])
    n=V(*[_slope(b[j],c[j]) for j in range(3)])
    return left+b*(t*t*(3-2*t))+m*(t*(1-t)**2)-n*(t*t*(1-t))


def response(smoothness, overshoot, fps):
    u = (11.0 - max(2.,min(9.,smoothness))) / 10.
    retention = .9 ** max(0.,min(10.,overshoot))
    q = 1. / (1. + .08 * u / fps)
    gain = u * retention * q*q
    momentum = (1. - retention) * q**3
    fall = 9.8 * (u/fps)**2 * (3*q+2*q*q+q**3)/9.
    return gain,momentum,fall,fall*(1 + .5*(1-retention)*q)


def geometry(tracks,parents,segments,skip_root,split):
    """Construct independent chains from the selected forest, preserving DAG order."""
    groups={}
    membership={}
    for n,p in parents.items():
        if skip_root and not p:
            continue
        root=membership[n]=membership.get(p,n)
        groups.setdefault(root,[]).append(n)
    out={}
    for group in groups.values():
        if len(group)<2:
            n=group[0]
            out[n]=(segments[n].normal(),max(.001,segments[n].length()*4))
            continue
        path=[tracks[n][0].pos for n in group]
        edges=[b-a for a,b in zip(path,path[1:])]
        if split:
            edges=[segments[n].rotateBy(tracks[n][0].world) for n in group]
        distance=5*sum(v.length() for v in edges)/len(group)
        for i,n in enumerate(group):
            v=edges[min(i,len(edges)-1)]
            direction=v.rotateBy(tracks[n][0].world.inverse()) if v.length()>1e-6 else segments[n]
            out[n]=(direction.normal(),max(.001,distance or 4*segments[n].length()))
    return out


def follow(source, direction, length, lag, fps, opt, tick):
    count=len(source)-int(opt.loop)
    g,h,start_fall,fall=response(opt.smoothness,opt.overshoot,fps)
    gravity=V(*opt.down)*opt.gravity*.01
    reach=length / max(.1,opt.scale)
    # Carry a perpendicular up axis with the input pose. Near parallel directions
    # the swing-only solution avoids a sudden roll around the aim direction.
    initial=direction.rotateBy(source[0].world)
    up=V(0,0,1) if abs(initial.z)<.78 else V(0,1,0)
    local_up=(up-initial*(initial*up)).normal().rotateBy(source[0].world.inverse())
    travel=(source[-1].pos-source[0].pos) if opt.loop else V()
    targets=[(pose.pos-source[0].pos)*(.01*opt.inertia)+direction.rotateBy(pose.world)*reach
             for pose in source[:count]]
    def sample(i):
        if opt.loop:
            cycle,index=divmod(i,count)
            return targets[index]+travel*(cycle*.01*opt.inertia)
        return targets[min(count-1,max(0,i))]
    whole=floor(lag)
    fraction=lag-whole
    start_slope=None
    if not opt.physics and not opt.loop:
        # The first key stays at the range boundary. Other samples move by lag.
        span=lag+1.
        a,b=sample(1)-sample(0),sample(2)-sample(1)
        start_slope=V(*[0. if a[j]*b[j]<=0 else (1 if a[j]>0 else -1)*
            min(abs(a[j]+b[j])/(span+1.),3*abs(a[j])/span,3*abs(b[j])) for j in range(3)])
    def delayed(i):
        if start_slope is not None and i<=span:
            t=i/span
            return sample(0)+(sample(1)-sample(0))*(t*t*(3-2*t))-start_slope*(span*t*t*(1-t))
        a=sample(i-whole)
        if fraction and not opt.physics:
            j=i-whole
            return interpolate_target(sample(j-2),sample(j-1),a,sample(j+1),1-fraction,
                                      start_slope if j==2 else None)
        return a+(sample(i-whole-1)-a)*fraction if fraction else a
    # Warm up cyclic clips on their periodically extended trajectory.
    warm=160 if opt.loop else 0
    point=delayed(-warm)
    velocity=V()
    for i in range(-warm,count):
        if i%20==0:tick()
        target=delayed(i)
        if not opt.physics:
            velocity=target-point
            point=target
        elif i>-warm:
            velocity=velocity*h+(target-point)*g+gravity*(start_fall if i==1-warm else fall)
            point=point+velocity
        if i<0:continue
        pose=source[i]
        a=direction.rotateBy(pose.world)
        ray=point-(pose.pos-source[0].pos)*(.01*opt.inertia)
        # Avoid undefined aims when the target crosses the pivot.
        if opt.guard:
            axial=a*ray
            ray=ray+a*max(0.,.08*reach-axial)
        aim=pose.world*a.rotateTo(ray.normal()) if ray.length()>1.e-7 else pose.world
        if ray.length()>1.e-7:
            normal=ray.normal()
            current=local_up.rotateBy(aim)
            original=local_up.rotateBy(pose.world)
            projected=original-normal*(normal*original)
            if projected.length()>.35 and a*normal>.12:
                aim*=current.rotateTo(projected.normal())
        yield aim,V()



