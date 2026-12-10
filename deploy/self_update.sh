#!/bin/bash
# Свой выкладчик (Евгений 25.11: «сделать свой выкладчик, чтобы не зависел от GitHub»; минуты Actions кончились).
# Запускает бот по кнопке «🔄 Обновить бота» (её нажимает Евгений — это и есть «ок»).
# Код берётся с GitHub по ключу ТОЛЬКО ДЛЯ ЧТЕНИЯ (/root/.ssh/armada_deploy). Трогаем только /root/armada-bot и
# /root/armada-bot-src. САЙТ и VPN не трогать. Шаги — как в .github/workflows/deploy.yml: проверка → копия →
# предупредить водителей → перезапуск → не поднялся — откат. Итог — админам в Telegram.
set -uo pipefail
B=/root/armada-bot; S=/root/armada-bot-src
export GIT_SSH_COMMAND="ssh -i /root/.ssh/armada_deploy -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new"
exec >>"$B/update.log" 2>&1
echo "==== $(TZ=Europe/Moscow date '+%d.%m.%Y %H:%M') обновление"
say() { ( cd $B && timeout 60 venv/bin/python deploy/say.py "$1" ); echo "$1"; }  # 2.12: в MAX или Telegram — где админ сейчас
# 1.12: кнопку нажали дважды → два обновления разом, второе стёрло папку первого («ошибка в новом коде»). Одно за раз.
exec 9>/tmp/armada-bot-update.lock
flock -n 9 || { echo "уже идёт обновление — второе не запускаю"; exit 0; }
OLD=$(git -C $S rev-parse HEAD 2>/dev/null)  # 2.12: что было до обновления — для списка «что нового»
cd $S && git fetch -q origin main && git reset -q --hard origin/main || { say "❌ Обновление: не скачал код с GitHub — бот работает по-старому."; exit 1; }
REV=$(git log -1 --format='%h %s')
rm -rf /tmp/abn && mkdir -p /tmp/abn  # под замком — второй запуск сюда не дойдёт
git ls-files '*.py' 'photo/*' 'deploy/*.sh' 'deploy/ca/*' | grep -v '^config.example.py$' | tar -cf - -T - | tar -xf - -C /tmp/abn
( cd /tmp/abn && for f in $(find . -name "*.py"); do $B/venv/bin/python -m py_compile "$f" || exit 1; done ) \
  || { say "❌ Обновление: ошибка в новом коде — ничего не менял, бот работает по-старому."; exit 1; }
cd $B || exit 1
BK=/root/armada-bot-deploy-backup-$(TZ=Europe/Moscow date +%Y%m%d-%H%M).tgz
tar -czf $BK --exclude=./venv --exclude=./files --exclude=__pycache__ --exclude=./bot.log --exclude=./update.log . && echo "копия: $BK"
cp -r /tmp/abn/. $B/
start_bot() { setsid -f bash -c "cd $B && exec env PYTHONUNBUFFERED=1 venv/bin/python -u bot.py >> bot.log 2>&1 < /dev/null" < /dev/null > /dev/null 2>&1 9>&-; }  # 9>&- — замок обновления боту не передаём
stop_bot() { for p in $(pgrep -f "venv/bin/python -u bot.py"); do [ "$(readlink /proc/$p/cwd)" = "$B" ] && kill $p && echo "остановлен $p"; done; sleep 3; }
alive() { for p in $(pgrep -f "venv/bin/python -u bot.py"); do [ "$(readlink /proc/$p/cwd)" = "$B" ] && return 0; done; return 1; }
L0=$(wc -l < bot.log)
( timeout 60 venv/bin/python -m utils.broadcast before ) || true; sleep 5
stop_bot; start_bot; sleep 15
if alive && ! tail -n +$L0 bot.log | grep -aq "Traceback"; then
  for f in deploy/once_*.py; do  # разовые правки данных — один раз
    [ -f "$f" ] && [ ! -f "$f.done" ] && venv/bin/python "$f" && touch "$f.done"
  done
  ( timeout 60 venv/bin/python -m utils.broadcast after ) || true
  # 2.12 (Евгений: «достаточно просто „бот обновлён“ и что доступно стало»): строки из deploy/ЗАПУСК.md с прошлого раза
  NEWS=$(git -C $S diff "$OLD" HEAD -- deploy/ЗАПУСК.md 2>/dev/null | grep '^+|' | awk -F'|' '{gsub(/^ +| +$/, "", $3); if ($3 != "") print "• " $3}' | tail -n 8)
  echo "ревизия: $REV"
  if [ -n "$NEWS" ]; then say "✅ Бот обновлён. Что нового:
$NEWS"; else say "✅ Бот обновлён."; fi
else
  tail -n +$L0 bot.log | tail -30
  stop_bot; tar -xzf $BK -C $B; start_bot; sleep 10
  ( timeout 60 venv/bin/python -m utils.broadcast after ) || true
  if alive; then say "❌ Новая версия не запустилась — вернул старую, бот работает. Сообщите Claude."
  else say "❌ Бот не запустился даже после отката — нужен человек."; fi
  exit 1
fi
