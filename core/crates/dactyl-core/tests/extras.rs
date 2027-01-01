//! What dactyl-core offers beyond herdr-core: `extra` notifications and new methods.
#![cfg(unix)]
mod common;

use common::framed::Viewer;
use common::*;
use dactyl_core::wire;
use serde_json::{Value, json};
use std::io::{Read, Write};
use std::time::Duration;

fn call(conn: &mut Conn, method: &str, params: Value) -> Value {
    let reply = conn.call(9, method, params);
    assert!(reply["error"].is_null(), "{method}: {reply}");
    reply["result"].clone()
}

fn kind_of_error(conn: &mut Conn, method: &str, params: Value) -> String {
    conn.call(9, method, params)["error"]["data"]["kind"].as_str().unwrap_or("none").into()
}

fn started(s: &Session) -> Conn {
    s.json(&["server", "start"]);
    s.connect()
}

const SIGNALS: &str = "w go; printf '\\a\\033]9;build done\\033\\\\\\033]9;4;1;40\\033\\\\\\033]52;c;aGVsbG8=\\033\\\\\\033]7;file://here/tmp\\033\\\\'; \
r state=working; r state=working:id=child; r state=clear:id=child; w end";

#[test]
fn extra_notifications_reach_only_those_who_ask_for_them() {
    let s = Session::new();
    let t = run(&s, &["sh", "-c", &script(&s, SIGNALS)]);
    let mut stock = started(&s);
    call(&mut stock, "events.subscribe", json!({}));
    let mut asking = s.connect();
    let kinds = ["bell", "notification", "progress", "clipboard", "pwd", "status_removed", "client"];
    call(&mut asking, "events.subscribe", json!({"terminal": t, "extras": kinds}));

    let viewer = Viewer::attach(&s, &t, 80, 24, json!({"observe": true}));
    // Status records are read before the other signals of the same output, so take them in any order.
    let mut early: Vec<Value> = Vec::new();
    let mut extra = |kind: &str| {
        let found = early.iter().position(|p| p["type"] == kind).map(|at| early.remove(at));
        let params = found.unwrap_or_else(|| {
            loop {
                let params = next_event(&mut asking, |m| m["method"] == "extra")["params"].clone();
                if params["type"] == kind {
                    break params;
                }
                early.push(params);
            }
        });
        assert_eq!(params["terminal"], t.as_str());
        params["data"].clone()
    };
    let attached = extra("client");
    assert_eq!((attached["change"].as_str(), attached["new"].as_bool()), (Some("attached"), Some(true)));
    touch(&s, "go");
    assert_eq!(extra("bell"), json!({}));
    assert_eq!(extra("notification"), json!({"title": "", "body": "build done"}));
    assert_eq!(extra("progress"), json!({"state": "set", "progress": 40}));
    assert_eq!(extra("clipboard"), json!({"location": "clipboard", "text": "hello", "bytes": 5}));
    assert_eq!(extra("pwd"), json!({"pwd": "file://here/tmp"}));
    assert_eq!(extra("status_removed"), json!({"ids": ["child"], "reason": "clear"}));
    drop(viewer);
    let detached = extra("client");
    assert_eq!((detached["change"].as_str(), detached["gone"].as_bool()), (Some("detached"), Some(true)));

    touch(&s, "end");
    let mut seq = 0;
    next_event(&mut stock, |m| {
        assert!(m["method"] == "event" || m["method"] == "heartbeat", "a stock client got {m}");
        if m["method"] == "event" {
            let next = m["params"]["seq"].as_u64().unwrap();
            assert!(seq == 0 || next == seq + 1, "extras use no sequence numbers: {m}");
            seq = next;
        }
        m["params"]["type"] == "finished"
    });
}

#[test]
fn write_types_exact_text_pastes_and_releases_keys() {
    let s = Session::new();
    // Kitty keyboard with release reports, and bracketed paste.
    let body = format!("printf '\\033[>11u\\033[?2004h'; echo ready; {BYTES}");
    let t = run(&s, &["sh", "-c", &body]);
    wait_until("ready", || text(&s, &t).contains("ready"));
    let mut conn = started(&s);
    let parts = json!([{"text": "~"}, {"key": "a", "action": "release"}, {"paste": "Z"}]);
    call(&mut conn, "terminal.write", json!({"terminal": t, "parts": parts}));
    let typed = || text(&s, &t).split_whitespace().skip(1).collect::<Vec<_>>().join(" ");
    let want = "7e 1b 5b 39 37 3b 31 3a 33 75 1b 5b 32 30 30 7e 5a 1b 5b 32 30 31 7e";
    wait_until("typed", || typed().starts_with(want));
    for bad in [json!([{}]), json!([{"text": "a", "key": "a"}]), json!([{"text": "a", "action": "release"}])] {
        let params = json!({"terminal": t, "parts": bad});
        assert_eq!(kind_of_error(&mut conn, "terminal.write", params), "invalid_params");
    }
}

#[test]
fn write_refuses_text_to_a_blocked_program_but_presses_keys() {
    let s = Session::new();
    let t = run(&s, &["sh", "-c", &script(&s, "r state=blocked; cat")]);
    wait_until("blocked", || get(&s, &t)["status"]["state"] == "blocked");
    let mut conn = started(&s);
    let typing = json!({"terminal": t, "parts": [{"text": "yes"}]});
    assert_eq!(kind_of_error(&mut conn, "terminal.write", typing), "blocked");
    call(&mut conn, "terminal.write", json!({"terminal": t, "parts": [{"key": "enter"}]}));
    assert_eq!(kind_of_error(&mut conn, "terminal.reset", json!({"terminal": t})), "blocked");
    assert_eq!(kind_of_error(&mut conn, "terminal.clear", json!({"terminal": t})), "blocked");
    call(&mut conn, "terminal.write", json!({"terminal": t, "parts": [{"text": "forced"}], "force": true}));
    wait_until("forced", || text(&s, &t).contains("forced"));
}

#[test]
fn read_gives_styled_and_wrapped_rows_without_changing_the_default() {
    let s = Session::new();
    let body = "printf '\\033[31m<script>&\"\\033[0m\\n\\033]8;;javascript:alert(1)\\033\\\\link\\033]8;;\\033\\\\\\n'; \
printf '\\033]8;;https://ok.example/?a=\"><b>\\033\\\\web\\033]8;;\\033\\\\\\n'; printf '%0100d\\n' 7; echo ready; sleep 100";
    let t = run(&s, &["sh", "-c", body]);
    wait_until("ready", || text(&s, &t).contains("ready"));
    let mut conn = started(&s);
    let mut read = |extra: Value| {
        let mut params = json!({"terminal": t});
        params.as_object_mut().unwrap().extend(extra.as_object().unwrap().clone());
        call(&mut conn, "terminal.read", params)
    };
    let default = read(json!({}));
    assert!(default.get("format").is_none(), "{default}");
    let resized = |v: &Value| v["text"].as_str().unwrap().to_string();
    let wrapped = read(json!({"unwrap": false}));
    assert_eq!(wrapped["format"], "text");
    assert!(resized(&default).lines().count() <= resized(&wrapped).lines().count());
    let html = resized(&read(json!({"format": "html"})));
    assert!(html.contains("&lt;script&gt;&amp;"), "{html}");
    assert!(!html.contains("<script") && !html.contains("javascript:") && !html.contains("<b>"), "{html}");
    assert!(html.contains("<a href=\"https://ok.example/"), "{html}");
    let vt = resized(&read(json!({"format": "vt"})));
    assert!(vt.contains("\x1b[") && vt.contains("<script>"), "{vt:?}");
}

/// Asks for a size, and returns once the core has read it.
fn asks(viewer: &mut Viewer, t: &str, cols: u16) {
    let [lo, hi] = cols.to_le_bytes();
    viewer.conn.send(viewer.channel, wire::RESIZE, &[lo, hi, 24, 0]);
    viewer.conn.call("terminal.get", json!({"terminal": t}));
}

#[test]
fn a_held_size_is_not_lost_when_the_core_or_the_leader_goes() {
    let s = Session::new();
    let t = run(&s, &["sh", "-c", "printf ready; sleep 100"]);
    let viewer = |cols, resumed| {
        let mut v = Viewer::attach(&s, &t, cols, 24, json!({"size_control": true, "resumed": resumed}));
        v.shows("ready");
        v
    };
    let (mut window, other) = (viewer(80, false), viewer(60, false));
    asks(&mut window, &t, 80);
    for (cols, how) in [(99, "restart"), (101, "sigterm")] {
        s.json(&["hold-size", "--ms", "1000"]);
        asks(&mut window, &t, cols);
        assert_ne!(get(&s, &t)["cols"], cols);
        if how == "restart" {
            s.json(&["server", "restart"]);
        } else {
            let pid = s.json(&["server", "status"])["pid"].as_i64().unwrap();
            unsafe { libc::kill(pid as i32, libc::SIGTERM) };
            wait_until("the core is gone", || unsafe { libc::kill(pid as i32, 0) } != 0);
        }
        // the grid alone says which of two viewers the next core follows
        assert_eq!(get(&s, &t)["cols"], cols, "{how}");
        window = viewer(cols, true);
        asks(&mut window, &t, cols);
    }
    drop(other);
    s.json(&["hold-size", "--ms", "1000"]);
    asks(&mut window, &t, 95);
    drop(window);
    std::thread::sleep(Duration::from_millis(200));
    assert_eq!(get(&s, &t)["cols"], 95, "the leader left");
}

#[test]
fn a_hold_reports_no_cell_size_early_and_starts_no_core() {
    let s = Session::new();
    assert!(!s.hc(&["hold-size", "--ms", "100"]).status.success());
    assert!(!s.socket().exists(), "a hold started a core");

    let log = s.root.join("input");
    let t =
        run(&s, &["sh", "-c", &format!("stty raw -echo; printf '\\033[?2048h'; printf ready; cat >{}", log.display())]);
    let mut viewer = Viewer::attach(&s, &t, 80, 24, json!({"size_control": true, "cell": [10, 20]}));
    viewer.shows("ready");
    std::thread::sleep(Duration::from_millis(200));
    let reports = || std::fs::read_to_string(&log).unwrap_or_default();
    let before = reports();
    s.json(&["hold-size", "--ms", "300"]);
    let facts = json!({"cell": [5, 10], "size": {"cols": 160, "rows": 48}}).to_string();
    viewer.conn.send(viewer.channel, wire::FACTS, facts.as_bytes());
    wait_until("the last size", || get(&s, &t)["cols"] == 160);
    std::thread::sleep(Duration::from_millis(200));
    assert_eq!(reports().strip_prefix(&before), Some("\x1b[48;48;160;480;800t"));
}

#[test]
fn held_sizes_reach_the_program_once_as_the_last_one() {
    let s = Session::new();
    let sizes = s.root.join("sizes");
    let body = format!("trap 'stty size >>{}' WINCH; printf ready; while :; do sleep 0.01; done", sizes.display());
    let t = run(&s, &["sh", "-c", &body]);
    let mut viewer = Viewer::attach(&s, &t, 80, 24, json!({"size_control": true}));
    viewer.shows("ready");
    wait_until("the viewer's size", || get(&s, &t)["cols"] == 80);
    std::thread::sleep(Duration::from_millis(100));
    let _ = std::fs::remove_file(&sizes);
    let mut conn = started(&s);
    assert_eq!(call(&mut conn, "viewer.hold_size", json!({"ms": 1000})), json!({"held": 1}));
    assert_eq!(s.json(&["hold-size", "--ms", "400"])["held"], 1);
    for cols in [90u16, 100] {
        let [lo, hi] = cols.to_le_bytes();
        viewer.conn.send(viewer.channel, wire::RESIZE, &[lo, hi, 24, 0]);
        viewer.conn.send(
            viewer.channel,
            wire::FACTS,
            json!({"size": {"cols": cols + 5, "rows": 24}}).to_string().as_bytes(),
        );
        viewer.typed(b"x");
        viewer.conn.call("terminal.get", json!({"terminal": t}));
        assert_eq!(get(&s, &t)["cols"], 80);
    }
    viewer.until("the last size", |v| v.screen.size() == (105, 24));
    wait_until("the program", || sizes.exists());
    std::thread::sleep(Duration::from_millis(800));
    assert_eq!(std::fs::read_to_string(&sizes).unwrap(), "24 105\n");
    viewer.conn.send(viewer.channel, wire::RESIZE, &[70, 0, 24, 0]);
    wait_until("no hold is left", || get(&s, &t)["cols"] == 70);
    assert_eq!(kind_of_error(&mut conn, "viewer.hold_size", json!({"ms": 1001})), "invalid_params");
}

#[test]
fn the_screen_can_be_cleared_reset_recolored_and_resized() {
    let s = Session::new();
    let body = "i=0; while [ $i -lt 200 ]; do echo old$i; i=$((i+1)); done; printf 'prompt> '; sleep 100";
    let t = run(&s, &["sh", "-c", body]);
    wait_until("prompt", || text(&s, &t).contains("prompt>"));
    let mut conn = started(&s);
    let mut viewer = Viewer::attach(&s, &t, 80, 24, json!({"observe": true, "size_control": true}));
    viewer.shows("prompt>");

    call(&mut conn, "terminal.clear", json!({"terminal": t}));
    assert_eq!(s.json(&["read", &t, "--lines", "500"])["text"].as_str().unwrap().trim_end(), "prompt>");
    viewer.until("cleared", |v| !v.text().contains("old") && v.text().contains("prompt>"));

    let theme = json!({"terminal": t, "foreground": "#112233"});
    call(&mut conn, "terminal.set_theme", theme);
    viewer.until("colors", |v| String::from_utf8_lossy(&v.raw).contains("\x1b]10;#112233"));
    let hostile = json!({"terminal": t, "foreground": "#000000\x1b]52;c;eA==\x07"});
    assert_eq!(kind_of_error(&mut conn, "terminal.set_theme", hostile), "invalid_params");

    let size = call(&mut conn, "terminal.resize", json!({"terminal": t, "cols": 90, "rows": 30}));
    assert_eq!(size, json!({"cols": 90, "rows": 30}));
    assert_eq!(call(&mut conn, "terminal.modes", json!({"terminal": t}))["cols"], 90);
    let huge = json!({"terminal": t, "cols": 5000, "rows": 30});
    assert_eq!(kind_of_error(&mut conn, "terminal.resize", huge), "invalid_params");

    let leader = Viewer::attach(&s, &t, 70, 20, json!({}));
    let taken = json!({"terminal": t, "cols": 90, "rows": 30});
    assert_eq!(kind_of_error(&mut conn, "terminal.resize", taken), "conflict");

    let clients = call(&mut conn, "viewer.list", json!({}))["clients"].clone();
    let attached: Vec<(bool, bool)> = clients
        .as_array()
        .unwrap()
        .iter()
        .map(|c| (c["terminals"][0]["observe"].as_bool().unwrap(), c["terminals"][0]["leads"].as_bool().unwrap()))
        .collect();
    assert_eq!(attached, [(true, false), (false, true)]);
    drop(leader);

    call(&mut conn, "terminal.reset", json!({"terminal": t}));
    viewer.drain(Duration::from_millis(200));
    assert!(!text(&s, &t).contains("prompt>"));
}

#[test]
fn a_core_that_dialed_in_gets_no_extras_and_no_local_only_answers() {
    let s = Session::new();
    let t = run(&s, &["sh", "-c", &script(&s, "w go; printf '\\a'; sleep 100")]);
    let mut afar = started(&s);
    let hello = json!({"framed": true, "core": {"id": "other-core", "name": "other"}});
    call(&mut afar, "hello", hello);
    afar.reader.get_ref().set_read_timeout(Some(Duration::from_millis(100))).unwrap();
    let mut ask = |id: u64, method: &str, params: Value| {
        let request = json!({"jsonrpc": "2.0", "id": id, "method": method, "params": params});
        afar.writer.write_all(&wire::encode(0, wire::DATA, request.to_string().as_bytes())).unwrap();
    };
    ask(1, "viewer.list", json!({}));
    ask(2, "terminal.resume_records", json!({"terminal": t}));
    ask(3, "events.subscribe", json!({"extras": ["bell"]}));
    std::thread::sleep(Duration::from_millis(300));
    touch(&s, "go");
    let mut seen = Vec::new();
    let mut piece = [0u8; 4096];
    let start = std::time::Instant::now();
    while start.elapsed() < Duration::from_secs(1) {
        if let Ok(n) = afar.reader.read(&mut piece) {
            seen.extend_from_slice(&piece[..n]);
        }
    }
    let seen = String::from_utf8_lossy(&seen);
    assert_eq!(seen.matches("\"denied\"").count(), 2, "{seen}");
    assert!(seen.contains("\"channel\"") && !seen.contains("\"extra\""), "{seen}");
}
