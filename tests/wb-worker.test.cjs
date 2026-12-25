const {test}=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const wb='https://www.wildberries.ru/catalog/0/search.aspx?search=G502';
const card='https://www.wildberries.ru/catalog/123/detail.aspx';
const oz='https://www.ozon.ru/search/?text=G502';
for(const folder of ['browser-extension','browser-extension-render']){
 const read=name=>fs.readFileSync(path.join(__dirname,'..',folder,name),'utf8');
 for(const [name,url,first,after,expected,focus] of [
  ['normal',wb,200,null,null,0],
  ['immediate recovery',wb,498,200,null,0],
  ['manual verification',wb,498,200,null,1],
  ['product recovery',card,498,200,null,1],
  ['permanent refusal',wb,498,null,/HTTP 498/,1],
  ['product refusal',card,498,null,/HTTP 498/,1],
  ['different URL',wb,498,200,/HTTP 498/,1],
  ['hard error',wb,403,null,/HTTP 403/,0],
  ['rate limit',wb,429,null,/HTTP 429/,0],
  ['cancel',wb,498,null,/отменён/,0],
  ['Ozon positive',oz,200,null,null,0],
  ['Ozon refusal',oz,498,200,/HTTP 498/,0],
 ]){
 test(folder+' '+name,async()=>{
  let t=0,active=0,reads=0,closed=0,navigations=0,task={};
  const event=()=>({addListener(f){this.cb=f},removeListener(f){assert.equal(f,this.cb);this.cb=null}});
  const headers=event(),redirect=event();
  function reply(statusCode,u=url){headers.cb({url:u,tabId:1,type:'main_frame',statusCode})}
  const chrome={runtime:{onMessage:event()},webRequest:{onHeadersReceived:headers,onBeforeRedirect:redirect},
   tabs:{async create(){return {id:1}},async update(id,opt){
     if(opt.active)active++;
     if(opt.url){navigations++;reply(first);if(name==='immediate recovery')reply(200)}
   },async get(){return {status:'complete',url}},async remove(){closed++}},
   scripting:{async executeScript(){reads++;return [{result:{url,html:'demo',hasPrice:true}}]}}};
  const ctx=vm.createContext({chrome,URL,URLSearchParams,TextEncoder,Date:{now:()=>t},
    importScripts(f){vm.runInContext(read(f),ctx)},setTimeout(f,ms){t+=ms;
     if(name==='cancel')task.cancelled=true;
     if(t===3500&&after)reply(after,name==='different URL'?card:url);
     f();
    }});
  vm.runInContext(read('worker.js'),ctx);
  const run=ctx.scrapeCollection(url,url===card?'product':'search',task);
  if(expected)await assert.rejects(run,expected);else assert.equal((await run).html,'demo');
  assert.equal(active,focus);assert.equal(navigations,1);assert.equal(reads,expected?0:1);
  assert.equal(closed,1);assert.equal(headers.cb,null);assert.equal(redirect.cb,null);
  assert.ok(t<(url===card?25000:50000));
 });
 }
}
