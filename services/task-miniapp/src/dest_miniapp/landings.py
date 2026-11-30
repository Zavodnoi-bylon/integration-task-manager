"""Deterministic TA landing labels; the model never chooses their namings."""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlsplit


class LandingInputError(ValueError):
    """A safe, user-facing validation message containing no submitted values."""


@dataclass(frozen=True)
class Landing:
    label: str
    url: str
    naming: str


def parse_landings(value: str, naming: str) -> tuple[Landing, ...]:
    rows = [(number, line.strip()) for number, line in
            enumerate(value.replace("\r\n", "\n").split("\n"), 1) if line.strip()]
    if not rows:
        raise LandingInputError("Добавьте ссылку на ленд.")
    if len(rows) > 20:
        raise LandingInputError("В одной заявке можно указать до 20 лендов.")
    result = []
    labels = set()
    for number, line in rows:
        match = re.fullmatch(r"(?P<prefix>.*?)(?P<url>https?://\S+)", line, re.IGNORECASE)
        if not match or any((ord(char) < 32 and char != '\t') or ord(char) == 127 for char in line):
            raise LandingInputError(f"Ленды, строка {number}: укажите одну ссылку http(s) и метку перед ней.")
        label = match['prefix'].strip()
        # Accept both "Wheel URL" and the familiar "Wheel - URL" / "Wheel: URL".
        if '\t' not in match['prefix']:
            label = re.sub(r"\s+[-–—]$|:$", "", label).strip()
        url = match['url']
        try:
            parsed = urlsplit(url)
            valid = bool(parsed.hostname) and parsed.port != 0
        except ValueError:
            valid = False
        if not valid or re.search(r"https?://", label, re.IGNORECASE) or any(char in url for char in '<>"') or any(ord(char) < 32 for char in label):
            raise LandingInputError(f"Ленды, строка {number}: проверьте ссылку. Нужна одна полная ссылка http(s).")
        if len(rows) > 1 and not label:
            raise LandingInputError(f"Ленды, строка {number}: добавьте метку, чтобы различать ленды в нейминге.")
        if label.casefold() in labels:
            raise LandingInputError(f"Ленды, строка {number}: метка повторяется. Укажите отдельную метку для каждого ленда.")
        final_naming = f"{naming} | {label}" if label else naming
        if len(final_naming) > 512:
            raise LandingInputError(f"Ленды, строка {number}: нейминг с меткой длиннее 512 символов. Сократите нейминг или метку.")
        labels.add(label.casefold())
        result.append(Landing(label, url, final_naming))
    return tuple(result)
