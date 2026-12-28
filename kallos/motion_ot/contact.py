"""World-space segment contacts with animated capsules, in centimetres."""
from math import asin, acos, sqrt
from maya.api.OpenMaya import MVector as V

def clamp(x):
    return min(1.,max(0.,x))

def closest(ray,a,b):
    # Closest point on the capsule axis to [0,ray].
    v=b-a
    vv=v*v
    if vv<1e-12:return a
    rr=ray*ray
    rv=ray*v
    den=rr*vv-rv*rv
    t=clamp(((ray*a)*vv-(v*a)*rv)/den) if den>1e-12*rr*vv else 0.
    u=clamp((t*rv-v*a)/vv)
    t=clamp((ray*(a+v*u))/rr)
    return a+v*clamp((t*rv-v*a)/vv)

def avoid(pivot,ray,shapes,radius,previous):
    length=ray.length()
    if length<1e-6:return ray
    for _ in range(6):
        changed=False
        for start,end in shapes:
            a,b=start-pivot,end-pivot
            c=closest(ray,a,b)
            d=c.length()
            n=ray/length
            projection=n*c
            if projection<=0 or (c-n*min(length,projection)).length()>=radius-1e-6:continue
            axis=c/d
            # If the pivot is enclosed, aim outwards as far as rotation permits.
            angle=asin(min(1.,radius/d))
            if d>radius and length<sqrt(d*d-radius*radius):
                angle=acos(clamp((length*length+d*d-radius*radius)/(2.*length*d)))
            step=angle-acos(clamp(projection/d))
            if step<=1e-7:continue
            side=n-axis*(n*axis)
            if previous is not None and side.length()<.15:
                hint=previous-axis*(previous*axis)
                if hint.length()>1e-6:side=hint
            if side.length()<1e-7:
                side=axis^(b-a)
                if side.length()<1e-7:side=axis^(V.kYaxisVector if abs(axis.y)<.9 else V.kXaxisVector)
            from math import sin,cos
            ray=(axis*cos(angle)+side.normal()*sin(angle))*length
            changed=True
        if not changed:break
    return ray

