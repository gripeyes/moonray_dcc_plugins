# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Build the MoonRay Atmosphere LOP. Run with Houdini's hython."""
from pathlib import Path
from tempfile import TemporaryDirectory

import hou

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / 'houdini/otls/Lop::DW_MOONRAY::moonrayatmosphere::1.hda'
TYPE = 'DW_MOONRAY::moonrayatmosphere::1'

MODULE = '''
import hou
from pxr import Gf, Sdf, Usd, UsdGeom, UsdShade, Vt

MAX_VOXELS = 4.0e6


def usd_time(*parms):
    if any(parm.isTimeDependent() for parm in parms):
        return Usd.TimeCode(hou.frame())
    return Usd.TimeCode.Default()


def cook(lop):
    owner = lop.parent()
    path = Sdf.Path(owner.evalParm('primpath'))
    if not path.IsAbsoluteRootOrPrimPath() or path == Sdf.Path.absoluteRootPath:
        raise hou.NodeError('Primitive Path must be an absolute USD prim path.')
    stage = lop.editableStage()
    for parent in path.GetParentPath().GetPrefixes():
        if not stage.GetPrimAtPath(parent):
            UsdGeom.Xform.Define(stage, parent)

    box = UsdGeom.Cube.Define(stage, path)
    box.CreateSizeAttr(1.0)
    box.CreateExtentAttr(Vt.Vec3fArray([Gf.Vec3f(-0.5), Gf.Vec3f(0.5)]))
    names = ('xOrd', 'rOrd', 't', 'r', 's', 'scale')
    transform = [parm for name in names for parm in owner.parmTuple(name)]
    size = [value * owner.evalParm('scale') for value in owner.evalParmTuple('s')]
    matrix = hou.hmath.buildTransform(
        {'translate': owner.evalParmTuple('t'), 'rotate': owner.evalParmTuple('r'), 'scale': size},
        transform_order=owner.evalParm('xOrd'), rotate_order=owner.evalParm('rOrd'))
    box.MakeMatrixXform().Set(Gf.Matrix4d(*matrix.asTuple()), usd_time(*transform))
    # Other viewport renderers show the box as a faint tint. MoonRay ignores this.
    box.CreateDisplayOpacityPrimvar(UsdGeom.Tokens.constant).Set([owner.evalParm('viewopacity')])
    box.CreateDisplayColorPrimvar(UsdGeom.Tokens.constant).Set([Gf.Vec3f(*owner.evalParmTuple('color'))])

    material = UsdShade.Material.Define(stage, path.AppendChild('material'))
    shader = UsdShade.Shader.Define(stage, material.GetPath().AppendChild('fog'))
    shader.CreateIdAttr('BaseVolume')
    material.CreateOutput('moonray:volume', Sdf.ValueTypeNames.Token).ConnectToSource(
        shader.CreateOutput('out', Sdf.ValueTypeNames.Token))
    UsdShade.MaterialBindingAPI.Apply(box.GetPrim()).Bind(material)

    def put(target, name, value_type, value, *parms):
        target.CreateInput(name, value_type).Set(value, usd_time(*[p for name in parms for p in owner.parmTuple(name)]))

    types = Sdf.ValueTypeNames
    # 5 percent of the light is left after the visibility distance
    put(shader, 'attenuation_factor', types.Float, 3.0 / max(owner.evalParm('visibility'), 1e-6), 'visibility')
    put(shader, 'diffuse_color', types.Color3f, Gf.Vec3f(*owner.evalParmTuple('color')), 'color')
    put(shader, 'anisotropy', types.Float, owner.evalParm('direction'), 'direction')
    put(shader, 'emission_color', types.Color3f, Gf.Vec3f(*owner.evalParmTuple('glowcolor')), 'glowcolor')
    # Thick fog gets as bright as Glow, whatever the visibility
    put(shader, 'emission_intensity', types.Float, 3.0 * owner.evalParm('glow') / max(owner.evalParm('visibility'), 1e-6),
        'glow', 'visibility')
    if not owner.evalParm('noise') or owner.evalParm('noiseamount') <= 0.0:
        return

    noise = UsdShade.Shader.Define(stage, material.GetPath().AppendChild('noise'))
    noise.CreateIdAttr('NoiseMap_v2')
    amount = owner.evalParm('noiseamount')
    feature = max(owner.evalParm('noisesize'), 1e-6)
    # Gray noise between two values with an average near 1, so Visibility keeps its meaning
    put(noise, 'color_A', types.Color3f, Gf.Vec3f(1.0 - amount), 'noiseamount')
    put(noise, 'color_B', types.Color3f, Gf.Vec3f(1.0 + amount), 'noiseamount')
    put(noise, 'use_smoothstep', types.Bool, True)
    put(noise, 'smoothstep', types.Float2, Gf.Vec2f(0.3, 0.7))
    put(noise, 'space', types.Token, 'world')
    put(noise, 'frequency_multiplier', types.Float, 1.0 / feature, 'noisesize')
    put(noise, 'max_level', types.Float, float(owner.evalParm('noisedetail')), 'noisedetail')
    put(noise, 'seed', types.Int, owner.evalParm('noiseseed'), 'noiseseed')
    put(noise, 'translation', types.Vector3f, Gf.Vec3f(*owner.evalParmTuple('noiseoffset')), 'noiseoffset')
    # Turned, so that the cells of the noise do not line up with the box and the camera
    put(noise, 'rotation', types.Vector3f, Gf.Vec3f(31.0, 17.0, 43.0))
    shader.CreateInput('attenuation_color', types.Color3f).ConnectToSource(
        noise.CreateOutput('out', types.Color3f))
    volume = abs(size[0] * size[1] * size[2])
    voxel = max(feature / 8.0, (volume / MAX_VOXELS) ** (1.0 / 3.0), 1e-6)
    put(shader, 'bake_resolution_mode', types.Token, 'voxel size')
    put(shader, 'bake_voxel_size', types.Float, voxel, 's', 'scale', 'noisesize')


def fit(node):
    """Put the box around everything that comes in, cameras included."""
    source = node.inputs()[0] if node.inputs() else None
    if source is None:
        raise hou.NodeError('Connect a scene first.')
    stage = source.stage()
    time = Usd.TimeCode(hou.frame())
    cache = UsdGeom.BBoxCache(time, [UsdGeom.Tokens.default_, UsdGeom.Tokens.render])
    bounds = cache.ComputeWorldBound(stage.GetPseudoRoot()).ComputeAlignedRange()
    for prim in stage.Traverse():
        if prim.IsA(UsdGeom.Camera):
            bounds.UnionWith(UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(time).ExtractTranslation())
    if bounds.IsEmpty():
        raise hou.NodeError('The scene has no geometry to fit.')
    size = bounds.GetSize()
    margin = 0.05 * max(size)
    with hou.undos.group('Fit MoonRay Atmosphere'):
        node.parmTuple('r').set((0, 0, 0))
        node.parm('scale').set(1)
        node.parmTuple('t').set(tuple(bounds.GetMidpoint()))
        node.parmTuple('s').set([value + 2.0 * margin for value in size])
'''

STATE = '''
import hou
import viewerstate.utils as su


class State(object):
    def __init__(self, state_name, scene_viewer):
        self.state_name = state_name
        self.scene_viewer = scene_viewer


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate('moonray_lop_atmosphere', 'MoonRay Atmosphere', hou.lopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon('SOP_volume')
    template.bindHandleStatic('lopxform', 'Transform', [
        ('xOrd', 'trs_order'), ('rOrd', 'xyz_order'), ('scale', 'uniform_scale'),
        ('tx', 'tx'), ('ty', 'ty'), ('tz', 'tz'), ('rx', 'rx'), ('ry', 'ry'), ('rz', 'rz'),
        ('sx', 'sx'), ('sy', 'sy'), ('sz', 'sz')])
    return template
'''

SHELF = '''<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument>
  <tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">
    <toolMenuContext name="viewer"><contextNetType>LOP</contextNetType></toolMenuContext>
    <toolMenuContext name="network"><contextOpType>$HDA_TABLE_AND_NAME</contextOpType></toolMenuContext>
    <toolSubmenu>MoonRay</toolSubmenu>
    <script scriptType="python"><![CDATA[import loptoolutils
loptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script>
  </tool>
</shelfDocument>
'''

HELP = '''MoonRay Atmosphere

Fills a box with even fog, for haze, depth and light beams.

Visibility is the main control: after that distance 5 percent of what is behind
the fog is left. Fit to Scene puts the box around the scene and its cameras.

Even fog is the cheapest volume in MoonRay. Turn on Noise for uneven fog; it
costs more memory and time. For smoke from a simulation use a Volume LOP.
'''


def parm_templates():
    f3 = hou.parmNamingScheme.XYZW
    rgb = dict(naming_scheme=hou.parmNamingScheme.RGBA, look=hou.parmLook.ColorSquare)
    order = ('srt', 'str', 'rst', 'rts', 'tsr', 'trs')
    rotate = ('xyz', 'xzy', 'yxz', 'yzx', 'zxy', 'zyx')
    group = hou.ParmTemplateGroup()
    group.append(hou.StringParmTemplate('primpath', 'Primitive Path', 1, default_value=('/atmosphere/$OS',)))
    group.append(hou.FolderParmTemplate('fog', 'Fog', (
        hou.FloatParmTemplate('visibility', 'Visibility', 1, default_value=(50,), min=1, max=200, min_is_strict=False,
                              help='Distance in scene units after which 5 percent of the view is left. '
                                   'A smaller value makes thicker fog.'),
        hou.FloatParmTemplate('color', 'Color', 3, default_value=(1, 1, 1), min=0, max=1,
                              help='Color of the light that the fog scatters. Dark values make smoke.', **rgb),
        hou.FloatParmTemplate('direction', 'Scatter Direction', 1, default_value=(0.3,), min=-0.95, max=0.95,
                              min_is_strict=True, max_is_strict=True,
                              help='0 scatters evenly. Positive values brighten the fog towards lights, '
                                   'negative values away from them.'),
        hou.FloatParmTemplate('glow', 'Glow', 1, default_value=(0,), min=0, max=1,
                              help='Light that the fog gives off by itself: the brightness that thick fog reaches.'),
        hou.FloatParmTemplate('glowcolor', 'Glow Color', 3, default_value=(1, 1, 1), min=0, max=1,
                              disable_when='{ glow == 0 }', **rgb),
    ), hou.folderType.Simple))
    fit = hou.ButtonParmTemplate('fit', 'Fit to Scene', help='Put the box around the scene and its cameras.')
    fit.setScriptCallback('hou.phm().fit(kwargs["node"])')
    fit.setScriptCallbackLanguage(hou.scriptLanguage.Python)
    group.append(hou.FolderParmTemplate('box', 'Box', (
        fit,
        hou.StringParmTemplate('xOrd', 'Transform Order', 1, default_value=('srt',), menu_items=order,
                               menu_labels=[' '.join({'s': 'Scale', 'r': 'Rot', 't': 'Trans'}[i] for i in item)
                                            for item in order], is_hidden=True),
        hou.StringParmTemplate('rOrd', 'Rotate Order', 1, default_value=('xyz',), menu_items=rotate,
                               menu_labels=['R' + ' R'.join(item) for item in rotate], is_hidden=True),
        hou.FloatParmTemplate('t', 'Center', 3, default_value=(0, 5, 0), naming_scheme=f3),
        hou.FloatParmTemplate('r', 'Rotate', 3, naming_scheme=f3),
        hou.FloatParmTemplate('s', 'Size', 3, default_value=(30, 10, 30), naming_scheme=f3),
        hou.FloatParmTemplate('scale', 'Uniform Scale', 1, default_value=(1,)),
        hou.FloatParmTemplate('viewopacity', 'Viewport Opacity', 1, default_value=(0.08,), min=0, max=1,
                              help='How strongly other viewport renderers show the box. MoonRay ignores this.'),
    ), hou.folderType.Simple))
    off = '{ noise == 0 }'
    group.append(hou.FolderParmTemplate('noise_folder', 'Noise', (
        hou.ToggleParmTemplate('noise', 'Noise', False,
                               help='Make the fog uneven. This takes more memory and time than even fog.'),
        hou.FloatParmTemplate('noiseamount', 'Amount', 1, default_value=(0.7,), min=0, max=1, min_is_strict=True,
                              max_is_strict=True, disable_when=off),
        hou.FloatParmTemplate('noisesize', 'Size', 1, default_value=(4,), min=0.1, max=20, disable_when=off,
                              help='Size of the largest clouds in scene units.'),
        hou.IntParmTemplate('noisedetail', 'Detail', 1, default_value=(3,), min=1, max=6, min_is_strict=True,
                            disable_when=off),
        hou.FloatParmTemplate('noiseoffset', 'Offset', 3, naming_scheme=f3, disable_when=off,
                              help='Animate this to let the fog drift.'),
        hou.IntParmTemplate('noiseseed', 'Seed', 1, default_value=(0,), min=0, max=100, disable_when=off),
    ), hou.folderType.Simple))
    return group


def build():
    subnet = hou.node('/stage').createNode('subnet', 'moonrayatmosphere')
    group = parm_templates()
    script = subnet.createNode('pythonscript', 'atmosphere')
    script.setInput(0, subnet.indirectInputs()[0])
    script.parm('python').set('hou.pwd().parent().hdaModule().cook(hou.pwd())')
    subnet.node('output0').setInput(0, script)
    subnet.setParmTemplateGroup(group)
    # Build outside the source tree, as Houdini may back up the first edits.
    with TemporaryDirectory(prefix='moonray_atmosphere_') as directory:
        asset = subnet.createDigitalAsset(
            TYPE, str(Path(directory) / ASSET.name), description='MoonRay Atmosphere',
            min_num_inputs=0, max_num_inputs=1, create_backup=False)
        definition = asset.type().definition()
        definition.setParmTemplateGroup(group)
        definition.setIcon('SOP_volume')
        name = 'moonray_lop_atmosphere'
        register = 'import viewerstate.utils as su\nsu.%s_pystate_embedded(kwargs["type"])\n'
        for section, contents in (
                ('PythonModule', MODULE), ('DefaultState', name), ('ViewerStateModule', STATE),
                ('ViewerStateName.orig', name), ('ViewerStateInstall', register % 'register'),
                ('ViewerStateUninstall', register % 'unregister'), ('Tools.shelf', SHELF), ('Help', HELP)):
            definition.addSection(section, contents)
        for section in ('PythonModule', 'ViewerStateModule', 'ViewerStateInstall', 'ViewerStateUninstall'):
            definition.setExtraFileOption(section + '/IsPython', True)
        definition.save(str(ASSET), create_backup=False)
    print('Built', ASSET)


if __name__ == '__main__':
    build()
