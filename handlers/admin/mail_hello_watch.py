"""Письма на Hello@ (алиас info@): в ящике info@ они лежат в папке hello, а не в INBOX.
Читаем отдельной папкой с собственным UID-состоянием; первый запуск только запоминает max UID."""
import logging

from utils import bank_store, mail_guard

KEY = 'info@armada.sx|hello'


async def check_job(bot):
    from utils import mailbox, mail_proc
    from handlers.admin.mail_watch import _one, _Admins, DIR
    boxes = [b for b in mailbox.boxes() if b[1] == 'info@armada.sx']
    if not boxes:
        return
    all_st = bank_store.load('mail')
    st = all_st.get(KEY, {})
    pending = st.get('last_uid')
    try:
        res = await mail_proc.fetch_new(boxes[0], pending, DIR, timeout=120, imap_folder='hello')
        if res.get('error'):
            raise RuntimeError(res['error'])
        pending, res = await mail_guard.check(bot, _Admins(bot), 'info@armada.sx', pending, res, DIR, key=KEY)
        last, letters = res.get('last'), res.get('letters') or []
    except Exception:
        logging.exception('Почта Hello: не прочитал папку hello')
        return
    for letter in letters:
        try:
            await _one(bot, letter, 'info@armada.sx')
        except Exception:
            logging.exception('Почта Hello: письмо uid %s не разобралось', letter.get('uid'))
    all_st = bank_store.load('mail')
    all_st[KEY] = {**all_st.get(KEY, {}), 'last_uid': last}
    bank_store.save('mail', all_st)
    if letters:
        logging.info('Почта Hello: обработано %s писем', len(letters))
