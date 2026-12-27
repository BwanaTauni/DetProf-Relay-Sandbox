import sys,math,json,collections,time,hashlib,dataclasses
from pathlib import Path
from unittest.mock import patch
from src.embroidery import machine_plan as mp
from src.embroidery.dst_routes import _inside,order_for_dst
from src.embroidery.planner import plan_embroidery,StitchConfig,machine_stitches,plan_embroidery_png
from src.embroidery.dst_io import export_dst,inspect_dst
from src.embroidery.regions import PhysicalScale
from pyembroidery import read_dst,STITCH,JUMP,TRIM,COLOR_CHANGE,END
from pyembroidery.DstReader import decode_dx,decode_dy
root=Path.cwd();folder=Path(sys.argv[1]);folder.mkdir(parents=True,exist_ok=True)
svg=lambda body,w=100,h=60:f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{body}</svg>'
fixtures={'rects':svg('<rect x="10" y="10" width="40" height="25" fill="#c03"/><rect x="55" y="40" width="35" height="12" fill="#2060c0"/>'),'bar':svg('<rect x="12.5" y="9" width="75" height="2" fill="#c03030"/>',100,20),'hairline':svg('<path d="M12.5 10 H87.5" stroke="#c03030" stroke-width="0.15" fill="none"/>',100,20),'arc':svg('<path d="M12.5 50 A37.5 37.5 0 0 1 87.5 50" stroke="#c03030" stroke-width="3" fill="none"/>')}
cases=[(f'{n}_ws{ws}',v,StitchConfig(work_scale=ws,mm_per_px=.145/ws)) for n,v in fixtures.items() for ws in [1,2,4]]+[(p.stem,p.read_text(encoding='utf-8'),None) for p in sorted((root/'fixtures/showcase_batch').glob('*.svg'))]+[('IlluminatiPNG',None,None)]
def legacy(plan,rid_a,rid_b,start,end,max_distance):
 regions={r.rid:r for r in plan.regions};a,b=regions.get(rid_a),regions.get(rid_b)
 if a is None or b is None or a.color_id!=b.color_id:return False
 dist=math.hypot(end[0]-start[0],end[1]-start[1]);n=max(2,math.ceil(dist*2))
 if dist>max_distance:return False
 for i in range(n+1):
  t=i/n;x,y=start[0]+(end[0]-start[0])*t,start[1]+(end[1]-start[1])*t
  if not (_inside(a,x,y) or _inside(b,x,y)):return False
 return True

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
results=[];strict=mp.can_hidden_travel
for name,s,cfg in cases:
 p=plan_embroidery(s,cfg) if s is not None else plan_embroidery_png(root/'docs/relay/Moclinamaud-Hurricane/artifacts/01_source_flat.png')
 t=time.perf_counter()
 with patch.object(mp,'can_hidden_travel',legacy):a=mp.build_machine_plan(p)
 old_s=time.perf_counter()-t;calls=[];decisions=collections.Counter();orig=mp._route_start
 def wrap(events,st,sx,sy,cx,cy,prev,thread,hidden):
  before=len(events);ret=orig(events,st,sx,sy,cx,cy,prev,thread,hidden);calls.append((st,(sx,sy),(ret[0],ret[1]),before,len(events)));return ret
 def audit_hidden(*args):
  v=strict(*args);before=legacy(*args);decisions[(before,v)]+=1;return v
 t=time.perf_counter();b=mp.build_machine_plan(p);new_s=time.perf_counter()-t
 with patch.object(mp,'_route_start',wrap),patch.object(mp,'can_hidden_travel',audit_hidden):b2=mp.build_machine_plan(p)
 assert b==b2
 scale=b.mm_per_px*10.;q=lambda x,y:(round((x-p.width/2)*scale),-round((y-p.height/2)*scale));items=order_for_dst(p,True,machine_stitches(p,b.mm_per_px),PhysicalScale(b.mm_per_px))
 nonzero=[st for st in items if q(st.x0,st.y0)!=q(st.x1,st.y1)];align=[st for st,*_ in calls]==nonzero;missing=wrong=0
 for i,(st,start,actual,before,after) in enumerate(calls):
  end=q(st.x1,st.y1);next_i=calls[i+1][3] if i+1<len(calls) else len(b.events);body=[e for e in b.events[after:next_i] if isinstance(e,mp.Penetration) and e.via=='stitch'];missing+=not body;wrong+=bool(body and (body[-1].x,body[-1].y)!=end)
 path=folder/(name+'.dst');export_dst(p,path);raw=independent(path.read_bytes());ref=read_dst(str(path));pc=collections.Counter(x[2] for x in ref.stitches);h=inspect_dst(path)['header'];hb=(-int(h['-X']),int(h['+X']),-int(h['-Y']),int(h['+Y']))
 result={'case':name,'A_sha256':planhash(p),'A_stitches':len(p.stitches),'routed':len(items),'trace_alignment':align,'represented_sources':len(nonzero),'body_missing':missing,'body_end_wrong':wrong,'quantized_zero':b.quantized_zero_count,'old_counts':a.counts(),'new_counts':b.counts(),'old_end':a.end_xy,'new_end':b.end_xy,'old_hidden_labels':sum(isinstance(e,mp.Penetration) and e.hidden for e in a.events),'new_hidden_labels':sum(isinstance(e,mp.Penetration) and e.hidden for e in b.events),'false_hidden_candidates':decisions[(True,False)],'new_hidden_candidates':decisions[(False,True)],'header_motion_exact':hb==box([(0,0)]+[(x,y) for t,x,y in raw if t!='end']),'needle_bounds_exact':b.needle_bounds==box([(x,y) for t,x,y in raw if t=='stitch']),'dst_independent_exact':raw==annotated(b),'pyembroidery_trim_count':pc[TRIM],'old_s':old_s,'new_s':new_s}
 print(json.dumps(result),flush=True);results.append(result)
(folder/'compare-results.json').write_text(json.dumps(results,indent=2),encoding='utf-8',newline='\n')
