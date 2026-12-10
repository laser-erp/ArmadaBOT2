"""7.12: письма не от заказчиков — счёт, уведомление, чек, реклама. Без сети. Запуск: python tests/test_mail_kind.py"""
import asyncio
import os
import sys
import tempfile
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], token='', GS_table='', GS_macros='')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import mail_kind as mk  # noqa: E402
import utils.learn_log as ll  # noqa: E402
NOTES = []
ll.note = lambda *a, **k: NOTES.append(a)

gsi = {'from': 'noreply@spb-rent.info', 'subject': 'Личный кабинет арендатора: дебиторская задолженность', 'files': [],
       'body': 'Дебиторская задолженность по условиям договора аренды: Договор аренды б/н от 01.09.2026 (25,5 кв.м.) перед '
               'арендодателем ГСИ ООО. Аренда: 16 239.40 руб. Коммунальные услуги: 0.00 руб. Итого: 16 239.42 руб.'}
i = mk.classify(gsi)
assert i['kind'] == 'bill' and i['sum'] == '16 239,42' and 'ГСИ' in i['who'], i
assert mk.text_for(gsi, i).startswith('🧾 Счёт к оплате — Аренда офиса (ГСИ): 16 239,42 ₽')
ati = {'from': '"ATI.SU" <no-reply@ati.su>', 'subject': 'Платный доступ закончится через несколько дней', 'files': [],
       'body': 'Продлите платный доступ к ATI.SU 08 дек 2026 г. перестанут действовать ваши лицензии: Грузы по России.'}
i = mk.classify(ati)
assert i['kind'] == 'notice' and i['due'] == '08 дек 2026', i
assert mk.text_for(ati, i) == 'ℹ️ ATI.SU: Платный доступ закончится через несколько дней (срок 08 дек 2026)'
ofd = {'from': 'Платформа ОФД <noreply@chek.pofd.ru>', 'subject': 'Чек. ООО «КЕХ ЕКОММЕРЦ»', 'files': [],
       'body': 'Итого: 1 350.00 ₽'}
assert mk.classify(ofd)['kind'] == 'receipt' and mk.classify(ofd)['sum'] == '1 350,00'
SENT = []


class Adm:
    async def answer(self, text, **kw):
        SENT.append((text, kw))


assert asyncio.run(mk.handle(Adm(), {'from': 'Авито <advt@avito.ru>', 'subject': 'Розыгрыш', 'files': [], 'body': ''}))
assert mk.classify({'from': 'noreply@avito.ru', 'subject': 'Закрывающие документы по договору с ООО КЕХ еКоммерц', 'files': [], 'body': ''})['kind'] == 'docs'
assert mk.classify({'from': 'Авито <tools@avito.ru>', 'subject': 'Не хватит денег для оплаты тарифа', 'files': [], 'body': ''})['kind'] == 'notice'
assert SENT == [] and NOTES
assert asyncio.run(mk.handle(Adm(), ofd)) and SENT[-1][1]['reply_markup'].inline_keyboard[0][0].callback_data == 'expense_start'
mk._llm = lambda letter: None  # незнакомый без нейросети — как раньше
assert not asyncio.run(mk.handle(Adm(), {'from': 'x@client.ru', 'subject': 'Заявка', 'files': [], 'body': ''}))
bank_store.save('clients', {'1': {'email': 'buh@client.ru'}})  # заказчик — всегда как раньше
assert mk.classify({'from': 'buh@client.ru', 'subject': 'Счёт', 'body': 'Итого 100 руб.'})['kind'] == 'work'
assert asyncio.run(mk.handle(Adm(), gsi))  # 7.12: счёт — в учёт и кнопки платёжки
datas = [b.callback_data for row in SENT[-1][1]['reply_markup'].inline_keyboard for b in row]
assert datas == ['sb_pp_1', 'sb_paid_1', 'sb_skip_1'] and '16 239,42' in SENT[-1][0], datas
bank_store.save('clients', {'7710668349': {'email': 'noreply@avito.ru'}})  # 8.12: поставщик по ошибке «заказчик»
assert mk.classify({'from': '<noreply@avito.ru>', 'subject': 'Закрывающие документы по договору с ООО КЕХ еКоммерц', 'files': [], 'body': ''})['kind'] == 'docs'
print('OK')

# 7.12: служебные адреса не предлагаются в «кому отправить документы» (скрин Евгения 20:09)
for bad in ('noreply@spb-rent.info', 'tools@avito.ru', 'eruz@zakupki.gov.ru', 'no-reply@ati.su', 'Robot <no-reply@x.ru>', 'mailer-daemon@yandex.ru'):
    assert mk.is_system(bad), bad
for good in ('k79812039101@yandex.ru', 'mail.raketa@yandex.ru', 'manager02@veterexpress.com', 'm.skudina@altlines.ru', 'evg_nav@mail.ru'):
    assert not mk.is_system(good), good
print('OK is_system')
