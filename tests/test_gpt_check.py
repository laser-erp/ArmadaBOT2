"""1.12: /gpt — понятный ответ: работает / нет ключа / 403. Без сети. Запуск: python tests/test_gpt_check.py"""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.modules.setdefault('config', types.SimpleNamespace(admin=[1]))
from utils import llm_fields  # noqa: E402
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location('gpt_check', 'handlers/admin/gpt_check.py')
gpt_check = importlib.util.module_from_spec(spec); spec.loader.exec_module(gpt_check)

llm_fields._cfg = lambda: None
assert gpt_check.ping().startswith('❌ YandexGPT: ключа нет')
llm_fields._cfg = lambda: ('k', 'f', 'yandexgpt/latest')
R = {}


def post(url, json=None, timeout=None, headers=None):
    return types.SimpleNamespace(status_code=R['code'], text='x',
                                 json=lambda: {'result': {'alternatives': [{'message': {'text': 'Работаю'}}]}})


sys.modules['requests'] = types.SimpleNamespace(post=post)
R['code'] = 403
assert 'ai.languageModels.user' in gpt_check.ping()
R['code'] = 200
assert gpt_check.ping().startswith('✅ YandexGPT работает')
print('OK')
