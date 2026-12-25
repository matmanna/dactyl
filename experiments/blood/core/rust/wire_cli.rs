struct Op {
    name: String,
    a: usize,
    b: usize,
    c: usize,
}

fn pool(n: usize) -> Vec<u8> {
    let mut x: u32 = 1;
    (0..n)
        .map(|_| {
            x = x.wrapping_mul(1103515245).wrapping_add(12345);
            let b = (x >> 16 & 127) as u8;
            if b < 24 { 10 } else { b }
        })
        .collect()
}

fn word(out: &mut Vec<u8>, check: bool, name: &str, n: usize) {
    if check {
        out.extend_from_slice(format!("{name} {n}\n").as_bytes());
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let text = std::fs::read_to_string(&args[1]).unwrap();
    let check = args[2] == "check";
    let repeats = if check { 1 } else { args[2].parse().unwrap() };
    let ops: Vec<Op> = text
        .lines()
        .map(|line| {
            let p: Vec<&str> = line.split(' ').collect();
            let n = |i: usize| p.get(i).and_then(|v| v.parse().ok()).unwrap_or(0);
            Op { name: p[0].into(), a: n(1), b: n(2), c: n(3) }
        })
        .collect();
    let bytes = pool(5 << 20);
    let mut out = Vec::new();
    let mut total = 0;
    for _ in 0..repeats {
        total += run(&ops, &bytes, check, &mut out);
    }
    out.extend_from_slice(format!("total {total}\n").as_bytes());
    use std::io::Write;
    let _ = std::io::stdout().write_all(&out);
}

fn run(ops: &[Op], pool: &[u8], check: bool, out: &mut Vec<u8>) -> usize {
    let mut o = Outbox::default();
    let mut total = 0;
    for op in ops {
        let ch = op.a as u32;
        match op.name.as_str() {
            "data" => {
                let ok = o.data(ch, &pool[op.c..op.c + op.b]);
                word(out, check, "data", ok as usize);
            }
            "drain" => {
                for _ in 0..op.a {
                    let Some(f) = o.next_frame() else { break };
                    total += f.len() + f[f.len() - 1] as usize;
                    if check {
                        out.extend_from_slice(&f);
                    }
                }
            }
            "credit" => o.credit(ch, op.b),
            "control" => o.control(encode(0, DATA, &pool[op.b..op.b + op.a])),
            "open" => o.open(ch),
            "openp" => o.open_paused(ch),
            "resume" => o.resume(ch),
            "lines" => {
                let ok = o.data_lines(ch, &pool[op.c..op.c + op.b]);
                word(out, check, "lines", ok as usize);
            }
            "repaint" => o.repaint(ch, op.b as u8, &pool[op.c..op.c + 5]),
            "marker" => o.size_marker(ch, op.b as u8, &pool[op.c..op.c + 5]),
            "close" => o.close(ch, &pool[op.c..op.c + op.b]),
            "finish" => o.finish(ch, &pool[op.c..op.c + op.b]),
            "relayed" => o.set_relayed(ch, op.b == 1),
            "ask" => {
                word(out, check, "queued", o.queued(ch));
                word(out, check, "can", o.can_send(ch) as usize);
                word(out, check, "relayed", o.is_relayed(ch) as usize);
                word(out, check, "over", o.overflowed as usize);
            }
            "header" => match decode_header(pool[op.a..op.a + 9].try_into().unwrap()) {
                Ok((channel, kind, len)) => {
                    word(out, check, "channel", channel as usize);
                    word(out, check, "kind", kind as usize);
                    word(out, check, "len", len);
                }
                Err(e) => {
                    if check {
                        out.extend_from_slice(format!("{e}\n").as_bytes());
                    }
                }
            },
            "rawheader" => {
                let mut raw = [0u8; 9];
                raw[..4].copy_from_slice(&(op.a as u32).to_le_bytes());
                raw[4] = op.b as u8;
                raw[5..].copy_from_slice(&(op.c as u32).to_le_bytes());
                match decode_header(&raw) {
                    Ok((_, _, len)) => word(out, check, "len", len),
                    Err(e) => {
                        if check {
                            out.extend_from_slice(format!("{e}\n").as_bytes());
                        }
                    }
                }
            }
            _ => {}
        }
    }
    total
}
