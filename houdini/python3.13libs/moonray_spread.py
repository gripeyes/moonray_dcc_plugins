# SPDX-License-Identifier: Apache-2.0
"""Solaris Light LOP spread handle. All edits go to the existing USD control."""
import math

import hou
from pxr import UsdGeom

STATE = 'moonray_area_spread'
GOLD = (1.0, 0.8, 0.0, 1.0)
_registered = False


def footprint(width, height, radius, circular, reach, depth):
    """Boundary of emitter plus angular support at a plane along local -Z."""
    # A disk with square spread is a rounded square. A rectangle with
    # circular spread has the opposite construction.
    x = width / 2 + (0 if circular else reach)
    y = height / 2 + (0 if circular else reach)
    r = radius + (reach if circular else 0)
    points = []
    for i, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        for j in range(17 if r else 1):
            t = (i + j / 16) * math.pi / 2
            points.append((sx*x + r*math.cos(t), sy*y + r*math.sin(t), -depth))
    return points


def read_light(node):
    path = node.evalParm('primpath')
    stage = node.stage()
    if not stage or not path.startswith('/') or ' ' in path:
        raise ValueError('Choose a single light path.')
    prim = stage.GetPrimAtPath(path)
    if not prim:
        raise ValueError('Select a single light on its Light LOP.')

    def get(name, default=None):
        attr = prim.GetAttribute(name)
        value = attr.Get(hou.frame()) if attr else None
        return default if value is None else value

    def native(name, default=None):
        return get('moonray:' + name, get('inputs:moonray:' + name, default))

    kind = native('class', prim.GetTypeName())
    shaped = native('use_shaping', False) and kind != 'PortalLight'
    if kind == 'DiskLight' and not native('class') and not shaped and not native('use_ies') and any(
            get('inputs:shaping:cone:' + n) is not None for n in ('angle', 'softness')):
        raise ValueError('This disk renders as a spot. Enable Use Shaping for an area beam.')
    if kind == 'DiskLight':
        w = h = 0.
        r = native('radius', get('inputs:radius', .5))
    elif kind in ('RectLight', 'PortalLight'):
        w = native('width', get('inputs:width', 1.))
        h = native('height', get('inputs:height', 1.))
        r = 0.
    else:
        raise ValueError('Choose a rectangle, disk or portal area light.')
    spread = native('spread', get('inputs:shaping:cone:angle', 90.) / 90.)
    matrix = UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(hou.frame())
    # Explicit indices avoid expensive out-of-bounds exceptions in the host iterators.
    transform = hou.Matrix4(tuple(matrix[i, j] for i in range(4) for j in range(4)))
    axes = transform.extractScales()
    scale = (axes[0], axes[1], axes[2])
    if min(scale) <= 0 or max(scale) > 1.00001 * min(scale):
        raise ValueError('Use a positive uniform light scale to preview the beam.')
    side = native('sidedness', 'regular')
    if side in ('reverse', 1):
        transform = hou.hmath.buildRotate((180., 0., 0.)) * transform
    elif side not in ('regular', 0):
        raise ValueError('The spread guide requires a single emitting side.')
    length = 1.0 / (UsdGeom.GetStageMetersPerUnit(stage) * scale[0])
    return (w, h, r, shaped, max(0., min(1., spread)), length), transform


def guide(w, h, r, circular, spread, length):
    theta = spread * math.pi / 2
    # Move the reference plane along the axis as the cone widens. The
    # endpoint stays on a straight drag line, even at a full hemisphere.
    reach = length * math.sin(theta) / (math.sin(theta) + math.cos(theta))
    depth = length - reach
    rim = footprint(w, h, r, circular, reach, depth)
    tip = (w/2 + r + reach, 0., -depth)
    lines = [rim + [rim[0]]]
    for x, y in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        origin = (x*(w/2+r), y*(h/2+r), 0.)
        lines.append([origin, (origin[0]+x*reach, origin[1]+y*reach, -depth)])
    return lines, tip


def set_spread(node, value):
    control, parm = (node.parm(hou.text.encodeParm('moonray:spread' + suffix))
                     for suffix in ('_control', ''))
    if not control or not parm or control.isLocked() or parm.isLocked():
        raise ValueError('The MoonRay spread settings must be available and unlocked.')
    if control.evalAsString() not in ('set', 'none') or control.keyframes() or parm.keyframes():
        raise ValueError('Set Spread to Set or Create and edit animated values in the panel.')
    # One cook for the value and its authoring mode.
    edits = {}
    if control.evalAsString() != 'set':
        edits[control.name()] = 'set'
    if abs(parm.eval() - value) > 1.e-7:
        edits[parm.name()] = value
    if edits:
        node.setParms(edits)


class State:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)
        self.outline = hou.GeometryDrawable(self.scene_viewer, hou.drawableGeometryType.Line,
                                            STATE, params={'color1': GOLD, 'line_width': 2.})
        self.dragger = hou.ViewerStateDragger(STATE)
        self.drag = self.cached = None

    def onEnter(self, kwargs):
        self.state_gadgets['spread'].setParams({'draw_color': GOLD, 'radius': 9.,
                                               'locate_color': (1., 1., 1., 1.)})
        self.scene_viewer.setPromptMessage('Drag the gold dot to change MoonRay Spread. Esc exits.')

    def finish(self):
        if self.drag is not None:
            self.drag = None
            self.dragger.endDrag()
            self.scene_viewer.endStateUndo()

    def onInterrupt(self, kwargs):
        self.finish()
        self.outline.show(False)
        self.state_gadgets['spread'].show(False)

    onExit = onInterrupt
    onResume = onEnter

    def onMouseEvent(self, kwargs):
        event = kwargs['ui_event']
        reason = event.reason()
        if self.drag is None and self.state_context.gadget() != 'spread':
            return False
        try:
            if self.drag is None and reason == hou.uiEventReason.Start:
                node = self.scene_viewer.currentNode()
                params, transform = read_light(node)
                _, tip = guide(*params)
                direction = hou.Vector3(1., 0., 1.).multiplyAsDir(transform).normalized()
                self.dragger.startDragAlongLine(event, hou.Vector3(tip)*transform, direction)
                self.scene_viewer.beginStateUndo('Change MoonRay Light Spread')
                self.drag = node, transform.inverted(), params[-1]
            if self.drag and reason in (hou.uiEventReason.Active, hou.uiEventReason.Changed):
                node, inverse, length = self.drag
                point = self.dragger.drag(event)['position'] * inverse
                depth = min(length, max(0., -point[2]))
                value = math.atan2(length-depth, depth) * 2 / math.pi
                set_spread(node, value)
                self.scene_viewer.setPromptMessage('Spread %.3f   |   %.1f° half-angle' % (value, value*90))
            if reason == hou.uiEventReason.Changed:
                self.finish()
        except (ValueError, hou.Error) as error:
            self.finish()
            self.scene_viewer.setPromptMessage(str(error), hou.promptMessageType.Warning)
        return True

    def onDraw(self, kwargs):
        gadget = self.state_gadgets['spread']
        try:
            params, transform = read_light(self.scene_viewer.currentNode())
        except (ValueError, hou.Error, AttributeError) as error:
            self.onInterrupt(kwargs)
            self.scene_viewer.setPromptMessage(str(error), hou.promptMessageType.Warning)
            return
        if params != self.cached:
            lines, tip = guide(*params)
            geo = hou.Geometry()
            for line in lines:
                polygon = geo.createPolygon(is_closed=False)
                for point in geo.createPoints(line):
                    polygon.addVertex(point)
            self.outline.setGeometry(geo)
            point = hou.Geometry()
            point.createPoint().setPosition(tip)
            gadget.setGeometry(point)
            self.cached = params
        for item in (self.outline, gadget):
            item.setTransform(transform)
            item.show(True)
            item.draw(kwargs['draw_handle'])


def activate(node):
    global _registered
    viewer = hou.ui.paneTabOfType(hou.paneTabType.SceneViewer)
    if not viewer or viewer.pwd() != node.parent():
        raise hou.Error('Open a Solaris scene viewer in this network.')
    try:
        read_light(node)
    except ValueError as error:
        raise hou.Error(str(error))
    if not _registered:
        template = hou.ViewerStateTemplate(STATE, 'MoonRay Spread', hou.lopNodeTypeCategory())
        template.bindFactory(State)
        template.bindGadget(hou.drawableGeometryType.Point, 'spread')
        hou.ui.registerViewerState(template)
        _registered = True
    viewer.setCurrentNode(node)
    viewer.setCurrentState(STATE)
