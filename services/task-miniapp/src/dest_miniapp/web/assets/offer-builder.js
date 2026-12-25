(() => {
  "use strict";
  const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[c]);
  const $ = s => document.querySelector(s);
  const button = (key, text, primary=false) => `<button type="button" data-op="${key}" class="${primary?"primary":"secondary"}-button">${text}</button>`;
  const opt = (v, text, selected) => `<option value="${esc(v)}" ${v===selected?"selected":""}>${esc(text)}</option>`;
  const clone = obj => JSON.parse(JSON.stringify(obj));
  const empty = () => ({links:[], next:1, ignored:[], comment:"", scope:"auto", rows:[], notes:[], changed:false});
  function discover(data, text) {
    const urls = [...new Set((text.match(/https?:\/\/[^\s<>]+/gi)||[]).map(u=>u.replace(/[),.;\]]+$/,"")))];
    data.links = data.links.filter(l => !l.original || urls.includes(l.original) || l.url!==l.original);
    data.ignored = data.ignored.filter(url=>urls.includes(url));
    for (const url of urls) {
      if (!data.ignored.includes(url) && !data.links.some(l=>l.original===url || l.url===url))
        data.links.push({id:data.next++, url, original:url});
    }
  }
  const labels = {
    product:"Продукт", geo:"GEO", source:"Источник", approach:"Подход",
    rate:"Ставка", currency:"Валюта", cap:"CAP", mode:"Период CAP", group:"Группа CAP",
    link:"Ленд", label:"Метка", url:"URL", naming:"Нейминг", important:"Важный комментарий"
  };
  function fieldChange(change) {
    const label = change.field==="parameter"
      ? "Ленд №"+change.link+" · "+change.parameter
      : labels[change.field] || change.field;
    const value = x => x==="" || x==null ? "—" : esc(x);
    return `<div class="ob-field-change"><span>${esc(label)}:</span>
      <del>${value(change.before)}</del> → <ins>${value(change.after)}</ins></div>`;
  }
  function rowChange(row) {
    const action = {added:" · Добавлен", removed:" · Удалён", changed:""}[row.kind];
    const fields = row.kind==="changed" ? row.fields.map(fieldChange).join("")
      : `<div class="ob-history-url">${esc(row.url)}</div>`;
    return `<section class="ob-change ob-${esc(row.kind)}">
      <small>Дест №${esc(row.id)}${action}</small>
      <strong>${esc(row.naming)}</strong>${fields}</section>`;
  }
  const plural = new Intl.PluralRules("ru");
  function destCount(n) {
    return n+" "+({one:"дест",few:"деста",many:"дестов"}[plural.select(n)] || "деста");
  }
  function versionSummary(item) {
    const total = item.rows.length, delta = item.delta;
    if (!delta) return (item.number===1 ? "Исходная" : "Полная")+" версия · "+destCount(total);
    const counts = {changed:0,added:0,removed:0};
    for (const row of delta.rows) counts[row.kind]++;
    const parts = [];
    if (counts.changed) {
      const n = counts.changed;
      parts.push((plural.select(n)==="one" ? "Изменён " : "Изменено ")+destCount(n)+" из "+total);
    }
    if (counts.added) parts.push("Добавлено: "+counts.added);
    if (counts.removed) parts.push("Удалено: "+counts.removed);
    if (delta.shared.some(x=>x.field==="important")) parts.push("Важный комментарий");
    if (delta.shared.some(x=>x.field==="parameter")) parts.push("Параметры лендингов");
    return parts.join(" · ") || "Полная версия";
  }
  function fullVersion(item) {
    return item.rows.map(r=>`<p><small>Дест №${esc(r.id)} · Ленд №${esc(r.link)} ${esc(r.group)}</small><br>${esc(r.naming)}<br>${esc(r.url)}</p>`).join("")+
      (item.important ? `<div>Важно · ${esc(item.important)}</div>` : "")+
      (item.instructions||[]).map(p=>`<div>№${esc(p.source_url_index)} · ${esc(p.parameter)}=${esc(p.value)}</div>`).join("");
  }
  function renderHistory(history) {
    const latest = history.find(item=>!item.closed);
    return history.map(item=>{
      const when=new Date(item.time).toLocaleString("ru-RU",{timeZone:"Europe/Moscow"});
      const title=`${esc(item.author)} · ${when} МСК`;
      if (item.closed) return `<p class="ob-closed">Завершена версия ${esc(item.number)}<br>${title}</p>`;
      const delta = item.delta;
      const compact = delta && (delta.rows.length || delta.shared.length);
      const content = compact
        ? delta.rows.map(rowChange).join("")+delta.shared.map(fieldChange).join("")+
          `<details class="ob-full"><summary>Показать полную версию</summary>${fullVersion(item)}</details>`
        : fullVersion(item);
      return `<details class="ob-version"${compact && item===latest ? " open" : ""}>
        <summary>Версия ${esc(item.number)}<span>${esc(versionSummary(item))}</span><small>${title}</small></summary>
        ${content}</details>`;
    }).join("");
  }
  function editor(container, data, prefs, onChange) {
    const field = (r,key,name,max=128,extra="") =>
      `<label>${name}<input data-key="${key}" maxlength="${max}" value="${esc(r[key])}" ${extra}></label>`;
    const draw = () => {
      container.innerHTML = `<div class="ob-title">Предпросмотр · ${data.rows.length}</div>` +
        data.rows.map((r,i)=>`<details class="ob-row" data-row="${i}">
          <summary><small>Дест №${r.id} · Ленд №${r.link}${r.group?" · Общий CAP · "+esc(r.group):""}</small>
          <strong>${esc(r.naming)}</strong><span>${esc(r.url)}</span></summary>
          <div class="ob-fields">
            <label>Ленд<select data-key="link">${data.links.map(l=>opt(l.id,"№"+l.id,r.link)).join("")}</select></label>
            ${field(r,"label","Метка")}
            ${field(r,"product","Продукт",256)}${field(r,"geo","GEO",128,prefs.multigeo?"disabled":"")}
            ${field(r,"source","Источник",64)}${field(r,"approach","Подход")}
            ${prefs.no_rate?"":field(r,"rate","Ставка",32,'inputmode="decimal"')+field(r,"currency","Валюта",16)}
            ${field(r,"cap","CAP",7,'inputmode="numeric"'+(r.mode==="unlim"?" disabled":""))}
            <label>Период<select data-key="mode">${["lifetime","daily","monthly","unlim"].map(m=>opt(m,m,r.mode)).join("")}</select></label>
          </div>
          ${field(r,"group","Группа общего CAP",64,'placeholder="Пусто — отдельный лимит"')}
          <label>Нейминг вручную<textarea data-key="manual_name" rows="3" maxlength="256">${esc(r.manual_name||r.naming)}</textarea></label>
          <label>URL этого деста<textarea data-key="custom_url" rows="3" maxlength="16384">${esc(r.custom_url||r.url)}</textarea></label>
          <div class="ob-actions">${button("copy","Дублировать")}${data.rows.length>1?button("remove","Удалить"):""}</div>
        </details>`).join("") + (data.notes?.length ? `<div class="ob-notes"><strong>Важно</strong>${data.notes.map(p=>`<div>Ленд №${p.source_url_index} · ${esc(p.parameter)}=${esc(p.value)}</div>`).join("")}</div>` : "");
    };
    draw();
    container.oninput = event => {
      const key=event.target.dataset.key;
      if (!key) return;
      const box=event.target.closest("[data-row]");
      const r=data.rows[+box.dataset.row];
      r[key]=key==="link" ? Number(event.target.value) : event.target.value;
      if (key==="mode") box.querySelector('[data-key="cap"]').disabled=r.mode==="unlim";
      if (key==="link") {
        r.custom_url=""; r.url="";
        box.querySelector('[data-key="custom_url"]').value=data.links.find(l=>l.id===r.link).url;
      }
      if (!["manual_name","custom_url","group","link"].includes(key)) {
        r.manual_name="";
        const name=box.querySelector('[data-key="manual_name"]');
        name.value=""; name.placeholder="Соберётся при проверке";
      }
      box.querySelector("summary strong").textContent="Проверьте изменения";
      data.changed=true;
      onChange();
    };
    container.onclick=event=>{
      const op=event.target.dataset.op;
      if (!op) return;
      const idx=Number(event.target.closest("[data-row]").dataset.row);
      if (op==="remove" && data.rows.length>1) data.rows.splice(idx,1);
      else if (op==="copy" && data.rows.length<50) {
        const id=Math.max(data.lastRow||0,...data.rows.map(r=>r.id))+1;
        data.lastRow=id;
        data.rows.push({...data.rows[idx],id});
      } else return;
      data.changed=true;
      draw();
      if (op==="copy") container.querySelector("details:last-of-type").open=true;
      onChange();
    };
  }
  function create({state, api, watch, naming, readCap, openTicket, toast, hideError}) {
    const sessions={};
    const enabled=()=>state.me?.profile.key==="mephisto" && state.me?.capabilities?.offer_builder;
    const active=c=>enabled() && sessions[c]?.active;
    function setup(c) {
      if (sessions[c]) return sessions[c];
      const draft=c==="draft", p=draft?"draft-":"";
      const source=$(draft?"#draft-body":"#ticket-body");
      const form=source.closest("form");
      const send=draft?$("#draft-submit"):form.querySelector('[type="submit"]');
      const panel=document.createElement("section");
      panel.className="ob-panel";
      panel.innerHTML=`<div class="ob-title">Лендинги</div><div class="ob-links"></div>
        ${button("add","+ Добавить ленд")}
        <small>Если CAP различается по лендам, оставьте поле CAP выше пустым и укажите лимиты в тексте.</small>
        <label>CAP для нескольких дестов<select class="ob-scope">
          <option value="auto">Как в оффере</option><option value="each">Отдельный на каждый</option>
          <option value="shared">Общий на все</option></select></label>
        <label>Комментарий <small>(необязательно)</small>
          <textarea class="ob-comment" rows="3" maxlength="2000" placeholder="Например, ленд №1 для HU и CZ, ленд №2 для SK"></textarea></label>
        <small>Для разбора оффера. Инструкции технарю пишите в «Важный комментарий».</small>
        ${button("parse","Разобрать оффер",true)}
        <div class="ob-preview"></div>
        ${button("check","Проверить изменения",true)}
        <div role="alert" class="ob-error"></div>`;
      $("#"+c+"-submit-error").before(panel);
      const find=s=>panel.querySelector(s);
      const links=find(".ob-links"), output=find(".ob-preview"), parse=find('[data-op="parse"]');
      const check=find('[data-op="check"]'), error=find(".ob-error");
      const originalText=send.textContent;
      const session=sessions[c]={data:empty(),active:false};
      let generation=0, pending=false, confirmedInput="";
      const input=()=>{
        const a=$("#"+p+"advertiser-select").value;
        const cap=readCap(draft?"#draft-cap":"#cap-input",p+"cap-mode");
        return {body:((draft && $("#draft-comment").value.trim()?$("#draft-comment").value.trim()+"\n\n":"")+source.value.trim()),
          comment:session.data.comment,scope:session.data.scope,links:session.data.links,
          advertiser:a==="__new__"?{kind:"new",name:$("#"+p+"new-advertiser").value.trim()}:{kind:"catalog",key:a},
          preferences:naming(c),cap:cap.cap,cap_mode:cap.cap_mode};
      };
      const stamp=()=>JSON.stringify(input());
      function update() {
        const d=session.data;
        const valid=d.rows.length && !d.changed && !pending && confirmedInput===stamp();
        send.classList.toggle("hidden",session.active && !valid);
        send.textContent=session.active?"Передать в работу · "+d.rows.length:originalText;
        check.classList.toggle("hidden",!d.changed || !d.rows.length);
        parse.className=d.rows.length?"secondary-button":"primary-button";
        parse.textContent=pending?"Проверяем…":d.rows.length?"Разобрать заново":"Разобрать оффер";
        check.disabled=parse.disabled=pending;
        panel.classList.toggle("hidden",!session.active);
      }
      function redrawLinks() {
        links.innerHTML=session.data.links.map(l=>`<div class="ob-link"><label for="ob-${c}-${l.id}">№${l.id}</label>
          <input id="ob-${c}-${l.id}" data-link="${l.id}" value="${esc(l.url)}" placeholder="https://" maxlength="16384" inputmode="url">
          <button type="button" data-remove="${l.id}" aria-label="Удалить ленд №${l.id}">×</button></div>`).join("");
      }
      function drawRows() {
        output.replaceChildren();
        if (session.data.rows.length) editor(output,session.data,naming(c),()=>{update(); watch(c);});
        update();
      }
      function invalidate() {
        ++generation;
        pending=false; output.inert=false;
        confirmedInput="";
        Object.assign(session.data,{rows:[],notes:[],changed:false});
        error.textContent="";
        hideError(c,"");
        drawRows();
        watch(c);
      }
      form.addEventListener("input",event=>{
        if (!session.active || output.contains(event.target)) return;
        const t=event.target;
        if (t===source || t.id==="draft-comment") {
          discover(session.data,input().body);
          redrawLinks();
        } else if (t.dataset.link) session.data.links.find(l=>l.id===+t.dataset.link).url=t.value.trim();
        else if (t===find(".ob-comment")) session.data.comment=t.value;
        else if (t===find(".ob-scope")) session.data.scope=t.value;
        else if (!/advertiser-select|new-advertiser|mephisto-|cap-input|draft-cap/.test(t.id+" "+t.name) && t.name!=="cap-mode") return;
        invalidate();
      },true);
      async function request(recheck) {
        if (pending) return;
        const d=session.data, body=input(), saved=stamp();
        hideError(c,""); error.textContent="";
        if (!(body.advertiser.name||body.advertiser.key)) {error.textContent="Выберите рекламодателя.";return;}
        if (!source.value.trim()) {error.textContent="Вставьте текст оффера.";return;}
        if (!body.links.length || body.links.some(l=>!l.url)) {error.textContent="Добавьте ссылку или уберите пустую строку.";return;}
        if (body.links.length>20) {error.textContent="Можно указать до 20 лендингов.";return;}
        if (!body.preferences.source || !body.preferences.approach) {error.textContent="Укажите источник и подход.";return;}
        if (body.cap===null && $(draft?"#draft-cap":"#cap-input").value.trim()) {error.textContent="Проверьте CAP.";return;}
        const token=++generation;
        pending=true; output.inert=true; update();
        try {
          const reply=await api("/api/offers/"+(recheck?"check":"preview"),{method:"POST",timeoutMs:105000,
            body:recheck?{plan:session.plan(),advertiser:body.advertiser,preferences:body.preferences}:body});
          if (generation!==token || saved!==stamp()) return;
          d.rows=reply.plan.rows; d.notes=reply.instructions; d.changed=false;
          d.lastRow=Math.max(d.lastRow||0,...d.rows.map(r=>r.id));
          confirmedInput=saved;
          drawRows(); watch(c);
          output.scrollIntoView({block:"start",behavior:"smooth"});
        } catch(err) { if (generation===token) error.textContent=err.message; }
        finally { if (generation===token) {pending=false;output.inert=false;update();} }
      }
      panel.addEventListener("click",event=>{
        const t=event.target, d=session.data;
        if (t.dataset.remove) {
          const link=d.links.find(l=>l.id===+t.dataset.remove);
          if(link.original)d.ignored.push(link.original);
          d.links=d.links.filter(l=>l!==link);
          redrawLinks(); invalidate();
        } else if(t.dataset.op==="add") {
          if(d.links.length>=20){error.textContent="Можно указать до 20 лендингов.";return;}
          d.links.push({id:d.next++,url:"",original:""});
          redrawLinks(); invalidate(); links.querySelector(".ob-link:last-child input").focus();
        } else if(t===parse || t===check) request(t===check);
      });
      session.restore=raw=>{
        ++generation; pending=false; output.inert=false;
        let d=empty();
        if (raw) {
          try {
            const stored=JSON.parse(raw);
            const validId=n=>Number.isInteger(n) && n>0 && n<=10000;
            if (!validId(stored.next) || !Array.isArray(stored.links) || !Array.isArray(stored.rows)
                || !stored.links.every(l=>validId(l.id)) || !stored.rows.every(r=>validId(r.id)&&validId(r.link))
                || !Array.isArray(stored.notes) || !stored.notes.every(n=>validId(n.source_url_index))
                || !Array.isArray(stored.ignored)) throw new Error();
            d={...d,...stored};
          } catch {error.textContent="Не удалось восстановить разбор. Проверьте исходный текст.";discover(d,input().body);}
        }
        session.data=d;
        if (!raw) error.textContent="";
        find(".ob-comment").value=d.comment;
        find(".ob-scope").value=d.scope;
        confirmedInput=d.rows.length?stamp():"";
        redrawLinks(); drawRows();
      };
      session.show=on=>{
        session.active=on;
        if(on){discover(session.data,input().body);redrawLinks();}
        update();
      };
      session.invalidate=invalidate;
      session.plan=()=>({links:session.data.links,rows:session.data.rows,comment:session.data.comment});
      session.ready=()=>{
        if (pending) return false;
        if (session.data.rows.length && !session.data.changed && confirmedInput===stamp()) return true;
        if(confirmedInput && confirmedInput!==stamp()) invalidate();
        (session.data.changed?check:parse).focus();
        error.textContent=session.data.changed?"Сначала проверьте изменения.":"Сначала разберите оффер.";
        return false;
      };
      return session;
    }
    let modal=null;
    function back() {
      if (!modal) return false;
      if (!modal.inert) {modal.close();modal.remove();modal=null;}
      return true;
    }
    async function versions(ticket) {
      if (modal) return;
      const dlg=document.createElement("dialog");
      modal=dlg; dlg.className="ob-dialog";
      dlg.innerHTML=`<div class="ob-panel">${button("back","← Назад")}<h2>Тикет #${ticket.ticket_number}</h2>
        <section class="ob-content">Загружаем историю…</section><div role="alert" class="ob-error"></div></div>`;
      document.body.append(dlg);
      dlg.querySelector('[data-op="back"]').onclick=back;
      dlg.oncancel=e=>{e.preventDefault();back();};
      dlg.showModal();
      const root=dlg.querySelector(".ob-content"), error=dlg.querySelector(".ob-error");
      const path="/api/tickets/"+ticket.ticket_id;
      try {
        const res=await api(path+"/versions",{timeoutMs:12000});
        if (modal!==dlg) return;
        const rev=res.current;
        root.innerHTML=(rev?button("edit","Изменить десты",true):"")+renderHistory(res.history);
        if (!rev) return;
        root.querySelector('[data-op="edit"]').onclick=()=>{
          const data={...clone(rev.plan),notes:rev.instructions,changed:false,lastRow:rev.last_row};
          root.innerHTML=`<p>Появится запись в переписке. Закрытый тикет вернётся в работу.</p>
            <div class="ob-edit"></div>
            <label>Важный комментарий<textarea maxlength="2000" rows="3">${esc(rev.important_comment)}</textarea></label>
            ${button("save","Сохранить изменения",true)}`;
          const save=root.querySelector('[data-op="save"]');
          const draw=()=>editor(root.querySelector(".ob-edit"),data,rev.preferences,()=>{
            save.textContent="Проверить изменения";
          });
          draw();
          save.onclick=async()=>{
            error.textContent="";
            const plan={links:data.links,rows:data.rows,comment:data.comment};
            dlg.inert=true; save.disabled=true;
            try {
              if (data.changed) {
                const advertiser=rev.catalog_key?{kind:"catalog",key:rev.catalog_key}:{kind:"new",name:rev.advertiser};
                const reply=await api("/api/offers/check",{method:"POST",body:{plan,advertiser,preferences:rev.preferences},timeoutMs:20000});
                data.rows=reply.plan.rows;data.notes=reply.instructions;data.changed=false;
                draw();save.textContent="Сохранить изменения";dlg.scrollTop=0;return;
              }
              await api(path+"/revisions",{method:"POST",timeoutMs:25000,body:{
                expected_version:res.version,plan,important_comment:root.querySelector(":scope > label textarea").value
              }});
              dlg.inert=false;back();toast("Изменения сохранены");
              if (state.currentTicket?.ticket_id===ticket.ticket_id) await openTicket(ticket.ticket_id,{preserveComposer:true});
            } catch(err) {error.textContent=err.message;error.scrollIntoView({block:"nearest"});}
            finally {dlg.inert=false; save.disabled=false;}
          };
        };
      } catch(err) {root.textContent="";error.textContent=err.message;}
    }
    return {
      show(c,on){if(enabled()) setup(c).show(on);},
      reset(c){if(sessions[c]){sessions[c].show(false);sessions[c].restore("");}},
      restore(c,form){
        if (!enabled()) return;
        setup(c).restore(form.offer_workspace);
        setup(c).show(true);
      },
      snapshot(c){
        if (!active(c)) return "";
        const d=sessions[c].data;
        return d.links.length||d.comment||d.rows.length||d.ignored.length||d.scope!=="auto"?JSON.stringify(d):"";
      },
      ready:c=>!active(c)||sessions[c].ready(),
      plan:c=>active(c)?sessions[c].plan():undefined,
      cap(c){
        const r=active(c)&&sessions[c].data.rows[0];
        return r?{cap:r.mode==="unlim"?"uncap":Number(r.cap),cap_mode:r.mode,complete:true}:null;
      },
      invalidate(c){sessions[c]?.invalidate();},
      ticket(ticket){
        if(!ticket.offer_number || !enabled()) return;
        const box=document.createElement("div");
        box.className="ob-panel";
        box.innerHTML=button("versions","Версия "+ticket.offer_number+" · "+(ticket.is_author?"Изменить и посмотреть историю":"История"))+
          Object.entries(ticket.cap_groups||{}).map(([name,ids])=>`<small>Общий CAP · ${esc(name)} · строки ${ids.join(", ")}</small>`).join("");
        box.querySelector("button").onclick=()=>versions(ticket);
        $("#ticket-detail .detail-action-row").after(box);
      },
      back
    };
  }
  if (typeof module!=="undefined" && module.exports) module.exports={discover,empty,renderHistory};
  else window.OfferBuilder={create};
})();
