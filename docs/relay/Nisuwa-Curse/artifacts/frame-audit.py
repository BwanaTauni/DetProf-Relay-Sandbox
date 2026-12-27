"""Check client thumbnail/bbox/handle rescale against the actual API export."""
import base64,copy,json,tempfile,sys
from pathlib import Path
from src.web import api
from src.embroidery.machine_plan import build_machine_plan,Penetration,Jump,Trim,ColorChange
from pyembroidery import read_exp,read_pes,STITCH,JUMP,TRIM,COLOR_CHANGE,END
SVG=('<svg xmlns="http://www.w3.org/2000/svg" width="20mm" height="12mm" viewBox="0 0 100 60">'
     '<rect x="10" y="10" width="40" height="25" fill="#c03"/><rect x="55" y="40" width="35" height="12" fill="#2060c0"/></svg>')
state=api.ApiState();loaded=api.load_file(state,{'filename':'sample.svg','file':SVG.encode()});held=copy.deepcopy(loaded['regions']);frame={'width':loaded['width'],'height':loaded['height']}

def payload(width,quality):
 return {'regions':{str(r['id']):{**r,'entry':r.get('entry',[r['bbox'][0],(r['bbox'][1]+r['bbox'][3])/2]),'exit':r.get('exit',[r['bbox'][2],(r['bbox'][1]+r['bbox'][3])/2])} for r in held},'thumbnail_frame':frame.copy(),'width_mm':width,'height_mm':width*.6,'quality':quality,'final_quality':quality=='high','layer':'full'}

def refresh():
 global frame
 plan=api.plan_data(state);fx=plan['width']/frame['width'];fy=plan['height']/frame['height']
 if fx!=1 or fy!=1:
  for r in held:
   if 'thumbnail' in r:r['thumbnail']=[[[x*fx,y*fy] for x,y in ring] for ring in r['thumbnail']]
   if 'bbox' in r:r['bbox']=[v*(fy if i%2 else fx) for i,v in enumerate(r['bbox'])]
   if 'area' in r:r['area']*=fx*fy
   for key in ('entry','exit'):
    if key in r:r[key]=[r[key][0]*fx,r[key][1]*fy]
 frame={'width':plan['width'],'height':plan['height']};return plan

def expected(plan):
 out=[]
 for e in plan['machine_events']:
  k={'stitch':STITCH,'underlay':STITCH,'jump':JUMP,'trim':TRIM,'color':COLOR_CHANGE}[e[0]];out.append((e[3],-e[4],k))
 return out+[(plan['machine_end_01mm'][0],-plan['machine_end_01mm'][1],END)]

api.render(state,payload(20,'fast'));refresh();r=held[0];r['entry']=[r['bbox'][0]+1,r['bbox'][1]+1];r['exit']=[r['bbox'][2]-2,r['bbox'][3]-1]
results=[]
for width in (20,35):
 api.render(state,payload(width,'high'));data=refresh();p=payload(width,'high')
 res=api.export(state,{**p,'format':'EXP'});got=[tuple(e) for e in read_exp(__import__('io').BytesIO(base64.b64decode(res['data']))).stitches]
 target=expected(data);same=got==target;results.append({'width_mm':width,'B_events':len(target)-1,'export_matches_displayed_machine':same,'actual_end':got[-1],'expected_end':target[-1]});print(results[-1],flush=True);assert same, next(((a,b) for a,b in zip(got,target) if a!=b),None)
Path(sys.argv[1]).write_text(json.dumps(results,indent=2),encoding='utf-8',newline='\n')
