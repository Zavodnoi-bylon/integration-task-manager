"""Apply the same narrow contract/prompt fix to checkout and live Kalisto code."""
PATTERN='''_BARE_PLACEHOLDER_RE = re.compile(
    r"(?:your|ваш[аеи]?)(?:param(?:eter)?s?|value|click(?:id)?|"
    r"web(?:master)?(?:id)?|buyer(?:id)?|referrer|creative|adset|"
    r"параметр[ыа]?|значени[ея]|клик(?:id|ид)?|(?:id|ид|айди)клика|"
    r"веб(?:id|ид)?|(?:id|ид|айди)веба|баер(?:id|ид)?|(?:id|ид|айди)баера)",
    re.IGNORECASE,
)
'''
HELPERS='''def _is_exact_dynamic_placeholder(value: str) -> bool:
    # Detect complete instruction labels, not substrings of static IDs/values.
    compact = re.sub(r"[\\s_-]+", "", value)
    return bool(_EXACT_RAW_PLACEHOLDER_RE.fullmatch(value) or _BARE_PLACEHOLDER_RE.fullmatch(compact))


def removable_placeholder_parameters(
    source_urls: tuple[str, ...], *, advertiser_url_parameters: str = "",
) -> list[dict[str, object]]:
    """Tell the model which complete placeholders the existing tail replaces."""
    if not _has_dynamic_advertiser_tail(advertiser_url_parameters) or _has_continuation_advertiser_tail(advertiser_url_parameters):
        return []
    owned = advertiser_owned_parameters(advertiser_url_parameters)
    return [
        {"source_url_index": index, "parameter": parameter, "placeholder": value}
        for index, url in enumerate(source_urls, start=1)
        for parameter, value in parse_qsl(urlsplit(url).query, keep_blank_values=True)
        if parameter.casefold() not in owned and not _EXTERNAL_ID_RE.search(value)
        and _is_exact_dynamic_placeholder(value)
    ]


'''
PROMPT='''

## Complete instruction placeholders without braces

Значение query-параметра может быть целой инструкцией-заглушкой без фигурных
скобок: `ВАШПАРАМЕТР`, `ВАШ_ПАРАМЕТР`, `ваш-параметр`, `YOUR_PARAMETER`,
`YOUR_CLICK_ID`. Регистр и разделители не превращают такую заглушку в static value.
Это правило относится ко всему значению, а не к части реального ID или composite.

`SERVER_CONFIG_JSON.removable_placeholder_parameters`, если присутствует, —
доверенный список заглушек, которые разрешено удалить при текущем динамическом
хвосте Advertiser. `source_url_index` начинается с1 и указывает на исходный URL;
`parameter` и `placeholder` задают имя и полное исходное значение. Удали целиком
именно эти query-элементы. Полные advertiser-owned параметры по-прежнему удаляются
по их именам независимо от значения. Сам хвост в Destination не добавляй.

Не возвращай такой placeholder как готовое значение. Если динамический хвост
не настроен или это continuation-хвост без однозначного mapping — не угадывай:
верни warning `missing_placeholder_mapping`. Сохраняй все настоящие static values,
host/path/fragment, порядок и percent encoding остальных элементов. Нельзя
вырезать совпавшее слово из составного значения или удалять обычные `sub3=fb`,
`sub5=slot`, числовые IDs только из-за имени параметра.
Исключение `destination_url_policy=source_passthrough` остаётся без изменений:
исходные URL нового рекламодателя Mephisto возвращаются буквально.
'''

def contract(source):
    anchor='_WARNING_RE = re.compile(r"[a-z0-9_]{1,128}")'
    assert source.count(anchor)==1
    source=source.replace(anchor,anchor+'\n'+PATTERN)
    anchor='    result_pairs = parse_qsl(result.query, keep_blank_values=True)'
    assert source.count(anchor)==1
    source=source.replace(anchor,anchor+'''
    if any(_is_exact_dynamic_placeholder(value) for _, value in result_pairs):
        raise DestinationContractError(
            "Destination URL contains an unresolved placeholder",
            code="unresolved_placeholder",
        )''')
    anchor='        if _EXACT_RAW_PLACEHOLDER_RE.fullmatch(value):'
    assert source.count(anchor)==1
    source=source.replace(anchor,'        if _is_exact_dynamic_placeholder(value):')
    anchor='def contains_external_id(url: str) -> bool:'
    assert source.count(anchor)==1
    return source.replace(anchor,HELPERS+anchor)

def service(source):
    anchor='    extract_source_urls,'
    assert source.count(anchor)==1
    source=source.replace(anchor,anchor+'\n    removable_placeholder_parameters,')
    anchor='        if preserve_source_urls:\n            advertiser_context["destination_url_policy"] = "source_passthrough"'
    assert source.count(anchor)==1
    return source.replace(anchor,'''        if not preserve_source_urls:
            removable = removable_placeholder_parameters(
                expected_source_urls if expected_source_urls is not None else extract_source_urls(source_body),
                advertiser_url_parameters=url_parameters,
            )
            if removable:
                advertiser_context["removable_placeholder_parameters"] = removable
'''+anchor)

def prompt(source):
    assert '## Complete instruction placeholders without braces' not in source
    return source+PROMPT
