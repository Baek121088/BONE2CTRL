from .contact import avoid
"""World-space secondary motion. All lengths use Maya internal units."""
from .dynamics import geometry, follow
from dataclasses import dataclass, replace
from math import atan2, ceil, exp, pi, radians, degrees, sin, sqrt
import maya.api.OpenMaya as om

V, Q, E = om.MVector, om.MQuaternion, om.MEulerRotation


@dataclass
class Options:
    strength: float = 100
    delay: float = 0.0
    spread: float = 0.0
    animatic: bool = True
    physics: bool = True
    smoothness: float = 8.
    timing: float = 3.
    scale: float = 1.
    gravity: float = 100.
    down: tuple = (0.,-1.,0.)
    split: bool = False
    guard: bool = True
    frequency: float = 4.5
    damping: float = 82
    inertia: float = 100
    overshoot: float = 10
    limit: float = 105
    protect: float = 0
    collision: bool = False
    colliders: tuple = ()
    radius: float = 5.
    margin: float = .5
    loop: bool = False
    skip_root: bool = True
    axes: tuple = (True, True, True)
    layer: bool = True


@dataclass
class Pose:
    pos: V
    world: Q
    rot: E
    axis: Q
    scale: tuple


# Maya rotations compose left to right. Use shortest-arc exponential coordinates.
def log(q):
    v = V(q.x, q.y, q.z)
    n = v.length()
    if n < 1e-10:
        return V()
    return v * ((-2 if q.w < 0 else 2) * atan2(n, abs(q.w)) / n)


def turn(v):
    n = v.length()
    return Q(n, v / n) if n > 1e-10 else Q()


def cap(v, maximum):
    n = v.length()
    return v * (maximum / n) if n > maximum else v


def smooth(track, fps, opt, lag, length, tick):
    """Spring in world coordinates, with linear acceleration exciting the swing."""
    count = len(track) - int(opt.loop)
    duration = 1.0 / fps
    omega = 2 * pi * opt.frequency
    damping = opt.damping / 100
    steps = max(2, ceil(omega * duration * 4))
    h = duration / steps
    warm = ceil(8 * fps / (omega * max(.12, damping))) + 4 if opt.loop else 0
    drift = track[-1].pos - track[0].pos
    def fetch(i):
        if opt.loop:
            cycle, index = divmod(i, count)
            p = track[index]
            return p.world, p.pos + drift * cycle
        p = track[max(0, min(i, count - 1))]
        return p.world, p.pos

    shift = int(lag)
    mix = lag - shift
    def target(i):
        a, _ = fetch(i - shift)
        b, _ = fetch(i - shift - 1)
        return a * turn(log(a.inverse() * b) * mix)

    q = target(-warm)
    angular, offset, velocity = V(), V(), V()
    history = [q] * max(2, round(fps * .115))
    out = []
    for i in range(-warm, count):
        if i % 16 == 0:
            tick()
        base, p = fetch(i)
        previous, pp = fetch(i - 1)
        _, ppp = fetch(i - 2)
        acc = cap((p - pp * 2 + ppp) * (fps * fps), length * omega * omega * 3)
        tgt = target(i)
        if opt.physics:
            start = target(i - 1)
            travel = log(start.inverse() * tgt)
            for k in range(steps):
                goal = start * turn(travel * ((k + 1.) / steps))
                # Implicit damping maintains stability across scene frame rates.
                drag = 1 + 2 * damping * omega * h
                angular = (angular + log(q.inverse() * goal) * (omega * omega * h)) / drag
                q = (q * turn(angular * h)).normal()
                velocity = (velocity - (offset * (omega * omega) + acc) * h) / drag
                offset += velocity * h
        else:
            q = tgt
        echo = log(history.pop(0).inverse() * q)
        history.append(q)
        aim = q * turn(echo * (opt.overshoot / 100))
        if i >= 0:
            out.append((aim, V(offset)))
    return out


def solve(tracks, parents, segments, keys, channels, fps, opt, tick=lambda: None, contacts=None):
    # parents are nearest included ancestors, even through intervening SDK/zero groups.
    depth, corrections, results, pivots = {}, {}, {}, {}
    n = len(next(iter(tracks.values()))) - int(opt.loop)
    shape = geometry(tracks,parents,segments,opt.skip_root,opt.split) if opt.animatic else {}
    for name, track in tracks.items():
        parent = parents[name]
        level = depth[name] = depth[parent] + 1 if parent else 0
        inherited = corrections.get(parent)
        if opt.animatic or opt.collision:
            if inherited is None:
                pivots[name] = [p.pos for p in track[:n]]
            else:
                pivots[name] = [pivots[parent][i] +
                    (track[i].pos - tracks[parent][i].pos).rotateBy(inherited[i])
                    for i in range(n)]
        if not channels[name]:
            corrections[name] = inherited
            continue
        segment = segments[name]
        length = max(1e-5, segment.length())
        direction = segment / length
        index = max(0, level - int(opt.skip_root))
        if opt.animatic:
            source = [replace(track[i], pos=pivots[name][i],
                       world=track[i].world * inherited[i] if inherited else track[i].world)
                      for i in range(n)]
            if opt.loop:
                source.append(replace(source[0],pos=source[0].pos + (track[-1].pos-track[0].pos)))
            direction,reach=shape[name]
            lag=(opt.spread if index else opt.delay) + (0 if opt.physics else opt.timing)
            motion=follow(source,direction,reach,lag,fps,opt,tick)
        else:
            lag = opt.delay + index * opt.spread
            motion = smooth(track, fps, opt, lag, length, tick)
        corrections[name] = []
        values = {a: [] for a in channels[name]}
        last = None
        previous_ray = None
        for i, (aim, offset) in enumerate(motion):
            pose = track[i]
            w = pose.world
            if not opt.animatic and opt.physics and opt.inertia:
                along = direction.rotateBy(aim)
                lateral = offset - along * (offset * along)
                aim *= along.rotateTo((along + lateral * (opt.inertia / (100 * length))).normal())
            strength = opt.strength / 100
            parent_change = inherited[i] if inherited else Q()
            basis = w * parent_change if opt.animatic else w
            delta = log(basis.inverse() * aim)
            # Remove motion already supplied by the solved parent before writing local keys.
            desired = basis * turn(delta * strength) * parent_change.inverse()
            local = pose.rot.asQuaternion()
            suffix = (pose.axis * local).inverse() * w
            correction = log(w.inverse() * desired)
            correction = cap(correction, radians(opt.limit))
            if opt.collision and contacts:
                world_after = w * turn(correction) * parent_change
                ray = segment.rotateBy(world_after)
                safe = avoid(pivots[name][i],ray,contacts[i],opt.radius+opt.margin,previous_ray)
                if (safe-ray).length()>1e-7:
                    desired = world_after * ray.rotateTo(safe) * parent_change.inverse()
                    correction = cap(log(w.inverse()*desired),radians(opt.limit))
            if i in keys[name]:
                correction *= 1 - opt.protect / 100
            result = (local * suffix * turn(correction) * suffix.inverse()).asEulerRotation()
            result.reorderIt(pose.rot.order)
            reference = pose.rot
            if last is not None:
                reference = E(*[last[k] + pose.rot[k] - track[i-1].rot[k] for k in range(3)], pose.rot.order)
            result = result.closestSolution(reference)
            for k, ch in enumerate(('rx','ry','rz')):
                if ch in values:
                    values[ch].append(degrees(result[k]))
                else:
                    result[k] = pose.rot[k]
            last = result
            corrections[name].append(w.inverse() * pose.axis * result.asQuaternion() * suffix * parent_change)
            if opt.collision:
                previous_ray=segment.rotateBy(w*corrections[name][-1])
        if opt.loop:
            for ch, arr in values.items():
                # Preserve complete turns when closing an Euler track.
                arr.append(arr[0] + (360 * round((arr[-1]-arr[0])/360) if ch.startswith('r') else 0))
        results[name] = values
    return results

