# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Stack painted material layers from a texture export.

Files are matched by name, with or without UDIMs:

    <anything>_Layer<number>_<name>_<channel>.<udim>.<extension>
    Face_Layer01_Yellow_Mask.1001.tx

A layer needs a Mask. Color, Roughness and Metalness are optional and start as
plain values otherwise. Higher numbers lie on top. Running build() again finds
the layers that exist, updates their files and keeps their other settings.
"""
import pathlib
import re

_FILE = re.compile(r'(?P<prefix>.*?)_?Layer(?P<number>\d+)_(?P<name>[A-Za-z0-9_-]+?)_'
                   r'(?P<channel>Mask|Color|BaseColor|Roughness|Metalness|Metallic)'
                   r'(?:[._](?P<udim>1\d{3}))?\.(?P<extension>tx|exr|tif|tiff|png)', re.IGNORECASE)
_CHANNELS = {'mask': 'mask', 'color': 'albedo', 'basecolor': 'albedo', 'roughness': 'roughness',
             'metalness': 'metallic', 'metallic': 'metallic'}
_PREFERENCE = ('tx', 'exr', 'tif', 'tiff', 'png')


def texture_sets(folder):
    """The names in front of the layer numbers, one per texture set."""
    matches = (_FILE.fullmatch(path.name) for path in pathlib.Path(folder).iterdir())
    return sorted({match['prefix'] for match in matches if match})


def find_layers(folder, prefix=None):
    """Return [(number, name, {input: path})] from the lowest to the highest layer."""
    found = {}
    for path in sorted(pathlib.Path(folder).iterdir()):
        match = _FILE.fullmatch(path.name)
        if not match or prefix is not None and match['prefix'] != prefix:
            continue
        pattern = path.name
        if match['udim']:
            start, end = match.span('udim')
            pattern = path.name[:start] + '<UDIM>' + path.name[end:]
        key = (match['prefix'], int(match['number']))
        name, channels = found.setdefault(key, (match['name'], {}))
        if name != match['name']:
            raise ValueError('Layer %d is called both %s and %s.' % (key[1], name, match['name']))
        rank = _PREFERENCE.index(match['extension'].lower())
        channel = _CHANNELS[match['channel'].lower()]
        if channel not in channels or rank < channels[channel][0]:
            channels[channel] = (rank, str(path.with_name(pattern)))
    prefixes = {key[0] for key in found}
    if len(prefixes) > 1:
        raise ValueError('Choose one texture set: ' + ', '.join(sorted(prefixes)))
    layers = []
    for (_, number), (name, channels) in sorted(found.items()):
        if 'mask' not in channels:
            raise ValueError('Layer %d (%s) has no Mask.' % (number, name))
        for _, path in channels.values():
            if path.lower().endswith('.png'):
                raise ValueError('MoonRay cannot read PNG files. Convert to .tx first: ' + path)
        layers.append((number, name, {channel: path for channel, (_, path) in channels.items()}))
    return layers


def _connect(node, name, source):
    node.setInput(node.inputNames().index(name), source, 0)


def _create(builder, kind, name):
    return builder.createNode('Vop::DW_MOONRAY::%s::1' % kind, name, exact_type_name=True)


def _color_space(builder):
    """The color space of the textures that the material already has."""
    for node in builder.children():
        if '::ImageMap::' not in node.type().name():
            continue
        if any(item.outputNode().inputNames()[item.inputIndex()] == 'albedo'
               for item in node.outputConnections()):
            return node.evalParm('source_color_space')
    return 'auto'


def build(builder, folder, prefix=None):
    """Add or update the painted layers of a material. Returns the names of new layers."""
    import hou
    layers = find_layers(folder, prefix)
    if not layers:
        raise hou.NodeError('No painted layers in ' + str(folder))
    output = builder.node('suboutput1')
    if output is None or output.input(0) is None:
        raise hou.NodeError('Connect a MoonRay surface to suboutput1 first.')
    space = _color_space(builder)
    added = []
    with hou.undos.group('Build Painted Layers'):
        for number, name, channels in layers:
            base = 'layer%02d_%s' % (number, re.sub(r'\W', '_', name).lower())
            layer = builder.node(base)
            if layer is None:
                surface = _create(builder, 'DwaBaseMaterial', base + '_surface')
                layer = _create(builder, 'DwaLayerMaterial', base)
                _connect(layer, 'material_A', surface)
                _connect(layer, 'material_B', output.input(0))
                output.setInput(0, layer)
                added.append(base)
            else:
                surface = builder.node(base + '_surface')
            for channel, path in channels.items():
                image = builder.node('%s_%s' % (base, channel))
                if image is None:
                    image = _create(builder, 'ImageMap', '%s_%s' % (base, channel))
                    image.parm('source_color_space').set(space if channel == 'albedo' else 'raw')
                    image.parm('wrap_around').set(False)
                    _connect(layer if channel == 'mask' else surface, channel, image)
                image.parm('texture').set(path)
        if added:
            builder.layoutChildren()
    return added
