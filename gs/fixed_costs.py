"""Постоянные расходы с листа «Постоянные расходы» (11.12: Евгений добавил Авито, мониторинг, медосмотры, связь —
модель должна брать их из листа, а не из кода). Бот вписывает суммы в «В месяц» ИЛИ «В год» — берём то, что есть."""
from gs import sheets

TITLE = 'Постоянные расходы'


def monthly(car='277', extra=None):
    """→ ({статья: ₽/мес}, сумма). car — машина заказа (статьи «все» тоже берём). extra — добавить/перекрыть."""
    from gs.gs import _book
    out = {}
    try:
        w = sheets.ws(_book(), TITLE)
        for row in w.get_all_values():
            r = list(row) + ['', '', '', '', '']
            name, machine = r[0].strip(), r[1].strip().lower()
            if not name or name.lower().startswith(('статья', 'постоянные', 'новую статью')):
                continue
            if machine and machine not in ('все', 'всем', str(car)):
                continue
            m = _num(r[2])
            y = _num(r[3])
            if m:
                out[name] = m
            elif y:
                out[name] = y / 12.0
    except Exception:
        return {}, 0.0
    out.update(extra or {})
    return out, sum(out.values())


def _num(s):
    try:
        return float(str(s).replace(' ', '').replace('\u00a0', '').replace('₽', '').replace(',', '.'))
    except (TypeError, ValueError):
        return 0.0
