"""Strategy Lab — local research dashboard. Python 3.10+ and NumPy.
Run python strategy_lab.py [path-to-lab] or place beside lab/.
Only use trusted local strategies. Live data is requested only on explicit simulation.
"""
import csv
import hashlib
import json
import re
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOUR = 3600000
LOCK = threading.Lock()
sys.dont_write_bytecode = True


def locate():
    candidates = [HERE, HERE/'lab', HERE.parent/'lab', *sorted(
        (Path.home()/'Downloads'/'workspace').glob('*/workspace-3/lab'))]
    if len(sys.argv) > 1:
        candidates = [Path(sys.argv[1])]
    for p in candidates:
        if (p/'core/engine.py').is_file() and (p/'archive').is_dir():
            return p.resolve()
    raise SystemExit('Run python strategy_lab.py "path/to/lab"')


def catalog():
    bots = {'EMA 12/48': ROOT/'versions/strategy_v1.py'}
    for folder in ('archive', 'polygon'):
        for p in sorted((ROOT/folder).glob('*.py')):
            if p.name.startswith('_') or p.name == 'strategy_v1_original.py':
                continue
            if p.stem in bots and bots[p.stem].read_bytes() == p.read_bytes():
                continue
            bots[p.stem if p.stem not in bots else folder+'/'+p.stem] = p
    return bots


def markets():
    return {p.stem: p for p in sorted((ROOT/'data/portfolio').glob('*.csv'))
            if re.fullmatch('[A-Z0-9]+USDT', p.stem)}


def history_dir():
    key = hashlib.sha256(str(ROOT).encode()).hexdigest()[:16]
    return Path.home()/'.strategy-lab'/key


def snapshot():
    reports, errors, ranges = [], [], {}
    for key, title in [('paper', 'Виртуальная гонка'), ('portfolio', 'Портфель'), ('polygon', 'Полигон')]:
        path = ROOT/'logs'/('paper' if key == 'paper' else 'reports')/(key+'_report.html')
        try:
            raw = path.read_text(encoding='utf-8').split('const DATA = ', 1)[1]
            data = json.JSONDecoder().raw_decode(raw)[0]
            curves = {c['name']: c['points'] for c in data.get('curves', [])}
            matrix = {r['strategy']: r['cells'] for r in data.get('matrix', [])}
            rows = []
            for r in data.get('leaderboard') or data['ranking']:
                name = r['name']
                detail = data.get('details', {}).get(name, {})
                assets = {a['symbol']: a['ret_pct'] for a in detail.get('assets', [])}
                for s, cell in matrix.get(name, {}).items():
                    if cell and cell.get('equity') is not None:
                        assets[s] = cell['equity'] - 100
                points = r.get('equity_curve') or curves.get(name)
                if points:
                    rows.append(dict(name=name, points=points, ret=r['ret_pct'], dd=r['max_dd'],
                                     trades=r['trades'], assets=assets, history=detail.get('trades', [])))
            if rows:
                reports.append(dict(title=title, stamp=data.get('last_bar_utc', data['generated_utc']),
                                    rows=rows, symbols=data['symbols'], legacy=key != 'paper'))
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            errors.append(title)
    for path in sorted(history_dir().glob('*.json'), reverse=True)[:20]:
        try:
            reports.append(json.loads(path.read_text(encoding='utf-8')))
        except (ValueError, OSError):
            errors.append(path.name)
    for symbol, path in markets().items():
        try:
            with path.open() as f:
                ticks = [int(r['ts']) for r in csv.DictReader(f)]
            ranges[symbol] = [ticks[0], ticks[-1], len(ticks)]
        except (ValueError, KeyError, IndexError, OSError):
            errors.append(symbol)
    return dict(reports=reports, errors=errors, ranges=ranges, bots=list(catalog()))


def simulate(q):
    from core.engine import Batch, run_version
    from tools.data import load_csv, to_batch, validate_grid
    if any(type(q[k]) is not int for k in ('bars', 'offset')):
        raise ValueError('Укажите целое число часов.')
    n, offset = q['bars'], q['offset']
    bots, files = catalog(), markets()
    names, symbols = list(dict.fromkeys(q['names'])), list(dict.fromkeys(q['symbols']))
    if not (50 <= n <= 8760 and 0 <= offset <= 8760 and names and symbols
            and set(names) <= bots.keys() and set(symbols) <= files.keys()):
        raise ValueError('Выберите стратегии, пары и корректное окно.')
    latest = int(time.time() // 3600) * HOUR - HOUR
    need = n + 200
    batches, sources = {}, []
    if q['live'] is True:
        from tools.fetch_bars import fetch_klines
        end = latest
        for s in symbols:
            rows, provider = fetch_klines(s, '1h', need+2, 'auto', 20)
            batches[s] = to_batch(rows, end+HOUR)
            sources.append(s+' '+provider)
    else:
        batches = {s: load_csv(str(files[s])) for s in symbols}
        end = int(q['end']) if q.get('end') else max(b.ts[-1] for b in batches.values())
        end -= offset*HOUR
    if end > latest or end % HOUR:
        raise ValueError('Укажите закрытый час UTC.')
    for s, b in batches.items():
        if end not in b.ts or b.ts.index(end)+1 < need:
            raise ValueError(s+' · Не хватает свечей на выбранную дату с учётом прогрева. Смените окно или пару.')
        stop = b.ts.index(end)+1
        window = Batch(**{k: getattr(b, k)[stop-need:stop] for k in
                          ('ts','open','high','low','close','volume')})
        if not validate_grid(window, '1h')['integrity_ok']:
            raise ValueError(s+' · Разрыв или дубль в свечах.')
        batches[s] = window
    results = []
    for name in names:
        curve, assets, count = [0.0]*n, {}, 0
        for s, b in batches.items():
            r = run_version(str(bots[name]), b, warmup=200, start_equity=100.0)
            if any(x[1] == 'EXC' for x in r['rejects']):
                raise ValueError(name+' · Ошибка стратегии на '+s)
            for i, (_, value) in enumerate(r['equity_curve']):
                curve[i] += float(value)/len(symbols)
            assets[s] = float(r['final_equity'])-100
            count += len(r['fills'])
        peak, dd = 100, 0
        for v in curve:
            peak = max(peak, v)
            dd = min(dd, (v/peak-1)*100)
        results.append(dict(name=name, points=list(zip(window.ts[200:], curve)),
                            assets=assets, trades=count, dd=dd, ret=curve[-1]-100))
    return dict(title=('Свежие' if sources else 'История')+' · '+str(n)+' ч · '+datetime.now().strftime('%d.%m %H:%M:%S'),
                stamp=datetime.fromtimestamp(end/1000, timezone.utc).strftime('%Y-%m-%d %H:%M UTC'),
                symbols=symbols, rows=sorted(results, key=lambda x: -x['ret']), sources=sources)


class Handler(BaseHTTPRequestHandler):
    def send(self, value, status=200):
        html = isinstance(value, str)
        body = (value if html else json.dumps(value, ensure_ascii=False, allow_nan=False)).encode()
        self.send_response(status)
        self.send_header('Content-Type', ('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get('Host') != HOST:
            return self.send({}, 403)
        if self.path == '/':
            return self.send(PAGE)
        if self.path == '/data':
            return self.send(snapshot())
        self.send({}, 404)

    def do_POST(self):
        if (self.path != '/run' or self.headers.get('Host') != HOST or
                self.headers.get('Origin') != 'http://'+HOST or
                self.headers.get('Content-Type') != 'application/json'):
            return self.send({}, 403)
        if not LOCK.acquire(False):
            return self.send({'error':'Уже идёт расчёт.'}, 409)
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length < 65536:
                raise ValueError('Размер запроса')
            result = simulate(json.loads(self.rfile.read(length)))
            try:
                folder = history_dir()
                folder.mkdir(parents=True, exist_ok=True)
                path = folder/(str(time.time_ns())+'.json')
                temp = path.with_suffix('.tmp')
                temp.write_text(json.dumps(result, allow_nan=False), encoding='utf-8')
                temp.replace(path)
            except OSError:
                result['unsaved'] = True
            self.send(result)
        except Exception as e:
            self.send({'error':str(e) if isinstance(e, ValueError) else
                       'Ошибка расчёта или загрузки данных · '+type(e).__name__}, 400)
        finally:
            LOCK.release()


PAGE = r"""<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Strategy Lab</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0c0f14;color:#edf2fa;font:14px/1.5 "Segoe UI",Arial,sans-serif;color-scheme:dark;--line:#272e39;--green:#57e4bb;--muted:#97a4b7}
header,.row,nav,.tools{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
header{padding:16px 4vw;border-bottom:1px solid var(--line);background:#10141b}
strong{font-size:19px;letter-spacing:-.6px}header strong{margin-right:3vw}header svg{width:32px}
main{width:min(1360px,93%);margin:30px auto 70px}
button,input,select{background:#181f2a;border:1px solid #303a47;color:inherit;font:inherit;padding:9px 14px;border-radius:4px;max-width:100%;accent-color:var(--green)}
button,select,label{cursor:pointer}button:hover,tr:hover{background:#222b37}button:disabled{opacity:.55}
nav button,.link{background:none;border:0;color:var(--muted);padding:8px}
nav button.on{color:var(--green);background:#16322e}
.primary{background:var(--green);border-color:transparent;color:#09221b;font-weight:650}.primary:hover{background:#90f4d6}
.end{margin-left:auto}.row{justify-content:space-between}h1,h2,p{margin:0}h1{font-size:28px;letter-spacing:-1px}h2{font-size:17px;font-weight:600}
small,.sub,th{font-size:13px;color:var(--muted);font-weight:400}.sub{margin:5px 0 18px}
.panel,.cards>div{border:1px solid var(--line);background:#12171f;border-radius:5px;padding:20px;min-width:0}
.cards,.grid,.split{display:grid;gap:14px;margin:17px 0}.cards{grid-template-columns:repeat(4,1fr)}.grid{grid-template-columns:minmax(0,2.4fr) minmax(270px,1fr)}.split{grid-template-columns:1fr 1fr}
b,.num,td{font-variant-numeric:tabular-nums}.cards b{display:block;font-size:26px;margin-top:6px;letter-spacing:-.7px}
.up{color:var(--green)}.down,#error{color:#ff858e}.warn{color:#edbd78;font-size:13px;margin:10px 0}
canvas{display:block;width:100%;height:304px;margin-top:14px}.scroll{overflow:auto;max-height:520px}
table{width:100%;border-collapse:collapse;white-space:nowrap}td,th{padding:12px 10px;text-align:right;border-bottom:1px solid var(--line)}td:first-child,th:first-child{text-align:left}
th{position:sticky;top:0;background:#12171f;z-index:1}.dot{display:inline-block;width:9px;height:9px;margin-right:8px;border-radius:2px}
.pick{display:flex;align-items:center;gap:7px;padding:8px 0;overflow-wrap:anywhere}.pick input{flex-shrink:0}.pick span{margin-left:auto}
#legend{max-height:304px;overflow:auto;margin-top:14px}.tools{margin:14px 0}.tools label>*{display:block;margin-top:5px}
#tip{position:fixed;pointer-events:none;background:#0b0f16f5;border:1px solid #435164;padding:12px;max-height:55vh;overflow:hidden;font-size:12px}
#status{padding:12px 0;color:var(--green)}#error{overflow-wrap:anywhere}.hide,[hidden]{display:none!important}
@media(max-width:900px){.grid,.split{grid-template-columns:1fr}.cards{grid-template-columns:1fr 1fr}nav{order:3;width:100%;gap:3px}header{gap:6px}.panel,.cards>div{padding:13px}main{margin-top:16px}.cards b{font-size:21px}.cards{gap:8px}nav button{font-size:13px}.row .end{margin-left:0}}
</style>
<header><svg viewBox="0 0 36 36" fill="none" stroke="#57e4bb" stroke-width="4"><path d="M2 25L12 9L18 19L25 7M11 30L18 22L24 28L34 11"/></svg><strong>Strategy Lab</strong>
<nav id="nav"></nav><small class="end">SPOT &nbsp; / &nbsp; 1H &nbsp; <span class="up">● Local</span></small></header>
<main><div id="error"></div><div id="top" class="row"><h1 id="title"></h1><div class="row"><select id="report" aria-label="Отчёт"></select><button class="primary" onclick="go(3)">＋ Новый прогон</button></div></div>
<div id="meta" class="sub"></div><section id="view"></section>
<section id="lab" hidden><h1>Новый прогон</h1><p class="sub">Симуляция · 1 час · 200 свечей прогрева · равные доли активов · капитал приведён к $100</p>
<div class="panel"><div class="tools"><label>Данные<select id="mode" onchange="modeChange()"><option>История из CSV</option><option>Актуальные свечи</option></select></label>
<label>Баров<input type="number" id="bars" value="1200" min="50" max="8760" step="1"></label>
<label>Последняя свеча UTC<input id="date" type="datetime-local" step="3600"></label>
<label>Сдвиг назад, ч<input id="offset" type="number" min="0" max="8760" value="0"></label></div>
<div class="tools" id="quick"></div><small id="hint"></small></div>
<div class="split"><div class="panel"><div class="row"><h2>Стратегии</h2><button onclick="allOf('bots')">Все / снять</button></div><div class="scroll" id="bots"></div></div>
<div class="panel"><div class="row"><h2>Активы</h2><button onclick="allOf('pairs')">Все / снять</button></div><p class="sub">Последняя локальная свеча · UTC</p><div class="scroll" id="pairs"></div></div></div>
<div class="row"><small>Только доверенные Python-стратегии. Результаты сохраняются в ~/.strategy-lab.</small><button class="primary" id="run" onclick="runTest()">Запустить тест</button></div>
<div id="status" role="status"></div></section><div hidden id="tip"></div></main>
<script>
const $=id=>document.getElementById(id), esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const pages=['Обзор','Сравнение','Стратегии','Тесты','Портфель'], colors=['#57e4bb','#859fff','#ffc171','#e58bd1','#6ad9ff','#fc7c80','#c9ed73','#bc94ff']
let data,reports,d,tab=0,chosen=new Set(),focusIndex=0,sortBy='ret',direction=-1
const fmt=t=>new Date(t).toISOString().slice(0,16).replace('T',' '), pct=x=>x==null?'—':'<span class="'+(x>=0?'up':'down')+'">'+(x>0?'+':'')+x.toFixed(2)+'%</span>'
const dot=i=>'<i class="dot" style="background:'+colors[i%colors.length]+'"></i>', table=(h,body)=>'<div class="scroll"><table><thead><tr>'+h.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+body+'</tbody></table></div>'
function init(x){
 data=x;reports=x.reports
 $('error').textContent=x.errors.length?'Не удалось прочитать: '+x.errors.join(', '):''
 $('bots').innerHTML=x.bots.map((n,i)=>check(n,i<2)).join('')
 $('pairs').innerHTML=Object.entries(x.ranges).map(([s,r])=>check(s,['BTCUSDT','ETHUSDT'].includes(s),fmt(r[1]))).join('')
 $('quick').innerHTML=[1200,3800,8760].map(n=>'<button onclick="$(\'bars\').value='+n+'">'+n+' ч</button>').join('')+'<button id="prev" onclick="$(\'offset\').value=$(\'bars\').value">Предыдущее окно</button>'
 modeChange();selectReport(0)
}
function check(name,on,note=''){return '<label class="pick"><input type="checkbox" value="'+esc(name)+'" '+(on?'checked':'')+'>'+esc(name)+'<span class="sub" style="margin:0 0 0 auto">'+note+'</span></label>'}
function allOf(id){let list=[...$(id).querySelectorAll('input')],v=list.some(i=>!i.checked);list.forEach(i=>i.checked=v)}
function modeChange(){
 let live=$('mode').selectedIndex===1
 for(let id of ['date','offset','prev'])$(id).disabled=live
 $('hint').textContent=live?'По кнопке запуска загрузятся закрытые свечи Binance или Bybit. Кеш и виртуальная гонка не изменятся.':'Пустая дата — последняя метка среди выбранных CSV. Сдвиг отсчитывается от указанной даты. Все пары должны покрывать одно окно.'
}
function selectReport(i){
 d=reports[i];chosen=new Set(d?.rows.slice(0,3).map((_,i)=>i));focusIndex=0
 $('report').innerHTML=reports.map((r,j)=>'<option value="'+j+'">'+esc(r.title)+' · '+esc(r.stamp.slice(0,10))+'</option>').join('')
 $('report').value=i;go(d?(tab===3?0:tab):3)
}
$('report').onchange=e=>selectReport(+e.target.value)
function go(i){
 tab=i;$('tip').hidden=true
 $('nav').innerHTML=pages.map((p,j)=>'<button class="'+(i===j?'on':'')+'" onclick="go('+j+')" '+(!d&&j!==3?'disabled':'')+'>'+p+'</button>').join('')
 $('lab').hidden=i!==3;for(let id of ['top','meta','view'])$(id).hidden=i===3
 if(i===3)return
 $('title').textContent=pages[i]
 $('meta').innerHTML=esc(d.stamp)+' · '+d.symbols.length+' пар · '+d.rows.length+' стратегий'+(d.unsaved?' · Не удалось сохранить результат на диск':'')+(d.legacy?'<div class="warn">Архивный отчёт. Время свечей разных пар могло не совпадать.</div>':'')+(d.sources?'<br>'+esc(d.sources.join(' · ')):'')
 let r=d.rows[0],v=$('view')
 if(i===2){detail();return}
 if(i===4){portfolio();return}
 v.innerHTML=(i===0?'<div class="cards">'+[['Капитал лидера','$'+(100+r.ret).toFixed(2)],['Доходность',pct(r.ret)],['Макс. просадка',pct(r.dd)],['Сделки лидера',r.trades]].map(([k,a])=>'<div><small>'+k+'</small><b>'+a+'</b></div>').join('')+'</div>':'')+
 '<div class="grid"><div class="panel"><div class="row"><h2>Динамика капитала</h2><select id="metric" onchange="plot()"><option>Капитал, $</option><option>Доходность, %</option></select></div><canvas id="chart"></canvas><small id="extent"></small></div><div class="panel"><div class="row"><h2>На графике</h2><button class="link" onclick="toggleAll()">Все / снять</button></div><div id="legend"></div></div></div>'+
 '<div class="panel"><div class="row"><h2>Рейтинг стратегий</h2><input placeholder="Найти стратегию" id="search" oninput="rank()"></div><div id="rank"></div></div>'
 legend();rank();plot()
}
function legend(){
 $('legend').innerHTML=d.rows.map((r,j)=>'<label class="pick"><input type="checkbox" '+(chosen.has(j)?'checked':'')+' onchange="toggle('+j+')">'+dot(j)+esc(r.name)+' '+pct(r.ret)+'</label>').join('')
}
function toggle(j){if(chosen.has(j))chosen.delete(j);else chosen.add(j);plot()}
function toggleAll(){chosen=new Set(chosen.size===d.rows.length?[]:d.rows.map((_,j)=>j));legend();plot()}
function rank(){
 let rows=d.rows.map((r,j)=>({...r,j})).filter(r=>r.name.toLowerCase().includes($('search').value.toLowerCase())).sort((a,b)=>direction*(a[sortBy]-b[sortBy]))
 $('rank').innerHTML=table(['Стратегия',...['ret','dd','trades'].map((k,j)=>'<button class="link" onclick="sortRows(\''+k+'\')">'+['Доходность','Просадка','Сделки'][j]+(sortBy===k?(direction<0?' ↓':' ↑'):'')+'</button>')],rows.map(r=>'<tr><td>'+dot(r.j)+'<button class="link" onclick="focusIndex='+r.j+';go(2)">'+esc(r.name)+'</button></td><td>'+pct(r.ret)+'</td><td>'+pct(r.dd)+'</td><td>'+r.trades+'</td></tr>').join(''))
}
function sortRows(k){direction=k===sortBy?-direction:-1;sortBy=k;rank()}
function detail(){
 let r=d.rows[focusIndex]
 $('view').innerHTML='<div class="tools"><select onchange="focusIndex=this.selectedIndex;detail()">'+d.rows.map((a,j)=>'<option '+(focusIndex===j?'selected':'')+'>'+esc(a.name)+'</option>').join('')+'</select> '+pct(r.ret)+' · Просадка '+pct(r.dd)+' · Сделок '+r.trades+'</div><div class="panel"><h2>Доходность по активам</h2>'+table(['Пара','Результат'],Object.entries(r.assets).sort((a,b)=>b[1]-a[1]).map(([s,x])=>'<tr><td>'+esc(s)+'</td><td>'+pct(x)+'</td></tr>').join(''))+'</div>'+
 (r.history?.length?'<div class="panel"><h2>Виртуальные сделки</h2>'+table(['UTC','Пара','Сторона','Цена','Объём','Комиссия'],r.history.map(t=>'<tr>'+[fmt(t.ts),t.symbol,t.side,t.price,t.qty,t.fee.toFixed(5)].map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join(''))+'</div>':'')
}
function portfolio(){
 let rows=[...chosen].map(i=>d.rows[i])
 $('view').innerHTML='<div class="panel"><div class="row"><h2>Равные доли стратегий</h2><button onclick="go(1)">Изменить состав</button></div><p class="sub">Выбрано на графике: '+rows.length+' · Среднее итоговых доходностей. Периоды участия в гонке могут различаться.</p>'+
 (rows.length?'<h1>'+pct(rows.reduce((a,r)=>a+r.ret,0)/rows.length)+'</h1><p class="sub">'+rows.map(r=>esc(r.name)).join(' · ')+'</p>':'Выберите стратегии в сравнении.')+'</div><br><div class="panel"><h2>Доходность по парам</h2>'+table(['Стратегия',...d.symbols.map(esc)],rows.map(r=>'<tr><td>'+esc(r.name)+'</td>'+d.symbols.map(s=>'<td style="background:'+(r.assets[s]>0?'#16302d':r.assets[s]<0?'#301e26':'transparent')+'">'+pct(r.assets[s])+'</td>').join('')+'</tr>').join(''))+'</div>'
}
function plot(){
 let c=$('chart');if(!c||tab>1)return
 let w=c.clientWidth,h=c.clientHeight,scale=devicePixelRatio,ctx=c.getContext('2d')
 c.width=w*scale;c.height=h*scale;ctx.scale(scale,scale)
 let min=100,max=100,start=Infinity,end=-Infinity,series=[...chosen].map(i=>[i,d.rows[i].points])
 c.onmousemove=null;$('extent').textContent=''
 if(!series.length){$('extent').textContent='Выберите стратегии для графика';return}
 for(let [,points] of series)for(let [t,v] of points){min=Math.min(v,min);max=Math.max(v,max);start=Math.min(start,t);end=Math.max(end,t)}
 let pad=(max-min)*.09||1;min-=pad;max+=pad
 let x=t=>8+(w-74)*(t-start)/(end-start||1), y=v=>12+(h-44)*(max-v)/(max-min)
 let value=v=>$('metric').selectedIndex?(v-100).toFixed(2)+'%':'$'+v.toFixed(2)
 ctx.font='12px Segoe UI';ctx.fillStyle='#98a6bb'
 for(let i=0;i<6;i++){let v=min+(max-min)*i/5;ctx.fillRect(0,y(v),0,1);ctx.strokeStyle='#28303c';ctx.beginPath();ctx.moveTo(6,y(v));ctx.lineTo(w-65,y(v));ctx.stroke();ctx.fillText(value(v),w-61,y(v)+4)}
 let steps=w<500?2:5
 for(let i=0;i<=steps;i++){let t=start+(end-start)*i/steps;ctx.fillText(fmt(t).slice(5,10),x(t)-6,h-6)}
 for(let [i,points] of series){
  ctx.strokeStyle=colors[i%colors.length];ctx.lineWidth=1.8;ctx.setLineDash(i>=8?[5,3]:[]);ctx.beginPath()
  for(let [t,v] of points)ctx.lineTo(x(t),y(v))
  ctx.stroke()
 }
 $('extent').textContent=fmt(start)+' — '+fmt(end)+' UTC'
 c.onmousemove=e=>{
  let t=start+Math.max(0,Math.min(1,(e.offsetX-8)/(w-74)))*(end-start),tip=$('tip')
  tip.innerHTML=fmt(Math.round(t/3600000)*3600000)+' UTC'+series.map(([i,p])=>{
   let a=0,b=p.length-1;while(a<b){let m=(a+b)>>1;if(p[m][0]<t)a=m+1;else b=m}
   if(a&&t-p[a-1][0]<p[a][0]-t)a--
   return '<br>'+dot(i)+esc(d.rows[i].name)+' '+(t<p[0][0]||t>p.at(-1)[0]?'—':value(p[a][1]))
  }).join('')
  tip.hidden=false;tip.style.left=Math.max(0,Math.min(innerWidth-tip.offsetWidth,e.clientX+12))+'px';tip.style.top=Math.max(0,Math.min(innerHeight-tip.offsetHeight,e.clientY+12))+'px'
 }
 c.onmouseleave=()=>$('tip').hidden=true
}
window.onresize=plot
async function runTest(){
 let values=id=>[...$(id).querySelectorAll('input:checked')].map(x=>x.value)
 let live=$('mode').selectedIndex===1,q={names:values('bots'),symbols:values('pairs'),bars:+$('bars').value,offset:live?0:+$('offset').value,end:!live&&$('date').value?Date.parse($('date').value+'Z'):null,live}
 $('run').disabled=true;$('status').textContent='Расчёт…'
 try{
  let res=await fetch('/run',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(q)}),r=await res.json()
  if(!res.ok)throw Error(r.error||'Ошибка запроса')
  reports.unshift(r);$('status').textContent='Готово. В списке доступны 20 последних сохранённых тестов.'
  selectReport(0);go(0);scrollTo(0,0)
 }catch(e){$('status').textContent=e.message}finally{$('run').disabled=false}
}
fetch('/data').then(r=>r.json()).then(init).catch(e=>$('error').textContent='Ошибка чтения данных: '+e.message)
</script></html>"""


if __name__ == '__main__':
    ROOT = locate()
    sys.path.insert(0, str(ROOT))
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    HOST = '127.0.0.1:'+str(server.server_port)
    print('Strategy Lab  http://'+HOST+'  |  Ctrl+C to stop')
    webbrowser.open('http://'+HOST)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
