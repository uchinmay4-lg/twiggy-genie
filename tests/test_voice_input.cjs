const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const full=fs.readFileSync(require('node:path').join(__dirname,'../static/app.js'),'utf8');
const start=full.indexOf('(function setupVoiceInput() {');
const end=full.indexOf('\n})();',start);
assert.ok(start>=0&&end>start,'Voice setup not found');
const code=full.slice(start,end+6);
function setup({supported=true,secure=true,confirm=true,startThrows=false,busy=false}={}){
 const elements=[];
 function el(tag,text='',cls=''){const a={tag,textContent:text,className:cls,children:[],attrs:{},value:'',readOnly:false,maxLength:2000,hidden:false,append(...c){this.children.push(...c)},setAttribute(k,v){this.attrs[k]=v}};elements.push(a);return a;}
 const field=el('input'),send=el('button'),composer=el('form'),listeners={},doc={hidden:false,addEventListener(n,f){listeners[n]=f}};
 composer.insertBefore=(node)=>composer.append(node);composer.after=(node)=>composer.append(node);composer.addEventListener=(n,f)=>listeners[n]=f;
 const rec=[];
 class Recognition{constructor(){rec.push(this)}start(){if(startThrows)throw Error('test');this.onstart?.()}stop(){this.stopped=true}abort(){this.aborted=true}}
 const storage=new Map();
 vm.runInNewContext(code,{$:k=>({'#composer':composer,'#message':field,'#send':send})[k],el,window:{SpeechRecognition:supported?Recognition:undefined,isSecureContext:secure,confirm:()=>confirm,addEventListener(n,f){listeners[n]=f}},document:doc,sessionStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},isBusy:busy,isMutating:false,setTimeout:()=>1,clearTimeout:()=>{}});
 const byClass=(c)=>elements.find(x=>x.className===c);
 const mic=byClass('tg-mic'), status=byClass('tg-voice-status'),cancel=byClass('tg-voice-cancel'),lang=elements.find(e=>e.tag==='select');
 return {mic,status,cancel,lang,field,rec,listeners,doc};
}
let c=setup();c.field.value='please';c.lang.value='hi-IN';c.mic.onclick();let r=c.rec[0];
assert.equal(r.lang,'hi-IN');assert.equal(c.mic.attrs['aria-pressed'],'true');assert.ok(c.field.readOnly);
r.onresult({results:[[{transcript:'show dosa'}]]});assert.equal(c.field.value,'please show dosa');
let blocked=false,prop=false;c.listeners.submit({preventDefault(){blocked=true},stopImmediatePropagation(){prop=true}});
assert.ok(blocked&&prop&&r.stopped);r.onend();assert.equal(c.field.readOnly,false);assert.equal(c.mic.attrs['aria-pressed'],'false');assert.ok(c.status.textContent.includes('press Send'));assert.equal(c.field.value,'please show dosa');
c=setup();c.field.value='original';c.mic.onclick();r=c.rec[0];r.onresult({results:[[{transcript:'new words'}]]});c.cancel.onclick();assert.equal(c.field.value,'original');assert.ok(r.aborted);r.onend();assert.ok(c.status.textContent.includes('cancelled'));
c=setup();c.mic.onclick();r=c.rec[0];r.onerror({error:'not-allowed'});assert.ok(c.status.textContent.includes('permission denied'));assert.ok(!c.field.readOnly&&c.cancel.hidden);
c=setup({supported:false});c.mic.onclick();assert.equal(c.rec.length,0);assert.ok(c.status.textContent.includes('supported browser'));
c=setup({secure:false});c.mic.onclick();assert.equal(c.rec.length,0);
c=setup({confirm:false});c.mic.onclick();assert.equal(c.rec.length,0);
c=setup({startThrows:true});c.mic.onclick();assert.ok(!c.field.readOnly&&c.status.textContent.includes('could not start'));
c=setup({busy:true});c.mic.onclick();assert.equal(c.rec.length,0);assert.ok(c.status.textContent.includes('wait'));
c=setup();c.mic.onclick();c.doc.hidden=true;c.listeners.visibilitychange();assert.ok(c.rec[0].aborted&&c.cancel.hidden);
console.log('PASS: language, live draft, manual submission, cancellation, permissions, unavailable browser, insecure context, consent, start failure, busy state, page visibility');
