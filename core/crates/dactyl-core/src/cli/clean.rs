//! Names, folders and reasons can come from another machine: a terminal must
//! show their control characters, not obey them.

use serde_json::Value;

const SHOWN: char = '\u{fffd}';

/// `text` with its control characters replaced, but not its line ends and tabs.
pub(super) fn lines(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut chars = text.chars().peekable();
    while let Some(c) = chars.next() {
        let kept = !c.is_control() || matches!(c, '\n' | '\t') || c == '\r' && chars.peek() == Some(&'\n');
        out.push(if kept { c } else { SHOWN });
    }
    out
}

fn word(text: &str) -> String {
    text.chars().map(|c| if c.is_control() { SHOWN } else { c }).collect()
}

/// A result as a person's terminal may show it. Only what a program printed
/// has lines of its own.
pub(super) fn result(value: Value) -> Value {
    match value {
        Value::String(s) => word(&s).into(),
        Value::Array(a) => a.into_iter().map(result).collect(),
        Value::Object(o) => o
            .into_iter()
            .map(|(k, v)| match v {
                Value::String(s) if k == "text" || k == "output" => (k, lines(&s).into()),
                v => (word(&k), result(v)),
            })
            .collect::<serde_json::Map<_, _>>()
            .into(),
        v => v,
    }
}

/// For stderr: exact when it is not a terminal.
pub(super) fn stderr(text: &str) -> String {
    use std::io::IsTerminal;
    if std::io::stderr().is_terminal() { lines(text) } else { text.into() }
}
