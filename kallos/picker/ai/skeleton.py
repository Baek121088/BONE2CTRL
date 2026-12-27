"""Finds the body in a skeleton: which joint is the left elbow, which one the second spine bone.

Joint names are used where they say something. Where they do not (joint23, Bone.017) the shape of the skeleton
is read instead: by shape.py, which learned it from skeletons with names, and where that is not sure by hand: two
mirrored chains to the floor are legs, two mirrored chains that branch into fingers are arms, the chain between
them is the spine. Bind positions are used, so a posed rig is read like a resting one.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Tuple

from kallos.picker.ai import lexicon, shape

Vec = Tuple[float, float, float]
SIDED = ("clavicle", "upperarm", "forearm", "hand", "thigh", "calf", "foot", "toe", "finger")
CENTRAL = ("root", "cog", "pelvis", "spine", "chest", "neck", "head")

_HIK = {"Hips": "cog", "Neck": "neck", "Head": "head", "Shoulder": "clavicle", "Arm": "upperarm", "ForeArm": "forearm",
        "Hand": "hand", "UpLeg": "thigh", "Leg": "calf", "Foot": "foot", "ToeBase": "toe", "Reference": "root"}
_LABEL = {1: "cog", 2: "thigh", 3: "calf", 4: "foot", 5: "toe", 6: "spine", 7: "neck", 8: "head", 9: "clavicle",
          10: "upperarm", 11: "forearm", 12: "hand"}
_LABEL_FINGER = {14: "thumb", 19: "index", 20: "middle", 21: "ring", 22: "pinky"}


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def dist(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def unit(a):
    n = math.sqrt(dot(a, a))
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else (0.0, 0.0, 0.0)


def mean(points):
    n = float(len(points)) or 1.0
    return tuple(sum(p[i] for p in points) / n for i in range(3))


class Role:
    """What a joint is: part, side, finger. `sure` is 0..1."""

    __slots__ = ("part", "side", "finger", "sure", "no")

    def __init__(self, part, side="", finger="", sure=1.0, no=None):
        self.part = part
        self.side = side
        self.finger = finger
        self.sure = sure
        self.no = no

    @property
    def key(self):
        return self.part, self.side, self.finger


class Body:
    """Roles of the joints and the axes of the character."""

    def __init__(self, evidence: Dict[str, Any]) -> None:
        self.joints = evidence["joints"]
        self.up: Vec = (0.0, 0.0, 1.0) if evidence.get("up") == "z" else (0.0, 1.0, 0.0)
        self.children: List[List[int]] = [[] for _ in self.joints]
        for i, j in enumerate(self.joints):
            if j["parent"] >= 0:
                self.children[j["parent"]].append(i)
        self.rest: List[Vec] = self._rest()
        self.now: List[Vec] = [tuple(j["pos"]) for j in self.joints]
        self.roles: Dict[int, Role] = {}
        self.left: Vec = (0.0, 0.0, 0.0)
        self.forward: Vec = (0.0, 0.0, 0.0)
        self.centre: Vec = (0.0, 0.0, 0.0)
        self.by_shape = False
        self.unlike = 0  # joints that are named after no body part
        self._names(evidence)
        if len({r.key for r in self.roles.values() if r.part in SIDED and r.part != "finger"}) < 6:
            self._shape()
        self._axes()
        self.height = self._height()
        self.at = self._role_positions(self.now)
        self.at_rest = self._role_positions(self.rest)

    # ---- positions ----

    def _rest(self) -> List[Vec]:
        """Bind positions; a joint without one follows its nearest relative that has one."""
        rows = self.joints
        have = [tuple(j["rest"]) if "rest" in j else None for j in rows]
        n = sum(1 for h in have if h)
        if n < 8 or n < 0.15 * len(rows):
            return [tuple(j["pos"]) for j in rows]
        out: List[Optional[Vec]] = list(have)
        for i, j in enumerate(rows):
            if out[i] is not None:
                continue
            k = j["parent"]
            guard = 0
            while k >= 0 and have[k] is None and guard < 200:
                k = rows[k]["parent"]
                guard += 1
            src = k if k >= 0 else next((c for c in self.children[i] if have[c]), -1)
            if src >= 0:
                shift = sub(have[src], tuple(rows[src]["pos"]))
                p = j["pos"]
                out[i] = (p[0] + shift[0], p[1] + shift[1], p[2] + shift[2])
            else:
                out[i] = tuple(j["pos"])
        return out

    # ---- names ----

    def _names(self, evidence) -> None:
        rows = self.joints
        if not rows:
            return
        drop = lexicon.title_words([j["name"] for j in rows])
        read = [lexicon.read(j["name"], drop) for j in rows]
        # Models keep the original Japanese name beside the Maya name: use whichever says more
        for i, j in enumerate(rows):
            if j.get("alt"):
                other = lexicon.read(j["alt"])
                if other.parts or other.limb or other.finger:
                    if not other.side:
                        other.side = read[i].side
                    read[i] = other
        lexicon.settle(read)
        self.names = read
        for i, info in enumerate(read):
            if info.foreign or info.tweak or info.modes & {"switch"}:
                self.unlike += 1
                continue
            part = info.main
            if not part and info.pivots:
                part = "toe" if "toetip" not in info.pivots and "heel" not in info.pivots else ""
            if not part:
                self.unlike += 1
                continue
            side = info.side if part in SIDED else ("" if info.side in ("", "c") else info.side)
            if part in SIDED and side not in ("l", "r"):
                side = ""
            if part not in SIDED and side:
                continue
            sure = info.parts.get(part, 0.8) / (1.0 + 0.3 * info.unknown)
            self.roles[i] = Role(part, side, info.finger if part == "finger" else "", sure, info.chain_no)
        self._settle_shoulders(read)
        for key, slot in evidence.get("hik", {}).items():
            role = self._hik_role(slot)
            if role:
                self.roles[int(key)] = role
        for i, j in enumerate(rows):
            label = j.get("label")
            if isinstance(label, int) and i not in self.roles and not read[i].tweak and not read[i].foreign:
                side = {1: "l", 2: "r"}.get(j.get("label_side"), "")
                if label in _LABEL:
                    self.roles[i] = Role(_LABEL[label], side if _LABEL[label] in SIDED else "", "", 0.8)
                elif label in _LABEL_FINGER:
                    self.roles[i] = Role("finger", side, _LABEL_FINGER[label], 0.8)

    def _settle_shoulders(self, read) -> None:
        """A joint called shoulder is the upper arm when a clavicle is above it, and the clavicle otherwise."""
        for i, info in enumerate(read):
            if i not in self.roles or info.parts.get("upperarm") != 0.5 or "clavicle" not in info.parts:
                continue
            part = ""
            k = self.joints[i]["parent"]
            for _ in range(5):
                if k < 0:
                    break
                if read[k].parts.get("clavicle", 0) == 1.0:
                    part = "upperarm"
                    break
                k = self.joints[k]["parent"]
            todo, seen = list(self.children[i]), 0
            while todo and not part and seen < 12:
                k = todo.pop(0)
                seen += 1
                if read[k].parts.get("upperarm", 0) >= 0.6:
                    part = "clavicle"
                elif read[k].parts.get("forearm", 0) >= 0.6:
                    part = "upperarm"
                todo += self.children[k]
            if part:
                self.roles[i].part = part
                self.roles[i].sure = 0.95

    @staticmethod
    def _hik_role(slot: str) -> Optional[Role]:
        side, rest = "", slot
        for word, s in (("Left", "l"), ("Right", "r")):
            if slot.startswith(word):
                side, rest = s, slot[len(word):]
        if rest in _HIK:
            return Role(_HIK[rest], side)
        for f in ("Thumb", "Index", "Middle", "Ring", "Pinky"):
            if rest.startswith("Hand" + f):
                return Role("finger", side, f.lower())
        if rest.startswith("Spine"):
            return Role("spine")
        return None

    # ---- axes ----

    def _pairs(self, points) -> List[Tuple[Vec, Vec]]:
        groups: Dict[Tuple[str, str], Dict[str, List[Vec]]] = {}
        for i, r in self.roles.items():
            if r.side in ("l", "r") and r.sure > 0.4:
                groups.setdefault((r.part, r.finger), {}).setdefault(r.side, []).append(points[i])
        return [(mean(g["l"]), mean(g["r"])) for g in groups.values() if "l" in g and "r" in g]

    def _axes(self) -> None:
        up = self.up
        pairs = self._pairs(self.rest)
        if pairs:
            total = (0.0, 0.0, 0.0)
            for a, b in pairs:
                d = sub(a, b)
                total = tuple(total[i] + d[i] for i in range(3))
            flat = sub(total, tuple(up[i] * dot(total, up) for i in range(3)))
            self.left = unit(flat)
            self.centre = mean([mean(p) for p in pairs])
        # Toes in front of the ankles
        ahead = []
        for side in ("l", "r"):
            foot = [self.rest[i] for i, r in self.roles.items() if r.part == "foot" and r.side == side]
            toe = [self.rest[i] for i, r in self.roles.items() if r.part == "toe" and r.side == side]
            if foot and toe:
                ahead.append(sub(mean(toe), mean(foot)))
        if ahead:
            v = mean(ahead)
            flat = sub(v, tuple(up[i] * dot(v, up) for i in range(3)))
            self.forward = unit(flat)
        if self.left != (0.0, 0.0, 0.0):
            guess = unit(cross(self.left, up))
            if self.forward == (0.0, 0.0, 0.0) or abs(dot(guess, self.forward)) < 0.3:
                self.forward = guess
            else:
                self.forward = guess if dot(guess, self.forward) > 0 else tuple(-x for x in guess)
        elif self.forward != (0.0, 0.0, 0.0):
            self.left = unit(cross(up, self.forward))

    def _height(self) -> float:
        body = [dot(self.rest[i], self.up) for i, r in self.roles.items() if r.sure > 0.4]
        if len(body) < 6:
            body = [dot(p, self.up) for p in self.rest]
        if not body:
            return 0.0
        body.sort()
        return body[-1] - body[0]

    def _role_positions(self, points) -> Dict[Tuple[str, str, str], Vec]:
        groups: Dict[Tuple[str, str, str], List[Tuple[float, Vec]]] = {}
        for i, r in self.roles.items():
            groups.setdefault(r.key, []).append((r.sure + (1.0 if self.joints[i]["skin"] else 0.0), points[i]))
        out = {}
        for key, rows in groups.items():
            # The skinned joints are the body; IK and FK helper chains may stand somewhere else
            best = max(s for s, _p in rows)
            out[key] = mean([p for s, p in rows if s >= best - 0.05])
        return out

    def side_of(self, point: Vec, points_now: bool = True) -> str:
        """Side of a point by its place, or "" near the middle."""
        if self.left == (0.0, 0.0, 0.0) or not self.height:
            return ""
        base = self.centre
        if points_now:
            pairs = self._now_pairs()
            if pairs is None:
                return ""
            base, axis = pairs
        else:
            axis = self.left
        s = dot(sub(point, base), axis)
        if abs(s) < 0.02 * self.height:
            return "c"
        return "l" if s > 0 else "r"

    def _now_pairs(self):
        if not hasattr(self, "_now"):
            pairs = self._pairs(self.now)
            if not pairs:
                self._now = None
            else:
                d = mean([sub(a, b) for a, b in pairs])
                self._now = (mean([mean(p) for p in pairs]), unit(d))
        return self._now

    # ---- shape of the skeleton ----

    def _shape(self) -> None:
        """Find legs, arms, spine and head from the joint tree alone."""
        rows = self.joints
        pos = self.rest
        found = shape.read([j["parent"] for j in rows], pos, [bool(j["skin"]) for j in rows], self.up)
        if found:
            for i, (part, side, finger, sure) in found.items():
                if i not in self.roles or self.roles[i].part != part:
                    self.roles[i] = Role("cog" if part == "pelvis" else part, side, finger, sure)
            self.by_shape = True
            return
        use = [i for i, j in enumerate(rows) if j["skin"]] or list(range(len(rows)))
        # Keep the ancestors: they connect the skinned joints
        keep = set(use)
        for i in use:
            k = rows[i]["parent"]
            while k >= 0 and k not in keep:
                keep.add(k)
                k = rows[k]["parent"]
        if len(keep) < 12:
            return
        up = self.up
        alt = {i: dot(pos[i], up) for i in keep}
        skin_alt = [alt[i] for i in use]
        low, high = min(skin_alt), max(skin_alt)
        size = high - low
        if size <= 1e-9:
            return
        plane = self._mirror_plane([pos[i] for i in use], size)
        if plane is None:
            return
        axis, offset = plane

        def lateral(i):
            return dot(pos[i], axis) - offset

        kids = {i: [c for c in self.children[i] if c in keep] for i in keep}
        leaves = [i for i in keep if not kids[i]]

        def path(i):
            out = [i]
            while rows[out[-1]]["parent"] in keep:
                out.append(rows[out[-1]]["parent"])
            return out[::-1]

        def tidy(chain):
            """Joints of a chain that really move on, without stacked helpers."""
            out = []
            for i in chain:
                if not out or dist(pos[i], pos[out[-1]]) > 0.012 * size:
                    out.append(i)
            return out

        def mirrored(i):
            want = lateral(i)
            best, gap = None, 0.02 * size
            p = pos[i]
            q = tuple(p[k] - 2 * want * axis[k] for k in range(3))
            for j in keep:
                d = dist(pos[j], q)
                if d < gap and lateral(j) * want < 0:
                    best, gap = j, d
            return best

        # Legs: mirrored chains that reach the floor
        feet = [i for i in leaves if alt[i] < low + 0.10 * size and abs(lateral(i)) > 0.015 * size and mirrored(i) is not None]
        found: Dict[int, Role] = {}
        hips = None
        pelvis_children = []
        for sign, side in ((1, "a"), (-1, "b")):
            mine = [i for i in feet if lateral(i) * sign > 0]
            if not mine:
                return
            tip = max(mine, key=lambda i: (len([j for j in path(i) if abs(lateral(j)) > 0.01 * size]), -alt[i], -i))
            chain = path(tip)
            start = next((k for k, j in enumerate(chain) if lateral(j) * sign > 0.012 * size), None)
            if start is None or start == 0:
                return
            hips = chain[start - 1] if hips is None else hips
            leg = tidy(chain[start:])
            leg = [j for j in leg]
            if len(leg) < 3:
                return
            top = alt[leg[0]]
            ankle = None
            for j in leg:
                if alt[j] < low + 0.14 * (top - low) + 0.02 * size:
                    ankle = j
                    break
            if ankle is None or ankle == leg[0]:
                return
            upper = [j for j in leg if alt[j] > alt[ankle] + 0.02 * size]
            # The knee splits thigh and shin into nearly equal parts
            knee = min(upper[1:] or upper, key=lambda j: (abs(alt[j] - 0.5 * (top + alt[ankle])), j))
            if knee == leg[0]:
                return
            found[leg[0]] = Role("thigh", side, "", 0.8)
            found[knee] = Role("calf", side, "", 0.8)
            found[ankle] = Role("foot", side, "", 0.8)
            after = leg[leg.index(ankle) + 1:]
            if after:
                found[after[0]] = Role("toe", side, "", 0.7)
            pelvis_children.append(chain[start])
        # Arms: mirrored chains above the hips, the one that goes furthest out
        rest_leaves = [i for i in leaves if alt[i] > alt[hips] - 0.35 * size and i not in feet
                       and abs(lateral(i)) > 0.12 * size and path(i)[0] == path(hips)[0]
                       and not any(p in path(i) for p in pelvis_children)]
        chest = None
        for sign, side in ((1, "a"), (-1, "b")):
            mine = [i for i in rest_leaves if lateral(i) * sign > 0]
            if not mine:
                break
            # The hand is where most far chains part
            votes: Dict[int, int] = {}
            for leaf in mine:
                for j in path(leaf):
                    if lateral(j) * sign > 0.05 * size:
                        votes[j] = votes.get(j, 0) + 1
            hand = None
            for j in sorted(votes, key=lambda j: (-len(path(j)), j)):
                branches = [c for c in kids[j] if votes.get(c)]
                if len(branches) >= 3 and abs(lateral(j)) > 0.10 * size:
                    hand = j
                    break
            if hand is None:
                tip = max(mine, key=lambda i: (abs(lateral(i)), -i))
                line = tidy(path(tip))
                out = [j for j in line if lateral(j) * sign > 0.03 * size]
                hand = out[-1] if len(out) >= 3 else None
            if hand is None:
                break
            chain = path(hand)
            start = next((k for k, j in enumerate(chain) if lateral(j) * sign > 0.008 * size), None)
            if start is None:
                break
            chest = chain[start - 1] if chest is None and start else chest
            arm = tidy(chain[start:])
            if len(arm) < 3:
                break
            total = [0.0]
            for a, b in zip(arm, arm[1:]):
                total.append(total[-1] + dist(pos[a], pos[b]))
            # Upper arm: the joint after which about half of the way to the hand is left
            best = None
            for s in range(0, len(arm) - 2):
                whole = total[-1] - total[s]
                for m in range(s + 1, len(arm) - 1):
                    half = (total[m] - total[s]) / whole
                    cost = abs(half - 0.53) + 0.9 * abs(whole / size - 0.30) + (0.10 if s == 0 and len(arm) > 3 else 0.0)
                    if best is None or cost < best[0]:
                        best = (cost, s, m)
            _c, s, m = best
            if s > 0:
                found[arm[s - 1]] = Role("clavicle", side, "", 0.75)
            found[arm[s]] = Role("upperarm", side, "", 0.8)
            found[arm[m]] = Role("forearm", side, "", 0.8)
            found[hand] = Role("hand", side, "", 0.8)
            self._shape_fingers(hand, side, kids, pos, size, found, arm[m])
        found[hips] = Role("cog", "", "", 0.7)
        # Spine: from the hips to where the arms leave; neck and head above
        if chest is not None:
            # In MMD models the hips are no parent of the spine: both hang on one bone
            shared = [j for j in path(chest) if j in path(hips)]
            line = tidy(path(chest)[path(chest).index(shared[-1]):])
            line = [j for k, j in enumerate(line) if k == 0 or alt[j] > alt[hips] - 0.02 * size]
            for j in line[1:-1]:
                found.setdefault(j, Role("spine", "", "", 0.7))
            if chest != hips:
                found[chest] = Role("chest", "", "", 0.75)
            tops = [i for i in leaves if chest in path(i) and abs(lateral(i)) < 0.03 * size and alt[i] > alt[chest]]
            if tops:
                tip = max(tops, key=lambda i: (alt[i], -i))
                line = tidy(path(tip)[path(tip).index(chest):])[1:]
                line = [j for j in line if abs(lateral(j)) < 0.03 * size]
                # The head carries the face and the hair: many children, or the last joint before the tip
                busy = max(line, key=lambda j: (len(kids[j]), -line.index(j))) if line else None
                if line:
                    head = busy if busy is not None and len(kids[busy]) >= 3 and line.index(busy) > 0 else \
                        (line[1] if len(line) > 1 else line[0])
                    found[head] = Role("head", "", "", 0.7)
                    for j in line[:line.index(head)]:
                        found[j] = Role("neck", "", "", 0.7)
        top = path(hips)[0]
        if top != hips:
            found.setdefault(top, Role("root", "", "", 0.6))
        # Which of the two sides is the left one? The toes tell where the front is.
        front = []
        for i, r in found.items():
            if r.part == "foot":
                toes = [k for k, q in found.items() if q.part == "toe" and q.side == r.side]
                if toes:
                    front.append(sub(pos[toes[0]], pos[i]))
        if front:
            v = mean(front)
            left = cross(up, v)
            swap = dot(left, axis) < 0
        else:
            swap = False
        for r in found.values():
            if r.side:
                r.side = {"a": "r", "b": "l"}[r.side] if swap else {"a": "l", "b": "r"}[r.side]
        # Copies of the skeleton at the same place (FK and IK chains) are the same body part
        spots = [(i, pos[i]) for i in found]
        for j in range(len(rows)):
            if j in found:
                continue
            for i, p in spots:
                if dist(pos[j], p) < 0.002 * size and not (found[i].part == "finger"):
                    found[j] = Role(found[i].part, found[i].side, "", 0.6)
                    break
        for i, r in found.items():
            if i not in self.roles or self.roles[i].part != r.part:
                self.roles[i] = r
        self.by_shape = True

    def _shape_fingers(self, hand, side, kids, pos, size, found, elbow) -> None:
        """Order the chains of a hand across the palm and give them finger names."""
        chains = []
        for c in kids[hand]:
            line = [c]
            while kids[line[-1]]:
                line.append(max(kids[line[-1]], key=lambda k: (dist(pos[k], pos[hand]), -k)))
            line = [j for k, j in enumerate(line) if k == 0 or dist(pos[j], pos[line[k - 1]]) > 0.002 * size]
            if dist(pos[line[-1]], pos[hand]) > 0.02 * size and len(line) >= 2:
                chains.append(line)
        if not 2 <= len(chains) <= 7:
            return
        along = unit(sub(pos[hand], pos[elbow]))
        # The thumb starts nearest to the wrist and points away from the others
        tips = [unit(sub(pos[c[-1]], pos[c[0]])) for c in chains]

        def apart(k):
            return sum(1.0 - dot(tips[k], tips[m]) for m in range(len(chains)) if m != k)

        thumb = max(range(len(chains)), key=lambda k: apart(k))
        others = [k for k in range(len(chains)) if k != thumb]
        bases = [pos[chains[k][min(1, len(chains[k]) - 1)]] for k in others]
        if len(bases) >= 2:
            far = max(((a, b) for a in range(len(bases)) for b in range(len(bases)) if a != b),
                      key=lambda ab: dist(bases[ab[0]], bases[ab[1]]))
            across = unit(sub(bases[far[1]], bases[far[0]]))
            across = unit(sub(across, tuple(along[i] * dot(across, along) for i in range(3))))
        else:
            across = (0.0, 0.0, 0.0)
        order = sorted(others, key=lambda k: dot(pos[chains[k][min(1, len(chains[k]) - 1)]], across))
        # The index finger is on the side of the thumb
        if len(order) > 1:
            place = [dot(pos[chains[k][min(1, len(chains[k]) - 1)]], across) for k in (order[0], order[-1])]
            mine = dot(pos[chains[thumb][min(1, len(chains[thumb]) - 1)]], across)
            if abs(mine - place[0]) > abs(mine - place[1]):
                order.reverse()
        names = {4: ("index", "middle", "ring", "pinky"), 3: ("index", "middle", "pinky"), 2: ("index", "middle"),
                 1: ("index",)}.get(len(order), ("index", "middle", "ring", "pinky"))
        for j in chains[thumb]:
            found[j] = Role("finger", side, "thumb", 0.7)
        for k, name in zip(order, names):
            for j in chains[k]:
                found[j] = Role("finger", side, name, 0.7)

    def _mirror_plane(self, points: List[Vec], size: float):
        """(normal, offset) of the plane the skeleton is mirrored at, or None."""
        up = self.up
        a = (1.0, 0.0, 0.0) if abs(up[0]) < 0.9 else (0.0, 0.0, 1.0)
        e1 = unit(sub(a, tuple(up[i] * dot(a, up) for i in range(3))))
        e2 = cross(up, e1)
        cell = 0.02 * size
        best = None
        step = max(1, len(points) // 220)
        sample = points[::step] if len(points) > 260 else points
        flat = [(dot(p, e1), dot(p, e2), dot(p, up)) for p in points]
        probe = [(dot(p, e1), dot(p, e2), dot(p, up)) for p in sample]
        for deg in range(0, 180, 5):
            c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            across = [x * c + y * s for x, y, _z in flat]
            grid = set()
            for (x, y, z), t in zip(flat, across):
                grid.add((round(t / cell), round((-x * s + y * c) / cell), round(z / cell)))
            ordered = sorted(across)
            middle = ordered[len(ordered) // 2]
            tried = {middle, 0.5 * (ordered[0] + ordered[-1]), sum(across) / len(across), 0.0}
            for off in tried:
                hit = 0
                for x, y, z in probe:
                    t = x * c + y * s
                    if abs(t - off) < 0.04 * size:
                        continue
                    kt = round((2 * off - t) / cell)
                    ky, kz = round((-x * s + y * c) / cell), round(z / cell)
                    if any((kt + a, ky + b, kz + d) in grid for a in (-1, 0, 1) for b in (-1, 0, 1) for d in (-1, 0, 1)):
                        hit += 1
                if best is None or hit > best[0]:
                    best = (hit, deg, off)
        if best is None or best[0] < max(6, 0.12 * len(probe)):
            return None
        _h, deg, off = best
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        axis = tuple(e1[i] * c + e2[i] * s for i in range(3))
        return axis, off
