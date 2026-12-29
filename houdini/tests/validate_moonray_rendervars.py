"""Run with hython. Produces USD fixtures for production Hydra render checks."""
from pathlib import Path
import sys
import os
import hou
from pxr import Sdf, Usd, UsdGeom, UsdLux, UsdRender, UsdShade, Gf
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT / 'scripts'))
from build_moonray_rendervars import PRESETS, TYPE, ASSET, HALF_TYPES
OUT = Path(os.environ.get('MOONRAY_RENDERVARS_TEST_DIR','/Applications/MoonRay/runtime-fixtures/moonray_rendervars'))
OUT.mkdir(parents=True,exist_ok=True)
hou.hda.installFile(str(ASSET))
upstream=hou.node('/stage').createNode('pythonscript','input_stage')
upstream.parm('python').set("from pxr import UsdGeom; UsdGeom.Xform.Define(hou.pwd().editableStage(), '/Upstream')")
node=hou.node('/stage').createNode(TYPE)
node.setInput(0,upstream)
assert not node.errors()
assert not [p for p in node.stage().Traverse() if p.IsA(UsdRender.Var)]
for key,*_ in PRESETS:
    node.parm('enable_'+key).set(1)
    stage=node.stage()
    assert not node.errors(), node.errors()
    names=['cryptomatte%02d'%n for n in range(3)] if key == 'cryptomatte' else [key]
    for name in names:
        assert stage.GetPrimAtPath('/Render/Vars/'+name), name
    node.parm('enable_'+key).set(0)
    for name in names:
        assert not node.stage().GetPrimAtPath('/Render/Vars/'+name), name
node.parm('varsroot').set('/Test/Vars')
node.parm('enable_beauty').set(1)
assert node.stage().GetPrimAtPath('/Test/Vars/beauty').GetAttribute('dataType').Get()=='color4f'
node.parm('varsroot').set('/Render/Vars')
node.parm('custom_count').set(1)
node.parm('custom_name1').set('beauty')
node.parm('custom_source1').set('C.*')
node.stage()
assert node.errors(), 'duplicate name accepted'
node.parm('custom_name1').set('test')
node.parm('custom_source1').set('')
node.stage()
assert node.errors(), 'empty expression accepted'
node.parm('custom_count').set(0)
node.stage()
assert not node.errors(),node.errors()

def scene(stage, paths, output):
    camera=UsdGeom.Camera.Define(stage,'/Camera')
    camera.AddTranslateOp().Set(Gf.Vec3d(0,0,6))
    camera.CreateShutterOpenAttr().Set(-0.25)
    camera.CreateShutterCloseAttr().Set(0.25)
    sphere=UsdGeom.Sphere.Define(stage,'/Sphere')
    translate=sphere.AddTranslateOp()
    translate.Set(Gf.Vec3d(-0.1,0,0),0.75)
    translate.Set(Gf.Vec3d(0.1,0,0),1.25)
    pv=UsdGeom.PrimvarsAPI(sphere).CreatePrimvar('test_float',Sdf.ValueTypeNames.Float,UsdGeom.Tokens.constant)
    pv.Set(0.375)
    UsdGeom.PrimvarsAPI(sphere).CreatePrimvar('cryptoId',Sdf.ValueTypeNames.Float,UsdGeom.Tokens.constant).Set(1.0)
    light=UsdLux.DomeLight.Define(stage,'/Dome')
    light.CreateIntensityAttr().Set(1)
    material=UsdShade.Material.Define(stage,'/Material')
    shader=UsdShade.Shader.Define(stage,'/Material/Shader')
    shader.CreateIdAttr('UsdPreviewSurface')
    shader.CreateInput('diffuseColor',Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0.2,0.5,0.8))
    shader.CreateInput('roughness',Sdf.ValueTypeNames.Float).Set(0.4)
    shader.CreateInput('emissiveColor',Sdf.ValueTypeNames.Color3f).Set(Gf.Vec3f(0.1,0.02,0.01))
    material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(),'surface')
    UsdShade.MaterialBindingAPI.Apply(sphere.GetPrim()).Bind(material)
    product=UsdRender.Product.Define(stage,'/Render/Product')
    product.CreateProductNameAttr().Set(str(output))
    product.CreateOrderedVarsRel().SetTargets(paths)
    settings=UsdRender.Settings.Define(stage,'/Render/Settings')
    settings.CreateCameraRel().SetTargets(['/Camera'])
    settings.CreateProductsRel().SetTargets([product.GetPath()])
    settings.CreateResolutionAttr().Set(Gf.Vec2i(32,32))
    settings.GetPrim().CreateAttribute('moonray:sceneVariable:deep_id_attribute_names',Sdf.ValueTypeNames.StringArray).Set(['cryptoId'])
    settings.GetPrim().CreateAttribute('moonray:sceneVariable:pixel_samples',Sdf.ValueTypeNames.Int).Set(4)
    stage.SetMetadata('renderSettingsPrimPath',str(settings.GetPath()))

for key,*_ in PRESETS:
    for k,*_ in PRESETS: node.parm('enable_'+k).set(k==key)
    stage=Usd.Stage.CreateInMemory()
    stage.GetRootLayer().TransferContent(node.stage().Flatten())
    scene(stage,['/Render/Vars/'+key],OUT/(key+'.exr'))
    stage.GetRootLayer().Export(str(OUT/(key+'.usda')))
for key,*_ in PRESETS: node.parm('enable_'+key).set(1)
node.parm('custom_count').set(5)
for i,(name,kind,expression,dtype) in enumerate([
    ('custom_lpe','lpe','C.*','color3f'),('custom_material','material','albedo','color3f'),
    ('custom_primvar','primvar','test_float','float'),
    ('custom_visibility','visibility','C[<T.><RS>]*[<R[DG]><TD>][LO]','float2'),
    ('custom_extra','extra',"C'U:bg_white'",'color3f')],1):
    for parm,value in [('name',name),('kind',kind),('source',expression),('type',dtype)]:
        node.parm('custom_%s%d'%(parm,i)).set(value)
stage=Usd.Stage.CreateInMemory()
stage.GetRootLayer().TransferContent(node.stage().Flatten())
assert not node.errors(),node.errors()
paths=[p.GetPath() for p in stage.Traverse() if p.IsA(UsdRender.Var)]
assert len(paths)==len(PRESETS)+7    # Cryptomatte makes three
scene(stage,paths,OUT/'combined.exr')
stage.GetRootLayer().Export(str(OUT/'combined.usda'))
node_path=node.path()
for path in paths:
    if not path.name.startswith('custom_'):
        continue
    single=Usd.Stage.CreateInMemory()
    single.GetRootLayer().TransferContent(stage.Flatten())
    for other in paths:
        if other != path: single.RemovePrim(other)
    product=UsdRender.Product(single.GetPrimAtPath('/Render/Product'))
    product.CreateProductNameAttr().Set(str(OUT/(path.name+'.exr')))
    product.CreateOrderedVarsRel().SetTargets([path])
    single.GetRootLayer().Export(str(OUT/(path.name+'.usda')))
for key,label,dtype,*_ in PRESETS:
    if dtype in HALF_TYPES and key != 'wireframe': node.parm('precision_'+key).set('half')
for i in range(1,6):
    if node.evalParm('custom_type%d'%i) in HALF_TYPES: node.parm('custom_precision%d'%i).set('half')
half=Usd.Stage.CreateInMemory()
half.GetRootLayer().TransferContent(node.stage().Flatten())
scene(half,paths,OUT/'combined_half.exr')
half.GetRootLayer().Export(str(OUT/'combined_half.usda'))
hou.hipFile.save(str(OUT/'roundtrip.hip'))
hou.hipFile.load(str(OUT/'roundtrip.hip'),suppress_save_prompt=True)
assert len([p for p in hou.node(node_path).stage().Traverse() if p.IsA(UsdRender.Var)])==len(paths)
print('PASS: presets, toggles, paths, invalid inputs, custom AOVs and save/reopen;',len(paths),'combined vars')
