"""Пакет «Данные перевозчика»: документы водителя из Армады (28.12.2026, правило 35).

ВУ (лицевая/оборотная) и паспорт/прописка берутся из карточки водителя Армады, если там загружены;
иначе — старые файлы бота (`files/pack`, `bank_store 'driver_docs'`). Старые файлы не удаляем.
"""
import os

from utils import armada_driver_pull as adp
from utils import armada_driver_write as adw

VU = 'Водительское удостоверение'


def target(driver=''):
    """Чей водитель: выбранный в пакете, иначе — единственный водитель Армады."""
    if driver:
        return driver
    try:
        from utils import pack_store
        name = pack_store.driver()
        if name:
            return name
    except Exception:
        pass
    try:
        ds = adp.all_drivers()
        return ds[0]['name'] if len(ds) == 1 else ''
    except Exception:
        return ''


def _files(driver):
    who = target(driver)
    docs = adp.driver_docs(name=who)
    ph = docs.get('photos') or {}
    key = docs.get('driverId') or who
    out = {}
    for field in adp.PHOTO_FIELDS:
        if ph.get(field):
            path = adw.photo_file(ph[field], (key or 'driver') + '_' + field)
            if path:
                out[field] = path
    return out


def vu_paths(driver=''):
    """Фото ВУ из Армады: {'licensePhotoFront': путь, 'licensePhotoBack': путь} (только имеющиеся)."""
    f = _files(driver)
    return {k: f[k] for k in ('licensePhotoFront', 'licensePhotoBack') if f.get(k)}


def driver_files(driver):
    """[(«Паспорт»/«Прописка», путь)] — Армада, иначе старый bank_store 'driver_docs'."""
    if not driver:
        return []
    arm = _files(driver)
    from utils import bank_store
    rec = (bank_store.load('driver_docs') or {}).get(driver) or {}
    out = []
    for field, key, label in (('passportPhoto', 'passport', 'Паспорт'),
                              ('passportRegPhoto', 'propiska', 'Прописка')):
        path = arm.get(field) or rec.get(key)
        if path and os.path.exists(path):
            out.append((label, path))
    return out


def has_docs():
    """Есть ли у бота/Армады хоть какие-то фото водителя для пакета (включая ВУ)."""
    from utils import bank_store
    for rec in (bank_store.load('driver_docs') or {}).values():
        if any((rec or {}).get(k) for k in ('passport', 'propiska')):
            return True
    try:
        return any(d.get('photos') for d in adp.all_drivers())
    except Exception:
        return False


def counts():
    """Сколько сторон пакета есть с учётом Армады (ВУ), для статуса и «дозагрузить»."""
    from utils import pack_store
    have = {label: len(p) for label, p in pack_store.grouped()}
    vu = vu_paths()
    if vu:
        local = have.get(VU, 0)
        front = bool(vu.get('licensePhotoFront')) or local >= 1
        back = bool(vu.get('licensePhotoBack')) or local >= 2
        have[VU] = (1 if front else 0) + (1 if back else 0)
    return have
