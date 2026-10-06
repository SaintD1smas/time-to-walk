// «Час пройтись»: одно приложение, несколько режимов.
//   (без параметров)  значок в строке меню: запускает движок проекта, показывает его состояние, см. Host.swift
//   --card            карточка поверх окон без кнопки закрытия, см. Card.swift
//   --result/--title/--status/--prompt  одно уведомление macOS, см. Notify.swift
//   --make-icon DIR   нарисовать иконку приложения (для ./notifier/build.sh)
import AppKit

if let directory = argument("--make-icon") {
    renderAppIcon(into: directory)
    exit(0)
} else if let file = argument("--snapshot-settings") {
    snapshotSettings(to: file)
} else if has("--print-summary") {
    printSummary()
} else if has("--selftest-insights") {
    selftestInsights()
} else if let file = argument("--snapshot-camera") {
    snapshotCamera(to: file)
} else if let file = argument("--snapshot-stats") {
    snapshotStats(to: file)
} else if let base = argument("--snapshot-popover") {
    snapshotPopover(to: base)
} else if let file = argument("--snapshot-icon") {
    snapshotIcons(to: file)
} else if has("--card") {
    runCard()
} else if has("--result") || has("--title") || has("--body") || has("--status") || has("--prompt") {
    runNotify()
} else {
    runHost()
}
