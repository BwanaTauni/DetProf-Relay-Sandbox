import sys,math,json,collections,time,hashlib,dataclasses,importlib.util
from pathlib import Path
from unittest.mock import patch
from src.embroidery import machine_plan as mp, dst_routes as routes
from src.embroidery.dst_routes import _inside,order_for_dst
from src.embroidery.planner import plan_embroidery,StitchConfig,machine_stitches,plan_embroidery_png
from src.embroidery.dst_io import export_dst,inspect_dst
from src.embroidery.regions import PhysicalScale
from pyembroidery import read_dst,STITCH,JUMP,TRIM,COLOR_CHANGE,END
from pyembroidery.DstReader import decode_dx,decode_dy
root=Path.cwd();folder=Path(sys.argv[1]);folder.mkdir(parents=True,exist_ok=True)
spec=importlib.util.spec_from_file_location('legacy_w3c3_machine_plan',sys.argv[2]); old=importlib.util.module_from_spec(spec);sys.modules[spec.name]=old;spec.loader.exec_module(old)
svg=lambda body,w=100,h=60:f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{body}</svg>'
fixtures={'rects':svg('<rect x="10" y="10" width="40" height="25" fill="#c03"/><rect x="55" y="40" width="35" height="12" fill="#2060c0"/>'),'bar':svg('<rect x="12.5" y="9" width="75" height="2" fill="#c03030"/>',100,20),'hairline':svg('<path d="M12.5 10 H87.5" stroke="#c03030" stroke-width="0.15" fill="none"/>',100,20),'arc':svg('<path d="M12.5 50 A37.5 37.5 0 0 1 87.5 50" stroke="#c03030" stroke-width="3" fill="none"/>')}
cases=[(f'{n}_ws{ws}',v,StitchConfig(work_scale=ws,mm_per_px=.145/ws)) for n,v in fixtures.items() for ws in [1,2,4]]+[(p.stem,p.read_text(encoding='utf-8'),None) for p in sorted((root/'fixtures/showcase_batch').glob('*.svg'))]+[('IlluminatiPNG',None,None)]
def geometry(items):
 return collections.Counter((tuple(sorted(((s.x0,s.y0),(s.x1,s.y1)))),s.color_id,s.kind,s.width) for s in items)
def oriented(items):
 return [(s.x0,s.y0,s.x1,s.y1,s.color_id,s.kind,s.width) for s in items]
def planhash(p):
 h=hashlib.sha256()
 for f in dataclasses.fields(p):h.update(f.name.encode());h.update(repr(getattr(p,f.name)).encode());h.update(b'\x00')
 return h.hexdigest()
def annotated(b):
 out=[];x=y=0
 for e in b.events:
  if isinstance(e,(mp.Penetration,mp.Jump)):x,y=e.x,e.y;out.append(('stitch' if isinstance(e,mp.Penetration) else 'jump',x,y))
  elif isinstance(e,mp.Trim):out.extend([('jump',x,y)]*3)
  elif isinstance(e,mp.ColorChange):out.append(('color',x,y))
 out.append(('end',x,y));return out
def independent(blob):
 x=y=0;out=[]
 for i in range(512,len(blob),3):
  a,b,c=blob[i:i+3];x+=decode_dx(a,b,c);y-=decode_dy(a,b,c);k='end' if c&0xF3==0xF3 else 'color' if c&0xC3==0xC3 else 'jump' if c&0x83==0x83 else 'stitch';out.append((k,x,y))
 return out
def box(points):
 if not points:return (0,0,0,0)
 xs,ys=zip(*points);return min(xs),max(xs),min(ys),max(ys)
results=[]
for name,s,cfg in cases:
 p=plan_embroidery(s,cfg) if s is not None else plan_embroidery_png(root/'docs/relay/Moclinamaud-Hurricane/artifacts/01_source_flat.png')
 prev_decisions=[];new_decisions=[];old_trims=[];new_trims=[];calls=[];orig=mp._route_start;oldorig=old._route_start
 def wrap_old(events,st,sx,sy,cx,cy,prev,thread,hidden):
  before=len(events);prev_decisions.append((st,sx,sy,cx,cy,hidden));ret=oldorig(events,st,sx,sy,cx,cy,prev,thread,hidden);old_trims.append(any(isinstance(e,old.Trim) for e in events[before:]));return ret
 def wrap(events,st,sx,sy,cx,cy,prev,thread,hidden):
  before=len(events);ret=orig(events,st,sx,sy,cx,cy,prev,thread,hidden);calls.append((st,(sx,sy),(ret[0],ret[1]),before,len(events)));new_decisions.append((st,sx,sy,cx,cy,hidden));new_trims.append(any(isinstance(e,mp.Trim) for e in events[before:]));return ret
 t=time.perf_counter();a=old.build_machine_plan(p);old_s=time.perf_counter()-t
 with patch.object(old,'_route_start',wrap_old):a2=old.build_machine_plan(p)
 assert a==a2
 t=time.perf_counter();b=mp.build_machine_plan(p);new_s=time.perf_counter()-t
 with patch.object(mp,'_route_start',wrap):b2=mp.build_machine_plan(p)
 assert b==b2
 assert [a[:-1] for a in prev_decisions]==[b[:-1] for b in new_decisions]
 scale=b.mm_per_px*10.;q=lambda x,y:(round((x-p.width/2)*scale),-round((y-p.height/2)*scale));origins={};items=order_for_dst(p,True,machine_stitches(p,b.mm_per_px),PhysicalScale(b.mm_per_px),region_origins=origins)
 nonzero=[st for st in items if q(st.x0,st.y0)!=q(st.x1,st.y1)];align=[st for st,*_ in calls]==nonzero;missing=wrong=0
 for i,(st,start,actual,before,after) in enumerate(calls):
  end=q(st.x1,st.y1);next_i=calls[i+1][3] if i+1<len(calls) else len(b.events);body=[e for e in b.events[after:next_i] if isinstance(e,mp.Penetration) and e.via=='stitch'];missing+=not body;wrong+=bool(body and (body[-1].x,body[-1].y)!=end)
 path=folder/(name+'.dst');export_dst(p,path);raw=independent(path.read_bytes());ref=read_dst(str(path));pc=collections.Counter(x[2] for x in ref.stitches);h=inspect_dst(path)['header'];hb=(-int(h['-X']),int(h['+X']),-int(h['-Y']),int(h['+Y']))
 canonical=lambda b:[(type(e).__name__,vars(e)) for e in b.events]
 hidden_old=sum(isinstance(e,old.Penetration) and e.hidden for e in a.events);hidden_new=sum(isinstance(e,mp.Penetration) and e.hidden for e in b.events)
 # Independently verify gained hidden links over actual machine coordinates.
 regs={r.rid:r for r in p.regions}; invalid=0; gained=0;removed=0;removed_unsafe=0
 for i,(before,after) in enumerate(zip(prev_decisions,new_decisions)):
  if old_trims[i] and not new_trims[i]:
   removed+=1;removed_unsafe+=not after[-1]
  if before[-1] or not after[-1]:continue
  gained+=1;st,sx,sy,cx,cy,_=after;prev=new_decisions[i-1][0] if i>0 else None
  a_r=regs.get(origins.get(prev.region_id,prev.region_id)) if prev else None;b_r=regs.get(origins.get(st.region_id,st.region_id))
  if a_r is None or b_r is None or a_r.color_id!=b_r.color_id or math.hypot(sx-cx,sy-cy)>65.0000001:invalid+=1;continue
  x0=p.width/2+cx/scale;y0=p.height/2-cy/scale;x1=p.width/2+sx/scale;y1=p.height/2-sy/scale
  cuts={0.,1.}
  for u,v in ((x0,x1),(y0,y1)):
   if u!=v:
    for k in range(math.floor(min(u,v))+1,math.ceil(max(u,v))):cuts.add((k-u)/(v-u))
  cuts=sorted(cuts);points=[0.,1.]+[(a+c)/2 for a,c in zip(cuts,cuts[1:])]
  def inside(r,x,y):
   ix,iy=math.floor(x)-r.bbox[0],math.floor(y)-r.bbox[1];return 0<=ix<r.bw and 0<=iy<r.bh and r.mask[iy*r.bw+ix]
  if not all(inside(a_r,x0+(x1-x0)*t,y0+(y1-y0)*t) or inside(b_r,x0+(x1-x0)*t,y0+(y1-y0)*t) for t in points):invalid+=1
 result={'case':name,'virtual_blocks':len(origins),'new_hidden_independent_invalid':invalid,'new_hidden_independently_checked':gained,'removed_trims':removed,'removed_trims_without_hidden':removed_unsafe,'A_sha256':planhash(p),'A_stitches':len(p.stitches),'routed':len(items),'trace_alignment':align,'represented_sources':len(nonzero),'body_missing':missing,'body_end_wrong':wrong,'quantized_zero':b.quantized_zero_count,'old_counts':a.counts(),'new_counts':b.counts(),'old_end':a.end_xy,'new_end':b.end_xy,'hidden_candidates_revoked':sum(x[-1] and not y[-1] for x,y in zip(prev_decisions,new_decisions)),'hidden_candidates_gained':sum(not x[-1] and y[-1] for x,y in zip(prev_decisions,new_decisions)),'old_hidden_labels':hidden_old,'new_hidden_labels':hidden_new,'events_exact':canonical(a)==canonical(b),'old_body_count':sum(isinstance(e,old.Penetration) and e.via=='stitch' for e in a.events),'new_body_count':sum(isinstance(e,mp.Penetration) and e.via=='stitch' for e in b.events),'header_motion_exact':hb==box([(0,0)]+[(x,y) for t,x,y in raw if t!='end']),'needle_bounds_exact':b.needle_bounds==box([(x,y) for t,x,y in raw if t=='stitch']),'dst_independent_exact':raw==annotated(b),'pyembroidery_trim_count':pc[TRIM],'old_s':old_s,'new_s':new_s}
 print(json.dumps(result),flush=True);results.append(result)
(folder/'compare-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8',newline='\n')
