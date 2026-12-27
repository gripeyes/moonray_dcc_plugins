# SPDX-License-Identifier: Apache-2.0
"""Run in hython with this checkout's Houdini package and generated panels."""
import math
from types import SimpleNamespace

import hou
import moonray_spread as spread


def test_spread():
    light = hou.node('/stage').createNode('light')
    try:
        labels = light.parm('lighttype').menuLabels()
        control = light.parm(hou.text.encodeParm('moonray:spread_control'))
        for label in ('Rectangle', 'Disk'):
            light.parm('lighttype').set(labels.index(label))
            light.updateParmStates()
            assert not light.parm('moonray_drag_spread').isHidden()
            for value in (0., .1, .5, .99, 1.):
                spread.set_spread(light, value)
                args, _ = spread.read_light(light)
                assert abs(args[4] - value) < 1.e-6
                for unit in (.01, 1.):
                    lines, tip = spread.guide(*args[:-1], 1/unit)
                    assert lines[0][0] == lines[0][-1]
                    recovered = math.atan2(1/unit + tip[2], -tip[2])*2/math.pi
                    assert abs(recovered - value) < 1.e-6

            # Drive the event handler with known world coordinates, without a GL viewer.
            undo = []
            state = object.__new__(spread.State)
            state.drag = None
            state.state_context = SimpleNamespace(gadget=lambda: 'spread')
            state.scene_viewer = SimpleNamespace(
                currentNode=lambda: light, setPromptMessage=lambda *a: None,
                beginStateUndo=undo.append, endStateUndo=undo.pop)
            state.dragger = SimpleNamespace(
                startDragAlongLine=lambda *a: None, endDrag=lambda: None,
                drag=lambda e: {'position': hou.Vector3((0., 0., -args[-1]/2))})
            for reason in (hou.uiEventReason.Start, hou.uiEventReason.Active, hou.uiEventReason.Changed):
                assert state.onMouseEvent({'ui_event': SimpleNamespace(reason=lambda: reason)})
            assert not undo and state.drag is None
            assert abs(spread.read_light(light)[0][4] - .5) < 1.e-6
            control.set('none')
            assert spread.read_light(light)[0][4] == 1.
            prim = light.stage().GetPrimAtPath(light.evalParm('primpath'))
            assert not prim.GetAttribute('moonray:spread')
    finally:
        light.destroy()


if __name__ == '__main__':
    test_spread()
