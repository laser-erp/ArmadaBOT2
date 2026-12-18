from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, ReplyKeyboardMarkup

from utils.service import generate_track_id


def _btn(text, data):
    return InlineKeyboardButton(text=text, callback_data=data)


def admin_menu():
    """2.12 (Евгений: «скомпоновать по смыслу кнопки меню») — по ходу работы: данные перевозчика → заявка → рейс →
    деньги → справочники.
    Подписи короче — в MAX по две в ряд обрезались («Рассчитать з…»)."""
    markup = InlineKeyboardMarkup(row_width=2)
    markup.row(_btn('📤 Данные перевозчика', 'pk_send'))  # Евгений 2.12: сначала данные перевозчика, потом заявка
    markup.row(_btn('📄 Заявка', 'zv_new'), _btn('✏️ Дописать в заявку', 'zv_open'))
    markup.row(_btn('📦 Заказы', 'orders_list'), _btn('🧮 Рассчитать', 'confirm_order'))  # рейсы
    markup.row(_btn('📝 Изменить заказ', 'update_inform'))
    markup.row(_btn('💳 Оплаты', 'bank_list'), _btn('💸 Расход', 'expense_start'), _btn('💰 Зарплата', 'del_balance'))  # деньги
    markup.row(_btn('👥 Водители и машины', 'adm_people'), _btn('⚙️ Ещё', 'adm_more'))  # справочники
    return markup


def admin_people_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.row(_btn('👤 Добавить водителя', 'add_rider'), _btn('✏️ Изменить водителя', 'drv_f_start'))
    markup.row(_btn('🗑 Удалить водителя', 'del_rider'), _btn('🚗 Добавить машину', 'add_cars'))
    markup.row(_btn('🚚 Тип кузова', 'body_menu'))  # 25.11: в счёт/акт
    markup.row(_btn('🚫 Закрыть смену водителя (открыта по ошибке)', 'shc_pick'))  # 7.12
    markup.row(_btn('🔙 Назад', 'menu_close'))
    return markup


def admin_more_menu():
    markup = InlineKeyboardMarkup(row_width=2)
    markup.row(_btn('📊 Стоимость км', 'rep_menu'), _btn('📅 Дни выплаты ЗП', 'pset_menu'))
    markup.row(_btn('🔧 Изменить ЕТО', 'update_eto'), _btn('❌ Удалить заказ', 'del_order'))
    markup.row(_btn('🖋 Подпись и печать', 'brand_menu'), _btn('🔄 Обновить бота', 'upd_menu'))
    markup.row(_btn('🔙 Назад', 'menu_close'))
    # 30.11 (Евгений: «может хватит разных кнопок»): «Оплаты» — в главном меню; «Пакет документов» — внутри
    # «📤 Данные перевозчика»; «Заметка для Claude» — командой /bug; «Проверить почту» — бот сам пишет, если почта
    # сломалась и когда снова заработала
    return markup


def menu_notification():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(InlineKeyboardButton(text='💰 Выплатить зарплату', callback_data="del_balance"))
    return markup


def done_order():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(InlineKeyboardButton(text='✅ Отработать заказ.', callback_data="done_order"))
    return markup

def nds_menu():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(InlineKeyboardButton(text='💳 Оплата с НДС', callback_data="payment_nds"))
    markup.add(InlineKeyboardButton(text='💳 Оплата без НДС', callback_data="payment_nnds"))
    markup.add(InlineKeyboardButton(text='💵 Оплата наличными', callback_data="payment_money"))
    return markup


def update_track_menu():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(InlineKeyboardButton(text='📅 Дата', callback_data="inform_date"))
    markup.add(InlineKeyboardButton(text='🏢 Заказчик', callback_data="inform_customer"))
    markup.add(InlineKeyboardButton(text='🛣 Маршрут', callback_data="inform_track"))
    markup.add(InlineKeyboardButton(text='📊 НДС', callback_data="inform_nds"))
    markup.add(InlineKeyboardButton(text='📊 Без НДС', callback_data="inform_nnds"))
    markup.add(InlineKeyboardButton(text='💵 Наличные', callback_data="inform_money"))
    markup.add(InlineKeyboardButton(text='📎 Документы', callback_data="inform_document"))
    return markup


def update_eto_menu():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(InlineKeyboardButton(text='📏 Показания одометра', callback_data="information_odometr"))
    markup.add(InlineKeyboardButton(text='🛢 Уровень масла в ДВС', callback_data="information_dvs"))
    markup.add(InlineKeyboardButton(text='🛢 Остаток масла на доливку', callback_data="information_oil"))
    markup.add(InlineKeyboardButton(text='💧 Уровень ОЖ', callback_data="information_og"))
    markup.add(InlineKeyboardButton(text='⚙️ Уровень ГУР', callback_data="information_gur"))
    markup.add(InlineKeyboardButton(text='⛽️ Остаток топлива в литрах', callback_data="information_fuel"))
    return markup

def upload_document():
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    markup.add(InlineKeyboardButton(text='✅ Завершить загрузку документов', callback_data="end_document"))
    return markup


def back_menu_upload(track_id):
    number = generate_track_id(str(track_id))
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    markup.add(InlineKeyboardButton(text=f'✏️ Изменить заказ {number}', callback_data=f"update_track_{track_id}"))
    markup.add(InlineKeyboardButton(text='🔙 Назад', callback_data="menu_close"))
    return markup


def back_menu_upload_eto(row):
    markup = InlineKeyboardMarkup(resize_keyboard=True, row_width=6)
    markup.add(InlineKeyboardButton(text=f'➡️ Продолжить изменения', callback_data=f"date_choose_{row}"))
    markup.add(InlineKeyboardButton(text='🔙 Назад', callback_data="menu_close"))
    return markup