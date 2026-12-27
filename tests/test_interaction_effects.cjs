const assert=require("node:assert/strict"),fs=require("fs"),vm=require("vm");
const s=fs.readFileSync(require("node:path").join(__dirname,"../static/app.js"),"utf8");
function code(start,end){return s.slice(s.indexOf(start),s.indexOf(end,s.indexOf(start)));}
function node(tag,text="",className=""){
 const classes=new Set(className.split(" ").filter(Boolean));
 return {tag,textContent:text,className,children:[],dataset:{},classList:{add:x=>classes.add(x),remove:x=>classes.delete(x),contains:x=>classes.has(x)},append(...x){this.children.push(...x)},prepend(...x){this.children.unshift(...x)},setAttribute(k,v){this[k]=v},remove(){this.removed=true},before(x){this.previous=x}};
}
const metrics=node("small"),label=node("span"),wait=node("div"),items=node("div"),cartmsg=node("small");
wait.querySelector=()=>label;
const nodes={"#metrics":metrics,"#items":items,"#cartmsg":cartmsg};
const dish={id:"D1",name:"Dosa",price:180,diet:"veg",prep_minutes:10,spice:"medium",allergens:[]};
let failed=false,qty=0,drawers=0,rendered=0,previewRetired=0;
const ctx=vm.createContext({$:k=>k==="#tg-cart-success"?items.previous&&!items.previous.removed?items.previous:undefined:nodes[k],el:node,
 toolNames:{get_profile:"Checking preferences"},isBusy:false,isMutating:false,cartData:{items:[]},
 controls(){},api:async(path,method,body)=>{if(failed)throw Error("Budget limit");qty=body.quantity;return {items:[{dish,quantity:qty}]}},
 retirePreview:()=>previewRetired++,renderCart:()=>rendered++,openDrawer:()=>drawers++,
 clearTimeout(){},setTimeout(){return 1},action:(label,fn,cls)=>Object.assign(node("button",label,cls),{onclick:fn}),
 currency:n=>"₹"+n,cover:()=>null,photo:()=>node("img"),dietName:x=>x,listedAllergens:()=>"None listed"});
vm.runInContext(code("function tgMotionLabel(","let tgMotionLastCount")+code("async function editCart(","const steps =")+code("function tgCartAdded(","const results ="),ctx);
const t={assistant:{querySelector:()=>wait}};
ctx.tgMotionEvent(t,{type:"tool_start",name:"get_profile"});
assert.equal(label.textContent,"Checking preferences…");assert.equal(wait.dataset.state,"working");
ctx.tgMotionEvent(t,{type:"tool",name:"get_profile",ok:false});
assert.equal(label.textContent,"Checking preferences · blocked");assert.equal(wait.dataset.state,"blocked");
ctx.tgMotionEvent(t,{type:"tool",name:"get_profile",ok:true});
assert.equal(wait.dataset.state,"done");
(async()=>{
 const card=ctx.dishCard({name:"Cafe"},dish,1);
 const btn=card.children.at(-1).children.at(-1);
 await btn.onclick();
 assert.equal(qty,1);assert.equal(btn.textContent,"✓ Added");assert.equal(items.previous.role,"status");assert.match(items.previous.textContent,/Added 1 × Dosa/);assert.equal(drawers,1);
 failed=true;btn.textContent="+ Add";await btn.onclick();
 assert.equal(qty,1);assert.equal(btn.textContent,"+ Add");assert.equal(items.previous.removed,true);assert.match(cartmsg.textContent,/Budget limit/);assert.equal(drawers,2);assert.equal(rendered,1);assert.equal(previewRetired,1);
 console.log("PASS: accurate tool running/done/blocked labels, cart success only after verified cart update, no success on rejected cart update");
})().catch(e=>{console.error(e);process.exitCode=1});
