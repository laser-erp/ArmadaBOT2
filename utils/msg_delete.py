"""Кнопка «🗑 Убрать» у сообщений бота (Евгений 16.12: «сделать к каждому сообщению кнопку чтобы оно исчезало»).
Один общий обработчик `delmsg` (handlers/user/msg_delete.py) удаляет своё сообщение бота и в Telegram, и в MAX.
Кнопка добавляется централизованно: Telegram/MAX через RoutingBot.request (utils.msg_delete.add),
прямые отправки в MAX — через maxbot/outgoing.with_menu (DEL_ROW)."""
import json

DEL_CB = 'delmsg'
DEL_TEXT = '🗑 Убрать'
DEL_BUTTON = {'text': DEL_TEXT, 'callback_data': DEL_CB}
# методы, к сообщениям которых добавляем кнопку (отправка и правка текста/подписи)
METHODS = ('sendmessage', 'senddocument', 'sendphoto', 'sendvideo', 'sendaudio', 'sendvoice', 'sendanimation',
           'editmessagetext', 'editmessagecaption')


def add(method, data):
    """Добавить «🗑 Убрать» в reply_markup (data['reply_markup'] — JSON-строка или dict, как в aiogram).
    Нижнюю клавиатуру (reply) и force_reply не трогаем — inline-кнопку туда не добавить.
    Временные «⏳ Думаю…» пропускаем (бот сам их убирает/правит)."""
    m = str(method or '').lower()
    if m not in METHODS:
        return data
    if str(data.get('text') or data.get('caption') or '').lstrip().startswith('⏳'):
        return data
    raw = data.get('reply_markup')
    is_str = isinstance(raw, str)
    markup = None
    if is_str:
        try:
            markup = json.loads(raw)
        except ValueError:
            return data
    elif isinstance(raw, dict):
        markup = raw
    if markup is None:
        markup = {'inline_keyboard': [[dict(DEL_BUTTON)]]}
    elif 'inline_keyboard' in markup:
        rows = markup.get('inline_keyboard') or []
        if any(str(b.get('callback_data')) == DEL_CB for r in rows for b in r):
            return data
        if sum(len(r) for r in rows) >= 95:  # у Telegram лимит 100 кнопок
            return data
        rows.append([dict(DEL_BUTTON)])
        markup['inline_keyboard'] = rows
    else:
        return data  # reply-клавиатура / force_reply / remove_keyboard — оставляем как есть
    data['reply_markup'] = json.dumps(markup, ensure_ascii=False) if is_str else markup
    return data
