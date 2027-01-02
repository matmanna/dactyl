// shows notifications as Dactyl. macos starts it again, with no arguments, when one is clicked
//   Dactyl post <key> <title> <body> <app home> <terminal>   0 when macos took it, 3 when the person said no, 1 otherwise
//   Dactyl focus <app home> <terminal>                       what a click does: the window comes forward, on that terminal
//   Dactyl remove <key> <before>                             takes back the notice of a key, unless it was posted after that time (seconds)
//   Dactyl ask                                               asks the person and stays until there is an answer: 0 yes, 3 no
//   Dactyl status                                            the person's answer: unasked, denied, allowed or quiet
// DACTYL_NOTIFY_QUIET=1 posts to the notification center only, which asks the person nothing
import AppKit
import UserNotifications

let words = Array(CommandLine.arguments.dropFirst())
// how long the first notification waits for the person's first answer
let patience = 30.0
// kept once the person has answered
let answered = "answered"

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

// macos does not always answer, for example when its notification service starts again
func within(_ seconds: Double) {
    DispatchQueue.global().asyncAfter(deadline: .now() + seconds) { finish(1, "no answer from macos") }
}

// when a key was last taken back, for a post that still waits to be sent
func takenBack(_ key: String) -> String { "taken back " + key }

func posted(_ content: UNNotificationContent) -> Double { content.userInfo["posted"] as? Double ?? 0 }

func send(_ center: UNUserNotificationCenter, _ key: String, _ content: UNNotificationContent) {
    UserDefaults.standard.synchronize()
    if !key.isEmpty && UserDefaults.standard.double(forKey: takenBack(key)) >= posted(content) { finish(0) }
    // a newer one with the same key takes the older one's place
    center.add(UNNotificationRequest(identifier: key.isEmpty ? UUID().uuidString : key, content: content, trigger: nil)) { wrong in
        finish(wrong == nil ? 0 : 1, wrong.map { "\($0)" } ?? "")
    }
}

func post(_ center: UNUserNotificationCenter, _ key: String, _ title: String, _ body: String, _ home: String, _ terminal: String) {
    let content = UNMutableNotificationContent()
    content.title = title
    content.body = body
    content.userInfo = ["home": home, "terminal": terminal, "posted": Date().timeIntervalSince1970]
    if ProcessInfo.processInfo.environment["DACTYL_NOTIFY_QUIET"] == "1" {
        center.requestAuthorization(options: [.alert, .provisional]) { granted, problem in
            if granted { send(center, key, content) } else { finish(1, problem.map { "\($0)" } ?? "not allowed") }
        }
        return
    }
    let end = Date(timeIntervalSinceNow: patience)
    var asking: Process?
    func look() {
        center.getNotificationSettings { now in
            DispatchQueue.main.async {
                switch now.authorizationStatus {
                case .denied where asking == nil && UserDefaults.standard.bool(forKey: answered): finish(3, "not allowed")
                // macos says denied too while its question is open
                case .notDetermined, .denied:
                    if let other = asking {
                        if !other.isRunning && other.terminationStatus != 0 { finish(other.terminationStatus == 3 ? 3 : 1, "not allowed, or not asked") }
                    } else {
                        let other = Process()
                        other.executableURL = Bundle.main.executableURL
                        other.arguments = ["ask"]
                        other.standardInput = FileHandle.nullDevice
                        other.standardOutput = FileHandle.nullDevice
                        other.standardError = FileHandle.nullDevice
                        do { try other.run() } catch { finish(1, "\(error)") }
                        asking = other
                    }
                    if Date() > end { finish(1, "no answer yet") }
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { look() }
                default: send(center, key, content)
                }
            }
        }
    }
    look()
}

func remove(_ center: UNUserNotificationCenter, _ key: String, _ before: Double) {
    UserDefaults.standard.set(before, forKey: takenBack(key))
    UserDefaults.standard.synchronize()
    center.getPendingNotificationRequests { waiting in
        if waiting.contains(where: { $0.identifier == key && posted($0.content) <= before }) {
            center.removePendingNotificationRequests(withIdentifiers: [key])
        }
        center.getDeliveredNotifications { shown in
            if shown.contains(where: { $0.request.identifier == key && posted($0.request.content) <= before }) {
                center.removeDeliveredNotifications(withIdentifiers: [key])
            }
            // macos removes after the call returns: a second question gets it there before this process ends
            center.getDeliveredNotifications { _ in exit(0) }
        }
    }
}

func keep(_ said: Bool) {
    UserDefaults.standard.set(said, forKey: answered)
    UserDefaults.standard.synchronize()
}

// its own process, one at a time: the question goes away with the process that asked it
func ask(_ center: UNUserNotificationCenter) {
    let file = open(Bundle.main.executablePath ?? "", O_RDONLY)
    guard file >= 0, flock(file, LOCK_EX | LOCK_NB) == 0 else { finish(5); return }
    center.getNotificationSettings { before in
        let fresh = before.authorizationStatus == .notDetermined
        // macos can forget an answer, for example when the signature changed
        if fresh { keep(false) }
        let start = Date()
        center.requestAuthorization(options: [.alert]) { granted, problem in
            center.getNotificationSettings { now in
                let error = problem.map { "\($0)" } ?? "no error"
                let told = "\(answer(before.authorizationStatus)), then \(answer(now.authorizationStatus)): \(error)"
                if granted { keep(true); finish(0, told); return }
                // the error does not tell a person's no from macos's own. an unasked state means a question, else only the time tells
                let refused = problem == nil || (problem as? UNError)?.code == .notificationsNotAllowed
                let asked = fresh ? now.authorizationStatus == .denied : Date().timeIntervalSince(start) > 1
                guard refused && asked else { finish(1, told); return }
                keep(true)
                finish(3, told)
            }
        }
    }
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
    DispatchQueue.global().asyncAfter(deadline: .now() + 20) { if window.isRunning { window.terminate() } }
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

    func userNotificationCenter(_ center: UNUserNotificationCenter, willPresent notification: UNNotification,
                                withCompletionHandler show: @escaping (UNNotificationPresentationOptions) -> Void) {
        show([.banner, .list])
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
// a click goes to any copy that is running
center.delegate = clicks
if words.count == 6, words[0] == "post" {
    within(patience + 10)
    post(center, words[1], words[2], words[3], words[4], words[5])
} else if words.count == 3, words[0] == "remove", let before = Double(words[2]) {
    within(10)
    remove(center, words[1], before)
} else if words == ["ask"] {
    ask(center)
} else if words == ["status"] {
    within(10)
    center.getNotificationSettings { now in
        print(answer(now.authorizationStatus))
        exit(0)
    }
} else if words.isEmpty || words[0].hasPrefix("-") {
    DispatchQueue.main.asyncAfter(deadline: .now() + 10) { exit(0) }
} else {
    finish(2, "Dactyl post | focus | remove | ask | status")
}
app.run()
