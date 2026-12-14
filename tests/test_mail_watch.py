"""Почта заявок без сети: письмо с заявкой, карточкой и прочим — бот разбирает сам. Запуск: python tests/test_mail_watch.py"""
import asyncio
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    IMAP_USER='info@armada.sx', IMAP_PASSWORD='x', SMTP_USER='buh@armada.sx', SMTP_PASSWORD='y')
sys.modules['config'] = cfg
import gspread
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import zayavka_store as store, bank_store, mailbox
store.BASE = tempfile.mkdtemp(); bank_store.BASE = tempfile.mkdtemp()
bank_store._to_sheet = lambda *a: None
from utils import pay_cal; pay_cal.push = lambda *a, **k: None  # 26.11: и без календаря
import handlers.admin.mail_watch as mw
mw.DIR = tempfile.mkdtemp()

assert mailbox.boxes() == [('mail.armada.sx', 'info@armada.sx', 'x'), ('mail.armada.sx', 'buh@armada.sx', 'y')]
SENT = []


class Bot(dict):
    async def send_message(self, chat, text, **kw): SENT.append((chat, text))


def file(name, text):
    p = os.path.join(mw.DIR, name)
    open(p, 'w', encoding='utf-8').write(text)
    return (name, p)


ZV = '\n'.join(['ДОГОВОР-ЗАЯВКА №5 от 25.11.2026', 'Заказчик: ООО Ромашка ИНН 7801234567',
                'Дата и время подачи под погрузку: 27.11.2026 к 10:00', 'Адрес места погрузки: г.СПб, ул. Салова, д.27',
                'Адрес места выгрузки: г.СПб, Московский пр., д.65', 'Ставка за перевозку: 9 000 руб. без НДС'])
CARD = ('Полное наименование | ООО «Ромашка»\nИНН | 7801234567\nКПП | 780101001\nЮридический адрес | 190000, СПб, Невский 1\n'
        'Расчетный счет | 40702810900000001234\nБанк | ПАО Сбербанк\nБИК | 044030653\nКорр. счет | 30101810500000000653')
BILL = ('ООО "Банк Точка"\nБИК 044525104\nСч. № 30101810745374525104\nИНН 7802655283 КПП 781001001\n'
        'Сч. № 40702810520000012345\nСчет на оплату № 77 от 25 ноября 2026 г.\nПоставщик: ООО «АРМАДА»\n'
        'Покупатель: ИП Лунев Алексей Владимирович, ИНН 761002429796')
calls = []


def fake_fetch(last, d, box=None):
    calls.append((box[1], last))
    if box[1] == 'buh@armada.sx':
        if last is None:
            return 5, []
        return 6, [{'uid': 6, 'from': 'ИП Лунев <evro-fura@mail.ru>', 'subject': 'Re: Счёт №77 и акт №77 от ООО «Армада»',
                    'files': [], 'message_id': '<q1@mail.ru>', 'reply_to': 'evro-fura@mail.ru', 'in_reply_to': '<x@armada.sx>',
                    'body': 'Добрый день! В акте неверная дата выгрузки, исправьте на 26.11'},
                   # 26.11: наша же копия письма со счётом (Bcc) с PDF — не должна стать «карточкой Банк Точка»
                   {'uid': 7, 'from': 'ООО «АРМАДА» <buh@armada.sx>', 'subject': 'Счёт №77 и акт №77 от ООО «АРМАДА»',
                    'message_id': '<own@armada.sx>', 'files': [file('bill.txt', BILL)]}]
    if last is None:
        return 10, []
    return 11, [{'uid': 11, 'from': 'Ромашка <log@romashka.ru>', 'subject': 'Заявка на 27.11',
                 'files': [file('zayavka.txt', ZV), file('card.txt', CARD)]},
                {'uid': 12, 'from': 'Спам <a@b.c>', 'subject': 'Счёт за рекламу', 'files': [file('x.txt', 'просто текст')]}]


mailbox.fetch_new = fake_fetch
# 14.12: чтение почты идёт в отдельном процессе (mail_proc.fetch_new) — в тесте подменяем его тем же fake_fetch
from utils import mail_proc


async def fake_fetch_proc(box, last_uid, folder, timeout=120):
    last, letters = fake_fetch(last_uid, folder, box)
    return {'last': last, 'letters': letters}


mail_proc.fetch_new = fake_fetch_proc


class DB:
    async def __aenter__(self): return None
    async def __aexit__(self, *a): return False


async def get_users(db): return [types.SimpleNamespace(user_id=555, username='Иванов')]
import utils.db_query
utils.db_query.get_users = get_users


async def main():
    bot = Bot(session_factory=lambda: DB())
    await mw.check_job(bot)  # первый раз — только запомнить, что уже было
    assert calls == [('info@armada.sx', None), ('buh@armada.sx', None)] and SENT == [], calls
    assert bank_store.load('mail')['info@armada.sx']['last_uid'] == 10 and bank_store.load('mail')['buh@armada.sx']['last_uid'] == 5
    await mw.check_job(bot)
    texts = [t for c, t in SENT]
    assert any(t.startswith('📧 Новая заявка из почты (info@armada.sx)') and 'Салова' in t and 'Кому отправить' in t for t in texts), texts
    assert any(t.startswith('🏢 Карточка: ООО «Ромашка» (ИНН 7801234567)') for t in texts), texts
    assert any('Счёт за рекламу' in t and '📎 x.txt — не понял, что это' in t for t in texts), texts
    assert bank_store.client('7801234567')['req']['accountId'] == '40702810900000001234/044030653'
    assert bank_store.client('7801234567')['email'] == 'log@romashka.ru'  # 30.11: почта — с которой пришло письмо
    assert not os.listdir(mw.DIR), 'вложения удалены'
    assert not any('Банк Точка' in t for t in texts) and not bank_store.client('761002429796'), texts
    # и сам счёт, даже пришедший от заказчика вложением, — не карточка
    from handlers.admin.bank_card import try_card
    assert await try_card(None, BILL, {}) is False
    # 25.11: ответ заказчика на счёт — в бот с текстом и «✍️ Ответить»
    assert any(t.startswith('✉️ Ответ на «Счёт №77 и акт №77 от ООО «Армада»»') and 'неверная дата выгрузки' in t
               and 'evro-fura@mail.ru' in t for t in texts), texts
    assert bank_store.load('mail_replies')['1']['message_id'] == '<q1@mail.ru>'
    import email
    from utils.mailbox import body_text
    msg = email.message_from_bytes(('Subject: Re: x\nContent-Type: text/plain; charset=utf-8\n'
                                    'Content-Transfer-Encoding: 8bit\n\nВопрос по акту\n\n'
                                    '25.11.2026, buh@armada.sx писал:\n> Направляем счёт').encode('utf-8'))
    assert body_text(msg) == 'Вопрос по акту', body_text(msg)
    # 26.11: Roundcube — ответ под цитатой, строка «… писал(а) 25.11.2026 23:24:»
    msg = email.message_from_bytes(('Subject: Re: x\nContent-Type: text/plain; charset=utf-8\n'
                                    'Content-Transfer-Encoding: 8bit\n\n'
                                    'ООО «Армада» писал(а) 25.11.2026 23:24:\n> Направляем счёт\n> №77\n\n'
                                    'Нужно поправить дату выгрузки').encode('utf-8'))
    assert body_text(msg) == 'Нужно поправить дату выгрузки', body_text(msg)
    # 1.12: Яндекс Почта с телефона — цитата без «>», с «Кому:/Тема:/08:12, … <info@armada.sx>:», HTML-сущности
    msg = email.message_from_bytes(('Subject: Re: x\nContent-Type: text/plain; charset=utf-8\n'
                                    'Content-Transfer-Encoding: 8bit\n\n'
                                    'Пилорама заезд через заправку\n\n+79522123194\nКонтакт и ТТН даст\n\n\n'
                                    'Кому: "mail.raketa@yandex.ru" &lt;mail.raketa@yandex.ru&gt;;\nТема: Данные перевозчика;\n'
                                    '08:12, 1 декабря 2026 г., "ООО «АРМАДА»" &lt;info@armada.sx&gt;:\n\nДобрый день!\n'
                                    '&#x1f4ce;  Договор аренды ТС').encode('utf-8'))
    got = body_text(msg)
    assert got == 'Пилорама заезд через заправку\n\n+79522123194\nКонтакт и ТТН даст', got
    print('OK')


asyncio.run(main())
