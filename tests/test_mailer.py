"""Письмо со счётом от buh@armada.sx и подпись/печать на PDF. Запуск: python tests/test_mailer.py"""
import os
import sys
import tempfile
import types

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules['config'] = types.SimpleNamespace(SMTP_USER='buh@armada.sx', SMTP_PASSWORD='p', admin=[1])
from utils import mailer, pdf_brand  # noqa: E402

assert mailer.settings() == ('mail.armada.sx', 'buh@armada.sx', 'p')
m = mailer.build('buh@romashka.ru', 'Счёт №77 от ООО «Армада»', 'текст', [('Счёт №77 ООО Армада.pdf', b'%PDF-1.4 x')])
assert m['From'] == 'ООО «АРМАДА» <buh@armada.sx>' and m['Bcc'] == 'buh@armada.sx' and m['To'] == 'buh@romashka.ru', m['From']
att = [p for p in m.iter_attachments()]
assert len(att) == 1 and att[0].get_filename() == 'Schet_77_OOO_Armada.pdf' and att[0].get_content() == b'%PDF-1.4 x'
pdf_brand.DIR = tempfile.mkdtemp()
assert pdf_brand.apply(b'%PDF same') == b'%PDF same'  # картинок нет — PDF как есть
# 26.11: HTML-версия с логотипом внутри письма и подписью из настроек
from PIL import Image  # noqa: E402
import io  # noqa: E402
from utils import bot_settings, mail_sign  # noqa: E402
bot_settings.PATH = os.path.join(tempfile.mkdtemp(), 's.json')
buf = io.BytesIO(); Image.new('RGBA', (10, 10), (200, 0, 0, 255)).save(buf, 'PNG')
open(os.path.join(pdf_brand.DIR, 'logo.png'), 'wb').write(buf.getvalue())
body = mail_sign.add('Здравствуйте!\n\nНаправляем счёт №77.\nСумма: 8 000 ₽ без НДС.')
assert body.endswith('--\nС уважением,\nБухгалтерия АРМАДА\nООО «АРМАДА»\n+7 965 073-00-02\nbuh@armada.sx · armada.sx\n' + mail_sign.ETRN), body
m = mailer.build('a@b.ru', 'Счёт №77', body, [('Счёт.pdf', b'%PDF-1.4 x')])
h = m.get_body(('html',)).get_content()
assert 'cid:logo' in h and '8 000 ₽ без НДС' in h and 'ИНН 7802655283' in h and 'С уважением' in h and 'tel:+79650730002' in h and '#E5242A' in h, h
assert h.count('С уважением') == 1 and '2MH019F6C4D60DA7800849C0EEB5B5E7AB8' in h and 'Наш оператор' in h and h.count('2MH019F6C4D60DA7800849C0EEB5B5E7AB8') == 1  # плашка ЭТрН отдельно, не дублируется в панели подписи
assert m.get_body(('plain',)).get_content().startswith('Здравствуйте!')
assert any(p.get_content_type() == 'image/png' for p in m.walk())
assert len(list(m.iter_attachments())) == 1
open(os.path.join(tempfile.gettempdir(), 'mail_preview.html'), 'w', encoding='utf-8').write(h)
# 26.11: письмо «Документы по заказу» по образцу Евгения
from utils import doc_letter  # noqa: E402
info = {'number': '409', 'number_date': '20.11.2026', 'track_id': '13', 'route': 'Индустриальный 63 Дорхан - Шуваловский 32',
        'unload_date': '23.11.2026'}
doc = {'bill': 'B', 'act': 'A', 'bill_no': '79', 'amount': 6000, 'doc_date': '2026-11-23', 'due': '2026-12-07'}
subj, intro, items, outro = doc_letter.build(info, doc, scans=2)
assert subj == 'Документы по заказу №409 от 20.11.2026', subj
assert 'маршрут: Индустриальный 63 Дорхан → Шуваловский 32, дата перевозки 23.11.2026' in intro, intro
assert items == ['Счёт №79 от 23.11.2026 — 6 000 ₽', 'Акт / УПД №79 от 23.11.2026', 'Транспортная накладная (ЭТрН) — 2 стр.'], items
assert 'срок — до 07.12.2026.' in outro and 'Просим подтвердить получение' in outro
m = mailer.build('a@b.ru', subj, mail_sign.add(doc_letter.plain(intro, items, outro)),
                 [('ТрН стр.1.jpg', b'x')], '', (intro, items, outro))
h = m.get_body(('html',)).get_content()
assert '📎&nbsp; Счёт №79' in h and '<b>до 07.12.2026</b>' in h and 'Бухгалтерия АРМАДА' in h, h
assert [p.get_content_type() for p in m.iter_attachments()] == ['image/jpeg']
open(os.path.join(tempfile.gettempdir(), 'mail_docs.html'), 'w', encoding='utf-8').write(h)
mail_sign.save('С уважением,\nЕвгений, директор\n\n+7 900 000-00-00')
assert mail_sign.text() == 'С уважением,\nЕвгений, директор\n\n+7 900 000-00-00\n' + mail_sign.ETRN  # строка про ЭТрН — в любой подписи, один раз
print('OK')

# 1.12: имена вложений латиницей — почта iPhone не показывает русские (RFC 2231) имена: «mime-attachment.jpg»
from utils.mailer import latin  # noqa: E402
assert latin('Заказ 17 — документ 1.jpg') == 'Zakaz_17_dokument_1.jpg', latin('Заказ 17 — документ 1.jpg')
assert latin('Счёт №80 ООО АРМАДА.pdf') == 'Schet_80_OOO_ARMADA.pdf', latin('Счёт №80 ООО АРМАДА.pdf')
print('OK латиница')
