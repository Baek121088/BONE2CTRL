"""What the parts of a UE character need before they are built. Independent of Maya."""
import math
import re
from types import SimpleNamespace

# Cloth with an outer side and a lining on exactly the same place. UE draws each from its front only. Maya draws both
# from both sides, so they flicker through each other. Below this share of the faces the mesh is left in one piece.
LEAST = .01
SAME = .25  # share of the points two parts have in common when one is made to replace the other


def _weld(points):
    """A number for every point: the same one for points that are less than 0.01 cm apart on a person of any scale."""
    near = max(max(p[k] for p in points)-min(p[k] for p in points) for k in range(3))*6e-5 or 1.
    size, cells, out = near*16, {}, []
    first = []  # the point each number was given to
    for p in points:
        at = [p[k]/size for k in range(3)]
        cell = tuple(math.floor(v) for v in at)
        around = [cell]
        for k in range(3):  # also the next cell when the point is close to the border
            side = -1 if at[k]-cell[k] < .0625 else 1 if at[k]-cell[k] > .9375 else 0
            if side:
                around += [q[:k]+(q[k]+side,)+q[k+1:] for q in around]
        best = None
        for q in around:
            for i in cells.get(q, ()):
                o = first[i]
                far = max(abs(o[0]-p[0]), abs(o[1]-p[1]), abs(o[2]-p[2]))
                if far <= near and (best is None or far < best[0]):
                    best = (far, i)
        if best is None:
            best = (0, len(first))
            first.append(p)
            cells.setdefault(cell, []).append(best[1])
        out.append(best[1])
    return out


def _turn(a, b, d):
    """The same three corners starting with the lowest: one order for each of the two directions."""
    return (a, b, d) if a < b and a < d else (b, d, a) if b < d else (d, a, b)


def layered(points, indices):
    """The triangles that lie exactly on others that face the other way."""
    corner = _weld(points)
    seen, edges = {}, {}
    for f in range(len(indices)//3):
        a, b, d = (corner[indices[f*3+k]] for k in range(3))
        if a == b or b == d or a == d:
            continue
        seen.setdefault(_turn(a, b, d), []).append(f)
        for x, y, z in ((a, b, d), (b, d, a), (d, a, b)):
            edges.setdefault((x, y), []).append((z, f))
    out = set()
    for (a, b, d), faces in seen.items():
        if (a, d, b) in seen:
            out.update(faces)
    # The two sides can cut the same four corners along the other diagonal.
    for (x, y), rows in edges.items():
        if x < y:
            for z, f in rows:
                for w, g in edges.get((y, x), ()):
                    if (f not in out or g not in out) and z != w \
                            and _turn(z, w, x) in seen and _turn(w, z, y) in seen:
                        out.update((f, g))
    return out


def _take(l, faces, spare):
    """A copy of `l` with only these triangles. `spare`: also the points that no triangle uses."""
    used = set(l.indices[f*3+k] for f in faces for k in range(3))
    if spare:
        used.update(set(range(len(l.points)))-set(l.indices))
    old = sorted(used)
    new = {v: i for i, v in enumerate(old)}

    def rows(data):
        return [data[v] for v in old] if len(data) == len(l.points) else data

    materials, first = [], 0
    for name, ref, start, count in l.materials:
        n = sum(1 for f in range(start//3, start//3+count) if f in faces)
        materials.append((name, ref, first*3, n))
        first += n
    morphs = []
    for name, deltas in l.morphs:
        mine = [row[:6]+(new[row[6]],) for row in deltas if row[6] in new]
        if mine or not deltas:
            morphs.append((name, mine))
    return SimpleNamespace(
        name=l.name, points=rows(l.points), normals=rows(l.normals),
        indices=[new[l.indices[f*3+k]] for f in sorted(faces) for k in range(3)],
        uvs=[(name, rows(uv)) for name, uv in l.uvs], colors=[(name, rows(c)) for name, c in l.colors],
        materials=materials, weights=[(b, new[v], w) for b, v, w in l.weights if v in new], morphs=morphs)


def pieces(l):
    """[(geometry, end of its name, drawn from the front only)]: the two-layer cloth is a mesh of its own."""
    count = len(l.indices)//3
    both = layered(l.points, l.indices) if count else ()
    if not both or len(both) < LEAST*count:
        return [(l, '', False)]
    covered = sum(m[3] for m in l.materials)
    if len(both) == count:
        return [(l, '', True)]
    if covered != count:  # faces without a material: nothing to divide them by
        return [(l, '', False)]
    rest = set(range(count))-both
    return [(_take(l, rest, True), '', False), (_take(l, both, False), '_Lined', True)]


def _kind(m):
    found = re.findall(r'hair|body|face|hat(?![a-z])', m.path.stem.lower())
    return found[-1] if found else ''


def spare(models):
    """{id of a model: the model shown instead}. Some characters come with a second hair for without the hat, or a second body."""
    out, kinds = {}, {}
    for m in models:
        if m.lods and len(m.lods[0].points):
            kinds.setdefault(_kind(m), []).append(m)
    for kind in ('hair', 'body'):
        group = kinds.get(kind, [])
        if len(group) < 2:
            continue
        points = [set((round(x, 2), round(y, 2), round(z, 2)) for x, y, z in m.lods[0].points) for m in group]
        tops = [max(p[2] for p in m.lods[0].points) for m in group]
        if kind == 'hair':  # flat under the hat, full without it
            order = sorted(range(len(group)), key=lambda i: tops[i] if 'hat' in kinds else -tops[i])
        else:
            order = sorted(range(len(group)), key=lambda i: ('state' in group[i].path.stem.lower(), i))
        shown = []
        for i in order:
            twin = [k for k in shown if len(points[i] & points[k]) >= SAME*min(len(points[i]), len(points[k]))]
            if twin:
                out[id(group[i])] = group[twin[0]]
            else:
                shown.append(i)
    return out
