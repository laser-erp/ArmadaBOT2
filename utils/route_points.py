"""Точки кругорейса: порядок загрузок и выгрузок заявки (Евгений 23.12.2026).

Заявка приходит с loadPoints[] и unloadPoints[] (кругорейс: 2+2 и т.п.), но без порядка.
Собираем последовательность точек: загрузка 1 → выгрузка 1 → загрузка 2 → выгрузка 2…
Если списков нет — одна загрузка и одна выгрузка из полей load/unload (как раньше).
"""


def _addr(p):
    if isinstance(p, dict):
        return str(p.get("address") or p.get("addr") or "").strip()
    return str(p or "").strip()


def build_points(fields):
    """Упорядоченный список точек: [{'kind': 'load'|'unload', 'address': str}, ...]."""
    f = fields or {}
    explicit = f.get("points") or []
    if explicit:
        out = []
        for p in explicit:
            if not isinstance(p, dict):
                continue
            a = _addr(p)
            if not a:
                continue
            out.append({"kind": "load" if p.get("kind") in ("load", "loading") else "unload", "address": a})
        if out:
            return out
    loads = [_addr(x) for x in (f.get("loadPoints") or []) if _addr(x)]
    unloads = [_addr(x) for x in (f.get("unloadPoints") or []) if _addr(x)]
    if not loads:
        a = str(f.get("load") or "").strip()
        loads = [a] if a else []
    if not unloads:
        a = str(f.get("unload") or "").strip()
        unloads = [a] if a else []
    points = []
    if len(loads) == len(unloads):
        for i in range(len(loads)):
            points.append({"kind": "load", "address": loads[i]})
            points.append({"kind": "unload", "address": unloads[i]})
    else:
        # 2 загрузки + 1 выгрузка (догруз) или 1 загрузка + 2 выгрузки: сначала все загрузки, потом выгрузки
        points = [{"kind": "load", "address": a} for a in loads] + [{"kind": "unload", "address": a} for a in unloads]
    return points


def next_point(points, done_count):
    """Следующая точка после done_count пройденных (None — все пройдены)."""
    points = points or []
    i = int(done_count or 0)
    return points[i] if 0 <= i < len(points) else None


def is_last_point(points, index):
    """Это последняя точка (после неё рейс можно закрывать)?"""
    points = points or []
    return bool(points) and int(index) >= len(points) - 1


def points_for_meta(meta):
    """Точки из meta заявки (zayavka_store.load): загрузки/выгрузки в порядке заявки."""
    return build_points((meta or {}).get("fields") or {})


def done_count_from(meta, done_addresses):
    """Сколько первых точек пройдено (по списку адресов, отмеченных водителем)."""
    pts = points_for_meta(meta)
    done = [str(a or "").strip() for a in (done_addresses or [])]
    n = 0
    for pt in pts:
        if pt["address"] in done:
            n += 1
        else:
            break
    return max(0, min(n, len(pts)))
