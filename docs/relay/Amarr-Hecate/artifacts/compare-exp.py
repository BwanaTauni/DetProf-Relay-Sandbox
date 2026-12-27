import sys,math,json,collections,time,hashlib,dataclasses,importlib.util
from pathlib import Path
from src.embroidery import dst_io as io,machine_plan as mp
from src.embroidery.planner import plan_embroidery,plan_embroidery_png,StitchConfig
from pyembroidery import read_exp,STITCH,JUMP,TRIM,COLOR_CHANGE,END
root=Path.cwd();folder=Path(sys.argv[1]);folder.mkdir(parents=True,exist_ok=True)
spec=importlib.util.spec_from_file_location('legacy_w3c4_dst_io',sys.argv[2]); old=importlib.util.module_from_spec(spec);sys.modules[spec.name]=old;spec.loader.exec_module(old)
svg=lambda body,w=100,h=60:f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{body}</svg>'
fixtures={'rects':svg('<rect x="10" y="10" width="40" height="25" fill="#c03"/><rect x="55" y="40" width="35" height="12" fill="#2060c0"/>'),'bar':svg('<rect x="12.5" y="9" width="75" height="2" fill="#c03030"/>',100,20),'hairline':svg('<path d="M12.5 10 H87.5" stroke="#c03030" stroke-width="0.15" fill="none"/>',100,20),'arc':svg('<path d="M12.5 50 A37.5 37.5 0 0 1 87.5 50" stroke="#c03030" stroke-width="3" fill="none"/>')}
cases=[(f'{n}_ws{ws}',v,StitchConfig(work_scale=ws,mm_per_px=.145/ws)) for n,v in fixtures.items() for ws in [1,2,4]]+[(p.stem,p.read_text(encoding='utf-8'),None) for p in sorted((root/'fixtures/showcase_batch').glob('*.svg'))]+[('IlluminatiPNG',None,None)]
def planhash(p):
 h=hashlib.sha256()
 for f in dataclasses.fields(p):h.update(f.name.encode());h.update(repr(getattr(p,f.name)).encode());h.update(b'\x00')
 return h.hexdigest()
def expected(b):
 out=[];x=y=0
 for e in b.events:
  if isinstance(e,(mp.Penetration,mp.Jump)):x,y=e.x,-e.y;out.append((x,y,STITCH if isinstance(e,mp.Penetration) else JUMP))
  elif isinstance(e,mp.Trim):out.append((x,y,TRIM))
  elif isinstance(e,mp.ColorChange):out.append((x,y,COLOR_CHANGE))
 out.append((x,y,END));return out

def box(points):
 if not points:return (0,0,0,0)
 xs,ys=zip(*points);return min(xs),max(xs),min(ys),max(ys)
results=[]
for name,s,cfg in cases:
 p=plan_embroidery(s,cfg) if s is not None else plan_embroidery_png(root/'docs/relay/Moclinamaud-Hurricane/artifacts/01_source_flat.png')
 b=mp.build_machine_plan(p);expected_events=expected(b)
 before=folder/(name+'-old.exp');after=folder/(name+'.exp');dst=folder/(name+'.dst');pes=folder/(name+'.pes');oldpes=folder/(name+'-old.pes')
 old.export_exp(p,before,b.mm_per_px);old_read=[tuple(e) for e in read_exp(str(before)).stitches]
 t=time.perf_counter();info=io.export_exp(p,after);export_s=time.perf_counter()-t
 ref=[tuple(e) for e in read_exp(str(after)).stitches];own=io.inspect_exp(after,True);commands={'stitch':STITCH,'jump':JUMP,'trim':TRIM,'color':COLOR_CHANGE};own_read=[(e['x'],-e['y'],commands[e['kind']]) for e in own['records']]+[(own['end_xy'][0],-own['end_xy'][1],END)]
 io.export_dst(p,dst);old.export_pes(p,oldpes,b.mm_per_px);io.export_pes(p,pes,b.mm_per_px)
 old_count=collections.Counter(e[2] for e in old_read);new_count=collections.Counter(e[2] for e in ref)
 digest=hashlib.sha256(after.read_bytes()).hexdigest()
 result={'case':name,'A_sha256':planhash(p),'source_stitches':len(p.stitches),'B_events':len(b.events),'old_exp_exact':old_read==expected_events,'old_exp_end':list(old_read[-1][:2]),'new_exp_end':list(ref[-1][:2]),'new_exp_exact':ref==expected_events,'own_exp_exact':own_read==expected_events,'motion_bounds_exact':b.bounds==box([(0,0)]+[(x,-y) for x,y,k in ref if k in (STITCH,JUMP)]),'needle_bounds_exact':b.needle_bounds==box([(x,-y) for x,y,k in ref if k==STITCH]),'old_counts':dict(old_count),'new_counts':dict(new_count),'old_bytes':before.stat().st_size,'new_bytes':info['bytes'],'bytes_exact':info['bytes']==after.stat().st_size,'records_exact':info['records']==len(b.events),'dst_exact':dst.read_bytes()==Path(sys.argv[3],name+'.dst').read_bytes(),'pes_exact':oldpes.read_bytes()==pes.read_bytes(),'new_exp_sha256':digest,'export_s':export_s}
 print(json.dumps(result),flush=True);results.append(result)
(folder/'compare-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8',newline='\n')
