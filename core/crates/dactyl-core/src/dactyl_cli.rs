//! `ls`, `send`, `wait` and `capture` of Dactyl's command line (`compat/rex-cli`),
//! without starting python. Its launcher asks `dcore dactyl-cli check N`, then runs
//! `dcore dactyl-cli N PYTHON LAUNCHER ARG...`. Whatever is not plainly one of the
//! four on this machine's running core is handed to `PYTHON LAUNCHER ARG...`,
//! which is the reference for what every command prints.

use crate::paths::Paths;
use crate::platform::{self, Stream};
use crate::wire;
use serde_json::{Value, json};
use std::collections::{HashMap, HashSet};
use std::ffi::OsString;
use std::io::{self, IsTerminal, Read, Write};
use std::os::fd::FromRawFd;
use std::os::unix::process::CommandExt;
use std::time::{Duration, Instant};

/// What the python prints for the four commands. Raise it with
/// `compat/rex-cli/dactyl` when that changes, so an older dcore is not used.
const EDITION: &str = "2";
const TIMEOUT: Duration = Duration::from_secs(10);
const TYPED: &str = "; the text may still have been typed";

enum Stop {
    /// Nothing was changed or printed: the python does it all.
    Python,
    Fail(i32, String),
}
use Stop::{Fail, Python};
type Got<T> = Result<T, Stop>;

pub fn main(args: &[OsString]) -> i32 {
    match args {
        [check, edition] if check == "check" => {
            let yes = edition == EDITION;
            println!("{}", if yes { "yes" } else { "no" });
            return i32::from(!yes);
        }
        [edition, _, _, ..] if edition == EDITION => {}
        _ => {
            eprintln!("error: dcore dactyl-cli is only for dactyl's own launcher");
            return 2;
        }
    }
    let mut stdin = None;
    match run(&args[3..], &mut stdin) {
        Ok(code) => code,
        Err(Fail(code, message)) => {
            eprintln!("{message}");
            code
        }
        Err(Python) => {
            let mut python = std::process::Command::new(&args[1]);
            python.args(&args[2..]);
            if let Some(read) = stdin {
                match replay(&read) {
                    Ok(file) => python.stdin(file),
                    Err(e) => {
                        eprintln!("rex: cannot keep the text to type: {e}");
                        return 1;
                    }
                };
            }
            let error = python.exec();
            eprintln!("rex: cannot run {}: {error}", args[1].display());
            127
        }
    }
}

/// Standard input that was already read, for the python to read again.
fn replay(bytes: &[u8]) -> io::Result<std::fs::File> {
    // SAFETY: tmpfile's descriptor is duplicated, and the original stays open until exec.
    let mut file = unsafe {
        let made = libc::tmpfile();
        if made.is_null() {
            return Err(io::Error::last_os_error());
        }
        let fd = libc::fcntl(libc::fileno(made), libc::F_DUPFD_CLOEXEC, 3);
        if fd < 0 {
            return Err(io::Error::last_os_error());
        }
        std::fs::File::from_raw_fd(fd)
    };
    file.write_all(bytes)?;
    io::Seek::rewind(&mut file)?;
    Ok(file)
}

fn run(args: &[OsString], stdin: &mut Option<Vec<u8>>) -> Got<i32> {
    let args: Vec<&str> = args.iter().map(|a| a.to_str()).collect::<Option<_>>().ok_or(Python)?;
    if std::env::var_os("REX_SERVER").is_some_and(|s| !s.is_empty()) || !args.iter().all(|a| readable(a)) {
        return Err(Python);
    }
    let (name, rest) = match args.as_slice() {
        ["session", name @ "ls", rest @ ..] | ["block", name @ ("send" | "capture"), rest @ ..] => (*name, rest),
        [name @ ("ls" | "send" | "wait" | "capture"), rest @ ..] => (*name, rest),
        _ => return Err(Python),
    };
    let opts = parse(name, rest)?;
    interrupts();
    match name {
        "ls" => ls(&opts),
        "send" => send(&opts, stdin),
        "wait" => wait(&opts),
        _ => capture(&opts),
    }
}

/// Python leaves with 130 on ctrl+c, unless the caller had it ignored.
fn interrupts() {
    extern "C" fn leave(_: libc::c_int) {
        unsafe { libc::_exit(130) }
    }
    // SAFETY: the handler only calls _exit.
    unsafe {
        if libc::signal(libc::SIGINT, libc::SIG_IGN) != libc::SIG_IGN {
            libc::signal(libc::SIGINT, leave as *const () as libc::sighandler_t);
        }
    }
}

/// Python reads and writes text in the locale's encoding; this only knows utf-8.
fn readable(text: &str) -> bool {
    let set = |name: &str| std::env::var(name).ok().filter(|v| !v.is_empty());
    text.is_ascii()
        || set("PYTHONIOENCODING").is_none()
            && set("LC_ALL").or_else(|| set("LC_CTYPE")).or_else(|| set("LANG")).is_none_or(|v| {
                let v = v.to_ascii_lowercase();
                v == "c" || v == "posix" || v.contains("utf-8") || v.contains("utf8")
            })
}

#[derive(Default)]
struct Opts<'a> {
    on: HashSet<&'static str>,
    values: HashMap<&'static str, &'a str>,
    words: Vec<&'a str>,
}

impl Opts<'_> {
    fn on(&self, name: &str) -> bool {
        self.on.contains(name)
    }
}

/// The flags people and agents use most, spelled any way the python takes them.
fn parse<'a>(command: &str, args: &[&'a str]) -> Got<Opts<'a>> {
    let mut opts = Opts::default();
    let mut args = args.iter().copied();
    while let Some(arg) = args.next() {
        if arg == "-" || !arg.starts_with('-') {
            opts.words.push(arg);
            continue;
        }
        let on = match (command, arg) {
            ("ls" | "wait", "--json") => "json",
            ("ls", "-q" | "--quiet") => "quiet",
            ("send", "--submit") => "submit",
            ("capture", "--trim") => "trim",
            ("capture", "--unwrap") => "unwrap",
            _ => "",
        };
        if !on.is_empty() {
            opts.on.insert(on);
            continue;
        }
        let (name, value) = if arg.starts_with("--") {
            arg.split_once('=').map_or((arg, None), |(name, value)| (name, Some(value)))
        } else {
            let (name, value) = arg.split_at_checked(2).ok_or(Python)?;
            (name, (!value.is_empty()).then(|| value.strip_prefix('=').unwrap_or(value)))
        };
        let name = match (command, name) {
            ("send" | "capture", "-b" | "--block") => "block",
            ("send" | "capture" | "wait", "-s" | "--session") => "session",
            ("wait", "--for") => "for",
            ("capture", "--format") => "format",
            _ => return Err(Python),
        };
        opts.values.insert(name, value.or_else(|| args.next()).ok_or(Python)?);
    }
    Ok(opts)
}

/// `90`, `1.5`, `30s`, `1m30s`, `300ms`.
fn duration(text: &str) -> Option<Duration> {
    let number = |s: &str| {
        let digits = |s: &str| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit());
        let plain = s.split_once('.').map_or_else(|| digits(s), |(a, b)| digits(a) && digits(b));
        plain.then(|| s.parse::<f64>().ok()).flatten()
    };
    let mut seconds = number(text);
    if seconds.is_none() {
        let (mut rest, mut sum) = (text, 0.0);
        while !rest.is_empty() {
            let (n, unit) = rest.split_at(rest.find(|c: char| !c.is_ascii_digit() && c != '.')?);
            let (scale, len) = match unit.as_bytes() {
                [b'm', b's', ..] => (0.001, 2),
                [b's', ..] => (1.0, 1),
                [b'm', ..] => (60.0, 1),
                [b'h', ..] => (3600.0, 1),
                _ => return None,
            };
            sum += number(n)? * scale;
            rest = &unit[len..];
        }
        seconds = (!text.is_empty()).then_some(sum);
    }
    seconds.filter(|s| *s < 1e8).map(Duration::from_secs_f64)
}

// ---- the core

struct Link {
    stream: Stream,
    buf: Vec<u8>,
    at: usize,
    calls: u64,
    framed: bool,
}

enum Lost {
    Late,
    Closed,
}

impl Lost {
    fn after(self, method: &str) -> String {
        match self {
            Lost::Late => format!("rex: {method} timed out"),
            Lost::Closed => "rex: dactyl-core closed the connection".into(),
        }
    }
}

enum CallError {
    Lost(Lost),
    /// The exit status and the message for the core's own refusal.
    Refused(i32, String),
}

impl Link {
    /// To a core that is already running. The python starts one.
    fn open(paths: &Paths) -> Got<Link> {
        platform::connect(&paths.socket).map_err(|_| Python)?;
        let stream = platform::connect_for_app(paths).map_err(|_| Python)?;
        Ok(Link { stream, buf: Vec::new(), at: 0, calls: 0, framed: false })
    }

    fn fill(&mut self, deadline: Option<Instant>) -> Result<(), Lost> {
        let left = deadline.map(|d| d.saturating_duration_since(Instant::now()).max(Duration::from_millis(1)));
        self.stream.set_read_timeout(left).map_err(|_| Lost::Closed)?;
        self.buf.drain(..std::mem::take(&mut self.at));
        let mut chunk = [0; 64 * 1024];
        loop {
            match self.stream.read(&mut chunk) {
                Ok(0) => return Err(Lost::Closed),
                Ok(n) => {
                    self.buf.extend_from_slice(&chunk[..n]);
                    return Ok(());
                }
                Err(e) if e.kind() == io::ErrorKind::Interrupted => {}
                Err(e) if matches!(e.kind(), io::ErrorKind::WouldBlock | io::ErrorKind::TimedOut) => {
                    return Err(Lost::Late);
                }
                Err(_) => return Err(Lost::Closed),
            }
        }
    }

    fn line(&mut self, deadline: Option<Instant>) -> Result<Value, Lost> {
        let mut seen = 0;
        loop {
            if let Some(end) = self.buf[self.at + seen..].iter().position(|b| *b == b'\n') {
                let line = self.at..self.at + seen + end;
                self.at = line.end + 1;
                return serde_json::from_slice(&self.buf[line]).map_err(|_| Lost::Closed);
            }
            seen = self.buf.len() - self.at;
            self.fill(deadline)?;
        }
    }

    /// The next message on channel 0. What the terminal shows is not needed here.
    fn message(&mut self, deadline: Option<Instant>) -> Result<Value, Lost> {
        loop {
            if let Some(header) = self.buf[self.at..].first_chunk::<{ wire::HEADER }>() {
                let (channel, _, len) = wire::decode_header(header).map_err(|_| Lost::Closed)?;
                let start = self.at + wire::HEADER;
                if let Some(payload) = self.buf.get(start..start + len) {
                    self.at = start + len;
                    if channel == 0 {
                        return serde_json::from_slice(payload).map_err(|_| Lost::Closed);
                    }
                    continue;
                }
            }
            self.fill(deadline)?;
        }
    }

    fn try_call(&mut self, method: &str, params: Value) -> Result<Value, CallError> {
        self.calls += 1;
        let request = json!({"jsonrpc": "2.0", "id": self.calls, "method": method, "params": params}).to_string();
        let deadline = Some(Instant::now() + TIMEOUT);
        let request =
            if self.framed { wire::encode(0, wire::DATA, request.as_bytes()) } else { (request + "\n").into() };
        self.stream.write_all(&request).map_err(|_| CallError::Lost(Lost::Closed))?;
        loop {
            let reply = if self.framed { self.message(deadline) } else { self.line(deadline) };
            let mut reply = reply.map_err(CallError::Lost)?;
            if reply["id"] != self.calls {
                continue;
            }
            let Some(error) = reply.get("error") else { return Ok(reply["result"].take()) };
            let code = match error["data"]["kind"].as_str() {
                Some("not_found") => 3,
                Some("usage") => 2,
                _ => 1,
            };
            let message = error["message"].as_str().unwrap_or("request failed");
            return Err(CallError::Refused(code, format!("Error: {message}")));
        }
    }

    /// A call that changes nothing: the python asks again when the connection ends.
    fn call(&mut self, method: &str, params: Value) -> Got<Value> {
        self.try_call(method, params).map_err(|e| match e {
            CallError::Lost(Lost::Closed) => Python,
            CallError::Lost(late) => Fail(4, late.after(method)),
            CallError::Refused(code, message) => Fail(code, message),
        })
    }
}

// ---- sessions and blocks, as compat/rex-lua/rexlayout.py finds them

struct Block {
    addr: String,
    label: String,
    space: String,
    tab: String,
    created: f64,
    session_label: String,
    cwd: String,
}

struct Session {
    raw: String,
    label: String,
    windows: usize,
    blocks: usize,
}

struct World {
    /// Oldest first, without the finished ones nobody asked to keep.
    blocks: Vec<Block>,
    sessions: Vec<Session>,
}

/// An absent or null value is empty; one of another type is for the python.
fn list(value: &Value) -> Got<&[Value]> {
    match value {
        Value::Null => Ok(&[]),
        Value::Array(items) => Ok(items),
        _ => Err(Python),
    }
}

fn text(value: &Value) -> Got<&str> {
    match value {
        Value::Null => Ok(""),
        Value::String(text) => Ok(text),
        _ => Err(Python),
    }
}

fn leaves(node: &Value, out: &mut Vec<String>) -> Got<()> {
    if node.is_object() {
        if !matches!(node["content"], Value::Null | Value::Object(_)) {
            return Err(Python);
        }
        let terminal = text(&node["content"]["terminal"])?;
        if !terminal.is_empty() {
            out.push(terminal.into());
        }
        for child in list(&node["children"])? {
            leaves(child, out)?;
        }
    }
    Ok(())
}

impl World {
    fn load(link: &mut Link) -> Got<World> {
        let listing = link.call("terminal.list", json!({"all": true}))?;
        let doc = match link.call("doc.get", json!({"name": "herdr-app"})) {
            Err(Fail(..)) => Value::Null,
            got => got?,
        };
        World::new(&listing, &doc["value"])
    }

    fn new(listing: &Value, doc: &Value) -> Got<World> {
        // the window's own document: names, order and where it put each terminal
        let (mut spaces, mut tabs, mut placed) = (Vec::new(), HashSet::new(), HashMap::new());
        let named = if doc.is_object() { list(&doc["spaces"])? } else { &[] };
        for space in named.iter().filter(|s| s.is_object()) {
            let id = space["id"].as_str().ok_or(Python)?;
            if spaces.iter().any(|(other, _)| *other == id) {
                return Err(Python);
            }
            spaces.push((id, text(&space["name"])?));
            for tab in list(&space["tabs"])? {
                let tab_id = tab["id"].as_str().ok_or(Python)?;
                if !tabs.insert(tab_id) {
                    return Err(Python);
                }
                let mut terminals = Vec::new();
                leaves(&tab["root"], &mut terminals)?;
                placed.extend(terminals.into_iter().map(|t| (t, (id, tab_id))));
            }
        }

        // nothing of a lost machine is listed: the python tells which of its blocks still have a place
        let lost = |name: &str| placed.keys().any(|t| t.split_once('/').is_some_and(|(machine, _)| machine == name));
        for machine in list(&listing["machines"])? {
            if machine["state"] != "connected" && lost(text(&machine["name"])?) {
                return Err(Python);
            }
        }

        let mut blocks = Vec::new();
        for record in list(&listing["terminals"])? {
            let labels = &record["labels"];
            if record["state"] != "live" && labels["rex.keep_open"] != "1" {
                continue;
            }
            let addr = record["address"].as_str().ok_or(Python)?;
            let (space, tab) = match placed.get(addr) {
                Some(place) => *place,
                None => (text(&labels["herdr.space"])?, text(&labels["herdr.tab"])?),
            };
            let label = Some(text(&labels["rex.label"])?).filter(|l| !l.is_empty());
            blocks.push(Block {
                addr: addr.into(),
                label: label.map_or_else(|| text(&record["name"]), Ok)?.into(),
                space: space.into(),
                tab: if tab.is_empty() { space } else { tab }.into(),
                created: record["created_ms"].as_f64().unwrap_or(0.0),
                session_label: text(&labels["rex.session"])?.into(),
                cwd: text(&record["cwd"])?.into(),
            });
        }
        blocks.sort_by(|a, b| a.created.total_cmp(&b.created));

        let mut found: Vec<Vec<&Block>> = Vec::new();
        let mut at = HashMap::new();
        for block in blocks.iter().filter(|b| !b.space.is_empty()) {
            let i = *at.entry(&block.space).or_insert(found.len());
            if i == found.len() {
                found.push(Vec::new());
            }
            found[i].push(block);
        }
        let rank = |space: &str| spaces.iter().position(|(id, _)| *id == space).unwrap_or(usize::MAX);
        found.sort_by_key(|blocks| rank(&blocks[0].space)); // stable: the oldest first within a rank
        let sessions = found.iter().map(|blocks| {
            let first = blocks[0];
            let names = [
                spaces.iter().find(|(id, _)| *id == first.space).map_or("", |(_, name)| *name),
                blocks.iter().map(|b| b.session_label.as_str()).find(|l| !l.is_empty()).unwrap_or(""),
                first.cwd.trim_end_matches('/').rsplit('/').next().unwrap_or(""),
                "~",
            ];
            Session {
                raw: first.space.clone(),
                label: names.into_iter().find(|n| !n.is_empty()).unwrap_or_default().into(),
                windows: blocks.iter().map(|b| &b.tab).collect::<HashSet<_>>().len(),
                blocks: blocks.len(),
            }
        });
        let sessions = sessions.collect();
        Ok(World { blocks, sessions })
    }

    /// The one block a target names. None and several are for the python to report.
    fn block(&self, target: &str, session: Option<&str>) -> Got<&Block> {
        let all = || self.blocks.iter();
        let inside = match session {
            None => None,
            Some(name) => Some(match one("session", name, self.sessions.iter().map(|s| (&s.raw, &s.label, s)))? {
                Some(session) => &session.raw,
                None => {
                    let block = one("block", name, all().map(|b| (&b.addr, &b.label, b)))?.ok_or(Python)?;
                    Some(&block.space).filter(|s| !s.is_empty()).ok_or(Python)?
                }
            }),
        };
        let pool = all().filter(|b| inside.is_none_or(|space| b.space == *space));
        one("block", target, pool.map(|b| (&b.addr, &b.label, b)))?.ok_or(Python)
    }
}

/// By full id, then label, then the end of an id.
fn one<'a, T>(
    kind: &str,
    target: &str,
    items: impl Iterator<Item = (&'a String, &'a String, T)> + Clone,
) -> Got<Option<T>> {
    let prefix = format!("{kind}:");
    let raw = target.strip_prefix(&prefix);
    let only = |mut hits: Vec<T>| if hits.len() > 1 { Err(Python) } else { Ok(hits.pop()) };
    let hit = only(items.clone().filter(|(id, ..)| *id == raw.unwrap_or(target)).map(|i| i.2).collect())?;
    if hit.is_some() || raw.is_some() {
        return Ok(hit);
    }
    let lower = target.to_lowercase();
    let labelled = items.clone().filter(|(_, label, _)| !label.is_empty() && label.to_lowercase() == lower);
    let hit = only(labelled.map(|i| i.2).collect())?;
    if hit.is_some() || target.chars().count() < 4 {
        return Ok(hit);
    }
    only(items.filter(|(id, ..)| format!("{prefix}{id}").ends_with(target)).map(|i| i.2).collect())
}

// ---- output

/// `json.dumps` with its default escapes: ascii only.
fn quoted(text: &str) -> String {
    let mut out = String::from("\"");
    for c in text.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\x08' => out.push_str("\\b"),
            '\x0c' => out.push_str("\\f"),
            ' '..='~' => out.push(c),
            _ => out.extend(c.encode_utf16(&mut [0; 2]).iter().map(|unit| format!("\\u{unit:04x}"))),
        }
    }
    out + "\""
}

/// A reader that left early is fine, as in the python. None: it is gone.
fn print(bytes: &[u8]) -> Got<Option<()>> {
    let mut out = platform::console::stdout();
    let mut rest = bytes;
    while !rest.is_empty() {
        match out.write(rest) {
            Ok(n) if n > 0 => rest = &rest[n..],
            Err(e) if e.kind() == io::ErrorKind::Interrupted => {}
            Err(e) if e.kind() == io::ErrorKind::BrokenPipe => return Ok(None),
            _ if rest.len() == bytes.len() => return Err(Python),
            _ => return Err(Fail(1, "rex: cannot write the output".into())),
        }
    }
    Ok(Some(()))
}

// ---- commands

fn here() -> Got<Paths> {
    Paths::from_env().map_err(|_| Python)
}

fn ls(opts: &Opts) -> Got<i32> {
    // in a terminal the python indents its json
    if !opts.words.is_empty() || opts.on("json") && io::stdout().is_terminal() {
        return Err(Python);
    }
    let sessions = World::load(&mut Link::open(&here()?)?)?.sessions;
    let out = if opts.on("json") {
        let views = sessions.iter().map(|s| {
            format!("{{\"session_id\":{},\"label\":{}}}", quoted(&format!("session:{}", s.raw)), quoted(&s.label))
        });
        format!("{{\"sessions\":[{}]}}\n", views.collect::<Vec<_>>().join(","))
    } else if opts.on("quiet") {
        sessions.iter().map(|s| format!("session:{}\n", s.raw)).collect()
    } else if sessions.iter().any(|s| s.label.contains(char::is_control)) {
        // the python writes them out for a terminal
        return Err(Python);
    } else {
        let short = |raw: &str| {
            let length = raw.chars().count();
            raw.chars().skip(if length > 8 { length - 6 } else { 0 }).collect::<String>()
        };
        let mut rows = vec![["ID", "LABEL", "WINDOWS", "BLOCKS"].map(String::from)];
        rows.extend(
            sessions.iter().map(|s| [short(&s.raw), s.label.clone(), s.windows.to_string(), s.blocks.to_string()]),
        );
        let widths = [0, 1, 2].map(|i| rows.iter().map(|r| r[i].chars().count()).max().unwrap_or(0));
        let line = |[a, b, c, d]: &[String; 4]| {
            let [x, y, z] = widths;
            format!("{a:x$}  {b:y$}  {c:z$}  {d}\n")
        };
        rows.iter().map(line).collect::<String>()
    };
    if !readable(&out) {
        return Err(Python);
    }
    print(out.as_bytes())?;
    Ok(0)
}

fn send(opts: &Opts, stdin: &mut Option<Vec<u8>>) -> Got<i32> {
    // without a block the window may have to say which one has the focus
    let target = opts.values.get("block").ok_or(Python)?;
    if opts.words.len() > 1 {
        return Err(Python);
    }
    let paths = here()?;
    let mut link = Link::open(&paths)?;
    let world = World::load(&mut link)?;
    let addr = &world.block(target, opts.values.get("session").copied())?.addr;
    let text = match opts.words.first() {
        Some(text) => *text,
        None => {
            let read = stdin.insert(Vec::new());
            io::stdin().read_to_end(read).map_err(|_| Python)?;
            std::str::from_utf8(read).ok().filter(|t| readable(t)).ok_or(Python)?
        }
    };
    if !opts.on("submit") {
        return type_raw(&mut link, &paths, addr, text.as_bytes());
    }
    let text = text.strip_suffix('\n').unwrap_or(text);
    match link.try_call("terminal.send", json!({"terminal": addr, "text": text})) {
        Ok(_) => Ok(0),
        Err(CallError::Refused(code, message)) => Err(Fail(code, message)),
        Err(CallError::Lost(lost)) => Err(Fail(4, lost.after("terminal.send"))),
    }
}

/// Types exact bytes, as a viewer with the terminal's own size would.
fn type_raw(link: &mut Link, paths: &Paths, addr: &str, bytes: &[u8]) -> Got<i32> {
    let record = link.call("terminal.get", json!({"terminal": addr}))?;
    let size = |name: &str, default: u64| record[name].as_u64().filter(|n| *n > 0).unwrap_or(default);
    let mut viewer = Link::open(paths)?;
    let hello = viewer.call("hello", json!({"framed": true, "features": ["automatic_input"]}))?;
    if hello["framed"] != true {
        return Err(Python);
    }
    viewer.framed = true;
    let attached = viewer.call(
        "terminal.attach",
        json!({"terminal": addr, "cols": size("cols", 80), "rows": size("rows", 24), "resumed": true}),
    )?;
    let channel = attached["channel"].as_u64().and_then(|c| u32::try_from(c).ok()).ok_or(Python)?;
    let automatic = attached["automatic_input"] == true
        && hello["features"].as_array().is_some_and(|f| f.iter().any(|f| f == "automatic_input"));
    let kind = if automatic { wire::AUTOMATIC_INPUT } else { wire::DATA };

    // from here some of it may be typed, so the python must not start over
    let lost = |lost: Lost| Fail(4, lost.after("terminal.get") + TYPED);
    for part in bytes.chunks(16 * 1024) {
        viewer.stream.write_all(&wire::encode(channel, kind, part)).map_err(|_| lost(Lost::Closed))?;
    }
    // frames are handled in order: an answer means the input is in, even if it ended the terminal
    match viewer.try_call("terminal.get", json!({"terminal": addr})) {
        Ok(_) | Err(CallError::Refused(3, _)) => {}
        Err(CallError::Refused(code, message)) => return Err(Fail(code, message + TYPED)),
        Err(CallError::Lost(why)) => return Err(lost(why)),
    }
    // the core has let go of the terminal once it closes its end
    let _ = viewer.stream.write_all(&wire::encode(channel, wire::CLOSE, b""));
    let _ = viewer.stream.shutdown(std::net::Shutdown::Write);
    let end = Some(Instant::now() + Duration::from_secs(2));
    while viewer.fill(end).is_ok() {
        viewer.at = viewer.buf.len();
    }
    Ok(0)
}

fn capture(opts: &Opts) -> Got<i32> {
    let target = opts.values.get("block").ok_or(Python)?;
    let format = opts.values.get("format").copied().unwrap_or("text");
    if !opts.words.is_empty() || !matches!(format, "text" | "vt" | "html") {
        return Err(Python);
    }
    let mut link = Link::open(&here()?)?;
    let world = World::load(&mut link)?;
    let addr = &world.block(target, opts.values.get("session").copied())?.addr;
    let hello = link.call("hello", json!({}))?;
    if !hello["features"].as_array().is_some_and(|f| f.iter().any(|f| f == "read_formats")) {
        return Err(Python);
    }
    let read = link.call(
        "terminal.read",
        json!({"terminal": addr, "lines": 1_000_000, "format": format, "unwrap": opts.on("unwrap")}),
    )?;
    if read["format"] != format {
        return Err(Python);
    }
    let mut text = text(&read["text"])?;
    if opts.on("trim") {
        text = text.trim_end_matches(['\n', ' ']);
    }
    let end = if text.ends_with('\n') { "" } else { "\n" };
    print(format!("{text}{end}").as_bytes())?;
    Ok(0)
}

/// How a program ended whose terminal `rexlayout.held` keeps running for its last screen: `rex.ended` is its
/// exit code and the terminal's pid, which tells a label that outlived its terminal's program.
fn held_end(labels: &Value, pid: &Value) -> Option<i32> {
    let (code, of) = labels["rex.ended"].as_str()?.split_once(' ')?;
    let code: i32 = code.parse().ok()?;
    pid.as_u64().is_none_or(|pid| of == pid.to_string()).then_some(code.rem_euclid(256))
}

fn wait(opts: &Opts) -> Got<i32> {
    let limit = match opts.values.get("for") {
        Some(text) => Some(duration(text).ok_or(Python)?),
        None => None,
    };
    let deadline = limit.map(|l| Instant::now() + l);
    let [target] = opts.words[..] else { return Err(Python) };
    let paths = here()?;
    let mut link = Link::open(&paths)?;
    // a window or a session is for the python
    let world = World::load(&mut link)?;
    let addr = world.block(target, opts.values.get("session").copied())?.addr.as_str();
    let mut events = Link::open(&paths)?;
    let snapshot = events.call("events.subscribe", json!({"terminal": addr}))?;
    let listed = snapshot["terminals"].as_array().and_then(|all| all.iter().find(|t| t["address"] == addr));
    let record = match listed {
        Some(record) => record.clone(),
        None => link.call("terminal.get", json!({"terminal": addr}))?,
    };
    let status = |of: &Value| of["exit_code"].as_i64().map_or(1, |code| code.rem_euclid(256) as i32);
    let finish = |code: i32, error: bool| {
        let error = if error { format!(",\"error\":\"exit status {code}\"") } else { String::new() };
        let line = format!("{{\"exit_code\":{code}{error}}}\n");
        let read = if opts.on("json") { print(line.as_bytes())? } else { Some(()) };
        Ok(if read.is_some() { code } else { 0 })
    };
    // a killed program may already have a shell in its place, or be about to
    let lost = record["state"] == "live" && record["reason"].as_str().is_some_and(|r| r != "spawn_pending");
    if lost || record["ended"].is_object() {
        let code = status(if record["ended"].is_object() { &record["ended"] } else { &record });
        return finish(code, code != 0);
    }
    if record["state"] != "live" {
        return finish(status(&record), false);
    }
    if let Some(code) = held_end(&record["labels"], &record["pid"]) {
        return finish(code, false);
    }
    drop(link);
    loop {
        let message = match events.line(deadline) {
            Ok(message) => message,
            Err(Lost::Late) => return Ok(1),
            Err(closed) => return Err(Fail(4, closed.after("events"))),
        };
        let event = &message["params"];
        if message["method"] != "event" || event["terminal"] != addr {
            continue;
        }
        match event["type"].as_str() {
            Some("finished" | "lost") => {
                let code = status(&event["data"]);
                return finish(code, code != 0);
            }
            Some("removed") => return finish(1, false),
            Some("labels") => {
                if let Some(code) = held_end(&event["data"]["labels"], &record["pid"]) {
                    return finish(code, code != 0);
                }
            }
            _ => {}
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn record(addr: &str, space: &str, created: u64) -> Value {
        json!({"address": addr, "state": "live", "created_ms": created, "cwd": "/srv/api/",
               "labels": {"herdr.space": space, "herdr.tab": "tb1", "rex.label": format!("L-{addr}")}})
    }

    #[test]
    fn a_held_program_has_ended_only_for_the_terminals_own_pid() {
        let labels = json!({"rex.ended": "4 70"});
        assert_eq!(held_end(&labels, &json!(70)), Some(4));
        assert_eq!(held_end(&labels, &json!(71)), None);
        assert_eq!(held_end(&json!({}), &json!(70)), None);
    }

    #[test]
    fn sessions_follow_the_windows_document_and_then_age() {
        let mut gone = record("t9", "spx", 1);
        gone["state"] = "finished".into();
        let listing =
            json!({"terminals": [record("t3", "sp3", 30), record("t2", "sp2", 20), record("t1", "sp1", 10), gone]});
        let doc = json!({"spaces": [{"id": "sp3", "name": "From window", "tabs": [
            {"id": "tb7", "root": {"children": [{"content": {"terminal": "t2"}}, {"content": null}]}}]}]});
        let world = World::new(&listing, &doc).ok().unwrap();
        let seen: Vec<_> = world.sessions.iter().map(|s| (&*s.raw, &*s.label, s.windows, s.blocks)).collect();
        assert_eq!(seen, [("sp3", "From window", 2, 2), ("sp1", "api", 1, 1)]);
    }

    #[test]
    fn a_lost_machine_with_a_place_is_left_to_the_python() {
        let doc =
            json!({"spaces": [{"id": "sp1", "tabs": [{"id": "tb1", "root": {"content": {"terminal": "box/t1"}}}]}]});
        let read = |machine: &str, state: &str| {
            let machines = json!([{"name": machine, "state": state}]);
            World::new(&json!({"terminals": [record("t1", "sp2", 1)], "machines": machines}), &doc)
        };
        assert!(matches!(read("box", "unreachable"), Err(Python)));
        assert!(read("box", "connected").is_ok());
        assert!(read("bo", "unreachable").is_ok());
    }

    #[test]
    fn a_target_is_an_id_a_label_or_the_end_of_an_id() {
        let listing = json!({"terminals": [record("t100", "sp1", 1), record("t2100", "sp2", 2)]});
        let world = World::new(&listing, &Value::Null).ok().unwrap();
        let block = |target: &str, session| world.block(target, session).ok().map(|b| &*b.addr);
        assert_eq!(block("block:t100", None), Some("t100"));
        assert_eq!(block("t100", None), Some("t100"));
        assert_eq!(block("l-T2100", None), Some("t2100"));
        assert_eq!(block("2100", None), Some("t2100"));
        assert_eq!(block("t100", Some("sp2")), None);
        assert_eq!(block("100", None), None);
        assert_eq!(block("k:t100", None), Some("t100"));
        assert_eq!(block("block:100", None), None);
    }

    #[test]
    fn durations_are_read_as_the_python_reads_them() {
        let ms = |text| duration(text).map(|d| d.as_millis());
        assert_eq!(
            [ms("90"), ms("1.5"), ms("1m30s"), ms("300ms")],
            [Some(90_000), Some(1_500), Some(90_000), Some(300)]
        );
        for bad in ["", ".5s", "1.", "1s5", "s", "1x", "soon", "1.2.3s"] {
            assert_eq!(ms(bad), None, "{bad}");
        }
    }

    #[test]
    fn json_text_is_ascii() {
        assert_eq!(quoted("a\"\\\n\x7f\u{e9}\u{1f600}\x01"), r#""a\"\\\n\u007f\u00e9\ud83d\ude00\u0001""#);
    }

    #[test]
    fn anything_unusual_is_left_to_the_python() {
        let left = |command, args: &[&str]| matches!(parse(command, args), Err(Python));
        for (command, args) in [
            ("ls", &["-S", "box"][..]),
            ("ls", &["--json=false"]),
            ("ls", &["-qv"]),
            ("send", &["-w", "1", "x"]),
            ("send", &["--", "x"]),
            ("send", &["-b"]),
            ("send", &["-\u{e9}"]),
            ("wait", &["--help"]),
        ] {
            assert!(left(command, args), "{command} {args:?}");
        }
        for args in [&["-b", "-x", "hi"][..], &["-b-x", "hi"], &["-b=-x", "hi"], &["--block=-x", "hi"]] {
            let opts = parse("send", args).ok().unwrap();
            assert_eq!((opts.values["block"], &opts.words[..]), ("-x", &["hi"][..]));
        }
    }
}
