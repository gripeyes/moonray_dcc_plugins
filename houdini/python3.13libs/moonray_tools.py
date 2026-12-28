# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Tab menu tools that place ready-made MoonRay setups in Solaris."""
import hou

RENDERER = 'HdMoonrayRendererPlugin'


def _set(node, name, value):
    """Set a USD setting and switch its control to Set or Create."""
    node.parm(hou.text.encodeParm(name + '_control')).set('set')
    node.parm(hou.text.encodeParm(name)).set(value)


def _start(kwargs):
    """The network and the node to connect to."""
    pane = kwargs.get('pane')
    network = pane.pwd() if pane else hou.node('/stage')
    name = kwargs.get('inputnodename')
    source = network.node(name) if name else None
    if source is None:
        source = next((node for node in network.selectedChildren() if node.outputNames() or node.type().maxNumOutputs()),
                      None)
    return network, source


def create_light_filter(kwargs, name, label):
    """A MoonRay Light Filter with this kind of filter chosen."""
    network, source = _start(kwargs)
    with hou.undos.group('Create ' + label):
        node = network.createNode('DW_MOONRAY::moonraylightfilter::1', label.replace(' ', '_').lower())
        node.parm('filter').set(name)
        if source:
            node.setInput(0, source)
        node.moveToGoodPosition()
        node.setDisplayFlag(True)
        node.setCurrent(True, True)
    return node


def create_render_setup(kwargs):
    """Render settings, AOVs and a render node that are set up for MoonRay."""
    network, source = _start(kwargs)
    with hou.undos.group('Create MoonRay Render'):
        settings = network.createNode('rendersettings', 'moonray_settings')
        _set(settings, 'moonray:execution_mode', 'auto')
        _set(settings, 'moonray:sceneVariable:pixel_samples', 8)
        aovs = network.createNode('DW_MOONRAY::moonrayrendervars::1', 'moonray_aovs')
        render = network.createNode('usdrender_rop', 'moonray_render')
        render.parm('renderer').set(RENDERER)
        render.parm('rendersettings').set('`chs("../%s/primpath")`' % settings.name())
        previous = source
        for node in (settings, aovs, render):
            if previous:
                node.setInput(0, previous)
            node.moveToGoodPosition()
            previous = node
        aovs.setDisplayFlag(True)
        settings.setCurrent(True, True)
    return settings, aovs, render


def connect_material_controls(kwargs):
    """Let presets and plain values work on the texture builder material that is open."""
    import moonray_material_controls
    material = kwargs['pane'].pwd()
    controls = material.node('texture_controls')
    if controls is None:
        raise hou.NodeError('Open a material of the texture builder first.')
    with hou.undos.group('Connect Material Controls'):
        done = moonray_material_controls.connect(controls)
    controls.setCurrent(True, True)
    hou.ui.setStatusMessage('Connected: ' + ', '.join(done) if done else 'All controls are connected already.')
