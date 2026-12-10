"""Токен API трекинга Почты — из письма «Отправить настройки на e-mail» (Евгений 1.12: «может через почтовый сервер
бот заберёт?»). Кабинет «Почта Бизнес» → Интеграция: письмо с настройками приходит на почту (или его пересылают на
info@/buh@) — бот достаёт токен, хранит только на сервере (files/pochta_token.json, не в git и не в чате), пробует
запрос по треку и присылает админу итог. Описание API снаружи закрыто (403) — пробуем обычные виды запроса,
ответы Почты (без токена) — в files/pochta_probe.txt для Claude."""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, 'files', 'pochta_token.json')
PROBE = os.path.join(ROOT, 'files', 'pochta_probe.txt')
URL = 'https://postapi.pochta.ru/tracking/api/external/v1/info'
TRACK = '19435556026880'  # «Ракета», 01.12


def find(text):
    """Токен трекинга (вида eyJ….….…) из текста письма; '' — нет."""
    m = re.search(r'eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}', text or '')
    return m.group(0) if m else ''


def load():
    try:
        with open(PATH, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(**data):
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    merged = {**load(), **data}  # 1.12: прочитать ДО open(…, 'w') — иначе файл уже пуст и прошлые ключи терялись
    with open(PATH, 'w', encoding='utf-8') as f:
        json.dump(merged, f)
    os.chmod(PATH, 0o600)


def variants(token):
    """По спецификации «Единичный доступ» (фото Евгения 1.12): GET ?barcodeList=, Authorization: ApiKey токен."""
    h = {'Authorization': f'ApiKey {token}', 'Content-Type': 'application/json', 'Language': 'RU'}
    yield 'GET barcodeList (ApiKey)', 'GET', {'params': {'barcodeList': TRACK}, 'headers': h}


def probe(token):
    """→ вариант запроса, на который Почта ответила 200, или ''. Ответы (без токена) — в files/pochta_probe.txt."""
    import requests
    lines, good = [], ''
    for name, method, kw in variants(token):
        try:
            r = requests.request(method, URL, timeout=30, **kw)
            lines.append(f'== {name}: {r.status_code}\n{r.text.replace(token, "***")[:700]}\n')
            if r.status_code == 200 and not good:
                good = name
        except Exception as e:
            lines.append(f'== {name}: ошибка {type(e).__name__}\n')
    os.makedirs(os.path.dirname(PROBE), exist_ok=True)
    with open(PROBE, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))
    return good


def from_letter(letter):
    """Письмо с настройками API Почты → текст админу или '' (не такое письмо)."""
    text = letter.get('full') or letter.get('body') or ''
    if 'pochta.ru' not in text and 'pochta.ru' not in str(letter.get('from')):
        return ''
    token = find(text)
    if not token:  # письмо от Почты про API, но токена трекинга (eyJ…) в нём нет — сказать, а не молчать
        return ('📬 Пришло письмо Почты с настройками API, но токена трекинга в нём нет (там, видимо, ключ «Почта '
                'Бизнес»). Токен трекинга — вкладка «API Трекинга»; можно ввести на сервере: '
                'deploy/probe_pochta_token.py.') if re.search(r'(?i)токен|token|api', text) else ''
    good = probe(token)
    save(token=token, mode=good)
    return ('📬 Получил из письма токен API трекинга Почты и сохранил на сервере (в чат его не пишу).\n'
            + (f'✅ Почта отвечает ({good}) — Claude подключит проверку треков.' if good else
               '⚠️ Пробный запрос по треку «Ракеты» Почта пока не приняла — ответы сохранил, Claude разберёт '
               '(возможно, в кабинете ещё не назначен лимит запросов: «0 из 0»).'))
