"""Прочитать заявку и достать поля; фото — при нехватке основных пунктов перечитать в другом масштабе.

24.11: распознавание скриншота сильно зависит от масштаба (1,6 и 2,0 — все пункты верно, 1,9 — вторая заявка
не читается совсем). Поэтому: 1,6 → если чего-то нет, 2,0 → 1,0; недостающие поля добираем из следующих проходов.
"""
import os

from utils.zayavka_fields import parse
from utils import zayavka_points
from utils.zayavka_text import extract, IMAGES

MAIN = ('date', 'time', 'load', 'load_contact', 'unload', 'unload_contact', 'price', 'customer', 'inn')
SCALES = (1.6, 2.0, 1.0)


def _missing(fields):
    return [k for k in MAIN if not fields.get(k)]


def read(path):
    """(текст, вид, поля). Для фото текст — первого прохода (для журнала), поля — лучшие из проходов.
    30.11: чего не нашли правила — добирает нейросеть Яндекса (utils/llm_fields), если в config.py есть ключ."""
    text, how, fields = _read(path)
    fields = zayavka_points.attach(fields, text)
    from utils.doc_kind import kind  # нейросеть — только для заявок: счёт/акт/СТС не дочитываем (деньги, ложные «адреса»)
    if _missing(fields) and kind(text, fields)[0] == 'zayavka':
        from utils.llm_fields import fill
        fields, used = fill(text, fields)
        if used:  # в журнал бота — чтобы потом дописать правило и не платить за эту форму
            from utils.learn_log import note
            note('Заявка: дописала нейросеть — ' + ', '.join(used), os.path.basename(path))
    fields['read_fields'] = {k: fields.get(k) for k in ('customer', 'inn', 'price', 'nds', 'load', 'unload')
                             if fields.get(k)}  # 1.12: как прочитали — для самообучения (utils/learn_examples)
    return text, how, fields


def _read(path):
    ext = os.path.splitext(path)[1].lower()
    if ext not in IMAGES:
        text, how = extract(path)
        fields = parse(text)
        if ext == '.pdf' and _missing(fields):  # 25.11: перечитать PDF по месту на странице, добрать недостающее
            extra = parse(extract(path, sort=True)[0])
            for k in _missing(fields):
                if extra.get(k):
                    fields[k] = extra[k]
        if ext == '.pdf' and not (fields.get('customer') and fields.get('inn')):  # 9.12: колонка «Заказчик» — картинка со штампом
            try:
                from utils.zayavka_stamp import from_pdf
                name, inn, stamp = from_pdf(path)
                fields['customer'] = fields.get('customer') or name
                fields['inn'] = fields.get('inn') or inn
                if stamp and inn:  # адреса, КПП, ОГРН заказчика — в текст заявки: дальше их берут правила карточки (requisites)
                    text = text + '\nЗаказчик:\n' + stamp
            except Exception:
                import logging
                logging.exception('Реквизиты заказчика с картинки PDF не прочитали')
        return text, how, fields
    text, how, best = None, '', {}
    for scale in SCALES:
        t, how = extract(path, scale)
        f = parse(t)
        if text is None:
            text, best = t, f
        else:
            for k in _missing(best):
                if f.get(k):
                    best[k] = f[k]
        if not any(k in _missing(best) for k in ('date', 'load', 'unload')) and len(_missing(best)) <= 2:
            break
    return text, how, best
