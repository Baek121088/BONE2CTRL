"""blendShape (morph targets) and skinCluster (with the file's inverse bind matrices)."""

import maya.api.OpenMaya as om
import maya.api.OpenMayaAnim as oma
import maya.cmds as cmds

from .util import dag_path, node_mobject, safe_attr_names, set_string


def build_blendshape(built, name):
    """Create a blendShape with one target per morph target. Returns (node, [weight attr names])."""
    md = built.data
    if not md.morph_targets:
        return None, []
    bs = cmds.blendShape(built.shape, name=name, origin="local")[0]
    fn = om.MFnDependencyNode(node_mobject(bs))
    a_group = fn.attribute("inputTargetGroup")
    a_item = fn.attribute("inputTargetItem")
    a_pts = fn.attribute("inputPointsTarget")
    a_cmp = fn.attribute("inputComponentsTarget")
    it0 = fn.findPlug("inputTarget", False).elementByLogicalIndex(0)
    names = safe_attr_names([t.name for t in md.morph_targets])
    vmap = built.vmap
    for t, target in enumerate(md.morph_targets):
        pts = om.MPointArray()
        ids = []
        d = target.position_deltas
        for k, v in enumerate(target.position_indices):
            mv = vmap[v]
            if mv < 0:
                continue
            ids.append(mv)
            pts.append(om.MPoint(d[k * 3], d[k * 3 + 1], d[k * 3 + 2], 1.0))
        comp_fn = om.MFnSingleIndexedComponent()
        comp = comp_fn.create(om.MFn.kMeshVertComponent)
        comp_fn.addElements(ids)
        clist = om.MFnComponentListData()
        cdata = clist.create()
        clist.add(comp)
        item = it0.child(a_group).elementByLogicalIndex(t).child(a_item).elementByLogicalIndex(6000)
        item.child(a_pts).setMObject(om.MFnPointArrayData().create(pts))
        item.child(a_cmp).setMObject(cdata)
        cmds.setAttr("%s.weight[%d]" % (bs, t), target.default_weight)
        cmds.aliasAttr(names[t], "%s.weight[%d]" % (bs, t))
    set_string(bs, "vrm_target_names", ([t.name for t in md.morph_targets]))
    return bs, names


def build_skin(built, skin, joint_paths, name, warnings):
    """skinCluster whose bindPreMatrix is exactly the glTF inverse bind matrix of each joint."""
    md = built.data
    if md.skin_influences is None:
        return None
    slots = []
    for j in skin.joints:
        p = joint_paths.get(j)
        slots.append(p)
    influences = []
    for p in slots:
        if p is not None and p not in influences:
            influences.append(p)
    if not influences:
        warnings.append("skin %d has no usable joints" % skin.index)
        return None
    bad = [p for p in influences if cmds.nodeType(p) != "joint"]
    if bad:
        warnings.append("skin %d uses non-joint influences: %s" % (skin.index, ", ".join(bad)))
    sc = cmds.skinCluster(influences, built.transform, name=name, toSelectedBones=True, bindMethod=0,
                          normalizeWeights=0, weightDistribution=0, obeyMaxInfluences=False,
                          maximumInfluences=max(4, len(influences)), removeUnusedInfluence=False)[0]
    fn = oma.MFnSkinCluster(node_mobject(sc))
    physical = {p.fullPathName(): i for i, p in enumerate(fn.influenceObjects())}

    # bindPreMatrix: glTF column-major list == Maya row-major MMatrix
    for slot, p in enumerate(slots):
        if p is None:
            continue
        logical = fn.indexForInfluenceObject(dag_path(p))
        cmds.setAttr("%s.bindPreMatrix[%d]" % (sc, logical), *skin.inverse_bind_matrices[slot], type="matrix")

    slot_phys = [physical.get(p) if p is not None else None for p in slots]
    n_inf = len(physical)
    weights = om.MDoubleArray()
    nv_maya = 0
    dropped = 0
    for v, infl in enumerate(md.skin_influences):
        if built.vmap[v] < 0:
            continue
        row = [0.0] * n_inf
        for slot, w in infl:
            phys = slot_phys[slot] if 0 <= slot < len(slot_phys) else None
            if phys is None:
                dropped += 1
                continue
            row[phys] += w
        weights += row
        nv_maya += 1
    if dropped:
        warnings.append("mesh '%s': %d weights reference joints outside the skin" % (md.name, dropped))
    comp_fn = om.MFnSingleIndexedComponent()
    comp = comp_fn.create(om.MFn.kMeshVertComponent)
    comp_fn.setCompleteData(nv_maya)
    fn.setWeights(dag_path(built.shape), comp, om.MIntArray(list(range(n_inf))), weights, False)
    # keep the stored weights untouched; interactive normalization only affects later edits
    cmds.setAttr(sc + ".normalizeWeights", 1)
    set_string(sc, "vrm_skin", ({"index": skin.index, "name": skin.name, "joints": skin.joints,
                                         "skeleton": skin.skeleton}))
    return sc
