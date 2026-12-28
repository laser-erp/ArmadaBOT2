"""Путевой лист грузового автомобиля при открытии смены (Евгений 2.12: «ок на всё»; приказ Минтранса № 390 от 28.09.2022 —
оформить до выпуска на линию; отметки о медосмотре и о контроле техсостояния ставят уполномоченные лица — у нас поля
пустые, под подпись). Данные: ЕТО (машина, водитель, одометр, топливо, время), реквизиты ООО и машины. Номер — по порядку."""
import datetime
from html import escape

from utils import bank_store, company
from utils.html_pdf import render

CARS = {  # госномер без пробелов → марка/модель, тип (из договора аренды 01.01.2026)
    'М277НО198': {'model': '474864, грузовой бортовой', 'owner': 'Стукалова А.Н. (аренда от 01.01.2026)'},
    'О535МВ198': {'model': 'Валдай, грузовой', 'owner': ''},
}


OGRN = '1187847037608'  # из договора аренды ТС от 01.01.2026
ADDRESS = '196006, г. Санкт-Петербург, ул. Цветочная, д. 6, лит. Ж, пом. 1Н (170/4)'


def next_no():
    n = int((bank_store.load('waybill_no') or {}).get('n', 0)) + 1
    bank_store.save('waybill_no', {'n': n})
    return n


def _line(label, value=''):
    return f'<tr><td width="38%">{escape(label)}</td><td width="62%">{escape(str(value)) or "&nbsp;"}</td></tr>'


def docs(driver):
    """ВУ и СНИЛС водителя (п. 6 приказа 390): карточка водителя Армады, иначе старый 'driver_docs'."""
    try:
        from utils import armada_driver_pull as adp
        return adp.driver_docs(name=driver)
    except Exception:
        return (bank_store.load('driver_docs') or {}).get(driver, {})


def html(no, when, car, driver, odometer, fuel, facts=None):
    f = facts or {}
    key = (car or '').replace(' ', '').upper()
    c = CARS.get(key, {})
    end = when.replace(hour=23, minute=59)
    # 2.12 (Евгений: «по нужной форме?»): по приказу 390 о юрлице — наименование, адрес, телефон, ОГРН
    org = (f'Общество с ограниченной ответственностью «АРМАДА» ({company.get("name")}), ОГРН {OGRN}, '
           f'ИНН {company.get("inn")}, КПП {company.get("kpp")}; {ADDRESS}; тел. {company.get("phone")}')
    top = ''.join([_line('Организация, оформившая лист', org),
                   _line('Срок действия', f'с {when:%d.%m.%Y %H:%M} по {end:%d.%m.%Y %H:%M}'),
                   _line('Вид перевозки', 'коммерческая: перевозка грузов на основании договора перевозки грузов'),
                   _line('Вид сообщения (нужное подчеркнуть)', 'городское / пригородное / междугородное'),
                   _line('Тип транспортного средства', 'грузовой автомобиль'),
                   _line('Марка, модель, госномер', f'{c.get("model", "")} {car}'.strip()),
                   _line('Собственник / основание', c.get('owner', '')),
                   _line('Водитель (ФИО)', driver),
                   _line('Водительское удостоверение: серия, номер, дата выдачи', docs(driver).get('vu', '')),
                   _line('СНИЛС водителя', docs(driver).get('snils', '')),
                   _line('Топливо при выезде', fuel)])
    sign = '____________________'
    marks = ''.join([  # порядок — как идёт день: медик → контроль и выпуск → линия → возвращение → медик
        _line('Предрейсовый медосмотр: дата, время, результат', ''),
        _line('Медработник (ФИО, подпись)', sign),
        _line('Предрейсовый контроль техсостояния: дата, время, результат («выпуск на линию разрешён»)',
              f.get('control', '')),
        _line('Дата и время выпуска на линию', f.get('out_time', '')),
        _line('Показание одометра при выпуске на линию, км', odometer),
        _line('Ответственный за выпуск на линию (ФИО, подпись)', sign),
        _line('Дата и время возвращения с линии', f.get('in_time', '')),
        _line('Показание одометра при возвращении, км', f.get('in_odo', '')),
        _line('Уполномоченное лицо (ФИО, подпись)', sign),
        _line('Послерейсовый медосмотр: дата, время, результат, медработник', ''),
        _line('Водитель (подпись)', sign)])
    return (f'<h1>Путевой лист грузового автомобиля № {no}</h1><p style="text-align:center">от {when:%d.%m.%Y}</p>'
            f'<table>{top}</table><h2>Отметки</h2><table>{marks}</table>'
            '<p class="s">Оформлен при открытии смены, до медосмотра и выпуска на линию (приказ Минтранса России от '
            '28.09.2022 № 390, п. 11). Отметки о медосмотре, контроле техсостояния, выпуске и возвращении ставят '
            'медработник и уполномоченные лица (пп. 12–14).</p>')


def make(car, driver, odometer='', fuel='', when=None, uid=None):
    """→ (номер, байты PDF). uid — запомнить лист смены (bank_store 'waybill_day'): при закрытии смены бот
    перевыпустит его же с выпуском и возвращением (utils/waybill.close)."""
    when = when or datetime.datetime.now()
    no = next_no()
    if uid is not None:
        day = bank_store.load('waybill_day') or {}
        day[str(uid)] = {'no': no, 'car': car, 'driver': driver, 'issued': when.isoformat()}
        bank_store.save('waybill_day', day)
    return no, render(html(no, when, car, driver, odometer, fuel))


def note(uid, replace=False, **facts):
    """Факты смены в открытый лист: out_odo (ЕТО), fuel, out_time («Выехал»), control, car.
    По умолчанию пустое поле не перезаписывается (второй «Выехал» время выпуска не меняет); replace=True —
    перезаписать (16.12: повторное ЕТО на другой машине / после провала — control, out_odo, fuel, car)."""
    day = bank_store.load('waybill_day') or {}
    if str(uid) in day:
        day[str(uid)].update({k: v for k, v in facts.items()
                              if v not in (None, '') and (replace or not day[str(uid)].get(k))})
        bank_store.save('waybill_day', day)


def day(uid):
    """Открытый лист смены без выписки нового номера (старая кнопка «Открыть смену»): → (номер, PDF) или None."""
    w = (bank_store.load('waybill_day') or {}).get(str(uid))
    if not w:
        return None
    try:
        when = datetime.datetime.fromisoformat(w.get('issued') or '')
    except ValueError:
        when = datetime.datetime.now()
    facts = {k: w.get(k, '') for k in ('control', 'out_time', 'in_time', 'in_odo')}
    return w['no'], render(html(w['no'], when, w.get('car', ''), w.get('driver', ''),
                               w.get('out_odo', ''), w.get('fuel', ''), facts))


def close(uid, in_odo, when=None):
    """Закрытие смены → (номер, PDF с выпуском и возвращением, текст «что вписать в бумажный лист») или None."""
    day = bank_store.load('waybill_day') or {}
    w = day.pop(str(uid), None)
    if not w:
        return None
    bank_store.save('waybill_day', day)
    when = when or datetime.datetime.now()
    facts = {'control': w.get('control', ''), 'out_time': w.get('out_time', ''), 'in_time': f'{when:%d.%m.%Y %H:%M}', 'in_odo': str(in_odo)}
    pdf = render(html(w['no'], datetime.datetime.fromisoformat(w['issued']), w['car'], w['driver'],
                      w.get('out_odo', ''), w.get('fuel', ''), facts))
    try:  # архив на сервере: files/waybills/<номер>.pdf
        import os
        os.makedirs(os.path.join('files', 'waybills'), exist_ok=True)
        open(os.path.join('files', 'waybills', f'{w["no"]}.pdf'), 'wb').write(pdf)
    except OSError:
        pass
    lines = [f'🧾 Путевой лист № {w["no"]} — впишите в бумажный и распишитесь:',
             f'• выпуск на линию: {facts["out_time"] or "—"}, одометр {w.get("out_odo") or "—"} км',
             f'• возвращение с линии: {facts["in_time"]}, одометр {in_odo} км',
             '• послерейсовый медосмотр — если проходили.', 'Ниже — тот же лист с этими данными (для архива).']
    return w['no'], pdf, '\n'.join(lines)
