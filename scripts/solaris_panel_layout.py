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
    'walk_fibers': ('Fibers', 'Zero is off. One lets light run along wood grain, muscle or silk much further than across.'),
    'walk_fiber_direction': ('Fiber Direction', 'Direction in the space of the object. Connect a map for curved fibers.'),
    'film_target': ('Thin Film Interface', 'Select one optical interface for thin-film colour.'),
}
_SUBSURFACE_PARAMETERS = {
    'bssrdf', 'scattering_radius', 'scattering_color', 'crease_attenuation',
    'sss_trace_set', 'enable_sss_input_normal', 'resolve_self_intersections',
}
_LAYER_COPY = {'layer_walk': ('Accurate Layers', 'Traces light through rough, bumped and brushed layers. Slower. Plain diffuse paint or metal below, no thin film.')}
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
        f'layer_{_layer}_particles': ('Particles', 'Flakes lie flat in the layer. Threads run along the surface tangent. Needs Accurate Layers.'),
        f'layer_{_layer}_particle_roughness': ('Particle Roughness', 'Low values align flakes and threads. One points them everywhere.'),
    })
    _RANGES.update({
        f'layer_{_layer}_mask': (0.0, 1.0),
        f'layer_{_layer}_roughness': (0.0, 1.0),
        f'layer_{_layer}_ior': (1.0, 3.0),
        f'layer_{_layer}_phase': (-0.95, 0.95),
        f'layer_{_layer}_particle_roughness': (0.05, 1.0),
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
    # Light Filters in Base Properties is the list that the renderer reads
    control = hou.text.encodeParm('moonray:light_filters_control')
    for name in (control, 'light_filters'):
        template = group.find(name)
        template.setConditional(hou.parmCondType.HideWhen, '%s { %s == none }' % (
            template.conditionals().get(hou.parmCondType.HideWhen, ''), control))
        group.replace(name, template)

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


# Light settings that Solaris already shows on its own tabs, with the light
# types that have no such control there. hdMoonray reads the USD value unless
# the MoonRay one is authored.
_DOMES = ('DomeLight', 'DomeLight_1')
_STANDARD_LIGHT_PARAMETERS = {
    'color': (), 'exposure': (), 'normalized': (), 'radius': (), 'angular_extent': (),
    'width': ('PortalLight',), 'height': ('PortalLight',),
    'texture': ('CylinderLight', 'DiskLight', 'DistantLight', 'GeometryLight', 'PortalLight', 'SphereLight'),
    'emission_focus': (), 'focus_tint': (), 'cone_softness': (), 'cone_angle': (),
    'ies_file': (), 'ies_angle_scale': (), 'ies_normalize': (),
    'max_shadow_distance': (),
}
# Intensity and visibility always come from USD, so these never had an effect.
_UNUSED_LIGHT_PARAMETERS = {'on', 'intensity'}
_LIGHT_SECTIONS = (
    ('Near Distance', ('intensity_near_distance',)),
    ('Shadows', ('max_shadow_distance', 'min_shadow_distance', 'presence_shadows', 'clear_radius',
                 'clear_radius_falloff_distance', 'clear_radius_interpolation_type')),
    ('More', ('visible_in_camera', 'ray_termination', 'sidedness', 'physical_temperature', 'mb', 'texture_filter',
              'apply_scene_scale', 'label')),
)
_LIGHT_PANEL_COPY = {
    'intensity_near_distance': (
        'Intensity Near Distance',
        'Surfaces closer to the light than this get no brighter. Removes hot spots and noise next to the light. '
        'Zero is physically correct.'),
    'clear_radius': ('Shadow Clear Radius', 'Objects closer to the light than this cast no shadow from it.'),
    'clear_radius_falloff_distance': ('Shadow Clear Fade', 'Distance beyond the clear radius over which '
                                      'shadows fade in.'),
    'clear_radius_interpolation_type': ('Shadow Clear Curve', None),
    'min_shadow_distance': ('Shadow Start Distance', 'Objects closer to the surface than this cast no shadow on it.'),
    'max_shadow_distance': ('Shadow End Distance', None),
    'presence_shadows': ('Transparent Shadows', 'Let partly transparent objects cast partial shadows.'),
    'physical_temperature': ('Physical Color Temperature', None),
    'apply_scene_scale': ('Normalize With Scene Scale', None),
    'mb': ('Motion Blur', None),
    'label': ('Light Path Label', 'Name of the light in light path expressions.'),
}


def add_near_distance(group, control):
    """Insert the setting, authored by hdMoonray as a filter of the light."""
    parm = hou.FloatParmTemplate(hou.text.encodeParm('inputs:moonray:intensity_near_distance'),
                                 'Intensity Near Distance', 1, default_value=(0.0,), min=0.0, max=1.0,
                                 min_is_strict=True)
    parm.setTags({'usdvaluetype': 'float'})
    hidden = ' '.join('{ primtype == UsdLux%s }' % light for light in ('DistantLight', *_DOMES))
    control.setConditional(hou.parmCondType.HideWhen, hidden)
    parm.setConditional(hou.parmCondType.HideWhen, hidden)
    parm.setConditional(hou.parmCondType.DisableWhen, '{ %s == block } { %s == none }' % ((control.name(),) * 2))
    group.appendToFolder('Properties', control)
    group.appendToFolder('Properties', parm)


def _light_entries(templates):
    for template in templates:
        if isinstance(template, hou.FolderParmTemplate):
            yield from _light_entries(template.parmTemplates())
        else:
            yield template


def simplify_light_panel(group):
    """Show each light setting once.

    The parameters keep their names. A doubled one reappears on lights that
    author it, so that older scenes render the same and can be edited.
    """
    controls = {_key(template): template.name() for template in _light_entries(group.entries())
                if hou.text.decodeParm(template.name()).endswith('_control')}
    for template in list(_light_entries(group.entries())):
        name = _key(template)
        if name in _UNUSED_LIGHT_PARAMETERS:
            template.hide(True)
        elif name in _STANDARD_LIGHT_PARAMETERS:
            missing = ''.join(' primtype != UsdLux' + light for light in _STANDARD_LIGHT_PARAMETERS[name])
            hide_when = template.conditionals().get(hou.parmCondType.HideWhen, '')
            template.setConditional(hou.parmCondType.HideWhen,
                                    '%s { %s == none%s }' % (hide_when, controls[name], missing))
            if not hou.text.decodeParm(template.name()).endswith('_control'):
                if name != 'max_shadow_distance' and not missing:
                    template.setLabel('Override ' + _LIGHT_COPY.get(name, (template.label(),))[0])
        elif name not in _LIGHT_PANEL_COPY:
            continue
        _copy(template, _LIGHT_PANEL_COPY)
        group.replace(template.name(), template)

    properties = group.findFolder('Properties')
    entries = list(properties.parmTemplates())
    sections = []
    for label, names in _LIGHT_SECTIONS:
        chosen = [template for name in names for template in entries
                  if not isinstance(template, hou.FolderParmTemplate) and _key(template) == name]
        entries = [template for template in entries if template not in chosen]
        sections.append(_section(label, chosen))
    folders = [entry for entry in entries if isinstance(entry, hou.FolderParmTemplate)]
    others = [entry for entry in entries if not isinstance(entry, hou.FolderParmTemplate)]
    properties.setParmTemplates([*folders, *sections[:-1], *others, sections[-1]])
    group.replace(group.findIndicesForFolder('Properties'), properties)


_RENDER_TABS = (
    'Sampling', 'Volumes', 'Fireflies Removal', 'Filtering', 'Global Toggles', 'Motion and Scale', 'Caching',
    'Logging', 'Debug',
)
# Houdini sets the picture, camera, frame and output itself, or the renderer never reads these
_UNUSED_RENDER_PARAMETERS = {
    'aperture_window', 'region_window', 'sub_viewport', 'image_width', 'image_height', 'res', 'camera', 'layer',
    'motion_steps', 'enable_motion_blur', 'min_frame', 'max_frame', 'frame', 'exr_header_attributes', 'deep_format',
    'deep_curvature_tolerance', 'deep_z_tolerance', 'deep_vol_compression_res', 'checkpoint_active',
    'checkpoint_interval', 'checkpoint_quality_steps', 'checkpoint_time_cap', 'checkpoint_sample_cap',
    'checkpoint_overwrite', 'checkpoint_mode', 'checkpoint_start_sample', 'checkpoint_bg_write',
    'checkpoint_post_script', 'checkpoint_total_files', 'checkpoint_max_bgcache', 'checkpoint_max_snapshot_overhead',
    'checkpoint_snapshot_interval', 'checkpoint_tile_order', 'resumable_output', 'resume_render', 'on_resume_script',
    'machine_id', 'num_machines', 'task_distribution_type', 'output_file', 'tmp_dir', 'primary_aov', 'debug_pixel',
    'validate_geometry', 'two_stage_output',
}
_RENDER_SAMPLING_FIRST = (
    'execution_mode', 'denoise', 'sampling_mode', 'pixel_samples', 'min_adaptive_samples', 'max_adaptive_samples',
    'target_adaptive_error', 'light_sampling_mode', 'light_sampling_quality', 'light_samples', 'bsdf_samples',
    'bssrdf_samples',
)
_RENDER_COPY = {
    'pixel_samples': ('Pixel Samples (squared)', None),
    'bsdf_samples': ('Surface Samples (squared)', None),
    'light_samples': ('Light Samples (squared)', None),
    'bssrdf_samples': ('Subsurface Samples (squared)', None),
    'enable_dof': ('Enable Depth of Field', None),
    'fps': ('Frames per Second', None),
}


def add_execution_mode(group, control):
    parm = hou.StringParmTemplate(
        hou.text.encodeParm('moonray:execution_mode'), 'Render On', 1, default_value=('auto',),
        menu_items=('auto', 'metal', 'xpu', 'vectorized', 'scalar'),
        menu_labels=('Auto (CPU)', 'GPU (Metal)', 'GPU + CPU (XPU)', 'CPU (Vectorized)', 'CPU (Scalar, for debugging)'),
        help='Where MoonRay traces rays, in the viewport and in final renders. GPU (Metal) keeps everything on the graphics chip, and uses the CPU too when a scene needs it. '
             'Render On in the viewport display options wins unless it is on Auto.')
    parm.setTags({'usdvaluetype': 'token'})
    parm.setConditional(hou.parmCondType.DisableWhen, '{ %s == block } { %s == none }' % ((control.name(),) * 2))
    group.append(control)
    group.append(parm)


def add_denoise(group, control):
    parm = hou.ToggleParmTemplate(
        hou.text.encodeParm('moonray:denoise'), 'Denoise', default_value=True,
        help='Remove the remaining noise from the beauty image, in the viewport and in final renders. '
             'Other image planes keep their noise. The denoise option of the viewport also turns it on.')
    parm.setTags({'usdvaluetype': 'bool'})
    parm.setConditional(hou.parmCondType.DisableWhen, '{ %s == block } { %s == none }' % ((control.name(),) * 2))
    group.append(control)
    group.append(parm)


def arrange_render_panel(group):
    """Put sampling first and move the settings without a tab into one."""
    tabs, loose = {}, []
    for entry in group.entries():
        if isinstance(entry, hou.FolderParmTemplate) and entry.isActualFolder():
            tabs[entry.label()] = entry
        else:
            loose.append(entry)
    entries = {label: list(tab.parmTemplates()) for label, tab in tabs.items()}
    for template in loose:
        entries['Sampling' if _key(template) in _RENDER_SAMPLING_FIRST else 'Debug'].append(template)
    rank = {name: i for i, name in enumerate(_RENDER_SAMPLING_FIRST)}
    entries['Sampling'].sort(key=lambda template: rank.get(_key(template), len(rank)))

    unused = []
    for label, templates in entries.items():
        chosen = [template for template in templates if _key(template) in _UNUSED_RENDER_PARAMETERS]
        entries[label] = [template for template in templates if template not in chosen]
        unused += chosen
    for label in [label for label in entries if label not in _RENDER_TABS]:
        entries['Debug'] += entries.pop(label)

    # Tabs keep the names of their positions, as saved nodes know them
    names = [tab.name() for tab in tabs.values()]
    arranged = hou.ParmTemplateGroup()
    arranged.setLabel(group.label())
    for name, label in zip(names, _RENDER_TABS):
        for template in entries[label]:
            _copy(template, _RENDER_COPY)
        tab = tabs[label]
        tab.setName(name)
        tab.setParmTemplates(entries[label])
        arranged.append(tab)

    # A tab that shows only when a scene has set one of them
    hidden = hou.FolderParmTemplate(names[len(_RENDER_TABS)], 'Not Used in Houdini', unused)
    controls = [template.name() for template in _light_entries(unused)
                if hou.text.decodeParm(template.name()).endswith('_control')]
    hidden.setTabConditional(hou.parmCondType.HideWhen, '{ %s }' % ' '.join(name + ' == none' for name in controls))
    arranged.append(hidden)
    return arranged


_GEOMETRY_TABS = {
    'RdlMesh': 'Mesh & Subdivision', 'RdlCurve': 'Curves', 'RdlInstancer': 'Instancer', 'RdlPoint': 'Points',
    'Vdb': 'Volume (VDB)',
}
_SUBDIVISION = ('is_subd', 'subd_scheme', 'mesh_resolution', 'adaptive_error', 'smooth_normal', 'subd_boundary',
                'subd_fvar_linear')
_GEOMETRY_COPY = {
    'is_subd': ('Render as Subdivision', 'Smooth the mesh by subdividing it at render time.'),
    'subd_scheme': ('Subdivision Scheme', None),
    'mesh_resolution': ('Subdivision Level', 'Highest number of cuts along each edge. Displacement needs enough of '
                        'them to show detail.'),
    'adaptive_error': ('Adaptive Error (pixels)', 'Cuts edges only as finely as the camera needs, up to Subdivision '
                       'Level. Zero cuts every edge the same.'),
    'smooth_normal': ('Smooth Normals', None),
    'subd_boundary': ('Subdivision Boundary', None),
    'subd_fvar_linear': ('Subdivision UV Boundary', None),
}


def arrange_geometry_panel(group):
    """Show the mesh settings first, subdivision before the raw topology."""
    entries = list(group.entries())
    for index, tab in enumerate(entries):
        if tab.label() == 'RdlMesh':
            templates = list(tab.parmTemplates())
            first = sorted((t for t in templates if _key(t) in _SUBDIVISION),
                           key=lambda t: _SUBDIVISION.index(_key(t)))
            for template in first:
                _copy(template, _GEOMETRY_COPY)
            rest = [t for t in templates if t not in first]
            tab.setParmTemplates([*first, _section('Topology', rest)])
            mesh = index
        tab.setLabel(_GEOMETRY_TABS.get(tab.label(), tab.label()))
    names = [tab.name() for tab in entries]
    entries.insert(0, entries.pop(mesh))
    arranged = hou.ParmTemplateGroup()
    arranged.setLabel(group.label())
    for name, tab in zip(names, entries):
        tab.setName(name)
        arranged.append(tab)
    return arranged
