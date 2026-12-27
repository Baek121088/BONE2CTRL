"""Owned Maya file-node metadata and conservative connection repair."""
import json
from maya import cmds
from .textures import Resolver, cache_texture, digest

def metadata(node, attr, value):
    if not cmds.attributeQuery(attr, node=node, exists=True):
        cmds.addAttr(node, longName=attr, dataType='string')
    cmds.setAttr(node + '.' + attr, value, type='string')

def prepare_file(node, original, model_path, resolver=None, roots=(), cache_dir=None, ascii_cache=True):
    resolver = resolver or Resolver(model_path, roots)
    override = ''
    if cmds.attributeQuery('mmdModernOverride', node=node, exists=True):
        override = json.loads(cmds.getAttr(node + '.mmdModernOverride'))
    result = resolver.resolve(override or original)
    metadata(node, 'mmdModernOriginal', json.dumps(original, ensure_ascii=True))
    metadata(node, 'mmdModernModel', json.dumps(str(model_path), ensure_ascii=True))
    path = result.path if result.status in ('exact', 'recovered') else ''
    if path:
        remember(node, path)
    if path and ascii_cache and not path.isascii():
        try:
            path = cache_texture(path, cache_dir, model=model_path)
        except (OSError, ValueError) as exc:
            result.reason += '; ASCII cache failed: ' + str(exc)
            result.status = 'cache_failed'
    current = cmds.getAttr(node + '.fileTextureName') or ''
    from pathlib import Path
    if path or not Path(current).is_file():
        cmds.setAttr(node + '.fileTextureName', path.replace('\\', '/'), type='string')
    metadata(node, 'mmdModernStatus', result.status)
    metadata(node, 'mmdModernReason', result.reason)
    return result

def remember(node, path):
    """Checksum and size, so that the picture is found again even under another name."""
    import os
    try:
        metadata(node, 'b2cTextureSum', json.dumps([digest(path), os.path.getsize(path)]))
    except OSError:
        pass

def register_binding(file_node, shader, attribute):
    # Message ownership survives renaming and scene save/reopen.
    if not cmds.attributeQuery('mmdModernTextures', node=shader, exists=True):
        cmds.addAttr(shader, longName='mmdModernTextures', attributeType='message')
    cmds.connectAttr(file_node + '.message', shader + '.mmdModernTextures', force=True)
    metadata(shader, 'mmdModernColorSlot', attribute)

def owned_nodes():
    return [n for n in cmds.ls(type='file') or []
            if cmds.attributeQuery('mmdModernOriginal', node=n, exists=True)]

# Copies made by older versions. Windows empties the temp folder, and the textures of saved scenes were gone.
TEMP_FOLDERS = ('bone2ctrl_textures', 'mmdpaimaya_textures')

def _same_copy(gone):
    """The same picture in the other temp folder, or ''. The names of these copies are the checksums of the files."""
    for folder in TEMP_FOLDERS:
        other = gone.parent.parent / folder / gone.name
        if other.is_file() and digest(other) == gone.stem.lower():
            return str(other)
    return ''

def leave_temp():
    """Give scenes that use pictures in the temp folder copies in a folder that stays. The old files are not touched."""
    from pathlib import Path
    moved, lost = [], []
    for node in owned_nodes():
        plug = node + '.fileTextureName'
        current = cmds.getAttr(plug) or ''
        if Path(current).parent.name.lower() not in TEMP_FOLDERS:
            continue
        if cmds.referenceQuery(node, isNodeReferenced=True) or cmds.getAttr(plug, lock=True) \
                or cmds.lockNode(node, query=True, lock=True)[0]:
            continue
        try:
            original = json.loads(cmds.getAttr(node + '.mmdModernOriginal'))
            model = json.loads(cmds.getAttr(node + '.mmdModernModel'))
            source = current
            if not Path(current).is_file():
                source = _same_copy(Path(current))
            if not source:
                found = Resolver(model).resolve(original)
                if found.status not in ('exact', 'recovered'):
                    lost.append(node)
                    continue
                source = found.path
            path = cache_texture(source, name=original, model=model)
            if Path(path).parent.parent.name.lower() in TEMP_FOLDERS:
                continue  # no other folder can be written
            space = cmds.getAttr(node + '.colorSpace')
            cmds.setAttr(plug, path.replace('\\', '/'), type='string')
            if cmds.getAttr(node + '.colorSpace') != space:
                cmds.setAttr(node + '.colorSpace', space, type='string')
            remember(node, path)
            moved.append(node)
        except (OSError, ValueError, TypeError, RuntimeError) as exc:
            cmds.warning('BONE2CTRL: {} ({})'.format(node, exc))
    if moved:
        cmds.warning('BONE2CTRL: {} textures were in the temp folder of Windows and now have copies in a folder that '
                     'stays. Save the scene to keep this.'.format(len(moved)))
    if lost:
        cmds.warning('BONE2CTRL: texture files are gone from the temp folder: ' + ', '.join(lost))
    return moved

def audit(repair=False, roots=(), cache_dir=None, ascii_cache=True, nodes=None):
    """Repair only owned nodes and empty shader slots; report foreign conflicts."""
    rows = []
    resolvers = {}
    for node in owned_nodes() if nodes is None else nodes:
        original = json.loads(cmds.getAttr(node + '.mmdModernOriginal'))
        model = json.loads(cmds.getAttr(node + '.mmdModernModel'))
        override = ''
        if cmds.attributeQuery('mmdModernOverride',node=node,exists=True):
            override = json.loads(cmds.getAttr(node+'.mmdModernOverride'))
        resolver = resolvers.setdefault(model, Resolver(model, roots))
        result = resolver.resolve(override or original)
        if repair:
            result = prepare_file(node, original, model, resolver=resolver, roots=roots, cache_dir=cache_dir, ascii_cache=ascii_cache)
        issues = []
        current = cmds.getAttr(node + '.fileTextureName') or ''
        from pathlib import Path
        if not current or not Path(current).is_file():
            issues.append('file_path_missing')
        elif result.path and result.status in ('exact','recovered'):
            try:
                if Path(current).resolve()!=Path(result.path).resolve() and digest(current)!=digest(result.path):
                    issues.append('file_content_mismatch')
            except OSError:
                issues.append('file_unreadable')
        if current and ascii_cache and not current.isascii():
            issues.append('non_ascii_backend_path')
        def check_connection(source, destination, label):
            if not cmds.isConnected(source,destination):
                incoming=cmds.listConnections(destination,source=True,destination=False,plugs=True) or []
                if repair and not incoming:
                    cmds.connectAttr(source,destination)
                else:
                    issues.append(label+'_conflict' if incoming else label+'_disconnected')
        if cmds.attributeQuery('mmdModernPlacement',node=node,exists=True):
            placement=cmds.listConnections(node+'.mmdModernPlacement',source=True,destination=False) or []
            if placement:
                from .maya_bridge import UV_CONNECTIONS
                for output,input_attr in UV_CONNECTIONS:
                    check_connection(placement[0]+'.'+output,node+'.'+input_attr,'uv_connection')
            else:
                issues.append('placement_node_missing')
        for shader in cmds.listConnections(node + '.message', source=False, destination=True) or []:
            if not cmds.attributeQuery('mmdModernColorSlot', node=shader, exists=True):
                continue
            slot = shader + '.' + cmds.getAttr(shader + '.mmdModernColorSlot')
            expected = node + '.outColor'
            if not cmds.isConnected(expected, slot):
                incoming = cmds.listConnections(slot, source=True, destination=False, plugs=True) or []
                if repair and not incoming:
                    cmds.connectAttr(expected, slot)
                else:
                    issues.append('shader_connection_conflict' if incoming else 'shader_disconnected')
            use_alpha = True
            if cmds.attributeQuery('mmdModernUseAlpha', node=shader, exists=True):
                use_alpha = cmds.getAttr(shader + '.mmdModernUseAlpha') == '1'
            if use_alpha and cmds.getAttr(node+'.fileHasAlpha'):
                kind=cmds.nodeType(shader)
                if kind in ('blinn','phong','lambert'):
                    check_connection(node+'.outTransparency',shader+'.transparency','alpha_connection')
                elif kind=='standardSurface':
                    for channel in 'RGB':
                        check_connection(node+'.outAlpha',shader+'.opacity'+channel,'alpha_connection')
        # fileHasAlpha / dimensions force Maya to try reading the image.
        try:
            width = cmds.getAttr(node + '.outSizeX')
            height = cmds.getAttr(node + '.outSizeY')
            if current and (not width or not height):
                issues.append('image_decode_failed')
        except RuntimeError:
            issues.append('image_decode_failed')
        rows.append(dict(node=node, original=original, status=result.status, path=current,
                         reason=result.reason, issues=issues))
    if repair:
        from .. import char_light
        char_light.refresh()
    return rows
