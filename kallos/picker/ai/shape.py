"""Reads a body from the shape of its skeleton alone, for joints whose names say nothing (joint23, Bone.017).

A small network looks at every joint: where it stands, what hangs below it, whether it has a twin on the other
side. A second one looks again and also sees what the first one thought of the parents, the children and the twin.
Then the best legs, arms, spine and fingers are picked as whole chains, left and right together, so that a braid
to the floor is no leg and a sleeve no arm.

The network learned from skeletons whose joints do have names: lexicon.py read the names, the network only got the
shape. Its numbers are in shape_model.json. Plain Python: no numpy, no Maya calls, no internet.
"""

from __future__ import annotations

import json
import math
import os
from operator import mul
from typing import Any, Dict, List, Optional, Sequence, Tuple

Vec = Tuple[float, float, float]
CLASSES = ("none", "pelvis", "spine", "neck", "head", "clavicle", "upperarm", "forearm", "hand",
           "thigh", "calf", "foot", "toe", "thumb", "finger")
_C = {name: i for i, name in enumerate(CLASSES)}
_MODEL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shape_model.json")
_MODEL: Optional[Dict[str, Any]] = None


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _gap(a, b):
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _planes(parents, points, use, up, size) -> List[Tuple[Vec, float]]:
    """Upright planes the skeleton could be mirrored at, the likeliest first: at most two, far apart in angle.

    A joint and its mirror image are equally deep in the tree and carry equally much. That tells left and right
    from front and back, which look alike on a body that stands with its arms out."""
    a = (1.0, 0.0, 0.0) if abs(up[0]) < 0.9 else (0.0, 0.0, 1.0)
    e1 = _unit(_sub(a, tuple(c * _dot(a, up) for c in up)))
    e2 = _cross(up, e1)
    depth, below = {}, {}
    for i in use:
        k, n = parents[i], 0
        while k >= 0 and n < 2000:
            below[k] = below.get(k, 0) + 1
            k = parents[k]
            n += 1
        depth[i] = n
    flat = [(_dot(points[i], e1), _dot(points[i], e2), _dot(points[i], up), depth[i], below.get(i, 0)) for i in use]
    probe = flat[::max(1, len(flat) // 220)] if len(flat) > 260 else flat
    cell = 0.02 * size

    def score(deg):
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        grid: Dict[Tuple[int, int, int], List[Tuple[int, int]]] = {}
        across = []
        for x, y, z, d, b in flat:
            t = x * c + y * s
            across.append(t)
            grid.setdefault((int(round(t / cell)), int(round((y * c - x * s) / cell)), int(round(z / cell))), []).append((d, b))
        ordered = sorted(across)
        best = (0.0, 0.0)
        for off in sorted({ordered[len(ordered) // 2], 0.5 * (ordered[0] + ordered[-1]), sum(across) / len(across), 0.0}):
            hit = 0.0
            for x, y, z, d, b in probe:
                t = x * c + y * s
                if abs(t - off) < 0.03 * size:
                    continue
                kt, ky, kz = int(round((2 * off - t) / cell)), int(round((y * c - x * s) / cell)), int(round(z / cell))
                most = 0.0
                for i in (-1, 0, 1):
                    for j in (-1, 0, 1):
                        for k in (-1, 0, 1):
                            for e, g in grid.get((kt + i, ky + j, kz + k), ()):
                                most = max(most, 1.0 if e == d and g == b else 0.5 if e == d else 0.2)
                hit += most
            if hit > best[0]:
                best = (hit, off)
        return best

    rows = [score(deg) + (deg,) for deg in range(0, 180, 6)]
    out = []
    for hit, off, deg in sorted(rows, key=lambda r: (-r[0], r[2])):
        if len(out) == 2 or hit < max(4.0, 0.08 * len(probe)):
            break
        if any(min(abs(deg - o), 180 - abs(deg - o)) < 40 for _h, _o, o in out):
            continue
        for step in (3.0, 1.5, 0.75):
            for turn in (deg - step, deg + step):
                h, o = score(turn)
                if h > hit:
                    hit, off, deg = h, o, turn
        out.append((hit, off, deg))
    planes = []
    for _hit, off, deg in out:
        c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
        axis = tuple(e1[i] * c + e2[i] * s for i in range(3))
        planes.append((axis, off))
    return planes


class Node:
    """One place of the skeleton: a joint, together with the joints that sit on the same spot in the same chain."""

    __slots__ = ("joints", "parent", "kids", "p", "skin", "depth", "below", "reach", "low", "high", "wide", "twin", "tip")

    def __init__(self, joint, parent, p, skin):
        self.joints = [joint]
        self.parent = parent
        self.kids: List[int] = []
        self.p = p  # (across, up, ahead) in body heights
        self.skin = skin
        self.depth = 0
        self.below = 0      # joints further down
        self.reach = 0      # joints of the longest chain further down
        self.low = self.high = p[1]
        self.wide = abs(p[0])
        self.twin = -1
        self.tip = 0        # the end of the longest chain


class Shape:
    """The skeleton as places, measured in the character's own axes."""

    def __init__(self, parents: Sequence[int], points: Sequence[Vec], skins: Sequence[bool], up: Vec,
                 plane: Optional[Tuple[Vec, float]] = None) -> None:
        """Without a plane the most likely one is taken; `planes` then holds all that are worth a look."""
        self.ok = False
        self.up = up
        self.planes: List[Tuple[Vec, float]] = []
        use = [i for i, s in enumerate(skins) if s]
        if len(use) < 12:
            use = list(range(len(points)))
        keep = set(use)
        for i in use:
            k = parents[i]
            while k >= 0 and k not in keep:
                keep.add(k)
                k = parents[k]
        if len(keep) < 12:
            return
        inside, low, size = self._extent([_dot(points[i], up) for i in use])
        if size <= 1e-9:
            return
        use = [i for i in use if inside(_dot(points[i], up))]
        if plane is None:
            self.planes = _planes(parents, points, use, up, size)
            if not self.planes:
                return
            plane = self.planes[0]
        self.axis, self.offset = plane
        self.ahead = _cross(self.axis, up)
        self.low, self.size = low, size
        middle = sorted(_dot(points[i], self.ahead) for i in use)[len(use) // 2]
        self.nodes: List[Node] = []
        self.node_of: Dict[int, int] = {}
        order = sorted(keep, key=lambda i: self._depth(i, parents))
        for i in order:
            q = points[i]
            p = ((_dot(q, self.axis) - self.offset) / size, (_dot(q, up) - low) / size, (_dot(q, self.ahead) - middle) / size)
            k = parents[i]
            while k >= 0 and k not in self.node_of:
                k = parents[k]
            above = self.node_of[k] if k >= 0 else -1
            if above >= 0 and _gap(self.nodes[above].p, p) < 0.0012:
                self.nodes[above].joints.append(i)
                self.nodes[above].skin = self.nodes[above].skin or bool(skins[i])
                self.node_of[i] = above
                continue
            self.node_of[i] = len(self.nodes)
            self.nodes.append(Node(i, above, p, bool(skins[i])))
            if above >= 0:
                self.nodes[above].kids.append(self.node_of[i])
                self.nodes[self.node_of[i]].depth = self.nodes[above].depth + 1
        for n in range(len(self.nodes) - 1, -1, -1):  # children come after their parents
            node = self.nodes[n]
            node.tip = n if not node.kids else 0
            for k in node.kids:
                kid = self.nodes[k]
                node.below += 1 + kid.below
                if kid.reach + 1 > node.reach:
                    node.reach, node.tip = kid.reach + 1, kid.tip
                node.low, node.high = min(node.low, kid.low), max(node.high, kid.high)
                node.wide = max(node.wide, kid.wide)
        self._twins()
        self._straighten()
        self.ok = len(self.nodes) >= 12

    @staticmethod
    def _depth(i, parents):
        n = 0
        while i >= 0 and n < 2000:
            i = parents[i]
            n += 1
        return n

    @staticmethod
    def _extent(heights):
        """The floor and the height of the character. A few joints far away from all others do not count."""
        rows = sorted(heights)
        n = len(rows)
        a, b = rows[int(0.04 * (n - 1))], rows[int(math.ceil(0.96 * (n - 1)))]
        room = 0.30 * max(b - a, 1e-12)
        lo, hi = a, b
        for h in reversed([h for h in rows if h < a]):
            if lo - h > room:
                break
            lo = h
        for h in [h for h in rows if h > b]:
            if h - hi > room:
                break
            hi = h
        return (lambda h: lo - 1e-9 <= h <= hi + 1e-9), lo, hi - lo

    def _twins(self):
        """The node on the other side of the body: at the mirrored place, with as much hanging below it."""
        cell = 0.02
        grid: Dict[Tuple[int, int, int], List[int]] = {}
        for n, node in enumerate(self.nodes):
            grid.setdefault(tuple(int(math.floor(c / cell)) for c in node.p), []).append(n)
        for n, node in enumerate(self.nodes):
            if abs(node.p[0]) < 0.004:
                continue
            want = (-node.p[0], node.p[1], node.p[2])
            at = tuple(int(math.floor(c / cell)) for c in want)
            best = None
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        for k in grid.get((at[0] + dx, at[1] + dy, at[2] + dz), ()):
                            other = self.nodes[k]
                            d = _gap(other.p, want)
                            if d < cell and other.p[0] * node.p[0] < 0:
                                cost = d + 0.004 * abs(other.depth - node.depth) + 0.002 * min(9, abs(other.below - node.below)) \
                                    + (0.004 if other.skin != node.skin else 0.0)
                                if best is None or (cost, k) < best:
                                    best = (cost, k)
            if best:
                node.twin = best[1]

    def _straighten(self):
        """The search for the plane goes in steps; the pairs it found tell the angle and the middle exactly."""
        pairs = [(n.p, self.nodes[n.twin].p) for n in self.nodes if n.p[0] > 0.02 and n.twin >= 0]
        if len(pairs) < 4:
            return
        x = sum(a[0] - b[0] for a, b in pairs)
        z = sum(a[2] - b[2] for a, b in pairs)
        length = math.sqrt(x * x + z * z)
        c, s = x / length, z / length
        shift = sum((a[0] + b[0]) * c + (a[2] + b[2]) * s for a, b in pairs) / (2.0 * len(pairs))
        if abs(s) < 0.002 and abs(shift) < 0.0005 or abs(s) > 0.15:
            return
        for n in self.nodes:
            n.p = (n.p[0] * c + n.p[2] * s - shift, n.p[1], n.p[2] * c - n.p[0] * s)
            n.wide = abs(n.p[0])
            n.twin = -1
        for n in range(len(self.nodes) - 1, 0, -1):
            node = self.nodes[n]
            if node.parent >= 0:
                self.nodes[node.parent].wide = max(self.nodes[node.parent].wide, node.wide)
        self._twins()

    # ---- what the network sees ----

    def features(self) -> List[List[float]]:
        nodes = self.nodes
        total = float(len(nodes))
        heights = sorted(n.p[1] for n in nodes if n.skin) or [0.0, 1.0]

        def rank(y):
            lo, hi = 0, len(heights)
            while lo < hi:
                mid = (lo + hi) // 2
                if heights[mid] < y:
                    lo = mid + 1
                else:
                    hi = mid
            return lo / float(len(heights))

        def step(a, b):
            d = _sub(b.p, a.p)
            side = 1.0 if (a.p[0] if abs(a.p[0]) > 0.004 else b.p[0]) >= 0 else -1.0
            return [side * d[0], d[1], abs(d[2]), math.sqrt(_dot(d, d))]

        rows = []
        for n, node in enumerate(nodes):
            up = nodes[node.parent] if node.parent >= 0 else node
            upper = nodes[up.parent] if up.parent >= 0 else up
            main = nodes[max(node.kids, key=lambda k: (nodes[k].reach, nodes[k].below, -k))] if node.kids else node
            lower = nodes[max(main.kids, key=lambda k: (nodes[k].reach, nodes[k].below, -k))] if main.kids else main
            tip = nodes[node.tip]
            # chains that start here, like the fingers of a hand
            rays = [nodes[k] for k in node.kids if nodes[k].reach >= 1]
            ray_len = [_gap(nodes[k.tip].p, node.p) for k in rays]
            # the way from the middle of the body
            k, count, first = n, 0, node
            while nodes[k].parent >= 0 and abs(nodes[k].p[0]) > 0.006 and count < 60:
                first = nodes[k]
                k = nodes[k].parent
                count += 1
            centre = nodes[k]
            siblings = len(up.kids) if node.parent >= 0 else 1
            row = [abs(node.p[0]), node.p[1], abs(node.p[2]), rank(node.p[1]), 1.0 if node.skin else 0.0,
                   1.0 if node.twin >= 0 else 0.0, 1.0 if abs(node.p[0]) < 0.006 else 0.0,
                   min(len(node.kids), 12) / 6.0, math.log(1.0 + node.below) / 6.0, node.below / total,
                   min(node.reach, 20) / 10.0, min(node.depth, 30) / 15.0, min(siblings, 12) / 6.0,
                   node.low, node.high, node.wide]
            row += step(up, node) + step(upper, up) + step(node, main) + step(main, lower) + step(node, tip)
            row += [len(rays) / 4.0, sum(ray_len) / len(ray_len) if rays else 0.0,
                    max(ray_len) - min(ray_len) if rays else 0.0,
                    sum(1 for r in rays if r.reach <= 4) / 5.0,
                    sum(1 for c in node.kids if nodes[c].twin >= 0) / 4.0,
                    sum(1 for c in node.kids if abs(nodes[c].p[0]) < 0.006) / 3.0,
                    min(count, 20) / 8.0, _gap(first.p, node.p), centre.p[1], node.p[1] - centre.p[1],
                    _gap(centre.p, node.p), main.reach / 10.0, main.below / total, up.below / total,
                    min(len(up.kids), 12) / 6.0, len(main.kids) / 6.0, _bend(up.p, node.p, main.p),
                    _bend(node.p, main.p, lower.p)]
            rows.append(row)
        return rows

    def second_look(self, rows, first) -> List[List[float]]:
        """The same numbers and what the first network thought of the joint, its relatives and the whole body."""
        nodes = self.nodes
        width = len(CLASSES)
        blank = [0.0] * width
        above, below = [blank] * len(nodes), [blank] * len(nodes)
        for n, node in enumerate(nodes):
            if node.parent >= 0:
                a, b = above[node.parent], first[node.parent]
                above[n] = [x if x > y else y for x, y in zip(a, b)]
        for n in range(len(nodes) - 1, -1, -1):
            k = nodes[n].parent
            if k >= 0:
                below[k] = [max(x, y, z) for x, y, z in zip(below[k], below[n], first[n])]
        # where the parts seem to be
        marks = []
        for part in ("pelvis", "head", "hand", "thigh", "foot"):
            c = _C[part]
            best = sorted(range(len(nodes)), key=lambda n: -first[n][c])[:4]
            w = [first[n][c] + 1e-6 for n in best]
            marks.append([sum(x * (abs(nodes[n].p[0]) if a == 0 else nodes[n].p[a]) for x, n in zip(w, best)) / sum(w)
                          for a in (0, 1)])
        out = []
        for n, node in enumerate(nodes):
            twin = first[node.twin] if node.twin >= 0 else blank
            up = first[node.parent] if node.parent >= 0 else blank
            kid = first[max(node.kids, key=lambda k: (nodes[k].reach, nodes[k].below, -k))] if node.kids else blank
            row = rows[n] + first[n] + up + kid + above[n] + below[n] + twin
            for m in marks:
                row = row + [abs(node.p[0]) - m[0], node.p[1] - m[1]]
            out.append(row)
        return out


def _bend(a, b, c):
    u, v = _sub(b, a), _sub(c, b)
    n = math.sqrt(_dot(u, u) * _dot(v, v))
    return _dot(u, v) / n if n > 1e-12 else 0.0


# ---- network ----

def _model() -> Optional[Dict[str, Any]]:
    global _MODEL
    if _MODEL is None:
        try:
            with open(_MODEL_FILE, "r", encoding="utf-8") as f:
                _MODEL = json.load(f)
        except (OSError, ValueError):
            _MODEL = {}
    return _MODEL or None


def _run(net: Dict[str, Any], rows: List[List[float]]) -> List[List[float]]:
    """Two layers with ReLU between them, then a softmax over the classes."""
    mean, scale = net["mean"], net["scale"]
    w1, b1, w2, b2 = net["w1"], net["b1"], net["w2"], net["b2"]
    out = []
    for row in rows:
        x = [max(-6.0, min(6.0, (v - m) * s)) for v, m, s in zip(row, mean, scale)]
        h = [sum(map(mul, w, x)) + b for w, b in zip(w1, b1)]
        h = [v if v > 0.0 else 0.0 for v in h]
        y = [sum(map(mul, w, h)) + b for w, b in zip(w2, b2)]
        top = max(y)
        e = [math.exp(v - top) for v in y]
        t = sum(e)
        out.append([v / t for v in e])
    return out


def judge(shape: Shape) -> Optional[List[List[float]]]:
    """For every node how likely each class is, or None without the model file."""
    model = _model()
    if not model or not shape.ok:
        return None
    rows = shape.features()
    first = _run(model["first"], rows)
    return _run(model["second"], shape.second_look(rows, first))


# ---- whole chains ----

Found = Dict[int, Tuple[str, str, str, float]]  # node: part, side ("a" or "b"), finger, how sure


class _Reader:
    """Picks the chains of the body out of the judgement of the single nodes."""

    def __init__(self, shape: Shape, chance: List[List[float]]) -> None:
        self.nodes = shape.nodes
        # Both sides are judged together: what the twin looks like counts as much as the node itself
        self.chance = []
        for n, node in enumerate(self.nodes):
            row = chance[n]
            if node.twin >= 0:
                row = [0.5 * (a + b) for a, b in zip(row, chance[node.twin])]
            self.chance.append(row)
        self.found: Found = {}
        # How much there is in the tree a node belongs to: a scene may hold several skeletons at one place
        self.tree: List[int] = []
        for n, node in enumerate(self.nodes):
            self.tree.append(self.tree[node.parent] if node.parent >= 0 else node.below)

    def p(self, n: int, part: str) -> float:
        return self.chance[n][_C[part]]

    def say(self, n: int, part: str) -> float:
        node = self.nodes[n]
        # Of two joints at the same place the one that carries the rest is meant
        return math.log(self.p(n, part) + 0.002) + (0.25 if node.skin else 0.0) + (0.25 if node.twin >= 0 else 0.0) \
            + 0.03 * math.log(1.0 + node.below) + 0.10 * math.log(1.0 + self.tree[n])

    def path(self, n: int) -> List[int]:
        out = [n]
        while self.nodes[out[-1]].parent >= 0:
            out.append(self.nodes[out[-1]].parent)
        return out[::-1]

    def under(self, n: int, top: int) -> bool:
        while n > top:  # parents come first
            n = self.nodes[n].parent
        return n == top

    def _limb(self, sign: float, parts: Tuple[str, str, str]) -> Optional[Tuple[float, Tuple[int, int, int]]]:
        """The best start, middle and end of a limb on one side."""
        near = 0.004 if parts[0] == "thigh" else 0.01
        mine = [n for n, node in enumerate(self.nodes) if node.p[0] * sign > near]
        rows = []
        for part in parts:
            some = sorted((n for n in mine if self.p(n, part) > 0.004), key=lambda n: (-self.say(n, part), n))[:14]
            rows.append([(n, self.say(n, part)) for n in some])
        best = None
        for a, sa in rows[0]:
            for b, sb in rows[1]:
                if b <= a or not self.under(b, a):
                    continue
                one = _gap(self.nodes[a].p, self.nodes[b].p)
                if one < 0.03:
                    continue
                for c, sc in rows[2]:
                    if c <= b or not self.under(c, b):
                        continue
                    two = _gap(self.nodes[b].p, self.nodes[c].p)
                    if two < 0.03:
                        continue
                    odd = max(0.0, abs(math.log(one / two)) - 0.45)
                    score = sa + sb + sc - 3.0 * odd
                    if best is None or score > best[0]:
                        best = (score, (a, b, c))
        if not best or best[0] < -7.5:
            return None
        line = list(best[1])
        for k in range(3):  # a helper at the same place is not the joint that carries the limb
            for n, node in enumerate(self.nodes):
                if (self.tree[n], node.below) > (self.tree[line[k]], self.nodes[line[k]].below) and _gap(node.p, self.nodes[line[k]].p) < 0.003 \
                        and (k == 0 or self.under(n, line[k - 1])) and (k == 2 or self.under(line[k + 1], n)):
                    line[k] = n
        return best[0], (line[0], line[1], line[2])

    def _next(self, top: int, part: str, least: float) -> int:
        """The best node of a kind below `top`, or -1."""
        rows = [n for n in range(top + 1, len(self.nodes)) if self.p(n, part) > least and self.under(n, top)]
        return max(rows, key=lambda n: (self.say(n, part), -n)) if rows else -1

    def _put(self, n: int, part: str, side: str = "", finger: str = "") -> None:
        kind = "thumb" if finger == "thumb" else "spine" if part == "chest" else part
        self.found[n] = (part, side, finger, round(0.55 + 0.4 * self.p(n, kind), 3))

    def run(self) -> Found:
        nodes = self.nodes
        starts, hands = {}, {}
        for sign, side in ((1.0, "a"), (-1.0, "b")):
            leg = self._limb(sign, ("thigh", "calf", "foot"))
            if leg:
                for n, part in zip(leg[1], ("thigh", "calf", "foot")):
                    self._put(n, part, side)
                toe = self._next(leg[1][2], "toe", 0.08)
                if toe >= 0:
                    self._put(toe, "toe", side)
                starts["thigh" + side] = leg[1][0]
            arm = self._limb(sign, ("upperarm", "forearm", "hand"))
            if arm:
                for n, part in zip(arm[1], ("upperarm", "forearm", "hand")):
                    self._put(n, part, side)
                above = [n for n in self.path(arm[1][0])[:-1] if nodes[n].p[0] * sign > 0.002 and self.p(n, "clavicle") > 0.15]
                if above:
                    self._put(max(above, key=lambda n: (self.say(n, "clavicle"), -n)), "clavicle", side)
                starts["arm" + side] = min([arm[1][0]] + above)
                hands[side] = (arm[1][2], arm[1][1])
        self._middle(starts)
        self.ahead = self._facing(hands)
        for side, (hand, elbow) in sorted(hands.items()):
            self._fingers(hand, elbow, side)
        return self.found

    def _facing(self, hands) -> float:
        """Above 0 when the character looks along the third axis. The toes point ahead; without toes the thumbs do."""
        nodes, out = self.nodes, 0.0
        for side in "ab":
            foot = [n for n, v in self.found.items() if v[:2] == ("foot", side)]
            toe = [n for n, v in self.found.items() if v[:2] == ("toe", side)]
            if foot and toe:
                out += self.p(toe[0], "toe") * (nodes[toe[0]].p[2] - nodes[foot[0]].p[2])
            if side in hands:
                hand = hands[side][0]
                thumb = self._next(hand, "thumb", 0.4)
                if thumb >= 0:
                    out += 0.4 * self.p(thumb, "thumb") * (nodes[thumb].p[2] - nodes[hand].p[2])
        return out

    # ---- spine ----

    def _middle(self, starts: Dict[str, int]) -> None:
        nodes = self.nodes

        def shared(names) -> int:
            rows = [self.path(starts[k])[:-1] for k in names if k in starts]
            if not rows:
                return -1
            same = [n for n in rows[0] if all(n in r for r in rows)]
            return same[-1] if same else -1

        hips, chest = shared(("thigha", "thighb")), shared(("arma", "armb"))
        centre = [n for n, node in enumerate(nodes) if abs(node.p[0]) < 0.02 and n not in self.found]
        rows = [n for n in centre if self.p(n, "pelvis") > 0.10]
        if hips >= 0:
            rows = [n for n in rows if nodes[n].p[1] > nodes[starts.get("thigha", starts.get("thighb"))].p[1] - 0.12]
        pelvis = max(rows, key=lambda n: (self.say(n, "pelvis") + (0.7 if n == hips else 0.0), -n)) if rows else hips
        if pelvis >= 0:
            self._put(pelvis, "pelvis")
        if chest >= 0 and chest != pelvis:
            way = self.path(chest)
            base = [n for n in way if hips >= 0 and self.under(hips, n)] or way[:1]
            line, floor = [], nodes[pelvis].p[1] if pelvis >= 0 else 0.0
            for n in way[way.index(base[-1]):]:
                if n in self.found or nodes[n].p[1] < floor - 0.02 or n != chest and self.p(n, "spine") < 0.12:
                    continue
                if not line or _gap(nodes[line[-1]].p, nodes[n].p) > 0.008:
                    line.append(n)
            for n in line:
                self._put(n, "spine")
            self._put(chest, "chest")
            heads = [n for n in centre if n > chest and self.under(n, chest) and self.p(n, "head") > 0.05
                     and nodes[n].p[1] > nodes[chest].p[1]]
            if heads:
                head = max(heads, key=lambda n: (self.say(n, "head"), -n))
                self._put(head, "head")
                line = [n for n in self.path(head) if n > chest and self.under(n, chest)]
                necks = [n for n in line[:-1] if self.p(n, "neck") > 0.5]
                if necks:  # hair may look like a head: the head is what carries the hair and the face
                    much = 1.15 * nodes[head].below + 3
                    above = [n for n in line[:-1] if n > necks[-1] and nodes[n].below > much
                             and _gap(nodes[n].p, nodes[necks[0]].p) > 0.02]
                    if above:
                        del self.found[head]
                        head = above[0]
                        self._put(head, "head")
                necks = [n for n in line if n < head and self.p(n, "neck") > 0.15]
                for n in necks:
                    self._put(n, "neck")
        if pelvis >= 0:
            top = self.path(pelvis)[0]
            if top not in self.found:
                self.found[top] = ("root", "", "", 0.6)

    # ---- fingers ----

    def _fingers(self, hand: int, elbow: int, side: str) -> None:
        nodes = self.nodes
        like = lambda n: self.p(n, "thumb") + self.p(n, "finger")
        chains, todo = [], list(nodes[hand].kids)
        while todo:
            k = todo.pop(0)
            line = [k]
            while nodes[line[-1]].kids:
                line.append(max(nodes[line[-1]].kids, key=lambda c: (nodes[c].reach + 2.0 * like(c), -c)))
            # a palm joint that carries several fingers
            many = [c for c in nodes[k].kids if nodes[c].reach >= 1 and like(c) > 0.4]
            if len(many) >= 2:
                todo += nodes[k].kids
                continue
            good = [n for n in line if like(n) > 0.35]
            if len(good) >= 2 and _gap(nodes[good[-1]].p, nodes[hand].p) > 0.015:
                chains.append(good)
        chains.sort(key=lambda c: -sum(like(n) for n in c) / len(c))
        chains = chains[:5]
        if not chains:
            return
        along = _unit(_sub(nodes[hand].p, nodes[elbow].p))
        base = {k: nodes[chains[k][min(1, len(chains[k]) - 1)]].p for k in range(len(chains))}
        share = [sum(self.p(n, "thumb") for n in c) / len(c) for c in chains]
        thumb = max(range(len(chains)), key=lambda k: share[k])
        if len(chains) < 5 and share[thumb] < 0.25:  # five chains always have a thumb
            thumb = -1
        others = [k for k in range(len(chains)) if k != thumb]
        across = (0.0, 0.0, 0.0)
        if len(others) >= 2:
            a, b = max(((a, b) for a in others for b in others if a < b), key=lambda ab: _gap(base[ab[0]], base[ab[1]]))
            across = _sub(base[b], base[a])
            across = _unit(_sub(across, tuple(c * _dot(across, along) for c in along)))
        order = sorted(others, key=lambda k: _dot(base[k], across))
        if len(order) > 1:
            if thumb >= 0:  # the index finger is beside the thumb
                t = _dot(nodes[chains[thumb][0]].p, across)
                turn = abs(t - _dot(base[order[0]], across)) > abs(t - _dot(base[order[-1]], across))
            else:  # or in front, whether the arm hangs or is held out
                turn = (base[order[0]][2] - base[order[-1]][2]) * (1.0 if self.ahead >= 0.0 else -1.0) < 0.0
            if turn:
                order.reverse()
        names = {4: ("index", "middle", "ring", "pinky"), 3: ("index", "middle", "pinky"), 2: ("index", "middle"),
                 1: ("index",)}.get(len(order), ("index", "middle", "ring", "pinky"))
        if thumb >= 0:
            for n in chains[thumb]:
                self._put(n, "finger", side, "thumb")
        for k, name in zip(order, names):
            for n in chains[k]:
                self._put(n, "finger", side, name)


def _unit(a):
    n = math.sqrt(_dot(a, a))
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-12 else (0.0, 0.0, 0.0)


LIMBS = ("thigh", "calf", "foot", "upperarm", "forearm", "hand")
ENOUGH = 0.45  # props, hair and cloth stay below, bodies are above 0.5


def rate(reader: _Reader) -> Tuple[float, float]:
    """How much the found limbs look like the limbs of a body, 0 to 1 (a missing one counts as 0), and how well
    left and right mirror each other."""
    at = {(v[0], v[1]): n for n, v in reader.found.items() if v[0] in LIMBS}
    look = sum(reader.p(n, k[0]) for k, n in at.items()) / (2.0 * len(LIMBS))
    same = 0
    for part in LIMBS:
        if (part, "a") in at and (part, "b") in at:
            a, b = reader.nodes[at[part, "a"]].p, reader.nodes[at[part, "b"]].p
            same += _gap((-a[0], a[1], a[2]), b) < 0.05
    return look, same / float(len(LIMBS))


def read(parents: Sequence[int], points: Sequence[Vec], skins: Sequence[bool], up: Vec,
         least: float = ENOUGH) -> Optional[Dict[int, Tuple[str, str, str, float]]]:
    """{joint: (part, "l" / "r" / "", finger, how sure)}, or None when this is no body that can be read."""
    best = None
    for axis in [up] + [a for a in ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0)) if abs(_dot(a, up)) < 0.5]:
        if best and best[0] >= least:
            break  # only a body that cannot be read as it stands may be one that lies on its back
        shape = Shape(parents, points, skins, axis)
        for k, plane in enumerate(shape.planes):
            if k:
                shape = Shape(parents, points, skins, axis, plane)
            chance = judge(shape)
            if chance is None:
                continue
            reader = _Reader(shape, chance)
            reader.run()
            mark, mirrored = rate(reader)
            fit = mark * (0.6 + 0.4 * mirrored)
            if best is None or fit > best[3]:
                best = (mark, reader, shape, fit)
            if fit > 0.8:
                break
    if best is None or best[0] < least:
        return None
    found, nodes = best[1].found, best[2].nodes
    # axis, up and ahead are a right-handed set when the axis points to the left and the character looks along `ahead`
    sides = {"a": "l", "b": "r"} if best[1].ahead >= 0.0 else {"a": "r", "b": "l"}
    out = {}
    for n, (part, side, finger, sure) in found.items():
        joints = sorted(nodes[n].joints, key=lambda j: (not skins[j], j))
        for j in joints:
            out[j] = (part, sides.get(side, ""), finger, sure if j == joints[0] else 0.6)
    # Copies of the skeleton at the same place (FK and IK chains) are the same body part
    near = 0.002 * best[2].size
    spots = [(points[nodes[n].joints[0]], v) for n, v in found.items() if v[0] not in ("finger", "root")]
    for j, p in enumerate(points):
        if j not in out:
            for q, v in spots:
                if abs(p[1] - q[1]) < near and _gap(p, q) < near:
                    out[j] = (v[0], sides.get(v[1], ""), "", 0.6)
                    break
    return out
