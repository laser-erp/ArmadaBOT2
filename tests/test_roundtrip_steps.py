"""Кругорейс в боте: шаги водителя идут по точкам, закрытие — после последней."""
import utils.unload_facts as uf


def test_roundtrip_steps(monkeypatch):
    mem = {}
    monkeypatch.setattr(uf, '_load', lambda: mem)
    monkeypatch.setattr(uf, '_save', lambda d: None)
    pts = [{'kind': 'load', 'address': 'A'}, {'kind': 'unload', 'address': 'B'},
           {'kind': 'load', 'address': 'C'}, {'kind': 'unload', 'address': 'D'}]
    monkeypatch.setattr(uf, 'points_of', lambda tid: pts)
    # точка 1 — загрузка: ждём «Загрузился»
    assert uf.next_step(31) == 'loaded'
    uf.advance_point(31)
    # точка 2 — выгрузка: шаги разгрузки
    assert uf.next_step(31) == 'arrive'
    for code in ('arrive', 'unload_start', 'depart'):
        uf.mark(31, code)
    uf.set_remarks(31, 'нет')
    assert uf.next_step(31) == 'arrive'   # до перехода — не «close»
    assert uf.advance_point(31) is True
    # точка 3 — загрузка
    assert uf.next_step(31) == 'loaded'
    uf.advance_point(31)
    assert uf.next_step(31) == 'arrive'
    for code in ('arrive', 'unload_start', 'depart'):
        uf.mark(31, code)
    uf.set_remarks(31, 'нет')
    # последняя точка: дальше только «Закрыть заказ»
    assert uf.advance_point(31) is False
    assert uf.next_step(31) == 'close'


def test_single_point_unchanged(monkeypatch):
    monkeypatch.setattr(uf, 'points_of', lambda tid: [])
    monkeypatch.setattr(uf, '_load', lambda: {})
    assert uf.advance_point(31) is False
    assert uf.next_step(31) == 'arrive'
