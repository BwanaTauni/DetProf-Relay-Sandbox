import base64,collections,io,json,sys,tempfile,time
from pathlib import Path
from src.web import api
from src.embroidery.machine_plan import build_machine_plan, Penetration, Jump, Trim, ColorChange
from pyembroidery import read_exp,read_pes,STITCH,JUMP,TRIM,COLOR_CHANGE,END
from regression import SVG,dst_events,normalize_pes,machine_events
root=Path.cwd();out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
from src.embroidery.png_io import write_png_rgba
w,h=100,60;blob=bytearray(w*h*4)
for y in range(h):
 for x in range(w):
  c=(204,0,51,255) if 10<=x<50 and 10<=y<35 else (32,96,192,255) if 55<=x<90 and 40<=y<52 else (0,0,0,0)
  blob[(y*w+x)*4:(y*w+x+1)*4]=bytes(c)
write_png_rgba(out/'small.png',w,h,bytes(blob))
files=[('fixture.svg',SVG.encode()),('vim.svg',(root/'fixtures/showcase_batch/vim.svg').read_bytes()),('fixture.png',(out/'small.png').read_bytes())]
def expected(b):
 out=[];x=y=0
 for e in b.events:
  if isinstance(e,(Penetration,Jump)):
   x,y=e.x,-e.y;out.append((x,y,STITCH if isinstance(e,Penetration) else JUMP))
  elif isinstance(e,Trim):out.append((x,y,TRIM))
  elif isinstance(e,ColorChange):out.append((x,y,COLOR_CHANGE))
 return out+[(x,y,END)]
results=[]
state=api.ApiState()
for filename,blob in files:
 loaded=api.load_file(state,{'filename':filename,'file':blob});init=api.plan_data(state)
 initb=build_machine_plan(state.last_plan,loaded['width_mm']/state.last_plan.width)
 assert [tuple(x[:5]) for x in init['machine_events']]==machine_events(initb)
 settings={str(r['id']):dict(r) for r in loaded['regions']};r=next((x for x in settings.values() if not x['is_background']),None)
 if r:
  x0,y0,x1,y1=r['bbox'];r['entry']=[x0+1,y0+1];r['exit']=[x1-1,y1-1]
  r['angle']=float(r['angle'])+17.0
 width=25.3;height=width*loaded['height']/loaded['width']
 payload={'width_mm':width,'height_mm':height,'regions':settings,'thumbnail_frame':{'width':loaded['width'],'height':loaded['height']}}
 t=time.perf_counter();api.render(state,{**payload,'final_quality':False});fast=api.plan_data(state);fastb=build_machine_plan(state.last_plan,width/state.last_plan.width)
 fast_exact=[tuple(x[:5]) for x in fast['machine_events']]==machine_events(fastb)
 api.render(state,{**payload,'final_quality':True});high=api.plan_data(state);b=build_machine_plan(state.last_plan,width/state.last_plan.width);expected_records=expected(b);expected_preview=machine_events(b)
 high_exact=[tuple(x[:5]) for x in high['machine_events']]==expected_preview;view=api.dst_preview(state,payload)
 view_exact=[(e['kind'],e['x0'],e['y0'],e['x1'],e['y1']) for e in view['events']]==[(('stitch' if x[0]=='underlay' else x[0]),*x[1:]) for x in expected_preview]
 exports={}
 for fmt in ('DST','EXP','PES'):
  res=api.export(state,{**payload,'format':fmt});raw=base64.b64decode(res['data']);path=out/(filename+'.'+fmt.lower());path.write_bytes(raw)
  actual=dst_events(path) if fmt=='DST' else [tuple(e) for e in read_exp(str(path)).stitches] if fmt=='EXP' else normalize_pes(read_pes(str(path)))
  exports[fmt]={'exact':actual==expected_records,'bytes':len(raw),'events':len(actual)}
 result={'case':filename,'B_events':len(b.events),'fast_exact':fast_exact,'high_exact':high_exact,'dst_view_exact':view_exact,'view_paths':len(view['stitches']),'pen_count':sum(isinstance(e,Penetration) for e in b.events),'machine_mm_per_px':high['machine_mm_per_px'],'width_mm':width,'actual_width_mm':high['machine_mm_per_px']*high['width'],'counts':{'jumps':view['jumps'],'trims':view['trims'],'colors':view['color_changes']},'exports':exports,'seconds':time.perf_counter()-t}
 print(json.dumps(result),flush=True);results.append(result)
(out/'web-audit.json').write_text(json.dumps(results,indent=2),encoding='utf-8',newline='\n')
