# -*- coding: utf-8 -*-
"""FK controls for the hair, the clothes and everything else that hangs on a character, found by part_sense."""

from maya import cmds

from . import character, orient_fk, part_sense
from .math_utils import short_name

USUAL = ("hair", "skirt", "cloth", "ear", "tail", "wing", "accessory")
CHOICES = USUAL + ("flesh", "bangs", "sleeve", "cape", "ribbon", "belt")
SHAPE = "Cube"  # of secondary controls, unless another one is asked for: the shape that is least likely to sink into the mesh
_CHANNELS = tuple(a + b for a in ("translate", "rotate") for b in ("", "X", "Y", "Z"))


def _taken(joint):
    """Something else than a control moves this joint already: keys, a simulation, an expression, another skeleton."""
    return any(cmds.connectionInfo(joint + "." + a, isDestination=True) for a in _CHANNELS)


def _sorted_out(joints):
    """(free, have a control, belong to an IK/FK rig, moved by something else, move nothing)"""
    rig, idle = orient_fk.get_fkik_driven_joints(), orient_fk.joints_without_effect(joints)
    out = ([], [], [], [], [])
    for j in joints:
        out[2 if j in rig else 1 if orient_fk.find_existing_control_for_joint(j) else 3 if _taken(j) else
            4 if j in idle else 0].append(j)
    return out


def _ends(joints):
    """How many strands these joints are: the ones without another one below them."""
    above = {j.rpartition("|")[0] for j in joints}
    return sum(1 for j in joints if j not in above)


def report():
    """{kind: numbers} of the active character. Changes nothing."""
    parts, out = part_sense.find(), {}
    groups = _sorted_out(parts.pick(part_sense.SOFT))
    for kind in part_sense.SOFT:
        joints = [j for s in parts.strands if s.kind == kind for j in s.joints]
        if not joints:
            continue
        free, have, rig, taken, _idle = ([j for j in g if parts.kind[j] == kind] for g in groups)
        row = {"strands": _ends(joints), "bones": len(joints), "with_control": len(have) + len(rig),
               "without_control": len(free), "examples": [short_name(j) for j in joints[:3]]}
        detail = sorted({parts.concept[j] for j in joints} - {kind, ""})
        if detail:
            row["consists_of"] = detail
        if taken:
            row["moved_by_something_else"] = len(taken)
        guess = [j for j in joints if j in parts.guessed]
        if guess:
            row["bones_judged_only_by_their_place"] = len(guess)
            row["examples_of_these"] = [short_name(j) for j in guess[:5]]
        out[kind] = row
    return out


def joints_of(kinds=(), side="", words=(), guesses=True):
    return part_sense.find().pick(kinds or USUAL, side, words, guesses)


def add(kinds=(), side="", words=(), guesses=True, **look):
    """FK controls on all bones of these parts that have none. `look`: options of orient_fk.create_controls."""
    joints = joints_of(kinds, side, words, guesses)
    free, have, rig, taken, idle = _sorted_out(joints)
    out = {"created": 0, "strands": _ends(free), "bones_found": len(joints), "had_a_control": len(have) + len(rig),
           "moved_by_something_else": len(taken), "ends_that_move_nothing": len(idle)}
    if free:
        look.setdefault("shape", SHAPE)
        look.update(hierarchy=False, skip_idle=False, joints=free)
        done = orient_fk.create_controls(**look)
        out.update(created=done["created"], controls_grp=short_name(done["controls_grp"]))
        kinds_of = part_sense.find().kind
        for j in free:
            out.setdefault("by_part", {}).setdefault(kinds_of[j], 0)
            out["by_part"][kinds_of[j]] += 1
    return out


def usual_shape(joints):
    """Cube for hair, clothes and other secondary bones, else Circle."""
    kind = part_sense.find().kind
    soft = sum(1 for j in joints if kind.get(j) in part_sense.SOFT)
    return SHAPE if soft * 2 > len(joints) else "Circle"


def controls_of(kinds=(), side="", words=()):
    """The FK controls these parts have now."""
    found = [orient_fk.find_existing_control_for_joint(j) for j in joints_of(kinds, side, words)]
    return list(dict.fromkeys(c for c in found if c))
