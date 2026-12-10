"""Где сейчас каждый водитель (шаг диалога и введённое) — в файле, а не только в памяти (Евгений 1.12:
«после обновления водителя возвращать к тому же шагу — как было перед обновлением»).
Как MemoryStorage aiogram, но после каждого изменения сохраняет всё в files/fsm.pickle (атомарно), при запуске — читает.
Файл только на сервере, читает только сам бот (pickle — свой же файл)."""
import os
import pickle

from aiogram.contrib.fsm_storage.memory import MemoryStorage

FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'files', 'fsm.pickle')


def load(path=FILE):
    try:
        with open(path, 'rb') as f:
            return pickle.load(f)
    except Exception:
        return {}


class SavedStorage(MemoryStorage):
    def __init__(self, path=FILE):
        super().__init__()
        self.path = path
        self.data.update(load(path))

    def _save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + '.tmp'
            with open(tmp, 'wb') as f:
                pickle.dump(self.data, f)
            os.replace(tmp, self.path)
        except Exception:
            pass  # не мешаем боту работать

    async def set_state(self, **kw):
        await super().set_state(**kw)
        self._save()

    async def set_data(self, **kw):
        await super().set_data(**kw)
        self._save()

    async def update_data(self, **kw):
        await super().update_data(**kw)
        self._save()

    async def reset_state(self, **kw):
        await super().reset_state(**kw)
        self._save()

    async def set_bucket(self, **kw):
        await super().set_bucket(**kw)
        self._save()

    async def update_bucket(self, **kw):
        await super().update_bucket(**kw)
        self._save()

    async def close(self):
        self._save()
        await super().close()


def state_of(data, user_id):
    """Шаг водителя (в личке chat = user) из сохранённого файла или None."""
    for chat in (str(user_id), user_id):
        rec = (data.get(chat) or {}).get(str(user_id)) or (data.get(chat) or {}).get(user_id)
        if rec:
            return rec.get('state')
    return None
