"""glTF scene graph -> IR (nodes, skins, meshes, animations, cameras, lights)."""

import re

from .errors import InvalidFileError
from .ir import Animation, AnimationChannel, Node, Scene, Skin
from .materials import build_images, build_materials
from .mathutil import IDENTITY, compose_trs, decompose
from .mesh import build_mesh


def maya_safe_names(names):
    """Unique names legal for Maya DAG nodes ([A-Za-z_][A-Za-z0-9_]*)."""
    used = set()
    out = []
    for i, name in enumerate(names):
        s = re.sub(r"[^0-9A-Za-z_]+", "_", name or "")
        if not s.strip("_"):
            s = "node_%d" % i
        if s[0].isdigit():
            s = "_" + s
        base, k = s, 1
        while s in used:
            s = "%s_%d" % (base, k)
            k += 1
        used.add(s)
        out.append(s)
    return out


def build_nodes(gltf, space):
    src = gltf.get("nodes", [])
    names = [n.get("name") or "node_%d" % i for i, n in enumerate(src)]
    safe = maya_safe_names(names)
    nodes = []
    for i, n in enumerate(src):
        has_matrix = "matrix" in n
        if has_matrix:
            m = space.matrix([float(v) for v in n["matrix"]])
            t, q, s = decompose(m)
        else:
            t = space.point(n.get("translation", [0.0, 0.0, 0.0]))
            q = space.quat(n.get("rotation", [0.0, 0.0, 0.0, 1.0]))
            s = list(n.get("scale", [1.0, 1.0, 1.0]))
            m = compose_trs(t, q, s)
        light = ((n.get("extensions") or {}).get("KHR_lights_punctual") or {}).get("light")
        nodes.append(Node(index=i, name=names[i], safe_name=safe[i], parent=None,
                          children=list(n.get("children", [])), translation=list(t), rotation=list(q),
                          scale=list(s), matrix=m, has_matrix=has_matrix, mesh=n.get("mesh"),
                          skin=n.get("skin"), camera=n.get("camera"), light=light,
                          weights=n.get("weights"), raw=n))
    for node in nodes:
        for c in node.children:
            if c < 0 or c >= len(nodes):
                raise InvalidFileError("node %d has invalid child %d" % (node.index, c))
            if nodes[c].parent is not None:
                raise InvalidFileError("node %d has more than one parent" % c)
            nodes[c].parent = node.index
    # cycle check
    for node in nodes:
        seen, p = set(), node.parent
        while p is not None:
            if p in seen or p == node.index:
                raise InvalidFileError("node hierarchy contains a cycle at node %d" % node.index)
            seen.add(p)
            p = nodes[p].parent
    return nodes


def build_skins(gltf, reader, space):
    skins = []
    for i, s in enumerate(gltf.get("skins", [])):
        joints = list(s.get("joints", []))
        ibms = []
        if s.get("inverseBindMatrices") is not None:
            flat = reader.read(s["inverseBindMatrices"])
            ibms = [space.matrix(flat[k * 16:(k + 1) * 16]) for k in range(len(joints))]
        else:
            ibms = [list(IDENTITY) for _ in joints]
        skins.append(Skin(i, s.get("name") or "skin_%d" % i, joints, ibms, s.get("skeleton"), raw=s))
    return skins


def build_animations(gltf, reader, space, warnings):
    anims = []
    for ai, a in enumerate(gltf.get("animations", [])):
        samplers = a.get("samplers", [])
        channels = []
        for ch in a.get("channels", []):
            target = ch.get("target", {})
            path = target.get("path")
            smp = samplers[ch["sampler"]]
            interp = smp.get("interpolation", "LINEAR")
            times = list(reader.read(smp["input"]))
            values = reader.read(smp["output"])
            node = target.get("node")
            if path == "translation":
                values = space.points_flat(values)
            elif path == "rotation":
                values = space.quats_flat(values)
            else:
                values = list(values)
            per_key = 3 if interp == "CUBICSPLINE" else 1
            comps = len(values) // max(1, len(times) * per_key)
            if path not in ("translation", "rotation", "scale", "weights"):
                warnings.append("animation %d: channel path %r kept as raw data" % (ai, path))
            channels.append(AnimationChannel(node, path, interp, times, values, comps, raw=ch))
        anims.append(Animation(ai, a.get("name") or "animation_%d" % ai, channels, raw=a))
    return anims


def build_scene(container, reader, space, options, warnings):
    gltf = container.json
    nodes = build_nodes(gltf, space)
    scenes = gltf.get("scenes", [])
    scene_index = gltf.get("scene", 0)
    roots = []
    scene_name = ""
    if scenes and 0 <= scene_index < len(scenes):
        roots = list(scenes[scene_index].get("nodes", []))
        scene_name = scenes[scene_index].get("name", "")
    for n in nodes:   # orphan roots outside the scene are kept too (lossless)
        if n.parent is None and n.index not in roots:
            roots.append(n.index)
    meshes = [build_mesh(i, m, reader, space, options, warnings) for i, m in enumerate(gltf.get("meshes", []))]
    skins = build_skins(gltf, reader, space)
    materials = build_materials(gltf, warnings)
    images = build_images(gltf, warnings)
    anims = build_animations(gltf, reader, space, warnings) if options.load_animations else []
    lights = ((gltf.get("extensions") or {}).get("KHR_lights_punctual") or {}).get("lights", [])
    return Scene(nodes=nodes, roots=roots, meshes=meshes, skins=skins, materials=materials, images=images,
                 animations=anims, cameras=list(gltf.get("cameras", [])), lights=list(lights),
                 scene_name=scene_name)


def classify_nodes(scene, extra_joint_nodes=()):
    """Mark nodes that should become Maya joints.

    Skin joints, humanoid bones and spring/collider nodes are joints; any node
    lying between two joints in the hierarchy also becomes a joint so the
    skeleton is an unbroken joint chain.
    """
    nodes = scene.nodes
    joint = set()
    for s in scene.skins:
        joint.update(s.joints)
    joint.update(i for i in extra_joint_nodes if i is not None and 0 <= i < len(nodes))
    # bridge nodes: ancestors of a joint that are themselves below a joint
    for j in list(joint):
        chain = []
        p = nodes[j].parent
        while p is not None:
            if p in joint:
                joint.update(chain)
                break
            chain.append(p)
            p = nodes[p].parent
    for n in nodes:
        n.kind = "joint" if (n.index in joint and n.mesh is None) else "transform"
    return joint
