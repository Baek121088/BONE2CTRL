"""glTF mesh -> DCC mesh conversion.

A glTF mesh is a list of primitives, each with its own vertex arrays and a
material. Maya wants one polygon mesh with per-face materials, shared
vertices and per face-vertex ("corner") normals / UVs / colors. This module
does that conversion without dropping data:

* every corner remembers its source (primitive, glTF vertex index);
* normals, tangents, UVs, colors and custom attributes stay per corner, so
  hard edges and UV seams survive any welding;
* skin weights keep every influence of every JOINTS_n / WEIGHTS_n set;
* morph targets keep position, normal and tangent deltas.

Weld modes
----------
``none``   every primitive gets its own vertices (exact glTF topology).
``shared`` vertices are shared only when primitives reference the same
           attribute accessors (UniVRM writes sub-meshes this way). No data
           changes at all. Default.
``full``   vertices with identical position, skin influences and morph
           position deltas are merged, giving connected topology for editing.
           Faces that would become degenerate or non-manifold (e.g.
           duplicated back faces) keep separate vertices.
"""

from .errors import InvalidFileError, UnsupportedFeatureError
from .ir import ColorSet, MeshData, MorphTarget, UvSet

_TRIANGLE_MODES = (4, 5, 6)


def _target_names(mesh_json, n_targets):
    names = None
    extras = mesh_json.get("extras") or {}
    if isinstance(extras, dict) and isinstance(extras.get("targetNames"), list):
        names = extras["targetNames"]
    if names is None:
        for p in mesh_json.get("primitives", []):
            pe = p.get("extras") or {}
            if isinstance(pe, dict) and isinstance(pe.get("targetNames"), list):
                names = pe["targetNames"]
                break
    names = [str(n) for n in (names or [])]
    out, seen = [], {}
    for i in range(n_targets):
        base = names[i] if i < len(names) and names[i] else "target_%d" % i
        name = base
        k = 1
        while name in seen:
            name = "%s_%d" % (base, k)
            k += 1
        seen[name] = i
        out.append(name)
    return out


def _triangles(mode, indices):
    if mode == 4:
        n = len(indices) - len(indices) % 3
        return [(indices[i], indices[i + 1], indices[i + 2]) for i in range(0, n, 3)]
    if mode == 5:  # strip
        out = []
        for i in range(len(indices) - 2):
            if i % 2 == 0:
                out.append((indices[i], indices[i + 1], indices[i + 2]))
            else:
                out.append((indices[i + 1], indices[i], indices[i + 2]))
        return out
    if mode == 6:  # fan
        return [(indices[i + 1], indices[i + 2], indices[0]) for i in range(len(indices) - 2)]
    return []


class _Group(object):
    """Decoded (and converted) vertex arrays shared by one or more primitives."""

    def __init__(self, prim, reader, space, flip_v):
        attrs = prim["attributes"]
        self.attrs = attrs
        self.count = reader.count(attrs["POSITION"])
        self.pos = space.points_flat(reader.read(attrs["POSITION"]))
        self.normal = space.directions_flat(reader.read(attrs["NORMAL"])) if "NORMAL" in attrs else None
        self.tangent = space.directions_flat(reader.read(attrs["TANGENT"]), 4) if "TANGENT" in attrs else None
        self.uvs = {}
        self.colors = {}
        self.joints = []
        self.weights = []
        self.custom = {}
        for name, acc in attrs.items():
            if name.startswith("TEXCOORD_"):
                vals = list(reader.read(acc))
                if flip_v:
                    vals[1::2] = [1.0 - v for v in vals[1::2]]
                self.uvs[int(name[9:])] = vals
            elif name.startswith("COLOR_"):
                self.colors[int(name[6:])] = (reader.read(acc), reader.num_components(acc))
            elif name.startswith("JOINTS_"):
                self.joints.append((int(name[7:]), acc))
            elif name.startswith("WEIGHTS_"):
                self.weights.append((int(name[8:]), acc))
            elif name.startswith("_"):
                self.custom[name] = (reader.read(acc), reader.num_components(acc))
        self.joints = [reader.read(a, normalize=False) for _, a in sorted(self.joints)]
        self.weights = [reader.read(a) for _, a in sorted(self.weights)]
        self.targets = []
        for t in prim.get("targets", []):
            td = {}
            if "POSITION" in t:
                td["POSITION"] = space.points_flat(reader.read(t["POSITION"]))
            if "NORMAL" in t:
                td["NORMAL"] = space.directions_flat(reader.read(t["NORMAL"]))
            if "TANGENT" in t:
                td["TANGENT"] = space.directions_flat(reader.read(t["TANGENT"]))
            self.targets.append(td)

    def skin(self, vi):
        if not self.joints:
            return ()
        acc = {}
        for js, ws in zip(self.joints, self.weights):
            for k in range(4):
                w = ws[vi * 4 + k]
                if w != 0.0:
                    j = int(js[vi * 4 + k])
                    acc[j] = acc.get(j, 0.0) + w
        return tuple(sorted(acc.items()))

    def morph_sig(self, vi):
        sig = []
        for td in self.targets:
            p = td.get("POSITION")
            sig.append(tuple(p[vi * 3:vi * 3 + 3]) if p is not None else (0.0, 0.0, 0.0))
        return tuple(sig)


def build_mesh(mesh_index, mesh_json, reader, space, options, warnings):
    weld = options.weld
    if weld not in ("none", "shared", "full"):
        raise ValueError("weld must be 'none', 'shared' or 'full'")
    prims = mesh_json.get("primitives", [])
    name = mesh_json.get("name") or "mesh_%d" % mesh_index

    groups = []          # gid -> _Group
    sig_to_gid = {}
    prim_gid = []
    unsupported = []
    for pi, p in enumerate(prims):
        ext = p.get("extensions") or {}
        if "KHR_draco_mesh_compression" in ext:
            raise UnsupportedFeatureError("mesh %d primitive %d uses Draco compression" % (mesh_index, pi))
        mode = p.get("mode", 4)
        if mode not in _TRIANGLE_MODES or "POSITION" not in p.get("attributes", {}):
            unsupported.append({"primitive": pi, "mode": mode, "raw": p})
            warnings.append("mesh '%s' primitive %d (mode %d) is not a triangle primitive; kept as raw data only"
                            % (name, pi, mode))
            prim_gid.append(None)
            continue
        sig = (tuple(sorted(p["attributes"].items())),
               tuple(tuple(sorted(t.items())) for t in p.get("targets", [])))
        if weld == "none":
            sig = (pi,) + sig
        gid = sig_to_gid.get(sig)
        if gid is None:
            gid = len(groups)
            sig_to_gid[sig] = gid
            groups.append(_Group(p, reader, space, options.flip_v))
        prim_gid.append(gid)

    n_targets = max([len(p.get("targets", [])) for p in prims] or [0])

    # ------------------------------------------------------------ vertex ids
    vertex_source = []      # welded id -> (prim, vi)
    vertex_group = []       # welded id -> (gid, vi)
    src_to_weld = {}

    def new_vertex(pi, gid, vi):
        vertex_source.append((pi, vi))
        vertex_group.append((gid, vi))
        return len(vertex_source) - 1

    clusters = {}

    def weld_id(pi, gid, vi):
        key = (gid, vi)
        wid = src_to_weld.get(key)
        if wid is not None:
            return wid
        if weld != "full":
            wid = new_vertex(pi, gid, vi)
        else:
            g = groups[gid]
            base = (tuple(g.pos[vi * 3:vi * 3 + 3]), g.skin(vi))
            lst = clusters.get(base)
            if lst is None:
                wid = new_vertex(pi, gid, vi)
                clusters[base] = [[None, wid, gid, vi]]
            else:
                msig = g.morph_sig(vi) if n_targets else ()
                wid = None
                for entry in lst:
                    if entry[0] is None:
                        entry[0] = groups[entry[2]].morph_sig(entry[3]) if n_targets else ()
                    if entry[0] == msig:
                        wid = entry[1]
                        break
                if wid is None:
                    wid = new_vertex(pi, gid, vi)
                    lst.append([msig, wid, gid, vi])
        src_to_weld[key] = wid
        return wid

    fallback = {}

    def fallback_id(pi, gid, vi):
        key = (gid, vi)
        wid = fallback.get(key)
        if wid is None:
            wid = new_vertex(pi, gid, vi)
            fallback[key] = wid
        return wid

    face_connects = []
    face_material = []
    face_primitive = []
    corner_group = []       # per corner (gid, vi)
    corner_source = []
    degenerate = []
    directed = set()
    undirected = {}
    split_faces = 0
    for pi, p in enumerate(prims):
        gid = prim_gid[pi]
        if gid is None:
            continue
        g = groups[gid]
        if "indices" in p and p["indices"] is not None:
            indices = reader.read(p["indices"], normalize=False)
        else:
            indices = list(range(g.count))
        for i in indices:
            if i >= g.count:
                raise InvalidFileError("mesh '%s' primitive %d index %d out of range" % (name, pi, i))
        mat = p.get("material", -1)
        if mat is None:
            mat = -1
        for tri in _triangles(p.get("mode", 4), indices):
            ws = [weld_id(pi, gid, vi) for vi in tri]
            src_degenerate = len(set(tri)) < 3
            if weld == "full" and not src_degenerate:
                ok = len(set(ws)) == 3
                if ok:
                    for a, b in ((ws[0], ws[1]), (ws[1], ws[2]), (ws[2], ws[0])):
                        if (a, b) in directed or undirected.get((min(a, b), max(a, b)), 0) >= 2:
                            ok = False
                            break
                if not ok:
                    ws = [fallback_id(pi, gid, vi) for vi in tri]
                    split_faces += 1
                for a, b in ((ws[0], ws[1]), (ws[1], ws[2]), (ws[2], ws[0])):
                    directed.add((a, b))
                    e = (min(a, b), max(a, b))
                    undirected[e] = undirected.get(e, 0) + 1
            if len(set(ws)) < 3:
                degenerate.append(len(face_material))
            face_connects.extend(ws)
            face_material.append(mat)
            face_primitive.append(pi)
            for vi in tri:
                corner_group.append((gid, vi))
                corner_source.append((pi, vi))
    if split_faces:
        warnings.append("mesh '%s': %d faces kept unwelded to avoid non-manifold/degenerate topology"
                        % (name, split_faces))
    if degenerate:
        warnings.append("mesh '%s': %d degenerate triangles (repeated vertex) flagged" % (name, len(degenerate)))
    # count per POSITION accessor so weld="none" (one group per primitive) is not double counted
    referenced = {(groups[gid].attrs["POSITION"], vi) for gid, vi in src_to_weld}
    total_src = sum(reader.count(a) for a in {g.attrs["POSITION"] for g in groups})
    if total_src > len(referenced):
        warnings.append("mesh '%s': %d vertices are not referenced by any triangle and were skipped"
                        % (name, total_src - len(referenced)))

    # ------------------------------------------------------------ per vertex
    points = []
    for gid, vi in vertex_group:
        points.extend(groups[gid].pos[vi * 3:vi * 3 + 3])

    skin = None
    if any(g.joints for g in groups):
        skin = [list(groups[gid].skin(vi)) for gid, vi in vertex_group]

    # ------------------------------------------------------------ per corner
    normals = None
    if any(g.normal is not None for g in groups):
        normals = []
        for gid, vi in corner_group:
            n = groups[gid].normal
            normals.append(tuple(n[vi * 3:vi * 3 + 3]) if n is not None else None)
    tangents = None
    if any(g.tangent is not None for g in groups):
        tangents = []
        for gid, vi in corner_group:
            t = groups[gid].tangent
            tangents.append(tuple(t[vi * 4:vi * 4 + 4]) if t is not None else None)

    uv_sets = []
    for set_index in sorted({k for g in groups for k in g.uvs}):
        us, vs, ids, lookup = [], [], [], {}
        for corner, (gid, vi) in enumerate(corner_group):
            uv = groups[gid].uvs.get(set_index)
            if uv is None:
                ids.append(-1)
                continue
            u, v = uv[vi * 2], uv[vi * 2 + 1]
            key = (face_connects[corner], u, v)
            uid = lookup.get(key)
            if uid is None:
                uid = len(us)
                lookup[key] = uid
                us.append(u)
                vs.append(v)
            ids.append(uid)
        uv_sets.append(UvSet(set_index, us, vs, ids))

    color_sets = []
    for set_index in sorted({k for g in groups for k in g.colors}):
        comps = 4
        rgba = []
        for gid, vi in corner_group:
            entry = groups[gid].colors.get(set_index)
            if entry is None:
                rgba.append(None)
                continue
            vals, nc = entry
            comps = nc
            c = vals[vi * nc:vi * nc + nc]
            rgba.append(tuple(c) if nc == 4 else (c[0], c[1], c[2], 1.0))
        color_sets.append(ColorSet(set_index, comps, rgba))

    custom = {}
    for attr in sorted({k for g in groups for k in g.custom}):
        vals_out = []
        for gid, vi in corner_group:
            entry = groups[gid].custom.get(attr)
            if entry is None:
                vals_out.append(None)
            else:
                vals, nc = entry
                vals_out.append(tuple(vals[vi * nc:vi * nc + nc]))
        custom[attr] = vals_out

    # ------------------------------------------------------------ morphs
    names = _target_names(mesh_json, n_targets)
    defaults = list(mesh_json.get("weights") or [])
    morphs = []
    for t in range(n_targets):
        pidx, pdel = [], []
        for wid, (gid, vi) in enumerate(vertex_group):
            g = groups[gid]
            if t < len(g.targets) and "POSITION" in g.targets[t]:
                d = g.targets[t]["POSITION"][vi * 3:vi * 3 + 3]
                if d[0] or d[1] or d[2]:
                    pidx.append(wid)
                    pdel.extend(d)
        ncs, nds, tcs, tds = [], [], [], []
        for corner, (gid, vi) in enumerate(corner_group):
            g = groups[gid]
            if t >= len(g.targets):
                continue
            td = g.targets[t]
            if "NORMAL" in td:
                d = td["NORMAL"][vi * 3:vi * 3 + 3]
                if d[0] or d[1] or d[2]:
                    ncs.append(corner)
                    nds.extend(d)
            if "TANGENT" in td:
                d = td["TANGENT"][vi * 3:vi * 3 + 3]
                if d[0] or d[1] or d[2]:
                    tcs.append(corner)
                    tds.extend(d)
        morphs.append(MorphTarget(names[t], float(defaults[t]) if t < len(defaults) else 0.0,
                                  pidx, pdel, ncs, nds, tcs, tds))

    return MeshData(
        index=mesh_index, name=name, points=points,
        face_counts=[3] * len(face_material), face_connects=face_connects,
        face_material=face_material, face_primitive=face_primitive,
        corner_source=corner_source, vertex_source=vertex_source,
        normals=normals, tangents=tangents, uv_sets=uv_sets, color_sets=color_sets,
        skin_influences=skin, morph_targets=morphs, custom_attributes=custom,
        degenerate_faces=degenerate, unsupported_primitives=unsupported,
        weld_mode=weld, raw=mesh_json)
