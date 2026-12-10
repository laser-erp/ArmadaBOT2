"""8.12: цвет кнопок (проба). Запуск: python tests/test_btn_style.py"""
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import btn_style  # noqa: E402
from maxbot import keyboards  # noqa: E402

raw = json.dumps({'inline_keyboard': [[{'text': 'Не нужно', 'callback_data': 'bk_no'}, {'text': 'Отправить', 'callback_data': 'tkq_18'}],
                                      [{'text': 'Назад', 'callback_data': 'menu_close'}, {'text': 'Ссылка', 'url': 'https://x.ru'}]]})
out = json.loads(btn_style.apply(raw))
assert [b.get('style') for r in out['inline_keyboard'] for b in r] == ['danger', 'success', None, None], out
assert btn_style.apply('не json') == 'не json' and btn_style.apply(None) is None  # чужое не трогаем
mx = keyboards.buttons(btn_style.apply(raw))
assert [b.get('intent') for r in mx for b in r] == ['negative', 'positive', None, None], mx
assert 'style' not in btn_style.strip(btn_style.apply(raw))
print('OK')
