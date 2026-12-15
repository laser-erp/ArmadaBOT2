"""15.12: «🚚 Факт разгрузки» в админ-боте — блок в карточке заказа, кнопка «Факт разгрузки», команда /razgruzka N,
список /razgruzka; длинные замечания полностью только на отдельном экране. Без сети. Запуск: python tests/test_unload_admin.py"""
import asyncio
import datetime
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
cfg = types.ModuleType('config')
cfg.__dict__.update(admin=[1], employees=0, token='', GS_table='', GS_macros='', TOCHKA_JWT='x')
sys.modules['config'] = cfg
import gspread  # noqa: E402
gspread.service_account = lambda **kw: types.SimpleNamespace(open_by_url=lambda u: None)
from utils import bank_store  # noqa: E402
bank_store.BASE = tempfile.mkdtemp()
from utils import unload_facts as uf  # noqa: E402
from handlers.admin import order_card as oc, unload_view  # noqa: E402


def test_unload_admin():
    bank_store.BASE = tempfile.mkdtemp()
    D = datetime.datetime
    LONG = 'Бой стекла в углу, ' * 12  # > 160 знаков
    uf.mark(24, 'arrive', D(2026, 12, 15, 14, 20), driver_id=7, route='Головнина 11 → Ольгинская 2',
            order_date='15.12.2026', customer='ИП Мирончук')
    uf.mark(24, 'unload_start', D(2026, 12, 15, 14, 35))
    uf.mark(24, 'depart', D(2026, 12, 15, 15, 40))
    uf.set_condition(24, 'partial')
    uf.set_remarks(24, 'Царапина на двери')
    uf.mark(30, 'arrive', D(2026, 12, 15, 10, 0))
    uf.set_remarks(30, LONG)
    uf.mark(50, 'arrive', D(2026, 12, 15, 16, 0))  # шаги не все


    class Track:
        def __init__(self, tid, status='payment'):
            self.id, self.status = tid, status
            self.time, self.track, self.customer = '15.12.2026', 'Головнина 11 → Ольгинская 2', 'ИП Мирончук'


    def cbs(m):
        return [b.callback_data for row in m.inline_keyboard for b in row]


    def st():
        return {'cash': False, 'sent': '', 'scans': '', 'paid': '', 'got': '', 'cond': '', 'status': '', 'track': ''}


    # --- карточка заказа: блок и кнопка ---
    import utils.trip_state as trip_state  # noqa: E402
    import utils.pochta_otpravka as po  # noqa: E402
    import utils.channels as channels  # noqa: E402
    import utils.zayavka_queue as zq  # noqa: E402
    import utils.db_query as dq  # noqa: E402

    trip_state.state = lambda tid: st()
    trip_state.lines = lambda *a: []
    po.ready = lambda: False
    channels.get = lambda key: ''
    zq.for_track = lambda tid, driver=False: (None, {})
    oc._route = lambda track: 'Головнина 11 → Ольгинская 2'
    oc.paper = lambda tid: ''

    txt = oc.card_text(Track(24), 'ИП Мирончук')
    assert '🚚 Факт разгрузки:' in txt and '• Прибытие: 15.12.2026 14:20' in txt, txt
    assert '• Постановка на разгрузку: 15.12.2026 14:35' in txt and '• Убытие: 15.12.2026 15:40' in txt, txt
    assert '• Состояние груза: Частично повреждён' in txt and '• Замечания: Царапина на двери' in txt, txt
    txt30 = oc.card_text(Track(30), 'ИП Мирончук')
    assert '… (полностью — /razgruzka 30)' in txt30 and LONG not in txt30, txt30
    txt99 = oc.card_text(Track(99), 'ИП Мирончук')
    assert '🚚 Факт разгрузки:' in txt99 and '• Прибытие: —' in txt99, txt99

    k = cbs(oc.keys(Track(24), 'K', {}, st(), None, True))
    assert 'urf_24' in k, k
    assert [b.text for row in oc.keys(Track(24), 'K', {}, st(), None, True).inline_keyboard
            for b in row if b.callback_data == 'urf_24'] == ['🚚 Факт разгрузки']
    k = cbs(oc.keys(Track(99), 'K', {}, st(), None, True))
    assert not any(x.startswith('urf_') for x in k), k  # данных нет — кнопки нет (блок в карточке остаётся)


    # --- отдельный экран / команда /razgruzka N ---
    async def fake_who(track):
        return 'ИП Мирончук'


    async def fake_track(db, tid):
        return {24: Track(24), 30: Track(30), 50: Track(50), 99: Track(99)}.get(int(tid))


    async def fake_tracks(db):
        return [Track(24), Track(30), Track(50), Track(99)]


    import handlers.admin.orders_list as ol  # noqa: E402
    ol._who = lambda track: 'ИП Мирончук'
    dq.get_all_tracks_by_id = fake_track
    dq.get_all_tracks = fake_tracks


    def run(coro):
        return asyncio.run(coro)


    v24 = run(unload_view.view_text(Track(24)))
    assert v24.startswith('📦 Заказ №24 · 15.12.2026 · ИП Мирончук'), v24
    assert '• Замечания: Царапина на двери' in v24 and '⚠️' not in v24, v24
    v30 = run(unload_view.view_text(Track(30)))
    assert LONG.strip() in v30 and '⚠️' in v30 and 'Выгружают' in v30, v30  # длинные замечания целиком + шаги не все
    v50 = run(unload_view.view_text(Track(50)))
    assert '⚠️ Шаги выгрузки пройдены не все' in v50 and '⏳ Выгружают' in v50, v50
    v99 = run(unload_view.view_text(Track(99)))
    assert 'Водитель ещё не отмечал выгрузку' in v99 and '• Прибытие: —' in v99, v99


    class Msg:
        def __init__(self, args=''):
            self.args = args
            self.sent = []
            self.from_user = types.SimpleNamespace(id=1)

        def get_args(self):
            return self.args

        async def answer(self, text, **kw):
            self.sent.append((text, kw))
            return self


    m = Msg('№24')
    run(unload_view.cmd(m, None))
    assert '• Прибытие: 15.12.2026 14:20' in m.sent[-1][0] and 'Царапина на двери' in m.sent[-1][0], m.sent
    assert cbs(m.sent[-1][1]['reply_markup']) == ['oc_24']
    m = Msg('999')
    run(unload_view.cmd(m, None))
    assert 'не нашёл' in m.sent[-1][0]
    m = Msg('')
    run(unload_view.cmd(m, None))
    assert 'выберите заказ' in m.sent[-1][0], m.sent
    assert sorted(cbs(m.sent[-1][1]['reply_markup'])) == ['urf_24', 'urf_30', 'urf_50']  # 99 без данных не предлагаем
    m = Msg('30')
    run(unload_view.cmd(m, None))
    assert LONG.strip() in m.sent[-1][0]

    q = types.SimpleNamespace(data='urf_24', from_user=types.SimpleNamespace(id=1), message=Msg())
    run(unload_view.card_btn(q, None))
    assert '🚚 Факт разгрузки:' in q.message.sent[-1][0] and 'Прибытие: 15.12.2026 14:20' in q.message.sent[-1][0]
    assert cbs(q.message.sent[-1][1]['reply_markup']) == ['oc_24']

    print('OK: блок «Факт разгрузки» в карточке, кнопка, /razgruzka N и список; замечания полностью на отдельном экране')


if __name__ == '__main__':
    test_unload_admin()
