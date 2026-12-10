"""7.12: что пришло во время обновления — «бот обновлялся и не принял …, повторите». Запуск: python tests/test_missed.py"""
import datetime
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from aiogram import types  # noqa: E402
from utils import missed  # noqa: E402

now = 1_800_000_000
tg = [types.Update(**{'update_id': 1, 'message': {'message_id': 1, 'date': now - 30, 'text': '284727',
                                                    'chat': {'id': 5, 'type': 'private'}, 'from': {'id': 5, 'is_bot': False, 'first_name': 'Е'}}}),
      types.Update(**{'update_id': 2, 'callback_query': {'id': 'q', 'chat_instance': '1', 'data': 'loaded',
                                                         'from': {'id': 5, 'is_bot': False, 'first_name': 'Е'}}}),
      types.Update(**{'update_id': 3, 'message': {'message_id': 2, 'date': now - 7200, 'text': 'старое',
                                                    'chat': {'id': 6, 'type': 'private'}, 'from': {'id': 6, 'is_bot': False, 'first_name': 'Х'}}})]
got = missed.group(missed.from_tg(tg, now))
assert got == {5: '⏳ Бот обновлялся и не принял «284727» и нажатие кнопки. Повторите, пожалуйста.'}, got
mx = [{'update_type': 'message_created', 'timestamp': (now - 20) * 1000, 'message': {'sender': {'user_id': 9}, 'body': {'text': '12000'}}},
      {'update_type': 'message_callback', 'timestamp': (now - 5000) * 1000, 'callback': {'user': {'user_id': 8}}}]
assert missed.group(missed.from_max(mx, now)) == {9: '⏳ Бот обновлялся и не принял «12000». Повторите, пожалуйста.'}
print('OK')
