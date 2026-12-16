from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup
import config

menu = {
    'orders': '\U0001f4cb \u041c\u043e\u0438 \u0437\u0430\u043a\u0430\u0437\u044b',
    'help': '\u2139\ufe0f \u0418\u043d\u0441\u0442\u0440\u0443\u043a\u0446\u0438\u044f',
    'add_order': '➕ \u0421\u043e\u0437\u0434\u0430\u0442\u044c \u0437\u0430\u043a\u0430\u0437',
    'cancel_order': '❌ \u0417\u0430\u043a\u0440\u044b\u0442\u044c \u0437\u0430\u043a\u0430\u0437',
    'cabinet': '\U0001f464 \u041b\u0438\u0447\u043d\u044b\u0439 \u043a\u0430\u0431\u0438\u043d\u0435\u0442',
    'callback': '\U0001f4de \u0421\u0432\u044f\u0437\u0430\u0442\u044c\u0441\u044f \u0441 \u0430\u0434\u043c\u0438\u043d\u0438\u0441\u0442\u0440\u0430\u0442\u043e\u0440\u043e\u043c',
    'eto': '\U0001f6e0\ufe0f \u0415\u0422\u041e',
    'departed': '\U0001f69b \u0412\u044b\u0435\u0445\u0430\u043b',
    'loading': '\U0001f69a \u041d\u0430 \u0437\u0430\u0433\u0440\u0443\u0437\u043a\u0435',
    'close_shift': '\U0001f512 \u0417\u0430\u043a\u0440\u044b\u0442\u044c \u0441\u043c\u0435\u043d\u0443',
    'open_shift': '\U0001f680 \u041e\u0442\u043a\u0440\u044b\u0442\u044c \u0441\u043c\u0435\u043d\u0443',
    'admin_panel': '\U0001f6e1 \u0410\u0434\u043c\u0438\u043d-\u043f\u0430\u043d\u0435\u043b\u044c'
}


def main_menu_not_shift():
    """Смена закрыта — только «Открыть смену»."""
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(InlineKeyboardButton(text=menu['open_shift'], callback_data="open_shift"))
    return markup


def main_menu_not_shift_restricted():
    """\u041c\u0435\u043d\u044e \u043f\u0440\u0438 \u0437\u0430\u043a\u0440\u044b\u0442\u043e\u0439 \u0441\u043c\u0435\u043d\u0435 (\u0437\u0430\u0431\u043b\u043e\u043a\u0438\u0440\u043e\u0432\u0430\u043d\u043e)"""
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(InlineKeyboardButton(text=menu['cabinet'], callback_data="cabinet"))
    markup.add(InlineKeyboardButton(text=menu['help'], callback_data="help"))
    return markup


def main_menu_yes_shift(user_id=None, status=None, eto_done=False):
    """Смена открыта, заказа нет (Евгений 18.11): нет ЕТО → «ЕТО»; ЕТО пройдено → «Выехал»; выехал → «На загрузке»."""
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    if status == 'departed':
        markup.add(InlineKeyboardButton(text=menu['loading'], callback_data="loading"))
        return markup
    if not eto_done:
        markup.add(InlineKeyboardButton(text=menu['eto'], callback_data="eto"))
    else:
        markup.add(InlineKeyboardButton(text=menu['departed'], callback_data="departed"))
    markup.add(InlineKeyboardButton(text=menu['close_shift'], callback_data="ask_close_shift"))
    return markup


def main_menu_close_order(loaded=True, step=None):
    """Идёт заказ — по шагам (Евгений 1.12: «иначе водитель закроет, не проставив все шаги»):
    сначала только «📦 Загрузился» (водителю — адрес выгрузки с контактом), после него — «Закрыть заказ».
    15.12: после «Загрузился» — шаги факта разгрузки строго по порядку (step из utils/unload_facts.next_step):
    прибыл → «Выгружают» → убыл → состояние груза → замечания → «Закрыть заказ». step=None — как раньше (для старых
    вызовов)."""
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    if not loaded:
        markup.add(InlineKeyboardButton(text='📦 Загрузился', callback_data='loaded'))
    elif step and step != 'close':
        from utils.unload_facts import STEP_BUTTONS  # 15.12: подпись и callback шага выгрузки
        label, cb = STEP_BUTTONS.get(step, (menu['cancel_order'], 'cancel_order'))
        markup.add(InlineKeyboardButton(text=label, callback_data=cb))
    else:
        markup.add(InlineKeyboardButton(text=menu['cancel_order'], callback_data="cancel_order"))
    markup.add(InlineKeyboardButton(text='📋 Адреса заказа', callback_data='order_info'))  # 1.12: только посмотреть
    return markup


def main_menu():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(InlineKeyboardButton(text=menu['add_order'], callback_data="add_order"))
    markup.add(InlineKeyboardButton(text=menu['cancel_order'], callback_data="cancel_order"))
    markup.add(InlineKeyboardButton(text=menu['departed'], callback_data="departed"))
    markup.add(InlineKeyboardButton(text=menu['loading'], callback_data="loading"))
    markup.add(InlineKeyboardButton(text=menu['eto'], callback_data="eto"))
    return markup


def add_admin_panel_button(markup):
    markup.add(InlineKeyboardButton(text=menu['admin_panel'], callback_data="start_admin_query"))
    return markup


def oil_menu():
    """Остаток масла на доливку (ЕТО, столбец G). 24.11: у 3,5 / 2,5 / 1,5 л был тот же ответ, что у 3 / 2 / 1 л."""
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=3)
    markup.add(*[InlineKeyboardButton(text=f'{v.replace(".", ",")} л', callback_data=f'oil_{v}')
                 for v in ('4', '3.5', '3', '2.5', '2', '1.5', '1', '0.5')])
    markup.add(InlineKeyboardButton(text='Масла на доливку нет', callback_data="oil_no"))
    return markup


def water_menu():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    markup.add(InlineKeyboardButton(text='\u041c\u0430\u043a\u0441\u0438\u043c\u0443\u043c', callback_data="water_max"))
    markup.add(InlineKeyboardButton(text='\u0421\u0435\u0440\u0435\u0434\u0438\u043d\u0430', callback_data="water_ser"))
    markup.add(InlineKeyboardButton(text='\u041c\u0438\u043d\u0438\u043c\u0443\u043c', callback_data="water_min"))
    return markup


def gur_menu():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    markup.add(InlineKeyboardButton(text='\u041c\u0430\u043a\u0441\u0438\u043c\u0443\u043c', callback_data="gur_max"))
    markup.add(InlineKeyboardButton(text='\u0421\u0435\u0440\u0435\u0434\u0438\u043d\u0430', callback_data="gur_ser"))
    markup.add(InlineKeyboardButton(text='\u041c\u0438\u043d\u0438\u043c\u0443\u043c', callback_data="gur_min"))
    return markup


def maslo_menu():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    markup.add(InlineKeyboardButton(text='\u041c\u0430\u043a\u0441\u0438\u043c\u0443\u043c', callback_data="maslo_max"))
    markup.add(InlineKeyboardButton(text='\u0412\u044b\u0448\u0435 \u0441\u0435\u0440\u0435\u0434\u0438\u043d\u044b', callback_data="maslo_higher"))
    markup.add(InlineKeyboardButton(text='\u0421\u0435\u0440\u0435\u0434\u0438\u043d\u0430', callback_data="maslo_ser"))
    markup.add(InlineKeyboardButton(text='\u0412\u044b\u0448\u0435 \u043c\u0438\u043d\u0438\u043c\u0443\u043c\u0430', callback_data="maslo_low"))
    markup.add(InlineKeyboardButton(text='\u041c\u0438\u043d\u0438\u043c\u0443\u043c', callback_data="maslo_min"))
    return markup


def number_order():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    markup.add(InlineKeyboardButton(text='1', callback_data="number_1"))
    markup.add(InlineKeyboardButton(text='2', callback_data="number_2"))
    markup.add(InlineKeyboardButton(text='3', callback_data="number_3"))
    markup.add(InlineKeyboardButton(text='4', callback_data="number_4"))
    markup.add(InlineKeyboardButton(text='5', callback_data="number_5"))
    return markup


def yes_or_no(id):
    """«Заправляли машину?» при закрытии заказа."""
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    markup.add(InlineKeyboardButton(text='\u0414\u0430', callback_data=f"yes_{id}"))
    markup.add(InlineKeyboardButton(text='\u041d\u0435\u0442', callback_data=f"no_{id}"))
    return markup


def track_add_menu(id):
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    markup.add(InlineKeyboardButton(text='\u0414\u0430, \u0437\u0430\u043a\u0440\u044b\u0442\u044c', callback_data=f"no_track_{id}"))
    markup.add(InlineKeyboardButton(text='\u041d\u0435\u0442', callback_data="back_menu"))
    return markup


def count_track_menu():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    markup.add(InlineKeyboardButton(text='1', callback_data="count_1"))
    markup.add(InlineKeyboardButton(text='2', callback_data="count_2"))
    markup.add(InlineKeyboardButton(text='3', callback_data="count_3"))
    markup.add(InlineKeyboardButton(text='4', callback_data="count_4"))
    markup.add(InlineKeyboardButton(text='5', callback_data="count_5"))
    return markup


def close_shift_yes_or_no():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    markup.add(InlineKeyboardButton(text='\u0414\u0430', callback_data="close_shift"))
    markup.add(InlineKeyboardButton(text='\u041d\u0435\u0442', callback_data="back_menu"))
    return markup


def ask_document(track_id=None):
    """16.12: кнопки помнят свой заказ (track_id в callback), чтобы старая «Без фото» не закрыла другой заказ."""
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    yes = f"document_yes_{track_id}" if track_id is not None else "document_yes"
    no = f"document_no_{track_id}" if track_id is not None else "document_no"
    # 2.12 (Евгений: «тут нужно вопрос задавать» — на «прикрепите или отправьте без файла?» было «Да/Нет»)
    markup.add(InlineKeyboardButton(text='📷 Прикрепить фото документов', callback_data=yes))
    markup.add(InlineKeyboardButton(text='Без фото', callback_data=no))
    return markup


def close_order(track_id=None):
    """16.12: кнопки помнят свой заказ (track_id в callback) — старая «Завершить заказ» не угадывает заказ."""
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    end = f"end_order_{track_id}" if track_id is not None else "end_order"
    down = f"download_{track_id}" if track_id is not None else "download"
    markup.add(InlineKeyboardButton(text='\u0417\u0430\u0432\u0435\u0440\u0448\u0438\u0442\u044c \u0437\u0430\u043a\u0430\u0437', callback_data=end))
    markup.add(InlineKeyboardButton(text='\u0417\u0430\u0433\u0440\u0443\u0437\u0438\u0442\u044c', callback_data=down))
    return markup
