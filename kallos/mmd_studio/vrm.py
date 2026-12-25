# -*- coding: utf-8 -*-
"""VRM import for BONE2CTRL (VRM 0.x / 1.0-beta / 1.0 / VRMA / glTF / GLB).

Bridges the bundled VRM Importer engine (kallos.vrm_engine, pure Python) and its Maya
builder (kallos.vrm_maya) into the Import Model page:
  - inspect_vrm()  : worker-thread safe, no Maya calls
  - import_vrm()   : main thread; optional rename of humanoid bones to the BONE2CTRL
                     standard names so Arms & Legs / Spine / Picker find them at once,
                     and morph panel hints for the Face page.
"""
import json
import os
import re

from ..i18n import T
from .textures import Resolution

VRM_EXTENSIONS = ('.vrm', '.vrma', '.glb', '.gltf')

# VRM 1.0 humanoid bone -> BONE2CTRL standard name (bone_renamer PRESET_STANDARD / limb_rig)
_BASE = {
    'hips': 'Hips', 'spine': 'Spine', 'neck': 'Neck', 'head': 'Head', 'jaw': 'Jaw',
}
_SIDED = {
    'Eye': 'Eye', 'Shoulder': 'Clavicle', 'UpperArm': 'UpperArm', 'LowerArm': 'LowerArm', 'Hand': 'Hand',
    'UpperLeg': 'Thigh', 'LowerLeg': 'Calf', 'Foot': 'Foot', 'Toes': 'Toe',
    'ThumbMetacarpal': 'Thumb_01', 'ThumbProximal': 'Thumb_02', 'ThumbDistal': 'Thumb_03',
    'IndexProximal': 'Index_01', 'IndexIntermediate': 'Index_02', 'IndexDistal': 'Index_03',
    'MiddleProximal': 'Middle_01', 'MiddleIntermediate': 'Middle_02', 'MiddleDistal': 'Middle_03',
    'RingProximal': 'Ring_01', 'RingIntermediate': 'Ring_02', 'RingDistal': 'Ring_03',
    'LittleProximal': 'Pinky_01', 'LittleIntermediate': 'Pinky_02', 'LittleDistal': 'Pinky_03',
}


def standard_name(bone, has_upper_chest=False):
    """Standard BONE2CTRL name for a VRM 1.0 humanoid bone ('' = keep the file name)."""
    if bone in _BASE:
        return _BASE[bone]
    if bone == 'chest':
        return 'Spine1'
    if bone == 'upperChest':
        return 'Spine2'
    for side, suffix in (('left', '_L'), ('right', '_R')):
        if bone.startswith(side):
            core = bone[len(side):]
            if core in _SIDED:
                return _SIDED[core] + suffix
    return ''


def is_vrm(path):
    return os.path.splitext(str(path))[1].lower() in VRM_EXTENSIONS


def _engine():
    from .. import vrm_engine
    return vrm_engine


# --- inspection (worker thread) ------------------------------------------------------
def inspect_vrm(path):
    """Return (info, [Resolution]) for a VRM / glTF file without touching Maya."""
    engine = _engine()
    doc = engine.load(str(path), engine.ImportOptions(scale=100.0, load_animations=True))
    scene = doc.scene
    vertices = sum(len(m.points) // 3 for m in scene.meshes)
    faces = sum(len(m.face_counts) for m in scene.meshes)
    morphs = sum(len(m.morph_targets) for m in scene.meshes)
    joints = sum(1 for n in scene.nodes if getattr(n, 'kind', '') == 'joint')
    kind = {'vrm0': 'VRM 0.x', 'vrm1': 'VRM 1.0', 'vrma': 'VRM Animation', 'gltf': 'glTF'}.get(doc.kind, doc.kind)
    spec = getattr(doc.vrm, 'spec_version', '') or ''
    meta = getattr(doc.vrm, 'meta', {}) or {}
    name = meta.get('name') or meta.get('title') or os.path.splitext(os.path.basename(str(path)))[0]
    diagnostics = []
    for im in scene.images:
        if im.uri and not str(im.uri).startswith('data:'):
            diagnostics.append(Resolution(im.uri, 'exact', path=im.uri, reason='External glTF image'))
        else:
            diagnostics.append(Resolution(im.file_name, 'embedded', path=im.file_name,
                                          reason='Packed inside the VRM file (extracted on import)'))
    info = dict(kind='vrm', name=name, format=kind + (' ' + spec if spec and spec not in kind else ''),
                vertices=vertices, faces=faces, materials=len(scene.materials), bones=joints,
                morphs=morphs, humanoid=len(doc.vrm.humanoid.bones), expressions=len(doc.vrm.expressions),
                springs=len(getattr(doc.vrm, 'springs', []) or []), animations=len(scene.animations),
                textures=len(scene.images), author=', '.join(meta.get('authors') or []) if isinstance(meta.get('authors'), list) else (meta.get('author') or ''),
                warnings=list(doc.warnings)[:12])
    return info, diagnostics


# --- Maya import (main thread) -----------------------------------------------------------
def _rename_humanoid(root):
    """Rename joints carrying vrm_humanBone to BONE2CTRL standard names. Returns count."""
    from maya import cmds

    joints = cmds.listRelatives(root, allDescendents=True, type='joint', fullPath=True) or []
    tagged = []
    for j in joints:
        if cmds.attributeQuery('vrm_humanBone', node=j, exists=True):
            try:
                raw = cmds.getAttr(j + '.vrm_humanBone') or ''
            except RuntimeError:
                continue
            try:
                bone = json.loads(raw)  # vrm_* attributes hold JSON
            except ValueError:
                bone = raw
            tagged.append((j, str(bone)))
    has_upper = any(b == 'upperChest' for _, b in tagged)
    renamed = 0
    # deepest first so parent paths stay valid while renaming
    for j, bone in sorted(tagged, key=lambda t: -t[0].count('|')):
        new = standard_name(bone, has_upper)
        if not new or not cmds.objExists(j):
            continue
        short = j.split('|')[-1]
        if short == new:
            continue
        if not cmds.attributeQuery('namae', node=j, exists=True):
            cmds.addAttr(j, longName='namae', niceName='Original name', dataType='string')
        cmds.setAttr(j + '.namae', short, type='string')
        if cmds.objExists(new) and cmds.ls(new, long=True) != [j]:
            # an unrelated node already uses the name: keep it unique
            cmds.rename(j, new + '_#')
        else:
            cmds.rename(j, new)
        renamed += 1
    return renamed


_PANEL_HINTS = (
    (2, ('eye', 'blink', 'wink', 'hitomi', 'iris', 'highlight', 'lookup', 'lookdown', 'lookleft', 'lookright')),
    (1, ('brw', 'brow', 'mayu')),
    (3, ('mth', 'mouth', 'aa', 'ih', 'ou', 'ee', 'oh', 'tongue', 'teeth', 'fang', 'smile')),
)


def _panel(name):
    low = name.lower()
    if low.startswith('fcl_'):  # VRoid: Fcl_EYE_* / Fcl_BRW_* / Fcl_MTH_* / Fcl_HA_*
        parts = low.split('_')
        part = parts[1] if len(parts) > 1 else ''
        if part == 'eye':
            return 2
        if part == 'brw':
            return 1
        if part in ('mth', 'ha'):
            return 3
    for panel, tokens in _PANEL_HINTS:
        if any(t in low for t in tokens):
            return panel
    return 4


def _tag_morph_panels(root):
    """Write mmdMorphInfo on VRM blendShapes so the Face page groups eyes / brows / mouth."""
    from maya import cmds

    shapes = cmds.listRelatives(root, allDescendents=True, type='mesh', fullPath=True) or []
    seen = set()
    for shape in shapes:
        for bs in cmds.ls(cmds.listHistory(shape, pruneDagObjects=True) or [], type='blendShape') or []:
            if bs in seen:
                continue
            seen.add(bs)
            meta = {}
            for alias in cmds.aliasAttr(bs, query=True) or []:
                if alias.startswith('weight['):
                    continue
                meta[alias] = {'jp': alias, 'panel': _panel(alias)}
            if not meta:
                continue
            try:
                if not cmds.attributeQuery('mmdMorphInfo', node=bs, exists=True):
                    cmds.addAttr(bs, longName='mmdMorphInfo', dataType='string')
                cmds.setAttr(bs + '.mmdMorphInfo', json.dumps(meta, ensure_ascii=False), type='string')
            except RuntimeError:
                pass


def import_vrm(path, scale=1.0, material_style='toon', weld='shared', import_animation=True,
               drive_expressions=True, rename_bones=True, cache_dir=None, progress=None):
    """Import a VRM / glTF into Maya. `scale` multiplies the native meters -> cm (x100)."""
    from maya import cmds
    from ..vrm_maya import import_vrm as _import

    notify = progress or (lambda value, text: None)
    path = os.path.abspath(str(path))
    notify(10, T('Reading VRM…'))
    tex_dir = None
    if cache_dir:
        stem = re.sub(r'[^0-9A-Za-z_.-]+', '_', os.path.splitext(os.path.basename(path))[0]) or 'vrm'
        tex_dir = os.path.join(cache_dir, stem + '_textures')
    result = _import(path, scale=100.0 * float(scale), weld=weld, import_animation=import_animation,
                     drive_expressions=drive_expressions, build_materials=True, texture_dir=tex_dir,
                     viewport_depth_peeling=True, material_style=material_style)
    root = result.get('root')
    notify(80, T('Preparing VRM for rigging…'))
    renamed = 0
    if root and cmds.objExists(root):
        if rename_bones:
            renamed = _rename_humanoid(root)
        _tag_morph_panels(root)
        try:
            cmds.addAttr(root, longName='kallosSource', dataType='string')
        except RuntimeError:
            pass
        try:
            cmds.setAttr(root + '.kallosSource', 'vrm', type='string')
        except RuntimeError:
            pass
    result['renamed_bones'] = renamed
    notify(100, T('Import done'))
    return result
