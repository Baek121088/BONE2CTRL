"""Where a morph belongs and what it does, measured from the vertices it moves.

Every rig names its morphs differently, but a brow morph always moves the brows. The steps:

1. Morphs that move the same vertices are put in groups. A face falls apart into brows, eyes, mouth, body ...
2. The groups get their part from the names in them, or from the shape alone: the mouth crosses the centre
   line, the eyes sit beside it and above, the brows above the eyes. So S_01 needs no readable name.
3. The groups teach which vertices of THIS character are brow, eye and mouth, and every morph
   is measured against those vertices: part, side, whole face, or not on the face at all.
4. The movement itself is described (corner up, half closed, inner end down), so S_01 gets a meaning too.

Order of trust: a hand edit, then clear movement, then the PMX panel, then the name.

No Maya here: face_scene feeds this module, and the tests feed it straight from model files.
Coordinates: x = the character's left, y = up, z = front. Units do not matter.
"""
import re
from collections import Counter, defaultdict
from heapq import heapify, heappop, heappush
from math import floor, sqrt

from . import face_names

PARTS = ("Brow", "Eye", "Mouth")
PANELS = {1: "Brow", 2: "Eye", 3: "Mouth", "eyebrow": "Brow", "brow": "Brow", "eye": "Eye", "mouth": "Mouth"}
# parts only a name can tell from their neighbour, and the measured part they live in
WITHIN = {"Cheek": ("Mouth", "Eye"), "Teeth": ("Mouth",)}


class Reading(object):
    """What is known about one morph."""

    __slots__ = ("name", "part", "side", "words", "label", "effect", "whole", "body", "still", "sure", "why",
                 "motion", "named", "size", "share", "centre", "opposite", "same")

    def __init__(self, name, named):
        self.name, self.named = name, named
        self.part, self.side, self.label, self.why = "", "C", "", ""
        self.words, self.motion, self.share = [], [], {}
        self.effect = self.whole = self.body = self.still = False
        self.sure = self.size = 0.0
        self.centre = (0.0, 0.0, 0.0)
        self.opposite = self.same = None

    @property
    def place(self):
        """Region of the board."""
        if self.still or self.body:
            return ""
        return "Whole" if self.whole else self.part


def _median(values):
    values = sorted(values)
    return values[len(values) // 2] if values else 0.0


class _Moves(object):
    """Movement of one morph, small noise removed."""

    __slots__ = ("d", "amp", "total", "peak", "centre", "left", "right", "wide")

    def __init__(self, points, deltas, tiny):
        amp = {v: sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]) for v, d in deltas.items() if v in points}
        self.peak = max(amp.values()) if amp else 0.0
        floor = max(tiny, self.peak * 0.03)
        self.amp = {v: a for v, a in amp.items() if a > floor}
        self.d = {v: deltas[v] for v in self.amp}
        self.total = sum(self.amp.values())
        energy = sum(a * a for a in self.amp.values()) or 1.0
        self.centre = tuple(sum(a * a * points[v][k] for v, a in self.amp.items()) / energy for k in (0, 1, 2))
        self.wide = sum(a * a * abs(points[v][0]) for v, a in self.amp.items()) / energy
        self.left = self.right = 0.0

    def sides(self, points, middle):
        """Share of the movement on the character's left and right."""
        total = self.total or 1.0
        self.left = sum(a for v, a in self.amp.items() if points[v][0] > middle) / total
        self.right = sum(a for v, a in self.amp.items() if points[v][0] < -middle) / total


def _alike(a, b):
    """1 = the same movement, -1 = exactly the other way, 0 = nothing to do with each other."""
    if len(a.d) > len(b.d):
        a, b = b, a
    dot = 0.0
    for v, p in a.d.items():
        q = b.d.get(v)
        if q:
            dot += p[0] * q[0] + p[1] * q[1] + p[2] * q[2]
    size = sqrt(sum(x * x for x in a.amp.values())) * sqrt(sum(x * x for x in b.amp.values()))
    return dot / size if size else 0.0


def _onto(move, ref, points=None, sign=0):
    """How much of the movement `ref` is contained in `move` (1 = all of it), on one side if `sign` is set."""
    dot = norm = 0.0
    for v, q in ref.d.items():
        if sign and points[v][0] * sign <= 0:
            continue
        norm += q[0] * q[0] + q[1] * q[1] + q[2] * q[2]
        p = move.d.get(v)
        if p:
            dot += p[0] * q[0] + p[1] * q[1] + p[2] * q[2]
    return dot / norm if norm else 0.0


# ---------------------------------------------------------------------------
# learning the parts of one face
# ---------------------------------------------------------------------------
class _Group(object):
    """Morphs that move the same vertices. `parts` keeps the two groups it was joined from."""

    __slots__ = ("names", "cells", "parts", "height", "wide", "peak", "low")

    def __init__(self, names, cells, parts=None):
        self.names, self.cells, self.parts = names, cells, parts
        self.height = self.wide = self.peak = self.low = 0.0

    def measure(self, moves, points):
        self.height = _median([moves[n].centre[1] for n in self.names])
        self.wide = _median([moves[n].wide for n in self.names])
        self.peak = _median([moves[n].peak for n in self.names])
        weight = defaultdict(float)
        for n in self.names:
            for v, a in moves[n].amp.items():
                weight[v] += a / moves[n].total
        left = sum(weight.values()) * 0.08
        for y, w in sorted((points[v][1], w) for v, w in weight.items()):
            left -= w
            if left <= 0:
                self.low = y  # nearly all of the movement is above this height
                break
        return self


def _groups(names, moves, points, detail=1.0, stop=0.12):
    """Join morphs step by step while they share vertices. Left and right are folded together."""
    names = [n for n in names if moves[n].amp]
    if not names:
        return []
    tall = _median([max(points[v][1] for v in moves[n].amp) - min(points[v][1] for v in moves[n].amp) for n in names])
    size = tall * 0.12 * detail or 1.0
    alive, heap, serial = {}, [], 0
    for n in names:
        m, cells = moves[n], defaultdict(float)
        for v, a in m.amp.items():
            x, y, _z = points[v]
            cells[(floor(abs(x) / size), floor(y / size))] += a / m.peak
        norm = sqrt(sum(a * a for a in cells.values()))
        alive[serial] = _Group([n], {k: a / norm for k, a in cells.items()})
        serial += 1

    def near(a, b):
        a, b = a.cells, b.cells
        if len(a) > len(b):
            a, b = b, a
        return sum(x * b[k] for k, x in a.items() if k in b)

    for i in range(serial):
        for j in range(i + 1, serial):
            c = near(alive[i], alive[j])
            if c > stop:
                heap.append((-c, i, j))
    heapify(heap)
    while heap:
        _c, i, j = heappop(heap)
        if i not in alive or j not in alive:
            continue
        a, b = alive.pop(i), alive.pop(j)
        na, nb = float(len(a.names)), float(len(b.names))
        cells = {k: x * na / (na + nb) for k, x in a.cells.items()}
        for k, x in b.cells.items():
            cells[k] = cells.get(k, 0.0) + x * nb / (na + nb)
        new = _Group(a.names + b.names, cells, (a, b))
        for k, g in alive.items():
            c = near(new, g)
            if c > stop:
                heappush(heap, (-c, serial, k))
        alive[serial] = new
        serial += 1
    return [g.measure(moves, points) for g in alive.values()]


def _votes(names, readings):
    """{part: [names that say so]}"""
    out = {p: [] for p in PARTS}
    for n in names:
        r = readings[n].named
        part = r.region or r.habit
        if part in out and not r.effect:
            out[part].append(n)
    return out


def _face_of(groups):
    """(brow or None, eye, mouth): the groups that lie like a face and explain the most morphs.

    Half the eye distance is the ruler. The mouth is narrower than the eyes are apart and lies about one to
    two rulers below them, the brows lie closely above the eyes and are about as far apart."""
    best = None
    big = [g for g in groups if len(g.names) > 1]
    for mouth in big:
        for eye in big:
            unit = eye.height - mouth.height
            if eye is mouth or eye.wide <= 0 or not 0.5 < unit / eye.wide < 2.8 or mouth.wide > eye.wide * 0.65:
                continue
            for brow in [None] + big:
                score = len(mouth.names) + len(eye.names)
                if brow is not None:
                    if brow is mouth or brow is eye or not 0.05 < (brow.height - eye.height) / unit < 1.2 or \
                            not 0.45 < brow.wide / eye.wide < 1.6 or brow.low < eye.height or brow.peak > unit * 0.8:
                        continue  # eyelids reach below the pupils, brows do not. Signs over the head jump far
                    score += len(brow.names)
                if best is None or score > best[0]:
                    best = (score, brow, eye, mouth)
    return best[1:] if best else None


def _examples(moves, points, readings):
    """{part: [names]} for the morphs that are clearly brow, eye and mouth."""
    groups = _groups(list(moves), moves, points)
    votes = [(g, _votes(g.names, readings)) for g in groups]
    found = {}
    for part in PARTS:
        rows = [(len(v[part]), g, v) for g, v in votes if len(v[part]) > 2]
        if rows:
            count, g, v = max(rows, key=lambda x: x[0])
            # brows that touch the eyelids share a group with the eyes: then only the named ones teach
            mixed = any(len(v[p]) > 2 for p in PARTS if p != part)
            found[part] = list(v[part]) if mixed else list(g.names)
    height = {p: _median([moves[n].centre[1] for n in ns]) for p, ns in found.items()}
    order = [height[p] for p in ("Mouth", "Eye", "Brow") if p in height]
    if order != sorted(order):
        found = {}  # the names contradict the face: do not use them
    if len(found) == 3:
        return found
    used = {n for ns in found.values() for n in ns}
    if "Eye" in found and "Mouth" in found:
        eye, mouth = (_Group(found[p], {}).measure(moves, points) for p in ("Eye", "Mouth"))
        rest = [g for g in groups if not used & set(g.names)]
        face = _face_of(rest + [eye, mouth])
        if face and face[1] is eye and face[2] is mouth and face[0] is not None:
            found["Brow"] = list(face[0].names)
        else:
            split = _split_brow(eye, mouth, moves, points)
            if split:
                found["Brow"], found["Eye"] = split
        return found
    face = _face_of(groups)
    if not face:
        return {}
    brow, eye, mouth = face
    found = {"Eye": list(eye.names), "Mouth": list(mouth.names)}
    split = None if brow is not None else _split_brow(eye, mouth, moves, points)
    if brow is not None:
        found["Brow"] = list(brow.names)
    elif split:
        found["Brow"], found["Eye"] = split
    return found


def _split_brow(eye, mouth, moves, points):
    """Look at the eye group with a finer grid: brows that lie on the eyelids come apart there."""
    for detail in (0.6, 0.35, 0.2):
        fine = [g for g in _groups(eye.names, moves, points, detail) if len(g.names) > 2]
        face = _face_of(fine + [mouth])
        if face and face[2] is mouth and face[0] is not None and len(face[1].names) > 2:
            return list(face[0].names), [n for n in eye.names if n not in set(face[0].names)]
    return None


class _Map(object):
    """Which vertices are brow, eye and mouth."""

    def __init__(self, points, moves, examples):
        self.points = points
        weight = defaultdict(lambda: dict.fromkeys(PARTS, 0.0))
        for part, names in examples.items():
            for n in names:
                m = moves[n]
                for v, a in m.amp.items():
                    weight[v][part] += a / m.peak / len(names)
        self.prob, own = {}, defaultdict(list)
        for v, w in weight.items():
            total = sum(w.values())
            self.prob[v] = {p: x / total for p, x in w.items()}
            top = max(w, key=w.get)
            if w[top] > total * 0.8:
                own[top].append(v)
        self.zone = {}
        for part, vs in own.items():
            zone = []
            for k in (0, 1, 2):
                xs = [abs(points[v][k]) if k == 0 else points[v][k] for v in vs]
                mean = sum(xs) / len(xs)
                zone.append((mean, sqrt(sum((x - mean) ** 2 for x in xs) / len(xs))))
            self.zone[part] = zone
        ys = {p: z[1][0] for p, z in self.zone.items()}
        self.unit = abs(ys.get("Eye", 1.0) - ys.get("Mouth", 0.0)) or 1.0
        self.typical = {p: _median([self._raw(moves[n]).get(p, 0.0) for n in ns]) or 1e-9
                        for p, ns in examples.items() if ns}

    def near(self, v):
        """Part for a vertex no example moves, or None when it is not on the face."""
        x, y, z = self.points[v]
        x = abs(x)
        best = None
        for part, ((mx, sx), (my, sy), (mz, sz)) in self.zone.items():
            floor = self.unit * 0.12
            d = ((x - mx) / max(sx, floor)) ** 2 + ((y - my) / max(sy, floor)) ** 2 + ((z - mz) / max(sz, floor * 2)) ** 2
            if best is None or d < best[0]:
                best = (d, part)
        return best[1] if best and best[0] < 30 else None

    def _raw(self, m):
        out = defaultdict(float)
        for v, a in m.amp.items():
            p = self.prob.get(v)
            if p:
                for part, x in p.items():
                    out[part] += a * x
            else:
                out[self.near(v) or "Body"] += a
        return out

    def measure(self, m):
        """(share of the movement per part, strength per part against a normal morph of that part)."""
        raw = self._raw(m)
        return ({p: x / m.total for p, x in raw.items()},
                {p: raw.get(p, 0.0) / t for p, t in self.typical.items()})


# ---------------------------------------------------------------------------
# describing a movement
# ---------------------------------------------------------------------------
def _mean(rows):
    n = sum(w for w, _ in rows)
    return sum(w * x for w, x in rows) / n if n else 0.0


def _brow_words(m, points, unit):
    """Up, Down, Angry (inner end down), Sad (inner end up), In, Forward ..."""
    xs = sorted(abs(points[v][0]) for v in m.amp)
    if not xs:
        return []
    low, high = xs[len(xs) // 20], xs[-1 - len(xs) // 20]
    span = (high - low) or 1.0
    inner, outer, side, front = [], [], [], []
    for v, d in m.d.items():
        x = points[v][0]
        t = (abs(x) - low) / span
        if t < 0.35:
            inner.append((1.0, d[1]))
        elif t > 0.65:
            outer.append((1.0, d[1]))
        side.append((1.0, d[0] if x > 0 else -d[0]))
        front.append((1.0, d[2]))
    a, b, s, f = _mean(inner), _mean(outer), _mean(side), _mean(front)
    top = max(abs(a), abs(b), abs(s), abs(f) * 0.6)
    if top < unit * 0.002:
        return ["Shape"]
    if max(abs(a), abs(b)) < top * 0.6:
        return ["Out" if s > 0 else "In"] if abs(s) >= abs(f) * 0.6 else ["Forward" if f > 0 else "Back"]
    if a < 0 < b or (a < 0 and b < 0 and a < b * 2.2) or (a > 0 and b > 0 and b > a * 2.2):
        return ["Angry"] if a < 0 else ["Outer", "Up"]
    if b < 0 < a or (a > 0 and b > 0 and a > b * 2.2) or (a < 0 and b < 0 and b < a * 2.2):
        return ["Sad"] if a > 0 else ["Outer", "Down"]
    return ["Up"] if a > 0 else ["Down"]


def _eye_words(m, points, blink):
    signs = (1,) if m.left > 0.85 else (-1,) if m.right > 0.85 else (1, -1)
    close = None
    for sign in signs:
        ref = blink.get(sign)
        if ref:
            c = _onto(m, ref, points, sign)
            close = c if close is None or abs(c) > abs(close) else close
    if close is not None:
        if close > 0.45:
            return ["Close"]
        if close > 0.12:
            return ["Half"]
        if close < -0.05:
            return ["Wide"]
    level = m.total or 1.0
    vec = [sum(d[k] for d in m.d.values()) for k in (0, 1, 2)]
    # smaller or bigger: vertices run to or from the middle of their own eye
    grow = 0.0
    for sign in (1, -1):
        vs = [v for v in m.amp if points[v][0] * sign > 0]
        if not vs:
            continue
        mid = [sum(points[v][k] for v in vs) / len(vs) for k in (0, 1)]
        for v in vs:
            r = [points[v][k] - mid[k] for k in (0, 1)]
            size = sqrt(r[0] * r[0] + r[1] * r[1]) or 1.0
            grow += (m.d[v][0] * r[0] + m.d[v][1] * r[1]) / size
    top = max((abs(vec[0]), "x"), (abs(vec[1]), "y"), (abs(vec[2]), "z"), (abs(grow), "size"))
    if top[0] < level * 0.45:
        return ["Shape"]
    return [{"x": ("Left", "Right"), "y": ("Up", "Down"), "z": ("Forward", "Back"), "size": ("Big", "Small")}[top[1]][
        0 if (grow if top[1] == "size" else vec["xyz".index(top[1])]) > 0 else 1]]


def _mouth_words(m, points, unit, lips):
    """Open, Corner Up / Down, Wide / Narrow, or a plain direction."""
    if lips is None:
        return ["Shape"]
    centre_y, half = lips
    corner, wide, upper, lower, vec = [], [], [], [], [0.0, 0.0, 0.0]
    for v, d in m.d.items():
        x, y, _z = points[v]
        for k in (0, 1, 2):
            vec[k] += d[k]
        if half * 0.7 < abs(x) < half * 1.25 and abs(y - centre_y) < half * 0.45:
            corner.append((1.0, d[1]))
            wide.append((1.0, d[0] if x > 0 else -d[0]))
        elif abs(x) < half * 0.4 and abs(y - centre_y) < half:
            (upper if y > centre_y else lower).append((1.0, d[1]))
    up, out = _mean(corner), _mean(wide)
    top, bottom = _mean(upper), _mean(lower)
    gap, middle = top - bottom, (top + bottom) / 2
    total, small = m.total or 1.0, half * 0.035
    if gap < half * 0.12 and max(abs(vec[0]), abs(vec[1])) > total * 0.8 and abs(up - middle) < abs(up) * 0.5 + small:
        if abs(vec[1]) > abs(vec[0]):
            return ["Up" if vec[1] > 0 else "Down"]
        return ["Left" if vec[0] > 0 else "Right"]
    words = ["Open"] if gap > half * 0.16 else []
    curl = up - (middle if not words else top)  # against the lips, so a dropping jaw does not count
    if abs(curl) > max(small, abs(out) * 0.8):
        words += ["Corner", "Up" if curl > 0 else "Down"]
    elif abs(out) > small:
        words.append("Wide" if out > 0 else "Narrow")
    if not words and abs(vec[2]) > total * 0.6:
        words.append("Forward" if vec[2] > 0 else "Back")
    return words or ["Shape"]


# ---------------------------------------------------------------------------
# the whole face
# ---------------------------------------------------------------------------
def _learn_prefixes(readings):
    """{"b": "Brow"}: a shorthand letter whose morphs nearly all move one part."""
    seen = defaultdict(Counter)
    for r in readings.values():
        if r.named.prefix and r.part in PARTS and not r.whole:
            seen[r.named.prefix][r.part] += 1
    out = {}
    for prefix, parts in seen.items():
        part, n = parts.most_common(1)[0]
        if n >= 3 and n >= sum(parts.values()) * 0.8 and any(
                r.named.words for r in readings.values() if r.named.prefix == prefix):
            out[prefix] = part
    return out


def read_face(points, morphs, use_names=True):
    """[Reading] in the order of `morphs` = [(name, jp name, panel, {vertex: (dx, dy, dz)})]."""
    ys = [p[1] for p in points.values()] or [0.0]
    tiny = ((max(ys) - min(ys)) or 1.0) * 1e-6
    order = [m[0] for m in morphs]
    moves = {n: _Moves(points, d, tiny) for n, _jp, _panel, d in morphs}
    jps = {n: jp for n, jp, _panel, _d in morphs}
    panels = {n: PANELS.get(panel if isinstance(panel, int) else str(panel).lower()) for n, _j, panel, _d in morphs}
    readings = {n: Reading(n, face_names.read(n if use_names else "", jps[n] if use_names else "")) for n in order}

    examples = _examples(moves, points, readings)
    if examples:
        for _again in range(2):
            # learn once more from every morph that turned out to be clear
            face, clear = _Map(points, moves, examples), defaultdict(list)
            for n in order:
                if moves[n].amp:
                    share, power = face.measure(moves[n])
                    part = max(PARTS, key=lambda p: share.get(p, 0.0))
                    others = [p for p in PARTS if p != part and power.get(p, 0.0) > 0.25]
                    if share.get(part, 0.0) > (0.6 if n in examples.get(part, ()) else 0.85) and not others:
                        clear[part].append(n)
            examples = {p: clear[p] if len(clear.get(p, ())) > 1 else ns for p, ns in examples.items()}
        face = _Map(points, moves, examples)
        _place(readings, moves, face, panels)
    else:
        face, measured = None, any(m.amp for m in moves.values())
        for n, r in readings.items():
            r.still = not moves[n].amp and measured  # without any movement at all only the names count
            r.part = panels[n] or r.named.region or r.named.habit
            r.why = "name"

    if use_names:
        prefixes = _learn_prefixes(readings)
        if prefixes:
            for n, r in readings.items():
                r.named = face_names.read(n, jps[n], prefixes)
    _sides(readings, moves, points, face)
    _describe(readings, moves, points, face)
    _relatives(readings, moves, order)
    for r in readings.values():
        _finish(r)
    return [readings[n] for n in order]


def _place(readings, moves, face, panels):
    for n, r in readings.items():
        m = moves[n]
        named = r.named.region or r.named.habit
        if not m.amp:
            r.still, r.part, r.why = True, panels[n] or named, "no movement"
            continue
        r.size, r.centre = m.peak / face.unit, m.centre
        share, power = face.measure(m)
        r.share = share
        if share.get("Body", 0.0) > 0.6:
            r.body, r.sure, r.why = True, share["Body"], "moves the body"
            continue
        part = max(PARTS, key=lambda p: share.get(p, 0.0))
        r.sure = share.get(part, 0.0)
        strong = [p for p in PARTS if power.get(p, 0.0) > 0.45 and share.get(p, 0.0) > 0.015]
        if len(strong) == 3 or len(strong) == 2 and r.sure < (0.75 if r.named.region else 0.9):
            r.whole = not (r.named.region in PARTS and share.get(r.named.region, 0.0) > 0.8)
        r.part, r.why = part, "movement"
        # movement that is not clear: the artist's panel, then the name
        if r.sure < 0.6 and not r.whole:
            for hint, why in ((panels[n], "panel"), (r.named.region, "name")):
                if hint in PARTS and share.get(hint, 0.0) > 0.2:
                    r.part, r.why = hint, why
                    break


def _sides(readings, moves, points, face):
    middle = face.unit * 0.05 if face else 0.0
    for m in moves.values():
        m.sides(points, middle)
    # Some rigs count left and right from the viewer. Trust the vertices, and only learn the direction of x
    # when the names say the opposite again and again (a head that looks backwards).
    votes = Counter()
    for n, r in readings.items():
        m = moves[n]
        if r.named.side and m.amp and max(m.left, m.right) > 0.85:
            votes[(m.left > m.right) == (r.named.side == "L")] += 1
    turned = votes[False] > 3 and votes[False] > votes[True] * 3
    for n, r in readings.items():
        m = moves[n]
        if not m.amp:
            r.side = r.named.side or "C"
            continue
        left, right = (m.right, m.left) if turned else (m.left, m.right)
        r.side = "L" if left > 0.85 else "R" if right > 0.85 else "C"
        if r.side == "C" and r.named.side:
            across = abs(sum(d[0] for d in m.d.values())) / (m.total or 1.0)
            pair = max(left, right)
            if across > 0.45 or r.named.words[:1] in (["Pupil"], ["Look"]) and pair < 0.7:
                r.words = ["Left" if r.named.side == "L" else "Right"]  # it looks or shifts to that side
            elif pair > 0.6 or r.named.words or r.named.unknown:
                r.side = r.named.side
            else:
                r.words = ["Left" if r.named.side == "L" else "Right"]


def _describe(readings, moves, points, face):
    if not face:
        return
    blink = {}  # 1 = left eye, -1 = right eye: the movement that shuts it
    eyes = [n for n, r in readings.items() if r.part == "Eye" and not (r.whole or r.body or r.still)]
    for sign, side in ((1, "L"), (-1, "R")):
        pool = [n for n in eyes if readings[n].side in (side, "C")]
        named = [n for n in pool if {"Close", "Blink", "Wink"} & set(readings[n].named.words)
                 and not {"Smile", "Hide", "Pupil"} & set(readings[n].named.words)]
        first = [n for n in named if not readings[n].named.variant or readings[n].named.variant == "1"]
        best = max([(-sum(d[1] for v, d in moves[n].d.items() if points[v][0] * sign > 0), n)
                    for n in first or named or pool] or [(0.0, "")])
        if best[0] > 0:
            blink[sign] = moves[best[1]]
    lips = None
    if "Mouth" in face.zone:
        weight = defaultdict(float)
        for n, r in readings.items():
            if r.part == "Mouth" and r.place == "Mouth":
                for v, a in moves[n].amp.items():
                    weight[v] += a / moves[n].peak
        # the vertices nearly every mouth morph moves are the lips
        busy = sorted(weight, key=weight.get, reverse=True)[:max(20, len(weight) // 4)]
        if busy:
            lips = (_median([points[v][1] for v in busy]),
                    sorted(abs(points[v][0]) for v in busy)[int(len(busy) * 0.92)] or 1.0)
    for n, r in readings.items():
        m = moves[n]
        if not m.amp or r.body:
            continue
        if r.part == "Brow":
            r.motion = _brow_words(m, points, face.unit)
        elif r.part == "Eye":
            r.motion = _eye_words(m, points, blink)
        elif r.part == "Mouth":
            r.motion = _mouth_words(m, points, face.unit, lips)


def _identical(a, b):
    """The same shape at every point. Similar is not enough: a hidden morph must not be missed by anyone."""
    limit = (0.005 * a.peak) ** 2
    zero = (0.0, 0.0, 0.0)
    for v in set(a.d) | set(b.d):
        p, q = a.d.get(v, zero), b.d.get(v, zero)
        if (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2 > limit:
            return False
    return True


def _relatives(readings, moves, order):
    """Find the opposite of each morph, and morphs that are copies of one another."""
    groups = defaultdict(list)
    for n in order:
        r = readings[n]
        if r.place and moves[n].amp:
            groups[(r.place, r.side)].append(n)
    for names in groups.values():
        pairs = []
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                near = _alike(moves[a], moves[b])
                if near > 0.995 and _identical(moves[a], moves[b]):
                    if not readings[b].same:
                        readings[b].same = readings[a].same or a
                elif near < -0.55:
                    pairs.append((near, a, b))
        for _near, a, b in sorted(pairs, key=lambda p: p[0]):
            if not readings[a].opposite and not readings[b].opposite:
                readings[a].opposite, readings[b].opposite = b, a


def _finish(r):
    """Join name and movement into part, words and label."""
    named = r.named
    # 汗, 涙, ！ are things that appear; Eye_Sweat01 is an expression of the eye
    marks = named.words and set(named.words) <= {"Question", "Exclaim", "AngerMark", "Dots"}
    if (named.effect or marks) and not named.region and not r.body:
        r.effect = True
    if named.region in WITHIN and not r.whole and (r.still or r.part in WITHIN[named.region] or r.sure < 0.6):
        r.part = named.region
        r.why = r.why or "name"
    if not r.part and not r.body:
        r.part = named.region or named.habit
    if named.sound and r.part == "Mouth" and not r.whole:
        r.words = [named.sound]
    elif named.words:
        r.words = [w for w in named.words if w != r.part] + [w for w in r.words if w not in named.words]
        r.words = r.words or list(named.words)
    elif not r.words:
        r.words = list(r.motion)
    if named.words or named.sound:
        r.label = "".join({"Highlight": "Light"}.get(w, w) for w in r.words[:3]) + named.variant
        return
    # S_01, output_mouth_3: the movement gives the meaning, the number keeps it apart
    text = "Smile" if r.words[:2] == ["Corner", "Up"] else "Frown" if r.words[:2] == ["Corner", "Down"] else (
        r.words[0] if r.words else "")
    if text in ("", "Shape"):
        spelled = "".join(w.title() for w in named.unknown if re.match(r"[a-z]{3,}$", w))
        text = spelled or named.prefix.upper() or "Shape"
    r.label = text + named.variant
