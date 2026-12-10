"""Данные своей компании — в одном месте (30.11: Евгений хочет дать такого же бота корешу, тоже грузоперевозки).
По умолчанию — ООО «АРМАДА». Другая компания: в config.py на её сервере — COMPANY = {'name': 'ООО «…»', 'inn': '…', …}
(только то, что отличается). Код везде берёт отсюда, «Армада» в коде больше не зашита."""

DEFAULT = {
    'name': 'ООО «АРМАДА»',        # как в письмах и документах
    'short': 'АРМАДА',             # в шапке письма, «Бухгалтерия АРМАДА»
    'file_name': 'ООО АРМАДА',     # в именах файлов (без кавычек)
    'inn': '7802655283',
    'kpp': '781001001',
    'rs': '40702810420000043837',  # наш р/с — не путать с реквизитами заказчика
    'address_mark': 'Цветочная',   # слово из нашего адреса: где в заявке начинаются наши реквизиты
    'domain': 'armada.sx',         # почта и сайт
    'phone': '+7 965 073-00-02',
    'drive_folder': '1LKcc8rQ1FyvftwWs_gaZBCatohuGlsS7',  # папка Google Диска для документов заказов
}


def get(key):
    try:
        import config
        own = getattr(config, 'COMPANY', None) or {}
    except Exception:
        own = {}
    return own.get(key) or DEFAULT[key]


def is_ours(email):
    return bool(email) and email.lower().endswith('@' + get('domain'))
