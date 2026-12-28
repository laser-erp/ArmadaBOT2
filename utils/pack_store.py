"""Пакет «Данные перевозчика» (Евгений 26.11: еду за рулём, звонят «присылай данные» — договор аренды машины,
СТС с двух сторон, ВУ с двух сторон, реквизиты организации в Word — одной кнопкой, письмо в фирменном стиле).
Файлы — files/pack/ (только на сервере, не в git), список — files/pack/index.json [{label, path}]."""
from utils import company
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, 'files', 'pack')
LABELS = ['Договор аренды ТС', 'СТС', 'Водительское удостоверение', 'Карточка организации', 'Другое']


def _index():
    return os.path.join(DIR, 'index.json')


def items():
    try:
        with open(_index(), encoding='utf-8') as f:
            return [x for x in json.load(f) if os.path.exists(x['path'])]
    except (OSError, ValueError):
        return []


def add(label, ext):
    """Путь для нового файла этого вида (файл кладёт вызывающий) — и запись в список."""
    os.makedirs(DIR, exist_ok=True)
    have = items()
    n = sum(1 for x in have if x['label'] == label) + 1
    path = os.path.join(DIR, f'{LABELS.index(label) if label in LABELS else 9}_{n}{ext}')
    have.append({'label': label, 'path': path})
    with open(_index(), 'w', encoding='utf-8') as f:
        json.dump(have, f, ensure_ascii=False)
    return path


def drop(label):
    """Убрать файлы этого вида (перед повторной загрузкой СТС/ВУ — стороны заново)."""
    keep = []
    for x in items():
        if x['label'] == label:
            try:
                os.remove(x['path'])
            except OSError:
                pass
        else:
            keep.append(x)
    os.makedirs(DIR, exist_ok=True)
    with open(_index(), 'w', encoding='utf-8') as f:
        json.dump(keep, f, ensure_ascii=False)


def clear():
    for x in items():
        try:
            os.remove(x['path'])
        except OSError:
            pass
    try:
        os.remove(_index())
    except OSError:
        pass


def grouped():
    """[(вид, [пути])] в порядке LABELS."""
    out = {}
    for x in items():
        out.setdefault(x['label'], []).append(x['path'])
    return sorted(out.items(), key=lambda kv: LABELS.index(kv[0]) if kv[0] in LABELS else 99)


def driver():
    """Чьё ВУ в пакете (выбрано в «📁 Пакет документов»), '' — не выбрано."""
    from utils import bot_settings
    return bot_settings.load().get('pack_driver', '')


def set_driver(name):
    from utils import bot_settings
    bot_settings.save(pack_driver=name)


def driver_files(driver):
    """Паспорт и прописка: Армада (если загружены), иначе старый bank_store 'driver_docs'."""
    if not driver:
        return []
    from utils import pack_armada
    return pack_armada.driver_files(driver)


def has_driver_docs():
    from utils import pack_armada
    return pack_armada.has_docs()


def letter(car='', driver=''):
    """(тема, вступление, [строки 📎], окончание) + [(имя вложения, путь)]."""
    groups = grouped()
    vu = {}
    if driver:
        try:
            from utils import pack_armada
            vu = pack_armada.vu_paths(driver)
        except Exception:
            vu = {}
    if vu and not any(label == 'Водительское удостоверение' for label, _ in groups):
        groups.append(('Водительское удостоверение', []))
        groups.sort(key=lambda kv: LABELS.index(kv[0]) if kv[0] in LABELS else 99)
    rows, files = [], []
    for label, paths in groups:
        if label == 'Водительское удостоверение':
            paths = [p for p in (vu.get('licensePhotoFront') or (paths[0] if paths else ''),
                                 vu.get('licensePhotoBack') or (paths[1] if len(paths) > 1 else '')) if p]
        word = any(p.lower().endswith(('.doc', '.docx')) for p in paths)
        title = label + (' ' + company.get('name') if label == 'Карточка организации' else '')
        rows.append(title + (' (Word)' if word else '') + (' — с двух сторон' if len(paths) == 2 and label in
                                                           ('СТС', 'Водительское удостоверение') else
                                                           f' — {len(paths)} стр.' if len(paths) > 2 else ''))
        for i, p in enumerate(paths, 1):
            ext = os.path.splitext(p)[1]
            sides = len(paths) == 2 and label in ('СТС', 'Водительское удостоверение')
            part = (' лицевая' if i == 1 else ' оборот') if sides else (f' {i}' if len(paths) > 1 else '')
            who = car if car and label in ('СТС', 'Договор аренды ТС') else \
                driver.split()[0] if driver and label == 'Водительское удостоверение' else ''
            files.append((f'{label}{" " + who if who else ""}{part}{ext}', p))
    for label, path in driver_files(driver):
        ext = os.path.splitext(path)[1]
        rows.append(label + (' (PDF)' if ext.lower() == '.pdf' else ''))
        files.append((f'{label} {driver.split()[0]}{ext}', path))
    about = ', '.join(x for x in (f'а/м {car}' if car else '', f'водитель {driver}' if driver else '') if x)
    subject = 'Данные перевозчика ' + company.get('name') + (f' — {about}' if about else '')
    intro = 'Добрый день!\n\nПо вашему запросу направляем данные перевозчика' + (f' ({about})' if about else '') + ':'
    outro = 'Если нужно что-то ещё — ответьте на это письмо или позвоните.'
    return subject, intro, rows, outro, files


def shrink(path, side=2400, quality=85):
    """Фото документа уменьшить (длинная сторона до 2400 px, JPEG 85) — текст читается, письмо лёгкое.
    26.11: HEIC с iPhone (многие у заказчиков не откроют) → JPEG, путь в списке меняется. Не картинка — не трогаем."""
    low = path.lower()
    heic = low.endswith(('.heic', '.heif'))
    if not (heic or low.endswith(('.jpg', '.jpeg', '.png'))) or (not heic and os.path.getsize(path) < 800_000):
        return path
    try:
        from PIL import Image, ImageOps
        if heic:
            from pillow_heif import register_heif_opener
            register_heif_opener()
        img = ImageOps.exif_transpose(Image.open(path)).convert('RGB')
        img.thumbnail((side, side))
        new = os.path.splitext(path)[0] + '.jpg' if heic else path
        img.save(new, 'JPEG', quality=quality, optimize=True)
        if new != path:
            os.remove(path)
            _rename(path, new)
        return new
    except Exception:
        return path


def _rename(old, new):
    have = items_all()
    for x in have:
        if x['path'] == old:
            x['path'] = new
    with open(_index(), 'w', encoding='utf-8') as f:
        json.dump(have, f, ensure_ascii=False)


def items_all():
    try:
        with open(_index(), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return []
