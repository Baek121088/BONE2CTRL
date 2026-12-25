"""VRM version detection."""


def detect(gltf):
    """Return (kind, spec_version, is_beta).

    kind is 'vrm1' (VRMC_vrm, incl. 1.0-beta), 'vrm0' (VRM extension, 0.0 - 0.x),
    'vrma' (VRMC_vrm_animation) or 'gltf' (plain glTF/GLB, still importable).
    When a file carries both VRM 0.x and 1.0 extensions, 1.0 wins.
    """
    ext = gltf.get("extensions") or {}
    if "VRMC_vrm" in ext:
        spec = str(ext["VRMC_vrm"].get("specVersion", "1.0"))
        expressions = ext["VRMC_vrm"].get("expressions")
        human = (ext["VRMC_vrm"].get("humanoid") or {}).get("humanBones")
        beta = ("beta" in spec.lower() or isinstance(expressions, list) or isinstance(human, list)
                or spec.startswith("0."))
        return "vrm1", spec, beta
    if "VRM" in ext:
        return "vrm0", str(ext["VRM"].get("specVersion", "0.0")), False
    if "VRMC_vrm_animation" in ext:
        return "vrma", str(ext["VRMC_vrm_animation"].get("specVersion", "1.0")), False
    return "gltf", None, False
