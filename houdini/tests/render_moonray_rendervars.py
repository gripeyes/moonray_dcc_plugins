"""Render generated fixtures with husk; inspect every EXR part using OpenImageIO.

Run after validate_moonray_rendervars.py, using a Python with OpenImageIO.
Each render is bounded so an Arras failure cannot hang the validation suite.
"""
import concurrent.futures
import json
import os
from pathlib import Path
import signal
import subprocess
import OpenImageIO as oiio

OUT=Path(os.environ.get('MOONRAY_RENDERVARS_TEST_DIR','/Applications/MoonRay/runtime-fixtures/moonray_rendervars'))
HUSK=os.environ.get('MOONRAY_TEST_HUSK','/Applications/Houdini/Current/Frameworks/Houdini.framework/Versions/Current/Resources/bin/husk')

def render(path):
    log=path.with_suffix('.log')
    output=path.with_suffix('.exr')
    output.unlink(missing_ok=True)
    env=os.environ.copy()
    env['HDMOONRAY_RDLA_OUTPUT']=str(path.with_suffix('.rdla'))
    with log.open('w') as handle:
        process=subprocess.Popen([HUSK,'-R','HdMoonrayRendererPlugin','--headlight','none',
            '--no-mplay','--make-output-path','--fast-exit','1','--settings','/Render/Settings',
            '-f','1',str(path)],stdout=handle,stderr=subprocess.STDOUT,start_new_session=True,env=env)
        try: code=process.wait(timeout=45)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid,signal.SIGTERM)
            try: process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL)
                process.wait()
            code='timeout'
    parts=[]
    if output.exists():
        image=oiio.ImageInput.open(str(output))
        index=0
        while image.seek_subimage(index,0):
            spec=image.spec()
            stats=oiio.ImageBufAlgo.computePixelStats(oiio.ImageBuf(str(output),index,0))
            parts.append({'name':spec.get_string_attribute('oiio:subimagename'),
                'channels':list(spec.channelnames), 'format':str(spec.format),
                'min':list(stats.min),
                'max':list(stats.max),
                'nonzero':any(v != 0 for v in stats.min) or any(v != 0 for v in stats.max),
                'nan':list(stats.nancount),
                'crypto_metadata':[a.name for a in spec.extra_attribs if a.name.startswith('cryptomatte/')]})
            index+=1
        image.close()
    result={'fixture':path.stem,'exit':code,'parts':parts}
    print(path.stem,code,[(p['name'],p['nonzero']) for p in parts],flush=True)
    return result

if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(render,sorted(OUT.glob('*.usda'))))
    (OUT/'render_report.json').write_text(json.dumps(results,indent=2)+'\n')
