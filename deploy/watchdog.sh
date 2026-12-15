#!/bin/bash
# Watchdog ArmadaBOT2 (14.12): поднимает бот, если процесс упал или завис (лог не обновляется).
# Cron: раз в минуту. Замок — один запуск за раз. Об аварии сообщает админам (say.py), но не чаще раза в 10 мин.
set -u
B=/root/armada-bot
cd "$B" || exit 1
exec 9>/tmp/armadabot-watchdog.lock
flock -n 9 || exit 0
# 15.12: идёт самообновление (держит /tmp/armada-bot-update.lock) — не стартуем бота, иначе два экземпляра
# разом (Telegram: TerminatedByOtherGetUpdates) и обновление откатывается. См. utils/single_instance.py.
exec 8>/tmp/armada-bot-update.lock
flock -n 8 || exit 0

LOG=$B/bot.log
MAX_IDLE_MIN=${MAX_IDLE_MIN:-2}
SAY_STAMP=/tmp/armadabot-watchdog.last-say

find_pid() {
  for p in $(pgrep -f "venv/bin/python -u bot.py" 2>/dev/null); do
    [ "$(readlink /proc/$p/cwd 2>/dev/null)" = "$B" ] && echo "$p" && return 0
  done
  return 1
}

say() {
  local now last
  now=$(date +%s)
  last=$(cat "$SAY_STAMP" 2>/dev/null || echo 0)
  [ $((now - last)) -lt 600 ] && return 0
  echo "$now" > "$SAY_STAMP"
  ( cd "$B" && timeout 30 venv/bin/python deploy/say.py "$1" ) >/dev/null 2>&1 || true
}

start_bot() {
  setsid -f bash -c "cd $B && exec env PYTHONUNBUFFERED=1 venv/bin/python -u bot.py >> $LOG 2>&1 < /dev/null" < /dev/null > /dev/null 2>&1
}

PID=$(find_pid || true)

STALE=0
if [ -f "$LOG" ]; then
  [ -n "$(find "$LOG" -mmin +${MAX_IDLE_MIN} 2>/dev/null)" ] && STALE=1
else
  STALE=1
fi

if [ -z "$PID" ]; then
  logger -t armadabot-watchdog "бот не запущен — стартую"
  start_bot
  say "⚠️ Бот не работал (процесс отсутствовал) — запустил автоматически."
  exit 0
fi

if [ "$STALE" = "1" ]; then
  logger -t armadabot-watchdog "бот завис (лог старше ${MAX_IDLE_MIN} мин, PID $PID) — перезапускаю"
  kill -9 "$PID" 2>/dev/null
  sleep 3
  start_bot
  say "⚠️ Бот завис и был перезапущен автоматически. Если это повторяется — напишите агенту."
fi
exit 0
