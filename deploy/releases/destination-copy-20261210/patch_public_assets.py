"""A narrowly scoped, identical copy interaction for both deployed JS versions."""
OLD_CARD = '<h2>${escapeHtml(item.naming)}</h2><h3>Destination:</h3><p class="destination-url">${escapeHtml(item.url)}</p>'
NEW_CARD = '<h2><button type="button" class="destination-copy" data-copy-destination="${index}" data-copy-field="naming" title="Скопировать нейминг" aria-label="Скопировать нейминг">${escapeHtml(item.naming)}</button></h2><h3>Destination:</h3><p class="destination-url"><button type="button" class="destination-copy" data-copy-destination="${index}" data-copy-field="url" title="Скопировать ссылку" aria-label="Скопировать ссылку">${escapeHtml(item.url)}</button></p>'
LISTENER = '    $$("[data-copy-destination]").forEach((button) => button.addEventListener("click", () => copyDestinationField(button, ticket)));\n'
HELPERS = '''  async function copyDestinationField(button, ticket) {
    const index = Number(button.dataset.copyDestination);
    const field = button.dataset.copyField;
    if (!Number.isInteger(index) || index < 0 || !["naming", "url"].includes(field)) return;
    const value = ticket.destination_results?.[index]?.[field];
    if (typeof value !== "string" || !value || button.disabled) return;
    button.disabled = true;
    try {
      // Read the original complete value, never visually wrapped DOM text.
      await writeClipboard(value);
      toast(field === "naming" ? "Нейминг скопирован" : "Ссылка скопирована");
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

'''
CSS = '''
/* Each Destination value is one complete copy target, including wrapped text. */
.destination-copy {
  display: block; width: 100%; min-width: 0; max-width: 100%; min-height: 44px;
  padding: 6px 8px; border: 1px solid transparent; border-radius: 7px;
  color: inherit; background: #181a1e; font: inherit; font-weight: inherit;
  line-height: inherit; text-align: left; white-space: pre-wrap;
  overflow-wrap: anywhere; word-break: break-word; user-select: text; cursor: copy;
}
.clipboard-copy-buffer { position: fixed; left: -9999px; top: 0; width: 1px; height: 1px; }
.destination-copy:hover { background: #202329; }
.destination-copy:active { border-color: var(--line); }
.destination-copy:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
'''

def javascript(source):
    assert source.count(OLD_CARD) == 1
    assert 'async function copyDestinationField' not in source
    source=source.replace(OLD_CARD,NEW_CARD)
    anchor='    $("#ticket-delete-button")?.addEventListener("click", deleteCurrentTicket);'
    assert source.count(anchor)==1
    source=source.replace(anchor,LISTENER+anchor)
    anchor='  function deleteTicketButton() {'
    assert source.count(anchor)==1
    return source.replace(anchor,HELPERS+anchor)

def css(source):
    assert '.destination-copy {' not in source
    return source.rstrip()+'\n'+CSS
