"""15.12: факт разгрузки — хранение по заказу, порядок шагов, время, состояние груза, замечания,
форматирование для админа и ЭТрН. Запуск: python tests/test_unload_facts.py"""
import datetime
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import unload_facts as uf, unload_text as ut  # noqa: E402

D = datetime.datetime
TID = 24


def test_unload_facts():
    # 1. пусто: шаг первый, в блоке админа и ЭТрН — «—»
    assert uf.get(TID) == {} and uf.next_step(TID) == 'arrive'
    assert not uf.has_facts(TID) and not uf.started(TID) and not uf.is_done(TID, 'arrive')
    assert ut.time_text(TID, 'arrive') == '—'
    assert ut.admin_block(TID) == '\n'.join(['🚚 Факт разгрузки:', '• Прибытие: —', '• Постановка на разгрузку: —',
                                             '• Убытие: —', '• Состояние груза: —', '• Замечания: —'])
    assert ut.etrn_lines(TID) == ['Прибытие на выгрузку: —', 'Постановка на разгрузку: —',
                                  'Убытие с выгрузки: —', 'Состояние груза: —', 'Замечания и оговорки: —']

    # 2. прибытие: дата и время, номер заказа, водитель, маршрут/дата/заказчик для показа
    rec = uf.mark(TID, 'arrive', D(2026, 12, 15, 14, 20), driver_id=7, route='Головнина 11 → Ольгинская 2',
                  order_date='15.12.2026', customer='ИП Мирончук')
    assert rec['arrive_date'] == '2026-12-15' and rec['arrive_time'] == '14:20'
    assert rec['order_no'] == 24 and rec['driver_id'] == 7 and rec['route'] == 'Головнина 11 → Ольгинская 2'
    assert rec['order_date'] == '15.12.2026' and rec['customer'] == 'ИП Мирончук' and rec['updated_at']
    assert uf.next_step(TID) == 'unload_start' and uf.is_done(TID, 'arrive') and uf.started(TID)
    assert ut.time_text(TID, 'arrive') == '15.12.2026 14:20' and ut.time_text(TID, 'arrive', False) == '15.12 14:20'

    # 3. поправка ±минуты; через полночь — дата тоже переезжает
    assert uf.shift(TID, 'arrive', -30)['arrive_time'] == '13:50'
    assert ut.time_text(TID, 'arrive') == '15.12.2026 13:50'
    uf.shift(TID, 'arrive', 30)
    assert ut.time_text(TID, 'arrive') == '15.12.2026 14:20'
    uf.mark(25, 'arrive', D(2026, 12, 15, 23, 50))
    uf.shift(25, 'arrive', 30)
    assert uf.get(25)['arrive_date'] == '2026-12-16' and uf.get(25)['arrive_time'] == '00:20'
    assert uf.shift(TID, 'depart', 15) is None  # шаг ещё не отмечен — сдвигать нечего

    # 4. ручной ввод времени («✏️ Поправить»)
    day = datetime.date(2026, 12, 15)
    assert uf.parse_time('14:20', day) == ('2026-12-15', '14:20')
    assert uf.parse_time(' 15.12 14:20 ', day) == ('2026-12-15', '14:20')
    assert uf.parse_time('15.12.2026 9:05', day) == ('2026-12-15', '09:05')
    assert uf.parse_time('2026-12-15 14:20', day) == ('2026-12-15', '14:20')
    assert uf.parse_time('14.20', day) == ('2026-12-15', '14:20')
    assert uf.parse_time('25:00', day) is None and uf.parse_time('32.01 10:00', day) is None
    assert uf.parse_time('', day) is None and uf.parse_time('завтра', day) is None
    uf.set_time(TID, 'arrive', '2026-12-14', '23:45')
    assert ut.time_text(TID, 'arrive') == '14.12.2026 23:45'
    uf.set_time(TID, 'arrive', '2026-12-15', '14:20')
    try:
        uf.set_time(TID, 'bad', '2026-12-15', '14:20')
        raise AssertionError('ожидали ValueError')
    except ValueError:
        pass

    # 5. постановка на разгрузку и убытие: шаги идут строго по порядку, мета не теряется
    assert uf.next_step(TID) == 'unload_start'
    uf.mark(TID, 'unload_start', D(2026, 12, 15, 14, 35))
    assert uf.next_step(TID) == 'depart'
    assert not uf.is_done(TID, 'depart') and uf.is_done(TID, 'unload_start')
    uf.mark(TID, 'depart', D(2026, 12, 15, 15, 40))
    assert uf.next_step(TID) == 'condition'
    assert ut.time_text(TID, 'unload_start') == '15.12.2026 14:35'
    assert ut.time_text(TID, 'depart') == '15.12.2026 15:40'
    assert uf.get(TID)['driver_id'] == 7 and uf.get(TID)['route'] == 'Головнина 11 → Ольгинская 2'

    # 6. состояние груза: 4 варианта, чужое не пишем
    for code, label in uf.CARGO:
        uf.set_condition(TID, code)
        assert uf.get(TID)['cargo_condition'] == label, (code, label)
    try:
        uf.set_condition(TID, 'царапина')
        raise AssertionError('ожидали ValueError')
    except ValueError:
        pass
    uf.set_condition(TID, 'partial')
    assert uf.next_step(TID) == 'remarks'
    assert uf.get(TID)['cargo_condition'] == 'Частично повреждён'

    # 7. замечания: свободный текст или «Нет замечаний»; пустое/«нет» → «Нет замечаний»
    assert uf.normalize_remarks('  ') == 'Нет замечаний' and uf.normalize_remarks('нет') == 'Нет замечаний'
    assert uf.normalize_remarks('  Царапина\nна двери  ') == 'Царапина на двери'
    uf.set_remarks(TID, '  Царапина\nна двери  ')
    assert uf.get(TID)['remarks'] == 'Царапина на двери'
    assert uf.next_step(TID) == 'close' and uf.is_done(TID, 'remarks') and uf.has_facts(TID)

    # 8. блок админа (карточка заказа) и строки ЭТрН
    assert ut.admin_block(TID) == '\n'.join([
        '🚚 Факт разгрузки:',
        '• Прибытие: 15.12.2026 14:20',
        '• Постановка на разгрузку: 15.12.2026 14:35',
        '• Убытие: 15.12.2026 15:40',
        '• Состояние груза: Частично повреждён',
        '• Замечания: Царапина на двери'])
    assert ut.etrn_lines(TID) == [
        'Прибытие на выгрузку: 15.12.2026 14:20',
        'Постановка на разгрузку: 15.12.2026 14:35',
        'Убытие с выгрузки: 15.12.2026 15:40',
        'Состояние груза: Частично повреждён',
        'Замечания и оговорки: Царапина на двери']

    # длинные замечания: в карточке подрезаны, в /razgruzka — полностью
    LONG = 'А' * 200
    uf.mark(30, 'arrive', D(2026, 12, 15, 10, 0))
    uf.set_remarks(30, LONG)
    blk = ut.admin_block(30)
    assert '… (полностью — /razgruzka 30)' in blk and LONG not in blk
    assert LONG in ut.admin_block(30, full=True) and LONG in ut.etrn_text(30)

    # 9. уведомления админам и подсказки водителю
    class Track:
        id, track = TID, 'Головнина 11 → Ольгинская 2'


    t = Track()
    assert ut.notice_arrive('Иван', t) == '🚚 Иван прибыл на выгрузку (заказ №24 · Головнина 11 → Ольгинская 2) в 15.12 14:20'
    assert ut.notice_start('Иван', t) == '⏳ Иван начал выгрузку (заказ №24 · Головнина 11 → Ольгинская 2) в 15.12 14:35'
    assert ut.notice_depart('Иван', t) == '🏁 Иван убыл с выгрузки (заказ №24 · Головнина 11 → Ольгинская 2) в 15.12 15:40'
    assert ut.notice_condition('Иван', t) == ('📦 Иван: состояние груза — Частично повреждён '
                                               '(заказ №24 · Головнина 11 → Ольгинская 2), убыл в 15.12 15:40')
    fin = ut.notice_final('Иван', t)
    assert fin.startswith('🏁 Иван убыл с выгрузки · заказ №24') and '• Замечания: Царапина на двери' in fin
    assert '• Состояние груза: Частично повреждён' in fin and '• Убытие: 15.12.2026 15:40' in fin
    assert ut.notice_correction('Иван', TID, 'arrive') == '↩️ Иван: время поправлено — прибытие на выгрузку: 15.12.2026 14:20 (заказ №24)'
    assert 'Прибыл на выгрузку' in ut.next_hint('arrive') and 'Закрыть заказ' in ut.next_hint('close')
    assert 'Загрузился' in ut.next_hint('loaded') and 'шаги разгрузки' in ut.need_step_text('loaded')

    # 10. шаги не сдвигаются от «будущих» полей: состояние груза без прибытия — всё равно первый шаг «прибыл»
    uf.mark(40, 'arrive', D(2026, 12, 15, 9, 0))
    uf.set_condition(40, 'ok')
    assert uf.next_step(40) == 'unload_start'
    assert 'Пока рано' in ut.early_text('remarks', 'unload_start')
    assert 'уже отмечен' in ut.repeat_text('arrive', 'unload_start')
    assert ut.admin_block(99).startswith('🚚 Факт разгрузки:') and ut.time_text(99, 'arrive') == '—'
    print('OK: факт разгрузки хранится по заказу, шаги, время, груз, замечания, блок админа и ЭТрН')


if __name__ == '__main__':
    test_unload_facts()
