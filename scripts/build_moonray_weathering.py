# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Build the MoonRay Weathering SOP. Run with Houdini's hython.

The node finds where water runs, dirt settles, edges wear and moss or lichen grows
on a mesh, at any age. It writes the result as point masks for materials, can save
them as textures and can also move the surface.
"""
from pathlib import Path
from tempfile import TemporaryDirectory

import hou

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / 'houdini/otls/Sop::DW_MOONRAY::moonrayweathering::1.hda'
TYPE = 'DW_MOONRAY::moonrayweathering::1'
MASKS = ('runoff', 'pool', 'deposit', 'wear', 'growth')

HELP = '''= MoonRay Weathering =

"""Finds where water runs, dirt settles, edges wear and moss grows, and writes masks for materials."""

Connect a mesh with enough points for the detail you want. Y is up and distances are in metres.

The masks are the point attributes `weather_runoff`, `weather_pool`, `weather_deposit`,
`weather_wear` and `weather_growth`, from 0 to 1. Read them in a MoonRay material with a MtlX USD Primvar Reader
of the type float and connect it to the Mask of a DwaLayer material.

Feature Size is the size of the folds and hollows that collect dirt. Start with the width of a
small fold on the model.

Animate Age from 0 to 1 to weather the model over time. Streaks get longer, dirt spreads out of
the folds, edges wear down and patches of growth open one after another.

Save Textures writes the masks into image files for a model with texture coordinates. Use them
in a render with fewer points, or bring them into Substance Painter as fill layer masks. The
files hold plain numbers, so load them as raw or non-color data.
'''

# Curvature of the surface and shelter from above
SHAPE = '''vector up = {0, 1, 0};
vector n = normalize(v@N);
int adjacent[] = neighbours(0, @ptnum);
float curvature = 0, edge_length = 0;
int edges = 0;
foreach (int index; adjacent) {
    vector edge = vector(point(0, "P", index)) - @P;
    float distance = length(edge);
    if (distance > 1e-6) {
        vector other = normalize(vector(point(0, "N", index)));
        curvature += dot(other - n, edge / distance) / distance;
        edge_length += distance;
        edges++;
    }
}
float size = max(chf("../feature_size"), 1e-5);
float k = curvature / max(1, edges) * size;
f@__cavity = smooth(0.1, 1.1, -k);
f@__ridge = smooth(0.08, 0.8, k);
f@__edge = edge_length / max(1, edges);

vector contact, barycentric;
vector side = normalize(set(n.x, 0, n.z) + set(1e-5, 0, 0));
vector origin = @P + n * size * 0.03;
float shelter = intersect(0, origin, up * size * 3, contact, barycentric) >= 0;
shelter += intersect(0, origin, normalize(up + side * 0.65) * size * 3, contact, barycentric) >= 0;
f@__shelter = shelter * 0.5;
'''

# Share the water of each point between its lower neighbours
ROUTES = '''vector up = {0, 1, 0};
vector n = normalize(v@N);
vector downhill = -up + n * dot(up, n);
float grade = length(downhill);
downhill /= max(grade, 1e-6);
float size = max(chf("../feature_size"), 1e-5);
vector seed = float(chi("../seed")) * set(0.73, 1.21, 0.43);
float rainfall = smooth(0.25, 0.80, noise(@P * 0.65 / size + seed));
float exposure = (1 - 0.65 * f@__shelter) * (0.25 + 0.75 * smooth(-0.2, 0.85, dot(n, up)));
f@__rain = exposure * fit01(rainfall, 0.15, 1.0);
f@__water = f@__rain;

int adjacent[] = neighbours(0, @ptnum);
float weights[];
float sum = 0;
foreach (int index; adjacent) {
    vector edge = vector(point(0, "P", index)) - @P;
    float distance = length(edge);
    float weight = 0;
    if (distance > 1e-6 && dot(edge, up) < -1e-6) {
        vector direction = edge / distance;
        float cavity = point(0, "__cavity", index);
        weight = pow(max(0, dot(direction, downhill)), 6) * max(0, -dot(direction, up)) * (1 + 1.4 * cavity);
    }
    append(weights, weight);
    sum += weight;
}
float mobility = fit01(smooth(0.01, 0.40, grade), 0.20, 0.88) * (1 - 0.54 * f@__cavity);
if (sum > 1e-6) {
    for (int i = 0; i < len(weights); ++i)
        weights[i] *= mobility / sum;
}
i[]@__neighbours = adjacent;
f[]@__weights = weights;
f@__mobile = sum > 1e-6 ? mobility : 0;
'''

FLOW = '''float water = f@__rain;
foreach (int other; i[]@__neighbours) {
    int adjacent[] = point(0, "__neighbours", other);
    int slot = find(adjacent, @ptnum);
    if (slot >= 0) {
        float weights[] = point(0, "__weights", other);
        water += float(point(0, "__water", other)) * weights[slot];
    }
}
f@__water = water;
'''

# Age lets the strongest places show first and reaches the full mask at 1
MASK = '''float age = clamp(chf("../age"), 0, 1);
float moisture = max(0, f@__water - f@__rain) * age;
float upward = smooth(0.08, 0.74, normalize(v@N).y);
float runoff = smooth(0.14, 2.0, moisture * f@__mobile) * (1 - 0.48 * f@__cavity);
float pool = smooth(0.04, 0.92, moisture * (1 - f@__mobile)) * f@__cavity;
float deposit = upward * clamp(0.64 * f@__cavity + 0.52 * f@__shelter, 0, 1) * (1 - 0.58 * runoff);
float wear = f@__ridge * (1 - 0.68 * f@__shelter) * fit01(runoff, 0.38, 1.0);
if (age < 1) {
    float late = 0.4 * (1 - age);
    deposit = max(0, deposit - late) * sqrt(age);
    wear = max(0, wear - late) * sqrt(age);
}
f@weather_runoff = clamp(runoff * chf("../runoff"), 0, 1);
f@weather_pool = clamp(pool * chf("../pool"), 0, 1);
f@weather_deposit = clamp(deposit * chf("../deposit"), 0, 1);
f@weather_wear = clamp(wear * chf("../wear"), 0, 1);
// Where growth likes to be: damp or sheltered, never on worn edges
float damp = smooth(0.1, 1.4, max(0, f@__water - f@__rain));
f@__damp = clamp(0.15 + 0.6 * damp + 0.35 * f@__cavity + 0.3 * f@__shelter, 0, 1) * (1 - 0.8 * f@__ridge)
    * fit01(smooth(-0.4, 0.3, normalize(v@N).y), 0.25, 1);
if (chi("../displace")) {
    float height = 0.36 * f@weather_pool - 0.55 * f@weather_runoff + f@weather_deposit - 0.75 * f@weather_wear;
    float cap = 0.38 * f@__edge;
    @P += normalize(v@N) * clamp(clamp(height, -1, 1) * chf("../height"), -cap, cap);
}
'''

# Each patch starts at its own time and spreads faster where it is damp
GROWTH = '''float age = clamp(chf("../age"), 0, 1);
float size = max(chf("../patch_size"), 1e-5);
int patches[] = pcfind(1, "P", @P, size * 1.5, 64);
vector n = normalize(v@N);
float growth = 0;
vector ragged = @P / size;
float edge = 0.30 * (noise(ragged * 3) - 0.5) + 0.22 * (noise(ragged * 9) - 0.5) + 0.12 * (noise(ragged * 25) - 0.5);
foreach (int patch; patches) {
    vector other = point(1, "N", patch);
    if (dot(n, normalize(other)) < -0.2) continue;
    float random = rand(patch + 0.37 * chi("../seed"));
    float birth = 0.7 * random * random;
    float reach = clamp((age - birth) / 0.6, 0, 1) * lerp(0.45, 1.0, rand(patch * 7.31 + 2));
    if (reach <= 0) continue;
    float distance = length(vector(point(1, "P", patch)) - @P) / size;
    // Old patches thin out in the middle like lichen
    float inside = reach * lerp(0.55, 1.15, f@__damp) - distance * (1 + edge) - 0.4 * edge * reach;
    float body = smooth(0, 0.10, inside) * lerp(1, 0.72, smooth(0.45, 0.9, inside));
    growth = max(growth, body);
}
f@weather_growth = clamp(growth * smooth(0.12, 0.35, f@__damp) * chf("../growth"), 0, 1);
'''

# Texture space copy of the mesh. Every corner is its own point.
FLATTEN = '''v@P = set(v@uv.x, v@uv.y, 0);'''

# One mask over one tile. The nearest surface also fills the gaps between the
# pieces, so no background color bleeds in at the seams.
TEXEL = '''int prim;
vector where;
xyzdist(1, set(@P.x, @P.y, 0), prim, where);
f@density = primuv(1, chs("../texture_mask"), prim, where);'''

SAVE = '''"""Write the masks into image files."""
import os
import hou

MASKS = %r


def save(node):
    import numpy
    import OpenImageIO
    flat = node.node('flat')
    mesh = flat.geometry()
    if mesh is None or not mesh.intrinsicValue('primitivecount'):
        raise hou.NodeError('Connect a mesh first.')
    if node.geometry().findVertexAttrib('uv') is None and node.geometry().findPointAttrib('uv') is None:
        raise hou.NodeError('The mesh has no texture coordinates. Add a UV Unwrap before this node.')
    pattern = node.parm('texture_file').unexpandedString()
    if '<mask>' not in pattern:
        raise hou.NodeError('Put <mask> into the file name, each mask gets its own file.')
    corners = numpy.frombuffer(mesh.pointFloatAttribValuesAsString('P'), numpy.float32).reshape(-1, 3)
    centers = numpy.array([prim.boundingBox().center() for prim in mesh.prims()]) if len(mesh.prims()) < 20000 else corners
    inside = (centers[:, 0] >= 0) & (centers[:, 0] < 10) & (centers[:, 1] >= 0) & (centers[:, 1] < 10)
    tiles = sorted({(int(u), int(v)) for u, v, _ in numpy.unique(numpy.floor(centers[inside]), axis=0)})
    if not tiles:
        raise hou.NodeError('The texture coordinates are outside of the tiles 1001 to 1100.')
    if len(tiles) > 1 and '<UDIM>' not in pattern:
        raise hou.NodeError('This mesh uses several texture tiles. Put <UDIM> into the file name.')
    size = int(node.parm('texture_size').evalAsString())
    written = []
    with hou.InterruptableOperation('Saving weathering textures', open_interrupt_dialog=hou.isUIAvailable()) as progress:
        for count, (u, v) in enumerate(tiles):
            node.parmTuple('texture_tile').set((u, v))
            for index, mask in enumerate(MASKS):
                progress.updateProgress((count * len(MASKS) + index) / (len(tiles) * len(MASKS)))
                node.parm('texture_mask').set('weather_' + mask)
                voxels = node.node('texels').geometry().prims()[0].allVoxelsAsString()
                # Rows run upwards in the volume and downwards in the file
                image = numpy.frombuffer(voxels, numpy.float32).reshape(size, size)[::-1]
                path = hou.text.expandString(pattern.replace('<mask>', mask).replace('<UDIM>', str(1001 + u + 10 * v)))
                os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
                spec = OpenImageIO.ImageSpec(size, size, 3, 'half')
                spec.attribute('compression', 'zip')
                spec.attribute('oiio:ColorSpace', 'raw')
                output = OpenImageIO.ImageOutput.create(path)
                if output is None or not output.open(path, spec):
                    raise hou.NodeError('Could not write ' + path)
                done = output.write_image(numpy.ascontiguousarray(numpy.repeat(image[:, :, None], 3, 2)))
                output.close()
                if not done:
                    raise hou.NodeError('Could not write ' + path)
                written.append(path)
    return written


def button(node):
    try:
        written = save(node)
    except hou.OperationInterrupted:
        return
    except hou.Error as error:
        message = error.instanceMessage() or str(error)
        if hou.isUIAvailable():
            hou.ui.displayMessage(message, severity=hou.severityType.Error, title='MoonRay Weathering')
            return
        raise
    if hou.isUIAvailable():
        hou.ui.setStatusMessage('Saved %%d textures next to %%s' %% (len(written), written[0]))
    return written
''' % (MASKS,)

PREVIEW = '''float values[] = array(f@weather_runoff, f@weather_pool, f@weather_deposit, f@weather_wear, f@weather_growth);
v@Cd = lerp({0.07, 0.11, 0.15}, {0.89, 0.69, 0.26}, values[clamp(chi("../preview") - 1, 0, 4)]);
'''


def parameters():
    def number(name, label, default, highest, text, strict=False):
        return hou.FloatParmTemplate(name, label, 1, default_value=(default,), min=0.0, max=highest,
                                     min_is_strict=True, max_is_strict=strict, help=text)

    relief = number('height', 'Relief Height', 0.001, 0.01, 'The furthest any point moves, in metres.')
    relief.setConditional(hou.parmCondType.HideWhen, '{ displace == 0 }')
    group = hou.ParmTemplateGroup()
    for template in (
            number('feature_size', 'Feature Size', 0.025, 0.5,
                   'Size of the folds and hollows that collect water and dirt, in metres.'),
            hou.IntParmTemplate('steps', 'Flow Length', 1, default_value=(12,), min=0, max=60, min_is_strict=True,
                                max_is_strict=True, help='How many points far the water runs down. Longer streaks take longer.'),
            hou.IntParmTemplate('seed', 'Seed', 1, default_value=(17,), min=0, max=1000),
            number('age', 'Age', 1.0, 1.0, 'How far the weathering has come. Animate it from 0 to 1 to weather over time.', True),
            hou.FolderParmTemplate('amounts', 'Masks', (
                number('runoff', 'Water Streaks', 1.0, 2.0, 'Strength of weather_runoff.'),
                number('pool', 'Water in Hollows', 1.0, 2.0, 'Strength of weather_pool.'),
                number('deposit', 'Dirt and Dust', 1.0, 2.0, 'Strength of weather_deposit.'),
                number('wear', 'Worn Edges', 1.0, 2.0, 'Strength of weather_wear.'),
                number('growth', 'Moss and Lichen', 1.0, 2.0, 'Strength of weather_growth.'),
                hou.IntParmTemplate('patches', 'Patches', 1, default_value=(60,), min=0, max=500, min_is_strict=True,
                                    help='How many patches of growth there are when the age is 1.'),
                number('patch_size', 'Patch Size', 0.06, 0.5, 'Radius of a full grown patch, in metres.')),
                hou.folderType.Simple),
            hou.FolderParmTemplate('relief', 'Relief', (
                hou.ToggleParmTemplate('displace', 'Move the Surface', default_value=False,
                                       help='Wash out streaks, build up dirt and round worn edges.'),
                relief), hou.folderType.Simple),
            hou.FolderParmTemplate('textures', 'Textures', (
                hou.StringParmTemplate('texture_file', 'File', 1, default_value=('$HIP/tex/$OS_<mask>.<UDIM>.exr',),
                                       string_type=hou.stringParmType.FileReference, file_type=hou.fileType.Image,
                                       help='<mask> becomes the name of the mask and <UDIM> the number of the tile.'),
                hou.StringParmTemplate('texture_size', 'Size', 1, default_value=('2048',),
                                       menu_items=('512', '1024', '2048', '4096', '8192'),
                                       menu_labels=('512', '1024', '2048', '4096', '8192'),
                                       help='Width and height of each file in pixels.'),
                hou.ButtonParmTemplate('texture_save', 'Save Textures',
                                       script_callback='hou.phm().button(kwargs["node"])',
                                       script_callback_language=hou.scriptLanguage.Python,
                                       help='Writes all masks at the current age. The mesh needs texture coordinates.'),
                hou.IntParmTemplate('texture_tile', 'Tile', 2, default_value=(0, 0), is_hidden=True),
                hou.StringParmTemplate('texture_mask', 'Mask', 1, default_value=('weather_runoff',), is_hidden=True)),
                hou.folderType.Simple),
            hou.MenuParmTemplate('preview', 'Show in Viewport', ('none', 'runoff', 'pool', 'deposit', 'wear', 'growth'),
                                 ('Nothing', 'Water Streaks', 'Water in Hollows', 'Dirt and Dust', 'Worn Edges',
                                  'Moss and Lichen'),
                                 help='Writes a mask into the color Cd. Set it back to Nothing before rendering.')):
        group.append(template)
    return group


def wrangle(parent, name, code, source):
    node = parent.createNode('attribwrangle', name)
    node.setInput(0, source)
    node.parm('class').set('point')
    node.parm('snippet').set(code)
    node.parm('vex_updatenmls').set(False)
    return node


def build():
    container = hou.node('/obj').createNode('geo', 'build')
    subnet = container.createNode('subnet', 'moonrayweathering')
    subnet.setParmTemplateGroup(parameters())
    mesh = subnet.indirectInputs()[0]
    normal = subnet.createNode('normal', 'point_normals')
    normal.setInput(0, mesh)
    normal.parm('type').set(0)
    routes = wrangle(subnet, 'routes', ROUTES, wrangle(subnet, 'shape', SHAPE, normal))
    begin = subnet.createNode('block_begin', 'flow_begin')
    begin.setInput(0, routes)
    begin.parm('method').set('feedback')
    begin.parm('blockpath').set('../flow_end')
    flow = wrangle(subnet, 'flow', FLOW, begin)
    end = subnet.createNode('block_end', 'flow_end')
    end.setInput(0, flow)
    end.parm('itermethod').set('count')
    end.parm('method').set('feedback')
    end.parm('iterations').setExpression('ch("../steps")')
    end.parm('blockpath').set('../flow_begin')
    end.parm('templatepath').set('../flow_begin')
    masks = wrangle(subnet, 'masks', MASK, end)
    seeds = subnet.createNode('scatter::2.0', 'patch_seeds')
    seeds.setInput(0, masks)
    for name, value in (('usedensityattrib', True), ('densityattrib', '__damp'), ('relaxpoints', False),
                        ('randomizeorder', True)):
        seeds.parm(name).set(value)
    seeds.parm('npts').setExpression('ch("../patches")')
    seeds.parm('seed').setExpression('ch("../seed")')
    grown = wrangle(subnet, 'growth', GROWTH, masks)
    grown.setInput(1, seeds)
    masks = grown

    # Keep the incoming mesh, its own normals included, and copy only the results onto it
    copy = subnet.createNode('attribcopy', 'copy_results')
    copy.setInput(0, mesh)
    copy.setInput(1, masks)
    copy.parm('attribname').set(' '.join('weather_' + mask for mask in MASKS))
    copy.parm('copyp').set(False) if copy.parm('copyp') else None
    moved = subnet.createNode('attribcopy', 'copy_position')
    moved.setInput(0, copy)
    moved.setInput(1, masks)
    moved.parm('attribname').set('P')
    updated = subnet.createNode('normal', 'moved_normals')
    updated.setInput(0, moved)
    updated.parm('type').set(0)
    choose = subnet.createNode('switch', 'move_surface')
    choose.setInput(0, copy)
    choose.setInput(1, updated)
    choose.parm('input').setExpression('ch("../displace")')
    show = subnet.createNode('switch', 'show_mask')
    show.setInput(0, choose)
    show.setInput(1, wrangle(subnet, 'preview', PREVIEW, choose))
    show.parm('input').setExpression('ch("../preview") > 0')
    output = subnet.createNode('output', 'output0')
    output.setInput(0, show)
    output.setDisplayFlag(True)
    output.setRenderFlag(True)

    # Only cooked by the Save Textures button
    corners = subnet.createNode('attribpromote', 'uv_corners')
    corners.setInput(0, choose)
    corners.parm('inname').set('uv')
    corners.parm('inclass').set('point')
    corners.parm('outclass').set('vertex')
    apart = subnet.createNode('splitpoints', 'apart')
    apart.setInput(0, corners)
    back = subnet.createNode('attribpromote', 'uv_points')
    back.setInput(0, apart)
    back.parm('inname').set('uv')
    back.parm('inclass').set('vertex')
    back.parm('outclass').set('point')
    flat = wrangle(subnet, 'flat', FLATTEN, back)
    tile = subnet.createNode('volume', 'tile')
    tile.parm('name').set('density')
    tile.parm('uniformsamples').set('nonsquare')
    for name, value in (('divsx', 'ch("../texture_size")'), ('divsy', 'ch("../texture_size")'), ('divsz', '1'),
                        ('sizex', '1'), ('sizey', '1'), ('sizez', '1'),
                        ('tx', 'ch("../texture_tilex") + 0.5'), ('ty', 'ch("../texture_tiley") + 0.5'), ('tz', '0')):
        tile.parm(name).setExpression(value)
    texels = subnet.createNode('volumewrangle', 'texels')
    texels.setInput(0, tile)
    texels.setInput(1, flat)
    texels.parm('snippet').set(TEXEL)
    subnet.layoutChildren()

    with TemporaryDirectory() as directory:
        asset = subnet.createDigitalAsset(TYPE, str(Path(directory) / ASSET.name), description='MoonRay Weathering',
                                          min_num_inputs=1, max_num_inputs=1, create_backup=False)
        definition = asset.type().definition()
        definition.setParmTemplateGroup(parameters())
        definition.setIcon('SOP_erode')
        definition.addSection('Help', HELP)
        definition.addSection('PythonModule', SAVE)
        definition.setExtraFileOption('PythonModule/IsPython', True)
        definition.addSection('Tools.shelf', '''<?xml version="1.0" encoding="UTF-8"?>
<shelfDocument>
  <tool name="$HDA_DEFAULT_TOOL" label="$HDA_LABEL" icon="$HDA_ICON">
    <toolMenuContext name="viewer"><contextNetType>SOP</contextNetType></toolMenuContext>
    <toolMenuContext name="network"><contextOpType>$HDA_TABLE_AND_NAME</contextOpType></toolMenuContext>
    <toolSubmenu>MoonRay</toolSubmenu>
    <script scriptType="python"><![CDATA[import soptoolutils
soptoolutils.genericTool(kwargs, '$HDA_NAME')]]></script>
  </tool>
</shelfDocument>
''')
        options = definition.options()
        options.setLockContents(True)
        definition.setOptions(options)
        definition.save(str(ASSET), asset)
    print('Built', ASSET)


if __name__ == '__main__':
    build()
