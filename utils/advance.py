"""Подотчёт директора (Евгений 2.12: «ок на всё» — снятие 34 700 ₽ 27.11 не зарплата: ЗП в ООО не начисляется).
Выдано под отчёт → чеки закрывают → остаток. Хранение — bank_store 'advance': {'issued': [...], 'spent': [...]}.
Авансовый отчёт — PDF (utils/html_pdf)."""
from html import escape

from utils import bank_store, company
from utils.html_pdf import render, rub

ISSUED = [{'date': '27.11.2026', 'sum': 34700, 'what': 'снятие наличных с р/с (карта *2944), банкомат (ул. Симонова, 13 к2)'}]
SPENT = [  # чеки за свой счёт (лист «Расчёт с Наволоцким Е.Н.»)
    {'date': '13.06.2026', 'sum': 1800, 'what': 'Угольник М16х18 КАМАЗ ×2 (ИП Стоянов Д.А., тов. чек № 7543)', 'car': 'О535МВ198'},
    {'date': '16.10.2026', 'sum': 10906, 'what': 'Бампер Валдай передний в сб. (ООО «БалтКам»)', 'car': 'О535МВ198'},
    {'date': '24.10.2026', 'sum': 395, 'what': 'Метизы (ООО «Крепёж СПб», Крепком)', 'car': 'О535МВ198'},
    {'date': '18.11.2026', 'sum': 1850, 'what': 'Патрубок интеркулера (АвтоЛига)', 'car': 'М277НО198'},
    {'date': '28.11.2026', 'sum': 1743, 'what': 'Запчасти ГУР, хомуты, шланг, омывайка (Парнас, ИП Гаврилушкин А.И.)',
     'car': 'М277НО198'},
]


def load():
    d = bank_store.load('advance') or {}
    return {'issued': d.get('issued') or list(ISSUED), 'spent': d.get('spent') or list(SPENT)}


def left(d=None):
    d = d or load()
    return sum(x['sum'] for x in d['issued']) - sum(x['sum'] for x in d['spent'])


def add_spent(date, total, what, car=''):
    """Чек расхода (💸 Расход) — в счёт подотчёта. → остаток."""
    d = load()
    d['spent'].append({'date': date, 'sum': total, 'what': what, 'car': car})
    bank_store.save('advance', d)
    return left(d)


def report_pdf(num=1, date='02.12.2026', d=None):
    d = d or load()
    got, spent = sum(x['sum'] for x in d['issued']), sum(x['sum'] for x in d['spent'])
    rows = ''.join(f'<tr><td>{i}</td><td>{escape(x["date"])}</td><td>{escape(x["what"])}</td>'
                   f'<td>{escape(x.get("car", ""))}</td><td class="r">{rub(x["sum"])}</td></tr>'
                   for i, x in enumerate(d['spent'], 1))
    iss = ''.join(f'<tr><td>{escape(x["date"])}</td><td>{escape(x["what"])}</td><td class="r">{rub(x["sum"])}</td></tr>'
                  for x in d['issued'])
    rest = got - spent
    name = company.get('name') or 'ООО «Армада»'
    html = f'''<p class="s">{escape(name)}, ИНН {company.get("inn")}</p>
<h1>Авансовый отчёт № {num} от {date}</h1>
<p>Подотчётное лицо: <b>Наволоцкий Евгений Николаевич</b>, генеральный директор.<br>
Назначение аванса: расходы на содержание и ремонт транспортных средств, используемых для грузоперевозок.</p>
<h2>1. Получено под отчёт</h2>
<table><tr><th>Дата</th><th>Как получено</th><th>Сумма, ₽</th></tr>{iss}
<tr><td colspan="2"><b>Итого получено</b></td><td class="r"><b>{rub(got)}</b></td></tr></table>
<h2>2. Израсходовано (документы прилагаются)</h2>
<table><tr><th>№</th><th>Дата</th><th>Документ, на что</th><th>Машина</th><th>Сумма, ₽</th></tr>{rows}
<tr><td colspan="4"><b>Итого израсходовано</b></td><td class="r"><b>{rub(spent)}</b></td></tr></table>
<p class="s">Расходы до 27.11.2026 оплачены подотчётным лицом из личных средств и возмещаются из полученной суммы.</p>
<h2>3. Итог</h2>
<table><tr><td>Остаток за подотчётным лицом (вернуть или закрыть следующими документами)</td>
<td class="r"><b>{rub(max(rest, 0))}</b></td></tr>
<tr><td>Перерасход (к выдаче подотчётному лицу)</td><td class="r"><b>{rub(max(-rest, 0))}</b></td></tr></table>
<p>&nbsp;</p>
<p>Подотчётное лицо ____________________ / Наволоцкий Е.Н. /</p>
<p>Отчёт проверил и утвердил: генеральный директор ____________________ / Наволоцкий Е.Н. /</p>
<p class="s">Приложение: кассовые и товарные чеки — {len(d["spent"])} шт.</p>'''
    return render(html)
