"""Shared human-written translations for UI and exported review snapshots."""
import json
from pathlib import Path
import re

CATALOG = json.loads((Path(__file__).parent / 'static' / 'translations.json').read_text(encoding='utf-8'))
PATTERNS = [(re.compile(pattern), template) for pattern, template in CATALOG['patterns']]
MESSAGE_KEYS = sorted(CATALOG['messages'], key=len, reverse=True)


def translate(value, language='en', depth=0):
    text = str(value)
    if language != 'en':
        return text
    if text in CATALOG['messages']:
        return CATALOG['messages'][text]
    if depth > 8 or not re.search(r'[\u3400-\u9fff]', text):
        return text
    for pattern, template in PATTERNS:
        match = pattern.fullmatch(text)
        if match:
            return re.sub(r'\{(\d+)\}', lambda item: translate(match[int(item[1])], language, depth + 1), template)
    for source in MESSAGE_KEYS:
        if text.startswith(source + ' · '):
            return CATALOG['messages'][source] + ' · ' + translate(text[len(source) + 3:], language, depth + 1)
    for separator in [' · ', '：', '、', ' / ']:
        if separator in text:
            before, after = text.split(separator, 1)
            return translate(before, language, depth + 1) + {'：': ': ', '、': ', '}.get(separator, separator) + translate(after, language, depth + 1)
    return text
