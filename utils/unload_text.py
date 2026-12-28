"""Тексты «Факта разгрузки» (15.12): подсказки водителю, блок для админской карточки заказа, строки для ЭТрН
и сообщения админам. Хранение и порядок шагов — utils/unload_facts."""
import datetime

from utils import unload_facts as uf

HINTS = {
    'loaded': 'Нажмите «📦 Загрузился» — потом шаги разгрузки и «Закрыть заказ».',
    'arrive': 'Нажмите «🚚 Прибыл на выгрузку» — зафиксирую дату и время прибытия.',
    'unload_start': 'Нажмите «⏳ Выгружают» — зафиксирую время постановки на разгрузку.',
    'depart': 'Нажмите «🏁 Убытие» — зафиксирую время убытия.',
    'condition': 'Нажмите «📦 Состояние груза» и выберите вариант.',
    'remarks': 'Нажмите «✏️ Замечания и оговорки» — напишите текст или выберите «Нет замечаний».',
    'close': 'Все шаги выгрузки пройдены — нажмите «❌ Закрыть заказ».',
}
STEP_WORDS = {'arrive': 'Прибытие на выгрузку', 'unload_start': 'Постановка на разгрузку',
              'depart': 'Убытие с выгрузки'}
DATE_FMT, TIME_FMT = '%d.%m.%Y', '%H:%M'


def _dt(date, time, full=True):
    if not (date and time):
        return '—'
    try:
        d = datetime.datetime.strptime(str(date), '%Y-%m-%d').date()
    except ValueError:
        return '—'
    return f'{d:{DATE_FMT}} {time}' if full else f'{d:%d.%m} {time}'


def time_text(track_id, which, full=True):
    """Время шага: '15.12.2026 14:20' (или '15.12 14:20'); нет — «—»."""
    rec = uf.get(track_id)
    return _dt(rec.get(f'{which}_date'), rec.get(f'{which}_time'), full)


def time_line(track_id, which, full=True):
    return f'{STEP_WORDS[which]}: {time_text(track_id, which, full)}'


def _rows(track_id):
    rec = uf.get(track_id)
    return [f'• Прибытие: {time_text(track_id, "arrive")}',
            f'• Постановка на разгрузку: {time_text(track_id, "unload_start")}',
            f'• Убытие: {time_text(track_id, "depart")}',
            f'• Состояние груза: {rec.get("cargo_condition") or "—"}',
            f'• Замечания: {rec.get("remarks") or "—"}']


def admin_block(track_id, full=False):
    """Блок «🚚 Факт разгрузки» для карточки заказа; в карточке длинные замечания подрезаются (полностью — /razgruzka N)."""
    rows = _rows(track_id)
    if not full:
        rec = uf.get(track_id)
        rem = rec.get('remarks') or ''
        if len(rem) > 160:
            rows[-1] = f'• Замечания: {rem[:159]}… (полностью — /razgruzka {track_id})'
    try:  # 28.12: факт Армады — видно, что водитель уже отметил в /v
        from utils import armada_order_pull as aop, armada_order_text as aot
        arm = aot.status_line(aop.order(track_id))
    except Exception:
        arm = ''
    try:  # 28.12: ЗП водителя — из Армады (правило 35), отдельной строкой карточки/«Зарплата»
        from utils import payroll_text
        pay = payroll_text.order_line(track_id)
    except Exception:
        pay = ''
    return '\n'.join(['🚚 Факт разгрузки:'] + rows + ([arm] if arm else []) + ([pay] if pay else []))


def etrn_lines(track_id):
    """Строки для Транспортной накладной (ЭТрН, разгрузка): те же факты, без эмодзи."""
    rec = uf.get(track_id)
    return [f'Прибытие на выгрузку: {time_text(track_id, "arrive")}',
            f'Постановка на разгрузку: {time_text(track_id, "unload_start")}',
            f'Убытие с выгрузки: {time_text(track_id, "depart")}',
            f'Состояние груза: {rec.get("cargo_condition") or "—"}',
            f'Замечания и оговорки: {rec.get("remarks") or "—"}']


def etrn_text(track_id):
    return '\n'.join(etrn_lines(track_id))


def next_hint(step):
    """Что делать дальше: step — код шага, 'loaded' (до «Загрузился») или 'close'."""
    return HINTS.get(step, HINTS['loaded'])


def need_step_text(step):
    """«Закрыть заказ» раньше времени — что сначала нажать."""
    if step == 'loaded':
        return 'Закрыть заказ пока нельзя: сначала нажмите «📦 Загрузился», потом пройдите шаги разгрузки.'
    return f'Закрыть заказ пока нельзя: сначала шаг «{uf.STEP_LABELS.get(step, step)}».'


def repeat_text(code, step):
    """Повторное нажатие уже пройденного шага — не застревать, подсказать следующий."""
    if code == 'loaded':
        return f'«📦 Загрузился» уже отмечен. {next_hint(step)}'
    return f'Шаг «{uf.STEP_LABELS.get(code, code)}» уже отмечен. {next_hint(step)}'


def early_text(want, step):
    """Нажали будущий шаг раньше времени — подсказать, какой шаг сейчас."""
    if step in uf.STEP_LABELS:
        return f'Пока рано: сначала шаг «{uf.STEP_LABELS[step]}». {next_hint(step)}'
    return next_hint(step)


def route_short(track, n=40):
    route = ' '.join(str(getattr(track, 'track', '') or '').split())
    return route if len(route) <= n else route[:n - 1] + '…'


def order_tag(track):
    route = route_short(track)
    return f'заказ №{track.id}' + (f' · {route}' if route else '')


# --- сообщения админам (15.12): как «📦 X загрузился…», но с временем, состоянием груза и замечаниями ---
def notice_arrive(name, track):
    return f'🚚 {name} прибыл на выгрузку ({order_tag(track)}) в {time_text(track.id, "arrive", False)}'


def notice_start(name, track):
    return f'⏳ {name} начал выгрузку ({order_tag(track)}) в {time_text(track.id, "unload_start", False)}'


def notice_depart(name, track):
    return f'🏁 {name} убыл с выгрузки ({order_tag(track)}) в {time_text(track.id, "depart", False)}'


def notice_condition(name, track):
    cond = uf.get(track.id).get('cargo_condition') or '—'
    return f'📦 {name}: состояние груза — {cond} ({order_tag(track)}), убыл в {time_text(track.id, "depart", False)}'


def notice_final(name, track):
    """Итог по заказу: все факты разгрузки, включая замечания (в убытии состояние ещё не известно — оно следующим шагом)."""
    return f'🏁 {name} убыл с выгрузки · {order_tag(track)}\n' + '\n'.join(_rows(track.id))


def notice_correction(name, track_id, which):
    return (f'↩️ {name}: время поправлено — {uf.TIME_WORDS.get(which, which)}: '
            f'{time_text(track_id, which)} (заказ №{track_id})')
