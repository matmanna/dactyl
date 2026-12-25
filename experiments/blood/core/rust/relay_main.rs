#![allow(dead_code)]
mod input {
    pub fn env_ms(_: &str, default: u64) -> std::time::Duration {
        std::time::Duration::from_millis(default)
    }
}
mod platform {
    pub const CONPTY: bool = false;
}
mod viewers {
    pub type RecoveryPaints = [Option<Vec<u8>>; 2];
}
mod relay;

use ghostty_vt::Terminal as Screen;
use relay::{Answers, Relay};
use std::io::Write;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let raw = std::fs::read(&args[1]).unwrap();
    let mut out = Vec::new();
    if args[2] == "check" {
        check(&raw, &mut out);
    } else {
        let repeats: usize = args[2].parse().unwrap();
        let total: usize = (0..repeats).map(|_| feed_all(&raw)).sum();
        out.extend_from_slice(format!("{total}\n").as_bytes());
    }
    let _ = std::io::stdout().write_all(&out);
}

fn feed_all(data: &[u8]) -> usize {
    let mut screen = Screen::stub(false);
    let mut relay = Relay::default();
    let mut total = 0;
    for read in data.chunks(8192) {
        total += relay.feed(&mut screen, read).len();
        total += relay.take_replies(&mut screen, false, false).0.len();
    }
    total + screen.n
}

fn show(out: &mut Vec<u8>, name: &str, data: &[u8]) {
    out.extend_from_slice(format!("{name} {} ", data.len()).as_bytes());
    out.extend_from_slice(data);
    out.push(b'\n');
}

fn check(data: &[u8], out: &mut Vec<u8>) {
    let mut screen = Screen::stub(true);
    let mut relay = Relay::default();
    let mut viewers = [Answers::default(), Answers::default()];
    let (mut answering, mut geometry, mut wait) = (true, false, 0);
    let mut at = 0;
    while at < data.len() {
        let (op, arg) = (data[at], data[at + 1] - 48);
        let n = u16::from_le_bytes([data[at + 2], data[at + 3]]) as usize;
        let body = &data[at + 4..at + 4 + n];
        at += 4 + n;
        match op {
            b'F' => {
                let got = relay.feed(&mut screen, body);
                show(out, "out", &got);
            }
            b'R' => {
                let (got, ground) = relay.feed_to_ground(&mut screen, body, [arg & 1 == 1, arg & 2 == 2]);
                show(out, "out", &got);
                if let Some((n, [plain, reflow])) = ground {
                    show(out, &format!("ground {n}"), b"");
                    if let Some(p) = plain {
                        show(out, "plain", &p);
                    }
                    if let Some(p) = reflow {
                        show(out, "reflow", &p);
                    }
                }
            }
            b'S' => (answering, geometry) = (arg & 1 == 1, arg & 2 == 2),
            b'I' => {
                let (got, answered) = viewers[(arg & 1) as usize].input(body, arg & 2 == 2);
                show(out, "input", &got);
                for (at, number) in &answered {
                    show(out, &format!("answered {at} {number}"), b"");
                }
                let late = relay.answered(&answered);
                show(out, "released", &late);
            }
            b'X' => {
                let late = relay.expire(wait);
                show(out, "expired", &late);
            }
            b'L' => relay.flush(&mut screen),
            _ => {}
        }
        if op == b'F' || op == b'R' {
            relay.expect_answers(viewers.iter_mut().filter(|_| answering));
            let (now, started) = relay.take_replies(&mut screen, answering, geometry);
            show(out, "replies", &now);
            if let Some(w) = started {
                wait = w;
                show(out, &format!("wait {w}"), b"");
            }
        }
        out.extend_from_slice(if relay.win32_input { b"win32 " } else { b"" });
        out.extend_from_slice(if relay.geometry_owed { b"owed\n" } else { b"\n" });
    }
    let log = std::mem::take(&mut screen.log);
    show(out, "screen", &log);
}
