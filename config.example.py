# Пример настроек. Настоящий config.py лежит только на сервере (в git не кладём).
# Скопируйте в config.py и заполните значения.
DATABASE_URL = None
GS_macros = None
GS_table = None
admin = None
bot_api = None
employees = None
host = None
name = None
password = None
port = None
token = None
user = None
# 30.11: нейросеть Яндекса добирает пункты заявки (utils/llm_fields.py). Ключ — только здесь, на сервере.
YANDEX_API_KEY = None
YANDEX_FOLDER = None
YANDEX_MODEL = None  # по умолчанию 'yandexgpt/latest'
# 1.12: отслеживание писем Почты России (tracking.pochta.ru → «Доступ к API»). Без них — открытая страница pochta.ru.
POCHTA_LOGIN = None
POCHTA_PASSWORD = None
# 9.12: API Авито (Авито Pro → Настройки → API), только чтение — недельный отчёт /avito.
AVITO_CLIENT_ID = None
AVITO_CLIENT_SECRET = None
