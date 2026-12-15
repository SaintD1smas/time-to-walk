// Режим уведомления: показывает одно уведомление от имени приложения «Час пройтись».
//
// Запускать через LaunchServices (так у процесса есть пакет, а macOS может спросить разрешение):
//   open -W -g -j -n "Час пройтись.app" --args --result FILE --title T --body B [--prompt] [--status]
// Результат записывается в FILE одной строкой:
//   delivered | authorized | not-determined | denied | no-banner | timeout | error: <текст>
//   --status   только узнать, разрешены ли уведомления (ничего не показывать)
//   --prompt   если разрешение ещё не спрашивали, спросить сейчас (иначе вернуть not-determined)

import AppKit
import UserNotifications

// Ответ пишется ровно один раз: кто первый, тот и итог (иначе сторож мог бы затереть успешную доставку).
private let gate = DispatchQueue(label: "pora.notifier.gate")
private var settled = false
private var delivering = false
private var resultPath: String?

private func finish(_ text: String) -> Never {
    gate.sync {
        if !settled {
            settled = true
            if let path = resultPath {
                try? text.write(toFile: path, atomically: true, encoding: .utf8)
            }
        }
    }
    exit(0)
}

private final class Delegate: NSObject, UNUserNotificationCenterDelegate {
    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void) {
        completionHandler([.banner, .list, .sound])
    }
}

private let delegate = Delegate()

func runNotify() -> Never {
    resultPath = argument("--result")
    let title = argument("--title") ?? tr("Час пройтись")
    let body = argument("--body") ?? ""
    let subtitle = argument("--subtitle") ?? ""
    let mayPrompt = has("--prompt")
    let statusOnly = has("--status")

    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)  // без значка в Dock
    let center = UNUserNotificationCenter.current()
    center.delegate = delegate

    func post() {
        gate.sync { delivering = true }  // разрешение уже есть: сторожу вмешиваться поздно
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        if !subtitle.isEmpty { content.subtitle = subtitle }
        content.sound = UNNotificationSound(named: UNNotificationSoundName("Glass.aiff"))
        let request = UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: nil)
        center.add(request) { error in
            if let error = error { finish("error: \(error.localizedDescription)") }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { finish("delivered") }  // дать системе забрать уведомление
        }
    }

    // Если запрос разрешения висит без ответа (человека нет за компьютером), не ждать вечно.
    DispatchQueue.main.asyncAfter(deadline: .now() + (mayPrompt ? 120 : 15)) {
        if !gate.sync(execute: { delivering }) { finish("timeout") }
    }

    center.getNotificationSettings { settings in
        switch settings.authorizationStatus {
        case .authorized, .provisional, .ephemeral:
            if settings.alertSetting == .disabled { finish("no-banner") }  // выбран стиль «Нет»: баннера не будет
            if statusOnly { finish("authorized") }
            post()
        case .denied:
            finish("denied")
        case .notDetermined:
            if statusOnly || !mayPrompt { finish("not-determined") }
            center.requestAuthorization(options: [.alert, .sound]) { granted, error in
                if granted {
                    post()
                } else if let error = error {
                    finish("error: \(error.localizedDescription)")
                } else {
                    finish("denied")
                }
            }
        @unknown default:
            finish("error: unknown authorization status")
        }
    }

    app.run()
    exit(0)
}
