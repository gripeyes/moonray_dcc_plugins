# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Build the MoonRay Weathering SOP. Run with Houdini's hython.

The node finds where water runs, dirt settles and edges wear on a mesh. It writes
the result as point masks for materials and can also move the surface.
"""
from pathlib import Path
from tempfile import TemporaryDirectory

import hou

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / 'houdini/otls/Sop::DW_MOONRAY::moonrayweathering::1.hda'
TYPE = 'DW_MOONRAY::moonrayweathering::1'
MASKS = ('runoff', 'pool', 'deposit', 'wear')

HELP = '''= MoonRay Weathering =

"""Finds where water runs, dirt settles and edges wear, and writes masks for materials."""

Connect a mesh with enough points for the detail you want. Y is up and distances are in metres.

The masks are the point attributes `weather_runoff`, `weather_pool`, `weather_deposit` and
`weather_wear`, from 0 to 1. Read them in a MoonRay material with a MtlX USD Primvar Reader
of the type float and connect it to the Mask of a DwaLayer material.

Feature Size is the size of the folds and hollows that collect dirt. Start with the width of a
small fold on the model.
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

MASK = '''float moisture = max(0, f@__water - f@__rain);
float upward = smooth(0.08, 0.74, normalize(v@N).y);
float runoff = smooth(0.14, 2.0, moisture * f@__mobile) * (1 - 0.48 * f@__cavity);
float pool = smooth(0.04, 0.92, moisture * (1 - f@__mobile)) * f@__cavity;
float deposit = upward * clamp(0.64 * f@__cavity + 0.52 * f@__shelter, 0, 1) * (1 - 0.58 * runoff);
float wear = f@__ridge * (1 - 0.68 * f@__shelter) * fit01(runoff, 0.38, 1.0);
f@weather_runoff = clamp(runoff * chf("../runoff"), 0, 1);
f@weather_pool = clamp(pool * chf("../pool"), 0, 1);
f@weather_deposit = clamp(deposit * chf("../deposit"), 0, 1);
f@weather_wear = clamp(wear * chf("../wear"), 0, 1);
if (chi("../displace")) {
    float height = 0.36 * f@weather_pool - 0.55 * f@weather_runoff + f@weather_deposit - 0.75 * f@weather_wear;
    float cap = 0.38 * f@__edge;
    @P += normalize(v@N) * clamp(clamp(height, -1, 1) * chf("../height"), -cap, cap);
}
'''

PREVIEW = '''float values[] = array(f@weather_runoff, f@weather_pool, f@weather_deposit, f@weather_wear);
v@Cd = lerp({0.07, 0.11, 0.15}, {0.89, 0.69, 0.26}, values[clamp(chi("../preview") - 1, 0, 3)]);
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
            hou.FolderParmTemplate('amounts', 'Masks', (
                number('runoff', 'Water Streaks', 1.0, 2.0, 'Strength of weather_runoff.'),
                number('pool', 'Water in Hollows', 1.0, 2.0, 'Strength of weather_pool.'),
                number('deposit', 'Dirt and Dust', 1.0, 2.0, 'Strength of weather_deposit.'),
                number('wear', 'Worn Edges', 1.0, 2.0, 'Strength of weather_wear.')), hou.folderType.Simple),
            hou.FolderParmTemplate('relief', 'Relief', (
                hou.ToggleParmTemplate('displace', 'Move the Surface', default_value=False,
                                       help='Wash out streaks, build up dirt and round worn edges.'),
                relief), hou.folderType.Simple),
            hou.MenuParmTemplate('preview', 'Show in Viewport', ('none', 'runoff', 'pool', 'deposit', 'wear'),
                                 ('Nothing', 'Water Streaks', 'Water in Hollows', 'Dirt and Dust', 'Worn Edges'),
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
    subnet.layoutChildren()

    with TemporaryDirectory() as directory:
        asset = subnet.createDigitalAsset(TYPE, str(Path(directory) / ASSET.name), description='MoonRay Weathering',
                                          min_num_inputs=1, max_num_inputs=1, create_backup=False)
        definition = asset.type().definition()
        definition.setParmTemplateGroup(parameters())
        definition.setIcon('SOP_erode')
        definition.addSection('Help', HELP)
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
