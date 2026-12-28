"""Подсказки водителю и статус для админа с учётом факта Армады (28.12, правило 35).

Бот не просит нажать шаг, который водитель уже отметил в /v: «Прибыл на выгрузку»,
«Груз сдал», «Закрыт». Тексты отдельно от unload_text, чтобы не раздувать общий файл.
"""
import datetime

MSK = datetime.timezone(datetime.timedelta(hours=3))


def _when(value):
    """ISO Армады → '28.12 12:00' (МСК); нет/битое — ''."""
    s = str(value or '').strip()
    if not s:
        return ''
    try:
        d = datetime.datetime.fromisoformat(s.replace('Z', '+00:00'))
    except ValueError:
        return ''
    if d.tzinfo is None:
        d = d.replace(tzinfo=MSK)
    return d.astimezone(MSK).strftime('%d.%m %H:%M')


def hint(step, st=None):
    """Следующий шаг: если Армада уже прошла его — говорим, что отмечено, и не просим нажать."""
    from utils import unload_text as ut
    st = st or {}
    if step == 'close':
        if st.get('cancelled'):
            w = _when(st.get('cancelledAt'))
            return ('Заказ отменён в приложении «Армада»' + (f' {w}' if w else '')
                    + ' — нажмите «❌ Закрыть заказ», чтобы завершить его в боте.')
        if st.get('closed'):
            w = _when(st.get('closedAt'))
            return ('Заказ уже закрыт в приложении «Армада»' + (f' {w}' if w else '')
                    + ' — нажмите «❌ Закрыть заказ», чтобы завершить его в боте.')
        if st.get('cargo_handed'):
            w = _when(st.get('cargoHandedAt'))
            return ('В приложении «Армада» уже отмечено «Груз сдал»' + (f' {w}' if w else '')
                    + ' — нажмите «❌ Закрыть заказ», чтобы завершить его в боте.')
    if step == 'unload_start' and st.get('unload_arrived'):
        w = _when(st.get('endAt'))
        return ('Прибытие на выгрузку уже отмечено в приложении «Армада»' + (f' {w}' if w else '')
                + '. ' + ut.next_hint(step))
    return ut.next_hint(step)


def status_line(st=None):
    """Строка статуса Армады для карточки/сводки админа; пусто — если фактов нет."""
    st = st or {}
    parts = []
    if st.get('departed'):
        w = _when(st.get('departAt'))
        parts.append('Выехал' + (f' {w}' if w else ''))
    if st.get('at_loading'):
        w = _when(st.get('arrivedAt'))
        parts.append('На погрузке' + (f' {w}' if w else ''))
    if st.get('loaded'):
        w = _when(st.get('loadedDepartAt') or st.get('loadedAt') or st.get('endAt'))
        parts.append('Загрузился' + (f' {w}' if w else ''))
    if st.get('unload_arrived'):
        w = _when(st.get('endAt'))
        parts.append('Прибыл на выгрузку' + (f' {w}' if w else ''))
    if st.get('cargo_handed'):
        w = _when(st.get('cargoHandedAt'))
        parts.append('Груз сдал' + (f' {w}' if w else ''))
    if st.get('closed'):
        w = _when(st.get('closedAt'))
        parts.append('Закрыт' + (f' {w}' if w else ''))
    elif st.get('cancelled'):
        w = _when(st.get('cancelledAt'))
        parts.append('Отменён' + (f' {w}' if w else ''))
    return ('🚚 В приложении «Армада»: ' + ' · '.join(parts)) if parts else ''
