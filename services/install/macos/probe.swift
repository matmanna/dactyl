// eyes and hands of probe.py: windows on the screen, running apps, the pointer
import AppKit

let words = Array(CommandLine.arguments.dropFirst())
switch words.first ?? "" {
case "windows":
    let all = CGWindowListCopyWindowInfo([.optionOnScreenOnly], kCGNullWindowID) as? [[String: Any]] ?? []
    for w in all {
        let b = w[kCGWindowBounds as String] as? [String: Any] ?? [:]
        print(w[kCGWindowOwnerName as String] ?? "?", "pid", w[kCGWindowOwnerPID as String] ?? 0, "layer", w[kCGWindowLayer as String] ?? 0,
              "at", b["X"] ?? 0, b["Y"] ?? 0, b["Width"] ?? 0, b["Height"] ?? 0, "title", w[kCGWindowName as String] ?? "", separator: " ")
    }
case "apps":
    for a in NSWorkspace.shared.runningApplications where a.activationPolicy == .regular || (a.bundleIdentifier ?? "").contains("dactyl") {
        print("pid", a.processIdentifier, "name", a.localizedName ?? "", "id", a.bundleIdentifier ?? "", "bundle", a.bundleURL?.path ?? "",
              "exe", a.executableURL?.path ?? "", "policy", a.activationPolicy.rawValue, a.isActive ? "FRONT" : "", separator: " ")
    }
case "front":
    print(NSWorkspace.shared.frontmostApplication?.processIdentifier ?? 0)
case "icon":
    // the icon macos has for a running app, as the dock gets it
    if let pid = Int32(words[1]), let image = NSRunningApplication(processIdentifier: pid)?.icon, let data = image.tiffRepresentation,
       let png = NSBitmapImageRep(data: data)?.representation(using: .png, properties: [:]) {
        try? png.write(to: URL(fileURLWithPath: words[2]))
    }
case "activate":
    if let pid = Int32(words[1]), let a = NSRunningApplication(processIdentifier: pid) { print(a.activate(options: [.activateAllWindows])) }
case "move", "click":
    let p = CGPoint(x: Double(words[1])!, y: Double(words[2])!)
    let send = { (t: CGEventType) in CGEvent(mouseEventSource: nil, mouseType: t, mouseCursorPosition: p, mouseButton: .left)?.post(tap: .cghidEventTap) }
    send(.mouseMoved)
    usleep(700_000)
    if words[0] == "click" {
        send(.leftMouseDown)
        usleep(60_000)
        send(.leftMouseUp)
    }
    usleep(200_000)
default:
    exit(2)
}
