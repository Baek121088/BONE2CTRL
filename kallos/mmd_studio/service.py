"""Model inspection and main-thread Maya import orchestration."""
import math
from . import engine
from .textures import Resolver

def load_model(path, legacy_encoding='cp932'):
    return engine.load_model(str(path), legacy_encoding=legacy_encoding)

def inspect_model(path, roots=(), legacy_encoding='cp932'):
    model = load_model(path, legacy_encoding)
    resolver = Resolver(path, roots)
    diagnostics = [resolver.resolve(getattr(t, 'source_path', t.path)) for t in model.textures]
    info = dict(name=model.name, vertices=len(model.vertices), faces=len(model.faces),
                materials=len(model.materials), bones=len(model.bones), morphs=len(model.morphs))
    return model, info, diagnostics

def import_model(path, scale=1.0, split=False, morphs=True, joints=True, material=1,
                 roots=(), cache_dir=None, ascii_cache=True, legacy_encoding='cp932', progress=None):
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError('Scale must be a finite positive number')
    if material not in range(5):
        raise ValueError('Invalid material mode')
    model = load_model(path, legacy_encoding)
    from . import maya_bridge
    from maya import cmds
    cmds.undoInfo(openChunk=True, chunkName='MMD Studio Import')
    try:
        return maya_bridge.import_mmd_to_maya(
            str(path),
            model,
            scale=scale,
            split=split,
            morphs=morphs,
            joints=joints,
            material_mode=material,
            texture_options=dict(roots=roots, cache_dir=cache_dir, ascii_cache=ascii_cache),
            progress=progress,
        )
    finally:
        cmds.undoInfo(closeChunk=True)

def inspect_any(path, roots=(), legacy_encoding='cp932'):
    """PMX / PMD / X and VRM / glTF are parsed; every other format gets a pre-import texture scan."""
    from . import formats
    if formats.extension(path)=='.uemodel':
        from . import ue_materials
        return ue_materials.inspect(path, roots)
    if formats.is_vrm(path):
        from . import vrm
        return vrm.inspect_vrm(path)
    if formats.is_mmd(path):
        _, info, diagnostics = inspect_model(path, roots, legacy_encoding)
        info['kind'] = 'mmd'
        return info, diagnostics
    return formats.inspect_file(path, roots)

def import_any(path, *args, **kwargs):
    """Import and, unless it is switched off, give the new materials the character light."""
    from maya import cmds
    from . import formats
    from .. import char_light
    before = set(char_light.shaders())
    if formats.is_vrm(path) or formats.extension(path) == '.uemodel':
        # These imports are not undoable, so what is done to their materials must not stay behind in the undo queue.
        result = _import_any(path, *args, **kwargs)
        _look_nearby(kwargs)
        undo = cmds.undoInfo(q=True, state=True)
        cmds.undoInfo(stateWithoutFlush=False)
        try:
            char_light.after_import(before)
        finally:
            cmds.undoInfo(stateWithoutFlush=undo)
        return result
    cmds.undoInfo(openChunk=True, chunkName='MMD Studio Import')  # import and light are one Ctrl+Z
    try:
        result = _import_any(path, *args, **kwargs)
        _look_nearby(kwargs)
        char_light.after_import(before)
        return result
    finally:
        cmds.undoInfo(closeChunk=True)

def _look_nearby(options):
    """Textures the model names in another way than its files are called, or that are in the folder next to it."""
    from maya import cmds
    from . import texture_recovery
    try:
        texture_recovery.recover(roots=options.get('roots') or (), far=False, seconds=8.0)
        texture_recovery.tell()
    except Exception as exc:  # the character is there: do not lose it because of a picture
        cmds.warning('BONE2CTRL: {}'.format(exc))


def _import_any(path, scale=1.0, split=False, morphs=True, joints=True, material=1,
                roots=(), cache_dir=None, ascii_cache=True, legacy_encoding='cp932', progress=None,
                vrm_options=None):
    from . import formats
    if formats.extension(path)=='.uemodel':
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError('Invalid UEModel scale')
        from . import ue_maya
        return ue_maya.build(path,scale,roots,joints,morphs,cache_dir,ascii_cache,progress)
    if formats.is_vrm(path):
        if not math.isfinite(scale) or scale <= 0:
            raise ValueError('Scale must be a finite positive number')
        from . import vrm
        # The VRM builder creates nodes through the API (not undoable): it handles undo itself.
        return vrm.import_vrm(path, scale=scale, cache_dir=cache_dir, progress=progress, **(vrm_options or {}))
    if formats.is_mmd(path):
        return import_model(path, scale=scale, split=split, morphs=morphs, joints=joints,
                            material=material, roots=roots, cache_dir=cache_dir,
                            ascii_cache=ascii_cache, legacy_encoding=legacy_encoding, progress=progress)
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError('Scale must be a finite positive number')
    from maya import cmds
    cmds.undoInfo(openChunk=True, chunkName='MMD Studio Import')
    try:
        return formats.import_file(path, scale=scale, roots=roots, cache_dir=cache_dir,
                                   ascii_cache=ascii_cache, progress=progress)
    finally:
        cmds.undoInfo(closeChunk=True)
