"""MeshData -> Maya polygon mesh (points, faces, UV sets, locked normals, color sets)."""

import maya.api.OpenMaya as om
import maya.cmds as cmds

from .util import path_of, set_int, set_string


class BuiltMesh(object):
    """Result of building one MeshData; keeps the index maps other builders need."""

    def __init__(self, shape, transform, data, kept_faces, vmap):
        self.shape = shape                # full path of the mesh shape
        self.transform = transform
        self.data = data                  # engine MeshData
        self.kept_faces = kept_faces      # Maya face id -> engine face id
        self.vmap = vmap                  # engine vertex id -> Maya vertex id (-1 = dropped)
        self.material_faces = {}          # glTF material index -> [Maya face ids]
        self.uv_set_names = {}            # TEXCOORD index -> Maya uv set name


def build_mesh(md, parent_mobj, warnings):
    nf = md.num_faces
    degenerate = set(md.degenerate_faces)
    kept = [f for f in range(nf) if f not in degenerate]
    if degenerate:
        warnings.append("mesh '%s': %d degenerate triangles not created in Maya (still in the source file)"
                        % (md.name, len(degenerate)))

    # compact vertices that are only used by dropped faces (Maya would not keep them)
    used = [False] * md.num_vertices
    for f in kept:
        for v in md.face_connects[f * 3:f * 3 + 3]:
            used[v] = True
    vmap, nv = [], 0
    for u in used:
        vmap.append(nv if u else -1)
        nv += 1 if u else 0
    pts = md.points
    points = [(pts[i * 3], pts[i * 3 + 1], pts[i * 3 + 2]) for i in range(md.num_vertices) if used[i]]
    connects = [vmap[v] for f in kept for v in md.face_connects[f * 3:f * 3 + 3]]

    fn = om.MFnMesh()
    shape_obj = fn.create(om.MPointArray(points), [3] * len(kept), connects, parent=parent_mobj)
    fn = om.MFnMesh(shape_obj)
    if fn.numVertices != nv or fn.numPolygons != len(kept):
        raise RuntimeError("Maya changed mesh '%s' topology (%d/%d vertices, %d/%d faces)"
                           % (md.name, fn.numVertices, nv, fn.numPolygons, len(kept)))
    shape = path_of(shape_obj)
    built = BuiltMesh(shape, path_of(parent_mobj), md, kept, vmap)

    # ---- UV sets (TEXCOORD_n -> map{n+1}; map1 already exists)
    for us in md.uv_sets:
        name = "map%d" % (us.index + 1)
        if name not in fn.getUVSetNames():
            fn.createUVSet(name)
        fn.setUVs(us.u, us.v, name)
        counts, ids = [], []
        for f in kept:
            c = us.corner_ids[f * 3:f * 3 + 3]
            if min(c) >= 0:
                counts.append(3)
                ids.extend(c)
            else:
                counts.append(0)
        fn.assignUVs(counts, ids, name)
        built.uv_set_names[us.index] = name

    # ---- face-vertex normals (locked, exactly as in the file)
    if md.normals is not None:
        normals, faces, verts = om.MVectorArray(), [], []
        for mf, f in enumerate(kept):
            for k in range(3):
                n = md.normals[f * 3 + k]
                if n is None:
                    continue
                normals.append(om.MVector(*n))
                faces.append(mf)
                verts.append(connects[mf * 3 + k])
        if faces:
            fn.setFaceVertexNormals(normals, faces, verts)

    # ---- vertex color sets
    for cs in md.color_sets:
        name = "colorSet%d" % (cs.index + 1)
        name = fn.createColorSet(name, False, rep=om.MFnMesh.kRGBA)
        fn.setCurrentColorSetName(name)
        colors, faces, verts = om.MColorArray(), [], []
        for mf, f in enumerate(kept):
            for k in range(3):
                c = cs.corner_rgba[f * 3 + k]
                if c is None:
                    continue
                colors.append(om.MColor(c))
                faces.append(mf)
                verts.append(connects[mf * 3 + k])
        if faces:
            fn.setFaceVertexColors(colors, faces, verts, rep=om.MFnMesh.kRGBA)
    if md.color_sets:
        cmds.setAttr(shape + ".displayColors", 0)

    for mf, f in enumerate(kept):
        built.material_faces.setdefault(md.face_material[f], []).append(mf)

    set_int(shape, "vrm_mesh_index", md.index)
    set_string(shape, "vrm_mesh_name", md.name)
    set_string(shape, "vrm_weld", md.weld_mode)
    if md.degenerate_faces or md.unsupported_primitives:
        set_string(shape, "vrm_mesh_dropped", ({"degenerate_faces": md.degenerate_faces,
                                                       "unsupported_primitives": md.unsupported_primitives}))
    return built
