(() => {
  "use strict";

  const tg = window.Telegram?.WebApp;
  const miniappBasePath = document.documentElement?.dataset?.miniappBasePath || "";
  const state = {
    csrf: sessionStorage.getItem("miniapp_csrf") || "",
    me: null,
    scope: "mine",
    status: "",
    issuedToBuying: false,
    ticketPage: 1,
    ticketSearch: "",
    ticketRequest: 0,
    currentTicket: null,
    page: "tickets",
    advertisers: [],
    advertiserLoading: false,
    advertiserTailsRequest: 0,
    advertiserTailRequest: 0,
    advertiserTail: null,
    advertiserRequest: 0,
    advertiserRefreshRunning: false,
    currentDraft: null,
    draftAdvertisers: [],
    draftAdvertiserLoading: false,
    draftAdvertiserRequest: 0,
    importantComments: [],
    namingManual: { create: false, draft: false },
    mephistoNamingManual: { create: { source: false, approach: false }, draft: { source: false, approach: false } },
    summaryPeriod: "week",
    summaryData: null,
    summaryRows: null,
    summaryRequest: 0,
    summaryPage: 1,
    summarySort: "created_at",
    summaryDirection: "desc",
  };
  const $ = (selector) => document.querySelector(selector);
  const $$ = (selector) => [...document.querySelectorAll(selector)];
  const builder = window.OfferBuilder?.create({state,api,watch:watchDestinationForm,naming:mephistoNamingPayload,readCap,openTicket,toast,hideError:showSubmitError});
  const mutationKeys = new Map();
  const pendingRequests = new Map();
  let ticketMutationPending = false;
  let ticketListScrollTop = 0;
  let navigationRequest = 0;
  let sessionAuthPending = null;
  let resumePending = null;
  let resumeNeeded = false;
  let draftMutationPending = false;
  let draftDeleteTarget = null;
  let draftConflict = false;
  let draftRequest = 0;
  const messageDrafts = new Map();
  let advertiserCatalogCache = null;
  let advertiserCatalogExpires = 0;
  let advertiserCatalogPending = null;
  const formSaves = { create: null, draft: null };
  let createExitPending = null;
  let draftExitPending = null;
  let createSubmitting = false;
  let draftInspector = null;

  document.addEventListener("DOMContentLoaded", boot);

  async function boot() {
    tg?.ready();
    tg?.expand();
    tg?.setHeaderColor?.("#0d0e10");
    tg?.setBackgroundColor?.("#0d0e10");
    bindEvents();
    try {
      await authenticate();
      state.me = await api("/api/me");
      state.scope = state.me.capabilities.team_queue ? "team" : "mine";
      renderIdentity();
      await loadImportantComments();
      showWorkspace();
      await recoverFormDrafts();
      await loadTickets();
      const linkedTicket = new URLSearchParams(window.location.search).get("ticket_id");
      if (/^[1-9][0-9]*$/.test(linkedTicket || "")) await openTicket(linkedTicket);
    } catch (error) {
      showFatal(error);
    }
  }

  async function authenticate() {
    if (sessionAuthPending) return sessionAuthPending;
    sessionAuthPending = (async () => {
      let session;
      const options = { method: "POST", skipCsrf: true, skipSessionRecovery: true, timeoutMs: 10000 };
      const launch = tg?.initData || "";
      const coldLaunch = !state.sessionContext && !state.me?.session_context;
      if (coldLaunch && launch) {
        // A cookie shared by mobile Telegram WebViews may belong to a different
        // account. Prefer the current signed launch, then restore only the same
        // identity if launch data has aged while the WebView was open.
        try { session = await api("/api/session", { ...options, body: { init_data: launch } }); }
        catch (error) {
          if (error.status !== 401) throw error;
          session = await api("/api/session/restore", { ...options, body: { init_data: launch } });
        }
      } else {
        try { session = await api("/api/session/restore", { ...options, body: launch ? { init_data: launch } : {} }); }
        catch (error) {
          if (error.status !== 401) throw error;
          if (!launch) throw friendlyError(401, "Откройте Mini App из меню Telegram-бота. Введённый текст остался в окне.");
          session = await api("/api/session", { ...options, body: { init_data: launch } });
        }
      }
      const previous = state.sessionContext || state.me?.session_context;
      if (previous && previous !== session.session_context) throw friendlyError(403, "Telegram-аккаунт изменился. Заново откройте Mini App из нужного аккаунта.");
      state.sessionContext = session.session_context;
      state.csrf = session.csrf_token;
      try { sessionStorage.setItem("miniapp_csrf", state.csrf); } catch (_) { /* memory remains available */ }
      return session;
    })();
    try { return await sessionAuthPending; } finally { sessionAuthPending = null; }
  }

  async function resumeWorkspace() {
    if (!state.me || document.visibilityState === "hidden") return;
    if (resumePending) return resumePending;
    resumeNeeded = false;
    const page = state.page;
    const ticketId = state.currentTicket?.ticket_id;
    const currentDraftId = state.currentDraft?.draft_id;
    resumePending = (async () => {
      try {
        await authenticate();
        state.me = await api("/api/me", { timeoutMs: 10000 });
        renderIdentity();
        if (currentDraftId && state.currentDraft?.draft_id === currentDraftId && !draftMutationPending && !draftConflict) {
          try {
            await formSaves.draft?.flush();
            const latest = await api(`/api/drafts/${currentDraftId}`, { timeoutMs: 10000 });
            if (state.currentDraft?.draft_id === currentDraftId && !draftMutationPending && latest.version > state.currentDraft.version) {
              if (formSaves.draft && window.DestinationDrafts.reconcileFormEntry(formSaves.draft.entry, latest)) {
                state.currentDraft.version = formSaves.draft.entry.version;
                await formSaves.draft.persist().catch(() => {});
              } else showDraftConflict();
            }
          } catch (error) {
            if (error.code === "draft_conflict" && state.currentDraft?.draft_id === currentDraftId) showDraftConflict();
            else if (error.status === 404 && state.currentDraft?.draft_id === currentDraftId) showDraftConflict(true);
            else throw error;
          }
        }
        if (ticketId && page === "detail" && state.page === page && state.currentTicket?.ticket_id === ticketId && !ticketMutationPending) await openTicket(ticketId, { preserveComposer: true });
        else if (page === "tickets" && state.page === page) await loadTickets({ preserveContents: true });
      } catch (error) {
        if (error.status === 403) showFatal(error);
        else toast(error.message);
      }
    })();
    try { return await resumePending; } finally { resumePending = null; }
  }

  function bindEvents() {
    for (const prefix of ["destination-", "draft-"]) {
      renderLandingRows(prefix);
      $(`#${prefix}landing-add`).addEventListener("click", () => {
        const rows = landingRowValues(prefix);
        if (rows.length >= 20) return;
        rows.push({ label: "", url: "" });
        renderLandingRows(prefix, rows);
        $(`#${prefix}landing-rows`).lastElementChild.querySelector("[data-landing-label]").focus();
      });
    }
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "hidden") {
        resumeNeeded = true;
        leaveCreation(() => {}).catch(() => {});
        if ($("#draft-dialog").open && !draftMutationPending) closeDraft();
      }
      else if (resumeNeeded) resumeWorkspace();
    });
    window.addEventListener?.("blur", () => { resumeNeeded = true; });
    window.addEventListener?.("focus", () => { if (resumeNeeded) resumeWorkspace(); });
    window.addEventListener?.("pageshow", (event) => { if (event.persisted) resumeWorkspace(); });
    window.addEventListener?.("pagehide", () => {
      watchDestinationForm("create"); watchDestinationForm("draft");
      for (const save of Object.values(formSaves)) save?.flush().catch(() => {});
    });
    draftInspector = window.CreationDiagnostics?.create({api, escapeHtml, formatDate});
    $("#owner-drafts-open").addEventListener("click", openDraftInspection);
    $("#retry-button").addEventListener("click", () => location.reload());
    $("#back-button").addEventListener("click", goBack);
    tg?.BackButton?.onClick(goBack);

    $$("#bottom-nav button[data-page]").forEach((button) => button.addEventListener("click", () => {
      navigate(button.dataset.page);
    }));
    $("#advertiser-tails-search").addEventListener("input", loadAdvertiserTails);
    $("#advertiser-tails-select").addEventListener("change", loadAdvertiserTail);
    $("#advertiser-tails-retry").addEventListener("click", loadAdvertiserTails);
    $("#advertiser-tail-copy").addEventListener("click", copyAdvertiserTail);
    $("#analytics-button").addEventListener("click", openAnalytics);
    $("#summary-button").addEventListener("click", () => navigate("summary"));
    $("#summary-open-explorer").addEventListener("click", openAnalytics);
    $$('[data-summary-period]').forEach((button) => button.addEventListener("click", () => selectSummaryPeriod(button.dataset.summaryPeriod)));
    $("#summary-custom-form").addEventListener("submit", (event) => {
      event.preventDefault();
      state.summaryPage = 1;
      loadSummary();
    });
    $("#summary-advertiser").addEventListener("change", () => {
      state.summaryPage = 1;
      loadSummary();
    });
    $("#summary-status").addEventListener("change", () => {
      state.summaryPage = 1;
      loadSummary();
    });
    $$('[data-summary-sort]').forEach((button) => button.addEventListener("click", () => selectSummarySort(button.dataset.summarySort)));
    $("#summary-retry").addEventListener("click", loadSummary);
    $("#summary-prev").addEventListener("click", () => {
      if (state.summaryPage > 1) { state.summaryPage -= 1; loadSummary(); }
    });
    $("#summary-next").addEventListener("click", () => {
      state.summaryPage += 1;
      loadSummary();
    });
    $$("#scope-switch button").forEach((button) => button.addEventListener("click", async () => {
      state.scope = button.dataset.scope;
      state.ticketPage = 1;
      $$("#scope-switch button").forEach((item) => item.classList.toggle("active", item === button));
      await loadTickets();
    }));
    $$("#status-filters button").forEach((button) => button.addEventListener("click", async () => {
      state.issuedToBuying = button.dataset.buying === "true";
      state.ticketPage = 1;
      state.status = state.issuedToBuying ? "" : button.dataset.status;
      $$("#status-filters button").forEach((item) => item.classList.toggle("active", item === button));
      await loadTickets();
    }));
    $("#ticket-search").addEventListener("input", () => {
      clearTimeout(state.ticketSearchTimer);
      state.ticketRequest += 1;
      state.ticketSearch = $("#ticket-search").value.trim();
      state.ticketPage = 1;
      $("#tickets-prev").disabled = true;
      $("#tickets-next").disabled = true;
      state.ticketSearchTimer = setTimeout(loadTickets, 300);
    });
    $("#tickets-prev").addEventListener("click", () => {
      if (state.ticketPage > 1) { state.ticketPage -= 1; loadTickets(); }
    });
    $("#tickets-next").addEventListener("click", () => {
      state.ticketPage += 1;
      loadTickets();
    });
    $$("input[name='ticket-type']").forEach((input) => input.addEventListener("change", () => {
      if (input.value === "general" && formSaves.create) leaveCreation(toggleCreateType);
      else toggleCreateType();
    }));
    $$("input[name='draft-ticket-type']").forEach((input) => input.addEventListener("change", async () => {
      if (input.value === "general" && formSaves.draft) {
        try { await formSaves.draft.detach(); formSaves.draft = null; }
        catch (error) { $("input[name='draft-ticket-type'][value='destination']").checked = true; toast(error.message); }
      }
      toggleDraftType();
    }));
    $("#advertiser-select").addEventListener("change", () => {
      $("#new-advertiser").classList.toggle("hidden", $("#advertiser-select").value !== "__new__");
      syncAutoNaming("create");
    });
    $("#new-advertiser").addEventListener("input", () => syncAutoNaming("create"));
    $("#advertiser-search").addEventListener("input", () => {
      clearTimeout(state.advertiserSearchTimer);
      state.advertiserSearchTimer = setTimeout(() => loadAdvertisers(true), 300);
    });
    $("#advertiser-refresh").addEventListener("click", () => refreshAdvertisers("create"));
    $$("input[name='cap-mode']").forEach((input) => input.addEventListener("change", () => {
      syncCapInput("#cap-input", "cap-mode");
      syncAutoNaming("create");
    }));
    ["offer", "platform", "geo", "approach", "rate", "currency"].forEach((name) => {
      $(`#destination-${name}`).addEventListener("input", () => syncAutoNaming("create"));
    });
    // Let the page or draft dialog scroll instead of stepping the focused number.
    for (const input of [$("#cap-input"), $("#draft-cap")]) {
      input.addEventListener("wheel", () => input.blur(), { passive: true });
    }
    $("#cap-input").addEventListener("input", () => syncAutoNaming("create"));
    $("#destination-naming").addEventListener("input", () => markNamingManual("create"));
    $("#destination-naming-reset").addEventListener("click", () => resetAutoNaming("create"));
    $("#create-form").addEventListener("submit", createTicket);
    $("#create-form").addEventListener("input", clearFieldError);
    $("#create-form").addEventListener("change", clearFieldError);
    $("#draft-advertiser-select").addEventListener("change", () => {
      $("#draft-new-advertiser").classList.toggle("hidden", $("#draft-advertiser-select").value !== "__new__");
      syncAutoNaming("draft");
    });
    $("#draft-new-advertiser").addEventListener("input", () => syncAutoNaming("draft"));
    $("#draft-advertiser-search").addEventListener("input", () => {
      clearTimeout(state.draftAdvertiserSearchTimer);
      state.draftAdvertiserSearchTimer = setTimeout(() => loadDraftAdvertisers(true), 300);
    });
    $("#draft-advertiser-refresh").addEventListener("click", () => refreshAdvertisers("draft"));
    $$("input[name='draft-cap-mode']").forEach((input) => input.addEventListener("change", () => {
      syncCapInput("#draft-cap", "draft-cap-mode");
      syncAutoNaming("draft");
    }));
    ["offer", "platform", "geo", "approach", "rate", "currency"].forEach((name) => {
      $(`#draft-${name}`).addEventListener("input", () => syncAutoNaming("draft"));
    });
    $("#draft-cap").addEventListener("input", () => syncAutoNaming("draft"));
    $("#draft-naming").addEventListener("input", () => markNamingManual("draft"));
    $("#draft-naming-reset").addEventListener("click", () => resetAutoNaming("draft"));
    $("#draft-save").addEventListener("click", saveCurrentDraft);
    $("#draft-reload").addEventListener("click", () => {
      if (state.currentDraft && window.confirm("Загрузить актуальную версию? Данные в форме будут заменены. Скопируйте нужные изменения перед загрузкой.")) {
        const id = state.currentDraft.draft_id;
        (async () => { await formSaves.draft?.discard(); formSaves.draft = null; await closeDraft({skipSave: true}); await openDraft(id); })();
      }
    });
    $("#draft-submit").addEventListener("click", submitCurrentDraft);
    $("#draft-delete").addEventListener("click", requestDraftDeletion);
    $("#draft-delete-confirm").addEventListener("click", deleteCurrentDraft);
    $("#draft-delete-cancel").addEventListener("click", cancelDraftDeletion);
    $("#draft-close").addEventListener("click", () => { if (draftDeleteTarget !== null) cancelDraftDeletion(); else closeDraft(); });
    $("#draft-dialog").addEventListener("cancel", (event) => {
      event.preventDefault();
      if (draftDeleteTarget !== null) cancelDraftDeletion();
      else closeDraft();
    });
    $("#important-comment-history").addEventListener("change", (event) => useImportantComment(event, "#important-comment"));
    $("#draft-important-comment-history").addEventListener("change", (event) => useImportantComment(event, "#draft-important-comment"));
    $("#draft-form").addEventListener("input", clearFieldError);
    $("#draft-form").addEventListener("change", clearFieldError);
    for (const context of ["create", "draft"]) {
      const prefix = context === "draft" ? "draft-mephisto" : "mephisto";
      for (const field of ["source", "approach"]) {
        $$(`input[name='${prefix}-${field}-choice']`).forEach((radio) => {
          const choose = () => {
            state.mephistoNamingManual[context][field] = true;
            syncMephistoNaming(context);
            if (radio.value === "custom") $(`#${prefix}-${field}-custom`).focus();
          };
          radio.addEventListener("click", choose);
          radio.addEventListener("change", choose);
        });
        $(`#${prefix}-${field}-custom`).addEventListener("input", () => state.mephistoNamingManual[context][field] = true);
      }
      const form = $(context === "draft" ? "#draft-form" : "#create-form");
      for (const name of ["input", "change"]) form.addEventListener(name, () => showSubmitError(context, ""));
      for (const name of ["input", "change"]) form.addEventListener(name, () => watchDestinationForm(context));
      form.addEventListener("click", (event) => {
        if (event.target.closest?.(".landing-add, [data-landing-remove], #destination-naming-reset, #draft-naming-reset")) watchDestinationForm(context);
      });
    }
  }

  function renderIdentity() {
    $("#profile-name").textContent = state.me.profile.name;
    const destinationAllowed = state.me.capabilities.create_destination !== false;
    $$("input[name='ticket-type'][value='destination'], input[name='draft-ticket-type'][value='destination']").forEach((input) => {
      input.disabled = !destinationAllowed;
      input.closest("label").classList.toggle("hidden", !destinationAllowed);
    });
    if (!destinationAllowed) {
      $("input[name='ticket-type'][value='general']").checked = true;
      toggleCreateType();
    }
    $("#bottom-nav button[data-page='tools']").classList.toggle("hidden", state.me.capabilities.tools === false);
    $("#bottom-nav").classList.toggle("buyer-mode", !destinationAllowed);
    $("#drafts-panel").classList.toggle("hidden", state.me.capabilities.offer_drafts === false);
    $("#owner-drafts-panel").classList.toggle("hidden", !state.me.capabilities.inspect_drafts);
    $("#advertiser-tails-panel").classList.toggle("hidden", !advertiserTailsAllowed());
    const analyticsUrl = state.me.links?.analytics || "";
    const analyticsAvailable = Boolean(analyticsUrl);
    const compactAvailable = Boolean(state.me.capabilities.analytics_compact);
    const standaloneAnalytics = analyticsAvailable && !compactAvailable;
    $("#analytics-button").classList.toggle("hidden", !standaloneAnalytics);
    $("#summary-button").classList.toggle("hidden", !compactAvailable);
    $("#summary-open-explorer").classList.toggle("hidden", !analyticsAvailable);
    $("#bottom-nav").classList.toggle("analytics-enabled", standaloneAnalytics);
    $("#bottom-nav").classList.toggle("summary-enabled", compactAvailable);
    $("#scope-switch").classList.toggle("hidden", !state.me.capabilities.team_queue);
    $("#buying-filter").classList.toggle("hidden", !state.me.capabilities.buying_flag);
    $$("#scope-switch button").forEach((button) => button.classList.toggle("active", button.dataset.scope === state.scope));
  }

  async function openAnalytics(event) {
    if (!state.me?.links?.analytics) return;
    const button = event?.currentTarget || $("#summary-open-explorer");
    button.disabled = true;
    try {
      const handoff = await api("/api/analytics/handoff", {
        method: "POST",
        body: {},
      });
      const url = handoff.url;
      if (tg?.openLink) {
        tg.openLink(url);
        return;
      }
      window.location.assign(url);
    } catch (error) {
      toast(error.message || "Не удалось открыть аналитику.");
    } finally {
      button.disabled = false;
    }
  }

  function showWorkspace() {
    $("#loading-view").classList.add("hidden");
    $("#error-view").classList.add("hidden");
    $("#workspace-view").classList.remove("hidden");
    $("#bottom-nav").classList.remove("hidden");
  }

  function showFatal(error) {
    $("#loading-view").classList.add("hidden");
    $("#workspace-view").classList.add("hidden");
    $("#bottom-nav").classList.add("hidden");
    $("#error-message").textContent = error.message || "Повторите позже.";
    $("#error-view").classList.remove("hidden");
  }

  function navigate(page) {
    if (page !== "create" && needsCreateSave()) return leaveCreation(() => navigate(page));
    if ((page === "tools" && state.me.capabilities.tools === false) ||
        (page === "summary" && !state.me.capabilities.analytics_compact)) return;
    const returningToList = state.page === "detail" && page === "tickets";
    navigationRequest += 1;
    state.page = page;
    state.currentTicket = null;
    $("#bottom-nav").classList.remove("hidden");
    ["tickets", "create", "tools", "detail", "summary"].forEach((name) => {
      $(`#${name}-page`).classList.toggle("hidden", name !== page);
    });
    $$("#bottom-nav button").forEach((button) => button.classList.toggle("active", button.dataset.page === page || (button.id === "summary-button" && page === "summary")));
    const hasBack = page === "summary";
    $("#back-button").classList.toggle("hidden", !hasBack);
    if (hasBack) tg?.BackButton?.show(); else tg?.BackButton?.hide();
    const copy = {
      tickets: ["Все задачи", "Тикеты, переписка и история работы"],
      create: ["Новый тикет", state.me.capabilities.create_destination === false ? "Обычная задача" : "Обычная задача или Destination"],
      tools: ["Инструменты", "Шаблоны и данны команды"],
      summary: ["Сводка", "Операционная аналитика TheRaw"],
    };
    if (copy[page]) {
      $("#page-title").innerHTML = `${escapeHtml(copy[page][0])}<span>.</span>`;
      $("#page-subtitle").textContent = copy[page][1];
    }
    window.scrollTo(0, returningToList ? ticketListScrollTop : 0);
    if (page === "tickets") loadTickets({ preserveContents: returningToList });
    if (page === "create") {
      if (state.me.capabilities.create_destination !== false) loadAdvertisers(true);
      if (state.me.capabilities.offer_drafts !== false) loadDrafts();
    }
    if (page === "tools") {
      loadHelp();
      loadPostbacks();
      loadAdvertiserTails();
    }
    if (page === "summary") loadSummary();
  }

  function goBack() {
    if (builder?.back()) return;
    if ($("#geo-confirm-dialog")?.open) { $("#geo-confirm-dialog").close("cancel"); return; }
    if ($("#rate-confirm-dialog")?.open) { $("#rate-confirm-dialog").close("cancel"); return; }
    if ($("#draft-inspection-dialog")?.open) { draftInspector?.back(); return; }
    if ($("#draft-dialog")?.open) { if (draftDeleteTarget !== null) cancelDraftDeletion(); else closeDraft(); return; }
    if ($("#ticket-delete-dialog")?.open) {
      $("#ticket-delete-dialog").close("cancel");
      return;
    }
    if (state.page === "detail") navigate("tickets");
    else if (state.page === "summary") navigate("tickets");
    else navigate("tickets");
  }

  function selectSummaryPeriod(period) {
    state.summaryPeriod = period;
    state.summaryPage = 1;
    $$('[data-summary-period]').forEach((button) => {
      button.setAttribute("aria-pressed", String(button.dataset.summaryPeriod === period));
    });
    const custom = period === "custom";
    $("#summary-custom-form").classList.toggle("hidden", !custom);
    if (custom) {
      const today = new Date();
      const weekAgo = new Date(today);
      weekAgo.setDate(today.getDate() - 6);
      $("#summary-date-from").value ||= localDateValue(weekAgo);
      $("#summary-date-to").value ||= localDateValue(today);
      return;
    }
    loadSummary();
  }

  function selectSummarySort(field) {
    if (!state.me?.capabilities?.analytics_compact || !["created_at", "reg_sum", "ftd_sum"].includes(field)) return;
    state.summaryDirection = state.summarySort === field && state.summaryDirection === "desc" ? "asc" : "desc";
    state.summarySort = field;
    state.summaryPage = 1;
    return loadSummary();
  }

  function renderSummarySort() {
    $$('[data-summary-sort]').forEach((button) => {
      const active = button.dataset.summarySort === state.summarySort;
      button.parentElement.setAttribute("aria-sort", active ? (state.summaryDirection === "asc" ? "ascending" : "descending") : "none");
      const next = active && state.summaryDirection === "desc" ? "возрастанию" : "убыванию";
      button.title = `Сортировать по ${next}`;
      button.setAttribute("aria-label", `${button.textContent.trim()}: сортировать по ${next}`);
    });
  }

  async function loadSummary() {
    if (!state.me?.capabilities?.analytics_compact) return;
    const request = ++state.summaryRequest;
    renderSummarySort();
    showSummaryState("loading");
    const range = selectedSummaryRange();
    if (!range) return showSummaryError("Укажите начало и конец периода.");
    const [dateFrom, dateTo] = range;
    const summaryParams = new URLSearchParams({ from: dateFrom, to: dateTo });
    const advertiser = $("#summary-advertiser").value;
    if (advertiser) summaryParams.append("advertisers", advertiser);
    const listParams = new URLSearchParams(summaryParams);
    listParams.set("status", $("#summary-status").value);
    listParams.set("sort", state.summarySort);
    listParams.set("direction", state.summaryDirection);
    listParams.set("page", String(state.summaryPage));
    listParams.set("page_size", "50");
    try {
      const [summary, rows] = await Promise.all([
        api(`/api/analytics/compact/summary?${summaryParams}`, { timeoutMs: 12000 }),
        api(`/api/analytics/compact/destinations?${listParams}`, { timeoutMs: 12000 }),
      ]);
      if (request !== state.summaryRequest) return;
      state.summaryData = summary;
      state.summaryRows = rows;
      renderSummary();
    } catch (error) {
      if (request !== state.summaryRequest) return;
      showSummaryError(error.message || "Не удалось загрузить сводку.");
    }
  }

  function showSummaryState(name) {
    $("#summary-loading").classList.toggle("hidden", name !== "loading");
    $("#summary-empty").classList.toggle("hidden", name !== "empty");
    $("#summary-error").classList.toggle("hidden", name !== "error");
    $("#summary-content").classList.toggle("hidden", name !== "content");
  }

  function showSummaryError(message) {
    $("#summary-error-message").textContent = message;
    showSummaryState("error");
  }

  function renderSummary() {
    const data = state.summaryData;
    const rows = state.summaryRows;
    $("#summary-range-label").textContent = summaryRange(data.period.from, data.period.to);
    updateSummaryAdvertisers(data.available_filters.advertisers);
    if (data.empty) {
      showSummaryState("empty");
      return;
    }
    $("#summary-created").textContent = formatNumber(data.metrics.created);
    $("#summary-launched").textContent = formatNumber(data.metrics.launched);
    $("#summary-not-launched").textContent = formatNumber(data.metrics.not_launched);
    $("#summary-reg-sum").textContent = formatNumber(data.metrics.reg_sum);
    $("#summary-ftd-sum").textContent = formatNumber(data.metrics.ftd_sum);
    renderSummaryFreshness(data.coverage);
    renderSummaryRows(rows);
    showSummaryState("content");
  }

  function updateSummaryAdvertisers(items) {
    const select = $("#summary-advertiser");
    const selected = select.value;
    const choices = selected && !items.includes(selected) ? [selected, ...items] : items;
    select.innerHTML = '<option value="">Все рекламодатели</option>' + choices.map((name) => `<option value="${escapeAttr(name)}">${escapeHtml(name)}</option>`).join("");
    select.value = selected;
  }

  function renderSummaryFreshness(coverage) {
    const refreshed = coverage.mart_refreshed_at
      ? `Витрина обновлена ${formatSummaryTime(coverage.mart_refreshed_at)}`
      : "Время обновления витрины неизвестно";
    const latest = coverage.conversion_latest_event_at
      ? `последняя конверсия ${formatSummaryTime(coverage.conversion_latest_event_at)}`
      : "конверсий пока нет";
    $("#summary-updated").textContent = `${refreshed} · ${latest}`;
  }

  function renderSummaryRows(data) {
    $("#summary-total").textContent = `Всего: ${formatNumber(data.total)}`;
    $("#summary-destination-list").innerHTML = data.rows.length
      ? data.rows.map(summaryDestinationRow).join("")
      : '<div class="summary-list-empty">По выбранному статусу дестов нет.</div>';
    const pages = Math.max(1, Math.ceil(data.total / data.page_size));
    $("#summary-page-info").textContent = `${data.page} / ${pages}`;
    $("#summary-prev").disabled = data.page <= 1;
    $("#summary-next").disabled = !data.has_more;
  }

  function summaryDestinationRow(item) {
    const status = item.launched ? "Запущен" : "Не запущен";
    return `<div class="summary-table-row" role="row">
      <strong role="cell" class="summary-dest-id">${escapeHtml(item.destination_id)}</strong>
      <div role="cell" class="summary-dest-name"><strong>${escapeHtml(item.destination)}</strong><span class="${item.launched ? "launched" : "not-launched"}">${status}</span></div>
      <time role="cell">${summaryShortDate(item.created_date)}</time>
      <strong role="cell" class="summary-number">${formatNumber(item.reg_sum)}</strong>
      <strong role="cell" class="summary-number">${formatNumber(item.ftd_sum)}</strong>
    </div>`;
  }

  function selectedSummaryRange() {
    if (state.summaryPeriod === "custom") {
      const dateFrom = $("#summary-date-from").value;
      const dateTo = $("#summary-date-to").value;
      return dateFrom && dateTo ? [dateFrom, dateTo] : null;
    }
    const today = new Date();
    const start = new Date(today);
    if (state.summaryPeriod === "week") start.setDate(today.getDate() - 6);
    if (state.summaryPeriod === "month") start.setDate(1);
    return [localDateValue(start), localDateValue(today)];
  }

  function localDateValue(value) {
    const offset = value.getTimezoneOffset() * 60000;
    return new Date(value.getTime() - offset).toISOString().slice(0, 10);
  }

  function summaryRange(dateFrom, dateTo) {
    const formatter = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short", year: "numeric" });
    const from = formatter.format(new Date(`${dateFrom}T00:00:00`));
    const to = formatter.format(new Date(`${dateTo}T00:00:00`));
    return dateFrom === dateTo ? from : `${from} — ${to}`;
  }

  function summaryShortDate(value) {
    return new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "2-digit", year: "2-digit" }).format(new Date(`${value}T00:00:00`));
  }

  function formatSummaryTime(value) {
    return new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(value));
  }

  function formatNumber(value) { return new Intl.NumberFormat("ru-RU").format(value); }

  async function loadTickets({ preserveContents = false } = {}) {
    clearTimeout(state.ticketSearchTimer);
    const request = ++state.ticketRequest;
    const list = $("#ticket-list");
    const keepContents = preserveContents && Boolean(list.querySelector(".ticket-card"));
    const restoreTop = preserveContents && !keepContents ? ticketListScrollTop : null;
    if (!keepContents) list.innerHTML = '<div class="empty">Загрузка…</div>';
    const paginationDisabled = [$("#tickets-prev").disabled, $("#tickets-next").disabled];
    $("#tickets-prev").disabled = true;
    $("#tickets-next").disabled = true;
    const params = new URLSearchParams({ scope: state.scope, page_size: "50", page: String(state.ticketPage) });
    if (state.ticketSearch) params.set("search", state.ticketSearch);
    if (state.status) params.set("status", state.status);
    if (state.issuedToBuying) params.set("issued_to_buying", "true");
    try {
      const data = await api(`/api/tickets?${params}`);
      if (request !== state.ticketRequest) return;
      const pages = Math.max(1, Math.ceil(data.total / data.page_size));
      if (state.ticketPage > pages) {
        state.ticketPage = pages;
        return loadTickets({ preserveContents });
      }
      $("#ticket-pagination").classList.toggle("hidden", !data.total);
      $("#tickets-page-info").textContent = `${data.page} / ${pages} · Всего: ${data.total}`;
      $("#tickets-prev").disabled = data.page <= 1;
      $("#tickets-next").disabled = !data.has_next;
      if (!data.items.length) {
        list.innerHTML = `<div class="empty">${state.ticketSearch ? "По этому названию тикетов не найдено." : "Здесь пока нет тикетов."}</div>`;
        if (restoreTop !== null && state.page === "tickets") window.scrollTo(0, restoreTop);
        return;
      }
      list.innerHTML = data.items.map(ticketCard).join("");
      $$(".ticket-card").forEach((card) => card.addEventListener("click", () => openTicket(Number(card.dataset.id))));
      if (restoreTop !== null && state.page === "tickets") window.scrollTo(0, restoreTop);
    } catch (error) {
      if (request !== state.ticketRequest) return;
      if (keepContents && error.status !== 401 && error.status !== 403) {
        [$("#tickets-prev").disabled, $("#tickets-next").disabled] = paginationDisabled;
        if (state.page === "tickets") toast(error.message);
        return;
      }
      $("#ticket-pagination").classList.add("hidden");
      list.innerHTML = `<div class="empty">${escapeHtml(error.message)}</div>`;
    }
  }

  function publicTicketNumber(ticket) {
    return ticket.ticket_number || ticket.ticket_id;
  }

  function ticketCard(ticket) {
    const issued = state.me.capabilities.buying_flag && ticket.issued_to_buying;
    return `<button class="ticket-card${issued ? " issued-to-buying" : ""}" data-id="${ticket.ticket_id}">
      <span class="ticket-id">#${publicTicketNumber(ticket)}</span>
      <span class="ticket-type">${escapeHtml(typeLabel(ticket.ticket_type))}</span>
      <span class="ticket-title">${escapeHtml(ticket.title)}</span>
      <span class="ticket-side">${issued ? '<span class="buying-badge">✓ Выдано</span>' : ""}${statusBadge(ticket.status)}<time>${formatDate(ticket.updated_at)}</time></span>
    </button>`;
  }

  async function openTicket(ticketId, { preserveComposer = false } = {}) {
    if (needsCreateSave()) return leaveCreation(() => openTicket(ticketId, { preserveComposer }));
    const request = ++navigationRequest;
    const sourceListScrollTop = state.page === "tickets" ? Math.max(0, window.scrollY || 0) : null;
    try {
      const ticket = await api(`/api/tickets/${ticketId}`, preserveComposer ? { timeoutMs: 10000 } : {});
      if (request !== navigationRequest) return;
      const scrollTop = Math.max(0, window.scrollY || 0);
      const refreshing = state.page === "detail" && state.currentTicket?.ticket_id === ticket.ticket_id;
      const input = preserveComposer && refreshing ? $("#message-body") : null;
      const text = input ? input.value : messageDrafts.get(ticketId) || "";
      const selection = input && document.activeElement === input ? [input.selectionStart, input.selectionEnd] : null;
      if (preserveComposer && refreshing) messageDrafts.set(ticketId, text);
      if (sourceListScrollTop !== null) ticketListScrollTop = sourceListScrollTop;
      else if (state.page !== "detail") ticketListScrollTop = 0;
      state.currentTicket = ticket;
      state.page = "detail";
      ["tickets", "create", "tools"].forEach((name) => $(`#${name}-page`).classList.add("hidden"));
      $("#detail-page").classList.remove("hidden");
      $("#bottom-nav").classList.add("hidden");
      $("#back-button").classList.remove("hidden");
      tg?.BackButton?.show();
      $("#page-title").innerHTML = `Тикет #${publicTicketNumber(ticket)}<span>.</span>`;
      $("#page-subtitle").textContent = typeLabel(ticket.ticket_type);
      renderTicketDetail(ticket);
      loadCreationSettings(ticket.ticket_id);
      if (preserveComposer && refreshing) {
        const composer = $("#message-body");
        if (composer) {
          composer.value = text;
          if (selection) { composer.focus({ preventScroll: true }); composer.setSelectionRange(...selection); }
        } else if (text) $("#ticket-detail").insertAdjacentHTML("beforeend", `<section class="composer"><label>Неотправленный текст</label><textarea readonly rows="3">${escapeHtml(text)}</textarea></section>`);
      }
      window.scrollTo(0, refreshing ? scrollTop : 0);
    } catch (error) {
      if (request === navigationRequest) {
        if (preserveComposer && error.status === 404 && state.currentTicket?.ticket_id === ticketId) {
          const text = $("#message-body")?.value || messageDrafts.get(ticketId) || "";
          state.currentTicket = null;
          $("#ticket-detail").innerHTML = '<div class="empty">Тикет удалён или больше недоступен.</div>' + (text ? `<section class="composer"><label>Неотправленный текст</label><textarea readonly rows="3">${escapeHtml(text)}</textarea></section>` : "");
        }
        toast(error.message);
      }
    }
  }

  function renderTicketDetail(ticket) {
    const publicMessages = ticket.conversation?.map((item) => messageHtml(item, false)).join("") || '<div class="empty">Переписки пока нет.</div>';
    const internal = ticket.internal_history?.length ? `<section class="internal-box"><h3>Внутренняя история</h3>${ticket.internal_history.map((item) => messageHtml(item, true)).join("")}</section>` : "";
    const destination = ticket.ticket_type === "destination" && ticket.destination_results?.length
      ? `<div class="destination-results">${ticket.destination_results.map((item, index) => `<section class="destination-result"><h2><button type="button" class="destination-copy" data-copy-destination="${index}" data-copy-field="naming" title="Скопировать нейминг" aria-label="Скопировать нейминг">${escapeHtml(item.naming)}</button></h2><h3>Destination:</h3><p class="destination-url"><button type="button" class="destination-copy" data-copy-destination="${index}" data-copy-field="url" title="Скопировать ссылку" aria-label="Скопировать ссылку">${escapeHtml(item.url)}</button></p>${index === 0 ? importantMarkup(ticket.important_comment, ticket.new_advertiser, ticket.url_parameter_instructions) : ""}</section>`).join("")}</div>`
      : `<p class="detail-description">${escapeHtml(ticket.description)}</p>${importantMarkup(ticket.important_comment, ticket.new_advertiser, ticket.url_parameter_instructions)}`;
    $("#ticket-detail").innerHTML = `
      <header class="detail-head">
        <div class="ticket-meta"><span>#${publicTicketNumber(ticket)}</span>${statusBadge(ticket.status)}</div>
        <div class="ticket-context">
          ${ticketCreationTime(ticket.created_at)}
          <p class="ticket-author">Автор: ${escapeHtml(ticket.author_display_name || "Не указан")}</p>
        </div>
        <div class="action-row detail-action-row">${buyingFlagButton(ticket)}${actionButtons(ticket)}${deleteTicketButton()}</div>
        ${destination}
      </header>
      ${state.me?.capabilities.inspect_drafts ? '<section class="composer" id="ticket-creation-settings"></section>' : ""}
      <section class="timeline"><h3>Переписка</h3>${publicMessages}</section>
      ${internal}
      ${ticket.status !== "completed" && ticket.can_post_message !== false ? `<form class="composer" id="message-form">
        <textarea id="message-body" rows="2" maxlength="16384" placeholder="Написать сообщение…" required></textarea>
        <div class="composer-row">
          <button class="primary-button" type="submit">Отправить</button>
          ${state.me.capabilities.internal_history ? '<button class="secondary-button" type="button" id="internal-message">Внутренняя запись</button>' : ""}
        </div>
      </form>` : ""}`;
    $("#message-form")?.addEventListener("submit", (event) => sendMessage(event, "public"));
    $("#internal-message")?.addEventListener("click", (event) => sendMessage(event, "internal"));
    $$("[data-action]").forEach((button) => button.addEventListener("click", () => runAction(button.dataset.action)));
    $$("[data-buying-flag]").forEach((button) => button.addEventListener("click", () => setBuyingFlag(button.dataset.buyingFlag === "true")));
    $$("[data-copy-destination]").forEach((button) => button.addEventListener("click", () => copyDestinationField(button, ticket)));
    $("#ticket-delete-button")?.addEventListener("click", deleteCurrentTicket);
    builder?.ticket(ticket);
  }

  async function copyDestinationField(button, ticket) {
    const index = Number(button.dataset.copyDestination);
    const field = button.dataset.copyField;
    if (!Number.isInteger(index) || index < 0 || !["naming", "url"].includes(field)) return;
    const value = ticket.destination_results?.[index]?.[field];
    return copyField(button, value, field === "naming" ? "Нейминг скопирован" : "Ссылка скопирована");
  }

  async function copyField(button, value, confirmation) {
    if (typeof value !== "string" || !value || button.disabled) return;
    button.disabled = true;
    try {
      // Read the original complete value, never visually wrapped DOM text.
      await writeClipboard(value);
      toast(confirmation);
    } catch (_) {
      toast("Не удалось скопировать. Выделите текст и скопируйте вручную.");
    } finally { button.disabled = false; }
  }

  async function writeClipboard(value) {
    const clipboard = window.navigator?.clipboard;
    if (clipboard?.writeText) {
      try { await clipboard.writeText(value); return; } catch (_) { /* WebView fallback below. */ }
    }
    const active = document.activeElement;
    const textSelection = typeof active?.selectionStart === "number"
      ? [active.selectionStart, active.selectionEnd, active.selectionDirection] : null;
    const selection = window.getSelection?.();
    const ranges = selection ? Array.from({length: selection.rangeCount}, (_, i) => selection.getRangeAt(i).cloneRange()) : [];
    const left = window.scrollX, top = window.scrollY;
    const temporary = document.createElement("textarea");
    temporary.value = value;
    temporary.readOnly = true;
    temporary.tabIndex = -1;
    temporary.setAttribute("aria-hidden", "true");
    // Keep the temporary control off-screen without hiding it from copy APIs.
    temporary.className = "clipboard-copy-buffer";
    document.body.append(temporary);
    let copied = false;
    try {
      temporary.focus({preventScroll: true});
      temporary.select();
      temporary.setSelectionRange(0, value.length);
      copied = document.execCommand?.("copy") === true;
    } finally {
      temporary.remove();
      if (active?.isConnected !== false) {
        active?.focus?.({preventScroll: true});
        if (textSelection) active.setSelectionRange(...textSelection);
      }
      if (selection) {
        selection.removeAllRanges();
        ranges.forEach(range => selection.addRange(range));
      }
      if (window.scrollX !== left || window.scrollY !== top) window.scrollTo(left, top);
    }
    if (!copied) throw new Error("Clipboard write failed");
  }

  function deleteTicketButton() {
    return state.me?.capabilities?.delete_tickets === true
      ? '<button class="danger-button" id="ticket-delete-button" type="button">Удалить тикет</button>'
      : "";
  }

  function confirmTicketDeletion(ticket) {
    const dialog = $("#ticket-delete-dialog");
    dialog.returnValue = "";
    $("#ticket-delete-title").textContent = `Удалить тикет #${publicTicketNumber(ticket)}?`;
    dialog.showModal();
    return new Promise((resolve) => dialog.addEventListener("close", () => resolve(dialog.returnValue === "confirm"), { once: true }));
  }

  async function deleteCurrentTicket() {
    if (!state.currentTicket || !state.me?.capabilities?.delete_tickets || ticketMutationPending) return;
    const ticket = state.currentTicket;
    if (!await confirmTicketDeletion(ticket) || state.currentTicket?.ticket_id !== ticket.ticket_id || state.page !== "detail") return;
    ticketMutationPending = true;
    navigationRequest += 1;
    const button = $("#ticket-delete-button");
    if (button) button.disabled = true;
    try {
      await api(`/api/tickets/${ticket.ticket_id}`, { method: "DELETE", body: { ticket_number: publicTicketNumber(ticket) } });
      toast(`Тикет #${publicTicketNumber(ticket)} удалён`);
      if (state.currentTicket?.ticket_id === ticket.ticket_id) navigate("tickets");
      else if (state.page === "tickets") loadTickets({ preserveContents: true });
    } catch (error) {
      toast(error.message);
    } finally {
      ticketMutationPending = false;
      if (button) button.disabled = false;
    }
  }

  function ticketCreationTime(value) {
    const date = new Date(value);
    if (!value || Number.isNaN(date.getTime())) return '<p class="ticket-created">Дата создания не указана</p>';
    const formatted = new Intl.DateTimeFormat("ru-RU", {
      timeZone: "Europe/Moscow", day: "2-digit", month: "2-digit", year: "numeric",
      hour: "2-digit", minute: "2-digit", hour12: false,
    }).format(date);
    return `<p class="ticket-created">Дата создания: <time datetime="${date.toISOString()}">${formatted} МСК</time></p>`;
  }

  function importantMarkup(comment, newAdvertiser, instructions = []) {
    const lines = [];
    if (comment) lines.push(`<p>${escapeHtml(comment)}</p>`);
    if (newAdvertiser) lines.push("<p>Новый рекл</p>");
    if (instructions.length) {
      lines.push("<p><strong>Параметры из ссылки рекламодателя:</strong></p>");
      const multiple = instructions.some(item => item.source_url_index !== 1);
      let previousIndex = null;
      for (const item of instructions) {
        if (multiple && item.source_url_index !== previousIndex) lines.push(`<p>Ссылка ${item.source_url_index}:</p>`);
        lines.push(`<p><code>${escapeHtml(item.parameter)}=${escapeHtml(item.value)}</code></p>`);
        previousIndex = item.source_url_index;
      }
    }
    if (!lines.length) return "";
    return `<div class="important-comment"><h3>Важно:</h3>${lines.join("")}</div>`;
  }

  function buyingFlagButton(ticket) {
    if (!state.me.capabilities.buying_flag || ticket.ticket_type !== "destination") return "";
    if (ticket.issued_to_buying) {
      return '<button class="secondary-button buying-toggle" data-buying-flag="false">✓ Выдано баингу — снять</button>';
    }
    if (ticket.status === "completed") {
      return '<button class="primary-button buying-toggle" data-buying-flag="true">Выдать баингу</button>';
    }
    return "";
  }

  function actionButtons(ticket) {
    const staff = state.me.capabilities.technical_actions;
    if (ticket.status === "open" && staff && ticket.ticket_type === "general") return '<button class="primary-button" data-action="submit-review">Отправить на проверку</button>';
    if (ticket.status === "open" && staff && ticket.ticket_type === "destination") return '<button class="primary-button" data-action="complete">Завершить Destination</button>';
    if (ticket.status === "review" && (ticket.is_author || ticket.can_manage_workflow)) return '<button class="primary-button" data-action="accept">Принять работу</button><button class="secondary-button" data-action="return">Вернуть на доработку</button>';
    if (ticket.status === "completed" && (ticket.is_author || ticket.can_manage_workflow)) return '<button class="secondary-button" data-action="reopen">Возобновить задачу</button>';
    return "";
  }

  async function sendMessage(event, visibility) {
    event.preventDefault();
    if (state.currentTicket.status === "completed" || ticketMutationPending) return;
    const body = $("#message-body").value.trim();
    if (!body) return;
    await mutate(`/api/tickets/${state.currentTicket.ticket_id}/messages`, { visibility, body }, "Сообщение добавлено");
  }

  async function runAction(action) {
    let body = {};
    if (action === "complete" && state.currentTicket?.offer_number) body.expected_revision = state.currentTicket.offer_number;
    if (action === "return" || action === "reopen") {
      const reason = await askReason(action === "return" ? "Почему нужна доработка?" : "Почему задачу нужно возобновить?");
      if (!reason) return;
      body = { reason };
    }
    await mutate(`/api/tickets/${state.currentTicket.ticket_id}/${action}`, body, "Статус обновлён");
  }

  async function setBuyingFlag(issued) {
    try {
      await api(`/api/tickets/${state.currentTicket.ticket_id}/buying-flag`, {
        method: "POST",
        body: { issued },
      });
      toast(issued ? "Отмечено: выдано баингу" : "Отметка снята");
      await openTicket(state.currentTicket.ticket_id);
    } catch (error) { toast(error.message); }
  }

  async function mutate(path, body, success) {
    if (ticketMutationPending) return;
    ticketMutationPending = true;
    const buttons = $$("#ticket-detail button");
    buttons.forEach((button) => button.disabled = true);
    try {
      await api(path, { method: "POST", body });
      if (path.endsWith("/messages")) messageDrafts.delete(state.currentTicket.ticket_id);
      toast(success);
      await openTicket(state.currentTicket.ticket_id);
    } catch (error) { toast(error.message); }
    finally {
      ticketMutationPending = false;
      buttons.forEach((button) => button.disabled = false);
    }
  }

  async function createTicket(event) {
    event.preventDefault();
    if (event.submitter?.disabled) return;
    clearFormErrors($("#create-form"));
    showSubmitError("create", "");
    const type = $("input[name='ticket-type']:checked").value;
    const body = $("#ticket-body").value.trim();
    let payload = { type, body };
    if (type === "destination") {
      const advertiser = $("#advertiser-select").value;
      if (builder?.ready("create") === false) return;
      const capSelection = builder?.cap("create") || readCap("#cap-input", "cap-mode");
      const missing = [];
      if (!advertiser) missing.push(requiredField($("#advertiser-select"), "рекламодатель"));
      if (!capSelection.cap_mode) {
        missing.push(requiredField($(".cap-mode-fieldset"), "категория CAP"));
      } else if (!capSelection.complete) {
        missing.push(requiredField($("#cap-input"), "CAP"));
      }
      payload.advertiser = advertiser === "__new__" ? { kind: "new", name: $("#new-advertiser").value.trim() } : { kind: "catalog", key: advertiser };
      payload.cap = capSelection.cap;
      payload.cap_mode = capSelection.cap_mode;
      payload.important_comment = $("#important-comment").value.trim();
      if (!payload.advertiser.name && advertiser === "__new__") {
        missing.push(requiredField($("#new-advertiser"), "название рекламодателя"));
      }
      if (isKalisto()) {
        payload.body = "";
        payload.details = kalistoDetails("destination-");
        missing.push(...missingKalistoFields("destination-", payload.details));
      } else {
        payload.mephisto_naming = mephistoNamingPayload("create");
        if (builder?.plan("create")) payload.offer_plan = builder.plan("create");
        missing.push(...missingMephistoNaming("create"));
      }
      if (missing.length) return showRequiredFields(missing);
    }
    const button = event.submitter;
    button.disabled = true;
    createSubmitting = true;
    event.target.inert = true;
    try {
      let result;
      if (type === "destination") {
        watchDestinationForm("create", true);
        await formSaves.create.flush();
        payload.expected_version = formSaves.create.entry.version;
        payload.form_state = captureDestinationForm("create");
        const entry = formSaves.create.entry;
        result = await window.DestinationDrafts.submitWithRecovery(
          () => submitWithRateGuard(`/api/drafts/${entry.draft_id}/submit`, payload, "create"),
          () => api(`/api/drafts/form/${entry.form_id}`, { timeoutMs: 10000 }),
          payload.form_state,
        );
        if (!result) return;
        await formSaves.create.discard();
        formSaves.create = null;
      } else result = await api("/api/tickets", { method: "POST", body: payload });
      resetCreateForm();
      toast(`Тикет #${publicTicketNumber(result)} создан`);
      await openTicket(result.ticket_id);
    } catch (error) {
      if (formSaves.create && Number.isInteger(error.draftVersion)) {
        formSaves.create.entry.version = error.draftVersion;
        formSaves.create.persist().catch(() => {});
      }
      showSubmitError("create", error.message); toast(error.message);
    }
    finally { createSubmitting = false; event.target.inert = false; button.disabled = false; }
  }

  function isKalisto() {
    return state.me?.profile?.key === "kalisto";
  }

  function syncMephistoNaming(context) {
    const draft = context === "draft";
    const prefix = draft ? "draft-mephisto" : "mephisto";
    const typeName = draft ? "draft-ticket-type" : "ticket-type";
    const enabled = state.me?.profile?.key === "mephisto" && $(`input[name='${typeName}']:checked`)?.value === "destination";
    $(`#${prefix}-naming-fields`).classList.toggle("hidden", !enabled);
    $(`#${prefix}-offer-options`).classList.toggle("hidden", !enabled);
    for (const option of ["no-rate", "multigeo"]) $(`#${prefix}-${option}`).disabled = !enabled;
    for (const field of ["source", "approach"]) {
      const radios = $$(`input[name='${prefix}-${field}-choice']`);
      radios.forEach((radio) => radio.disabled = !enabled);
      const custom = radios.some((radio) => radio.checked && radio.value === "custom");
      const input = $(`#${prefix}-${field}-custom`);
      input.disabled = !enabled || !custom;
      input.required = enabled && custom;
    }
  }

  function restoreMephistoNaming(context, values = null) {
    const prefix = context === "draft" ? "draft-mephisto" : "mephisto";
    for (const [field, known] of [["source", ["FB", "ASO"]], ["approach", ["Slots", "Crash"]]]) {
      const value = values?.[field] ?? known[0];
      const mode = known.includes(value) ? value : "custom";
      $$(`input[name='${prefix}-${field}-choice']`).forEach((radio) => radio.checked = radio.value === mode);
      $(`#${prefix}-${field}-custom`).value = mode === "custom" ? value : "";
      state.mephistoNamingManual[context][field] = values?.[`${field}_override`] === true;
    }
    for (const [key, id] of [["no_rate", "no-rate"], ["multigeo", "multigeo"]]) {
      $(`#${prefix}-${id}`).checked = values?.[key] === true;
    }
    syncMephistoNaming(context);
  }

  function mephistoNamingPayload(context) {
    const prefix = context === "draft" ? "draft-mephisto" : "mephisto";
    const result = {};
    for (const [field, fallback] of [["source", "FB"], ["approach", "Slots"]]) {
      const mode = $(`input[name='${prefix}-${field}-choice']:checked`)?.value || fallback;
      result[field] = mode === "custom" ? $(`#${prefix}-${field}-custom`).value.trim() : mode;
      result[`${field}_override`] = state.mephistoNamingManual[context][field];
    }
    result.no_rate = $(`#${prefix}-no-rate`).checked === true;
    result.multigeo = $(`#${prefix}-multigeo`).checked === true;
    return result;
  }

  function missingMephistoNaming(context) {
    const prefix = context === "draft" ? "draft-mephisto" : "mephisto";
    const values = mephistoNamingPayload(context);
    return [["source", "свой источник"], ["approach", "свой подход"]]
      .filter(([field]) => !values[field])
      .map(([field, label]) => requiredField($(`#${prefix}-${field}-custom`), label));
  }

  function showSubmitError(context, message) {
    const node = $(context === "draft" ? "#draft-submit-error" : "#create-submit-error");
    node.textContent = message || "";
    node.classList.toggle("hidden", !message);
  }

  function buildKalistoNaming(context) {
    const draft = context === "draft";
    const prefix = draft ? "draft-" : "destination-";
    const advertiserSelect = $(draft ? "#draft-advertiser-select" : "#advertiser-select");
    const newAdvertiser = $(draft ? "#draft-new-advertiser" : "#new-advertiser");
    const advertiser = advertiserSelect.value === "__new__"
      ? newAdvertiser.value.trim()
      : advertiserSelect.value
        ? (advertiserSelect.selectedOptions[0]?.textContent || "").trim()
        : "";
    const offer = $(`#${prefix}offer`).value.trim();
    const platform = $(`#${prefix}platform`).value.trim();
    const geo = $(`#${prefix}geo`).value.trim();
    const approach = $(`#${prefix}approach`).value.trim();
    const rate = $(`#${prefix}rate`).value.trim();
    const currency = $(`#${prefix}currency`).value.trim();
    const capSelection = readCap(
      draft ? "#draft-cap" : "#cap-input",
      draft ? "draft-cap-mode" : "cap-mode",
    );
    const offerPlatform = offer || platform
      ? `${offer}${platform ? ` [${platform}]` : ""}`.trim()
      : "";
    const cap = capSelection.complete
      ? (capSelection.cap === "uncap" ? "unlim" : String(capSelection.cap))
      : "";
    const rateWithCurrency = [rate, currency].filter(Boolean).join(" ");
    return [advertiser, offerPlatform, geo, approach, cap, rateWithCurrency]
      .filter(Boolean)
      .join(" | ");
  }

  function syncAutoNaming(context) {
    const draft = context === "draft";
    const input = $(draft ? "#draft-naming" : "#destination-naming");
    const reset = $(draft ? "#draft-naming-reset" : "#destination-naming-reset");
    if (!state.namingManual[context]) input.value = buildKalistoNaming(context);
    reset.classList.toggle("hidden", !state.namingManual[context]);
    updateLandingPreviews(draft ? "draft-" : "destination-");
  }

  function deserializeLandingRows(raw) {
    const lines = raw.replaceAll("\r\n", "\n").split("\n").filter((line) => line.trim());
    return lines.length ? lines.map((line) => {
      // Tab separation also preserves unfinished label/URL fields in saved drafts.
      if (line.includes("\t")) { const [label, ...url] = line.split("\t"); return { label, url: url.join("\t") }; }
      const match = line.trim().match(/^(.*?)(https?:\/\/\S+)$/i);
      return match ? { label: match[1].trim().replace(/\s+[-–—]$|:$/, "").trim(), url: match[2] } : { label: "", url: line.trim() };
    }) : [{ label: "", url: "" }];
  }

  function serializeLandingRows(rows) {
    return rows.map(({ label, url }) => label.trim() ? `${label.trim()}\t${url.trim()}` : url.trim()).join("\n");
  }

  function landingRowValues(prefix) {
    return [...$(`#${prefix}landing-rows`).querySelectorAll(".landing-row")].map((row) => ({
      label: row.querySelector("[data-landing-label]").value,
      url: row.querySelector("[data-landing-url]").value,
    }));
  }

  function updateLandingPreviews(prefix) {
    const container = $(`#${prefix}landing-rows`);
    if (!container?.querySelectorAll) return;
    const naming = $(`#${prefix}naming`).value.trim();
    container.querySelectorAll(".landing-row").forEach((row) => {
      const label = row.querySelector("[data-landing-label]").value.trim();
      const preview = row.querySelector("[data-landing-preview]");
      preview.textContent = naming ? `${naming}${label ? ` | ${label}` : ""}` : "Заполните поля нейминга выше";
    });
  }

  function renderLandingRows(prefix, rows = deserializeLandingRows($(`#${prefix}landing`).value)) {
    const container = $(`#${prefix}landing-rows`);
    container.innerHTML = rows.map((item, index) => `<div class="landing-row">
      <input data-landing-label aria-label="Метка ленда ${index + 1}" placeholder="Метка" maxlength="512" value="${escapeAttr(item.label)}">
      <input data-landing-url aria-label="Ссылка ленда ${index + 1}" placeholder="https://…" inputmode="url" autocapitalize="off" spellcheck="false" maxlength="16384" value="${escapeAttr(item.url)}">
      <button type="button" data-landing-remove class="landing-remove" aria-label="Удалить ленд ${index + 1}" ${rows.length === 1 ? "disabled" : ""}>×</button>
      <small class="landing-preview" data-landing-preview></small>
    </div>`).join("");
    container.querySelectorAll(".landing-row").forEach((row, index) => {
      row.querySelector("[data-landing-remove]").addEventListener("click", () => {
        const next = landingRowValues(prefix); next.splice(index, 1); renderLandingRows(prefix, next);
      });
      row.querySelectorAll("input").forEach((input) => input.addEventListener("input", () => {
        $(`#${prefix}landing`).value = serializeLandingRows(landingRowValues(prefix));
        updateLandingPreviews(prefix);
      }));
    });
    $(`#${prefix}landing`).value = serializeLandingRows(rows);
    $(`#${prefix}landing-add`).disabled = rows.length >= 20;
    updateLandingPreviews(prefix);
  }

  function missingLandingFields(prefix) {
    const rows = [...$(`#${prefix}landing-rows`).querySelectorAll(".landing-row")];
    return rows.flatMap((row, index) => {
      const missing = [];
      const label = row.querySelector("[data-landing-label]");
      const url = row.querySelector("[data-landing-url]");
      if (!url.value.trim()) missing.push(requiredField(url, `ссылка ленда ${index + 1}`));
      if (rows.length > 1 && !label.value.trim()) missing.push(requiredField(label, `метка ленда ${index + 1}`));
      return missing;
    });
  }

  function markNamingManual(context) {
    const input = $(context === "draft" ? "#draft-naming" : "#destination-naming");
    state.namingManual[context] = input.value.trim() !== buildKalistoNaming(context);
    syncAutoNaming(context);
  }

  function resetAutoNaming(context) {
    state.namingManual[context] = false;
    syncAutoNaming(context);
  }

  function kalistoDetails(prefix) {
    const value = (name) => $(`#${prefix}${name}`).value.trim();
    const details = {
      naming: value("naming"),
      offer_name: value("offer"),
      platform: value("platform"),
      approach: value("approach"),
      geo: value("geo"),
      rate: Number(value("rate")),
      currency: value("currency"),
      landing_url: value("landing"),
      clickid_subid: value("clickid"),
      additional: value("additional"),
    };
    return details;
  }

  function missingKalistoFields(prefix, details) {
    return [
      [requiredField($(`#${prefix}naming`), "нейминг"), !details.naming],
      [requiredField($(`#${prefix}offer`), "оффер"), !details.offer_name],
      [requiredField($(`#${prefix}platform`), "платформа"), !details.platform],
      [requiredField($(`#${prefix}geo`), "GEO"), !details.geo],
      [requiredField($(`#${prefix}approach`), "подход"), !details.approach],
      [requiredField($(`#${prefix}rate`), "ставка"), !Number.isFinite(details.rate) || details.rate <= 0],
      [requiredField($(`#${prefix}currency`), "валюта"), !details.currency],
    ].filter(([, missing]) => missing).map(([field]) => field).concat(missingLandingFields(prefix));
  }

  async function openDraftInspection() {
    if (!state.me?.capabilities.inspect_drafts || !draftInspector) return;
    if (needsCreateSave()) return leaveCreation(openDraftInspection);
    draftInspector.open();
  }

  async function submitWithRateGuard(path, payload, context) {
    const handled = new Set();
    while (true) {
      if (payload.form_state && formSaves[context]) await formSaves[context].rememberSubmission(payload.form_state);
      try { return await api(path, {method: "POST", body: payload}); }
      catch (error) {
        const rate = error.code === "rate_confirmation_required";
        const geo = error.code === "multigeo_confirmation_required";
        if ((!rate && !geo) || !window.CreationDiagnostics || handled.has(error.code)) throw error;
        handled.add(error.code);
        const choice = rate
          ? await window.CreationDiagnostics.confirmRate(error.rateCandidates || [])
          : await window.CreationDiagnostics.confirmGeo(error.geoCandidates || []);
        if (!["include", "omit"].includes(choice)) return null;
        const option = rate ? "no_rate" : "multigeo";
        const confirmation = rate ? "rate_omission_confirmed" : "multigeo_confirmed";
        payload[confirmation] = choice === "omit";
        if (payload.form_state) payload.form_state[confirmation] = choice === "omit";
        if (choice === "include") {
          payload.mephisto_naming[option] = false;
          if (payload.form_state) payload.form_state[option] = false;
          const prefix = context === "draft" ? "draft-mephisto" : "mephisto";
          $(`#${prefix}-${rate ? "no-rate" : "multigeo"}`).checked = false;
          if (payload.offer_plan) {
            builder?.invalidate(context);
            toast("Разберите оффер заново с обновлёнными настройками.");
            return null;
          }
        }
      }
    }
  }

  async function loadCreationSettings(ticketId) {
    if (!state.me?.capabilities.inspect_drafts || !window.CreationDiagnostics) return;
    const target = $("#ticket-creation-settings");
    if (!target) return;
    target.innerHTML = '<p role="status">Загрузка настроек создания…</p>';
    try {
      const result = await api(`/api/tickets/${ticketId}/creation-settings`);
      if (state.currentTicket?.ticket_id !== ticketId || target !== $("#ticket-creation-settings")) return;
      const note = result.source === "partial_history" ? "Для старого тикета сохранилась только часть настроек." : result.source === "submitted_draft" ? "Настройки восстановлены из отправленного черновика." : "Снимок настроек на момент создания тикета.";
      target.innerHTML = `<details><summary>Настройки при создании</summary><p class="muted">${note}</p>${window.CreationDiagnostics.settingsMarkup(result.profile_key, result.values, escapeHtml)}</details>`;
    } catch (error) {
      if (target !== $("#ticket-creation-settings")) return;
      target.innerHTML = `<p role="alert">${escapeHtml(error.message)}</p><button type="button" id="creation-settings-retry">Повторить</button>`;
      $("#creation-settings-retry").addEventListener("click", () => loadCreationSettings(ticketId));
    }
  }

  async function loadDrafts() {
    const panel = $("#drafts-panel");
    const list = $("#draft-list");
    try {
      const drafts = await api("/api/drafts");
      panel.classList.toggle("hidden", !drafts.length);
      $("#draft-count").textContent = drafts.length ? String(drafts.length) : "";
      list.innerHTML = drafts.map((draft) => `<button class="draft-card" data-draft-id="${draft.draft_id}"><strong>${escapeHtml(draft.source_preview)}</strong><span>${escapeHtml(draft.client_comment || "Без комментария")} · ${formatDate(draft.updated_at)}</span></button>`).join("");
      $$("[data-draft-id]").forEach((button) => button.addEventListener("click", () => openDraft(Number(button.dataset.draftId))));
    } catch (error) {
      panel.classList.remove("hidden");
      list.innerHTML = `<div class="empty">${escapeHtml(error.message)}</div>`;
    }
  }

  function captureDestinationForm(context) {
    const draft = context === "draft";
    const prefix = draft ? "draft-" : "destination-";
    const mephisto = draft ? "draft-mephisto" : "mephisto";
    const value = selector => $(selector).value;
    const result = {
      ...(builder?.snapshot(context) ? {offer_workspace:builder.snapshot(context)} : {}),
      body: value(draft ? "#draft-body" : "#ticket-body"),
      client_comment: draft ? value("#draft-comment") : "",
      advertiser: value(draft ? "#draft-advertiser-select" : "#advertiser-select"),
      advertiser_search: value(draft ? "#draft-advertiser-search" : "#advertiser-search"),
      new_advertiser: value(draft ? "#draft-new-advertiser" : "#new-advertiser"),
      cap: value(draft ? "#draft-cap" : "#cap-input"),
      cap_mode: $(`input[name='${draft ? "draft-cap-mode" : "cap-mode"}']:checked`)?.value || "lifetime",
      important_comment: value(draft ? "#draft-important-comment" : "#important-comment"),
      naming_manual: state.namingManual[context], landings: landingRowValues(prefix),
    };
    for (const field of ["offer", "platform", "geo", "approach", "rate", "currency", "naming", "clickid", "additional"]) result[field] = value(`#${prefix}${field}`);
    for (const field of ["source", "approach"]) {
      result[`${field}_choice`] = $(`input[name='${mephisto}-${field}-choice']:checked`)?.value || (field === "source" ? "FB" : "Slots");
      result[`${field}_custom`] = value(`#${mephisto}-${field}-custom`);
      result[`${field}_override`] = state.mephistoNamingManual[context][field];
    }
    result.advertiser_name = $(draft ? "#draft-advertiser-select" : "#advertiser-select").selectedOptions?.[0]?.textContent?.trim() || "";
    result.no_rate = $(`#${mephisto}-no-rate`).checked === true;
    result.multigeo = $(`#${mephisto}-multigeo`).checked === true;
    return result;
  }

  function formHasData(form) {
    if (form.offer_workspace) return true;
    return ["body", "client_comment", "advertiser", "new_advertiser", "cap", "important_comment", "offer", "platform", "geo", "approach", "rate", "currency", "naming", "clickid", "additional", "source_custom", "approach_custom"]
      .some(key => Boolean(form[key]?.trim()))
      || form.cap_mode !== "lifetime" || form.source_choice !== "FB" || form.approach_choice !== "Slots"
      || form.source_override || form.approach_override || form.naming_manual || form.no_rate || form.multigeo
      || form.landings.some(row => row.label.trim() || row.url.trim());
  }

  function formScope() {
    const identity = state.sessionContext || state.me.session_context;
    if (!identity) throw friendlyError(401, "Заново откройте Mini App из Telegram.");
    return `${state.me.profile.key}:${identity}`;
  }

  function makeFormSave(context, entry = null) {
    const scope = formScope();
    const id = crypto.randomUUID();
    entry ||= { key: `${scope}:${id}`, scope, form_id: context === "create" ? id : state.currentDraft.form_id,
      draft_id: context === "draft" ? state.currentDraft.draft_id : null,
      version: context === "draft" ? state.currentDraft.version : 0, latest: null, saved: null, inflight: null };
    return new window.DestinationDrafts.FormAutosave({ entry,
      store: window.DestinationDrafts.store, remove: window.DestinationDrafts.remove,
      read: record => api(record.form_id ? `/api/drafts/form/${record.form_id}` : `/api/drafts/${record.draft_id}`, {timeoutMs: 10000}),
      write: async (record, pending) => {
        const path = record.form_id ? "/api/drafts/form" : `/api/drafts/${record.draft_id}/form`;
        const draft = await window.DestinationDrafts.saveWithRecovery(
          () => api(path, { method: "POST", body: { ...pending, ...(record.form_id ? { form_id: record.form_id } : {}) }, timeoutMs: 20000, keepalive: true }),
          () => api(record.form_id ? `/api/drafts/form/${record.form_id}` : `/api/drafts/${record.draft_id}`, { timeoutMs: 10000 }),
          pending,
        );
        if (context === "draft" && state.currentDraft?.draft_id === draft.draft_id) state.currentDraft.version = draft.version;
        return draft;
      },
      changed: (status, error) => {
        if (status === "saved" && context === "draft" && state.currentDraft?.draft_id === entry.draft_id) state.currentDraft.version = entry.version;
        const node = $(context === "create" ? "#create-draft-status" : "#draft-autosave-status");
        if (node) node.textContent = ({saving: "Сохраняем черновик…", saved: "Черновик сохранён", error: "Не удалось подтвердить сохранение. Данные остаются в форме.", "local-error": "Локальная копия недоступна. Сохраняем на сервере.", conflict: "Сохранённая версия черновика отличается от серверной. Данные остались в форме."})[status] || "";
        if (status === "conflict" && context === "draft") showDraftConflict(error?.status === 404);
      },
    });
  }

  function watchDestinationForm(context, force = false) {
    if (!state.me || state.me.capabilities.create_destination === false) return;
    const draft = context === "draft";
    if (draft && (!state.currentDraft || draftMutationPending)) return;
    if (draft && draftConflict) {
      if (formSaves.draft) {
        formSaves.draft.entry.latest = captureDestinationForm("draft");
        formSaves.draft.persist().catch(() => {});
      }
      return;
    }
    if (!draft && (state.page !== "create" || (createSubmitting && !force))) return;
    if ($(`input[name='${draft ? "draft-ticket-type" : "ticket-type"}']:checked`)?.value !== "destination") return;
    const snapshot = captureDestinationForm(context);
    if (!formSaves[context] && !formHasData(snapshot)) return;
    formSaves[context] ||= makeFormSave(context);
    formSaves[context].update(snapshot);
  }

  function needsCreateSave() {
    if (createSubmitting || state.page !== "create" || state.me?.capabilities.create_destination === false) return false;
    return Boolean(formSaves.create) || ($("input[name='ticket-type']:checked")?.value === "destination" && formHasData(captureDestinationForm("create")));
  }

  function resetCreateForm() {
    builder?.reset("create");
    $("#create-form").reset();
    renderLandingRows("destination-", [{ label: "", url: "" }]);
    state.namingManual.create = false;
    state.mephistoNamingManual.create = { source: false, approach: false };
    $("#advertiser-select").value = "";
    $("#destination-clickid").value = "";
    $("#destination-additional").value = "";
    $("#new-advertiser").classList.add("hidden");
    $("#create-draft-status").textContent = "";
    clearFormErrors($("#create-form")); showSubmitError("create", "");
    toggleCreateType();
  }

  async function leaveCreation(next) {
    if (!needsCreateSave()) return next();
    if (createExitPending) return createExitPending;
    const form = $("#create-form");
    form.inert = true;
    watchDestinationForm("create");
    createExitPending = (async () => {
      try {
        await formSaves.create.detach();
        formSaves.create = null;
        resetCreateForm();
        toast("Форма сохранена в черновиках");
        await loadDrafts();
        return next();
      } catch (error) { showSubmitError("create", error.message || "Не удалось сохранить черновик. Данные остались в форме."); return false; }
      finally { form.inert = false; createExitPending = null; }
    })();
    return createExitPending;
  }

  function restoreDestinationForm(context, form) {
    const draft = context === "draft";
    const prefix = draft ? "draft-" : "destination-";
    const mephisto = draft ? "draft-mephisto" : "mephisto";
    $(draft ? "#draft-body" : "#ticket-body").value = form.body;
    if (draft) $("#draft-comment").value = form.client_comment;
    const select = $(draft ? "#draft-advertiser-select" : "#advertiser-select");
    if (form.advertiser && ![...select.options].some(option => option.value === form.advertiser)) select.add(new Option(form.advertiser, form.advertiser));
    select.value = form.advertiser;
    $(draft ? "#draft-advertiser-search" : "#advertiser-search").value = form.advertiser_search;
    const newAdvertiser = $(draft ? "#draft-new-advertiser" : "#new-advertiser");
    newAdvertiser.value = form.new_advertiser;
    newAdvertiser.classList.toggle("hidden", form.advertiser !== "__new__");
    $(draft ? "#draft-cap" : "#cap-input").value = form.cap;
    setCapMode(draft ? "draft-cap-mode" : "cap-mode", form.cap_mode);
    $(draft ? "#draft-important-comment" : "#important-comment").value = form.important_comment;
    for (const field of ["offer", "platform", "geo", "approach", "rate", "currency", "naming", "clickid", "additional"]) $(`#${prefix}${field}`).value = form[field];
    state.namingManual[context] = form.naming_manual;
    renderLandingRows(prefix, form.landings.length ? form.landings : [{label: "", url: ""}]);
    for (const field of ["source", "approach"]) {
      $$(`input[name='${mephisto}-${field}-choice']`).forEach(radio => radio.checked = radio.value === form[`${field}_choice`]);
      $(`#${mephisto}-${field}-custom`).value = form[`${field}_custom`];
      state.mephistoNamingManual[context][field] = form[`${field}_override`];
    }
    $(`#${mephisto}-no-rate`).checked = form.no_rate === true;
    $(`#${mephisto}-multigeo`).checked = form.multigeo === true;
    syncMephistoNaming(context);
    syncCapInput(draft ? "#draft-cap" : "#cap-input", draft ? "draft-cap-mode" : "cap-mode");
    $(draft ? "#draft-naming-reset" : "#destination-naming-reset").classList.toggle("hidden", !form.naming_manual);
    builder?.restore(context,form);
  }

  async function recoverFormDrafts() {
    if (state.me?.capabilities.offer_drafts === false || !window.DestinationDrafts) return;
    const list = $("#draft-recovery-list");
    list.replaceChildren();
    let entries;
    try { entries = await window.DestinationDrafts.list(formScope()); } catch (_) { return; }
    for (const entry of entries) {
      if (Object.values(formSaves).some(save => save?.entry.key === entry.key)) continue;
      const save = makeFormSave("recovery", entry);
      try { await save.detach(); }
      catch (error) {
        const button = document.createElement("button");
        button.type = "button"; button.className = "secondary-button";
        button.textContent = "Несохранённая копия Destination — открыть";
        button.addEventListener("click", async () => {
          if (!entry.draft_id) {
            try { await save.detach(); button.remove(); await loadDrafts(); }
            catch (retryError) { toast(retryError.message || "Нет связи с сервером. Копия сохранена на этом устройстве."); }
          } else await openDraft(entry.draft_id, entry);
        });
        list.append(button);
      }
    }
  }

  async function openDraft(draftId, localEntry = null) {
    if (needsCreateSave()) return leaveCreation(() => openDraft(draftId, localEntry));
    if ($("#draft-dialog").open && !(await closeDraft())) return;
    const request = ++draftRequest;
    let serverConfirmed = true;
    try {
      const draft = await api(`/api/drafts/${draftId}`).catch(error => {
        if (!localEntry) throw error;
        serverConfirmed = false;
        return { draft_id: Number(draftId), version: localEntry.version, ticket_type: "destination", edited_body: "", form_id: localEntry.form_id };
      });
      if (request !== draftRequest) return;
      state.currentDraft = draft;
      builder?.reset("draft");
      clearDraftDeletion();
      $("#draft-title").textContent = `Черновик #${draft.draft_id}`;
      $("#draft-comment").value = draft.client_comment || "";
      $("#draft-important-comment").value = draft.important_comment || "";
      $("#draft-body").value = draft.edited_body;
      $$("input[name='draft-ticket-type']").forEach((input) => {
        input.checked = input.value === draft.ticket_type;
      });
      setCapMode("draft-cap-mode", draft.cap_mode || (draft.cap === "uncap" ? "unlim" : "lifetime"));
      $("#draft-cap").value = typeof draft.cap === "number" ? String(draft.cap) : "";
      syncCapInput("#draft-cap", "draft-cap-mode");
      $("#draft-advertiser-search").value = "";
      await loadDraftAdvertisers(true);
      if (request !== draftRequest) return;
      if (draft.advertiser_kind === "catalog" && draft.advertiser_key) {
        const select = $("#draft-advertiser-select");
        if (![...select.options].some((option) => option.value === draft.advertiser_key)) {
          select.add(new Option(draft.advertiser_key, draft.advertiser_key), 1);
        }
        select.value = draft.advertiser_key;
      } else if (draft.advertiser_kind === "new") {
        $("#draft-advertiser-select").value = "__new__";
        $("#draft-new-advertiser").value = draft.advertiser_name || "";
      }
      $("#draft-new-advertiser").classList.toggle("hidden", $("#draft-advertiser-select").value !== "__new__");
      const details = draft.details || {};
      $("#draft-offer").value = details.offer_name || "";
      $("#draft-platform").value = details.platform || "";
      $("#draft-naming").value = details.naming || "";
      $("#draft-geo").value = details.geo || "";
      $("#draft-approach").value = details.approach || "";
      $("#draft-rate").value = details.rate || "";
      $("#draft-currency").value = details.currency || "";
      $("#draft-landing").value = details.landing_url || "";
      renderLandingRows("draft-");
      $("#draft-clickid").value = details.clickid_subid || "";
      $("#draft-additional").value = details.additional || "";
      state.namingManual.draft = Boolean(
        details.naming && details.naming !== buildKalistoNaming("draft")
      );
      syncAutoNaming("draft");
      restoreMephistoNaming("draft", draft.mephisto_naming);
      showSubmitError("draft", "");
      draftConflict = false;
      $("#draft-conflict").classList.add("hidden");
      setDraftButtons(false);
      toggleDraftType();
      const savedForm = localEntry?.latest || draft.form_state;
      if (savedForm) {
        $("input[name='draft-ticket-type'][value='destination']").checked = true;
        toggleDraftType();
        restoreDestinationForm("draft", savedForm);
      }
      if (draft.form_id) $("input[name='draft-ticket-type'][value='general']").disabled = true;
      else $("input[name='draft-ticket-type'][value='general']").disabled = false;
      if (localEntry) {
        const reconciled = serverConfirmed && window.DestinationDrafts.reconcileFormEntry(localEntry, draft);
        state.currentDraft.version = localEntry.version;
        formSaves.draft = makeFormSave("draft", localEntry);
        if (reconciled) {
          formSaves.draft.persist().catch(() => {});
        } else showDraftConflict();
      } else if (savedForm) {
        formSaves.draft = makeFormSave("draft");
        formSaves.draft.entry.latest = savedForm;
        formSaves.draft.entry.saved = savedForm;
      }
      if (!$("#draft-dialog").open) $("#draft-dialog").showModal();
    } catch (error) { toast(error.message); }
  }

  async function closeDraft(options = {}) {
    if (draftExitPending) return draftExitPending;
    draftExitPending = performCloseDraft(options);
    try { return await draftExitPending; } finally { draftExitPending = null; }
  }

  async function performCloseDraft({ skipSave = false } = {}) {
    if (!skipSave && draftMutationPending) return false;
    if (!skipSave && state.currentDraft && $("input[name='draft-ticket-type']:checked")?.value === "destination") {
      if (draftConflict) {
        try {
          if (!formSaves.draft) return false;
          formSaves.draft.entry.latest = captureDestinationForm("draft");
          await formSaves.draft.persist();
          formSaves.draft.stopped = true;
          formSaves.draft = null;
          toast("Изменения сохранены локально. Копия доступна в черновиках на этом устройстве.");
        } catch (_) { toast("Не удалось сохранить локальную копию. Скопируйте изменения перед выходом."); return false; }
      }
      $("#draft-form").inert = true;
      try {
        if (!draftConflict) watchDestinationForm("draft");
        await formSaves.draft?.detach();
        formSaves.draft = null;
      } catch (error) { toast(error.message || "Не удалось сохранить. Данные остались в форме."); return false; }
      finally { $("#draft-form").inert = false; }
    }
    draftRequest += 1;
    clearDraftDeletion();
    $("#draft-dialog").close();
    builder?.reset("draft");
    state.currentDraft = null;
    state.namingManual.draft = false;
    state.mephistoNamingManual.draft = { source: false, approach: false };
    loadDrafts();
    recoverFormDrafts();
    return true;
  }

  function missingDraftSubmitFields() {
    const missing = [];
    const type = $("input[name='draft-ticket-type']:checked")?.value || null;
    if (!$("#draft-body").value.trim() && !(type === "destination" && isKalisto())) missing.push(requiredField($("#draft-body"), "текст заявки"));
    if (!type) missing.push(requiredField($(".draft-type-switch"), "тип задачи"));
    if (type !== "destination") return missing;
    if (!isKalisto()) missing.push(...missingMephistoNaming("draft"));
    const advertiser = $("#draft-advertiser-select").value;
    if (!advertiser) missing.push(requiredField($("#draft-advertiser-select"), "рекламодатель"));
    if (advertiser === "__new__" && !$("#draft-new-advertiser").value.trim()) {
      missing.push(requiredField($("#draft-new-advertiser"), "название рекламодателя"));
    }
    const capSelection = builder?.cap("draft") || readCap("#draft-cap", "draft-cap-mode");
    if (!capSelection.cap_mode) {
      missing.push(requiredField($("#draft-cap-fields .cap-mode-fieldset"), "категория CAP"));
    } else if (!capSelection.complete) {
      missing.push(requiredField($("#draft-cap"), "CAP"));
    }
    if (isKalisto()) {
      missing.push(...missingKalistoFields("draft-", kalistoDetails("draft-")));
    }
    return missing;
  }

  function draftPayload(requireComplete) {
    const type = $("input[name='draft-ticket-type']:checked")?.value || null;
    const body = $("#draft-body").value.trim();
    const clientComment = $("#draft-comment").value.trim();
    if (!body && !(type === "destination" && isKalisto())) throw friendlyError(422, "Укажите текст заявки");
    if (requireComplete && !type) throw friendlyError(422, "Выберите тип задачи");
    if (type !== "destination") {
      return { type, body, client_comment: clientComment, expected_version: state.currentDraft?.version };
    }
    const selected = $("#draft-advertiser-select").value;
    const capSelection = builder?.cap("draft") || readCap("#draft-cap", "draft-cap-mode");
    let advertiser = null;
    if (selected === "__new__") {
      const name = $("#draft-new-advertiser").value.trim();
      if (name) advertiser = { kind: "new", name };
    } else if (selected) {
      advertiser = { kind: "catalog", key: selected };
    }
    const payload = {
      expected_version: state.currentDraft?.version,
      type,
      advertiser,
      cap: capSelection.cap,
      cap_mode: capSelection.cap_mode,
      body,
      client_comment: clientComment,
      important_comment: $("#draft-important-comment").value.trim(),
      form_state: captureDestinationForm("draft"),
    };
    if (requireComplete && !payload.advertiser) throw friendlyError(422, "Выберите рекламодателя");
    if (requireComplete && !capSelection.complete) throw friendlyError(422, "Укажите CAP и его категорию");
    if (isKalisto()) {
      const text = (id) => $(id).value.trim();
      const rate = Number(text("#draft-rate"));
      payload.details = {
        naming: text("#draft-naming") || null,
        offer_name: text("#draft-offer") || null,
        platform: text("#draft-platform") || null,
        approach: text("#draft-approach") || null,
        geo: text("#draft-geo") || null,
        rate: rate || null,
        currency: text("#draft-currency") || null,
        landing_url: $("#draft-landing").value || null,
        clickid_subid: text("#draft-clickid"),
        additional: text("#draft-additional"),
      };
      if (requireComplete && (!payload.details.naming || !payload.details.offer_name || !payload.details.platform || !payload.details.approach || !payload.details.geo || !payload.details.rate || !payload.details.currency || !payload.details.landing_url)) {
        throw friendlyError(422, "Заполните обязательные поля");
      }
    } else {
      payload.mephisto_naming = mephistoNamingPayload("draft");
      if (requireComplete && builder?.plan("draft")) payload.offer_plan = builder.plan("draft");
    }
    return payload;
  }

  async function loadImportantComments() {
    if (state.me.capabilities.create_destination === false) return;
    try {
      state.importantComments = await api("/api/destination-comments");
    } catch (_) {
      state.importantComments = [];
    }
    renderImportantCommentHistory("#important-comment-history");
    renderImportantCommentHistory("#draft-important-comment-history");
  }

  function renderImportantCommentHistory(selector) {
    const select = $(selector);
    select.classList.toggle("hidden", !state.importantComments.length);
    select.innerHTML = '<option value="">Использовать прежний комментарий…</option>'
      + state.importantComments.map((comment) => `<option value="${escapeAttr(comment)}">${escapeHtml(comment)}</option>`).join("");
  }

  function useImportantComment(event, targetSelector) {
    if (!event.target.value) return;
    $(targetSelector).value = event.target.value;
    event.target.value = "";
    $(targetSelector).focus();
    watchDestinationForm(targetSelector === "#important-comment" ? "create" : "draft");
  }

  async function saveCurrentDraft() {
    if (!state.currentDraft || draftMutationPending || draftConflict || draftDeleteTarget !== null) return;
    if ($("input[name='draft-ticket-type']:checked")?.value === "destination") {
      watchDestinationForm("draft");
      try { await formSaves.draft?.flush(); toast("Черновик сохранён"); await loadDrafts(); }
      catch (error) { toast(error.message); }
      return;
    }
    const id = state.currentDraft.draft_id;
    draftMutationPending = true; setDraftButtons(true);
    try {
      const draft = await api(`/api/drafts/${state.currentDraft.draft_id}/save`, { method: "POST", body: draftPayload(false) });
      if (state.currentDraft?.draft_id === id) state.currentDraft = draft;
      toast("Черновик сохранён");
      await loadDrafts();
    } catch (error) { if (error.code === "draft_conflict") showDraftConflict(); toast(error.message); }
    finally { draftMutationPending = false; setDraftButtons(draftConflict); }
  }

  async function submitCurrentDraft() {
    if (!state.currentDraft || draftMutationPending || draftConflict || draftDeleteTarget !== null) return;
    const draftId = state.currentDraft.draft_id;
    clearFormErrors($("#draft-form"));
    showSubmitError("draft", "");
    if (builder?.ready("draft") === false) return;
    const missing = missingDraftSubmitFields();
    if (missing.length) return showRequiredFields(missing);
    const button = $("#draft-submit");
    $("#draft-form").inert = true;
    try {
      watchDestinationForm("draft");
      await formSaves.draft?.flush();
    } catch (error) { $("#draft-form").inert = false; toast(error.message); return; }
    draftMutationPending = true; setDraftButtons(true);
    try {
      const result = await submitWithRateGuard(`/api/drafts/${state.currentDraft.draft_id}/submit`, draftPayload(true), "draft");
      if (!result) return;
      if (state.currentDraft?.draft_id !== draftId) return;
      await formSaves.draft?.discard(); formSaves.draft = null;
      await closeDraft({ skipSave: true });
      toast(`Тикет #${publicTicketNumber(result)} создан`);
      await openTicket(result.ticket_id);
    } catch (error) {
      if (state.currentDraft?.draft_id === draftId && Number.isInteger(error.draftVersion)) {
        state.currentDraft.version = error.draftVersion;
        if (formSaves.draft) { formSaves.draft.entry.version = error.draftVersion; formSaves.draft.persist().catch(() => {}); }
      }
      if (error.code === "draft_conflict") showDraftConflict();
      showSubmitError("draft", error.message); toast(error.message);
    }
    finally { draftMutationPending = false; $("#draft-form").inert = false; setDraftButtons(draftConflict); }
  }

  function requestDraftDeletion() {
    if (!state.currentDraft || draftMutationPending || draftConflict || draftDeleteTarget !== null) return;
    draftDeleteTarget = state.currentDraft.draft_id;
    $("#draft-delete-confirmation").classList.remove("hidden");
    setDraftButtons(true);
    $("#draft-delete-cancel").focus();
  }

  function clearDraftDeletion() {
    draftDeleteTarget = null;
    $("#draft-delete-confirmation").classList.add("hidden");
    setDraftButtons(draftMutationPending || draftConflict);
  }

  function cancelDraftDeletion() {
    if (draftMutationPending) return;
    clearDraftDeletion();
    if ($("#draft-dialog").open) $("#draft-delete").focus();
  }

  async function deleteCurrentDraft() {
    if (!state.currentDraft || draftMutationPending || draftConflict || draftDeleteTarget !== state.currentDraft.draft_id) return;
    const id = draftDeleteTarget;
    draftMutationPending = true; setDraftButtons(true);
    try {
      await formSaves.draft?.flush();
      if (state.currentDraft?.draft_id !== id) return;
      await api(`/api/drafts/${id}`, { method: "DELETE", body: { expected_version: state.currentDraft.version } });
      if (state.currentDraft?.draft_id !== id) return;
      await formSaves.draft?.discard(); formSaves.draft = null;
      await closeDraft({ skipSave: true });
      toast("Черновик удалён");
      await loadDrafts();
    } catch (error) { if (error.code === "draft_conflict") showDraftConflict(); toast(error.message); }
    finally { draftMutationPending = false; clearDraftDeletion(); }
  }

  function setDraftButtons(disabled) {
    for (const name of ["save", "submit", "delete"]) $("#draft-"+name).disabled = disabled || draftDeleteTarget !== null;
    $("#draft-delete-confirm").disabled = draftMutationPending || draftConflict;
    $("#draft-delete-cancel").disabled = draftMutationPending;
  }

  function showDraftConflict(unavailable = false) {
    draftConflict = true;
    if (state.currentDraft && window.DestinationDrafts) {
      formSaves.draft ||= makeFormSave("draft");
      formSaves.draft.entry.blocked = true;
      formSaves.draft.entry.latest = captureDestinationForm("draft");
      formSaves.draft.persist().catch(() => {});
    }
    $("#draft-conflict").classList.remove("hidden");
    $("#draft-conflict-message").textContent = unavailable
      ? "Черновик уже отправлен или недоступен. Ваш текст остался в форме."
      : "Сохранённая версия черновика отличается от серверной. Ваш текст остался в форме. Скопируйте нужные изменения перед загрузкой актуальной версии.";
    $("#draft-reload").classList.toggle("hidden", unavailable);
    setDraftButtons(true);
  }

  async function loadDraftAdvertisers(reset = true) {
    const request = ++state.draftAdvertiserRequest;
    state.draftAdvertiserLoading = true;
    const select = $("#draft-advertiser-select");
    const query = $("#draft-advertiser-search").value.trim();
    if (reset && !state.draftAdvertisers.length) {
      select.innerHTML = '<option value="">Загрузка…</option>';
    }
    try {
      const items = await matchingAdvertisers(query);
      if (request !== state.draftAdvertiserRequest || query !== $("#draft-advertiser-search").value.trim()) return;
      const previous = select.value;
      if (reset) state.draftAdvertisers = [];
      const known = new Set(state.draftAdvertisers.map((item) => item.key));
      state.draftAdvertisers.push(...items.filter((item) => !known.has(item.key)));
      const newOption = '<option value="__new__">+ Новый рекламодатель</option>';
      select.innerHTML = '<option value="" disabled selected hidden>Выбрать…</option>' + newOption + state.draftAdvertisers.map((item) => `<option value="${escapeAttr(item.key)}">${escapeHtml(item.name)}</option>`).join("");
      if ([...select.options].some((option) => option.value === previous)) select.value = previous;
    } catch (error) {
      if (request !== state.draftAdvertiserRequest) return;
      if (!state.draftAdvertisers.length) select.innerHTML = '<option value="__new__">Новый рекламодатель</option>';
      toast(error.message || "Не удалось загрузить список рекламодателей.");
    } finally {
      if (request === state.draftAdvertiserRequest) {
        state.draftAdvertiserLoading = false;
        if (isKalisto()) syncAutoNaming("draft");
      }
    }
  }

  async function loadAdvertisers(reset = true) {
    const request = ++state.advertiserRequest;
    state.advertiserLoading = true;
    const select = $("#advertiser-select");
    const query = $("#advertiser-search").value.trim();
    if (reset && !state.advertisers.length) {
      select.innerHTML = '<option value="">Загрузка…</option>';
    }
    try {
      const items = await matchingAdvertisers(query);
      if (request !== state.advertiserRequest || query !== $("#advertiser-search").value.trim()) return;
      const previous = select.value;
      if (reset) state.advertisers = [];
      const known = new Set(state.advertisers.map((item) => item.key));
      state.advertisers.push(...items.filter((item) => !known.has(item.key)));
      const newOption = '<option value="__new__">+ Новый рекламодатель</option>';
      select.innerHTML = '<option value="" disabled selected hidden>Выбрать…</option>' + newOption + state.advertisers.map((item) => `<option value="${escapeAttr(item.key)}">${escapeHtml(item.name)}</option>`).join("");
      if ([...select.options].some((option) => option.value === previous)) select.value = previous;
    } catch (error) {
      if (request !== state.advertiserRequest) return;
      if (!state.advertisers.length) select.innerHTML = '<option value="__new__">Новый рекламодатель</option>';
      toast(error.message || "Не удалось загрузить список рекламодателей.");
    } finally {
      if (request === state.advertiserRequest) {
        state.advertiserLoading = false;
        if (isKalisto()) syncAutoNaming("create");
      }
    }
  }

  function invalidateAdvertiserCatalog() {
    advertiserCatalogCache = null;
    advertiserCatalogExpires = 0;
    advertiserCatalogPending = null;
  }

  async function completeAdvertiserCatalog() {
    if (advertiserCatalogCache && Date.now() < advertiserCatalogExpires) return advertiserCatalogCache;
    if (advertiserCatalogPending) return advertiserCatalogPending;
    const pending = (async () => {
      const entries = new Map();
      for (let page = 1; ; page += 1) {
        const params = new URLSearchParams({ mode: "page", page: String(page), page_size: "100" });
        const data = await api(`/api/advertisers?${params}`, { timeoutMs: 10000 });
        if (!Array.isArray(data.items) || (data.has_next && !data.items.length)) throw new Error("Не удалось загрузить полный список рекламодателей. Повторите попытку.");
        data.items.forEach((item) => entries.set(item.key, item));
        if (!data.has_next) break;
      }
      const items = [...entries.values()];
      if (advertiserCatalogPending === pending) {
        advertiserCatalogCache = items;
        advertiserCatalogExpires = Date.now() + 60000;
      }
      return items;
    })();
    advertiserCatalogPending = pending;
    try { return await pending; }
    finally { if (advertiserCatalogPending === pending) advertiserCatalogPending = null; }
  }

  async function matchingAdvertisers(query) {
    const items = await completeAdvertiserCatalog();
    const needle = query.toLocaleLowerCase();
    if (!needle) return items;
    const starts = items.filter((item) => item.name.toLocaleLowerCase().startsWith(needle));
    return [...starts, ...items.filter((item) => !item.name.toLocaleLowerCase().startsWith(needle) && item.name.toLocaleLowerCase().includes(needle))];
  }

  async function refreshAdvertisers(target) {
    if (state.advertiserRefreshRunning) return;
    state.advertiserRefreshRunning = true;
    setAdvertiserRefreshBusy(true);
    try {
      let result = await api("/api/advertisers/refresh", {
        method: "POST",
        body: {},
      });
      for (let attempt = 0; attempt < 300 && ["pending", "running"].includes(result.status); attempt += 1) {
        await new Promise((resolve) => setTimeout(resolve, 2000));
        result = await api("/api/advertisers/refresh");
      }
      if (result.status === "succeeded") {
        invalidateAdvertiserCatalog();
        state.advertiserRequest += 1;
        state.draftAdvertiserRequest += 1;
        state.advertiserLoading = false;
        state.draftAdvertiserLoading = false;
        if (target === "draft") await loadDraftAdvertisers(true);
        else await loadAdvertisers(true);
        toast("Список рекламодателей обновлён");
      } else if (result.status === "failed") {
        toast("Не удалось обновить список. Повторите позже.");
      } else {
        toast("Обновление продолжается. Проверьте список позже.");
      }
    } catch (error) {
      toast(error.message || "Не удалось запустить обновление.");
    } finally {
      state.advertiserRefreshRunning = false;
      setAdvertiserRefreshBusy(false);
    }
  }

  function setAdvertiserRefreshBusy(busy) {
    [$("#advertiser-refresh"), $("#draft-advertiser-refresh")].forEach((button) => {
      button.disabled = busy;
      button.textContent = busy ? "Обновление…" : "Обновить список рекламодателей";
    });
  }

  function advertiserTailsAllowed() {
    return state.me?.profile?.key === "mephisto" && state.me.capabilities.tools !== false;
  }

  function showAdvertiserTailStatus(message, retry = false) {
    state.advertiserTail = null;
    $("#advertiser-tail-copy").textContent = "";
    $("#advertiser-tail-copy").classList.add("hidden");
    $("#advertiser-tail-hint").classList.add("hidden");
    $("#advertiser-tail-status").textContent = message;
    $("#advertiser-tail-status").classList.remove("hidden");
    $("#advertiser-tails-retry").classList.toggle("hidden", !retry);
  }

  async function loadAdvertiserTails() {
    if (!advertiserTailsAllowed()) return;
    const request = ++state.advertiserTailsRequest;
    ++state.advertiserTailRequest;
    const select = $("#advertiser-tails-select");
    const query = $("#advertiser-tails-search").value.trim();
    showAdvertiserTailStatus("Загрузка…");
    try {
      const items = await matchingAdvertisers(query);
      if (request !== state.advertiserTailsRequest || !advertiserTailsAllowed()) return;
      const previous = select.value;
      select.innerHTML = '<option value="" disabled selected hidden>Выбрать…</option>' + items.map((item) => `<option value="${escapeAttr(item.key)}">${escapeHtml(item.name)}</option>`).join("");
      select.disabled = !items.length;
      select.value = items.some((item) => item.key === previous) ? previous : "";
      if (select.value) await loadAdvertiserTail();
      else showAdvertiserTailStatus(items.length ? "Выберите рекламодателя." : "Рекламодатели не найдены.");
    } catch (error) {
      if (request !== state.advertiserTailsRequest) return;
      select.disabled = true;
      showAdvertiserTailStatus(error.message || "Не удалось загрузить список рекламодателей.", true);
    }
  }

  async function loadAdvertiserTail() {
    if (!advertiserTailsAllowed()) return;
    const request = ++state.advertiserTailRequest;
    const key = $("#advertiser-tails-select").value;
    showAdvertiserTailStatus(key ? "Загрузка…" : "Выберите рекламодателя.");
    if (!key) return;
    try {
      const item = await api(`/api/advertisers/${encodeURIComponent(key)}/url-parameters`);
      if (request !== state.advertiserTailRequest || key !== $("#advertiser-tails-select").value || !advertiserTailsAllowed()) return;
      if (item.key !== key || typeof item.url_parameters !== "string") throw new Error("Не удалось загрузить параметры рекламодателя.");
      if (!item.url_parameters) return showAdvertiserTailStatus("Параметры не заданы.");
      state.advertiserTail = item;
      $("#advertiser-tail-copy").textContent = item.url_parameters;
      $("#advertiser-tail-copy").classList.remove("hidden");
      $("#advertiser-tail-hint").classList.remove("hidden");
      $("#advertiser-tail-status").classList.add("hidden");
    } catch (error) {
      if (request === state.advertiserTailRequest) showAdvertiserTailStatus(error.message || "Не удалось загрузить параметры рекламодателя.", true);
    }
  }

  async function copyAdvertiserTail() {
    const button = $("#advertiser-tail-copy");
    const item = state.advertiserTail;
    if (!advertiserTailsAllowed() || !item?.url_parameters || item.key !== $("#advertiser-tails-select").value || button.disabled) return;
    button.disabled = true;
    try {
      await writeClipboard(item.url_parameters);
      toast("Параметры скопированы");
    } catch (_) {
      toast("Не удалось скопировать. Выделите текст и скопируйте вручную.");
    } finally { button.disabled = false; }
  }

  async function loadPostbacks() {
    const list = $("#postback-list");
    list.innerHTML = '<div class="empty">Загрузка…</div>';
    try {
      const items = await api("/api/postbacks");
      list.innerHTML = items.length ? items.map((item) => `
        <div class="tool-item">
          <button type="button" data-postback="${escapeAttr(item.key)}" aria-expanded="false">${escapeHtml(item.name)} <span class="chevron">›</span></button>
          <button type="button" class="template destination-copy hidden" aria-label="Скопировать всё сообщение — ${escapeAttr(item.name)}"><span class="template-copy-label">Скопировать всё сообщение</span><span class="template-body"></span></button>
        </div>`).join("") : '<div class="empty">Шаблонов пока нет.</div>';
      $$('[data-postback]').forEach((button) => button.addEventListener("click", () => showPostback(button)));
    } catch (error) { list.innerHTML = `<div class="empty">${escapeHtml(error.message)}</div>`; }
  }

  async function loadHelp() {
    const target = $("#help-content");
    target.innerHTML = '<div class="empty">Загрузка…</div>';
    try {
      const help = await api("/api/help");
      target.innerHTML = helpMarkup(help.markdown);
    } catch (error) {
      target.innerHTML = `<div class="empty">${escapeHtml(error.message)}</div>`;
    }
  }

  function helpMarkup(markdown) {
    const sections = String(markdown || "").split(/^##\s+/m).map((part) => part.trim()).filter(Boolean);
    if (!sections.length) return '<div class="empty">Справка пока не заполнена.</div>';
    return sections.map((section) => {
      const [title, ...body] = section.split("\n");
      return `<details class="faq-item"><summary>${inlineHelp(title)}</summary><div class="faq-body">${helpBody(body)}</div></details>`;
    }).join("");
  }

  function helpBody(lines) {
    const output = [];
    let paragraph = [];
    let list = null;
    let items = [];
    const flushParagraph = () => {
      if (paragraph.length) output.push(`<p>${inlineHelp(paragraph.join(" "))}</p>`);
      paragraph = [];
    };
    const flushList = () => {
      if (list && items.length) output.push(`<${list}>${items.map((item) => `<li>${inlineHelp(item)}</li>`).join("")}</${list}>`);
      list = null;
      items = [];
    };
    lines.forEach((raw) => {
      const line = raw.trim();
      if (!line) { flushParagraph(); flushList(); return; }
      const bullet = line.match(/^[-*]\s+(.+)$/);
      const ordered = line.match(/^\d+\.\s+(.+)$/);
      const match = bullet || ordered;
      if (match) {
        flushParagraph();
        const nextList = ordered ? "ol" : "ul";
        if (list && list !== nextList) flushList();
        list = nextList;
        items.push(match[1]);
        return;
      }
      if (list && /^\s+/.test(raw) && items.length) {
        items[items.length - 1] += ` ${line}`;
        return;
      }
      flushList();
      paragraph.push(line);
    });
    flushParagraph();
    flushList();
    return output.join("");
  }

  function inlineHelp(value) {
    return escapeHtml(value).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  }

  async function showPostback(button) {
    if (button.disabled) return;
    const target = button.parentElement.querySelector(".template");
    const body = target.querySelector(".template-body");
    if (!body.textContent) {
      button.disabled = true;
      try {
        const {template} = await api(`/api/postbacks/${encodeURIComponent(button.dataset.postback)}`);
        if (typeof template !== "string" || !template.trim()) throw new Error("Шаблон пуст.");
        body.textContent = template;
        target.addEventListener("click", () => copyField(target, template, "Сообщение скопировано"));
      } catch (error) {
        toast(error.message);
        return;
      } finally { button.disabled = false; }
    }
    const hidden = target.classList.toggle("hidden");
    button.setAttribute("aria-expanded", String(!hidden));
  }

  function toggleCreateType() {
    syncMephistoNaming("create");
    const destination = $("input[name='ticket-type']:checked").value === "destination";
    $("#destination-fields").classList.toggle("hidden", !destination);
    const structured = destination && isKalisto();
    $("#kalisto-destination-fields").classList.toggle("hidden", !structured);
    if (structured) {
      $("#destination-cap-anchor").after($("#cap-fields"));
      $("#destination-landing").after($("#important-comment-field"));
      syncAutoNaming("create");
    }
    else {
      $("#destination-fields").append($("#cap-fields"));
      $("#destination-fields").append($("#important-comment-field"));
    }
    $("#important-comment-field").classList.toggle("hidden", !destination);
    syncCapInput("#cap-input", "cap-mode");
    $("#ticket-body-field").classList.toggle("hidden", structured);
    $("#ticket-body").required = !structured;
    if (structured) $("#new-advertiser").classList.add("hidden");
    builder?.show("create",destination);
    if (destination) loadAdvertisers(true);
  }

  function toggleDraftType() {
    syncMephistoNaming("draft");
    const type = $("input[name='draft-ticket-type']:checked")?.value || null;
    const destination = type === "destination";
    const hideSource = destination && Boolean(state.currentDraft?.form_id);
    for (const selector of ["#draft-comment", "label[for='draft-comment']"]) $(selector).classList.toggle("hidden", hideSource);
    for (const selector of ["#draft-body", "label[for='draft-body']"]) $(selector).classList.toggle("hidden", hideSource && isKalisto());
    $("#draft-body").required = !(destination && isKalisto());
    $("#draft-destination-fields").classList.toggle("hidden", !destination);
    $("#draft-kalisto-destination-fields").classList.toggle("hidden", !(destination && isKalisto()));
    if (destination && isKalisto()) {
      $("#draft-cap-anchor").after($("#draft-cap-fields"));
      $("#draft-landing").after($("#draft-important-comment-field"));
      syncAutoNaming("draft");
    }
    else {
      $("#draft-destination-fields").append($("#draft-cap-fields"));
      $("#draft-destination-fields").append($("#draft-important-comment-field"));
    }
    $("#draft-important-comment-field").classList.toggle("hidden", !destination);
    syncCapInput("#draft-cap", "draft-cap-mode");
    builder?.show("draft",destination);
    if (destination && !state.draftAdvertisers.length) loadDraftAdvertisers(true);
  }

  function readCap(inputSelector, modeName) {
    const mode = $(`input[name='${modeName}']:checked`)?.value || null;
    if (mode === "unlim") return { cap: "uncap", cap_mode: "unlim", complete: true };
    const raw = $(inputSelector).value.trim();
    const value = raw ? Number(raw) : null;
    const validValue = Number.isInteger(value) && value >= 1 && value <= 1000000;
    const validMode = ["daily", "monthly", "lifetime"].includes(mode);
    return {
      cap: validValue ? value : null,
      cap_mode: mode,
      complete: validValue && validMode,
    };
  }

  function setCapMode(modeName, mode) {
    $$(`input[name='${modeName}']`).forEach((input) => {
      input.checked = input.value === mode;
    });
  }

  function syncCapInput(inputSelector, modeName) {
    const input = $(inputSelector);
    const mode = $(`input[name='${modeName}']:checked`)?.value;
    input.disabled = mode === "unlim";
    if (mode === "unlim") input.value = "";
  }

  function showRequiredFields(fields) {
    const unique = [...new Map(
      fields.filter((item) => item.field).map((item) => [item.field, item]),
    ).values()];
    unique.forEach((item) => item.field.setAttribute("aria-invalid", "true"));
    const first = unique[0];
    first?.field.scrollIntoView({ behavior: "smooth", block: "center" });
    const focusTarget = first?.field.matches("input, select, textarea, button")
      ? first.field
      : first?.field.querySelector("input, select, textarea, button");
    focusTarget?.focus({ preventScroll: true });
    const labels = unique.map((item) => item.label).join(", ");
    toast(`${unique.length === 1 ? "Не заполнено поле" : "Не заполнены поля"}: ${labels}`);
  }

  function requiredField(field, label) {
    return { field, label };
  }

  function clearFieldError(event) {
    event.target.closest('[aria-invalid="true"]')?.removeAttribute("aria-invalid");
  }

  function clearFormErrors(form) {
    form.querySelectorAll('[aria-invalid="true"]').forEach((field) => {
      field.removeAttribute("aria-invalid");
    });
  }

  function askReason(title) {
    const dialog = $("#reason-dialog");
    $("#reason-title").textContent = title;
    $("#reason-body").value = "";
    dialog.showModal();
    return new Promise((resolve) => dialog.addEventListener("close", () => {
      resolve(dialog.returnValue === "confirm" ? $("#reason-body").value.trim() : "");
    }, { once: true }));
  }

  async function api(path, options = {}) {
    const headers = { "Content-Type": "application/json" };
    let storageKey = null;
    if (!options.skipCsrf && options.method && options.method !== "GET") {
      headers["X-CSRF-Token"] = state.csrf;
      // Store only a payload/session hash and UUID, never the request body.
      const raw = JSON.stringify([state.me?.profile?.key, state.csrf, options.method, path, options.body]);
      const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(raw));
      storageKey = "miniapp_retry_" + [...new Uint8Array(hash)].map((n) => n.toString(16).padStart(2, "0")).join("");
      if (pendingRequests.has(storageKey)) return pendingRequests.get(storageKey);
      let stored = mutationKeys.get(storageKey);
      try { stored ||= sessionStorage.getItem(storageKey); } catch (_) { /* storage unavailable */ }
      if (!stored) stored = crypto.randomUUID();
      mutationKeys.set(storageKey, stored);
      try { sessionStorage.setItem(storageKey, stored); } catch (_) { /* use memory */ }
      headers["Idempotency-Key"] = stored;
    }
    const pending = performApi(path, options, headers, storageKey);
    if (storageKey) pendingRequests.set(storageKey, pending);
    try { return await pending; }
    finally { if (storageKey) pendingRequests.delete(storageKey); }
  }

  function clearMutationKey(storageKey) {
    if (!storageKey) return;
    mutationKeys.delete(storageKey);
    try { sessionStorage.removeItem(storageKey); } catch (_) { /* storage unavailable */ }
  }

  async function performApi(path, options, headers, storageKey) {
    const controller = options.timeoutMs ? new AbortController() : null;
    const timeout = controller ? setTimeout(() => controller.abort(), options.timeoutMs) : null;
    let response;
    try {
      response = await fetch(`${miniappBasePath}${path}`, {
        method: options.method || "GET",
        credentials: "include",
        headers,
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
        signal: controller?.signal,
        keepalive: options.keepalive === true && new TextEncoder().encode(JSON.stringify(options.body || {})).length < 60000,
      });
    } catch (error) {
      if (error.name === "AbortError") {
        throw friendlyError(408, path.startsWith("/api/analytics/") ? "Сводка не ответила вовремя. Повторите запрос." : "Сервер не ответил вовремя. Введённый текст остался в окне.");
      }
      throw error;
    } finally {
      if (timeout) clearTimeout(timeout);
    }
    if (!response.ok) {
      let detail = "Ошибка запроса";
      if (response.status >= 500 && options.method === "POST" && /^\/api\/(tickets|drafts\/\d+\/submit)$/.test(path)) {
        detail = "Не удалось подтвердить создание тикета. Данные остались в форме. Проверьте список задач перед повторной отправкой. Если тикета нет, сообщите технарю.";
      }
      let data = {};
      try { data = await response.json(); detail = humanError(data.detail); } catch (_) { /* empty */ }
      if (!options.skipSessionRecovery && !path.startsWith("/api/session") && (response.status === 401 || (response.status === 403 && data.detail === "invalid CSRF token"))) {
        await authenticate();
        const retryHeaders = { ...headers };
        if (retryHeaders["X-CSRF-Token"]) retryHeaders["X-CSRF-Token"] = state.csrf;
        return performApi(path, { ...options, skipSessionRecovery: true }, retryHeaders, storageKey);
      }
      // Network failures, server errors and conflicts can follow a commit.
      if (response.status >= 400 && response.status < 500 && ![408, 409, 429].includes(response.status)) {
        clearMutationKey(storageKey);
      }
      const error = friendlyError(response.status, detail);
      error.rateCandidates = data.rate_candidates;
      error.geoCandidates = data.geo_candidates;
      error.code = data.code; error.draftVersion = data.draft_version; error.draftId = data.draft_id;
      throw error;
    }
    const result = response.status === 204 ? null : await response.json();
    clearMutationKey(storageKey);
    return result;
  }

  function friendlyError(status, message) { const error = new Error(message); error.status = status; return error; }
  function humanError(detail) {
    const map = {
      "authentication required": "Нужно заново открыть Mini App из Telegram.",
      "session expired": "Сессия истекла. Откройте Mini App заново.",
      "session identity mismatch": "Сессия относится к другому Telegram-аккаунту. Закройте Mini App и откройте заново из нужного аккаунта.",
      "invalid initData": "Срок входа истёк. Заново откройте Mini App из Telegram. Введённый текст остался в окне.",
      "operation forbidden": "Это действие недоступно для вашей роли.",
      "state or idempotency conflict": "Тикет уже изменился. Обновите карточку.",
      "public reason is required": "Нужно указать причину.",
      "resource not found": "Тикет не найден или недоступен.",
      "analytics temporarily unavailable": "Сводка временно недоступна. Повторите позже.",
      "analytics returned an invalid response": "Explorer вернул некорректные данные.",
      "analytics handoff was rejected": "Explorer не принял авторизацию. Повторите позже.",
      "invalid analytics period or filters": "Проверьте период и фильтры сводки.",
      "analytics session changed; reopen from the bot": "Профиль Explorer изменился. Откройте Mini App заново.",
      "invalid analytics filter value": "Недопустимое значение фильтра сводки.",
    };
    return map[detail] || detail;
  }

  function messageHtml(item, internal) {
    return `<div class="message${internal ? " internal" : ""}"><small>${escapeHtml(item.actor.display_name)} · ${formatDate(item.sent_at)}</small><p>${escapeHtml(item.body)}</p></div>`;
  }
  function statusBadge(status) { return `<span class="status status-${status}">${statusLabel(status)}</span>`; }
  function statusLabel(status) { return ({ open: "В работе", review: "На проверке", completed: "Завершена" })[status] || status; }
  function typeLabel(type) { return type === "destination" ? "Destination" : "Обычная задача"; }
  function formatDate(value) { return new Intl.DateTimeFormat("ru-RU", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }).format(new Date(value)); }
  function escapeHtml(value = "") { const div = document.createElement("div"); div.textContent = String(value); return div.innerHTML; }
  function escapeAttr(value = "") { return escapeHtml(value).replaceAll('"', "&quot;"); }
  function toast(message) { const node = $("#toast"); node.textContent = message; node.classList.remove("hidden"); clearTimeout(toast.timer); toast.timer = setTimeout(() => node.classList.add("hidden"), 3200); }
})();
