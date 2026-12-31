# Copyright 2026 DreamWorks Animation LLC
# SPDX-License-Identifier: Apache-2.0
"""Viewer state of the MoonRay Atmosphere LOP, embedded in its asset.

Outlines the fog box, with a handle on each side, a line as long as the
visibility and the size of the noise.
"""
import math

import hou
import resourceutils as ru

STATE = 'moonray_lop_atmosphere'
OUTLINE = (0.45, 0.8, 1.0, 1.0)
SOFT = (0.45, 0.8, 1.0, 0.4)
SIDES = [(axis, sign) for axis in range(3) for sign in (1, -1)]
HANDLES = [('XYZ'[axis] + (' Side +' if sign > 0 else ' Side -'), 'side%d' % i) for i, (axis, sign) in enumerate(SIDES)]
HANDLES += [('Visibility', 'visibility'), ('Noise Size', 'noisesize')]


def frame(node):
    """Turned and moved like the box, but in scene units."""
    return hou.hmath.buildTransform(
        {'translate': node.evalParmTuple('t'), 'rotate': node.evalParmTuple('r'), 'scale': (1, 1, 1)},
        transform_order='srt', rotate_order=node.evalParm('rOrd'))


def half_size(node):
    return [abs(value * node.evalParm('scale')) / 2.0 for value in node.evalParmTuple('s')]


def handles(node):
    """Position and direction of every handle in the space of the box."""
    # Another order skews the box. Then only the transform handle fits.
    if node.evalParm('xOrd') != 'srt':
        return {}
    half = half_size(node)
    result = {}
    for i, (axis, sign) in enumerate(SIDES):
        direction = [0.0, 0.0, 0.0]
        direction[axis] = float(sign)
        result['side%d' % i] = (hou.Vector3([value * half[axis] for value in direction]), hou.Vector3(direction))
    bottom = -half[1]
    result['visibility'] = (hou.Vector3(-half[0] + node.evalParm('visibility'), bottom, half[2]), hou.Vector3(1, 0, 0))
    if node.evalParm('noise'):
        result['noisesize'] = (hou.Vector3(node.evalParm('noisesize') / 2.0, 0, 0), hou.Vector3(1, 0, 0))
    return result


def lines(node):
    if node.evalParm('xOrd') != 'srt':
        return [], []
    x, y, z = half_size(node)
    outline = [[(-x, j, -z), (x, j, -z), (x, j, z), (-x, j, z), (-x, j, -z)] for j in (-y, y)]
    outline += [[(i, -y, k), (i, y, k)] for i in (-x, x) for k in (-z, z)]
    soft = [[(-x, -y, z), (-x + node.evalParm('visibility'), -y, z)]]
    if node.evalParm('noise'):
        radius = node.evalParm('noisesize') / 2.0
        for axis in range(3):
            ring = []
            for i in range(49):
                point = [radius * math.cos(math.pi * i / 24.0), radius * math.sin(math.pi * i / 24.0)]
                point.insert(axis, 0.0)
                ring.append(point)
            soft.append(ring)
    return outline, soft


def move_side(node, index, start, position):
    """Moves one side. The other side stays where it is."""
    axis, sign = SIDES[index]
    transform, half = start
    distance = max(sign * position[axis], 0.001 - half[axis])
    size = half[axis] + distance
    center = [0.0, 0.0, 0.0]
    center[axis] = sign * (distance - half[axis]) / 2.0
    scale = node.evalParm('scale') or 1.0
    node.parm('s' + 'xyz'[axis]).set(size / abs(scale))
    node.parmTuple('t').set(hou.Vector3(center) * transform)


def curves(items):
    geometry = hou.Geometry()
    for line in items:
        polygon = geometry.createPolygon(is_closed=False)
        for point in geometry.createPoints([hou.Vector3(position) for position in line]):
            polygon.addVertex(point)
    return geometry


def fog_node(kwargs):
    """Houdini passes no node when the tool is chosen in the viewport, so use the selected one."""
    node = kwargs.get('node')
    if node is not None:
        return node
    for node in reversed(hou.selectedNodes()):
        if node.type().name().startswith('DW_MOONRAY::moonrayatmosphere'):
            return node
    return None


class State(object):
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)
        self.transform_handle = hou.Handle(self.scene_viewer, 'Transform')
        line = hou.drawableGeometryType.Line
        self.outline = hou.GeometryDrawable(self.scene_viewer, line, 'moonray_fog_outline',
                                            params={'color1': OUTLINE, 'line_width': 2.0, 'fade_factor': 0.5})
        self.soft = hou.GeometryDrawable(self.scene_viewer, line, 'moonray_fog_soft',
                                         params={'color1': SOFT, 'line_width': 2.0, 'fade_factor': 0.7})
        self.cursor = ru.CursorLabel(self.scene_viewer)
        self.dragger = hou.ViewerStateDragger('moonray_fog_dragger')
        self.dragged = None

    def show(self, visible):
        self.outline.show(visible)
        self.soft.show(visible)
        self.cursor.show(False)
        self.transform_handle.show(visible)
        for _, name in HANDLES:
            self.state_gadgets[name].show(visible)

    def onGenerate(self, kwargs):
        self.onEnter(kwargs)

    def onEnter(self, kwargs):
        for _, name in HANDLES:
            self.state_gadgets[name].setParams({
                'draw_color': OUTLINE, 'locate_color': (1, 1, 1, 1), 'pick_color': (1, 1, 1, 1), 'radius': 9.0})
        self.show(True)
        self.scene_viewer.setPromptMessage(
            'Drag the dots to change the sides, the visibility and the size of the noise. Scroll on a dot to change '
            'the visibility.')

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

    def label(self, node, name):
        if name.startswith('side'):
            axis = SIDES[int(name[4:])][0]
            return 'Size %s: %.3f' % ('XYZ'[axis], 2.0 * half_size(node)[axis])
        parm = node.parm(name)
        return '%s: %.3f' % (parm.description(), parm.eval())

    def onMouseWheelEvent(self, kwargs):
        node = fog_node(kwargs)
        if node is None or self.state_context.gadget() not in dict((name, 1) for _, name in HANDLES):
            return False
        amount = kwargs['ui_event'].device().mouseWheel()
        if not amount:
            return False
        with hou.undos.group('Change Fog Visibility'):
            node.parm('visibility').set(node.evalParm('visibility') * (1.1 if amount > 0 else 1.0 / 1.1))
        self.cursor.setLabel(self.label(node, 'visibility'))
        return True

    def onMouseEvent(self, kwargs):
        event = kwargs['ui_event']
        reason = event.reason()
        gadget = self.state_context.gadget()
        names = [name for _, name in HANDLES]
        if self.dragged is None and gadget not in names:
            self.cursor.show(False)
            return False
        node = fog_node(kwargs)
        if node is None:
            return False
        if self.dragged is None and reason in (hou.uiEventReason.Start, hou.uiEventReason.Picked):
            transform = frame(node)
            position, direction = handles(node)[gadget]
            self.scene_viewer.beginStateUndo('Change Fog ' + dict((n, l) for l, n in HANDLES)[gadget])
            self.dragger.startDragAlongLine(event, position * transform,
                                            direction.multiplyAsDir(transform).normalized())
            self.dragged = (gadget, transform, half_size(node))
        if self.dragged is not None:
            gadget, transform, half = self.dragged
            if reason in (hou.uiEventReason.Active, hou.uiEventReason.Changed):
                position = self.dragger.drag(event)['position'] * transform.inverted()
                if gadget == 'visibility':
                    node.parm('visibility').set(max(position[0] + half[0], 0.01))
                elif gadget == 'noisesize':
                    node.parm('noisesize').set(max(2.0 * position[0], 0.01))
                else:
                    move_side(node, int(gadget[4:]), (transform, half), position)
            if reason in (hou.uiEventReason.Changed, hou.uiEventReason.Picked):
                self.endDrag()
        self.cursor.setParams(kwargs)
        self.cursor.setLabel(self.label(node, gadget))
        self.cursor.show(True)
        return True

    def onDraw(self, kwargs):
        draw_handle, node = kwargs['draw_handle'], fog_node(kwargs)
        if node is None:
            self.transform_handle.show(False)
            self.scene_viewer.setPromptMessage('Select a MoonRay Atmosphere node.', hou.promptMessageType.Warning)
            return
        transform = frame(node)
        for drawable, items in zip((self.outline, self.soft), lines(node)):
            drawable.setGeometry(curves(items))
            drawable.setTransform(transform)
            drawable.draw(draw_handle)
        places = handles(node)
        for _, name in HANDLES:
            geometry = hou.Geometry()
            if name in places:
                geometry.createPoint().setPosition(places[name][0])
            gadget = self.state_gadgets[name]
            gadget.setGeometry(geometry)
            gadget.setTransform(transform)
            gadget.draw(draw_handle)
        self.cursor.draw(draw_handle)


def createViewerStateTemplate():
    template = hou.ViewerStateTemplate(STATE, 'MoonRay Atmosphere', hou.lopNodeTypeCategory())
    template.bindFactory(State)
    template.bindIcon('SOP_volume')
    for _, name in HANDLES:
        template.bindGadget(hou.drawableGeometryType.Point, name)
    template.bindHandleStatic('lopxform', 'Transform', [
        ('xOrd', 'trs_order'), ('rOrd', 'xyz_order'), ('scale', 'uniform_scale'),
        ('tx', 'tx'), ('ty', 'ty'), ('tz', 'tz'), ('rx', 'rx'), ('ry', 'ry'), ('rz', 'rz'),
        ('sx', 'sx'), ('sy', 'sy'), ('sz', 'sz')])
    return template
