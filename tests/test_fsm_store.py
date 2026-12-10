"""1.12: шаг водителя (состояние и данные) сохраняется в файл и читается после перезапуска."""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from utils import fsm_store  # noqa: E402

path = os.path.join(tempfile.mkdtemp(), 'fsm.pickle')


async def go():
    s = fsm_store.SavedStorage(path)
    await s.set_state(chat=7, user=7, state='wait_odometr')
    await s.update_data(chat=7, user=7, data={'track_id': 15})
    s2 = fsm_store.SavedStorage(path)  # «после обновления»
    assert await s2.get_state(chat=7, user=7) == 'wait_odometr'
    assert (await s2.get_data(chat=7, user=7))['track_id'] == 15
    assert fsm_store.state_of(fsm_store.load(path), 7) == 'wait_odometr'
    await s2.reset_state(chat=7, user=7, with_data=True)
    assert fsm_store.state_of(fsm_store.load(path), 7) is None

asyncio.run(go())
print('OK')
