"""Run with hython to validate the optional standard-LOP preview setup.

Checks USD relationships and recooks; does not verify GUI pixel presentation.
"""
from pathlib import Path
import os
import hou
from pxr import UsdRender
hou.hda.installFile(str(Path(__file__).resolve().parents[1] / 'otls/Lop::DW_MOONRAY::moonrayrendervars::1.hda'))
output = Path(os.environ.get('MOONRAY_RENDERVARS_TEST_DIR', '/tmp/moonray_rendervars'))
output.mkdir(parents=True, exist_ok=True)
owner=hou.node('/stage').createNode('DW_MOONRAY::moonrayrendervars::1')
owner.parm('enable_material_normal').set(1)
owner.parm('enable_material_matte').set(1)
owner.parm('setup_preview').pressButton()
active=hou.node('/stage').displayNode()
assert active.type().name()=='configurelayer'
count=len(hou.node('/stage').children())
owner.parm('setup_preview').pressButton()
assert len(hou.node('/stage').children())==count
stage=active.stage()
path=stage.GetMetadata('renderSettingsPrimPath')
assert path
settings=UsdRender.Settings.Get(stage,path)
product=UsdRender.Product.Get(stage,settings.GetProductsRel().GetTargets()[0])
assert product.GetProductTypeAttr().Get()=='raster'
assert sorted(str(x) for x in product.GetOrderedVarsRel().GetTargets())==['/Render/Vars/material_matte','/Render/Vars/material_normal']
owner.parm('enable_beauty').set(1)
owner.parm('enable_N').set(1)
stage=active.stage()
settings=UsdRender.Settings.Get(stage,stage.GetMetadata('renderSettingsPrimPath'))
product=UsdRender.Product.Get(stage,settings.GetProductsRel().GetTargets()[0])
assert str(product.GetOrderedVarsRel().GetTargets()[0])=='/Render/Vars/beauty'
owner.parm('enable_beauty').set(0)
owner.parm('enable_N').set(0)
assert not product.GetProductNameAttr().HasAuthoredValueOpinion() or not product.GetProductNameAttr().Get()
owner.parm('varsroot').set('/Render/TestVars')
owner.parm('enable_material_matte').set(0)
stage=active.stage()
settings=UsdRender.Settings.Get(stage,stage.GetMetadata('renderSettingsPrimPath'))
product=UsdRender.Product.Get(stage,settings.GetProductsRel().GetTargets()[0])
assert [str(x) for x in product.GetOrderedVarsRel().GetTargets()]==['/Render/TestVars/material_normal']
assert not active.errors(),active.errors()
hou.hipFile.save(str(output / 'preview_setup.hip'))
hou.hipFile.load(hou.hipFile.path(),suppress_save_prompt=True)
assert hou.node('/stage').displayNode().stage().GetMetadata('renderSettingsPrimPath')==path
print('PASS: preview relationships, toggle/root recook, repeated click, save/reopen')
