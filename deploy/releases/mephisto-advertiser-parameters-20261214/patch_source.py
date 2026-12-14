from pathlib import Path
import sys


def patch(root: Path) -> None:
    def edit(name: str, old: str, new: str) -> None:
        path = root / name
        text = path.read_text(encoding="utf-8")
        assert text.count(old) == 1, (name, text.count(old), old[:100])
        path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")

    edit("dto.py", "class AdvertiserRefreshStatus(StrictOutput):", '''class AdvertiserUrlParameters(AdvertiserSummary):
    url_parameters: str = Field(max_length=16_384)


class AdvertiserRefreshStatus(StrictOutput):''')
    for name in ("api.py", "canonical.py", "gateway.py"):
        edit(name, "    AdvertiserSummary,", "    AdvertiserSummary,\n    AdvertiserUrlParameters,")
    edit("gateway.py", "    async def request_advertiser_refresh(\n", '''    async def get_advertiser_url_parameters(
        self, *, profile_key: str, actor: Actor, key: str
    ) -> AdvertiserUrlParameters: ...

    async def request_advertiser_refresh(
''')
    edit("canonical.py", "    async def request_advertiser_refresh(\n", '''    async def get_advertiser_url_parameters(
        self, *, profile_key: str, actor: Actor, key: str
    ) -> AdvertiserUrlParameters:
        self._profile(profile_key)
        if profile_key != "mephisto":
            raise ResourceNotFound
        if actor.is_buyer(profile_key):
            raise AccessDenied
        entry = self._advertisers.get(key)
        if entry is None:
            raise ResourceNotFound
        return AdvertiserUrlParameters(
            key=entry.key, name=entry.name, url_parameters=entry.url_parameters or "",
        )

    async def request_advertiser_refresh(
''')
    edit("api.py", '    @app.get("/api/postbacks")', '''    @app.get("/api/advertisers/{key}/url-parameters")
    async def advertiser_url_parameters(
        key: str, auth: Authenticated = Depends(authenticated),
    ):
        if settings.profile_key != "mephisto":
            raise ResourceNotFound
        if not key or len(key) > 128 or "/" in key or "\\\\" in key or ".." in key:
            raise ResourceNotFound
        result = await gateway.get_advertiser_url_parameters(
            profile_key=settings.profile_key, actor=auth.actor, key=key,
        )
        return _validate_output(AdvertiserUrlParameters, result)

    @app.get("/api/postbacks")''')
    edit("web/index.html", '''            <section class="panel tools-panel">
              <h2>Справка</h2>''', '''            <section class="panel tools-panel hidden" id="advertiser-tails-panel" aria-labelledby="advertiser-tails-title">
              <h2 id="advertiser-tails-title">Параметры рекламодателя</h2>
              <div class="form-stack compact">
                <label class="field-label" for="advertiser-tails-search">Рекламодатель</label>
                <input id="advertiser-tails-search" type="search" maxlength="128" placeholder="Поиск по названию" autocomplete="off">
                <select id="advertiser-tails-select" aria-label="Выберите рекламодателя для просмотра параметров">
                  <option value="" disabled selected hidden>Выбрать…</option>
                </select>
                <p class="advertiser-tail-status" id="advertiser-tail-status" role="status" aria-live="polite">Выберите рекламодателя.</p>
                <button class="destination-copy advertiser-tail-copy hidden" id="advertiser-tail-copy" type="button" aria-label="Скопировать параметры рекламодателя" title="Нажмите, чтобы скопировать параметры целиком"></button>
                <small id="advertiser-tail-hint" class="hidden">Нажмите на параметры, чтобы скопировать.</small>
                <button class="secondary-button hidden" id="advertiser-tails-retry" type="button">Повторить</button>
              </div>
            </section>
            <section class="panel tools-panel">
              <h2>Справка</h2>''')
    edit("web/assets/app.js", '    advertiserLoading: false,', '''    advertiserLoading: false,
    advertiserTailsRequest: 0,
    advertiserTailRequest: 0,
    advertiserTail: null,''')
    edit("web/assets/app.js", '    $("#analytics-button").addEventListener("click", openAnalytics);', '''    $("#advertiser-tails-search").addEventListener("input", loadAdvertiserTails);
    $("#advertiser-tails-select").addEventListener("change", loadAdvertiserTail);
    $("#advertiser-tails-retry").addEventListener("click", loadAdvertiserTails);
    $("#advertiser-tail-copy").addEventListener("click", copyAdvertiserTail);
    $("#analytics-button").addEventListener("click", openAnalytics);''')
    edit("web/assets/app.js", '    const analyticsUrl = state.me.links?.analytics || "";', '''    $("#advertiser-tails-panel").classList.toggle("hidden", !advertiserTailsAllowed());
    const analyticsUrl = state.me.links?.analytics || "";''')
    edit("web/assets/app.js", '      loadPostbacks();\n', '      loadPostbacks();\n      loadAdvertiserTails();\n')
    edit("web/assets/app.js", '  async function loadPostbacks() {', '''  function advertiserTailsAllowed() {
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

  async function loadPostbacks() {''')
    edit("web/assets/styles.css", '.tool-list { display: grid; gap: 9px; }', '''.tool-list { display: grid; gap: 9px; }
.advertiser-tail-copy { width: 100%; padding: 13px 14px; border: 1px solid var(--line); border-radius: 13px; font-family: monospace; font-size: 14px; line-height: 1.5; }
.advertiser-tail-status { margin: 0; color: var(--muted); overflow-wrap: anywhere; }
#advertiser-tail-hint { color: var(--muted); }''')


if __name__ == "__main__":
    patch(Path(sys.argv[1]))
