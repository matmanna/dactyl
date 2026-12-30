// shows notifications as Dactyl. macos starts it again, with no arguments, when one is clicked
//   Dactyl post <key> <title> <body> <app home> <terminal>   0 when macos took it, 3 when the person said no, 1 otherwise
//   Dactyl focus <app home> <terminal>                       what a click does: the window comes forward, on that terminal
//   Dactyl status                                            the person's answer: unasked, denied, allowed or quiet
// DACTYL_NOTIFY_QUIET=1 posts to the notification center only, which asks the person nothing
import AppKit
import UserNotifications

let words = Array(CommandLine.arguments.dropFirst())
// how long a notification waits for the person's first answer
let patience = 30.0

func answer(_ status: UNAuthorizationStatus) -> String {
    switch status {
    case .notDetermined: return "unasked"
    case .denied: return "denied"
    case .provisional: return "quiet"
    default: return "allowed"
    }
}

func finish(_ code: Int32, _ why: String = "") {
    if !why.isEmpty { FileHandle.standardError.write((why + "\n").data(using: .utf8)!) }
    exit(code)
}

func post(_ center: UNUserNotificationCenter, _ key: String, _ title: String, _ body: String, _ home: String, _ terminal: String) {
    let quiet = ProcessInfo.processInfo.environment["DACTYL_NOTIFY_QUIET"] == "1"
    center.requestAuthorization(options: quiet ? [.alert, .provisional] : [.alert]) { granted, problem in
        guard granted else {
            center.getNotificationSettings { now in
                finish(now.authorizationStatus == .denied ? 3 : 1, problem.map { "\($0)" } ?? "not allowed")
            }
            return
        }
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        content.userInfo = ["home": home, "terminal": terminal]
        // a newer one with the same key takes the older one's place
        center.add(UNNotificationRequest(identifier: key.isEmpty ? UUID().uuidString : key, content: content, trigger: nil)) { wrong in
            finish(wrong == nil ? 0 : 1, wrong.map { "\($0)" } ?? "")
        }
    }
    DispatchQueue.main.asyncAfter(deadline: .now() + patience) { finish(1, "no answer yet") }
}

func focus(_ home: String, _ terminal: String) -> Int32 {
    let found = NSRunningApplication.runningApplications(withBundleIdentifier: "dev.dactyl.app")
    found.first?.activate(options: [.activateAllWindows])
    guard !terminal.isEmpty else { return found.isEmpty ? 1 : 0 }
    guard let which = try? JSONSerialization.data(withJSONObject: ["terminal": terminal]) else { return 1 }
    let window = Process()
    window.executableURL = Bundle.main.bundleURL.deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("app/herdr-app")
    window.arguments = ["do", "agent.focus", String(decoding: which, as: UTF8.self)]
    window.environment = ProcessInfo.processInfo.environment.merging(["HERDR_APP_HOME": home]) { $1 }
    do { try window.run() } catch { return 1 }
    window.waitUntilExit()
    return window.terminationStatus
}

final class Clicks: NSObject, UNUserNotificationCenterDelegate {
    func userNotificationCenter(_ center: UNUserNotificationCenter, didReceive response: UNNotificationResponse,
                                withCompletionHandler done: @escaping () -> Void) {
        let about = response.notification.request.content.userInfo
        let opened = response.actionIdentifier == UNNotificationDefaultActionIdentifier
        let code = opened ? focus(about["home"] as? String ?? "", about["terminal"] as? String ?? "") : 0
        done()
        finish(code)
    }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
if words.count == 3, words[0] == "focus" { exit(focus(words[1], words[2])) }

// macos only lets an app notify that launch services knows
let ours = Bundle.main.bundleURL.resolvingSymlinksInPath()
if NSWorkspace.shared.urlForApplication(withBundleIdentifier: Bundle.main.bundleIdentifier ?? "")?.resolvingSymlinksInPath() != ours {
    LSRegisterURL(ours as CFURL, true)
}
let center = UNUserNotificationCenter.current()
let clicks = Clicks()
if words.count == 6, words[0] == "post" {
    post(center, words[1], words[2], words[3], words[4], words[5])
} else if words == ["status"] {
    center.getNotificationSettings { now in
        print(answer(now.authorizationStatus))
        exit(0)
    }
} else if words.isEmpty || words[0].hasPrefix("-") {
    center.delegate = clicks
    DispatchQueue.main.asyncAfter(deadline: .now() + 10) { exit(0) }
} else {
    finish(2, "Dactyl post | focus | status")
}
app.run()
