// posts a notification as Dactyl, and is started by macos when one is clicked
//   Dactyl post <key> <title> <body> <app home> <terminal>     0 when macos took it, 3 when the person said no, 1 for anything else
//   Dactyl status                                              the answer the person gave, as a word
// with no arguments it waits for the click that started it
import AppKit
import UserNotifications

let words = Array(CommandLine.arguments.dropFirst())
let center = UNUserNotificationCenter.current()

func note(_ text: String) {
    guard let path = Bundle.main.path(forResource: "log", ofType: "txt"),
          let to = try? String(contentsOfFile: path, encoding: .utf8).trimmingCharacters(in: .whitespacesAndNewlines) else { return }
    let line = "\(getpid()) \(text)\n"
    if let file = FileHandle(forWritingAtPath: to) {
        file.seekToEndOfFile()
        file.write(line.data(using: .utf8)!)
        file.closeFile()
    } else {
        try? line.write(toFile: to, atomically: false, encoding: .utf8)
    }
}

func answer(_ status: UNAuthorizationStatus) -> String {
    switch status {
    case .notDetermined: return "unasked"
    case .denied: return "denied"
    case .authorized: return "allowed"
    case .provisional: return "provisional"
    default: return "other"
    }
}

func end(_ code: Int32) {
    DispatchQueue.main.async { exit(code) }
}

final class Clicks: NSObject, NSApplicationDelegate, UNUserNotificationCenterDelegate {
    func applicationWillFinishLaunching(_ notification: Notification) {
        center.delegate = self
        note("started, arguments \(words)")
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        note("launch keys \((notification.userInfo ?? [:]).map { "\($0.key)=\($0.value)" })")
        DispatchQueue.main.asyncAfter(deadline: .now() + 10) { note("no click came"); exit(0) }
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse,
                                withCompletionHandler done: @escaping () -> Void) {
        note("clicked \(response.actionIdentifier) \(response.notification.request.identifier) \(response.notification.request.content.userInfo)")
        done()
        end(0)
    }

    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler done: @escaping (UNNotificationPresentationOptions) -> Void) {
        done([.banner, .list])
    }
}

func post(_ key: String, _ title: String, _ body: String, _ home: String, _ terminal: String) {
    center.getNotificationSettings { before in
        note("before asking: \(answer(before.authorizationStatus))")
        let options: UNAuthorizationOptions = ProcessInfo.processInfo.environment["PROVISIONAL"] == nil ? [.alert] : [.alert, .provisional]
        center.requestAuthorization(options: options) { granted, problem in
            note("asked: \(granted) \(String(describing: problem))")
            guard granted else { return end(problem == nil ? 3 : 1) }
            let content = UNMutableNotificationContent()
            content.title = title
            content.body = body
            content.userInfo = ["home": home, "terminal": terminal]
            center.add(UNNotificationRequest(identifier: key, content: content, trigger: nil)) { wrong in
                note("posted: \(String(describing: wrong))")
                end(wrong == nil ? 0 : 1)
            }
        }
    }
    DispatchQueue.main.asyncAfter(deadline: .now() + 60) { note("no answer in 60 s"); exit(4) }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let clicks = Clicks()
if words.first == "status" {
    center.getNotificationSettings { s in
        print(answer(s.authorizationStatus), "alerts", s.alertSetting.rawValue, "style", s.alertStyle.rawValue)
        end(0)
    }
} else if words.count == 6, words[0] == "post" {
    post(words[1], words[2], words[3], words[4], words[5])
} else {
    app.delegate = clicks
}
app.run()
