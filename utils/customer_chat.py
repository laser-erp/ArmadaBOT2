"""Заказчик в Telegram/MAX (Евгений 7.12: «отправку документов в различные мессенджеры — делай»). Бот не может написать
человеку первым — поэтому заказчику отправляем ссылку-приглашение: t.me/<бот>?start=c_<ИНН> или max.ru/<бот>?start=c_<ИНН>.
Открыл → чат привязан к ИНН (bank_store 'customer_chats': {ИНН: [{'vid', 'name', 'at'}]}) — дальше документы ему туда."""
import datetime

from utils import bank_store

KEY = 'customer_chats'
PREFIX = 'c_'


def link(inn, vid, name=''):
    data = bank_store.load(KEY)
    rows = [r for r in data.get(str(inn), []) if r.get('vid') != vid]
    rows.append({'vid': vid, 'name': name, 'at': datetime.datetime.now().isoformat(timespec='minutes')})
    data[str(inn)] = rows
    bank_store.save(KEY, data)


def chats(inn):
    return [r['vid'] for r in bank_store.load(KEY).get(str(inn), [])] if inn else []


def inn_of(vid):
    """ИНН заказчика, чей это чат, или ''."""
    for inn, rows in bank_store.load(KEY).items():
        if any(r.get('vid') == vid for r in rows):
            return inn
    return ''


def linked():
    """[(ИНН, название)] заказчиков, у кого есть чат с ботом."""
    out = []
    for inn, rows in bank_store.load(KEY).items():
        if rows:
            out.append((inn, bank_store.client(inn).get('name') or rows[-1].get('name') or inn))
    return out


def links(inn, tg_user, max_user=''):
    """Ссылки-приглашения → [(мессенджер, url)]."""
    out = [('Telegram', f'https://t.me/{tg_user}?start={PREFIX}{inn}')] if tg_user else []
    if max_user:
        out.append(('MAX', f'https://max.ru/{max_user}?start={PREFIX}{inn}'))
    return out
