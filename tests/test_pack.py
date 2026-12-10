"""Пакет «Данные перевозчика»: файлы по видам → письмо (📎 строки, вложения, подпись директора). Запуск: python tests/test_pack.py"""
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(DATABASE_URL='postgresql+asyncpg://u:p@localhost/x', GS_macros='', GS_table='', admin=[1],
                    bot_api='123:ABC', employees=[], host='', name='', password='', port='', token='', user='',
                    SMTP_USER='buh@armada.sx', SMTP_PASSWORD='p', IMAP_USER='info@armada.sx', IMAP_PASSWORD='i')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import pack_store, mailer, mail_sign, bot_settings  # noqa: E402

pack_store.DIR = tempfile.mkdtemp()
bot_settings.PATH = os.path.join(tempfile.mkdtemp(), 's.json')
assert pack_store.items() == []
for label, ext in (('СТС', '.jpg'), ('СТС', '.jpg'), ('Водительское удостоверение', '.jpg'),
                   ('Водительское удостоверение', '.jpg'), ('Карточка организации', '.docx'), ('Договор аренды ТС', '.pdf')):
    open(pack_store.add(label, ext), 'wb').write(b'x')
subject, intro, rows, outro, files = pack_store.letter('М 277 НО 198', 'Наволоцкий Е.Н.')
assert subject == 'Данные перевозчика ООО «АРМАДА» — а/м М 277 НО 198, водитель Наволоцкий Е.Н.', subject
assert '(а/м М 277 НО 198, водитель Наволоцкий Е.Н.):' in intro, intro
assert rows == ['Договор аренды ТС', 'СТС — с двух сторон', 'Водительское удостоверение — с двух сторон',
                'Карточка организации ООО «АРМАДА» (Word)'], rows
names = [n for n, p in files]
assert names == ['Договор аренды ТС М 277 НО 198.pdf', 'СТС М 277 НО 198 лицевая.jpg', 'СТС М 277 НО 198 оборот.jpg',
                 'Водительское удостоверение Наволоцкий лицевая.jpg', 'Водительское удостоверение Наволоцкий оборот.jpg', 'Карточка организации.docx'], names
sign = mail_sign.info_text()
assert mailer.settings('info') == ('mail.armada.sx', 'info@armada.sx', 'i')
m = mailer.build('a@b.ru', subject, intro, [(n, b'x') for n in names], '', (intro, rows, outro), sign, 'info')
assert m['From'] == 'ООО «АРМАДА» <info@armada.sx>' and m['Bcc'] == 'info@armada.sx', m['From']
h = m.get_body(('html',)).get_content()
assert 'Генеральный' not in h and 'info@armada.sx · armada.sx' in h and '📎&nbsp; СТС — с двух сторон' in h and 'Бухгалтерия' not in h, h
kinds = [p.get_content_type() for p in m.iter_attachments()]
assert kinds[0] == 'application/pdf' and kinds[1] == 'image/jpeg' and 'wordprocessingml' in kinds[-1], kinds
from handlers.admin.pack import EMAIL  # noqa: E402
assert EMAIL.search('Иван, почта logist.spb@cargo-co.ru спасибо').group() == 'logist.spb@cargo-co.ru'
pack_store.drop('СТС')  # «➕ СТС» — стороны заново
assert [x['label'] for x in pack_store.items()].count('СТС') == 0 and len(pack_store.items()) == 4
from handlers.admin.pack_upload import steps_for, ALL  # noqa: E402
assert [s[1] for s in steps_for('СТС')] == ['СТС — лицевую сторону', 'СТС — оборотную сторону']
assert len(ALL) == 6 and steps_for('Другое') == [('Другое', '«Другое» — фото или файл')]
from handlers.admin.pack_upload import missing, status  # noqa: E402
assert [x[1] for x in missing()] == ['СТС — лицевую сторону', 'СТС — оборотную сторону'], missing()
assert '⬜ СТС — нет' in status() and '✅ Договор аренды ТС' in status()
open(pack_store.add('СТС', '.jpg'), 'wb').write(b'x')
assert [x[1] for x in missing()] == ['СТС — оборотную сторону'] and 'нет оборотной стороны' in status()
assert missing(skip=['СТС']) == []
try:  # HEIC с iPhone → JPEG
    import pillow_heif
    from PIL import Image
    pillow_heif.register_heif_opener()
    hp = pack_store.add('Другое', '.heic')
    Image.new('RGB', (100, 80), (200, 0, 0)).save(hp, format='HEIF')
    new = pack_store.shrink(hp)
    assert new.endswith('.jpg') and os.path.exists(new) and not os.path.exists(hp)
    assert any(x['path'] == new for x in pack_store.items())
except ImportError:
    print('pillow-heif нет — HEIC не проверен')
from PIL import Image  # noqa: E402
big = os.path.join(pack_store.DIR, 'big.jpg')
Image.effect_noise((4000, 3000), 80).convert('RGB').save(big, 'JPEG', quality=98)
before = os.path.getsize(big)
assert before > 800_000
pack_store.shrink(big)
assert os.path.getsize(big) < before / 2 and max(Image.open(big).size) == 2400, os.path.getsize(big)
pack_store.clear()
assert pack_store.items() == []
print('OK')
