"""Scene graph: glTF nodes -> Maya joints / transforms."""

import maya.api.OpenMaya as om
import maya.cmds as cmds

from .util import path_of, set_int, set_string


def _dfs_order(scene):
    order, stack = [], list(reversed(scene.roots))
    seen = set()
    while stack:
        i = stack.pop()
        if i in seen:
            continue
        seen.add(i)
        order.append(i)
        stack.extend(reversed(scene.nodes[i].children))
    return order


def build_nodes(doc, root_mobj, joint_radius):
    """Create every node. Returns {node index: MObject}.

    Skinned mesh nodes go directly under the root with an identity transform
    (glTF ignores the transform of a skinned mesh node), unless they have
    children, in which case they stay in place and the mesh is placed later
    under a separate identity transform.
    """
    scene = doc.scene
    mobjs = {}
    fn = om.MFnDagNode()
    for idx in _dfs_order(scene):
        n = scene.nodes[idx]
        skinned_leaf = n.skin is not None and n.mesh is not None and not n.children
        parent = root_mobj if (n.parent is None or skinned_leaf) else mobjs[n.parent]
        node_type = "joint" if n.kind == "joint" else "transform"
        mobj = fn.create(node_type, n.safe_name, parent)
        mobjs[idx] = mobj
        path = path_of(mobj)
        if not skinned_leaf:
            tf = om.MFnTransform(mobj)
            tf.setTranslation(om.MVector(*n.translation), om.MSpace.kTransform)
            tf.setRotation(om.MQuaternion(*n.rotation), om.MSpace.kTransform)
            tf.setScale(n.scale)
        else:
            cmds.setAttr(path + ".inheritsTransform", 0)
        if node_type == "joint":
            # glTF has no segment scale compensation
            cmds.setAttr(path + ".segmentScaleCompensate", 0)
            cmds.setAttr(path + ".radius", joint_radius)
        set_int(path, "vrm_node_index", idx)
        if n.name != n.safe_name:
            set_string(path, "vrm_name", n.name)
        extra = {k: n.raw[k] for k in ("extensions", "extras") if k in n.raw}
        if extra:
            set_string(path, "vrm_node_extra", (extra))
    return mobjs
