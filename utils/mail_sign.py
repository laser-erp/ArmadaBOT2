"""Подпись в письмах заказчикам (Евгений 26.11: «ну что это за подпись конченная»). По умолчанию — подпись отдела по брендбуку;
админ меняет в боте: «🖋 Подпись и печать» → «✉️ Подпись в письме». Хранится в bot_settings.json → 'mail_sign'."""
from utils import bot_settings

# по брендбуку 2.0, стр. 23: ответ от отдела — «Бухгалтерия АРМАДА», общий телефон; текстовая версия — после «--»
from utils import company  # noqa: E402
_D = company.get('domain')
DEFAULT = (f'С уважением,\nБухгалтерия {company.get("short")}\n{company.get("name")}\n{company.get("phone")}\n'
           f'buh@{_D} · {_D}')


ETRN_ID = '2MH019F6C4D60DA7800849C0EEB5B5E7AB8'  # 8.12 (Евгений): наш идентификатор участника ЭТрН — заказчики видят, что работаем с ЭТрН
ETRN = f'Работаем с ЭТрН (ЭПД). Наш оператор — Точка. Идентификатор участника: {ETRN_ID}'


def _etrn(sign):
    """Строка про ЭТрН — в конце любой подписи (и своей, сохранённой в боте), один раз."""
    return sign if ETRN_ID in sign else sign.rstrip() + '\n' + ETRN


def text():
    return _etrn((bot_settings.load().get('mail_sign') or DEFAULT).strip())


def save(value):
    lines = [' '.join(x.split()) for x in (value or '').strip().splitlines()]
    bot_settings.save(mail_sign='\n'.join(lines)[:600])


def add(body):
    return body.rstrip() + '\n\n--\n' + text()


# 26.11: пакет «Данные перевозчика» — с info@, без подписи директора (Евгений: «подпись генерального директора убрать»)
INFO_DEFAULT = f'С уважением,\n{company.get("name")}\n{company.get("phone")}\ninfo@{_D} · {_D}'


def info_text():
    return _etrn((bot_settings.load().get('mail_sign_info') or INFO_DEFAULT).strip())
