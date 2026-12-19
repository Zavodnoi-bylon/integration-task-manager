
  window.__check = {state, openDraft, closeDraft, deleteCurrentDraft, navigate, toggleCreateType,
    captureDestinationForm, getSave:()=>formSaves.create, getPending:()=>({createExit:!!createExitPending,draftExit:!!draftExitPending,mutation:draftMutationPending}),
    calls:[], errors:[]};
  window.addEventListener('error', e=>window.__check.errors.push(e.message));
  window.addEventListener('unhandledrejection', e=>window.__check.errors.push(String(e.reason)));
  document.addEventListener('DOMContentLoaded', async()=>{
    state.me={profile:{key:'mephisto',name:'Synthetic Mephisto'},session_context:'synthetic-session',
      capabilities:{create_destination:true,offer_drafts:true,team_queue:true,tools:true},links:{}};
    bindEvents();
    const form=captureDestinationForm('create');
    const drafts=new Map([1,2].map(id=>[id,{draft_id:id,version:1,status:'draft',form_id:'synthetic-'+id,
      ticket_type:'destination',edited_body:'Synthetic offer',source_preview:'Synthetic '+id,updated_at:'2026-12-18T12:00:00Z',
      details:{},form_state:{...structuredClone(form),body:'Synthetic offer',advertiser:id===1?'one':'',advertiser_name:'Synthetic advertiser '+id}}]));
    api=async(path,opts={})=>{
      window.__check.calls.push({path,method:opts.method||'GET'});
      await new Promise(r=>setTimeout(r,15));
      if(path.startsWith('/api/advertisers?')) return {items:[{key:'one',name:'Advertiser One'},{key:'two',name:'Advertiser Two'}],has_next:false};
      if(path==='/api/me')return state.me;
      if(path.startsWith('/api/session'))return {session_context:'synthetic-session',csrf_token:'synthetic'};
      if(path==='/api/drafts')return [...drafts.values()].map(x=>structuredClone(x));
      const m=path.match(/^\/api\/drafts\/(\d+)$/);
      if(m){const id=Number(m[1]);if(opts.method==='DELETE'){drafts.delete(id);return null;}
        if(!drafts.has(id))throw Object.assign(new Error('not found'),{status:404});
        return structuredClone(drafts.get(id));}
      if(path==='/api/drafts/form'||path.endsWith('/form')){
        let d=opts.body.form_id?[...drafts.values()].find(x=>x.form_id===opts.body.form_id):drafts.get(Number(path.split('/')[3]));
        if(!d){d={draft_id:100,version:0,status:'draft',form_id:opts.body.form_id,source_preview:'Synthetic new',updated_at:'2026-12-18T12:00:00Z'};drafts.set(100,d);}
        d.version+=1;d.form_state=structuredClone(opts.body.form_state);return structuredClone(d);}
      throw new Error('Unexpected synthetic route '+path);
    };
    renderIdentity();showWorkspace();navigate('create');
    document.querySelector("input[name='ticket-type'][value='destination']").checked=true;
    toggleCreateType();
    window.__ready=true;
  });
