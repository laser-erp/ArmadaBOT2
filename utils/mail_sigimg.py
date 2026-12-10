"""Письмо с вложениями: картинки подписи (image001.png) — не документы, а текст письма — всегда в чат
(9.12, Евгений: ответ менеджера Почты пришёл как «📎 image001.png — не понял, что это», текста не было)."""
import os
import re

SIG = re.compile(r'(?i)^(image\d+|outlook-[\w-]+|logo\w*)\.(png|jpe?g|gif)$')
PIC = re.compile(r'(?i)\.(png|jpe?g|gif)$')
SMALL = 30000  # 9.12: у Метпром-Урала в подписи картинка с «случайным» именем (GicCYOM4….jpg, 14 917 байт) — фото документов весят сотни КБ


def _sig(f):
    name, path = f[0], f[1] if len(f) > 1 else ''
    if SIG.match(str(name)):
        return True
    try:
        return bool(PIC.search(str(name))) and os.path.getsize(path) < SMALL
    except OSError:
        return False


def strip(letter):
    """Убрать из письма картинки подписи; остались документы — их и разбираем, нет — как письмо без вложений."""
    letter['files'] = [f for f in letter.get('files') or [] if not _sig(f)]
    return letter


def with_body(letter, text):
    """К списку «📎 …» добавить начало текста письма (если он есть)."""
    body = re.sub(r'\n{3,}', '\n\n', (letter.get('body') or '').strip())[:700]
    return text + ('\n\n✉️ ' + body if body else '')
