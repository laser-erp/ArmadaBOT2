import datetime

text_order = '''<b>Заявка оформлена</b>🔔


<b>Информация о заявке</b>❗
🔵Номер заказа - {}
🔵Дата - {}
🔵Водитель - {}
🔵Автомобиль - {}
🔵Маршрут - {}
🔵Одометр на начало заказа - {}


'''


text_cabinet ='''<b>Личный кабинет</b>
🔵 Ваше имя: {}
🔵 Количество заявок: {}
🔵 Ваш баланс: {} рублей
'''


def order_menu(args):
    if args['status'] == 'payment':
        text_order_menu = '''<b>Заявка</b>
🔵 Маршрут: {}
🔵 Статус: Оплачено
🔵 Дата: {}
🔵 Заработано: {} рублей
        '''.format(args['track'], args['time'], args['salary'])
        return text_order_menu
    elif args['status'] == 'unpay':
        text_order_menu = '''<b>Заявка</b>
🔵 Маршрут: {}
🔵 Дата: {}
🔵 Статус: Ожидает оплаты
                '''.format(args['track'], args['time'])
    elif args['status'] == 'active':
        text_order_menu = '''<b>Заявка</b>
🔵 Маршрут: {}
🔵 Дата: {}
🔵 Статус: Активна
                '''.format(args['track'], args['time'])

    return text_order_menu