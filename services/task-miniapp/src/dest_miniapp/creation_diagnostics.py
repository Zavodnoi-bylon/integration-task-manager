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
    "advertiser", "advertiser_name", "rate_omission_confirmed", "multigeo_confirmed", "new_advertiser", "cap", "cap_mode", "important_comment",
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


_GEO_CODES = frozenset("""
AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO
BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ
DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP
GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG
KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML
MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE
PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL
SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM
US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW XK UK
""".split())
_GEO_NAMES = {
    "индия": "IN", "india": "IN", "бразилия": "BR", "brazil": "BR", "brasil": "BR",
    "мексика": "MX", "mexico": "MX", "польша": "PL", "poland": "PL",
    "колумбия": "CO", "colombia": "CO", "аргентина": "AR", "argentina": "AR",
    "чили": "CL", "chile": "CL", "перу": "PE", "peru": "PE",
    "вьетнам": "VN", "vietnam": "VN", "индонезия": "ID", "indonesia": "ID",
    "филиппины": "PH", "philippines": "PH", "таиланд": "TH", "thailand": "TH",
    "бангладеш": "BD", "bangladesh": "BD", "пакистан": "PK", "pakistan": "PK",
    "турция": "TR", "turkey": "TR", "türkiye": "TR", "египет": "EG", "egypt": "EG",
    "нигерия": "NG", "nigeria": "NG", "кения": "KE", "kenya": "KE",
    "юар": "ZA", "south africa": "ZA", "малайзия": "MY", "malaysia": "MY",
    "германия": "DE", "germany": "DE", "франция": "FR", "france": "FR",
    "испания": "ES", "spain": "ES", "италия": "IT", "italy": "IT",
    "португалия": "PT", "portugal": "PT", "румыния": "RO", "romania": "RO",
    "чехия": "CZ", "czechia": "CZ", "czech republic": "CZ",
    "венгрия": "HU", "hungary": "HU", "греция": "GR", "greece": "GR",
    "британия": "GB", "великобритания": "GB", "united kingdom": "GB",
    "сша": "US", "united states": "US", "канада": "CA", "canada": "CA",
    "австралия": "AU", "australia": "AU", "япония": "JP", "japan": "JP",
    "россия": "RU", "russia": "RU", "казахстан": "KZ", "kazakhstan": "KZ",
    "узбекистан": "UZ", "uzbekistan": "UZ", "украина": "UA", "ukraine": "UA",
    "азербайджан": "AZ", "azerbaijan": "AZ", "грузия": "GE", "georgia": "GE",
    "армения": "AM", "armenia": "AM", "беларусь": "BY", "belarus": "BY",
}
_NAMED_GEO = re.compile(r"(?<!\w)(" + "|".join(re.escape(name) for name in sorted(_GEO_NAMES, key=len, reverse=True)) + r")(?!\w)", re.I)
_GEO_LABEL = re.compile(r"(?:^|[\s|;])(?:GEO|гео|стран(?:а|ы)|countries|country)(?:\s*[:=–—-]\s*|\s+)", re.I)
_UPPER_CODE = re.compile(r"(?<![\w.])([A-Z]{2})(?![\w.])")


def explicit_geo_candidates(body: str) -> list[str]:
    """Find explicit offer GEO, without treating URLs or English 'in' as GEO.

    This warning uses high-confidence labels, naming segments, offer lines and
    common country names. It does not infer a country from domains or currency.
    The model remains responsible for final GEO extraction after confirmation.
    """
    text = re.sub(r"https?://\S+", "", body, flags=re.I)
    found: list[str] = []

    def add(code: str) -> None:
        code = code.upper()
        if code in _GEO_CODES:
            code = "GB" if code == "UK" else code
            if code not in found:
                found.append(code)

    for line in text.splitlines():
        for match in _NAMED_GEO.finditer(line):
            name = match.group(0).casefold().replace("\u0307", "").replace("ı", "i")
            code = _GEO_NAMES.get(name)
            if code:
                add(code)
        label = _GEO_LABEL.search(line)
        if label:
            region = re.split(r"\b(?:CPA|CAP|CPL|rate|ставка|payout|FB|ASO|Slots|Crash)\b", line[label.end():], maxsplit=1, flags=re.I)[0]
            region = re.sub(r"^(?:is|are|это)\s+", "", region, flags=re.I)
            for part in re.split(r"[|,;/()\[\]]", region):
                if re.fullmatch(r"\s*[A-Za-z]{2}(?:\s+[A-Za-z]{2})*\s*", part):
                    for code in part.split():
                        add(code)
        # A whole line or a naming segment can be a code/list of codes.
        for segment in line.split("|"):
            if re.fullmatch(r"\s*[A-Z]{2}(?:[\s,;/]+[A-Z]{2})*\s*", segment):
                for code in _UPPER_CODE.findall(segment):
                    add(code)
        if re.search(r"\b(?:FB|ASO|Slots|Crash)\b", line, re.I):
            for code in _UPPER_CODE.findall(line):
                add(code)
        # A short brand/GEO line such as "Batery IN" is common in offers.
        short = re.fullmatch(r"([\w .&!+-]{1,90})\s+([A-Z]{2})\s*", line.strip())
        if short and any(char.islower() for char in short[1]) and len(short[1].split()) <= 3:
            add(short[2])
    return found[:20]
