struct Conn;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let raw = std::fs::read(&args[1]).unwrap();
    let mut out = Vec::new();
    if args[2] == "check" {
        run(&raw, true, &mut out);
    } else {
        let repeats: usize = args[2].parse().unwrap();
        let total: usize = (0..repeats).map(|_| run(&raw, false, &mut out)).sum();
        out.extend_from_slice(format!("{total}\n").as_bytes());
    }
    use std::io::Write;
    let _ = std::io::stdout().write_all(&out);
}

fn show(out: &mut Vec<u8>, name: &str, data: &[u8]) {
    out.extend_from_slice(format!("{name} {} ", data.len()).as_bytes());
    out.extend_from_slice(data);
    out.push(b'\n');
}

fn run(data: &[u8], check: bool, out: &mut Vec<u8>) -> usize {
    let conns = [Arc::new(Conn), Arc::new(Conn)];
    let mut gate = Gate::default();
    let mut total = 0;
    let mut at = 0;
    while at < data.len() {
        let (op, arg) = (data[at], data[at + 1] - 48);
        let n = u16::from_le_bytes([data[at + 2], data[at + 3]]) as usize;
        let body = &data[at + 4..at + 4 + n];
        at += 4 + n;
        let viewer = match arg >> 1 {
            1 => Some((&conns[0], 1)),
            2 => Some((&conns[0], 2)),
            3 => Some((&conns[1], 1)),
            _ => None,
        };
        let got = match op {
            b'V' => gate.viewer_from(body, arg & 1 == 1, viewer),
            b'M' => gate.image_answer(body, arg & 1 == 1, viewer),
            b'B' => gate.set_busy(arg == 1),
            _ => vec![Gate::ends_draft(body) as u8 + 48],
        };
        total += got.len() + gate.draft;
        if check {
            show(out, "now", &got);
            show(out, "sequence", &gate.sequence);
            let kind = gate.reply.as_ref().map_or(0, |r| match r.kind {
                ReplyKind::StOnly => 1,
                ReplyKind::OscStart => 2,
                ReplyKind::OscCode => 3,
                ReplyKind::OscBody => 4,
            });
            // hundreds of seconds, rounded up: the clock moves a little while this runs
            let wait = |submits| {
                let left = gate.wait(Duration::from_secs(3600), submits, Duration::from_secs(7200));
                left.as_millis().div_ceil(100_000)
            };
            let line = format!(
                "draft {} {} {} {} {} {kind} {} {}\n",
                gate.draft,
                gate.draft_ended as u8,
                gate.pasting as u8,
                gate.has_held() as u8,
                gate.has_queued_image_answer() as u8,
                wait(false),
                wait(true)
            );
            out.extend_from_slice(line.as_bytes());
        }
    }
    total
}
