# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Build the MoonRay Light Filter LOP. Run with Houdini's hython.

The settings of each filter are copied from its VOP asset, so run this again
after update_hdas.py has changed the light filters.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import hou

ROOT = Path(__file__).resolve().parents[1]
OTLS = ROOT / 'houdini/otls'
ASSET = OTLS / 'Lop::DW_MOONRAY::moonraylightfilter::1.hda'
TYPE = 'DW_MOONRAY::moonraylightfilter::1'
STATE_FILE = Path(__file__).with_name('moonray_light_filter_state.py')

FILTERS = (
    ('RodLightFilter', 'Rod'),
    ('BarnDoorLightFilter', 'Barn Door'),
    ('CookieLightFilter_v2', 'Cookie'),
    ('ColorRampLightFilter', 'Color Ramp'),
    ('DecayLightFilter', 'Decay'),
    ('IntensityLightFilter', 'Intensity'),
    ('VdbLightFilter', 'VDB'),
)

# Starting values that show a visible effect in a scene in metres
DEFAULTS = {
    'BarnDoorLightFilter_projector_focal_distance': 1.0,
    'ColorRampLightFilter_end_distance': 5.0,
    'DecayLightFilter_falloff_far': True,
    'DecayLightFilter_near_end': 1.0,
    'DecayLightFilter_far_start': 3.0,
    'DecayLightFilter_far_end': 5.0,
}

RAMPS = {
    'RodLightFilter_ramp': {'rampfloatdefault':
        '1pos ( 0 ) 1value ( 0 ) 1interp ( monotonecubic ) 2pos ( 1 ) 2value ( 1 ) 2interp ( monotonecubic )'},
    'ColorRampLightFilter_ramp': {'rampcolordefault':
        '1pos ( 0 ) 1c ( 1 1 1 ) 1interp ( linear ) 2pos ( 1 ) 2c ( 0 0 0 ) 2interp ( linear )'},
}

MENUS = {
    'BarnDoorLightFilter_projector_type': ('Perspective', 'Orthographic'),
    'BarnDoorLightFilter_pre_barn_mode': ('Black', 'White', 'Default'),
    'BarnDoorLightFilter_mode': ('Analytical', 'Physical'),
    'CookieLightFilter_v2_projector_type': ('Perspective', 'Orthographic', 'Spherical'),
    'CookieLightFilter_v2_blur_type': ('Gaussian', 'Circular'),
    'CookieLightFilter_v2_outside_projection': ('Black', 'White', 'Default'),
    'ColorRampLightFilter_mode': ('Radial', 'Directional'),
    'ColorRampLightFilter_wrap_mode': ('Extend', 'Mirror'),
    'IntensityLightFilter_light_path_selection': (
        'All Light Paths', 'All Indirect', 'Indirect, First Bounce', 'Indirect Diffuse',
        'Indirect Diffuse, First Bounce', 'Indirect Specular', 'Indirect Specular, First Bounce'),
    'VdbLightFilter_vdb_interpolation_type': ('Point', 'Box', 'Quadratic'),
    'VdbLightFilter_blur_type': ('Gaussian', 'Circular'),
}

LABELS = {
    'on': 'Enable', 'use_light_xform': 'Follow Light', 'use_xform': 'Use Own Transform',
    'projector_type': 'Projection', 'projector_focal_distance': 'Distance', 'projector_width': 'Width',
    'projector_height': 'Height', 'projector_focal': 'Focal Length',
    'projector_film_width_aperture': 'Film Width', 'projector_pixel_aspect_ratio': 'Aspect Ratio',
    'edge': 'Edge Softness', 'edge_scale_top': 'Top Edge Softness', 'edge_scale_bottom': 'Bottom Edge Softness',
    'edge_scale_left': 'Left Edge Softness', 'edge_scale_right': 'Right Edge Softness',
    'size_top': 'Open Top', 'size_bottom': 'Open Bottom', 'size_left': 'Open Left', 'size_right': 'Open Right',
    'radius': 'Corner Radius', 'density': 'Filter Strength', 'light_path_selection': 'Affects',
    'falloff_near': 'Fade In Near the Light', 'near_start': 'Dark Until', 'near_end': 'Full Brightness From',
    'falloff_far': 'Fade Out Far Away', 'far_start': 'Full Brightness Until', 'far_end': 'Dark From',
}

MODULE = '''
import hou
from pxr import Gf, Sdf, Usd, UsdGeom, UsdLux, Vt

INTERPOLATION = {
    hou.rampBasis.Constant: 0, hou.rampBasis.Linear: 1, hou.rampBasis.CatmullRom: 5,
    hou.rampBasis.MonotoneCubic: 6, hou.rampBasis.Bezier: 4, hou.rampBasis.BSpline: 4,
    hou.rampBasis.Hermite: 4,
}


def usd_time(*parms):
    if any(parm.isTimeDependent() for parm in parms):
        return Usd.TimeCode(hou.frame())
    return Usd.TimeCode.Default()


def author_ramp(inputs, ramp_parm, time):
    names = ramp_parm.parmTemplate().tags()
    ramp = ramp_parm.eval()
    if ramp.isColor():
        value_type, values = Sdf.ValueTypeNames.Color3fArray, Vt.Vec3fArray([Gf.Vec3f(*v) for v in ramp.values()])
    else:
        value_type, values = Sdf.ValueTypeNames.FloatArray, Vt.FloatArray(ramp.values())
    inputs.CreateInput(names['rampkeys_var'], Sdf.ValueTypeNames.FloatArray).Set(Vt.FloatArray(ramp.keys()), time)
    inputs.CreateInput(names['rampvalues_var'], value_type).Set(values, time)
    inputs.CreateInput(names['rampbasis_var'], Sdf.ValueTypeNames.IntArray).Set(
        Vt.IntArray([INTERPOLATION[basis] for basis in ramp.basis()]), time)


def cook(lop):
    owner = lop.parent()
    path = Sdf.Path(owner.evalParm('primpath'))
    if not path.IsAbsoluteRootOrPrimPath() or path == Sdf.Path.absoluteRootPath:
        raise hou.NodeError('Primitive Path must be an absolute USD prim path.')
    rule = hou.LopSelectionRule()
    rule.setPathPattern(owner.evalParm('lights'))
    lights = rule.expandedPaths(lop.inputs()[0]) if lop.inputs() else []

    stage = lop.editableStage()
    for parent in path.GetParentPath().GetPrefixes():
        if not stage.GetPrimAtPath(parent):
            UsdGeom.Xform.Define(stage, parent)
    light_filter = UsdLux.LightFilter.Define(stage, path)
    shader = owner.evalParm('filter')
    light_filter.CreateShaderIdAttr().Set(shader)

    transform = [owner.parmTuple(name) for name in ('xOrd', 'rOrd', 't', 'r', 's', 'scale')]
    order, rotate_order, translate, rotate, scale, uniform = [
        parms[0].evalAsString() if len(parms) == 1 and i < 2 else parms.eval()
        for i, parms in enumerate(transform)]
    matrix = hou.hmath.buildTransform(
        {'translate': translate, 'rotate': rotate, 'scale': [value * uniform[0] for value in scale]},
        transform_order=order, rotate_order=rotate_order)
    light_filter.MakeMatrixXform().Set(
        Gf.Matrix4d(*matrix.asTuple()), usd_time(*[parm for parms in transform for parm in parms]))

    inputs = light_filter.ConnectableAPI()
    prefix = shader + '_'
    for parms in owner.parmTuples():
        template = parms.parmTemplate()
        if not parms.name().startswith(prefix) or parms.isMultiParmInstance():
            continue
        time = usd_time(*parms)
        if isinstance(template, hou.RampParmTemplate):
            author_ramp(inputs, parms[0], usd_time(
                *[parm for parm in owner.parms() if parm.name().startswith(parms.name())]))
            continue
        name, value = parms.name()[len(prefix):], parms.eval()
        if isinstance(template, hou.ToggleParmTemplate):
            value_type, value = Sdf.ValueTypeNames.Bool, bool(value[0])
        elif isinstance(template, (hou.IntParmTemplate, hou.MenuParmTemplate)):
            value_type, value = Sdf.ValueTypeNames.Int, value[0]
        elif isinstance(template, hou.StringParmTemplate):
            is_file = template.stringType() == hou.stringParmType.FileReference
            value_type, value = Sdf.ValueTypeNames.Asset if is_file else Sdf.ValueTypeNames.String, value[0]
        elif len(value) == 3:
            value_type, value = Sdf.ValueTypeNames.Color3f, Gf.Vec3f(*value)
        else:
            value_type, value = Sdf.ValueTypeNames.Float, value[0]
        inputs.CreateInput(name, value_type).Set(value, time)

    for light_path in lights:
        light = UsdLux.LightAPI(stage.GetPrimAtPath(light_path))
        if not light:
            raise hou.NodeError('%s is not a light.' % light_path)
        light.CreateFiltersRel().AddTarget(path)
'''

HELP = '''MoonRay Light Filter

Adds a light filter to lights and lets you shape it in the viewport.

Choose the lights in Lights and a filter in Filter. Press Enter in the
viewport to show the outline of the filter and drag its dots. Rod, Cookie and
VDB filters have their own transform. Barn Door, Color Ramp and Decay filters
follow the light; turn off Use Light Xform (Barn Door) or turn on Use Xform
(Color Ramp) to move them freely.

Intensity changes the light for all or only for indirect light paths. It has
no outline.

Rod darkens the surfaces inside its box. It does not cast a shadow, so place
it over the surfaces to darken and not in front of the light.
'''


def parm_is_light_setting(name):
    # Shown once, as Intensity Near Distance on the light itself
    return name == 'intensity_near_distance'


def filter_templates(name):
    path = str(OTLS / ('Vop::DW_MOONRAY::%s::1.hda' % name))
    hou.hda.installFile(path)
    definition = hou.hda.definitionsInFile(path)[0]
    metadata = json.loads((OTLS.parent / 'moonray_nodes.json').read_text())[name]['parms']

    def convert(templates):
        for template in templates:
            if parm_is_light_setting(template.name()):
                continue
            if isinstance(template, hou.FolderParmTemplate):
                yield from convert(template.parmTemplates())
                continue
            tags = {key: value for key, value in template.tags().items() if key.startswith('ramp')}
            parm = template.name()
            help_text = metadata.get(parm, {}).get('help', '')
            template.setName(name + '_' + parm)
            template.setLabel(LABELS.get(parm, template.label()))
            template.setTags({**tags, **RAMPS.get(template.name(), {})})
            template.setHelp(help_text)
            if template.name() in MENUS:
                labels = MENUS[template.name()]
                default = template.defaultValue()
                default = default if isinstance(default, int) else default[0]
                template = hou.MenuParmTemplate(
                    template.name(), template.label(), [str(i) for i in range(len(labels))], labels,
                    # Named menu values start with the first one
                    default_value=default if isinstance(default, int) else 0, help=help_text)
            elif template.name() in DEFAULTS:
                value = DEFAULTS[template.name()]
                template.setDefaultValue(value if isinstance(value, bool) else (value,))
            if parm in ('texture', 'vdb_map'):
                template.setStringType(hou.stringParmType.FileReference)
            yield template

    return list(convert(definition.parmTemplateGroup().entries()))


def parm_templates():
    group = hou.ParmTemplateGroup()
    group.append(hou.StringParmTemplate('primpath', 'Primitive Path', 1, default_value=('/lights/$OS',)))
    group.append(hou.StringParmTemplate(
        'lights', 'Lights', 1, help='The lights that use this filter.',
        tags={'script_action': 'import loputils\nloputils.selectPrimsInParm(kwargs, True)',
              'script_action_icon': 'BUTTONS_reselect',
              'script_action_help': 'Select lights in the viewport or the scene graph.',
              'sidefx::usdpathtype': 'primlist'}))
    group.append(hou.StringParmTemplate(
        'filter', 'Filter', 1, default_value=(FILTERS[0][0],),
        menu_items=[name for name, _ in FILTERS], menu_labels=[label for _, label in FILTERS]))

    order = ('srt', 'str', 'rst', 'rts', 'tsr', 'trs')
    rotate_order = ('xyz', 'xzy', 'yxz', 'yzx', 'zxy', 'zyx')
    transform = [
        hou.StringParmTemplate('xOrd', 'Transform Order', 1, default_value=('srt',), menu_items=order,
                               menu_labels=[' '.join({'s': 'Scale', 'r': 'Rot', 't': 'Trans'}[i] for i in item)
                                            for item in order]),
        hou.StringParmTemplate('rOrd', 'Rotate Order', 1, default_value=('xyz',), menu_items=rotate_order,
                               menu_labels=['R' + ' R'.join(item) for item in rotate_order]),
        hou.FloatParmTemplate('t', 'Translate', 3, naming_scheme=hou.parmNamingScheme.XYZW),
        hou.FloatParmTemplate('r', 'Rotate', 3, naming_scheme=hou.parmNamingScheme.XYZW),
        hou.FloatParmTemplate('s', 'Scale', 3, default_value=(1, 1, 1), naming_scheme=hou.parmNamingScheme.XYZW),
        hou.FloatParmTemplate('scale', 'Uniform Scale', 1, default_value=(1,)),
    ]
    follows = ('{ filter == DecayLightFilter } { filter == IntensityLightFilter } '
               '{ filter == BarnDoorLightFilter BarnDoorLightFilter_use_light_xform == 1 } '
               '{ filter == ColorRampLightFilter ColorRampLightFilter_use_xform == 0 }')
    folder = hou.FolderParmTemplate('transform', 'Transform', transform, hou.folderType.Collapsible)
    folder.setConditional(hou.parmCondType.HideWhen, follows)
    group.append(folder)
    for name, label in FILTERS:
        folder = hou.FolderParmTemplate('settings_' + name, label, filter_templates(name), hou.folderType.Simple)
        folder.setConditional(hou.parmCondType.HideWhen, '{ filter != %s }' % name)
        group.append(folder)
    return group


def build():
    subnet = hou.node('/stage').createNode('subnet', 'moonraylightfilter')
    group = parm_templates()
    script = subnet.createNode('pythonscript', 'filter')
    script.setInput(0, subnet.indirectInputs()[0])
    script.parm('python').set('hou.pwd().parent().hdaModule().cook(hou.pwd())')
    subnet.node('output0').setInput(0, script)
    subnet.setParmTemplateGroup(group)
    # Build outside the source tree, as Houdini may back up the first edits.
    with TemporaryDirectory(prefix='moonray_lightfilter_') as directory:
        asset = subnet.createDigitalAsset(
            TYPE, str(Path(directory) / ASSET.name), description='MoonRay Light Filter',
            min_num_inputs=0, max_num_inputs=1, create_backup=False)
        definition = asset.type().definition()
        definition.setParmTemplateGroup(group)
        definition.setIcon('LOP_karmablockerlightfilter')
        state = STATE_FILE.read_text()
        name = next(line.split("'")[1] for line in state.splitlines() if line.startswith('STATE = '))
        register = 'import viewerstate.utils as su\nsu.%s_pystate_embedded(kwargs["type"])\n'
        tools = hou.nodeType(hou.lopNodeTypeCategory(), 'karmablockerlightfilter').definition()
        for section, contents in (
                ('PythonModule', MODULE),
                ('DefaultState', name),
                ('ViewerStateModule', state),
                ('ViewerStateName.orig', name),
                ('ViewerStateInstall', register % 'register'),
                ('ViewerStateUninstall', register % 'unregister'),
                ('Tools.shelf', tools.sections()['Tools.shelf'].contents()),
                ('Help', HELP)):
            definition.addSection(section, contents)
        for section in ('PythonModule', 'ViewerStateModule', 'ViewerStateInstall', 'ViewerStateUninstall'):
            definition.setExtraFileOption(section + '/IsPython', True)
        definition.save(str(ASSET), create_backup=False)
    print('Built', ASSET)


if __name__ == '__main__':
    build()
