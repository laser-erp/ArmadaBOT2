"""Раз в 5 минут — новые письма в ящике заявок (utils/mailbox.py): письмо отправляем в Армаду (27.12.2026),
вид/поля оттуда; заявка → карточка админу, остальное — уведомления. Армада недоступна — очередь + прежний путь."""
import datetime
import logging
import os

from utils import bank_store, mail_guard

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'files', 'mail')


# 27.12.2026: разбор одного письма вынесен в mail_process (файл был >200 строк); имена реэкспортируются.
from handlers.admin.mail_process import _Admins, _drop, _one, _pochta, _sender, _zayavka  # noqa: E402,F401
from handlers.admin.mail_relearn import _relearn  # noqa: E402  (1.12: вынесено без изменений)
from utils import mail_dedup  # noqa: E402

_one = mail_dedup.wrap(_one, _drop)  # 27.12: то же письмо с другим UID (после бэкапа) — не разбираем второй раз


async def check_job(bot):
    from utils import mailbox
    from handlers.admin.mail_check import reload_config
    reload_config()  # 30.11: новый пароль в config.py подхватывается без перезапуска
    mail_dedup.seed()  # 27.12: старые заявки/ответы — в mail_done сразу, не дожидаясь нового письма
    os.makedirs(DIR, exist_ok=True)
    try:
        await _relearn(bot)  # 30.11: после доучивания — отложенные документы заново
    except Exception:
        logging.exception('Почта: повторное распознавание')
    for box in mailbox.boxes():  # info@ и buh@
        await _check_box(bot, box)
    from handlers.admin.mail_armada import retry_pending  # 27.12: письма, не ушедшие в Армаду, — из очереди
    try:
        await retry_pending(_Admins(bot))
    except Exception:
        logging.exception('Почта: повтор отправки в Армаду')


async def _check_box(bot, box):
    """Проверить ящик. 16.12 (аудит 1.13): разбираем ВСЕ новые письма пачками по 20; last_uid сохраняем только
    ПОСЛЕ разбора пачки (сбой/исключение не теряет остаток). Ошибка в одном письме не отменяет остальные."""
    from utils import mailbox
    user = box[1]
    from utils import mail_proc
    all_st = bank_store.load('mail')
    st = all_st.get(user, {})
    pending, announced, batches = st.get('last_uid'), False, 0
    while True:
        try:
            # 14.12: чтение и разбор письма — в отдельном процессе с таймаутом: «плохое» письмо больше не вешает бота
            res = await mail_proc.fetch_new(box, pending, DIR, timeout=120)
            if res.get('timeout'):
                stuck = res.get('stuck_uid')
                if stuck is not None:
                    all_st = bank_store.load('mail')
                    all_st[user] = {**all_st.get(user, {}), 'last_uid': stuck, 'fails': 0}
                    bank_store.save('mail', all_st)
                    logging.error('Почта: письмо uid %s не разобралось за 2 мин — пропустил', stuck)
                    await _Admins(bot).answer(
                        f'📧 Письмо из почты {user} (uid {stuck}) не разобралось за 2 минуты — пропустил его, '
                        'чтобы бот не завис. Откройте ящик и посмотрите вручную.')
                    return
                raise TimeoutError('mail fetch timeout')
            if res.get('error'):
                raise RuntimeError(res['error'])
            # 27.12: восстановление из бэкапа (UID назад / сотни «новых») — не рассылаем старые письма пачкой
            pending, res = await mail_guard.check(bot, _Admins(bot), user, pending, res, DIR)
            last, letters = res['last'], res['letters']
        except Exception as e:
            fails = st.get('fails', 0) + 1  # 1.12: сервер почты ночью/утром иногда не отвечает 1–2 раза — это не повод писать
            if isinstance(e, (TimeoutError, OSError)) and fails < 4:
                logging.warning('Почта: %s не ответила (%s), попытка %s — проверю через 5 мин', user, type(e).__name__, fails)
            else:
                logging.exception('Почта: не зашли в ящик %s', user)
            all_st = bank_store.load('mail')
            all_st[user] = {**st, 'fails': fails}
            today = datetime.date.today().isoformat()
            if fails >= 4 and st.get('error_day') != today:  # ~20 мин подряд не работает — сообщить, раз в день
                all_st[user]['error_day'] = today
                await _Admins(bot).answer(f'📧 Почта {user} не отвечает уже ~20 минут: {str(e)[:150]}. '
                                          'Письма не пропадут — прочитаю, как только почта заработает.')
            bank_store.save('mail', all_st)
            return
        if not announced:  # 30.11: была ошибка входа — сказать, что почта снова работает (только если писали о сбое)
            announced = True
            if st.get('error_day'):
                await _Admins(bot).answer(f'✅ Почта {user} снова работает — письма читаю.')
        if not letters:
            pending = last
            break
        if pending is not None and last <= pending:  # защита от повторной пачки (сбой/мок): не дублируем
            pending = last
            break
        for letter in letters:
            letter['box'] = user  # 27.12: письмо в Армаду знает ящик (до _one); ниже ставится как раньше
            try:
                await _one(bot, letter, user)
            except Exception:
                logging.exception('Почта: письмо uid %s из %s не разобралось', letter.get('uid'), user)
                await _Admins(bot).answer(
                    f'📧 Письмо из почты {user} (uid {letter.get("uid")}) не разобралось — пропустил его, '
                    'чтобы не потерять остальные. Откройте ящик и посмотрите вручную.')
        pending = last
        all_st = bank_store.load('mail')
        all_st[user] = {**all_st.get(user, {}), 'last_uid': pending, 'error_day': '', 'fails': 0}
        bank_store.save('mail', all_st)
        st = all_st[user]
        batches += 1
        # fetch_new отдаёт до 20 писем за раз; если пришло меньше 20 — новых больше нет, лишний заход не нужен
        if len(letters) < 20 or batches >= 100:  # не больше 2000 писем за один запуск
            break
    all_st = bank_store.load('mail')
    all_st[user] = {**all_st.get(user, {}), 'last_uid': pending, 'error_day': '', 'fails': 0}
    bank_store.save('mail', all_st)
