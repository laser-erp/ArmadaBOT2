"""Разово 3.12 (Евгений: «m.skudina@altlines.ru» — «Альтернативные линии Северо-Запад», ИНН 7805789366): почта
в карточку заказчика — по ней бот спросит дату оплаты по рейсу 18.11 (заказ №4). В листе «Заказчики» — тоже (M8)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); os.chdir(ROOT)
from utils import bank_store  # noqa: E402

data = bank_store.load('clients')
rec = data.setdefault('7805789366', {})
rec['email'] = 'm.skudina@altlines.ru'
rec.setdefault('name', 'ООО «Альтернативные линии Северо-Запад»')
bank_store.save('clients', data)
print('Альтернативные линии: почта', rec['email'])
