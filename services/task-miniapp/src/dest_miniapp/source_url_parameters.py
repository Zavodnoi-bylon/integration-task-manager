"""Literal advertiser instructions, extracted before any model processing."""
from dataclasses import dataclass
import re
from urllib.parse import unquote_plus

_URL_RE = re.compile(r'https?://[^\s<>]+', re.IGNORECASE)


@dataclass(frozen=True)
class PreparedSourceUrls:
    body: str
    urls: tuple[str, ...]
    instructions: tuple[dict[str, object], ...]


def prepare_source_urls(body: str) -> PreparedSourceUrls:
    matches = list(_URL_RE.finditer(body))
    urls = []
    instructions = []
    replacements = []
    for index, match in enumerate(matches, 1):
        original = match.group().rstrip('),.;]')
        before_fragment, fragment_separator, fragment = original.partition('#')
        base, query_separator, query = before_fragment.partition('?')
        kept = []
        removed = False
        for entry in query.split('&') if query_separator else ():
            name, _, value = entry.partition('=')
            decoded_name, decoded_value = unquote_plus(name), unquote_plus(value)
            if any(char in decoded_name + decoded_value for char in '{}'):
                instructions.append({'source_url_index': index,
                                     'parameter': decoded_name, 'value': decoded_value})
                removed = True
            else:
                kept.append(entry)
        cleaned = original
        if removed:
            cleaned = base + ('?' + '&'.join(kept) if kept else '')
            if fragment_separator:
                cleaned += '#' + fragment
        urls.append(cleaned)
        replacements.append((match.start(), match.start() + len(original), cleaned))
    prepared_body = body
    for start, end, cleaned in reversed(replacements):
        prepared_body = prepared_body[:start] + cleaned + prepared_body[end:]
    return PreparedSourceUrls(prepared_body, tuple(urls), tuple(instructions))
