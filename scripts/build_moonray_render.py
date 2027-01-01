# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Build the MoonRay render node for Solaris. Run with Houdini's hython.

One node holds the output, the quality settings and the render buttons. The
settings take their defaults, menus and help from the render settings panel.
"""
from pathlib import Path
from tempfile import TemporaryDirectory

import hou

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / 'houdini/otls/Lop::DW_MOONRAY::moonray::1.hda'
PANEL = ROOT / 'houdini/soho/parameters/HdMoonrayRendererPlugin_Global.ds'
TYPE = 'DW_MOONRAY::moonray::1'

# Settings of the renderer in the order of the panel, with a label where the panel's own is unclear
SAMPLING = (('sampling_mode', 'Sampling'), ('pixel_samples', 'Pixel Samples²'),
            ('min_adaptive_samples', 'Min Samples'), ('max_adaptive_samples', 'Max Samples'),
            ('target_adaptive_error', 'Noise Target'))
QUALITY = (('light_samples', 'Light Samples²'), ('bsdf_samples', 'Surface Samples²'),
           ('bssrdf_samples', 'Subsurface Samples²'), ('light_sampling_mode', 'Light Sampling'),
           ('light_sampling_quality', 'Light Sampling Quality'), ('texture_blur', None), ('lock_frame_noise', None))
FIREFLIES = (('sample_clamping_value', 'Clamp Brightness'), ('sample_clamping_depth', 'Clamp After Bounce'),
             ('roughness_clamping_factor', 'Roughen Later Bounces'))
BOUNCES = (('max_depth', 'All'), ('max_diffuse_depth', 'Diffuse'), ('max_glossy_depth', 'Glossy'),
           ('max_mirror_depth', 'Mirror and Glass'), ('max_volume_depth', 'Volume'), ('max_hair_depth', 'Hair'),
           ('max_presence_depth', 'Presence'), ('max_subsurface_per_path', 'Subsurface per Path'))
THRESHOLDS = (('russian_roulette_threshold', None), ('transparency_threshold', None),
              ('presence_threshold', None), ('presence_quality', None))
VOLUMES = (('volume_quality', 'Quality'), ('volume_shadow_quality', 'Shadow Quality'),
           ('volume_illumination_samples', 'Light Samples'), ('volume_indirect_samples', 'Indirect Samples'),
           ('volume_opacity_threshold', 'Opacity Threshold'), ('volume_overlap_mode', 'Overlap'),
           ('volume_attenuation_factor', 'Bounce Density'), ('volume_contribution_factor', 'Bounce Brightness'),
           ('volume_phase_attenuation_factor', 'Bounce Direction'))
SCENE = (('enable_displacement', 'Displacement'), ('enable_subsurface_scattering', 'Subsurface Scattering'),
         ('enable_shadowing', 'Shadows'), ('enable_presence_shadows', 'Transparent Shadows'),
         ('lights_visible_in_camera', 'Lights Visible to Camera'),
         ('enable_max_geometry_resolution', 'Limit Subdivision'), ('max_geometry_resolution', 'Highest Level'))
FILTER = (('pixel_filter', 'Pixel Filter'), ('pixel_filter_width', 'Pixel Filter Width'))
ADVANCED = (('texture_cache_size', 'Texture Cache (MB)'), ('texture_file_handles', None), ('scene_scale', None))
SETTINGS = [name for block in (SAMPLING, QUALITY, FIREFLIES, BOUNCES, THRESHOLDS, VOLUMES, SCENE, FILTER, ADVANCED)
            for name, _ in block]

# Image planes that need no expression: name, label, help
PLANES = (
    ('alpha', 'Alpha', 'Coverage as an extra plane. The beauty image always has an alpha channel.'),
    ('Z', 'Depth', 'Distance from the camera.'),
    ('N', 'Normal', None),
    ('P', 'Position', None),
    ('denoise_albedo', 'Albedo', 'Surface color without light.'),
)
# Light passes. Added together they give the beauty image.
PASSES = (
    ('diffuse_direct', 'Diffuse Direct', 'CD[<L.>O]'),
    ('diffuse_indirect', 'Diffuse Indirect', 'CD[DSG]+[<L.>O]'),
    ('specular_direct', 'Specular Direct', 'C[SG][<L.>O]'),
    ('specular_indirect', 'Specular Indirect', 'C[SG][DSG]+[<L.>O]'),
    ('emission', 'Emission and Visible Lights', 'C[<L.>O]'),
)

MODULE = '''
import re

import hou
from pxr import Gf, Sdf, UsdGeom, UsdRender

RENDERER = 'HdMoonrayRendererPlugin'
_TYPES = {'Bool': Sdf.ValueTypeNames.Bool, 'Int': Sdf.ValueTypeNames.Int, 'Float': Sdf.ValueTypeNames.Float,
          'Token': Sdf.ValueTypeNames.Token}


def _picture(owner):
    """The file name with the frame left to husk, so that the stage does not change over time."""
    parm = owner.parm('picture')
    if parm.keyframes():
        return parm.evalAsString()
    raw = re.sub(r'\\$(?:F|\\{F)(\\d*)(?![A-Za-z_0-9])\\}?', r'<F\\1>', parm.unexpandedString())
    return hou.text.expandString(re.sub(r'\\$(?:OS\\b|\\{OS\\})', owner.name(), raw))


def has_camera(stage, path):
    prim = stage.GetPrimAtPath(path) if path and Sdf.Path.IsValidPathString(path) else None
    return bool(prim) and prim.IsA(UsdGeom.Camera)


def cook(lop):
    owner = lop.parent()
    stage = lop.editableStage()
    path = owner.evalParm('settingspath')
    camera = owner.evalParm('camera')
    if not has_camera(stage, camera):
        lop.addWarning('There is no camera at ' + (camera or '(empty)'))

    variables = [prim.GetPath() for prim in stage.Traverse() if prim.IsA(UsdRender.Var)
                 and prim.GetPath().HasPrefix(Sdf.Path(owner.evalParm('varspath')))]
    variables.sort(key=lambda item: (item.name != 'beauty', str(item)))
    extra = hou.LopSelectionRule()
    extra.setPathPattern(owner.evalParm('extravars'))
    if owner.evalParm('extravars').strip():
        variables += [item for item in extra.expandedPaths(stage=stage)
                      if item not in variables and stage.GetPrimAtPath(item).IsA(UsdRender.Var)]

    product = UsdRender.Product.Define(stage, path + '_image')
    product.CreateProductTypeAttr('raster')
    product.CreateProductNameAttr(_picture(owner))
    product.CreateOrderedVarsRel().SetTargets(variables)

    settings = UsdRender.Settings.Define(stage, path)
    settings.CreateProductsRel().SetTargets([product.GetPath()])
    if camera:
        settings.CreateCameraRel().SetTargets([camera])
    settings.CreateResolutionAttr(Gf.Vec2i(*(int(size) for size in owner.evalParmTuple('resolution'))))
    # Only changed values are written, so that settings from earlier nodes stay as they are
    prim = settings.GetPrim()
    if not owner.evalParm('motionblur'):
        settings.CreateDisableMotionBlurAttr(True)
    if not owner.evalParm('depthoffield'):
        settings.CreateDisableDepthOfFieldAttr(True)
        prim.CreateAttribute('moonray:sceneVariable:enable_dof', _TYPES['Bool']).Set(False)
    names = {'execution_mode': 'moonray:execution_mode', 'denoise': 'moonray:denoise'}
    names.update((name, 'moonray:sceneVariable:' + name) for name in SETTINGS)
    kinds = dict(SETTINGS, execution_mode='Token', denoise='Bool')
    for name, attribute in names.items():
        parm = owner.parm(name)
        if not parm.isAtDefault():
            value = parm.eval()
            prim.CreateAttribute(attribute, _TYPES[kinds[name]]).Set(bool(value) if kinds[name] == 'Bool' else value)


def renderer(owner):
    """Direct unless Arras is chosen. Arras has no room for ids, so Cryptomatte always takes Direct."""
    if owner.evalParm('renderer') == 'direct':
        return 'HdMoonrayRendererDebugPlugin'
    stage = owner.node('active').stage()
    product = stage.GetPrimAtPath(owner.evalParm('settingspath') + '_image') if stage else None
    variables = product.GetRelationship('orderedVars').GetTargets() if product else ()
    direct = any(path.name.startswith('cryptomatte') for path in variables)
    return 'HdMoonrayRendererDebugPlugin' if direct else 'HdMoonrayRendererPlugin'


def render(owner, button):
    """Press a button of the render node inside, once the settings can work."""
    stage = owner.stage()
    camera = owner.evalParm('camera')
    if stage is None or not has_camera(stage, camera):
        raise hou.NodeError('There is no camera at %s. Choose one first.' % (camera or '(empty)'))
    owner.node('render').parm(button).pressButton()
'''

HELP = '''= MoonRay =

"""Renders the scene with MoonRay. Holds the output, quality and image planes in one place."""

Settings left at their default are not written, so values from earlier render settings stay.

Connect the scene, choose a camera and an output picture, then click __Render to Disk__.

Renderer:
    Direct renders inside the render process and starts faster. Arras renders in a helper process.
    Cryptomatte always uses Direct.
Render On:
    CPU, GPU and CPU together, or the GPU alone. The GPU alone is by far the fastest. It gives the same
    picture, and what it cannot draw exactly goes to GPU and CPU together. The log says why.
Pixel Samples:
    8 means 8 x 8 = 64 samples per pixel. Raise this first when the image is noisy.
Sampling:
    Adaptive stops early where the image is already clean. __Noise Target__ decides how clean.
Light Passes:
    Added together they give the beauty image.
Extra Render Vars:
    Paths of more image planes, for example from a MoonRay RenderVars node. For Cryptomatte add
    /Render/Vars/cryptomatte*.
'''

TOOL = '''<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument>
  <tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">
    <toolMenuContext name="viewer"><contextNetType>LOP</contextNetType></toolMenuContext>
    <toolMenuContext name="network"><contextOpType>$HDA_TABLE_AND_NAME</contextOpType></toolMenuContext>
    <toolSubmenu>MoonRay</toolSubmenu>
    <script scriptType="python"><![CDATA[import loptoolutils
loptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script>
    <keywordList><keyword>render</keyword><keyword>ROP</keyword><keyword>GPU</keyword></keywordList>
  </tool>
</shelfDocument>
'''


def panel_templates():
    """The settings of the render settings panel by name."""
    group = hou.ParmTemplateGroup()
    group.setToDialogScript(PANEL.read_text().split('\n', 1)[1])
    found = {}

    def collect(templates):
        for template in templates:
            if isinstance(template, hou.FolderParmTemplate):
                collect(template.parmTemplates())
                continue
            name = hou.text.decodeParm(template.name())
            if name.startswith('moonray:') and not name.endswith('_control'):
                found[name.rsplit(':', 1)[-1]] = template
    collect(group.entries())
    return found


def build():
    panel = panel_templates()

    def setting(name, label=None):
        template = panel[name].clone()
        template.setName(name)
        template.setConditional(hou.parmCondType.DisableWhen, '')
        template.setConditional(hou.parmCondType.HideWhen, '')
        template.setTags({})
        if label:
            template.setLabel(label)
        return template

    def settings(block):
        return [setting(*entry) for entry in block]

    def folder(name, label, templates, kind=hou.folderType.Tabs):
        return hou.FolderParmTemplate(name, label, templates, folder_type=kind)

    def button(name, label):
        template = hou.ButtonParmTemplate(
            name, label, script_callback='kwargs["node"].hdaModule().render(kwargs["node"], "%s")' % name,
            script_callback_language=hou.scriptLanguage.Python)
        template.setJoinWithNext(name != 'renderdialog')
        return template

    network = hou.node('/stage')
    karma = network.createNode('karma').parmTemplateGroup()
    simple, collapsible = hou.folderType.Simple, hou.folderType.Collapsible

    frames = [karma.find('trange'), karma.find('f'), karma.find('allframesatonce')]
    picture = karma.find('picture')
    picture.setDefaultValue(('$HIP/render/$HIPNAME.$OS.$F4.exr',))
    camera = karma.find('camera')
    camera.setItemGeneratorScript('')
    resolution, choose = karma.find('resolution'), karma.find('resolutionMenu')
    choose.setScriptCallback('opparm . resolution ( `arg("$script_value", 0)` `arg("$script_value", 1)` )')
    choose.setScriptCallbackLanguage(hou.scriptLanguage.Hscript)

    engine = hou.StringParmTemplate(
        'renderer', 'Renderer', 1, default_value=('direct',), menu_items=('direct', 'arras'),
        menu_labels=('Direct', 'Arras (Separate Process)'),
        help='Direct starts faster. Arras renders in a helper process. Cryptomatte always uses Direct.')
    mode = setting('execution_mode', 'Render On')
    denoise = setting('denoise')
    denoise.setDefaultValue(False)
    sampling = {template.name(): template for template in settings(SAMPLING)}
    sampling['pixel_samples'].setConditional(hou.parmCondType.HideWhen, '{ sampling_mode != uniform }')
    for name in ('min_adaptive_samples', 'max_adaptive_samples', 'target_adaptive_error'):
        sampling[name].setConditional(hou.parmCondType.HideWhen, '{ sampling_mode == uniform }')
    quality = settings(QUALITY)
    # Native Metal always samples every light
    quality[3].setConditional(hou.parmCondType.DisableWhen, '{ execution_mode == metal }')
    quality[3].setHelp('Adaptive looks at fewer lights per sample and picks those that matter. It helps in scenes '
                       'with many lights on CPU and GPU + CPU. GPU (Metal) always samples every light.')
    quality[4].setConditional(hou.parmCondType.HideWhen, '{ light_sampling_mode == uniform }')
    scene = settings(SCENE)
    scene[-1].setDefaultValue((8,))
    scene[-1].setConditional(hou.parmCondType.HideWhen, '{ enable_max_geometry_resolution == 0 }')

    limit = hou.ToggleParmTemplate(
        'dotimelimit', 'Limit Time', False, help='Stop each frame after this time and save the picture as it is then.')
    limit.setJoinWithNext(True)
    seconds = hou.FloatParmTemplate('timelimit', 'Seconds per Frame', 1, default_value=(300,), min=1, max=3600,
                                    min_is_strict=True, disable_when='{ dotimelimit == 0 }')
    snapshots = hou.ToggleParmTemplate(
        'dosnapshot', 'Save Snapshots', True, help='Save the unfinished picture beside the output while it renders.')
    snapshots.setJoinWithNext(True)
    interval = hou.FloatParmTemplate('snapshotinterval', 'Every Seconds', 1, default_value=(300,), min=5, max=1800,
                                     min_is_strict=True, disable_when='{ dosnapshot == 0 }')

    planes = [hou.ToggleParmTemplate('plane_' + name, label, help=text or '') for name, label, text in PLANES]
    passes = [hou.ToggleParmTemplate('plane_' + name, label, help='Light path expression ' + expression)
              for name, label, expression in PASSES]
    extra = hou.StringParmTemplate('extravars', 'Extra Render Vars', 1,
                                   help='Paths of more render vars, such as /Render/Vars/*')

    group = hou.ParmTemplateGroup([
        button('execute', 'Render to Disk'), button('renderpreview', 'Render to MPlay'),
        button('executebackground', 'Render to Disk in Background'), button('renderdialog', 'Controls...'),
        *frames,
        folder('common', 'Common Settings', [
            picture, camera, resolution, choose, hou.SeparatorParmTemplate('sepimage'), engine, mode, denoise,
            *sampling.values(), limit, seconds], simple),
        folder('tabs', 'Quality', [*quality, folder('fireflies', 'Fireflies', settings(FIREFLIES), collapsible)]),
        folder('tabs_1', 'Bounces', [
            *settings(BOUNCES), folder('thresholds', 'Thresholds', settings(THRESHOLDS), collapsible)]),
        folder('tabs_2', 'Camera and Scene', [
            hou.ToggleParmTemplate('motionblur', 'Motion Blur', True),
            hou.ToggleParmTemplate('depthoffield', 'Depth of Field', True), *scene]),
        folder('tabs_3', 'Volumes', settings(VOLUMES)),
        folder('tabs_4', 'Image Planes', [
            folder('planes', 'Surface', planes, simple), folder('passes', 'Light Passes', passes, simple), extra,
            hou.SeparatorParmTemplate('sepfilter'), *settings(FILTER)]),
        folder('tabs_5', 'Advanced', [
            hou.StringParmTemplate('settingspath', 'Render Settings Path', 1,
                                   default_value=('/Render/rendersettings',)),
            hou.StringParmTemplate('varspath', 'Render Vars Path', 1, default_value=('/Render/Vars/moonray',)),
            *settings(ADVANCED),
            snapshots, interval,
            hou.ToggleParmTemplate('skipexisting', 'Skip Existing Frames'),
            hou.ToggleParmTemplate('wait', 'Wait for Render to Complete')]),
    ])

    subnet = network.createNode('subnet', 'moonray')
    subnet.setParmTemplateGroup(group)
    source = subnet.indirectInputs()[0]
    aovs = subnet.createNode('DW_MOONRAY::moonrayrendervars::1', 'image_planes')
    aovs.setInput(0, source)
    aovs.parm('varsroot').set('`chs("../varspath")`')
    aovs.parm('enable_beauty').set(True)
    for name, _, _ in PLANES:
        aovs.parm('enable_' + name).setExpression('ch("../plane_%s")' % name)
    aovs.parm('custom_count').set(len(PASSES))
    for index, (name, _, expression) in enumerate(PASSES, 1):
        aovs.parm('custom_enable%d' % index).setExpression('ch("../plane_%s")' % name)
        aovs.parm('custom_name%d' % index).set(name)
        aovs.parm('custom_kind%d' % index).set('lpe')
        aovs.parm('custom_source%d' % index).set(expression)
    script = subnet.createNode('pythonscript', 'settings')
    script.setInput(0, aovs)
    script.parm('python').set('hou.pwd().parent().hdaModule().cook(hou.pwd())')
    active = subnet.createNode('configurelayer', 'active')
    active.setInput(0, script)
    active.parm('setrendersettings').set(True)
    active.parm('rendersettings').set('`chs("../settingspath")`')
    render = subnet.createNode('usdrender_rop', 'render')
    render.setInput(0, active)
    render.parm('renderer').set('HdMoonrayRendererDebugPlugin')
    render.parm('renderer').setExpression('hou.pwd().parent().hdaModule().renderer(hou.pwd().parent())',
                                          hou.exprLanguage.Python)
    render.parm('rendersettings').set('`chs("../settingspath")`')
    render.parm('outputimage').set('`chs("../picture")`')
    for inside, outside in (('trange', 'trange'), ('f1', 'f1'), ('f2', 'f2'), ('f3', 'f3'),
                            ('allframesatonce', 'allframesatonce'), ('husk_skip_existing_frames', 'skipexisting'),
                            ('husk_dotimelimit', 'dotimelimit'), ('husk_timelimit', 'timelimit'),
                            ('dosnapshot', 'dosnapshot'), ('snapshotinterval', 'snapshotinterval'),
                            ('soho_foreground', 'wait')):
        parm = render.parm(inside)
        parm.deleteAllKeyframes()
        parm.setExpression('ch("../%s")' % outside, hou.exprLanguage.Hscript)
    subnet.node('output0').setInput(0, active)
    subnet.node('output0').setDisplayFlag(True)
    subnet.layoutChildren()

    kinds = {}
    for name in SETTINGS:
        template = panel[name]
        kinds[name] = ('Bool' if isinstance(template, hou.ToggleParmTemplate) else
                       'Float' if isinstance(template, hou.FloatParmTemplate) else
                       'Int' if isinstance(template, hou.IntParmTemplate) else 'Token')
    # Build outside the source tree, as Houdini may back up the first edits.
    with TemporaryDirectory(prefix='moonray_render_') as directory:
        asset = subnet.createDigitalAsset(TYPE, str(Path(directory) / ASSET.name), description='MoonRay',
                                          min_num_inputs=0, max_num_inputs=1, create_backup=False)
        definition = asset.type().definition()
        definition.setParmTemplateGroup(group)
        definition.setIcon('ROP_usdrender')
        for section, contents in (('PythonModule', 'SETTINGS = %r\n%s' % (kinds, MODULE)), ('Help', HELP),
                                  ('Tools.shelf', TOOL), ('MessageNodes', 'settings')):
            definition.addSection(section, contents)
        definition.setExtraFileOption('PythonModule/IsPython', True)
        definition.save(str(ASSET), create_backup=False)
    print('Built', ASSET)


if __name__ == '__main__':
    build()
