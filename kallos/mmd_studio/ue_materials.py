"""Resolve UE material sidecars and conventionally named sibling textures."""
import json
import os
import re
from pathlib import Path
from .textures import SUPPORTED, Resolution
from .ue_reader import read


def paths(path):
    return [Path(x.strip()) for x in str(path).split('|') if x.strip()]


def token(s):
    return re.sub('[^a-z0-9]', '', s.lower())


def family(name):
    name = re.sub(r'^(mi|m|t)_', '', name.lower()).replace('_c_', '_')
    return re.sub(r'(_[a-z])\d+$', r'\1', name)


def catalog(folder, roots):
    images, metadata = {}, {}
    dirs = [folder, folder/'Textures', folder/'Materials']
    if folder.name.lower() in ('meshes','models','skeletalmeshes'):
        dirs.extend([folder.parent/'Textures',folder.parent/'Materials'])
    for d in dirs + list(map(Path,roots)):
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir() if d==folder else d.rglob('*')):
            ext = p.suffix.lower()
            if ext in SUPPORTED:
                images.setdefault(p.stem.lower(),p)
            elif ext == '.json':
                metadata.setdefault(re.sub(r'[.]props$', '', p.stem.lower()),p)
    return images,metadata


def sidecar(name, ref, metadata):
    return metadata.get(name.lower()) or metadata.get(ref.split('/')[-1].split('.')[0].lower())


def blend(side):
    """How the material is seen through: {cut, clip, clear, color}, or None when there is no readable sidecar.

    cut: the alpha of the base map below `clip` is not drawn. Two kinds use that alpha for something else: materials
    with bConditionalMask (pupils), and toon hair, where it blends the fringe with the skin. clear: opacity of glass without a base map, else None.
    color: linear colour for a material without a base map (gems), else None.
    """
    try:
        data = json.loads(side.read_text(encoding='utf-8-sig'))
        faint = .3 if data.get('Textures') else .1  # without any picture it is a glow the game calculates
        data = data.get('Parameters', data)  # some exporters write the same without this level
        own = (data.get('Properties') or {}).get('BasePropertyOverrides') or {}
        mode = own.get('BlendMode') or {1: 'BLEND_Masked', 2: 'BLEND_Translucent'}.get(data.get('BlendMode'), '')
        values = data.get('Scalars') or {}
        clear = values.get('OpacityMax', values.get('Opacity', faint)) if mode == 'BLEND_Translucent' else None
        other = own.get('bConditionalMask') or own.get('bCastCartoonHairShadow2') or 'Scatter Opacity' in values
        color = None
        for key in ('Base Color', 'Center Color Tint'):  # a gem has a black base and its colour in the middle
            tint = (data.get('Colors') or {}).get(key)
            if tint:
                color = tuple(min(1., max(0., float(tint[ch]))) for ch in 'RGB')
                if max(color) > .02:
                    break
        return dict(cut=mode == 'BLEND_Masked' and not other, color=color,
                    clip=float(own.get('OpacityMaskClipValue', .3333)),
                    clear=None if clear is None else min(1., max(0., float(clear))))
    except (AttributeError, KeyError, TypeError, ValueError, OSError):
        return None


def role_of(stem, keys):
    """What a texture is for, from the names its material gives it and the end of its own name. None: kept aside."""
    suffix = stem.lower().split('_')[-1]
    # Dynamic facial masks encode game-specific lighting, often zero on skin.
    # Preserve the map as a custom input even if a sidecar labels it AO.
    if suffix == 'dynao' or keys.intersection({'dynao', 'dynamicao'}):
        return None
    if keys & {'basemap','basecolor','diffuse','albedo','pmdiffuse'}:
        return 'base'
    if 'normalmap' in keys:
        return 'normal'
    role = {'d':'base','diffuse':'base','albedo':'base','basecolor':'base','bc':'base',
            'n':'normal','normal':'normal','normals':'normal','e':'emission','emissive':'emission',
            'mra':'mra','orm':'orm','arm':'orm','rma':'rma','ao':'ao',
            'roughness':'roughness','metallic':'metal','metalness':'metal',
            'specular':'specular','opacity':'opacity','o':'opacity'}.get(suffix)
    if role:
        return role
    for k,r in [('normal','normal'),('roughness','roughness'),('metallic','metal'),
                ('opacity','opacity'),('emissive','emission'),
                ('ambientocclusion','ao'),('mramap','mra'),('orm','orm')]:
        if k in keys:
            return r
    return None


# The slots the character material really draws with. PM_... are what physics and the editor look at, and they can name
# the map of the back of the cloth or a noise map.
OWN = {'basemap', 'normalmap', 'mramap', 'emissivemap'}


def resolve(name, ref, files, warnings, absent=None):
    """{what for: file}. `absent` gets {(what for, name): slots} of the named textures whose file is not there."""
    images, metadata = files
    side = sidecar(name, ref, metadata)
    maps, gone = {}, {}
    if side:
        try:
            data = json.loads(side.read_text(encoding='utf-8-sig'))
            for key,value in data.get('Textures',{}).items():
                tex = str(value).split('/')[-1].split('.')[0].lower()
                if tex in images:
                    maps.setdefault(images[tex],set()).add(token(key))
                elif tex and tex != 'none':  # an empty slot
                    warnings.add('Missing texture: '+tex)
                    gone.setdefault(tex,set()).add(token(key))
        except (ValueError,AttributeError,OSError) as exc:
            warnings.add('%s: %s'%(side,exc))
    prefix = family(name)
    # Some exports omit face sidecars. Transparent eye shells share EyeTrans.
    eye = re.search(r'_(cornea|irisring|lashshadow)(\d+)_',prefix)
    if eye:
        prefix = prefix[:eye.start()] + '_eyetrans' + eye.group(2) + prefix[eye.end()-1:]
    for key,p in images.items():
        if family(key).startswith(prefix+'_') or family(key)==prefix:
            maps.setdefault(p,set())
    out = {}
    for p,keys in sorted(maps.items(), key=lambda row: not row[1] & OWN):
        role = role_of(p.stem, keys)
        if role and role not in out:
            out[role]=p
        else:
            out['aux_'+p.stem]=p
    if absent is not None:
        for tex,keys in gone.items():
            role = role_of(tex, keys)
            absent.setdefault(tex,set()).add(role if role and role not in out else '')
    if 'base' not in out:
        warnings.add('No base map: '+name)
    return out


def nearby(folder, names, wanted, most=2500):
    """{name: file} for textures that belong to another character of the set, from the folders around this one.

    The nearest file with exactly this name is taken. `names` are only taken from a folder that also has a `wanted` one.
    """
    found, extra, seen, top = {}, {}, set(), folder.resolve()
    seen.add(top)
    for _ in range(2):
        if top.parent in (top, Path(top.anchor), Path.home()):
            break
        top = top.parent
        level = [top]
        for depth in range(4):
            below = []
            for d in level:
                if d in seen or len(seen) > most:
                    continue
                seen.add(d)
                here = {}
                try:
                    with os.scandir(str(d)) as entries:
                        for e in sorted(entries, key=lambda e: e.name.lower()):
                            stem, ext = os.path.splitext(e.name.lower())
                            if e.is_dir(follow_symlinks=False):
                                if not e.name.startswith(('.', '_', '$')) and e.name != 'node_modules':
                                    below.append(Path(e.path))
                            elif ext in SUPPORTED and stem in names:
                                here.setdefault(stem, Path(e.path))
                except OSError:
                    continue
                if wanted.intersection(here).difference(found):
                    for stem, p in here.items():
                        (found if stem in wanted else extra).setdefault(stem, p)
                if wanted.issubset(found):
                    return dict(extra, **found)
            level = below
    return dict(extra, **found)


def _shadow(m, names, metadata):
    """Is this whole file only a shape that throws a shadow on the face (..._SMM with MI_..._FS)? The game never draws it.

    A file whose material asks for a picture is a part of the character, whatever its name is.
    """
    own = {name for lod in m.lods for name,_,_,count in lod.materials if count}
    if not own or not all(re.search(r'_FS$', name, re.I) for name in own):
        return False
    for name in own:
        side = sidecar(name, names[name], metadata)
        if any(not role.startswith('aux_') for role in m.maps[name]):
            return False
        if not side:
            if not re.search(r'_SMM$', m.path.stem, re.I):
                return False
            continue
        try:
            pictures = json.loads(side.read_text(encoding='utf-8-sig')).get('Textures') or {}
        except (ValueError, AttributeError, OSError):
            return False
        if any(str(v).split('/')[-1].split('.')[0].lower() not in ('', 'none') for v in pictures.values()):
            return False
    return True


def _moved(m):
    """Names of the bones that really hold points of this file."""
    return {m.bones[b][0] for lod in m.lods[:1] for b,_,value in lod.weights if value > 0 and b < len(m.bones)}


def _parts(models):
    """Mark the shadow shapes, and the ones whose part is not in the files: nothing else is on the bones they hang on."""
    drawn = [m for m in models if not m.shadow and any(len(lod.points) for lod in m.lods)]
    held = set().union(*[_moved(m) for m in drawn])
    for m in models:
        m.alone = m.shadow and not drawn
        m.lost = []
        if m.shadow and drawn and m.lods:
            names, mine = [b[0] for b in m.bones], {}
            for b,_,value in m.lods[0].weights:
                mine[names[b]] = mine.get(names[b],0)+value
            free = {n for n in mine if n not in held}
            if sum(mine[n] for n in free) >= .5*sum(mine.values()) > 0:
                m.lost = sorted(free)


def prepare(path,roots):
    """(models, warnings). Each model gets maps, blend, borrowed (textures from the folder of another character),
    bare (names of the pictures of materials that now have none), shadow (only a shape for a shadow), alone (and nothing
    else was chosen) and lost (bones of the part that throws this shadow, when that part is not in the files)."""
    models = [read(p) for p in paths(path)]
    folders, warnings = {}, set()
    for m in models:
        folders.setdefault(m.path.parent,[]).append(m)
    for folder,mine in folders.items():
        images,metadata = catalog(folder,roots)
        names = {name:ref for m in mine for lod in m.lods for name,ref,_,_ in lod.materials}
        def look(files):
            notes,absent = set(),{}
            return {n:resolve(n,ref,files,notes,absent) for n,ref in names.items()},notes,absent
        maps,notes,absent = look((images,metadata))
        wanted = {tex for tex,roles in absent.items() if 'base' in roles}
        taken = nearby(folder,set(absent),wanted) if wanted else {}
        if taken:
            maps,notes,absent = look((dict(images,**taken),metadata))
        warnings |= notes
        bare = {tex for tex,roles in absent.items() if 'base' in roles}
        for m in mine:
            own = {name for lod in m.lods for name,_,_,_ in lod.materials}
            m.maps = {n:maps[n] for n in names if n in own}
            m.blend = {n:blend(sidecar(n,names[n],metadata)) for n in m.maps}
            m.borrowed = sorted(set(taken.values()) & {p for n in own for p in maps[n].values()})
            m.bare = sorted(bare)
            m.shadow = _shadow(m,names,metadata)
        for name in names:
            users = [m for m in mine if name in m.maps]
            if users and all(m.shadow for m in users):
                warnings.discard('No base map: '+name)
    _parts(models)
    return models,sorted(warnings)


def shadows(models):
    """For the notes to the user. shadow: files that are only a shadow, lost: the ones whose part is missing,
    alone: nothing but shadows was chosen."""
    return dict(shadow=[m.path.stem for m in models if m.shadow and not m.alone],
                lost=[m.path.stem for m in models if m.lost],
                alone=[m.path.stem for m in models if m.alone])


def inspect(path, roots):
    models,warnings=prepare(path,roots)
    lods=[l for m in models for l in m.lods]
    files=sorted({p for m in models for maps in m.maps.values() for p in maps.values()})
    info=dict(kind='uemodel',name=' + '.join(m.path.stem for m in models),
              vertices=sum(len(l.points) for l in lods),faces=sum(len(l.indices)//3 for l in lods),
              bones=len({b[0] for m in models for b in m.bones}),materials=sum(len(m.maps) for m in models),
              morphs=sum(len(l.morphs) for l in lods),warnings=warnings,textures=len(files),
              borrowed=sorted({str(p) for m in models for p in m.borrowed}),
              bare=sorted({t for m in models for t in m.bare}),**shadows(models))
    taken={p for m in models for p in m.borrowed}
    rows=[Resolution(p.name,'recovered' if p in taken else 'exact',str(p),'From a nearby folder' if p in taken else '') for p in files]
    rows.extend(Resolution(w,'missing',reason=w) for w in warnings)
    return info,rows

