"""Письма, которые не документы заказчика: наши же (копия с ящика бота) и картинки из подписи/цитаты."""
import re

from utils import bank_store


def decor(name, path):
    """Картинка из подписи/цитаты (наш logo.png, image001.png) — не документ."""
    import os
    n = os.path.basename(str(name)).lower()
    return bool(re.match(r'^(logo|image\d*|signature\w*|outlook\w*)\.(png|jpe?g|gif)$', n)) and os.path.getsize(path) < 100_000


def own(letter):
    """Письмо от нас самих: с ящика бота (buh@/info@) или его Message-ID — среди отправленных ботом."""
    from email.utils import parseaddr
    from utils import mailbox
    sender = parseaddr(letter.get('from') or '')[1].lower()
    return sender in [b[1].lower() for b in mailbox.boxes()] or \
        bool(letter.get('message_id')) and letter['message_id'] in bank_store.load('mail_sent')
