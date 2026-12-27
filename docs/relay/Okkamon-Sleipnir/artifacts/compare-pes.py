import sys,math,json,collections,time,hashlib,dataclasses,importlib.util
from pathlib import Path
from src.embroidery import dst_io as io,machine_plan as mp
from src.embroidery.planner import plan_embroidery,plan_embroidery_png,StitchConfig
from pyembroidery import read_pes,STITCH,JUMP,TRIM,COLOR_CHANGE,END
root=Path.cwd();folder=Path(sys.argv[1]);folder.mkdir(parents=True,exist_ok=True)
spec=importlib.util.spec_from_file_location('legacy_w3d1_dst_io',sys.argv[2]); old=importlib.util.module_from_spec(spec);sys.modules[spec.name]=old;spec.loader.exec_module(old)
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
def parse_raw_pec(data):
 offset=int.from_bytes(data[8:12],'little');start=offset+512;length=int.from_bytes(data[start+2:start+5],'little')
 assert data[:8]==b'#PES0060' and data[offset:offset+3]==b'LA:' and data[start+5:start+8]==b'\x31\xff\xf0'
 stream=data[start+16:start+length];assert stream[-2:]==b'\xff\x00';out=[];x=y=i=0;zero_trim_moves=0
 def value(i):
  a=stream[i];i+=1
  if a&128:
   v=((a&15)<<8)|stream[i];return v-4096 if v&2048 else v,a&0x30,i+1
  return a-128 if a&64 else a,0,i
 while i<len(stream):
  if stream[i:i+2]==b'\xff\x00':assert i+2==len(stream);out.append((x,y,END));break
  if stream[i:i+2]==b'\xfe\xb0':assert stream[i+2] in (1,2);out.append((x,y,COLOR_CHANGE));i+=3;continue
  dx,xf,i=value(i);dy,yf,i=value(i);flag=xf|yf
  if flag==0x20:
   out.append((x,y,TRIM));x+=dx;y+=dy
   if dx or dy:out.append((x,y,JUMP))
   else:zero_trim_moves+=1
  elif flag==0x10:x+=dx;y+=dy;out.append((x,y,JUMP))
  elif flag==0:x+=dx;y+=dy;out.append((x,y,STITCH))
  else:raise ValueError('incompatible PEC flags')
 return out,zero_trim_moves,offset

results=[]
for name,s,cfg in cases:
 p=plan_embroidery(s,cfg) if s is not None else plan_embroidery_png(root/'docs/relay/Moclinamaud-Hurricane/artifacts/01_source_flat.png')
 b=mp.build_machine_plan(p);expected_events=expected(b)
 before=folder/(name+'-old.pes');after=folder/(name+'.pes');dst=folder/(name+'.dst');exp=folder/(name+'.exp')
 old.export_pes(p,before,b.mm_per_px)
 try:
  old_pattern=read_pes(str(before));old_read=[tuple(e) for e in old_pattern.stitches];old_status='parsed'
 except Exception as exc:old_status=type(exc).__name__;old_read=[]
 t=time.perf_counter();info=io.export_pes(p,after);export_s=time.perf_counter()-t
 ref=read_pes(str(after));normalized=[];removed=0
 for e in ref.stitches:
  event=tuple(e)
  if event[2]==JUMP and normalized and normalized[-1][2]==TRIM and normalized[-1][:2]==event[:2]:removed+=1;continue
  normalized.append(event)
 data=after.read_bytes();raw,trim_zero,offset=parse_raw_pec(data)
 color_ids=[next(e.color_id for e in b.events if isinstance(e,(mp.Penetration,mp.Jump)))]+[e.color_id for e in b.events if isinstance(e,mp.ColorChange)]
 actual_colors=[(t.get_red(),t.get_green(),t.get_blue()) for t in ref.threadlist]
 io.export_dst(p,dst);io.export_exp(p,exp)
 old_count=collections.Counter(e[2] for e in old_read);new_count=collections.Counter(e[2] for e in normalized)
 result={'case':name,'A_sha256':planhash(p),'source_stitches':len(p.stitches),'B_events':len(b.events),'old_pes_status':old_status,'old_pes_exact':old_read==expected_events,'old_pes_end':list(old_read[-1][:2]) if old_read else None,'new_pes_end':list(normalized[-1][:2]),'new_pes_exact':normalized==expected_events,'raw_pec_exact':raw==expected_events,'motion_bounds_exact':b.bounds==box([(0,0)]+[(x,-y) for x,y,k in normalized if k in (STITCH,JUMP)]),'needle_bounds_exact':b.needle_bounds==box([(x,-y) for x,y,k in normalized if k==STITCH]),'palette_exact':actual_colors==[p.palette[cid] for cid in color_ids],'thread_runs':len(color_ids),'old_counts':dict(old_count),'new_counts':dict(new_count),'synthetic_zero_moves':removed,'raw_zero_trim_moves':trim_zero,'zero_move_exact':removed==trim_zero,'old_bytes':before.stat().st_size,'new_bytes':info['bytes'],'bytes_exact':info['bytes']==after.stat().st_size,'records_exact':info['records']==len(b.events) and info['pec_offset']==offset,'dst_exact':dst.read_bytes()==Path(sys.argv[3],name+'.dst').read_bytes(),'exp_exact':exp.read_bytes()==Path(sys.argv[3],name+'.exp').read_bytes(),'new_pes_sha256':hashlib.sha256(data).hexdigest(),'export_s':export_s}
 print(json.dumps(result),flush=True);results.append(result)
(folder/'compare-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8',newline='\n')
