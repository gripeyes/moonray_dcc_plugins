# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Tab menu tools that place ready-made MoonRay setups in Solaris."""
import hou

import moonray_material_builder

RENDERER = 'HdMoonrayRendererDebugPlugin'  # Moonray (Direct)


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
    """AOVs, their image file, render settings and a render node, set up for MoonRay."""
    network, source = _start(kwargs)
    with hou.undos.group('Create MoonRay Render'):
        aovs = network.createNode('DW_MOONRAY::moonrayrendervars::1', 'moonray_aovs')
        product = network.createNode('renderproduct', 'moonray_image')
        settings = network.createNode('rendersettings', 'moonray_settings')
        render = network.createNode('usdrender_rop', 'moonray_render')
        previous = source
        for node in (aovs, product, settings, render):
            if previous:
                node.setInput(0, previous)
            node.moveToGoodPosition()
            previous = node

        for name in ('beauty', 'alpha'):
            aovs.parm('enable_' + name).set(True)
        product.parm('primpath').set('/Render/Products/' + product.name())
        product.parm('productType').set('raster')
        product.parm('productName').set('$HIP/render/$HIPNAME.$F4.exr')
        # Every AOV that is switched on goes into the image
        product.parm('orderedVars').setExpression(
            'hou.node("../%s").hdaModule().preview_vars(hou.node("../%s"))' % (aovs.name(), aovs.name()),
            hou.exprLanguage.Python)
        settings.parm('products').set('`chs("../%s/primpath")`' % product.name())
        _set(settings, 'moonray:execution_mode', 'auto')
        _set(settings, 'moonray:sceneVariable:pixel_samples', 8)
        render.parm('renderer').set(RENDERER)
        render.parm('rendersettings').set('`chs("../%s/primpath")`' % settings.name())
        settings.setDisplayFlag(True)
        settings.setCurrent(True, True)
    return aovs, product, settings, render


def create_volume_box(kwargs):
    """A box of fog or smoke: a cube and a material with only a volume shader."""
    network, source = _start(kwargs)
    with hou.undos.group('Create MoonRay Volume Box'):
        box = network.createNode('cube', 'volume_box')
        library = network.createNode('materiallibrary', 'volume_material')
        if source:
            box.setInput(0, source)
        library.setInput(0, box)
        material = library.createNode('subnet', 'volume')
        shader = moonray_material_builder.setup_moonray_volume_builder(material)
        shader.parm('attenuation_intensity').set(0.5)
        library.parm('materials').set(1)
        library.parm('matnode1').set(material.name())
        library.parm('matpath1').set('/materials/' + box.name())
        library.parm('assign1').set(True)
        library.parm('geopath1').set('`chs("../%s/primpath")`' % box.name())
        for node in (box, library):
            node.moveToGoodPosition()
        library.setDisplayFlag(True)
        box.setCurrent(True, True)
    return box, library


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


def build_painted_layers(kwargs):
    """Stack the painted layers of a texture folder on the material that is open."""
    import moonray_layers
    material = kwargs['pane'].pwd()
    folder = hou.ui.selectFile(title='Folder with the painted layers', file_type=hou.fileType.Directory)
    if not folder:
        return
    folder = hou.text.expandString(folder)
    try:
        sets = moonray_layers.texture_sets(folder)
        choice = [0]
        if len(sets) > 1:
            choice = hou.ui.selectFromList(sets, exclusive=True, title='Texture Set',
                                           message='Which texture set is this material for?')
        if not choice:
            return
        added = moonray_layers.build(material, folder, sets[choice[0]] if sets else None)
    except (ValueError, hou.Error) as error:
        text = error.instanceMessage() if isinstance(error, hou.Error) else str(error)
        hou.ui.displayMessage(text, severity=hou.severityType.Warning, title='MoonRay Painted Layers')
        return
    hou.ui.setStatusMessage('Added: ' + ', '.join(added) if added else 'The layers were updated.')
