"""Build the standalone Solaris asset. Run with Houdini's hython.

The HDA embeds its PythonModule and needs no startup hooks or external modules.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import hou

ROOT = Path(__file__).resolve().parents[1]
HOUDINI_ROOT = ROOT if ROOT.name == 'houdini' else ROOT / 'houdini'
ASSET = HOUDINI_ROOT / 'otls/Lop::DW_MOONRAY::moonrayrendervars::1.hda'
TYPE = 'DW_MOONRAY::moonrayrendervars::1'
HALF_TYPES = ('color3f', 'normal3f', 'point3f', 'float3')
FILTERS = ('average', 'sum', 'min', 'max', 'force_consistent_sampling', 'closest')
# key, label, data type, result, result-specific settings
PRESETS = [
    ('beauty', 'Beauty', 'color4f', None, {}),
    ('alpha', 'Alpha', 'float', 'alpha', {}),
    ('depth', 'Depth (Hydra)', 'float', 'depth', {}),
    ('Z', 'Z (Camera Distance)', 'float', 'state variable', {'state_variable':'depth'}),
]
for name, dtype in [('N','normal3f'), ('Ng','normal3f'), ('P','point3f'), ('Wp','point3f'),
                    ('St','float2'), ('dPds','float3'), ('dPdt','float3'),
                    ('dSdx','float'), ('dSdy','float'), ('dTdx','float'), ('dTdy','float'),
                    ('motionvec','float2')]:
    PRESETS.append((name, name, dtype, 'state variable', {'state_variable':name}))
for key, expr, dtype in [('denoise_albedo','D.albedo','color3f'),
                        ('material_albedo','albedo','color3f'), ('material_emission','emission','color3f'),
                        ('material_normal','normal','normal3f'), ('material_roughness','roughness','float2'),
                        ('material_pbr_validity','pbr_validity','color3f'),
                        ('material_color','color','color3f'), ('material_matte','matte','float'),
                        ('material_radius','radius','color3f'), ('material_factor','fresnel.factor','float')]:
    attrs = {'material_aov':expr}
    if key == 'denoise_albedo':
        attrs.update(denoiser_input='as albedo', channel_suffix_mode='rgb')
    PRESETS.append((key, key.replace('_',' ').title(), dtype, 'material aov', attrs))
PRESETS.append(('denoise_normal','Denoise Normal','normal3f','state variable',
                {'state_variable':'N','denoiser_input':'as normal','channel_suffix_mode':'rgb'}))
for key, result, dtype in [('weight','weight','float'), ('heatmap','time per pixel','float'),
                          ('wireframe','wireframe','color3f'), ('beauty_aux','beauty aux','color3f'),
                          ('alpha_aux','alpha aux','float'), ('cryptomatte','cryptomatte','color4f')]:
    PRESETS.append((key, key.replace('_',' ').title(), dtype, result, {}))

MODULE = '''
import hou
from pxr import Sdf, UsdRender

HALF_FORMAT = {'float':'half','float2':'half2','float3':'half3','color3f':'color3h','normal3f':'normal3h','point3f':'point3h'}

def preview_vars(owner):
    root = Sdf.Path(owner.evalParm('varsroot').rstrip('/'))
    paths = [prim.GetPath() for prim in owner.stage().Traverse()
             if prim.IsA(UsdRender.Var) and prim.GetPath().HasPrefix(root)]
    paths.sort(key=lambda path: (path != root.AppendChild('beauty'), str(path)))
    return ' '.join(str(path) for path in paths)

def setup_preview(owner):
    # A separate standard-LOP branch keeps the asset itself RenderVar-only.
    def downstream(source, node_type, role):
        for node in source.outputs():
            if node.type().name() == node_type and node.userData('moonray_preview_role') == role:
                return node
        node = owner.parent().createNode(node_type, owner.name() + '_' + role)
        node.setInput(0, source)
        node.setUserData('moonray_preview_role', role)
        node.setPosition(source.position() + hou.Vector2(0, -1.5))
        return node

    with hou.undos.group('Set up MoonRay AOV preview'):
        product = downstream(owner, 'renderproduct', 'product')
        settings = downstream(product, 'rendersettings', 'settings')
        active = downstream(settings, 'configurelayer', 'active')
        product.parm('primpath').set('/Render/Products/' + product.name())
        product.parm('productType').set('raster')
        product.parm('orderedVars').setExpression(
            'hou.node(%r).hdaModule().preview_vars(hou.node(%r))' %
            (product.relativePathTo(owner), product.relativePathTo(owner)),
            hou.exprLanguage.Python)
        settings.parm('primpath').set('/Render/' + settings.name())
        settings.parm('products').setExpression(
            'hou.node(%r).evalParm("primpath")' % settings.relativePathTo(product), hou.exprLanguage.Python)
        # The interactive view supplies its own camera and resolution.
        settings.parm('camera_control').set('none')
        settings.parm('resolution_control').set('none')
        active.parm('setrendersettings').set(1)
        active.parm('rendersettings').setExpression(
            'hou.node(%r).evalParm("primpath")' % active.relativePathTo(settings), hou.exprLanguage.Python)
        active.setDisplayFlag(True)
    if hou.isUIAvailable():
        for pane in hou.ui.paneTabs():
            if isinstance(pane, hou.SceneViewer) and pane.pwd() == owner.parent():
                for renderer in pane.hydraRenderers():
                    if renderer in ('HdMoonrayRendererPlugin', 'Moonray', 'MoonRay'):
                        pane.setHydraRenderer(renderer)
                        break
    return active

def husk_metadata(prim, name, fmt):
    prefix = 'driver:parameters:aov:husk:'
    prim.CreateAttribute(prefix + 'name', Sdf.ValueTypeNames.String).Set(name)
    prim.CreateAttribute(prefix + 'format', Sdf.ValueTypeNames.Token).Set(fmt)

def builtin_metadata(lop, key, dtype, name=None):
    owner = lop.parent()
    output = name or key
    prim = lop.editableStage().GetPrimAtPath(owner.evalParm('varsroot').rstrip('/') + '/' + output)
    fmt = dtype
    if dtype in HALF_TYPES and key not in ('beauty','cryptomatte','wireframe') and owner.evalParm('precision_' + key) == 'half':
        fmt = HALF_FORMAT[dtype]
    for name, typ, value in [('name',Sdf.ValueTypeNames.String,'color' if key == 'beauty' else output),
                              ('format',Sdf.ValueTypeNames.Token,fmt),
                              ('multiSampled',Sdf.ValueTypeNames.Bool,False),
                              ('clearValue',Sdf.ValueTypeNames.Int,0)]:
        prim.CreateAttribute('driver:parameters:aov:' + name, typ).Set(value)
    husk_metadata(prim, 'C' if key == 'beauty' else output, fmt)

def custom_cook(lop):
    owner = lop.parent()
    root = owner.evalParm('varsroot').rstrip('/')
    path = Sdf.Path(root)
    if not path.IsAbsolutePath() or not path.IsPrimPath() or path == Sdf.Path.absoluteRootPath:
        raise hou.NodeError('RenderVar root must be an absolute USD prim path.')
    names = {name for name in PRESET_NAMES if owner.evalParm('enable_' + name)}
    entries = []
    for i in range(1, owner.evalParm('custom_count') + 1):
        if not owner.evalParm('custom_enable%d' % i):
            continue
        name = owner.evalParm('custom_name%d' % i).strip()
        expression = owner.evalParm('custom_source%d' % i).strip()
        if not Sdf.Path.IsValidIdentifier(name):
            raise hou.NodeError('Custom AOV %d needs a valid USD identifier.' % i)
        if name in names:
            raise hou.NodeError('Duplicate AOV name: ' + name)
        if not expression:
            raise hou.NodeError('Custom AOV ' + name + ' needs a source/expression.')
        names.add(name)
        entries.append((i, name, expression))
    stage = lop.editableStage()
    for i, name, expression in entries:
        kind = owner.evalParm('custom_kind%d' % i)
        dtype = owner.evalParm('custom_type%d' % i)
        if owner.evalParm('custom_precision%d' % i) == 'half' and dtype not in HALF_TYPES:
            raise hou.NodeError('Half precision is not supported for scalar/UV AOV buffers by this Hydra runtime; use Float.')
        result, field = {'primvar':('primitive attribute','primitive_attribute'),
                         'material':('material aov','material_aov'),
                         'lpe':('light aov','lpe'), 'extra':('light aov','lpe'),
                         'visibility':('visibility aov','visibility_aov')}[kind]
        var = UsdRender.Var.Define(stage, path.AppendChild(name))
        var.CreateDataTypeAttr().Set(dtype)
        # Unique aliases avoid the delegate's sourceName-based RenderOutput collisions.
        var.CreateSourceNameAttr().Set('moonray_custom_' + name)
        var.CreateSourceTypeAttr().Set({'material':'shader','lpe':'lpe','extra':'lpe'}.get(kind,'raw'))
        attrs = {'result':result, field:expression, 'channel_name':name,
                 'channel_format':owner.evalParm('custom_precision%d' % i),
                 'math_filter':owner.evalParm('custom_filter%d' % i)}
        if kind == 'primvar':
            attrs['primitive_attribute_type'] = {'float':'FLOAT','float2':'VEC2F',
                'float3':'VEC3F','normal3f':'VEC3F','point3f':'VEC3F','color3f':'RGB'}[dtype]
        prim = var.GetPrim()
        for key, value in attrs.items():
            prim.CreateAttribute('parameters:moonray:' + key, Sdf.ValueTypeNames.String).Set(value)
        prim.CreateAttribute('driver:parameters:aov:name', Sdf.ValueTypeNames.String).Set(name)
        fmt = HALF_FORMAT[dtype] if owner.evalParm('custom_precision%d' % i) == 'half' else dtype
        prim.CreateAttribute('driver:parameters:aov:format', Sdf.ValueTypeNames.Token).Set(fmt)
        husk_metadata(prim, name, fmt)
        prim.CreateAttribute('driver:parameters:aov:multiSampled', Sdf.ValueTypeNames.Bool).Set(False)
        prim.CreateAttribute('driver:parameters:aov:clearValue', Sdf.ValueTypeNames.Int).Set(0)
'''


def menu(name, label, choices, default, hidden=''):
    template = hou.StringParmTemplate(name,label,1,default_value=(default,),
        menu_items=choices,menu_labels=tuple(c.replace('_',' ').title() for c in choices))
    if hidden:
        template.setConditional(hou.parmCondType.HideWhen, hidden)
    return template


def build():
    # Build outside the source tree: Houdini may back up initial section edits.
    # Keep the previous artifact until the replacement is ready to save.
    build_directory = TemporaryDirectory(prefix='moonray_rendervars_')
    build_path = Path(build_directory.name) / ASSET.name
    subnet = hou.node('/stage').createNode('subnet', 'moonrayrendervars_build')
    output = subnet.node('output0')
    previous = subnet.indirectInputs()[0]
    group = hou.ParmTemplateGroup()
    group.append(hou.StringParmTemplate('varsroot','RenderVar Root',1,default_value=('/Render/Vars',)))
    group.append(hou.ButtonParmTemplate('setup_preview', 'Set Up AOV Preview',
        script_callback='kwargs["node"].hdaModule().setup_preview(kwargs["node"])',
        script_callback_language=hou.scriptLanguage.Python,
        help='Create or reuse a separate standard Render Product, Render Settings and Configure Layer branch. Assign enabled AOVs and activate its settings.'))
    folders = {name:[] for name in ('General','State Variables','Material and Denoise','Diagnostics','Additional Outputs (Experimental)')}
    for key,label,dtype,result,attrs in PRESETS:
        category = 'General' if key in ('beauty','alpha','depth','Z','cryptomatte') else (
            'Material and Denoise' if key.startswith(('material_','denoise_')) else (
            'State Variables' if result == 'state variable' else 'Diagnostics'))
        if key in ('material_radius','material_factor','beauty_aux','alpha_aux'):
            category = 'Additional Outputs (Experimental)'
            label += ' (Experimental)'
        hidden = '{ enable_%s == 0 }' % key
        folders[category].append(hou.ToggleParmTemplate('enable_'+key,label,default_value=False))
        if key not in ('beauty','cryptomatte'):
            default_filter = 'min' if result == 'depth' else 'average'
            folders[category].append(menu('filter_'+key,'Math Filter',FILTERS,default_filter,hidden))
            folders[category].append(menu('precision_'+key,'Precision',('float','half') if dtype in HALF_TYPES and key not in ('wireframe','cryptomatte') else ('float',),'float',hidden))
        # Each Cryptomatte picture has two of the six ids of a pixel
        names = ['cryptomatte%02d' % n for n in range(3)] if key == 'cryptomatte' else [key]
        chain = previous
        for name in names:
            var = subnet.createNode('rendervar',name)
            var.setInput(0, chain)
            var.parm('primpath').set('`chs("../varsroot")`/' + name)
            var.parm('dataType').set(dtype)
            source = 'color' if key == 'beauty' else name
            var.parm('sourceName').set(source)
            var.parm('sourceType').set('raw')
            settings = dict(attrs)
            if result:
                settings.update(result=result,channel_name=name)
            for field, value in settings.items():
                pname = hou.text.encode('parameters:moonray:' + field)
                var.parm(hou.text.encode('parameters:moonray:' + field + '_control')).set('set')
                var.parm(pname).set(value)
            if key not in ('beauty','cryptomatte'):
                for field,prefix in [('math_filter','filter_'),('channel_format','precision_')]:
                    pname = hou.text.encode('parameters:moonray:' + field)
                    var.parm(hou.text.encode('parameters:moonray:' + field + '_control')).set('set')
                    if field == 'channel_format' and (dtype not in HALF_TYPES or key == 'wireframe'):
                        var.parm(pname).set('float')
                    else:
                        var.parm(pname).setExpression('chs("../%s%s")' % (prefix,key),hou.exprLanguage.Hscript)
            # Standard Render Var supports arbitrary USD driver attributes via a small Python LOP.
            metadata = subnet.createNode('pythonscript', name+'_metadata')
            metadata.setInput(0,var)
            metadata.parm('python').set('hou.pwd().parent().hdaModule().builtin_metadata(hou.pwd(), %r, %r, %r)' % (key,dtype,name))
            chain = metadata
        switch = subnet.createNode('switch','switch_'+key)
        switch.setInput(0,previous)
        switch.setInput(1,chain)
        switch.parm('input').setExpression('ch("../enable_%s")' % key)
        previous = switch
    for label,templates in folders.items():
        group.append(hou.FolderParmTemplate(label.lower().replace(' ','_'),label,parm_templates=templates))
    custom = [hou.ToggleParmTemplate('custom_enable#','Enable',default_value=True),
              hou.StringParmTemplate('custom_name#','Output Name',1),
              menu('custom_kind#','Kind',('primvar','material','lpe','visibility','extra'),'lpe'),
              hou.StringParmTemplate('custom_source#','Source / Expression',1),
              menu('custom_type#','Data Type',('float','float2','float3','color3f','normal3f','point3f'),'color3f'),
              menu('custom_filter#','Math Filter',FILTERS,'average'),
              menu('custom_precision#','Precision',('float','half'),'float')]
    group.append(hou.FolderParmTemplate('custom_count','Custom AOVs',parm_templates=custom,
                                      folder_type=hou.folderType.MultiparmBlock))
    subnet.setParmTemplateGroup(group)
    last = subnet.createNode('pythonscript','custom_aovs')
    last.setInput(0,previous)
    last.parm('python').set('hou.pwd().parent().hdaModule().custom_cook(hou.pwd())')
    output.setInput(0,last)
    output.setDisplayFlag(True)
    subnet.layoutChildren()
    asset = subnet.createDigitalAsset(TYPE,str(build_path),description='MoonRay RenderVars',min_num_inputs=0,max_num_inputs=1,create_backup=False)
    definition = asset.type().definition()
    definition.enableCreateBackups(False)
    definition.setParmTemplateGroup(group)
    definition.addSection('PythonModule', 'PRESET_NAMES = ' + repr([p[0] for p in PRESETS]) + '\nHALF_TYPES = ' + repr(HALF_TYPES) + '\n' + MODULE)
    definition.setIcon('LOP_rendervar')
    definition.addSection('Help', '''MoonRay RenderVars\n\nClick Set Up AOV Preview to create and activate a separate standard LOP branch.\nEnable the required AOVs and select /Render/Vars/* in a standard Render Product LOP.\nAssign that raster product to active Render Settings and display the final settings node.\nFor preview, select MoonRay in the viewport Persp menu, then choose an AOV in Render Outputs.\nA scene connected only to this node does not assign AOVs to a viewport product.\nFor disk rendering use the standard USD Render ROP.\nThis asset only authors RenderVars. Beauty uses the required RGBA color4f contract.\nMotion vectors require motion blur. Custom attributes must exist on the rendered geometry.\nExtra AOVs use MoonRay LPE user events such as C'U:my_aov'.\nCryptomatte makes three pictures with the six objects or parts that cover each pixel most, and the names Nuke needs. It uses the direct renderer (Render On is not Arras).\nAdditional Outputs are experimental, disabled by default and not production-supported. Auxiliary-only rendering can crash.\nDisplayFilter graph outputs are not supported by this asset.\n''')
    definition.save(str(ASSET), create_backup=False)
    build_directory.cleanup()
    print('Built',ASSET)

if __name__ == '__main__':
    build()
