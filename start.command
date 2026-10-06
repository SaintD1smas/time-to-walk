#!/bin/zsh
# Двойной клик запускает «Час пройтись» в Terminal (камера разрешена Terminal). Ctrl+C: выход.
# Параметры работают как у sit_reminder.py: ./start.command --limit 30 --doctor
cd "$(dirname "$0")" || exit 1
exec .venv/bin/python sit_reminder.py "$@"
