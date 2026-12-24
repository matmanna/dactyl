fn main() {
    let args: Vec<String> = std::env::args().collect();
    if args.len() < 2 {
        eprintln!("usage: stitch PAGES [REPEATS]");
        std::process::exit(2);
    }
    let content = std::fs::read_to_string(&args[1]).unwrap_or_default();
    let repeats: usize = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(1);
    let mut lines = content.lines();
    let height: usize = lines.next().and_then(|l| l.parse().ok()).unwrap_or(0);
    let mut captures: Vec<Vec<Vec<String>>> = vec![vec![]];
    let mut page: Vec<String> = vec![];
    for line in lines {
        if line == "==" {
            captures.push(vec![]);
            page.clear();
            continue;
        }
        page.push(line.to_string());
        if page.len() == height {
            captures.last_mut().unwrap().push(std::mem::take(&mut page));
        }
    }
    let mut out = String::new();
    for _ in 0..repeats {
        out.clear();
        for (c, all) in captures.iter().enumerate() {
            let mut history = all[0].clone();
            let (mut advanced, mut rows, mut unchanged, mut unaligned, mut gaps, mut alike) = (0, 0, 0, 0, 0, 0);
            for p in 1..all.len() {
                if similar(&all[p - 1], &all[p]) {
                    alike += 1;
                }
                match merge_up(&mut history, &all[p - 1], &all[p]) {
                    Merge::Advanced(n) => {
                        advanced += 1;
                        rows += n;
                    }
                    Merge::Unchanged => unchanged += 1,
                    Merge::Unaligned => {
                        unaligned += 1;
                        history = all[p].clone();
                    }
                    Merge::Gap(g) => {
                        gaps += 1;
                        rows += g.unwrap_or(0);
                    }
                }
            }
            out.push_str(&format!(
                "capture {c}: advanced={advanced} rows={rows} unchanged={unchanged} unaligned={unaligned} gap={gaps} similar={alike} lines={}\n",
                history.len()
            ));
            out.push_str(&text(&history));
            out.push('\n');
        }
    }
    use std::io::Write;
    let _ = std::io::stdout().write_all(out.as_bytes());
}
