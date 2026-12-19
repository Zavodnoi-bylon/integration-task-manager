// Explicit browser regression: node --test tests/browser/draft_delete.browser.cjs
// CHROME_BIN may point to a local Chrome/Chromium executable. No live APIs used.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const http=require('node:http'),{spawn}=require('node:child_process');
const {once}=require('node:events');
const web=process.env.MINIAPP_WEB_ROOT||path.resolve(__dirname,'../../src/dest_miniapp/web');
const read=name=>fs.readFileSync(path.join(web,name),'utf8');
const setup=fs.readFileSync(path.join(__dirname,'draft_delete_setup.js'),'utf8');
const pause=ms=>new Promise(resolve=>setTimeout(resolve,ms));

class CDP {
  constructor(url) {
    this.ws=new WebSocket(url);this.next=0;this.pending=new Map();this.dialogs=0;
    this.ready=once(this.ws,'open');
    this.ws.addEventListener('message',event=>{
      const data=JSON.parse(event.data);
      if(data.id){const task=this.pending.get(data.id);this.pending.delete(data.id);data.error?task.reject(Error(JSON.stringify(data.error))):task.resolve(data.result);}
      else if(data.method==='Page.javascriptDialogOpening'){this.dialogs++;this.send('Page.handleJavaScriptDialog',{accept:true});}
    });
  }
  async send(method,params={}) {
    await this.ready;
    return new Promise((resolve,reject)=>{const id=++this.next;this.pending.set(id,{resolve,reject});this.ws.send(JSON.stringify({id,method,params}));});
  }
  async evaluate(expression) {
    const result=await this.send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true});
    assert.equal(result.exceptionDetails,undefined,JSON.stringify(result.exceptionDetails));
    return result.result?.value;
  }
}

test('deleting two drafts leaves advertiser controls usable during and after toast', {timeout:30000}, async()=>{
  const chrome=[process.env.CHROME_BIN,'C:/Program Files/Google/Chrome/Application/chrome.exe','/usr/bin/chromium','/usr/bin/google-chrome'].find(p=>p&&fs.existsSync(p));
  assert.ok(chrome,'Install Chrome/Chromium or set CHROME_BIN for the explicit browser test');
  const profile=fs.mkdtempSync(path.join(os.tmpdir(),'miniapp-draft-delete-'));
  const source=read('assets/app.js');
  assert.equal(source.split('document.addEventListener("DOMContentLoaded", boot);').length,2);
  const resources=new Map([
    ['/index.html',['text/html',read('index.html').replace('<script src="https://telegram.org/js/telegram-web-app.js"></script>','')]],
    ['/assets/app.js',['text/javascript',source.replace('document.addEventListener("DOMContentLoaded", boot);',setup)]],
    ...['styles.css','form-drafts.js','creation-diagnostics.js'].map(name=>['/assets/'+name,[name.endsWith('.css')?'text/css':'text/javascript',read('assets/'+name)]])
  ]);
  const server=http.createServer((req,res)=>{
    const item=resources.get(req.url);
    if(!item){res.writeHead(404).end();return;}
    res.writeHead(200,{'Content-Type':item[0]+'; charset=utf-8'}).end(item[1]);
  });
  server.listen(0,'127.0.0.1');await once(server,'listening');
  const browser=spawn(chrome,['--headless','--disable-gpu','--disable-extensions','--disable-background-networking','--no-first-run','--no-default-browser-check','--remote-debugging-port=0','--user-data-dir='+profile,'about:blank'],{stdio:'ignore',windowsHide:true});
  const portfile=path.join(profile,'DevToolsActivePort');
  let c;
  try {
    for(let i=0;i<60&&!fs.existsSync(portfile);i++)await pause(100);
    assert.ok(fs.existsSync(portfile),'Isolated Chrome did not start');
    const port=fs.readFileSync(portfile,'utf8').split('\n')[0].trim();
    const target=await(await fetch(`http://127.0.0.1:${port}/json/new?about:blank`,{method:'PUT'})).json();
    c=new CDP(target.webSocketDebuggerUrl);
    await c.send('Page.enable');await c.send('Network.enable');
    await c.send('Network.setBlockedURLs',{urls:['https://*']});
    await c.send('Emulation.setDeviceMetricsOverride',{width:390,height:540,deviceScaleFactor:1,mobile:true});
    await c.send('Page.navigate',{url:`http://127.0.0.1:${server.address().port}/index.html`});
    for(let i=0;i<60&&!await c.evaluate('window.__ready===true');i++)await pause(50);
    assert.equal(await c.evaluate('window.__ready'),true);
    const click=async(selector,scroll=true)=>{
      const p=await c.evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});${scroll?"e.scrollIntoView({block:'center'});":''}const r=e.getBoundingClientRect();return{x:r.x+r.width/2,y:r.y+r.height/2}})()`);
      for(const type of ['mousePressed','mouseReleased'])await c.send('Input.dispatchMouseEvent',{type,...p,button:'left',clickCount:1});
    };
    for(const id of [1,2]){
      await click(`[data-draft-id="${id}"]`);
      for(let i=0;i<50&&!await c.evaluate("document.querySelector('#draft-dialog').open");i++)await pause(20);
      assert.equal(await c.evaluate("document.querySelector('#draft-dialog').open"),true);
      await click('#draft-delete');
      assert.equal(c.dialogs,0,'Native JavaScript confirmation must not be used');
      assert.equal(await c.evaluate("document.querySelector('#draft-delete-confirmation').classList.contains('hidden')"),false);
      assert.equal(await c.evaluate("document.activeElement.id"),'draft-delete-cancel');
      if(id===1){
        // Cancelling by button and Escape must preserve the open draft.
        await click('#draft-delete-cancel');
        assert.equal(await c.evaluate("document.querySelector('#draft-dialog').open"),true);
        await click('#draft-delete');
        for(const type of ['keyDown','keyUp'])await c.send('Input.dispatchKeyEvent',{type,key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
        assert.equal(await c.evaluate("document.querySelector('#draft-delete-confirmation').classList.contains('hidden')"),true);
        assert.equal(await c.evaluate("document.querySelector('#draft-dialog').open"),true);
        await click('#draft-delete');
        await click('#draft-close');
        assert.equal(await c.evaluate("document.querySelector('#draft-delete-confirmation').classList.contains('hidden')"),true);
        assert.equal(await c.evaluate("document.querySelector('#draft-dialog').open"),true);
        await click('#draft-delete');
        assert.equal(await c.evaluate("window.__check.calls.filter(x=>x.method==='DELETE').length"),0);
      }
      await click('#draft-delete-confirm');
      for(let i=0;i<50&&await c.evaluate("document.querySelector('#draft-dialog').open");i++)await pause(20);
      assert.equal(await c.evaluate("document.querySelector('#draft-dialog').open"),false);
    }
    for(let i=0;i<50&&await c.evaluate("document.querySelectorAll('[data-draft-id]').length!==0");i++)await pause(20);
    assert.equal(await c.evaluate("document.querySelectorAll('[data-draft-id]').length"),0);
    // Position the field under the fixed toast by normal page scrolling. Draft
    // list/recovery heights may vary; the defect concerns hit testing at overlap.
    await c.evaluate("window.__targets=[];document.addEventListener('pointerdown',e=>window.__targets.push(e.target.id),true);const s=document.querySelector('#advertiser-select').getBoundingClientRect(),t=document.querySelector('#toast').getBoundingClientRect();window.scrollBy(0,(s.y+s.height/2)-(t.y+t.height/2))");
    await pause(60);
    const overlap=await c.evaluate(`(()=>{const s=document.querySelector('#advertiser-select').getBoundingClientRect(),t=document.querySelector('#toast').getBoundingClientRect();return {x:s.x+s.width/2,y:s.y+s.height/2,top:t.top,bottom:t.bottom,visible:!document.querySelector('#toast').classList.contains('hidden')}})()`);
    assert.equal(overlap.visible,true);
    assert.ok(overlap.y>=overlap.top&&overlap.y<=overlap.bottom,'Regression must exercise a real toast/select overlap: '+JSON.stringify(overlap));
    await click('#advertiser-select',false);
    assert.equal(await c.evaluate('window.__targets.at(-1)'),'advertiser-select','Noninteractive notification must not intercept the advertiser tap');
    assert.equal(await c.evaluate("document.querySelector('#advertiser-select').matches(':open')"),true,'Trusted click must actually open the native dropdown');
    // Close the native select popup, then exercise actual text input and debounce.
    await c.send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape'});
    await c.send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape'});
    await click('#advertiser-search');await c.send('Input.insertText',{text:'Two'});await pause(400);
    assert.equal(await c.evaluate("document.querySelector('#advertiser-search').value"),'Two');
    assert.deepEqual(await c.evaluate("[...document.querySelector('#advertiser-select').options].filter(o=>!o.disabled).map(o=>o.value)"),['__new__','two']);
    await click('#advertiser-select');
    for(const key of ['End','Enter'])for(const type of ['keyDown','keyUp'])await c.send('Input.dispatchKeyEvent',{type,key,code:key});
    assert.equal(await c.evaluate("document.querySelector('#advertiser-select').value"),'two');
    // Beyond the 3.2s notice lifetime, catch persistent inert/modal/lock failures.
    await pause(3500);
    assert.deepEqual(await c.evaluate("({inert:document.querySelector('#create-form').inert,disabled:document.querySelector('#advertiser-select').disabled,modal:!!document.querySelector('dialog[open]'),...window.__check.getPending()})"),{inert:false,disabled:false,modal:false,createExit:false,draftExit:false,mutation:false});
    assert.deepEqual(await c.evaluate("window.__check.calls.filter(x=>x.method==='DELETE').map(x=>x.path)"),['/api/drafts/1','/api/drafts/2']);
    assert.deepEqual(await c.evaluate('window.__check.errors'),[]);
    // After the toast has expired, require actual native popup opening again;
    // selecting via keyboard alone would not prove that mouse opening works.
    await click('#advertiser-select');
    assert.equal(await c.evaluate("document.querySelector('#advertiser-select').matches(':open')"),true);
    await pause(350);
    assert.equal(await c.evaluate("document.querySelector('#advertiser-select').matches(':open')"),true);
    await c.send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
    await c.send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
    // Also check hit testing at narrower mobile and desktop widths.
    for(const width of [320,800]){
      await c.send('Emulation.setDeviceMetricsOverride',{width,height:540,deviceScaleFactor:1,mobile:true});
      const hit=await c.evaluate(`(()=>{const s=document.querySelector('#advertiser-select'),t=document.querySelector('#toast');t.textContent='Synthetic notification';t.classList.remove('hidden');s.scrollIntoView({block:'center'});let a=s.getBoundingClientRect(),b=t.getBoundingClientRect();scrollBy(0,(a.y+a.height/2)-(b.y+b.height/2));a=s.getBoundingClientRect();b=t.getBoundingClientRect();return {overlap:a.y+a.height/2>=b.y&&a.y+a.height/2<=b.bottom,hit:document.elementFromPoint(a.x+a.width/2,a.y+a.height/2)?.id}})()`);
      assert.equal(hit.overlap,true);assert.equal(hit.hit,'advertiser-select',`width ${width}`);
    }
  } finally {
    if(c){await c.send('Page.close').catch(()=>{});c.ws.close();}
    const exited=once(browser,'exit');browser.kill();await exited;
    server.close();server.closeAllConnections();
    const resolved=path.resolve(profile),temp=path.resolve(os.tmpdir())+path.sep;
    assert.ok(resolved.startsWith(temp)&&path.basename(resolved).startsWith('miniapp-draft-delete-'));
    fs.rmSync(resolved,{recursive:true,force:true,maxRetries:10,retryDelay:100});
  }
});
