"""Which bone is the left knee? For skeletons the rig tools do not know by name.

The rig tools have lists of names for MMD, Mixamo, Unreal and a few more. Everything else comes here: the reader of
the Picker (picker/ai/skeleton.py) understands most ways to name bones, and where names say nothing (joint23,
Bone_017) it reads the shape of the skeleton. Works on this computer, without internet.
"""

from __future__ import annotations

import re

from maya import cmds

from . import character
from .character import bone_name
from .math_utils import get_str_attr, nodes_with_attr, world_pos

SURE = 0.8
_CONTROL_CHAIN = re.compile(r"(^|_)(ik|fk)x?(_|$)")  # copies of the skeleton that belong to a rig
_LIMBS = {"leg": ("thigh", "calf", "foot"), "arm": ("upperarm", "forearm", "hand")}
_SURE_PARTS = ("calf", "foot", "toe", "forearm", "hand", "finger", "neck", "head")

_MEMORY = {}


class _Reading(object):
    """The roles of one character's joints: `roles` is {long name: (part, "L" / "R" / "", finger, how sure)}."""

    def __init__(self, joints, roles, points, skinned):
        self.roles = roles
        self.points = points
        self.skinned = skinned
        self.index = {j: i for i, j in enumerate(joints)}

    def all(self, part, side=""):
        """Joints of a part, the best one first."""
        rows = [(self.value(j), -j.count("|"), j) for j, r in self.roles.items() if r[0] == part and r[1] == side]
        return [j for _s, _d, j in sorted(rows, reverse=True) if cmds.objExists(j)]

    def value(self, joint):
        return self.roles[joint][3] + (0.3 if joint in self.skinned else 0.0) \
            - (0.2 if _CONTROL_CHAIN.search(bone_name(joint).lower()) else 0.0)

    def limb(self, kind, side, least):
        """(start, middle, end) that hang on each other, or None."""
        rows = [self.all(p, side)[:12] for p in _LIMBS[kind]]
        if not all(any(self.roles[j][3] >= least for j in row) for row in rows):
            return None
        one, two, three = rows
        best = None
        for a in one:
            for b in two:
                if not b.startswith(a + "|"):
                    continue
                for c in three:
                    if not c.startswith(b + "|"):
                        continue
                    upper, lower = self._gap(a, b), self._gap(b, c)
                    if min(upper, lower) < 0.25 * max(upper, lower):
                        continue
                    # Several joints may sit at one place. The end counts twice: fingers or toes hang on it
                    score = self.value(a) + self.value(b) + 2.0 * self.value(c)
                    if best is None or score > best[0] + 1e-6:
                        best = (score, (a, b, c))
        return best[1] if best else None

    def _gap(self, a, b):
        p, q = self.points[self.index[a]], self.points[self.index[b]]
        return sum((x - y) ** 2 for x, y in zip(p, q)) ** 0.5


def _collect():
    from . import limb_rig
    from .picker.core.rig_reader import RigReader

    joints = [j for j in character.scan_joints() if not limb_rig._is_rig_internal_joint(j)]
    if len(joints) < 8:
        return None
    at = {j: i for i, j in enumerate(joints)}
    rest, _skins = RigReader()._rest_positions(joints)
    skinned = limb_rig._get_skinned_joint_set()
    named = set(nodes_with_attr("namae"))
    rows = []
    for j in joints:
        up = j.rsplit("|", 1)[0]
        while up and up not in at:
            up = up.rsplit("|", 1)[0]
        row = {"name": bone_name(j), "parent": at.get(up, -1), "pos": world_pos(j), "skin": j in skinned}
        if j in rest:
            row["rest"] = rest[j]
        if j in named:
            row["alt"] = get_str_attr(j, "namae", "")
        rows.append(row)
    key = hash((cmds.upAxis(q=True, axis=True),) + tuple(
        (j, r.get("alt"), r["skin"]) + tuple(round(c, 4) for c in r.get("rest", r["pos"])) for j, r in zip(joints, rows)))
    return joints, rows, skinned, key


def _once(kind, key, compute):
    """The same bones are looked at several times: when the characters are counted, and when one is read."""
    if (kind, key) not in _MEMORY:
        if len(_MEMORY) > 7:
            _MEMORY.clear()
        _MEMORY[kind, key] = compute()
    return _MEMORY[kind, key]


def _body():
    from .picker.ai import skeleton

    got = character.scope_cache("bones", _collect)
    if not got:
        return None
    return _once("body", got[3], lambda: skeleton.Body({"joints": got[1], "up": cmds.upAxis(q=True, axis=True)}))


def _by_names():
    body = character.scope_cache("body", _body)
    if not body:
        return None
    joints, rows, skinned, key = character.scope_cache("bones", _collect)
    roles = {joints[i]: (r.part, r.side.upper(), r.finger, r.sure) for i, r in body.roles.items()}
    return _Reading(joints, roles, body.rest, skinned)


def _by_shape():
    from .picker.ai import shape

    body = character.scope_cache("body", _body)
    if not body or body.by_shape:
        return None  # the names say nothing: the reading above is already one by shape
    joints, rows, skinned, key = character.scope_cache("bones", _collect)
    found = _once("shape", key, lambda: shape.read(
        [r["parent"] for r in rows], body.rest, [r["skin"] for r in rows], body.up))
    if not found:
        return None
    # The names know better which side is the left one
    votes = [body.roles[i].side == side for i, (_part, side, _finger, _sure) in found.items()
             if side and i in body.roles and body.roles[i].side]
    turn = {"l": "R", "r": "L"} if votes and sum(votes) < 0.5 * len(votes) else {"l": "L", "r": "R"}
    roles = {}
    for i, (part, side, finger, sure) in found.items():
        own = body.roles.get(i)
        if own and own.sure > 0.75 and own.part != part and part in _SURE_PARTS and own.part in _SURE_PARTS:
            sure = min(sure, 0.5)  # its name says something else
        roles[joints[i]] = (part, turn.get(side, ""), finger, sure)
    return _Reading(joints, roles, body.rest, skinned)


def _readings():
    """(reading, how sure a joint has to be). The shape first: names alone often mean a helper of the knee as well."""
    names, shape = character.scope_cache("sense names", _by_names), character.scope_cache("sense shape", _by_shape)
    if shape:
        yield shape, SURE
    if names:
        yield names, 0.0
    if shape:
        yield shape, 0.0


def by_shape(look=False):
    """Were the bones read from the shape because their names say nothing? `look` reads them now if nobody did."""
    body = character.scope_cache("body", _body) if look else character.scope_get("body")
    return bool(body and body.by_shape)


def limb(kind, side):
    """(start, middle, end, toe or "") of an arm or a leg, or None."""
    for got, least in _readings():
        chain = got.limb(kind, side, least)
        if chain:
            return chain + ((below("toe", chain[2], side) or "") if kind == "leg" else "",)
    return None


def below(part, top, side=""):
    """The best joint of a part under `top`, the highest one of several, or None."""
    for got, least in _readings():
        rows = [j for j in got.all(part, side) if j.startswith(top + "|") and got.roles[j][3] >= least]
        if rows:
            good = got.roles[rows[0]][3] - 0.15
            return min((j for j in rows if got.roles[j][3] >= good), key=lambda j: j.count("|"))
    return None


def part_of(joint):
    """What a joint is: "clavicle", "hand" … or "" when nobody knows."""
    for got, least in _readings():
        role = got.roles.get(joint)
        if role and role[3] >= least:
            return role[0]
    return ""


def fingers(hand):
    """{joint: "Thumb" / "Index" / …} below a hand."""
    for got, _least in _readings():
        out = {j: r[2].capitalize() for j, r in got.roles.items() if r[0] == "finger" and r[2] and j.startswith(hand + "|")}
        if len(set(out.values())) >= 2:
            return out
    return {}
