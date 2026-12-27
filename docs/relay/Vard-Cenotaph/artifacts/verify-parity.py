import sys,json,hashlib,tempfile,dataclasses
from pathlib import Path
from src.embroidery.planner import plan_embroidery,plan_embroidery_png,StitchConfig
from src.embroidery.dst_io import export_dst
from src.embroidery.renderer import render_to_png
from src.embroidery.shader import RenderConfig
root=Path.cwd(); target=Path(sys.argv[1])
svg=lambda body,w=100,h=60:f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{body}</svg>'
fixtures={'rects':svg('<rect x="10" y="10" width="40" height="25" fill="#c03"/><rect x="55" y="40" width="35" height="12" fill="#2060c0"/>'),'bar':svg('<rect x="12.5" y="9" width="75" height="2" fill="#c03030"/>',100,20),'hairline':svg('<path d="M12.5 10 H87.5" stroke="#c03030" stroke-width="0.15" fill="none"/>',100,20),'arc':svg('<path d="M12.5 50 A37.5 37.5 0 0 1 87.5 50" stroke="#c03030" stroke-width="3" fill="none"/>')}
cases=[(f'{n}_ws{ws}',v,StitchConfig(work_scale=ws,mm_per_px=.145/ws)) for n,v in fixtures.items() for ws in [1,2,4]]+[(p.stem,p.read_text(encoding='utf-8'),None) for p in sorted((root/'fixtures/showcase_batch').glob('*.svg'))]+[('IlluminatiPNG',None,None)]
def planhash(p):
 h=hashlib.sha256();
 for f in dataclasses.fields(p):
  x=getattr(p,f.name); h.update(f.name.encode()); h.update(repr(x).encode());h.update(b'\x00')
 return h.hexdigest()
results=[]
for n,s,cfg in cases:
 p=plan_embroidery(s,cfg) if s is not None else plan_embroidery_png(root/'docs/relay/Moclinamaud-Hurricane/artifacts/01_source_flat.png')
 with tempfile.TemporaryDirectory() as d:
  dst=Path(d)/'test.dst';export_dst(p,dst,label='PARITY');obj={'case':n,'A_sha256':planhash(p),'dst_sha256':hashlib.sha256(dst.read_bytes()).hexdigest(),'A_stitches':len(p.stitches)}
  if n in ('vim','IlluminatiPNG'):
   png=Path(d)/'test.png';render_to_png(p,png,RenderConfig(scale=1.5,padding=10,background=(9,12,17)));obj['render_sha256']=hashlib.sha256(png.read_bytes()).hexdigest()
 print(json.dumps(obj),flush=True);results.append(obj)
target.write_text(json.dumps(results,indent=2),encoding='utf-8',newline='\n')
