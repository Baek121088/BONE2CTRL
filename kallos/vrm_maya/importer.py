"""import_vrm(): engine document -> Maya scene."""

import os
import re
import time

import maya.api.OpenMaya as om
import maya.cmds as cmds

from .. import vrm_engine
from ..vrm_engine import ImportOptions

from .animation import build_animation
from .deformers import build_blendshape, build_skin
from .materials import MaterialBuilder
from .meshes import build_mesh
from .nodes import build_nodes
from .util import face_ranges, path_of, set_string
from .vrmdata import build_expression_controller, label_humanoid, store_root_data


def _root_name(doc, path):
    title = doc.vrm.meta.get("name") or os.path.splitext(os.path.basename(path))[0]
    s = re.sub(r"[^0-9A-Za-z_]+", "_", title).strip("_") or "avatar"
    return "VRM_" + s


def import_vrm(path, scale=100.0, weld="shared", vrm0_face_plus_z=True, flip_v=True, import_animation=True,
               animation_index=0, drive_expressions=True, build_materials=True, texture_dir=None,
               viewport_depth_peeling=True, material_style="toon"):
    """Import a .vrm / .vrma / .glb file. Returns a dict with the root node, timings and warnings."""
    t0 = time.time()
    path = os.path.abspath(path)
    doc = vrm_engine.load(path, ImportOptions(scale=scale, weld=weld, vrm0_face_plus_z=vrm0_face_plus_z,
                                              flip_v=flip_v, load_animations=import_animation))
    t_engine = time.time() - t0
    warnings = doc.warnings
    undo_state = cmds.undoInfo(q=True, state=True)
    cmds.undoInfo(stateWithoutFlush=False)    # API object creation is not undoable; keep the queue clean
    try:
        root_mobj = om.MFnDagNode().create("transform", _root_name(doc, path))
        root = path_of(root_mobj)

        mobjs = build_nodes(doc, root_mobj, joint_radius=0.5 * scale / 100.0)
        node_paths = {i: path_of(m) for i, m in mobjs.items()}

        mats = None
        if build_materials and doc.scene.materials:
            tex_dir = texture_dir or os.path.join(os.path.dirname(path),
                                                  os.path.splitext(os.path.basename(path))[0] + "_textures")
            image_paths = doc.extract_images(tex_dir) if doc.scene.images else {}
            mats = MaterialBuilder(doc, image_paths, warnings, prefix=os.path.basename(root)[4:] or "vrm",
                                   style=material_style)
            mats.build_all()
            if mats.transparent and viewport_depth_peeling:
                # Object Sorting (Maya's default) cannot order transparent faces inside one mesh,
                # which hides VRoid eyes / brows / lashes behind the face skin.
                cmds.setAttr("hardwareRenderingGlobals.transparencyAlgorithm", 3)
                cmds.setAttr("hardwareRenderingGlobals.transparencyQuality", 1.0)

        morph_plugs = {}                  # (node, morph index) -> blendShape weight plug
        morph_by_node = {}
        skin_clusters = []
        for n in doc.scene.nodes:
            if n.mesh is None:
                continue
            md = doc.scene.meshes[n.mesh]
            parent = mobjs[n.index]
            if n.skin is not None and n.children:   # skinned node with children: identity geo transform
                parent = om.MFnDagNode().create("transform", n.safe_name + "_geo", root_mobj)
                cmds.setAttr(path_of(parent) + ".inheritsTransform", 0)
            built = build_mesh(md, parent, warnings)
            set_string(built.shape, "vrm_node", n.name)

            bs, _ = build_blendshape(built, n.safe_name + "_blendShape")
            if bs:
                plugs = ["%s.weight[%d]" % (bs, t) for t in range(len(md.morph_targets))]
                morph_by_node[n.index] = plugs
                for t, p in enumerate(plugs):
                    morph_plugs[(n.index, t)] = p

            if n.skin is not None:
                sc = build_skin(built, doc.scene.skins[n.skin], node_paths, n.safe_name + "_skinCluster", warnings)
                if sc:
                    skin_clusters.append(sc)

            if mats is not None:
                for mat_index, faces in sorted(built.material_faces.items()):
                    sg = mats.shading_groups.get(mat_index, "initialShadingGroup")
                    if len(built.material_faces) == 1:
                        cmds.sets(built.shape, edit=True, forceElement=sg)
                    else:
                        cmds.sets(face_ranges(built.shape, faces), edit=True, forceElement=sg)
                mats.link_uv_sets(built)
            else:
                cmds.sets(built.shape, edit=True, forceElement="initialShadingGroup")

        label_humanoid(doc.vrm, node_paths)
        ctrl = build_expression_controller(doc.vrm, root, morph_plugs, warnings, drive=drive_expressions)

        if import_animation and doc.scene.animations:
            idx = animation_index if 0 <= animation_index < len(doc.scene.animations) else 0
            build_animation(doc, doc.scene.animations[idx], node_paths, morph_by_node, warnings)
            if len(doc.scene.animations) > 1:
                warnings.append("%d animations in file; imported #%d (%s)"
                                % (len(doc.scene.animations), idx, doc.scene.animations[idx].name))

        store_root_data(doc, root, node_paths)
        cmds.select(root, replace=True)
    finally:
        cmds.undoInfo(stateWithoutFlush=undo_state)
    result = {
        "root": root,
        "kind": doc.kind,
        "spec_version": doc.vrm.spec_version,
        "expression_controller": ctrl,
        "skin_clusters": skin_clusters,
        "engine_seconds": round(t_engine, 3),
        "total_seconds": round(time.time() - t0, 3),
        "warnings": list(warnings),
    }
    for w in warnings:
        om.MGlobal.displayWarning("VRM import: " + w)
    return result
