"""Поля из настоящих заявок (Евгений 24.11). В tests/zayavki/ — распознанный текст, телефоны, паспорт и счета закрыты.
Запуск: python3 tests/test_zayavka_fields.py"""
import datetime
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from utils.zayavka_fields import parse

D = datetime.date
WANT = {
    'lunev_pdf': dict(date=D(2026, 11, 25), time='09:15', customer='ИП Лунев Алексей Владимирович', inn='761002429796',
                      price=8000, nds='без НДС', car='М277НО198', load='Волго-Донской', unload='Ольгинская', unload_contact='Транспортной накладной',
                      cargo='Керам.плитка'),
    'mironchuk_foto': dict(date=D(2026, 11, 24), time='09:00', inn='781141917507', customer='ИП Мирончук Константин Олегович', price=9000, nds='без НДС',
                           car='М277НО198', load='г.СПБ, пр. Девятого Января', unload='Большевиков', cargo='Оборудование',
                           load_contact='позвонить, узнать № въездных ворот', unload_contact='Дадут на погрузке'),
    'atp15_foto': dict(date=D(2026, 11, 25), time='14:00', customer='ООО АТП-15 ЛОГИСТИКА', inn='7805412063',
                       price=7000, nds='без НДС', car='М277НО198', load='Парголово', unload='Московский пр. д. 65',
                       unload_contact='Имя'),
    # 24.11 — те же заявки АТП-15, как их прочитал сервер: PDF (таблица строками) и фото (OCR «Адрее», «Aapec», «Ges ндс»)
    'atp15_pdf': dict(date=D(2026, 11, 25), time='14:00', customer='ООО АТП-15 ЛОГИСТИКА', price=7000, nds='без НДС',
                      load='Парголово', unload='Московский пр. д. 65', load_contact='', unload_contact='Илья'),
    'atp15_foto_server': dict(date=D(2026, 11, 25), time='14:00', customer='ООО АТП-15 ЛОГИСТИКА', price=7000,
                              nds='без НДС', load='Парголово', unload='СПб, Московский', load_contact='',
                              unload_contact='Илья'),
    # 15.12: ЭЗЗ Точки (ООО «АртДекор», №2) — дата/время погрузки «15.12.2026 13:00» стоят ПЕРЕД подписью
    # «(дата и время на погрузку)»; раньше бралась «Дата подписания: 14.12.2026 13:26 UTC» → заявка считалась вчерашней.
    'ezz_artdekor_2': dict(date=D(2026, 12, 15), time='13:00', inn='7814717600', price=10000, nds='без НДС', car='М277НО198'),
}
bad = 0
for name, want in WANT.items():
    got = parse(open(os.path.join(ROOT, 'tests', 'zayavki', name + '.txt'), encoding='utf-8').read())
    for k, v in want.items():
        ok = (v in got[k]) if k in ('load', 'unload', 'cargo', 'load_contact', 'unload_contact') and v else got[k] == v
        if not ok:
            print(f'❌ {name}.{k}: ждали {v!r}, получили {got[k]!r}'); bad += 1
    print(f'{"✅" if not bad else "…"} {name}: {got["date"]} {got["time"]} · {got["customer"] or "ИНН " + got["inn"]} · '
          f'{got["load"]} → {got["unload"]} · {got["price"]} {got["nds"]} · {got["car"]}')
print('OK' if not bad else f'ОШИБОК: {bad}')
sys.exit(1 if bad else 0)

# 1.12: «📍 Заезд через АЗС: адрес» — это загрузка (текст указаний от заказчика)
from utils.zayavka_fields import parse as _p  # noqa: E402
_f = _p('🚛 Заказ «Ракета» (пилорама)\n📍 Заезд через АЗС: Ленинградская обл., Всеволожский р-н, д. Екатериновка, '
        'ул. Заболонского\n📞 Виктор Иванович: +7 952 212-31-94')
assert _f['load'].startswith('Ленинградская обл., Всеволожский р-н'), _f['load']
print('OK заезд')
