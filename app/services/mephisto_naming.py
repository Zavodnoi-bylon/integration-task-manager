"""Typed extraction and deterministic Mephisto Destination names."""
from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation

from app.domain import CapValue
from app.services.destination_contract import (
    DestinationContractError,
    DestinationResultItem,
    parse_model_results,
)

_MISSING = {"", "unknown", "unspecified", "not specified", "not provided", "n/a", "none", "null", "—", "-"}
_FIELDS = {"product", "source", "geo", "approach", "rate_value", "currency", "landing_name", "destination_url", "warnings"}


def _component(value: object, field: str, *, limit: int = 256) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise DestinationContractError("Invalid naming component type", code="invalid_naming_components")
    text = value.strip()
    if text.casefold() in _MISSING or "не указан" in text.casefold() or "неизвест" in text.casefold():
        return None
    if len(text) > limit or any(c in text for c in "|\r\n"):
        raise DestinationContractError(f"Invalid naming component: {field}", code="invalid_naming_components")
    return text


def parse_mephisto_results(
    text: str, *, advertiser: str, cap: CapValue, cap_mode: str | None,
    preferences: dict[str, object],
    source_urls: tuple[str, ...] | None = None,
) -> tuple[DestinationResultItem, ...]:
    try:
        payload = json.loads(text)
    except (TypeError, ValueError) as exc:
        raise DestinationContractError("Invalid extraction JSON", code="invalid_model_json") from exc
    if not isinstance(payload, dict) or set(payload) != {"results"} or not isinstance(payload["results"], list) or not payload["results"]:
        raise DestinationContractError("Invalid extraction shape", code="invalid_model_shape")
    if source_urls is not None and len(payload['results']) != len(source_urls):
        raise DestinationContractError("Destination result count does not match source URL count", code="destination_result_count_mismatch")
    advertiser_component = _component(advertiser, "advertiser")
    if advertiser_component is None:
        raise DestinationContractError("Advertiser is required", code="invalid_naming_components")
    default_source = _component(preferences.get("source", "FB"), "source", limit=64)
    default_approach = _component(preferences.get("approach", "Slots"), "approach", limit=128)
    if not default_source or not default_approach:
        raise DestinationContractError("Source and approach are required", code="invalid_naming_components")
    no_rate = preferences.get("no_rate") is True
    multigeo = preferences.get("multigeo") is True
    ignored_fields = set()
    if no_rate:
        ignored_fields.update(("rate_value", "currency"))
    if multigeo:
        ignored_fields.add("geo")
    required_fields = _FIELDS - ignored_fields
    prepared = []
    missing_fields: list[str] = []
    for row in payload["results"]:
        if not isinstance(row, dict) or set(row) - _FIELDS or required_fields - set(row):
            raise DestinationContractError("Invalid extraction result shape", code="invalid_model_shape")
        geo = "MULTIGEO" if multigeo else _component(row["geo"], "geo", limit=128)
        currency = None if no_rate else _component(row["currency"], "currency", limit=32)
        rate = None
        value = row.get("rate_value")
        if not no_rate and not isinstance(value, bool) and isinstance(value, (str, int, float)):
            try:
                rate = Decimal(str(value))
                if not rate.is_finite() or rate <= 0 or rate > Decimal("99999999999999.9999") or rate.as_tuple().exponent < -4:
                    rate = None
            except InvalidOperation:
                pass
        required = [("GEO", geo)]
        if not no_rate:
            required.extend((("ставка", rate), ("валюта", currency)))
        for name, present in required:
            if not present and name not in missing_fields:
                missing_fields.append(name)
        prepared.append((row, geo, currency, rate))
    if missing_fields:
        fields = tuple(name for name in ("GEO", "ставка", "валюта") if name in missing_fields)
        raise DestinationContractError("Could not determine required naming fields", code="missing_naming_fields", fields=fields)
    rows = []
    for index, (row, geo, currency, rate) in enumerate(prepared):
        product = _component(row["product"], "product") or advertiser_component
        extracted_source = _component(row["source"], "source", limit=64)
        extracted_approach = _component(row["approach"], "approach", limit=128)
        source = default_source if preferences.get("source_override") is True else extracted_source or default_source
        approach = default_approach if preferences.get("approach_override") is True else extracted_approach or default_approach
        source = {"fb": "FB", "aso": "ASO"}.get(source.casefold(), source)
        approach = {"slots": "Slots", "crash": "Crash"}.get(approach.casefold(), approach)
        if row["warnings"] and source_urls is None:
            raise DestinationContractError("Destination needs tracking review", code="mephisto_tracking_warning")
        assert geo is not None
        rate_text = None
        if not no_rate:
            assert rate is not None and currency is not None
            number = format(rate.normalize(), "f")
            currency = {"USD": "$", "EUR": "€", "RUB": "₽", "GBP": "£"}.get(currency.upper(), currency)
            rate_text = f"{number}{currency}" if currency in {"$", "€", "₽", "£"} else f"{number} {currency}"
        if cap == "uncap" and cap_mode == "unlim":
            cap_text = "unlim"
        elif isinstance(cap, int) and not isinstance(cap, bool) and cap_mode in {"daily", "monthly", "lifetime"}:
            cap_text = f"cap {cap} FTD"
            if cap_mode != "lifetime":
                cap_text += f" {cap_mode}"
        else:
            raise DestinationContractError("Invalid trusted CAP", code="invalid_naming_components")
        parts = [advertiser_component, product, source, approach, geo]
        if rate_text is not None:
            parts.append(rate_text)
        parts.append(cap_text)
        landing = _component(row["landing_name"], "landing_name", limit=128)
        if landing:
            parts.append(landing)
        rows.append({"naming": " | ".join(parts),
                     "destination_url": source_urls[index] if source_urls is not None else row["destination_url"],
                     "warnings": [] if source_urls is not None else row["warnings"]})
    return parse_model_results(json.dumps({"results": rows}, ensure_ascii=False))
