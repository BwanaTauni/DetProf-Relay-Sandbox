"""Exercise the actual UI using Chromium against a local DetProf server."""
import os,subprocess,sys,time,json,urllib.request,socket,math
from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path.cwd();out=Path(sys.argv[1]) if len(sys.argv)>1 else Path('/tmp/detprof-w3d4-audit');out.mkdir(parents=True,exist_ok=True)
svg=('''<svg xmlns="http://www.w3.org/2000/svg" width="20mm" height="12mm" viewBox="0 0 100 60">'''
     '<rect x="10" y="10" width="40" height="25" fill="#c03"/><rect x="55" y="40" width="35" height="12" fill="#2060c0"/></svg>')
source=out/'machine-test.svg';source.write_text(svg,encoding='utf-8',newline='\n')
s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close();url=f'http://127.0.0.1:{port}'
f=open(out/'server.log','w',encoding='utf-8',newline='\n');server=subprocess.Popen([sys.executable,'-m','src.web.server','--host','127.0.0.1','--port',str(port)],cwd=root,stdout=f,stderr=subprocess.STDOUT)
try:
 for _ in range(100):
  try:
   with urllib.request.urlopen(url+'/api/health',timeout=.5) as r:assert json.load(r)['ok'];break
  except Exception:time.sleep(.1)
 else:raise RuntimeError('server not ready')
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
  page=browser.new_page(viewport={'width':1400,'height':1000},device_scale_factor=1)
  errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.add_init_script('''(() => { const P=window.Path2D; class T extends P {constructor(...a){super(...a);this.ops=[];} moveTo(x,y){super.moveTo(x,y);this.ops.push(['M',x,y]);} lineTo(x,y){super.lineTo(x,y);this.ops.push(['L',x,y]);} rect(x,y,w,h){super.rect(x,y,w,h);this.ops.push(['R',x,y,w,h]);} closePath(){super.closePath();this.ops.push(['Z']);}} window.Path2D=T;window.__trace=[];window.__capturing=false; for(const op of ['stroke','fill']){const native=CanvasRenderingContext2D.prototype[op];CanvasRenderingContext2D.prototype[op]=function(p,...rest){if(window.__capturing&&this.canvas.id==='previewCanvas'&&p?.ops) window.__trace.push({op,style:op==='stroke'?this.strokeStyle:this.fillStyle,ops:p.ops});return native.call(this,p,...rest);};}})();''')
  page.goto(url);page.wait_for_function("document.getElementById('connection').textContent.includes('подключён')")
  page.locator('#fileInput').set_input_files(str(source));page.wait_for_function("document.getElementById('statusText').textContent.includes('Превью готов')",timeout=60000)
  page.locator('#layerVector').uncheck();page.locator('#layerSource').uncheck();page.locator('#layerFabric').uncheck();page.locator('#layerTech').check()
  page.locator('#dstMode').click();page.wait_for_function("document.getElementById('statusText').textContent.startsWith('DST') && !document.getElementById('statusText').textContent.includes('расчёт')",timeout=60000)
  def capture():
   return page.evaluate('''() => {window.__trace=[];window.__capturing=true;renderer.redraw();window.__capturing=false;return {trace:window.__trace,plan:S.plan,view:renderer.getView(),status:document.getElementById('statusText').textContent,thumb:S.thumbFrame,regions:S.regions};}''')
  def verify_machine(data):
   p=data['plan'];scale=10*p['machine_mm_per_px'];ox=p['width']/2;oy=p['height']/2
   expected=[]
   for e in p['machine_events']:
    if e[0] in ('stitch','underlay'):
     expected += [['M',ox+e[1]/scale,oy-e[2]/scale],['L',ox+e[3]/scale,oy-e[4]/scale]]
   actual=[o for trace in data['trace'] if trace['op']=='stroke' and trace['style'].lower() in [c.lower() for c in p['palette']] for o in trace['ops']]
   assert len(actual)==len(expected),f'Actual needle-path operations {len(actual)} != expected {len(expected)}'
   assert all(a[0]==b[0] and abs(a[1]-b[1])<1e-7 and abs(a[2]-b[2])<1e-7 for a,b in zip(actual,expected)), 'Machine coordinates/order differ'
   jumps=sum(e[0]=='jump' for e in p['machine_events']);trims=sum(e[0]=='trim' for e in p['machine_events']);colors=sum(e[0]=='color' for e in p['machine_events'])
   count=lambda style:sum(len(t['ops']) for t in data['trace'] if t['op']=='stroke' and t['style'].lower()==style)
   assert count('#d9342b')==jumps*2,(count('#d9342b'),jumps)
   assert count('#1e6fd9')==trims*4,(count('#1e6fd9'),trims)
   assert count('#0b8d77')==colors*5,(count('#0b8d77'),colors)
   needles=sum(sum(o[0]=='R' for o in t['ops']) for t in data['trace'] if t['op']=='fill' and t['style'].lower()=='#111111')
   assert needles==len(expected)//2,(needles,len(expected)//2)
   assert data['thumb']=={'width':p['width'],'height':p['height']}
   return {'penetrations':len(expected)//2,'jumps':jumps,'trims':trims,'colors':colors,'needles':needles,'width':p['width'],'height':p['height'],'mm_per_px':p['machine_mm_per_px']}
  first=verify_machine(capture())
  page.evaluate('renderer.zoomBy(1.4)');page.wait_for_timeout(100);before=page.evaluate('renderer.getView()')
  page.locator('#realismMode').click();page.locator('#dstMode').click();page.wait_for_function("document.getElementById('statusText').textContent.startsWith('DST') && !document.getElementById('statusText').textContent.includes('расчёт')",timeout=60000)
  after=page.evaluate('renderer.getView()');assert before==after,(before,after)
  page.locator('#widthMm').fill('25');page.locator('#widthMm').dispatch_event('change');page.wait_for_function("document.getElementById('statusText').textContent.startsWith('DST') && !document.getElementById('statusText').textContent.includes('расчёт') && Math.abs(S.plan.width*S.plan.machine_mm_per_px-25)<1e-6",timeout=60000)
  edited=verify_machine(capture());assert not errors,errors
  page.locator('#fitView').click();page.screenshot(path=str(out/'machine-canvas.png'))
  result={'initial':first,'edited':edited,'zoom_preserved':True,'js_errors':errors};(out/'browser-test.json').write_text(json.dumps(result,indent=2),encoding='utf-8',newline='\n');print(json.dumps(result))
  browser.close()
finally:
 server.terminate();server.wait(timeout=10);f.close()
