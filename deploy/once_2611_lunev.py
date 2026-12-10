"""Разово 26.11: бот прочитал нашу же копию письма со счётом №77 (Bcc в buh@) как «карточку ООО "Банк Точка"»
и записал Луневу (ИНН 761002429796) наши КПП/счёт/банк. Возвращаем имя, убираем только то, что совпало с нашим."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store  # noqa: E402

INN, NAME, OUR_KPP = '761002429796', 'ИП Лунев Алексей Владимирович', '781001001'
clients = bank_store.load('clients')
rec = clients.get(INN)
if rec:
    our = bank_store.load('state').get('account', '')
    if 'банк' in (rec.get('name') or '').lower() or not rec.get('name'):
        rec['name'] = NAME
    req = rec.get('req', {})
    if req.get('kpp') == OUR_KPP or len(INN) == 12:  # у ИП КПП нет
        req.pop('kpp', None)
    if our and req.get('accountId') == our:  # наш р/с — не его; банк и к/с из той же «карточки»
        for k in ('accountId', 'bankName', 'bankCorrAccount'):
            req.pop(k, None)
    rec['req'] = req
    bank_store.save('clients', clients)
    print('Лунев:', rec.get('name'), sorted(req))
names = bank_store.load('names')
bad = [k for k, v in names.items() if 'банк' in k and v == INN]
for k in bad:
    names.pop(k)
bank_store.save('names', names)
print('убрал имена:', bad)
