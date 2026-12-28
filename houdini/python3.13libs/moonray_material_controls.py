# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Let plain colors and presets work on a material that is driven by textures.

connect(controls) takes the control node inside a textured MoonRay material.
Every textured input gets a value next to an amount for its texture: 1 shows
the texture and 0 the value. The blend uses the gain and offset of the image,
so a material looks the same until an amount changes.
"""
import re

import hou

# Surface input, label, tab, control for the amount and the plain value to start with
CHANNELS = (
    ('albedo', 'Color', 'Base', 'map_base_color_strength', (0.5, 0.5, 0.5)),
    ('roughness', 'Roughness', 'Specular', 'map_specular_roughness_strength', (0.5,)),
    ('metallic', 'Metalness', 'Specular', 'map_base_metalness_strength', (0.0,)),
    ('metallic_color', 'Metal Color', 'Specular', 'map_metal_color_strength', (0.9, 0.9, 0.9)),
)
_APPLY = re.compile(r'import automated_texture_builder\.houdini\.materials as m; m\.(\w+)\(kwargs\)')
_UNSET = -1.0


def _image(surface, name):
    """The ImageMap that drives this input directly, or None."""
    index = surface.inputNames().index(name) if name in surface.inputNames() else -1
    node = surface.input(index) if index >= 0 else None
    return node if node and '::ImageMap::' in node.type().name() else None


def _own_image(surface, name, image):
    """An image can blend with one value only, so give a shared one a copy."""
    users = [item for item in image.outputConnections() if item.outputNode() == surface]
    others = [item for item in image.outputConnections() if item.outputNode() != surface]
    first = min((item.inputIndex() for item in users), key=lambda i: _order(surface, i))
    index = surface.inputNames().index(name)
    if not others and index == first:
        return image
    copy = image.parent().copyItems([image])[0]
    copy.setName('%s_%s' % (image.name(), name), unique_name=True)
    copy.setPosition(image.position() + hou.Vector2(0.0, -1.2))
    surface.setInput(index, copy, 0)
    return copy


def _order(surface, index):
    names = [channel[0] for channel in CHANNELS]
    name = surface.inputNames()[index]
    return names.index(name) if name in names else -1


def _blend(image, value, amount):
    """image * gain * amount + value * (1 - amount)"""
    enabled = image.parm('gain_offset_enabled')
    was_enabled = bool(enabled.eval())
    for i, channel in enumerate('rgb'):
        source = value[i if len(value) == 3 else 0]
        for name, neutral, expression in (
                ('gain', 1.0, '(%s)*ch("{amount}")'),
                ('offset_adjust', 0.0, '(%s)*ch("{amount}")+ch("{value}")*(1-ch("{amount}"))')):
            parm = image.parm(name + channel)
            old = repr(neutral)
            if was_enabled:
                old = repr(parm.eval())
                if parm.keyframes():
                    if parm.expressionLanguage() != hou.exprLanguage.Hscript:
                        raise hou.NodeError('%s has a Python expression.' % parm.path())
                    old = parm.expression()
            parm.deleteAllKeyframes()
            parm.setExpression((expression % old).format(amount=amount.path(), value=source.path()),
                               hou.exprLanguage.Hscript)
    enabled.set(True)


def connect(controls):
    """Add the values and amounts. Returns the inputs that were changed."""
    material = controls.parent()
    surface = next(node for node in material.children() if node.parm('albedor') and node.parm('roughness'))
    group = controls.parmTemplateGroup()
    done = []
    for name, label, tab, amount_name, default in CHANNELS:
        image = _image(surface, name)
        if image is None or group.find('moonray_' + name):
            continue
        if group.find(amount_name):
            group.remove(amount_name)
        amount = hou.FloatParmTemplate(
            amount_name, label + ' Texture', 1, default_value=(1.0,), min=0.0, max=1.0,
            min_is_strict=True, max_is_strict=True,
            help='How much of the texture to use. 1 shows the texture and 0 the plain value below. '
                 'Presets that set this value turn it to 0.')
        value = hou.FloatParmTemplate(
            'moonray_' + name, label, len(default), default_value=default, min=0.0, max=1.0,
            help='Used where the texture amount above is less than 1.')
        if len(default) == 3:
            value.setLook(hou.parmLook.ColorSquare)
            value.setNamingScheme(hou.parmNamingScheme.RGBA)
        value.setConditional(hou.parmCondType.DisableWhen, '{ %s == 1 }' % amount_name)
        folder = group.findFolder(tab)
        if folder is None:
            group.append(amount)
            group.append(value)
        else:
            templates = list(folder.parmTemplates())
            at = 2 * sum(1 for item, _, other, _, _ in CHANNELS if other == tab and item in done)
            templates[at:at] = [amount, value]
            folder.setParmTemplates(templates)
            group.replace(group.findIndicesForFolder(tab), folder)
        done.append(name)
    if not done:
        return done

    strengths = group.findFolder('Texture Strengths')
    if strengths is not None and not strengths.parmTemplates():
        group.remove(group.findIndicesForFolder('Texture Strengths'))

    def reroute(entries):
        for template in entries:
            if isinstance(template, hou.FolderParmTemplate):
                reroute(template.parmTemplates())
                continue
            match = _APPLY.fullmatch(template.scriptCallback().strip())
            if match:
                template.setScriptCallback(
                    'import moonray_material_controls as m; m.apply(kwargs, "%s")' % match.group(1))
                group.replace(template.name(), template)
    reroute(group.entries())
    controls.setParmTemplateGroup(group)

    # Copy shared images before any of them blends with its value
    images = {name: _own_image(surface, name, _image(surface, name)) for name in done}
    for name, _, _, amount_name, _ in CHANNELS:
        if name in images:
            _blend(images[name], controls.parmTuple('moonray_' + name), controls.parm(amount_name))
    return done


def apply(kwargs, preset):
    """Run a preset, then show each value it set in place of its texture."""
    import automated_texture_builder.houdini.materials as materials
    controls = kwargs['node']
    with hou.undos.group('Apply MoonRay Preset'):
        before = {}
        for name, _, _, amount_name, _ in CHANNELS:
            value = controls.parmTuple('moonray_' + name)
            if value is not None and controls.parm(amount_name) is not None:
                before[name] = (value, value.eval(), controls.parm(amount_name))
                value.set((_UNSET,) * len(value))
        try:
            getattr(materials, preset)(kwargs)
        finally:
            for value, old, amount in before.values():
                if value.eval() == (_UNSET,) * len(value):
                    value.set(old)
                else:
                    amount.set(0.0)
