# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Viewer state of the MoonRay Light Filter LOP, embedded in its asset.

Draws the shape of the filter as MoonRay evaluates it, with a handle for each
dimension. Filters that follow their light are drawn at the first light.
"""
import math

import hou
import loputils
import resourceutils as ru
from pxr import UsdLux

STATE = 'moonray_lop_lightfilter'
HANDLES = 8
OUTLINE = (1.0, 0.8, 0.0, 1.0)
SOFT = (1.0, 0.8, 0.0, 0.35)


class Shape(object):
    """Guide lines and handles, in the space of the filter or of its light."""

    def __init__(self, follows_light=False):
        self.follows_light = follows_light
        self.lines = []
        self.soft = []
        self.handles = []   # label, position, direction, distance -> (parm, value)

    def handle(self, label, position, direction, apply):
        self.handles.append((label, hou.Vector3(position), hou.Vector3(direction), apply))


def ring(radius, axis, z=0.0, count=48):
    points = []
    for i in range(count + 1):
        angle = 2.0 * math.pi * i / count
        point = [radius * math.cos(angle), radius * math.sin(angle)]
        point.insert(axis, z)
        points.append(point)
    return points


def sphere(radius):
    return [ring(radius, axis) for axis in range(3)] if radius > 0.0 else []


def rounded(x0, y0, x1, y1, corners):
    """Outline around a rectangle; corners are (left, bottom, right, top) radii."""
    left, bottom, right, top = corners
    points = []
    for x, y, rx, ry, start in ((x1, y1, right, top, 0), (x0, y1, left, top, 1),
                                (x0, y0, left, bottom, 2), (x1, y0, right, bottom, 3)):
        for i in range(7):
            angle = (start + i / 6.0) * math.pi / 2.0
            points.append((x + rx * math.cos(angle), y + ry * math.sin(angle)))
    return points + points[:1]


def positive(value, smallest=0.0):
    return max(value, smallest)


def rod(parm):
    shape = Shape()
    half = [abs(parm(name)) / 2.0 for name in ('width', 'height', 'depth')]
    radius, edge = parm('radius'), parm('edge')

    def sections(offset):
        lines = []
        for axis in range(3):
            u, v = [i for i in range(3) if i != axis]
            for x, y in rounded(-half[u], -half[v], half[u], half[v], (offset,) * 4):
                point = [x, y]
                point.insert(axis, 0.0)
                lines.append(point)
        size = len(lines) // 3
        return [lines[i * size:(i + 1) * size] for i in range(3)]

    x, y, z = half
    for front in (z, -z):
        shape.lines.append([(-x, -y, front), (x, -y, front), (x, y, front), (-x, y, front), (-x, -y, front)])
    shape.lines += [[(i, j, -z), (i, j, z)] for i in (-x, x) for j in (-y, y)]
    if radius > 0.0:
        shape.lines += sections(radius)
    if edge > 0.0:
        shape.soft += sections(radius + edge)
    for axis, name in enumerate(('width', 'height', 'depth')):
        direction = [float(i == axis) for i in range(3)]
        shape.handle(name.title(), [half[axis] * i for i in direction], direction,
                     lambda d, name=name: (name, 2.0 * positive(d)))
    shape.handle('Radius', (-x - radius, y / 2.0, 0), (-1, 0, 0), lambda d: ('radius', positive(d - x)))
    shape.handle('Edge', (-x - radius - edge, -y / 2.0, 0), (-1, 0, 0),
                 lambda d: ('edge', positive(d - x - radius)))
    return shape


def barndoor(parm):
    shape = Shape(follows_light=bool(parm('use_light_xform')))
    perspective = parm('projector_type') == 0
    distance = max(parm('projector_focal_distance'), 0.1)
    # In perspective the size is measured at distance 1
    scale = distance if perspective else 1.0
    base = {'left': parm('projector_width') / 2.0, 'right': parm('projector_width') / 2.0,
            'bottom': parm('projector_height') / 2.0, 'top': parm('projector_height') / 2.0}
    size = {side: value + parm('size_' + side) for side, value in base.items()}
    smallest = min(size['left'] + size['right'], size['bottom'] + size['top'])
    radius = parm('radius') * smallest / 2.0
    edge = {side: parm('edge') * smallest * parm('edge_scale_' + side) for side in base}
    angle = math.radians(parm('rotation'))
    cos, sin = math.cos(angle), math.sin(angle)

    def place(x, y, z=distance, scale=scale):
        x, y = x * scale, y * scale
        return (x * cos - y * sin, x * sin + y * cos, -z)

    inner = (radius - size['left'], radius - size['bottom'], size['right'] - radius, size['top'] - radius)
    shape.lines.append([place(*point) for point in rounded(*inner, (radius,) * 4)])
    if parm('edge') > 0.0:
        corners = [radius + edge[side] for side in ('left', 'bottom', 'right', 'top')]
        shape.soft.append([place(*point) for point in rounded(*inner, corners)])
    for x in (-size['left'], size['right']):
        for y in (-size['bottom'], size['top']):
            far = 3.0 * distance
            shape.soft.append([(0, 0, 0) if perspective else place(x, y, 0.0),
                               place(x, y, far, far if perspective else 1.0)])

    middle = ((size['right'] - size['left']) / 2.0, (size['top'] - size['bottom']) / 2.0)
    for side, (dx, dy) in (('left', (-1, 0)), ('right', (1, 0)), ('bottom', (0, -1)), ('top', (0, 1))):
        position = (dx * size[side], middle[1]) if dx else (middle[0], dy * size[side])
        shape.handle(side.title(), place(*position), place(dx, dy, 0.0, 1.0),
                     lambda d, side=side: ('size_' + side, d / scale - base[side]))
    shape.handle('Distance', (0, 0, -distance), (0, 0, -1),
                 lambda d: ('projector_focal_distance', positive(d, 0.1)))
    if smallest > 0.0 and parm('edge_scale_right') > 0.0:
        shape.handle('Edge', place(size['right'] + edge['right'], size['top'] / 2.0), place(1, 0, 0.0, 1.0),
                     lambda d: ('edge', min(1.0, positive(d / scale - size['right'])
                                            / (smallest * parm('edge_scale_right')))))
    return shape


def cookie(parm):
    shape = Shape()
    mode = parm('projector_type')
    if mode == 2:
        shape.lines += sphere(1.0)
        return shape
    aspect = parm('projector_pixel_aspect_ratio') or 1.0
    perspective = mode == 0
    ratio = 0.5 / max(parm('projector_focal'), 0.1) if perspective else 0.5
    half = max(parm('projector_film_width_aperture'), 0.01) * ratio

    def frame(z):
        x = half * (z if perspective else 1.0)
        y = x / aspect
        return [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, -z)]

    shape.lines.append(frame(1.0))
    shape.soft += [[start, end] for start, end in zip(frame(0.0)[:4], frame(3.0)[:4])]
    shape.handle('Width', (half, 0, -1), (1, 0, 0),
                 lambda d: ('projector_film_width_aperture', positive(d / ratio, 0.01)))
    if any(parm(name) > 0.0 for name in ('blur_near_value', 'blur_mid_value', 'blur_far_value')):
        for label, name in (('Blur Near', 'blur_near_distance'), ('Blur Middle', 'blur_midpoint'),
                            ('Blur Far', 'blur_far_distance')):
            shape.soft.append(frame(parm(name)))
            shape.handle(label, (0, 0, -parm(name)), (0, 0, -1), lambda d, name=name: (name, positive(d)))
    return shape


def color_ramp(parm):
    shape = Shape(follows_light=not parm('use_xform'))
    begin, end = parm('begin_distance'), parm('end_distance')
    if parm('mode') == 0:
        shape.soft += sphere(begin)
        shape.lines += sphere(end)
    else:
        size = max(abs(end - begin) / 2.0, 0.1)
        square = ((-size, -size), (size, -size), (size, size), (-size, size), (-size, -size))
        shape.soft.append([(x, y, -begin) for x, y in square])
        shape.lines.append([(x, y, -end) for x, y in square])
    shape.soft.append([(0, 0, -begin), (0, 0, -end)])
    shape.handle('Begin', (0, 0, -begin), (0, 0, -1), lambda d: ('begin_distance', min(positive(d), end - 0.001)))
    shape.handle('End', (0, 0, -end), (0, 0, -1), lambda d: ('end_distance', max(d, begin + 0.001)))
    return shape


def decay(parm):
    shape = Shape(follows_light=True)
    limits = ['near_start', 'near_end'] if parm('falloff_near') else []
    limits += ['far_start', 'far_end'] if parm('falloff_far') else []
    for i, name in enumerate(limits):
        value = parm(name)
        dark = name in ('near_start', 'far_end')
        (shape.soft if dark else shape.lines).extend(sphere(value))
        low = parm(limits[i - 1]) if i else 0.0
        high = parm(limits[i + 1]) if i + 1 < len(limits) else float('inf')
        shape.handle(name.replace('_', ' ').title(), (0, 0, -value), (0, 0, -1),
                     lambda d, name=name, low=low, high=high: (name, min(max(d, low), high)))
    return shape


_vdb_bounds = {}


def vdb(parm):
    shape = Shape()
    path = parm('vdb_map')
    if path not in _vdb_bounds:
        geometry = hou.Geometry()
        try:
            geometry.loadFromFile(path)
            box = geometry.boundingBox()
        except hou.Error:
            box = hou.BoundingBox(-0.5, -0.5, -0.5, 0.5, 0.5, 0.5)
        _vdb_bounds[path] = (box.minvec(), box.maxvec())
    (x0, y0, z0), (x1, y1, z1) = _vdb_bounds[path]
    for z in (z0, z1):
        shape.lines.append([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z), (x0, y0, z)])
    shape.lines += [[(x, y, z0), (x, y, z1)] for x in (x0, x1) for y in (y0, y1)]
    return shape


def intensity(parm):
    """Has no shape. It acts on every surface its light reaches."""
    return Shape(follows_light=True)


SHAPES = {
    'RodLightFilter': rod,
    'BarnDoorLightFilter': barndoor,
    'CookieLightFilter_v2': cookie,
    'ColorRampLightFilter': color_ramp,
    'DecayLightFilter': decay,
    'IntensityLightFilter': intensity,
    'VdbLightFilter': vdb,
}


def build_shape(node):
    name = node.evalParm('filter')
    return SHAPES[name](lambda parm: node.evalParm(name + '_' + parm))


def shape_transform(node, shape):
    if not shape.follows_light:
        return loputils.getPrimXform(node, node.evalParm('primpath')) or hou.hmath.identityTransform()
    stage = node.stage()
    path = node.evalParm('primpath')
    for prim in stage.Traverse() if stage else ():
        light = UsdLux.LightAPI(prim)
        if light and path in [str(target) for target in light.GetFiltersRel().GetTargets()]:
            parts = loputils.getPrimXform(node, str(prim.GetPath())).explode()
            # MoonRay ignores the scale of the light here
            return hou.hmath.buildTransform({'translate': parts['translate'], 'rotate': parts['rotate']})
    return None


def curves(lines):
    geometry = hou.Geometry()
    for line in lines:
        polygon = geometry.createPolygon(is_closed=False)
        for point in geometry.createPoints([hou.Vector3(position) for position in line]):
            polygon.addVertex(point)
    return geometry


def filter_node(kwargs):
    """Houdini passes no node when the tool is chosen in the viewport, so use the selected filter."""
    node = kwargs.get('node')
    if node is not None:
        return node
    for node in reversed(hou.selectedNodes()):
        if node.parm('filter') is not None and node.type().name().startswith('DW_MOONRAY::moonraylightfilter'):
            return node
    return None


class State(object):
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)
        self.transform_handle = hou.Handle(self.scene_viewer, 'Transform')
        line = hou.drawableGeometryType.Line
        self.outline = hou.GeometryDrawable(self.scene_viewer, line, 'moonray_filter_outline',
                                            params={'color1': OUTLINE, 'line_width': 2.0, 'fade_factor': 0.5})
        self.soft = hou.GeometryDrawable(self.scene_viewer, line, 'moonray_filter_soft',
                                         params={'color1': SOFT, 'fade_factor': 0.5})
        self.cursor = ru.CursorLabel(self.scene_viewer)
        self.dragger = hou.ViewerStateDragger('moonray_filter_dragger')
        self.dragged = None

    def show(self, visible):
        self.outline.show(visible)
        self.soft.show(visible)
        self.cursor.show(False)
        self.transform_handle.show(visible)
        for i in range(HANDLES):
            self.state_gadgets['size%d' % i].show(visible)

    def onGenerate(self, kwargs):
        self.onEnter(kwargs)

    def onEnter(self, kwargs):
        for i in range(HANDLES):
            self.state_gadgets['size%d' % i].setParams({
                'draw_color': OUTLINE, 'locate_color': (1, 1, 1, 1), 'pick_color': (1, 1, 1, 1), 'radius': 9.0})
        self.show(True)
        self.scene_viewer.setPromptMessage('Drag the dots to change the size of the light filter.')

    def onResume(self, kwargs):
        self.show(True)

    def onInterrupt(self, kwargs):
        self.endDrag()
        self.show(False)

    def onExit(self, kwargs):
        self.endDrag()
        self.show(False)

    def endDrag(self):
        if self.dragged is not None:
            self.dragged = None
            self.dragger.endDrag()
            self.scene_viewer.endStateUndo()

    def onMouseEvent(self, kwargs):
        event = kwargs['ui_event']
        reason = event.reason()
        gadget = self.state_context.gadget()
        if self.dragged is None and not (gadget or '').startswith('size'):
            self.cursor.show(False)
            return False

        node = filter_node(kwargs)
        if node is None:
            return False
        shape = build_shape(node)
        if self.dragged is None:
            index = int(gadget[len('size'):])
            transform = shape_transform(node, shape)
            if transform is None or index >= len(shape.handles):
                return False
            label, position, direction, apply = shape.handles[index]
            if reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
                self.scene_viewer.beginStateUndo('Change Light Filter ' + label)
                self.dragger.startDragAlongLine(event, position * transform,
                                                direction.multiplyAsDir(transform).normalized())
                self.dragged = (index, transform.inverted())
        if self.dragged is not None:
            index, inverse = self.dragged
            if index >= len(shape.handles):
                self.endDrag()
                return False
            label, _, direction, apply = shape.handles[index]
            if reason in (hou.uiEventReason.Active, hou.uiEventReason.Changed):
                position = self.dragger.drag(event)['position'] * inverse
                name, value = apply(position.dot(direction))
                node.parm(node.evalParm('filter') + '_' + name).set(value)
            if reason in (hou.uiEventReason.Changed, hou.uiEventReason.Picked):
                self.endDrag()

        name = apply(position.dot(direction))[0]
        self.cursor.setParams(kwargs)
        parm = node.parm(node.evalParm('filter') + '_' + name)
        self.cursor.setLabel('%s: %.3f' % (parm.description(), parm.eval()))
        self.cursor.show(True)
        return True

    def onDraw(self, kwargs):
        draw_handle, node = kwargs['draw_handle'], filter_node(kwargs)
        if node is None:
            self.transform_handle.show(False)
            self.scene_viewer.setPromptMessage('Select a MoonRay Light Filter node.', hou.promptMessageType.Warning)
            return
        shape = build_shape(node)
        transform = shape_transform(node, shape)
        self.transform_handle.show(not shape.follows_light)
        if transform is None:
            self.scene_viewer.setPromptMessage('Choose the lights that use this filter.', hou.promptMessageType.Warning)
            return
        for drawable, lines in ((self.outline, shape.lines), (self.soft, shape.soft)):
            drawable.setGeometry(curves(lines))
            drawable.setTransform(transform)
            drawable.draw(draw_handle)
        for i in range(HANDLES):
            gadget = self.state_gadgets['size%d' % i]
            geometry = hou.Geometry()
            if i < len(shape.handles):
                geometry.createPoint().setPosition(shape.handles[i][1])
            gadget.setGeometry(geometry)
            gadget.setTransform(transform)
            gadget.draw(draw_handle)
        self.cursor.draw(draw_handle)


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate(STATE, 'MoonRay Light Filter', hou.lopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon('LOP_light')
    for i in range(HANDLES):
        template.bindGadget(hou.drawableGeometryType.Point, 'size%d' % i)
    template.bindHandleStatic('lopxform', 'Transform', [
        ('xOrd', 'trs_order'), ('rOrd', 'xyz_order'), ('scale', 'uniform_scale'),
        ('tx', 'tx'), ('ty', 'ty'), ('tz', 'tz'), ('rx', 'rx'), ('ry', 'ry'), ('rz', 'rz'),
        ('sx', 'sx'), ('sy', 'sy'), ('sz', 'sz')])
    return template
