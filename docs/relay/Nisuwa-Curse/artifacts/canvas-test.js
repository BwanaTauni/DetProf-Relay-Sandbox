const assert = require('node:assert/strict');
const path = require('node:path');
class P { constructor(){this.ops=[];} moveTo(x,y){this.ops.push(['M',x,y]);} lineTo(x,y){this.ops.push(['L',x,y]);} rect(x,y,w,h){this.ops.push(['R',x,y,w,h]);} closePath(){this.ops.push(['Z']);} }
global.Path2D=P; global.devicePixelRatio=1; global.requestAnimationFrame=()=>1; global.cancelAnimationFrame=()=>{};
let trace=[];
const ctx={strokeStyle:'',fillStyle:'',setTransform(){},fillRect(){},save(){},restore(){},translate(){},setLineDash(){},beginPath(){},clip(){},rect(){},createPattern(){return '#fff';},stroke(p){if(p?.ops) trace.push({op:'stroke',style:this.strokeStyle,ops:p.ops});},fill(p){if(p?.ops) trace.push({op:'fill',style:this.fillStyle,ops:p.ops});}};
global.document={createElement:()=>({getContext:()=>ctx})};
const canvas={style:{},getContext:()=>ctx,getBoundingClientRect:()=>({width:800,height:500,left:0,top:0}),addEventListener(){},setPointerCapture(){}};
require(path.resolve('docs/canvas_render.js'));
const renderer=global.DetProfCanvas.createRenderer(canvas,{mode:'photo'});
renderer.setLayers({fabric:false,source:false,stitches:true,underlay:true,jumps:true,trims:true,needles:true});
const plan={width:100,height:60,palette:['#aa0000','#0000bb'],source:[],stitches:[['stitch',1,2,3,4,0,1]],machine_mm_per_px:.2,machine_events:[
 ['jump',0,0,-40,20,0,1,null,null,false,false],
 ['underlay',-40,20,-35,20,0,1,2,'tie',true,false],
 ['stitch',-35,20,-20,10,0,1,0,'stitch',false,false],
 ['trim',-20,10,-20,10,null,null,null,null,false,false],
 ['color',-20,10,-20,10,1,null,null,null,false,false],
 ['jump',-20,10,20,-10,1,2,null,null,false,false],
 ['stitch',20,-10,30,-15,1,2,1,'connect',false,true],
 ['stitch',30,-15,40,-20,1,2,1,'stitch',false,false],
]};
renderer.setData(plan);trace=[];renderer.redraw();assert(trace.some(t=>t.ops.some(o=>o[0]==='M'&&o[1]===1&&o[2]===2)),'photo A missing');
renderer.zoomBy(1.4);const before=renderer.getView();renderer.setMode('dst');trace=[];renderer.redraw();assert.deepEqual(renderer.getView(),before);
const actual=trace.filter(t=>t.op==='stroke'&&plan.palette.includes(t.style)).flatMap(t=>t.ops);
const expected=plan.machine_events.filter(e=>e[0]==='stitch'||e[0]==='underlay').flatMap(e=>[['M',50+e[1]/2,30-e[2]/2],['L',50+e[3]/2,30-e[4]/2]]);
assert.deepEqual(actual,expected,'DST must draw actual B penetrations in order');
const count=style=>trace.filter(t=>t.op==='stroke'&&t.style===style).reduce((n,t)=>n+t.ops.length,0);
assert.equal(count('#d9342b'),4);assert.equal(count('#1e6fd9'),4);assert.equal(count('#0b8d77'),5);
assert.equal(trace.filter(t=>t.op==='fill'&&t.style==='#111111').flatMap(t=>t.ops).filter(o=>o[0]==='R').length,4);
renderer.setMode('photo');assert.deepEqual(renderer.getView(),before);trace=[];renderer.redraw();assert(trace.some(t=>t.ops.some(o=>o[0]==='M'&&o[1]===1&&o[2]===2)));
renderer.setMode('dst');renderer.setData({...plan,width:200,height:120},true);const after=renderer.getView();assert(Math.abs(after.scale/after.fit-before.scale/before.fit)<1e-10,'relative zoom must survive refresh');
console.log('PASS machine points, order, jumps, trims, colors, real needle dots, photo and zoom');
