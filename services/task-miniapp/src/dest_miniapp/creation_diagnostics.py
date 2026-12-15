"""Owner-only, read-only diagnostics; immutable settings for future tickets."""
from dataclasses import asdict
import json
import re
from typing import Any, Literal

from pydantic import Field

from .dto import StrictOutput, TicketDraftDetail, TicketDraftSummary


class InspectedDraftSummary(TicketDraftSummary):
    profile_key: Literal["kalisto", "mephisto"]
    owner_name: str
    owner_telegram_user_id: int
    status: Literal["draft", "submitted"]
    ticket_number: int | None = None


class InspectedDraftDetail(InspectedDraftSummary):
    draft: TicketDraftDetail


class CreationSettings(StrictOutput):
    profile_key: Literal["kalisto", "mephisto"]
    source: Literal["creation_snapshot", "submitted_draft", "partial_history"]
    values: dict[str, Any] = Field(default_factory=dict)


FORM_FIELDS = frozenset({
    "advertiser", "advertiser_name", "rate_omission_confirmed", "new_advertiser", "cap", "cap_mode", "important_comment",
    "offer", "platform", "geo", "approach", "rate", "currency", "naming",
    "naming_manual", "landings", "clickid", "additional", "source_choice",
    "source_custom", "source_override", "approach_choice", "approach_custom",
    "approach_override", "no_rate", "multigeo",
})


def selected_form_values(form: dict | None) -> dict:
    return {key: value for key, value in (form or {}).items() if key in FORM_FIELDS}


def creation_snapshot(aggregate, form: dict | None) -> dict:
    request = aggregate.destination_request
    values = {
        "advertiser_name": aggregate.advertiser_name,
        "new_advertiser": aggregate.new_advertiser,
        "cap": aggregate.cap,
        "cap_mode": aggregate.cap_mode,
        "important_comment": aggregate.important_comment,
        "mephisto_naming": asdict(aggregate.mephisto_naming) if aggregate.mephisto_naming else None,
        "details": asdict(request.details) if request and request.details else None,
        "form": selected_form_values(form),
    }
    # JSONB values must not contain Decimal/UUID; preserve numbers as text.
    return json.loads(json.dumps(values, default=str))


def historical_settings(row: dict) -> CreationSettings:
    metadata = row.get("metadata") or {}
    snapshot = metadata.get("creation_settings")
    if isinstance(snapshot, dict):
        source, values = "creation_snapshot", snapshot
    elif row.get("draft_id") is not None:
        source = "submitted_draft"
        values = {
            "advertiser_name": row.get("advertiser_name") or metadata.get("advertiser_name"),
            "new_advertiser": row.get("new_advertiser"),
            "cap": "uncap" if row.get("cap_unlimited") else row.get("cap"),
            "cap_mode": row.get("cap_mode"),
            "important_comment": row.get("important_comment"),
            "mephisto_naming": row.get("mephisto_naming"),
            "form": selected_form_values(row.get("form_state")),
            "details": {key: row.get(key) for key in (
                "naming", "offer_name", "platform", "approach", "geo", "rate",
                "currency", "landing_url", "clickid_subid", "additional",
            )},
        }
    else:
        source = "partial_history"
        values = {key: metadata[key] for key in ("advertiser_name", "cap", "cap_mode") if key in metadata}
    return CreationSettings(profile_key=row["profile_key"], source=source,
                            values=json.loads(json.dumps(values, default=str)))


_AMOUNT = r"\d+(?:[.,]\d+)?"
_CURRENCY = r"(?:USD|EUR|RUB|INR|BRL|MXN|USDT|\$|€|₽|£)"
_MONEY = re.compile(rf"(?<![\w./])(?:{_CURRENCY}\s*{_AMOUNT}|{_AMOUNT}\s*{_CURRENCY})(?!\w)", re.I)
_LABELED = re.compile(rf"(?:ставка|CPA|payout|rate)\s*[:=–—-]?\s*({_AMOUNT})(?![\d./])", re.I)


def explicit_rate_candidates(body: str) -> list[str]:
    """Warn on explicit monetary values, never on URL IDs/CAP alone.

    Detection is conservative and does not infer a final rate. A user can
    explicitly confirm an intentional omission, including a multi-rate offer.
    """
    text = re.sub(r"https?://\S+", "", body, flags=re.I)
    found = []
    for line in text.splitlines():
        matches = [match.group(0).strip() for match in _MONEY.finditer(line)]
        if not matches:
            matches = [match.group(0).strip() for match in _LABELED.finditer(line)]
        for value in matches:
            if value not in found:
                found.append(value)
    return found[:12]
