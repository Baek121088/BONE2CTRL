"""Standard Surface approximation of UE materials with retained custom maps."""
import re
from maya import cmds as c
from . import maya_textures as mt, ue_alpha, ue_eye
from .maya_bridge import UV_CONNECTIONS


def clean(s):
    value = re.sub('[^A-Za-z0-9_]', '_', s) or 'UE'
    return 'UE_'+value if value[0].isdigit() else value


class Materials:
    def __init__(self, cache, ascii_cache):
        self.cache, self.ascii = cache, ascii_cache
        self.files, self.groups = {}, {}
        self.nodes=[]
        self.blends={}  # shader: how it is seen through

    def texture(self, p, model, color):
        key = (p,color)
        if key not in self.files:
            f = c.shadingNode('file',asTexture=True,name=clean(p.stem),isColorManaged=True)
            uv = c.shadingNode('place2dTexture',asUtility=True)
            self.nodes.extend([f,uv])
            for a,b in UV_CONNECTIONS:
                c.connectAttr(uv+'.'+a,f+'.'+b)
            c.addAttr(f,ln='mmdModernPlacement',at='message')
            c.connectAttr(uv+'.message',f+'.mmdModernPlacement')
            mt.prepare_file(f,str(p.resolve()),model,cache_dir=self.cache,ascii_cache=self.ascii)
            c.setAttr(f+'.ignoreColorSpaceFileRules',1)
            c.setAttr(f+'.colorSpace','sRGB' if color else 'Raw',type='string')
            self.files[key]=f
        return self.files[key]

    def group(self,m,name):
        key=(m.path.parent,name)
        if key in self.groups:
            return self.groups[key]
        shader=c.shadingNode('standardSurface',asShader=True,name=clean(name))
        sg=c.sets(renderable=True,noSurfaceShader=True,empty=True,name=shader+'SG')
        self.nodes.extend([sg,shader])
        self.groups[key]=sg
        how=self.blends[shader]=m.blend[name]
        c.connectAttr(shader+'.outColor',sg+'.surfaceShader')
        mt.metadata(shader,'ueMaterial',name)
        mt.metadata(shader,'mmdModernUseAlpha','0')
        c.setAttr(shader+'.base',1)
        c.setAttr(shader+'.specular',.25)
        c.setAttr(shader+'.specularRoughness',.55)
        maps={k:self.texture(p,m.path,k in ('base','emission')) for k,p in m.maps[name].items()}
        def connect(src,dest):
            c.connectAttr(src,shader+'.'+dest)
        def extra(attr,src):
            attr='ue_'+clean(attr)
            c.addAttr(shader,ln=attr,at='float3',usedAsColor=True)
            for ch in 'RGB':
                c.addAttr(shader,ln=attr+ch,at='float',parent=attr)
            connect(src,attr)
        if 'base' in maps:
            connect(maps['base']+'.outColor','baseColor')
            mt.register_binding(maps['base'],shader,'baseColor')
        elif how and how['color']:
            c.setAttr(shader+'.baseColor',*how['color'],type='float3')
        if 'normal' in maps:
            bump=c.shadingNode('bump2d',asUtility=True)
            self.nodes.append(bump)
            c.setAttr(bump+'.bumpInterp',1)
            # UE tangent-space normals use the DirectX green convention.
            f=maps['normal']
            if c.attributeQuery('aiFlipG',node=bump,exists=True):
                c.setAttr(bump+'.aiFlipG',1)
            c.connectAttr(f+'.outAlpha',bump+'.bumpValue')
            connect(bump+'.outNormal','normalCamera')
        for code,order in [('mra','mra'),('orm','arm'),('rma','rma')]:
            if code in maps:
                for slot,channel in zip(order,'RGB'):
                    dest={'m':'metal','r':'roughness','a':'ao'}[slot]
                    if dest not in maps:
                        connect(maps[code]+'.outColor'+channel,{'m':'metalness','r':'specularRoughness','a':'base'}[slot])
                break
        for role,slot in [('metal','metalness'),('roughness','specularRoughness'),('ao','base'),('specular','specular')]:
            if role in maps:
                connect(maps[role]+'.outColorR',slot)
        if 'emission' in maps:
            connect(maps['emission']+'.outColor','emissionColor')
            c.setAttr(shader+'.emission',1)
        if 'opacity' in maps:
            connect(maps['opacity']+'.outColor','opacity')
        elif 'base' in maps and ue_eye.shared_overlay(name,m.maps[name]['base']):
            # EyeTrans alpha is not a cornea opacity mask. Preserve the file binding.
            c.setAttr(shader+'.opacity',0,0,0,type='float3')
        elif any(k in name.lower() for k in ('cornea','lashshadow','irisring')) and 'base' in maps:
            for ch in 'RGB':
                connect(maps['base']+'.outAlpha','opacity'+ch)
        elif 'base' not in maps and how and how['clear'] is not None:  # also light effects without any picture
            c.setAttr(shader+'.opacity',*[how['clear']]*3,type='float3')
        for role,f in maps.items():
            if role.startswith('aux_'):
                extra(role[4:],f+'.outColor')
        return sg

    def finish(self):
        """After the faces have their materials: which parts are cut out depends on the faces."""
        for shader,how in self.blends.items():
            node=ue_alpha.apply(shader,how)
            if node:
                self.nodes.append(node)
        if any(c.listConnections(s+'.opacity',s=True,d=False) or c.listConnections(s+'.opacityR',s=True,d=False)
               or c.getAttr(s+'.opacityR')<1 for s in self.blends):
            ue_alpha.sort_layers()

