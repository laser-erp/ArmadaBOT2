"""Неделя Авито (Евгений 9.12: «бот должен отслеживать динамику и расходы Авито»). Формат —
armada-perevozki/avito-analytics/ФОРМАТ_НЕДЕЛЬНОГО_ОТЧЁТА.md. Расход — из API Авито (списания с кошелька, как
«Статистика → Расходы» в Авито Pro). Банк показывает только пополнения кошелька — не расход (9.12: банк 1 350 ₽,
Авито 16 722 ₽ за те же 30 дней). Чистые функции; сеть и таблица — в handlers/admin/avito_week."""
import datetime

D = datetime.date
LOW_WALLET = 500  # ₽: меньше — продвижение не купить, показы падают (9.12: 0,80 ₽ → показы 125 → 3 в неделю)


def _date(s):
    try:
        return datetime.datetime.strptime(str(s).strip()[:10], '%d.%m.%Y').date()
    except ValueError:
        try:
            return D.fromisoformat(str(s).strip()[:10])
        except ValueError:
            return None


def _num(s):
    t = str(s).replace('\xa0', '').replace(' ', '').replace('₽', '').replace(',', '.')
    try:
        return float(t)  # возврат в выписке — с минусом
    except ValueError:
        return 0.0


def last_week(today):
    """Прошлая полная неделя пн–вс: (пн, вс)."""
    mon = today - datetime.timedelta(days=today.weekday() + 7)
    return mon, mon + datetime.timedelta(days=6)


def _in(d, mon, days=7):
    return d is not None and mon <= d < mon + datetime.timedelta(days=days)


def topups(bank_rows, mon, days=7):
    """Пополнения кошелька Авито с р/с (лист «Расчётный счёт»: A дата, D сумма, E назначение, F статья)."""
    s = 0.0
    for r in bank_rows[1:]:
        r = list(r) + [''] * 8
        if r[5].strip() == 'Реклама' and 'avito' in (r[4] + r[1]).lower().replace('авито', 'avito') \
                and _in(_date(r[0]), mon, days):
            s += _num(r[3])
    return round(s)


def new_customers(cust_rows, mon, days=7):
    """Лист «Заказчики» (A заказчик, B откуда пришёл, C первый заказ): источник «Авито», первый заказ в периоде."""
    return [r[0] for r in cust_rows[1:]
            if len(r) > 2 and r[1].strip().lower() == 'авито' and _in(_date(r[2]), mon, days)]


def total(weeks, keys):
    """Сумма метрик по списку понедельников."""
    out = {}
    for k in keys:
        for m, v in (weeks.get(k) or {}).items():
            out[m] = out.get(m, 0) + v
    return out


def _arrow(a, b):
    if b is None:
        return ''
    return f' ({"↑" if a > b else "↓" if a < b else "="} было {b})'


def _rub(x):
    return f'{round(x):,}'.replace(',', ' ') + ' ₽'


def text(mon, cur, prev, month=None):
    """cur/prev: {spend, promo, presence, impressions, views, contacts, favorites, new, topup, items, wallet};
    spend=None — API не ответил (тогда error). month: те же суммы за 4 недели + new."""
    end = mon + datetime.timedelta(days=6)
    L = [f'📊 Авито за неделю {mon:%d.%m}–{end:%d.%m}']
    if cur.get('spend') is None:
        L.append(f'⚠️ API Авито: нет данных — {cur.get("error") or "не ответил"}')
    else:
        L.append(f'💸 Списано на объявления: {_rub(cur["spend"])}' + _arrow(cur['spend'], prev.get('spend'))
                 + (f' — продвижение {_rub(cur["promo"])}' if cur.get('promo') else ''))
        L.append(f'👁 Показы: {cur["impressions"]}{_arrow(cur["impressions"], prev.get("impressions"))} · '
                 f'просмотры: {cur["views"]}{_arrow(cur["views"], prev.get("views"))}')
        L.append(f'📞 Контакты: {cur["contacts"]}{_arrow(cur["contacts"], prev.get("contacts"))} · '
                 f'⭐ избранное: {cur["favorites"]} · объявлений: {cur.get("items", "—")}')
    n = cur.get('new') or []
    L.append(f'🆕 Новых заказчиков с Авито: {len(n)}' + (f' — {", ".join(n[:5])}' if n else ''))
    if cur.get('topup'):
        L.append(f'🏦 Пополнено с р/с: {_rub(cur["topup"])}')
    if month and month.get('spend'):
        line = f'💰 За 4 недели на объявления: {_rub(month["spend"])}'
        if month.get('contacts'):
            line += f', контакт ≈ {_rub(month["spend"] / month["contacts"])}'
        if month.get('new'):
            line += f', новый заказчик ≈ {_rub(month["spend"] / month["new"])}'
        L.append(line)
    w = cur.get('wallet')
    if w is not None and w < LOW_WALLET:
        L.append(f'🔴 В кошельке Авито {w:.2f} ₽'.replace('.', ',') + ' — продвижение не купить, показы падают. Пополнить?')
    if cur.get('views') is not None and cur['views'] < 50:
        L.append('ℹ️ Мало данных (просмотров меньше 50) — выводы по конверсии рано.')
    return '\n'.join(L)
