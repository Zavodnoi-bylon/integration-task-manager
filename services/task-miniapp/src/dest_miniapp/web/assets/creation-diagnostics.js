(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const labels = {
    advertiser: "Рекламодатель в форме", new_advertiser: "Новый рекламодатель",
    advertiser_name: "Рекламодатель", cap: "CAP", cap_mode: "Категория CAP",
    important_comment: "Важный комментарий", offer: "Продукт", offer_name: "Продукт",
    platform: "Платформа", geo: "GEO", approach: "Подход", source: "Источник",
    rate: "Ставка", currency: "Валюта", naming: "Нейминг в форме",
    naming_manual: "Нейминг изменён вручную", landings: "Ленды", landing_url: "Ленд",
    clickid: "Параметры clickid/subid", clickid_subid: "Параметры clickid/subid",
    additional: "Дополнительно", source_choice: "Режим источника", source_custom: "Свой источник",
    source_override: "Источник выбран вручную", approach_choice: "Режим подхода",
    approach_custom: "Свой подход", approach_override: "Подход выбран вручную",
    no_rate: "Без ставки", multigeo: "Мультигео", rate_omission_confirmed: "Создание без ставки подтверждено", multigeo_confirmed: "Мультигео подтверждено",
  };
  function settingsMarkup(profile, values, escape) {
    const form = values.form || {};
    const selected = {...(values.details || {}), ...form};
    if (form.advertiser_name) selected.advertiser = form.advertiser_name;
    if (profile === "mephisto") {
      for (const key of ["offer", "offer_name", "platform", "geo", "approach", "rate", "currency", "naming", "naming_manual", "landings", "landing_url", "clickid", "clickid_subid", "additional"]) delete selected[key];
      Object.assign(selected, values.mephisto_naming || {});
    } else {
      for (const key of ["no_rate", "multigeo", "rate_omission_confirmed", "multigeo_confirmed", "source_choice", "source_custom", "source_override", "approach_choice", "approach_custom", "approach_override"]) delete selected[key];
    }
    for (const key of ["advertiser_name", "new_advertiser", "cap", "cap_mode", "important_comment"]) {
      if (Object.hasOwn(values, key) && values[key] != null) selected[key] = values[key];
    }
    return '<dl class="diagnostic-fields">' + Object.entries(selected).filter(([key]) => labels[key]).map(([key, value]) => {
      if (typeof value === "boolean") value = value ? "Да" : "Нет";
      if (Array.isArray(value)) value = value.map((item) => `${item.label || "Без метки"}: ${item.url || "Ссылка не заполнена"}`).join("\n");
      return `<dt>${escape(labels[key])}</dt><dd>${escape(String(value == null || value === "" ? "Не заполнено" : value))}</dd>`;
    }).join("") + '</dl>';
  }

  function create({api, escapeHtml, formatDate}) {
    const dialog = $("#draft-inspection-dialog"), content = $("#inspection-content"), filters = $("#inspection-filters");
    let page = 1, detail = false, request = 0;
    const statusName = (v) => v === "submitted" ? "Тикет создан" : "Черновик";
    const botName = (v) => v === "mephisto" ? "Mephisto" : "Kalisto";
    async function load() {
      detail = false; filters.hidden = false;
      const token = ++request;
      content.innerHTML = '<p role="status">Загрузка черновиков…</p>';
      const params = new URLSearchParams({page, page_size: 30});
      if ($("#inspection-profile").value) params.set("profile", $("#inspection-profile").value);
      params.set("status", $("#inspection-status").value);
      if ($("#inspection-search").value.trim()) params.set("search", $("#inspection-search").value.trim());
      try {
        const data = await api(`/api/owner/drafts?${params}`);
        if (token !== request || !dialog.open) return;
        const pages = Math.max(1, Math.ceil(data.total / data.page_size));
        if (page > pages) { page = pages; return load(); }
        content.innerHTML = (data.items.length ? '<div class="draft-list">' + data.items.map(item => `<button type="button" class="draft-card" data-inspect="${item.draft_id}"><strong>${escapeHtml(item.source_preview)}</strong><span>${escapeHtml(item.owner_name)} · ${escapeHtml(botName(item.profile_key))} · ${statusName(item.status)}${item.ticket_number ? ` #${item.ticket_number}` : ""}</span><span>Черновик #${item.draft_id} · ${formatDate(item.updated_at)}</span></button>`).join("") + '</div>' : '<p class="empty">Черновиков по этим условиям нет.</p>') + `<nav class="dialog-actions"><button type="button" id="inspection-prev" ${page === 1 ? "disabled" : ""}>Назад</button><span>${page} / ${pages} · Всего: ${data.total}</span><button type="button" id="inspection-next" ${data.has_next ? "" : "disabled"}>Далее</button></nav>`;
        content.querySelectorAll("[data-inspect]").forEach(button => button.addEventListener("click", () => openDetail(Number(button.dataset.inspect))));
        $("#inspection-prev").addEventListener("click", () => {page--; load();});
        $("#inspection-next").addEventListener("click", () => {page++; load();});
      } catch (error) { if (token === request && dialog.open) showError(error, load); }
    }
    function showError(error, retry) {
      content.innerHTML = `<p role="alert">${escapeHtml(error.message)}</p><button type="button" id="inspection-retry">Повторить</button>`;
      $("#inspection-retry").addEventListener("click", retry);
    }
    async function openDetail(id) {
      detail = true; filters.hidden = true; const token = ++request;
      content.innerHTML = '<p role="status">Загрузка настроек…</p>';
      try {
        const item = await api(`/api/owner/drafts/${id}`);
        if (token !== request || !dialog.open) return;
        const d = item.draft;
        const values = {form: d.form_state || {}, details: d.details, mephisto_naming: d.mephisto_naming};
        for (const key of ["advertiser_name", "cap", "cap_mode", "important_comment"]) if (d[key] != null && d[key] !== "") values[key] = d[key];
        if (d.advertiser_kind != null) values.new_advertiser = d.advertiser_kind === "new";
        const body = d.form_state?.body ?? d.edited_body;
        content.innerHTML = `<h3>Черновик #${id}${item.ticket_number ? ` · Тикет #${item.ticket_number}` : ""}</h3><p>${escapeHtml(item.owner_name)} · ID ${item.owner_telegram_user_id}<br>${botName(item.profile_key)} · ${statusName(item.status)}<br>Обновлён: ${formatDate(item.updated_at)}</p><p class="muted">Просмотр сохранённых данных</p>${settingsMarkup(item.profile_key, values, escapeHtml)}<h3>Текст оффера</h3><pre class="diagnostic-text">${escapeHtml(body || "Не заполнен")}</pre>${d.client_comment ? `<h3>Комментарий к черновику</h3><pre class="diagnostic-text">${escapeHtml(d.client_comment)}</pre>` : ""}${d.source_body && d.source_body !== body ? `<details><summary>Исходное пересланное сообщение</summary><pre class="diagnostic-text">${escapeHtml(d.source_body)}</pre></details>` : ""}`;
        dialog.scrollTop = 0;
      } catch (error) { if (token === request && dialog.open) showError(error, () => openDetail(id)); }
    }
    function back() { if (detail) load(); else dialog.close(); }
    $("#inspection-back").addEventListener("click", back);
    $("#inspection-close").addEventListener("click", () => dialog.close());
    filters.addEventListener("submit", event => {event.preventDefault(); page = 1; load();});
    dialog.addEventListener("close", () => {request++; content.replaceChildren();});
    dialog.addEventListener("cancel", event => {event.preventDefault(); back();});
    return {open() {dialog.showModal(); load();}, back};
  }

  async function confirmRate(candidates) {
    const dialog = $("#rate-confirm-dialog");
    $("#rate-confirm-values").textContent = candidates.join(", ");
    dialog.returnValue = "cancel"; dialog.showModal();
    return new Promise(resolve => dialog.addEventListener("close", () => resolve(dialog.returnValue), {once: true}));
  }
  async function confirmGeo(candidates) {
    const dialog = $("#geo-confirm-dialog");
    $("#geo-confirm-values").textContent = candidates.join(", ");
    dialog.returnValue = "cancel"; dialog.showModal();
    return new Promise(resolve => dialog.addEventListener("close", () => resolve(dialog.returnValue), {once: true}));
  }
  window.CreationDiagnostics = {create, settingsMarkup, confirmRate, confirmGeo};
})();
