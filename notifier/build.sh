#!/bin/zsh
# Збирає «Час пройтись.app»: приложение со значком в строке меню, карточкой и уведомлениями.
#   ./notifier/build.sh            собрать в notifier/.build/ (достаточно, чтобы работали карточка и уведомления из Terminal)
#   ./notifier/build.sh --release  universal build for the GitHub release (see tools/make-release.sh)
#   ./notifier/build.sh --install  собрать, положить в /Applications (или ~/Applications) и запустить
#
# Зачем отдельное приложение, а не osascript: на macOS 15 уведомления osascript идут от имени Script Editor, а систему
# нельзя спросить у него разрешение, поэтому они молча не показываются. Собственному приложению macOS показывает
# обычный запрос «Дозволити», и оно появляется в Системных настройках → Сповіщення. Камеру тоже просит само приложение.
#
# Движок (sit_reminder.py и .venv) остаётся в папке проекта: её путь записывается в приложение при сборке.
# Если папку проекта перенесли, запустите ./notifier/build.sh --install из новой.
#
# Нужен Swift (Xcode или Command Line Tools: xcode-select --install).
set -e
cd "$(dirname "$0")"
PROJECT="$(cd .. && pwd)"
NAME="Час пройтись.app"
APP=".build/$NAME"
rm -rf "$APP" ".build/Пора пройтись.app" ".build/AppIcon.iconset"  # второе: прежнее имя; два пакета с одним id путают систему
mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
SOURCES=(main.swift Args.swift L10n.swift L10nEnglish.swift Notify.swift Card.swift Paths.swift Settings.swift Engine.swift Icon.swift Popover.swift StatsDay.swift Insights.swift CameraView.swift Host.swift)
if [ "$1" = "--release" ]; then
  # A build for people who download it: runs on Apple Silicon and Intel, does not remember this project folder
  # (the engine is then looked up in ~/Library/Application Support/Час пройтись/engine, which Install.command fills).
  swiftc -O -target arm64-apple-macos13.0 "${SOURCES[@]}" -o ".build/pora-arm64"
  swiftc -O -target x86_64-apple-macos13.0 "${SOURCES[@]}" -o ".build/pora-x86_64"
  lipo -create ".build/pora-arm64" ".build/pora-x86_64" -output "$APP/Contents/MacOS/pora-notifier"
  rm -f ".build/pora-arm64" ".build/pora-x86_64"
else
  swiftc -O "${SOURCES[@]}" -o "$APP/Contents/MacOS/pora-notifier"
fi
cp Info.plist "$APP/Contents/Info.plist"
cp -R Resources/*.lproj "$APP/Contents/Resources/"  # the app name and the camera prompt in English and Ukrainian
[ "$1" = "--release" ] || /usr/libexec/PlistBuddy -c "Add :PoraProjectDir string $PROJECT" "$APP/Contents/Info.plist"
cp /System/Library/Sounds/Glass.aiff "$APP/Contents/Resources/Glass.aiff"  # свой же системный звук: файл в репозиторий не кладём
"$APP/Contents/MacOS/pora-notifier" --make-icon .build/AppIcon.iconset
iconutil -c icns .build/AppIcon.iconset -o "$APP/Contents/Resources/AppIcon.icns"
# Подпись «ad-hoc», но с постоянным требованием по идентификатору: иначе идентичностью приложения для macOS служит хэш
# конкретной сборки, и после каждой пересборки разрешение на камеру пропадает и просится заново.
codesign --force --sign - --requirements '=designated => identifier "ru.saintd1smas.pora-proyti.notifier"' "$APP"
echo "Готово: $PWD/$APP"

if [ "$1" = "--install" ]; then
  DEST="/Applications"
  [ -w "$DEST" ] || { DEST="$HOME/Applications"; mkdir -p "$DEST"; }
  LSREGISTER=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister
  pkill -f "MacOS/pora-notifier" 2>/dev/null || true  # остановить запущенное (значок в меню, карточку): шаблон только ASCII, кириллица в pkill не срабатывает
  sleep 1
  rm -rf "$DEST/$NAME"
  cp -R "$APP" "$DEST/"
  "$LSREGISTER" -u "$PWD/$APP" >/dev/null 2>&1 || true
  rm -rf "$APP"                                                       # одна копия: две с одним id путают систему
  "$LSREGISTER" -f "$DEST/$NAME" >/dev/null 2>&1 || true
  echo "Установлено: $DEST/$NAME"
  open "$DEST/$NAME"
fi
