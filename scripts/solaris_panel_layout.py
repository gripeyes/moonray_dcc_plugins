# Copyright 2026 DreamWorks Animation LLC and Intel Corporation
# SPDX-License-Identifier: Apache-2.0

"""Presentation for the Solaris material and area-light panels."""

import re

import hou


_SUBSURFACE_MATERIALS = {
    'DwaSkinMaterial', 'DwaRefractiveMaterial', 'DwaSolidDielectricMaterial', 'DwaToonMaterial',
}
_MATERIALS = {'DwaBaseMaterial', 'DwaFabricMaterial', 'DwaMetalMaterial'} | _SUBSURFACE_MATERIALS
_SUBSURFACE_COPY = {
    'bssrdf': ('Scattering Model', 'Choose diffusion, dipole or random walk.'),
    'scattering_radius': ('Legacy Radius (scene units)', 'Scattering distance in scene units. Zero uses surface diffuse.'),
    'scattering_color': ('Legacy Radius Color', 'Scales the legacy scattering radius per RGB channel.'),
    'walk_input': ('Random Walk Input', 'Artist distance uses apparent albedo. Mean free path uses single-scatter albedo.'),
    'walk_distance_mm': ('Walk Distance (mm)', 'RGB distance in millimetres. The selected input defines how it is used.'),
    'walk_anisotropy': ('Walk Direction Bias', 'Zero scatters evenly. Positive values favour forward scattering.'),
    'walk_exit_ior': ('Walk Exit IOR', 'Relative index of refraction at the exit boundary.'),
    'walk_exit_roughness': ('Walk Exit Roughness (0–1)', 'Roughness at the exit boundary.'),
    'walk_interior_color': ('Walk Interior Color', 'Map position-dependent pigment such as veins.'),
    'walk_interior_density': ('Walk Interior Density', 'Multiplies map density. The result is limited to 0–1, where 1 is the reference density.'),
    'film_target': ('Thin Film Interface', 'Select one optical interface for thin-film colour.'),
}
_SUBSURFACE_PARAMETERS = {
    'bssrdf', 'scattering_radius', 'scattering_color', 'crease_attenuation',
    'sss_trace_set', 'enable_sss_input_normal', 'resolve_self_intersections',
}
_LAYER_COPY = {}
_RANGES = {'film_thickness_nm': (0.0, 2000.0), 'film_ior': (1.0, 3.0)}
for _layer in range(1, 4):
    _LAYER_COPY.update({
        f'layer_{_layer}_mask': ('Coverage', 'Zero removes the layer. One covers the base.'),
        f'layer_{_layer}_ior': ('IOR', 'Use matching indices to remove reflection at the interface.'),
        f'layer_{_layer}_roughness': ('Roughness', 'Zero is polished. One gives maximum blur.'),
        f'layer_{_layer}_thickness_mm': ('Thickness (mm)', 'Physical thickness in millimetres.'),
        f'layer_{_layer}_absorption': ('Transmission at 1 mm', 'Fraction transmitted per channel after 1 mm. White is clear.'),
        f'layer_{_layer}_phase': ('Scatter Direction', 'Negative values scatter back. Positive values scatter forward.'),
        f'layer_{_layer}_scattering': ('Scattering (per mm)', 'Scattering coefficient per millimetre. Zero is clear.'),
    })
    _RANGES.update({
        f'layer_{_layer}_mask': (0.0, 1.0),
        f'layer_{_layer}_roughness': (0.0, 1.0),
        f'layer_{_layer}_ior': (1.0, 3.0),
        f'layer_{_layer}_phase': (-0.95, 0.95),
    })
_TABS = {
    'Base': ('Diffuse',),
    'Subsurface': ('Subsurface',),
    'Specular': ('Specular', 'Fabric', 'Threads', 'Metal Optics', 'Transmission'),
    'Coat & Layers': ('Clearcoat', 'Moisture', 'Physical Layers', 'Layer 1', 'Layer 2', 'Layer 3', 'Film', 'Iridescence'),
    'Fuzz & Flakes': ('Fuzz', 'Glitter'),
    'Normal': ('Normal', 'Anti-aliasing'),
    'Emission': ('Emission',),
    'Advanced': ('Common', 'Advanced'),
}
_INLINE = {'Diffuse', 'Subsurface', 'Specular', 'Physical Layers', 'Normal', 'Emission', 'Common', 'Advanced'}
_ACRONYMS = re.compile(r'\b(Aovs?|Eon|Ggx|Ior|Ltc|Ocio|Rgb|Sss|Udim|Uv)\b')
_MATERIAL_COPY = {
    'use_ltc_sheen': ('Use LTC Sheen', 'Use LTC for the sheen lobe.'),
    'use_eon': ('Use EON Diffuse', 'Use EON for rough diffuse shading.'),
    'film_thickness_nm': ('Film Thickness (nm)', 'Thickness of the optical film in nanometres.'),
    'film_ior': ('Film IOR', 'Index of refraction of the optical film.'),
    'clearcoat_refractive_index': ('Clearcoat IOR', 'Index of refraction of the clearcoat.'),
    'refractive_index': ('IOR', 'Index of refraction at the base surface.'),
    'extra_aovs': ('Extra AOVs', None),
}
_DISPLACEMENT_COPY = {
    'bound_padding': ('Bounds Padding (scene units)', 'Expand the tessellation bounds. Use metres on metre stages.'),
    'height': ('Height', 'Sampled height. Typical height textures use 0–1.'),
    'zero_value': ('Zero Height', 'Subtract this value from the sample before scaling. Use 0.5 for centred textures.'),
    'height_multiplier': ('Height Scale (scene units)', 'Scale the centred height. Use metres on metre stages.'),
    'autobump': ('Autobump', 'Shade detail finer than the tessellation as bump.'),
}
_DISPLACEMENT_RANGES = {
    'bound_padding': (0.0, 0.1),
    'height': (0.0, 1.0),
    'zero_value': (0.0, 1.0),
    'height_multiplier': (-1.0, 1.0),
}
_LIGHT_COPY = {
    'spread': ('Spread (0–1)', 'Beam half-angle from 0 to 90°. An authored Spread overrides the USD cone angle.'),
    'use_shaping': ('Use Shaping', 'Use a circular beam and enable focus controls on area lights.'),
    'emission_focus': ('Emission Focus', 'Concentrates emission along the light normal. Zero keeps a broad beam.'),
    'focus_tint': ('Focus Tint', 'Off-axis color multiplier. Black keeps the falloff. White cancels it.'),
    'cone_softness': ('Cone Softness (0–1)', 'Fraction of the beam edge that is softened.'),
    'use_ies': ('Use IES', None),
    'ies_file': ('IES File', 'LM-63 photometry profile.'),
    'ies_angle_scale': ('IES Angle Scale', None),
    'ies_normalize': ('Normalize IES', None),
}


def _key(template):
    name = hou.text.decodeParm(template.name()).rsplit(':', 1)[-1]
    return name.removesuffix('_control')


def _copy(template, changes, acronyms=False, ranges=_RANGES):
    if hou.text.decodeParm(template.name()).endswith('_control'):
        return
    name = _key(template)
    if isinstance(template, hou.FloatParmTemplate) and name in ranges:
        minimum, maximum = ranges[name]
        template.setMinValue(minimum)
        template.setMaxValue(maximum)
    if name in changes:
        label, help_text = changes[name]
        template.setLabel(label)
        if help_text:
            template.setHelp(help_text)
    elif acronyms:
        template.setLabel(_ACRONYMS.sub(lambda word: word[0].upper(), template.label()))
    if isinstance(template, hou.FolderParmTemplate):
        children = template.parmTemplates()
        for child in children:
            _copy(child, changes, acronyms, ranges)
        template.setParmTemplates(children)


def _section(label, entries):
    name = '_ui_' + re.sub(r'[^a-z0-9]+', '_', label.lower()).strip('_')
    return hou.FolderParmTemplate(name, label, entries, folder_type=hou.folderType.Collapsible)


def arrange_material_panel(group, material):
    if material not in _MATERIALS:
        return group

    has_subsurface_layout = material in _SUBSURFACE_MATERIALS
    copy = _MATERIAL_COPY | _SUBSURFACE_COPY if has_subsurface_layout else _MATERIAL_COPY
    if material == 'DwaBaseMaterial':
        copy = copy | _LAYER_COPY
    sections = {}
    hidden = []
    for template in group.entries():
        if isinstance(template, hou.FolderParmTemplate) and template.isActualFolder():
            section = {'Normal Anti-aliasing': 'Anti-aliasing',
                       'Physical layers': 'Physical Layers'}.get(template.label(), template.label())
            entries = template.parmTemplates()
        elif template.isHidden():
            hidden.append(template)
            continue
        else:
            section, entries = 'Advanced', (template,)
        for entry in entries:
            name = _key(entry)
            destination = section
            if section == 'Physical optics':
                destination = 'Film' if name.startswith('film_') else 'Metal Optics'
            elif material == 'DwaMetalMaterial' and name in ('metallic_color', 'metallic_edge_color'):
                destination = 'Metal Color'
            if has_subsurface_layout and (name in _SUBSURFACE_PARAMETERS or name.startswith('walk_')):
                destination = 'Subsurface'
            _copy(entry, copy, acronyms=True)
            sections.setdefault(destination, []).append(entry)

    arranged = hou.ParmTemplateGroup()
    arranged.setLabel(group.label())
    for label, section_names in _TABS.items():
        entries = []
        if label == 'Base':
            entries.extend(sections.pop('Metal Color', ()))
            if material == 'DwaRefractiveMaterial':
                entries.extend(sections.pop('Transmission', ()))
        for name in section_names:
            contents = sections.pop(name, ())
            if contents and name not in _INLINE:
                entries.append(_section(name, contents))
            else:
                entries.extend(contents)
        if label == 'Advanced':
            for name, contents in sections.items():
                if contents:
                    entries.append(_section(name, contents))
        if entries:
            # Keep the existing FolderSet tuple name so existing nodes retain it.
            arranged.append(hou.FolderParmTemplate('folder', label, entries))
    for template in hidden:
        arranged.append(template)
    return arranged


def arrange_displacement_panel(group, shader):
    if shader == 'NormalDisplacement':
        for index, template in enumerate(group.entries()):
            _copy(template, _DISPLACEMENT_COPY, ranges=_DISPLACEMENT_RANGES)
            group.replace((index,), template)
    return group


def arrange_area_light_panel(group):
    properties = group.findFolder('Properties')
    if properties is None:
        return
    beam_names = ('spread', 'moonray_drag_spread', 'use_shaping', 'emission_focus', 'focus_tint', 'cone_softness')
    ies_names = ('use_ies', 'ies_file', 'ies_angle_scale', 'ies_normalize')
    clusters = {name: [] for name in beam_names + ies_names}
    other = []
    for template in properties.parmTemplates():
        name = _key(template)
        if name in clusters:
            _copy(template, _LIGHT_COPY)
            clusters[name].append(template)
        else:
            other.append(template)

    groups = []
    for label, names, extras in (
        ('Beam', beam_names, ('DiskLight', 'PortalLight', 'RectLight', 'SphereLight')),
        ('IES Profile', ies_names, ('DiskLight', 'RectLight', 'SphereLight')),
    ):
        entries = [parm for name in names for parm in clusters[name]]
        if entries:
            folder = _section(label, entries)
            hide_when = '{ ' + ' '.join('primtype != UsdLux' + light for light in extras) + ' createprims == on }'
            folder.setConditional(hou.parmCondType.HideWhen, hide_when)
            groups.append(folder)
    properties.setParmTemplates([*groups, *other])
    group.replace(group.findIndicesForFolder('Properties'), properties)
    put_light_properties_first(group)


def put_light_properties_first(group):
    properties_index = group.findIndicesForFolder('Properties')
    spotlight_index = group.findIndicesForFolder('Native SpotLight')
    if not properties_index or not spotlight_index or properties_index < spotlight_index:
        return

    properties = group.entryAtIndices(properties_index)
    spotlight = group.entryAtIndices(spotlight_index)
    # Houdini names a tab set after its first tab. Retain the names at both
    # positions so saved nodes still use the same folder-set parameter.
    properties_name = properties.name()
    properties.setName(spotlight.name())
    spotlight.setName(properties_name)
    group.replace(spotlight_index, properties)
    group.replace(properties_index, spotlight)
