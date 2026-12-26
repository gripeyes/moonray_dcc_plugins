"""Verify production EXR layers can be read through Houdini 22 Copernicus."""
from pathlib import Path
import json
import os
import hou
OUT=Path(os.environ.get('MOONRAY_RENDERVARS_TEST_DIR','/Applications/MoonRay/runtime-fixtures/moonray_rendervars'))
net=hou.node('/obj').createNode('copnet','moonray_aov_readback')
file=net.createNode('file')
file.parm('filename').set(str(OUT/'combined.exr'))
file.parm('addaovs').pressButton()
file.cook(force=True)
assert not file.errors(),file.errors()
layers={}
for i in range(1,file.evalParm('aovs')+1):
    name=file.evalParm('aov%d'%i)
    layer=file.layer(i-1)
    layers[name]={'resolution':layer.bufferResolution(),
                  'channels':layer.channelCount(),
                  'center':layer.bufferIndexV4(16,16)}
    layer.close()
assert len(layers)==38,layers.keys()
assert abs(layers['custom_primvar']['center'][0]-0.375)<1e-6,layers['custom_primvar']
assert layers['C']['channels']==4
assert layers['N']['channels']==3
assert layers['St']['channels']==2
(OUT/'copernicus_read_report.json').write_text(json.dumps(layers,indent=2)+'\n')
print('PASS Copernicus:',len(layers),'layers; RGBA beauty, RGB normal, UV St; custom primvar 0.375')
