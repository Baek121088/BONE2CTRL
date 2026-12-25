"""Top-level loader: file -> VrmDocument (scene IR + unified VRM model)."""

import hashlib
import json
import os

from .accessors import AccessorReader
from .container import GltfContainer
from .ir import ImportOptions
from .materials import image_bytes, sniff_extension
from .scene import build_scene, classify_nodes
from .space import Space
from .vrm import detect, parse_vrm0, parse_vrm1, parse_vrma
from .vrm.model import VrmModel
from .vrm.names import REQUIRED_BONES

ENGINE_VERSION = "0.1.0"

KNOWN_EXTENSIONS = {
    "VRM", "VRMC_vrm", "VRMC_springBone", "VRMC_springBone_extended_collider", "VRMC_springBone_limit",
    "VRMC_node_constraint", "VRMC_materials_mtoon", "VRMC_materials_hdr_emissiveMultiplier",
    "VRMC_vrm_animation", "VRMC_node_collider",
    "KHR_texture_transform", "KHR_materials_unlit", "KHR_materials_emissive_strength", "KHR_mesh_quantization",
    "KHR_lights_punctual", "KHR_texture_basisu", "EXT_texture_webp", "KHR_materials_variants",
}


class VrmDocument(object):
    def __init__(self, path, container, reader, kind, space, options, scene, vrm, warnings):
        self.path = path
        self.container = container
        self.reader = reader
        self.kind = kind
        self.space = space
        self.options = options
        self.scene = scene
        self.vrm = vrm
        self.warnings = warnings

    @property
    def gltf(self):
        """The untouched glTF JSON of the source file."""
        return self.container.json

    @property
    def source_sha256(self):
        return hashlib.sha256(self.container.raw_file).hexdigest()

    def image_bytes(self, index):
        return image_bytes(self.container, self.scene.images[index])

    def extract_images(self, out_dir):
        """Write every image with its original bytes. Returns {image index: path}."""
        if not os.path.isdir(out_dir):
            os.makedirs(out_dir)
        out = {}
        for im in self.scene.images:
            data = self.image_bytes(im.index)
            name = im.file_name
            if name.endswith(".bin"):
                ext = sniff_extension(data)
                if ext:
                    name = name[:-4] + ext
            path = os.path.join(out_dir, name)
            with open(path, "wb") as fh:
                fh.write(data)
            out[im.index] = path
        return out

    def roundtrip_bytes(self):
        """The source re-packed by the container layer (identical bytes for GLB/VRM)."""
        return self.container.to_glb()

    def import_metadata(self):
        """JSON-serialisable record a DCC builder can store to make export lossless."""
        return {
            "engine_version": ENGINE_VERSION,
            "source_file": self.path,
            "source_sha256": self.source_sha256,
            "kind": self.kind,
            "spec_version": self.vrm.spec_version,
            "space": self.space.describe(),
            "flip_v": self.options.flip_v,
            "weld": self.options.weld,
        }

    def summary(self):
        s = self.scene
        v = self.vrm
        hb = v.humanoid.bones
        return {
            "file": self.path,
            "kind": self.kind,
            "spec_version": v.spec_version,
            "is_beta": v.is_beta,
            "exporter": v.exporter,
            "space": self.space.describe(),
            "meta": {k: v.meta.get(k) for k in ("name", "version", "authors", "avatarPermission",
                                               "commercialUsage", "licenseUrl", "licenseName") if k in v.meta},
            "counts": {
                "nodes": len(s.nodes),
                "joints": sum(1 for n in s.nodes if n.kind == "joint"),
                "meshes": len(s.meshes),
                "vertices": sum(m.num_vertices for m in s.meshes),
                "faces": sum(m.num_faces for m in s.meshes),
                "morph_targets": sum(len(m.morph_targets) for m in s.meshes),
                "skins": len(s.skins),
                "materials": len(s.materials),
                "images": len(s.images),
                "animations": len(s.animations),
                "expressions": len(v.expressions),
                "springs": len(v.springs),
                "spring_joints": sum(len(sp.joints) for sp in v.springs),
                "colliders": len(v.colliders),
                "collider_groups": len(v.collider_groups),
                "constraints": len(v.constraints),
            },
            "humanoid": {
                "bones": len(hb),
                "missing_required": [b for b in REQUIRED_BONES if b not in hb] if v.kind in ("vrm0", "vrm1") else [],
            },
            "material_shading": {m.name: m.shading for m in s.materials},
            "expressions": [e.name for e in v.expressions],
            "warnings": list(self.warnings),
        }


def load(path, options=None):
    """Load a .vrm / .glb / .gltf / .vrma file."""
    options = options or ImportOptions()
    container = GltfContainer.load(path)
    return _load_container(container, path, options)


def load_bytes(data, options=None, base_dir=None):
    options = options or ImportOptions()
    container = GltfContainer.from_bytes(data, base_dir=base_dir)
    return _load_container(container, None, options)


def _spec_major(spec):
    """'1.0' -> 1, '2.0-draft' -> 2, '1.0-beta' -> 1; None when it is not a version."""
    try:
        return int(str(spec).split(".")[0].split("-")[0])
    except (TypeError, ValueError):
        return None


def _load_container(container, path, options):
    gltf = container.json
    warnings = []
    kind, spec, beta = detect(gltf)
    ext_keys = set((gltf.get("extensions") or {}).keys())
    if "VRM" in ext_keys and "VRMC_vrm" in ext_keys:
        warnings.append("file carries both VRM 0.x and VRM 1.0 data; VRM 1.0 used, 0.x data kept raw")
    major = _spec_major(spec)
    if kind in ("vrm1", "vrma") and major is not None and major >= 2:
        warnings.append("VRM spec %s is newer than this importer (1.0); read with the 1.0 rules, "
                        "unknown fields kept raw" % spec)
    for name in gltf.get("extensionsRequired", []):
        if name not in KNOWN_EXTENSIONS:
            warnings.append("required extension %s is not interpreted; its data is kept raw" % name)
    space = Space(options.scale, flip_y180=(kind == "vrm0" and options.vrm0_face_plus_z))
    reader = AccessorReader(container)
    scene = build_scene(container, reader, space, options, warnings)
    if kind == "vrm0":
        vrm = parse_vrm0(gltf, scene, space, warnings)
    elif kind == "vrm1":
        vrm = parse_vrm1(gltf, scene, space, warnings, is_beta=beta)
    elif kind == "vrma":
        vrm = parse_vrma(gltf, scene, space, warnings)
    else:
        vrm = VrmModel(kind="gltf", exporter=(gltf.get("asset") or {}).get("generator"))
    classify_nodes(scene, vrm.joint_nodes())
    return VrmDocument(path, container, reader, kind, space, options, scene, vrm, warnings)


def dump_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, default=lambda o: getattr(o, "__dict__", str(o)))
