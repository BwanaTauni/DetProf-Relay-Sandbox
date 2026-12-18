// ==UserScript==
// @name         Arena DetProf Pilot
// @namespace    https://arena.ai/
// @version      1.0.0
// @match        https://arena.ai/*
// @match        https://*.arena.ai/*
// @grant        GM_setValue
// @grant        GM_getValue
// @grant        GM_xmlhttpRequest
// @connect      aitunnel.ru
// @connect      api.aitunnel.ru
// @run-at       document-idle
// ==/UserScript==
(() => { 'use strict'; const TICK = 3000, TAIL = 3500, MODEL = 'deepseek-v4.1-flash-1017';
const S = {running: false, cur: 1, step: 5, end: 30,
roadmap: 'docs/GAME_ROADMAP.md', stable: 0, tail: null, pending: false,
uiDone: false, lastReport: '', handled: '', rule: '—', ai: false,
key: '', model: MODEL, aiBusy: false}; const ui = {}, $ = (s, r = document) => r.querySelector(s);
const text = n => (n?.textContent || '').replace(/\s+/g, ' ').trim();
const visible = n => !!n && !!(n.offsetWidth || n.offsetHeight || n.getClientRects().length);
function node(tag, label, parent) { const n = document.createElement(tag);
if (label) n.textContent = label; if (parent) parent.append(n); return n; }
function field(label, control) { const wrap = node('label', '', ui.panel);
wrap.style.cssText = 'display:block;margin:5px 0';
wrap.append(document.createTextNode(label), control);
control.style.display = 'block'; control.style.marginTop = '3px'; }
function add(tag, label, value = '') { const control = node(tag, '', ui.panel);
if (value) control.value = value; control.style.cssText = 'width:100%;boxSizing:border-box';
field(label, control); return control; } function drag(handle, panel) { let x = 0, y = 0;
handle.addEventListener('pointerdown', e => { if (e.target !== handle) return;
x = e.clientX - panel.offsetLeft; y = e.clientY - panel.offsetTop; const move = ev => {
panel.style.left = `${ev.clientX - x}px`;
panel.style.top = `${ev.clientY - y}px`; panel.style.right = 'auto'; }; const up = () => {
document.removeEventListener('pointermove', move); document.removeEventListener('pointerup', up); };
document.addEventListener('pointermove', move); document.addEventListener('pointerup', up); }); }
function buildControls() { ui.code = add('input', 'Код этапа / Диапазон волн',
'W01-W30 | STEP:5 | ROADMAP:docs/GAME_ROADMAP.md');
ui.plan = add('textarea', 'План волн (построчно)');
ui.plan.rows = 3; ui.plan.placeholder = 'W01-W05: задача';
ui.mode = add('select', 'Режим');
for (const [v, l] of [
['ai', 'Автомат + ИИ-резерв'], ['auto', 'Только автомат (0 ₽)']
]) {
const option = node('option', l, ui.mode); option.value = v; } ui.mode.value = 'ai';
ui.key = add('input', 'AITunnel Key');
ui.key.type = 'password'; ui.key.placeholder = 'AITunnel Key';
ui.key.value = String(GM_getValue('arenaPilotKey', '')); ui.model = add('select', 'Модель');
for (const name of [MODEL, 'deepseek-v3.2']) {
const option = node('option', name, ui.model); option.value = name; } } function buildPanel() {
const panel = node('div', '', document.body); Object.assign(panel.style, {
position: 'fixed', top: '12px', right: '12px', zIndex: '2147483647',
width: '320px', height: '410px', maxHeight: '90vh', overflowY: 'scroll',
padding: '8px', boxSizing: 'border-box', background: '#111', color: '#eee',
border: '1px solid #777', borderRadius: '8px', font: '12px sans-serif' }); ui.panel = panel;
const head = node('div', 'DetProf Pilot', panel);
head.style.cssText = 'cursor:move;font-weight:bold;margin-bottom:6px';
drag(head, panel); ui.counter = node('div', '', panel);
buildControls(); ui.button = node('button', 'Старт', panel);
ui.button.style.cssText = 'width:100%;margin:6px 0';
ui.log = node('div', 'Правило: —', panel); }
function saveFields() {
GM_setValue('arenaPilotCode', ui.code.value);
GM_setValue('arenaPilotPlan', ui.plan.value);
GM_setValue('arenaPilotMode', ui.mode.value);
GM_setValue('arenaPilotKey', ui.key.value);
GM_setValue('arenaPilotModel', ui.model.value);
S.ai = ui.mode.value === 'ai'; S.key = ui.key.value.trim();
S.model = ui.model.value;
}
function restoreFields() {
ui.code.value = String(GM_getValue('arenaPilotCode', ui.code.value));
ui.plan.value = String(GM_getValue('arenaPilotPlan', ui.plan.value));
ui.mode.value = String(GM_getValue('arenaPilotMode', 'ai'));
ui.key.value = String(GM_getValue('arenaPilotKey', ui.key.value));
const model = String(GM_getValue('arenaPilotModel', MODEL));
if (![...ui.model.options].some(option => option.value === model)) {
const option = node('option', model, ui.model); option.value = model;
}
ui.model.value = model;
if (!['ai', 'auto'].includes(ui.mode.value)) ui.mode.value = 'ai';
S.ai = ui.mode.value === 'ai'; S.key = ui.key.value.trim(); S.model = model;
}
function parseCode(raw) { const range = raw.match(/W(\d+)\s*-\s*W?(\d+)/i);
const end = raw.match(/W_END\s*[:=]\s*W?(\d+)/i);
if (!range) throw new Error('ожидался диапазон W01-W30');
const first = Number(range[1]), last = Number(range[2]);
const step = Number((raw.match(/STEP\s*:\s*(\d+)/i) || [])[1] || 5);
const finish = end ? Number(end[1]) : last;
if (first < 1 || finish < first || step < 1 || step > 5) {
throw new Error('нужны 1 <= STEP <= 5 и корректный W_END'); }
const roadmap = (raw.match(/ROADMAP\s*:\s*([^|]+)/i) || [])[1];
return {cur: first, step, end: finish, roadmap: roadmap?.trim() || 'docs/GAME_ROADMAP.md'}; }
function pad(n) { return String(n).padStart(2, '0'); } function batch() {
const last = Math.min(S.cur + S.step - 1, S.end); return `W${pad(S.cur)}..W${pad(last)}`; }
function planFor() { const from = S.cur, to = Math.min(S.cur + S.step - 1, S.end);
const general = [], picked = []; for (const line of ui.plan.value.split('\n')) {
const row = line.trim(); const match = row.match(/^W?(\d+)(?:\s*-\s*W?(\d+))?\s*[:|]/i);
if (!match) { if (row) general.push(row); continue; }
const first = Number(match[1]), last = Number(match[2] || match[1]);
if (first <= to && last >= from) picked.push(row); }
return (picked.length ? picked : general).join('\n'); } function wavePrompt() {
const plan = planFor() || 'допиши план волн'; return [
`[PILOT|WAVE:${batch()}|STEP:${S.step}|ROADMAP:${S.roadmap}]`, `Цель: ${plan}`,
'DetProf v3.3: brief -> run -> relay check -> commit; <=2 файлов/волна.',
'После каждой пачки дождись явного «Одобряю push».',
`W_END=W${pad(S.end)}; не выходи за диапазон.`
].join('\n'); } function getReport() { const main = $('main'); if (!main) return '';
const raw = text(main), tagged = raw.lastIndexOf('[PILOT|');
const marked = Math.max(raw.lastIndexOf('ВОЛНА:'), raw.lastIndexOf('RUN:'));
const at = tagged >= 0 ? tagged : marked; const report = at >= 0 ? raw.slice(at) : raw.slice(-1800);
const marker = /\[PILOT\||ВОЛНА|RUN|нарушени|ошибк|error|fail|test|compil/i;
return marker.test(report) ? report.slice(-5000) : ''; } function busy(editor) {
const scope = editor?.closest('[role="dialog"]') || editor?.closest('main') ||
  $('main') || document;
const stop = scope.querySelector( '[data-perf-target="stop"],[data-perf-target="stop-generation"]');
if (stop && visible(stop)) return true;
return [...scope.querySelectorAll('button,[role="button"]')].some(button => {
const label = `${text(button)} ${button.getAttribute('aria-label') || ''}`;
return /стоп|stop|останов/i.test(label); }); }
function continueCard() { const main = $('main');
if (!main) return false; const nodes = [...main.querySelectorAll(
'button,a,[role="button"],span,div')].reverse(); const hit = nodes.find(item => visible(item) &&
/^Продолжить работу$/i.test(text(item))); if (!hit) return false;
(hit.closest('button,a,[role="button"]') || hit).click();
S.pending = true; S.uiDone = true; S.tail = null; S.stable = 0;
S.rule = 'S1_CONTINUE_CARD'; update(); return true; }
function labelOf(radio) { const label = radio.closest('label');
return text(label) || radio.getAttribute('aria-label') || text(radio.parentElement); }
function radioSubmit() { const main = $('main'); if (!main) return false;
const radios = [...main.querySelectorAll('input[type="radio"]')].filter(visible);
if (!radios.length) return false;
const card = radios[0].closest('[role="dialog"],.card,[data-testid*="card" i]') ||
radios[0].parentElement; const submit = [...card.querySelectorAll('button')].find(button =>
visible(button) && !button.disabled && button.getAttribute('aria-disabled') !== 'true' &&
/^submit$/i.test(text(button))); if (!submit) return false;
const options = [...card.querySelectorAll('input[type="radio"]')].filter(visible);
if (!options.length) return false;
const safe = options.find(radio => /Разбить|Одобряю|250/i.test(labelOf(radio)));
(safe || options[0]).click(); const report = getReport(); submit.click();
S.handled = report; S.lastReport = getReport(); S.uiDone = true;
S.rule = 'S2_RADIO_SUBMIT'; update(); return true; } function isGreen(report) {
const tag = /\[PILOT\|[^\]]+\]/i.test(report) && /RUN:0/i.test(report) &&
/RELAY:GREEN/i.test(report);
const plain = /0\s+нарушени[йя]/i.test(report) &&
/GREEN|ЗЕЛЁН/i.test(report); return tag || plain; }
function findSend(editor) {
const direct = $('button[data-perf-target="send"]');
const active = button => visible(button) && !button.disabled &&
  button.getAttribute('aria-disabled') !== 'true';
if (direct && active(direct)) return direct;
const scope = editor.parentElement || editor;
const buttons = [...scope.querySelectorAll('button')].filter(active);
return buttons[buttons.length - 1] || null;
}
function sendPrompt(prompt, report = getReport()) {
S.handled = report; S.uiDone = true; S.pending = false;
const editor = $('[role="textbox"][contenteditable="true"]');
if (!editor) return false;
editor.focus();
const selection = window.getSelection(), range = document.createRange();
range.selectNodeContents(editor); selection.removeAllRanges(); selection.addRange(range);
document.execCommand('insertText', false, prompt);
if (!editor.textContent.includes(prompt.slice(0, 40))) editor.textContent = prompt;
editor.dispatchEvent(new Event('input', {bubbles: true}));
setTimeout(() => {
const button = findSend(editor);
if (!button) { S.rule = 'SEND_BLOCKED'; update(); return; }
button.click(); S.lastReport = getReport(); update();
}, 250);
return true; } function aiRequest(context) {
GM_xmlhttpRequest({ method: 'POST', url: 'https://api.aitunnel.ru/v1/chat/completions',
headers: {'Content-Type': 'application/json', 'Authorization': `Bearer ${S.key}`},
data: JSON.stringify({model: S.model,
messages: [{role: 'user', content: context}], max_tokens: 900, temperature: 0.15}),
onload: response => { S.aiBusy = false; try { if (response.status < 200 || response.status >= 300) {
throw new Error(`HTTP ${response.status}`); } const data = JSON.parse(response.responseText);
const prompt = data.choices?.[0]?.message?.content;
if (typeof prompt !== 'string' || !prompt) throw new Error('пустой ответ');
sendPrompt(prompt, S.handled); } catch (error) { S.rule = `S6_ERROR: ${error.message}`; } update();
}, onerror: () => { S.aiBusy = false; S.rule = 'S6_ERROR'; update(); } }); }
function aiFallback(report) { if (S.aiBusy) return;
if (!S.key) { S.rule = 'S6_NO_KEY'; update(); return; } const context = [
'DetProf v3.3: <=2 файлов/волна; brief -> run -> relay check -> commit.',
`Цель волны: ${wavePrompt()}`,
`Последние 1800 символов отчёта: ${report.slice(-1800)}`
].join('\n'); S.aiBusy = true; S.uiDone = true; S.rule = 'S6_AI_FALLBACK';
aiRequest(context); update(); } function observe() { const main = $('main');
const editor = $('[role="textbox"][contenteditable="true"]');
if (!main) { S.stable = 0; S.tail = null; return null; }
const tail = main.textContent.slice(-TAIL); if (tail !== S.tail) { S.tail = tail; S.stable = 0; }
else S.stable += 1;
const idle = S.stable >= 4 && !busy(editor);
return {idle, ready: idle && !!editor}; } function syncReport() {
const report = getReport(); if (report && report !== S.lastReport) {
S.lastReport = report; S.uiDone = false; } return report; } function advance() {
if (S.cur + S.step - 1 >= S.end) { S.running = false; S.rule = 'W_END'; return false; }
S.cur += S.step; return true; } function tick() { if (!S.running) return; const view = observe();
if (!view) return; const report = syncReport();
if (S.pending) { if (view.ready) sendPrompt(wavePrompt(), report); return; }
if (S.aiBusy || !view.idle || S.uiDone) return;
if (continueCard() || radioSubmit()) return;
if (!view.ready) return;
if (!report || report === S.handled) return; const green = isGreen(report);
if (!green && /дрейф карты|MAP\.md/i.test(report)) {
sendPrompt(MAP_PROMPT, report); S.rule = 'S3_MAP_DRIFT';
} else if (!green &&
/превышение лимита|250 строк|ширины/i.test(report)) {
sendPrompt(LIMIT_PROMPT, report); S.rule = 'S4_LIMIT_ERROR'; } else if (green) { const old = S.cur;
if (!advance()) S.rule = 'S5_WAVE_NEXT'; else if (!sendPrompt(wavePrompt(), report)) {
S.cur = old; S.rule = 'S5_SEND_BLOCKED'; } else S.rule = 'S5_WAVE_NEXT'; } else {
S.handled = report; if (S.ai) aiFallback(report); else { S.rule = 'S6_OFF'; update(); } } update();
} function startStop() { saveFields();
if (S.running) {
S.running = false; S.rule = 'СТОП'; update(); return; }
try { const config = parseCode(ui.code.value); Object.assign(S, config, {
running: true, pending: false, uiDone: false, stable: 0, tail: null,
handled: '', lastReport: '', rule: 'СТАРТ', aiBusy: false });
S.ai = ui.mode.value === 'ai'; S.key = ui.key.value.trim(); S.model = ui.model.value;
update(); tick();
} catch (error) { S.rule = `КОНФИГ: ${error.message}`; update(); } } function update() {
ui.counter.textContent = `${batch()} / W_END=W${pad(S.end)}`;
ui.button.textContent = S.running ? 'Стоп' : 'Старт';
ui.log.textContent = `Правило: ${S.rule}`; }
function wire() {
ui.button.addEventListener('click', startStop);
for (const control of [ui.code, ui.plan, ui.mode, ui.key, ui.model]) {
control.addEventListener('change', saveFields);
}
} const MAP_PROMPT =
'Открой `python3 -m detprof brief` на изменённый файл и `MAP.md`, ' +
'синхронизируй точное число строк в `MAP.md`, ' +
'повтори `detprof run` + ' +
'`relay check` и закоммить'; const LIMIT_PROMPT =
'Вынеси вспомогательную логику в компактный ' +
'helper-модуль ' + '(`<= 120` строк), ' +
'укороти строки до `<= 96` символов, ' +
'обнови `MAP.md` и повтори `detprof run`';
buildPanel(); wire(); restoreFields(); update(); setInterval(tick, TICK); })();
