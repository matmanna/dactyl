//! What subscribers can ask for beyond herdr-core's events. A subscription names
//! the kinds it wants (`events.subscribe` `extras`) and gets them as `extra`
//! notifications, outside the event sequence: other clients never see them.

use crate::events::{Sink, notification, record};
use crate::runtime::{Core, State, now_ms};
use ghostty_vt::Signal;
use serde_json::{Value, json};
use std::collections::{BTreeSet, HashMap};
use std::sync::Arc;
use std::time::{Duration, Instant};

/// Signals of one kind one terminal may send in a second; the rest are dropped.
const PER_SECOND: u32 = 20;

#[derive(Default)]
pub struct Extras {
    limits: HashMap<(u32, &'static str), (Instant, u32)>,
    /// Connections that are attached to a terminal, by the connection's address.
    pub(crate) clients: HashMap<usize, Client>,
    next_client: u64,
    records: HashMap<u32, BTreeSet<String>>,
    pwd: HashMap<u32, String>,
}

#[derive(Clone)]
pub(crate) struct Client {
    pub number: u64,
    pub since_ms: u64,
    pub terminals: BTreeSet<u32>,
}

impl Client {
    pub(crate) fn id(&self) -> String {
        format!("c{}", self.number)
    }
}

pub(crate) fn wanted(st: &State, kind: &str) -> bool {
    st.events.subs.iter().any(|sub| sub.filter.extras.iter().any(|k| k == kind))
}

fn send(core: &Core, st: &State, kind: &str, id: u32, data: Value) {
    if !wanted(st, kind) {
        return;
    }
    let Some(terminal) = st.reg.terminals.get(&id).map(record) else { return };
    let line = notification("extra", json!({"type": kind, "terminal": crate::terminals::address(id), "data": data}));
    for sub in &st.events.subs {
        let filter = &sub.filter;
        if filter.here_only
            || !filter.wants_terminals()
            || !filter.extras.iter().any(|k| k == kind)
            || !filter.matches(&terminal)
        {
            continue;
        }
        match &sub.sink {
            Sink::Framed { conn, channel } => {
                let missed = || notification("missed", core.snapshot(st, filter));
                conn.with(|out| {
                    if !out.data_lines(*channel, line.as_bytes()) {
                        out.data(*channel, missed().as_bytes());
                    }
                });
            }
            // A full queue drops the signal rather than marking the subscriber behind.
            Sink::Plain { tx, .. } => drop(tx.try_send(line.clone())),
            Sink::Waiter(_) => {}
        }
    }
}

fn allowed(st: &mut State, id: u32, kind: &'static str) -> bool {
    let (since, count) = st.events.extras.limits.entry((id, kind)).or_insert((Instant::now(), 0));
    if since.elapsed() >= Duration::from_secs(1) {
        (*since, *count) = (Instant::now(), 0);
    }
    *count += 1;
    *count <= PER_SECOND
}

fn signal(core: &Core, st: &mut State, id: u32, kind: &'static str, data: Value) {
    if wanted(st, kind) && allowed(st, id, kind) {
        send(core, st, kind, id, data);
    }
}

/// What the program's latest output said, besides its status and title.
pub(crate) fn after_output(core: &Core, st: &mut State, id: u32) {
    let Some(screen) = st.screens.get_mut(&id) else { return };
    let signals = screen.take_signals();
    let pwd = screen.reported_pwd().map(String::from);
    for said in signals {
        let (kind, data) = match said {
            Signal::Bell => ("bell", json!({})),
            Signal::Notification { title, body } => ("notification", json!({"title": title, "body": body})),
            Signal::Progress { state, progress } => ("progress", json!({"state": state, "progress": progress})),
            Signal::Clipboard { location, text, bytes } => {
                ("clipboard", json!({"location": location, "text": text, "bytes": bytes}))
            }
        };
        signal(core, st, id, kind, data);
    }
    if let Some(pwd) = pwd
        && st.events.extras.pwd.get(&id) != Some(&pwd)
    {
        st.events.extras.pwd.insert(id, pwd.clone());
        signal(core, st, id, "pwd", json!({"pwd": pwd}));
    }
}

/// Status records that are gone since the last change ("" is the root record).
pub(crate) fn status_changed(core: &Core, st: &mut State, id: u32) {
    let Some(t) = st.reg.terminals.get(&id) else { return };
    let mut now: BTreeSet<String> = t.records.keys().cloned().collect();
    if t.status.is_some() {
        now.insert(String::new());
    }
    let reason = if t.is_live() { "clear" } else { "exit" };
    let was = st.events.extras.records.insert(id, now.clone()).unwrap_or_default();
    let ids: Vec<&String> = was.difference(&now).collect();
    if !ids.is_empty() {
        send(core, st, "status_removed", id, json!({"ids": ids, "reason": reason}));
    }
}

/// The program's resume reports changed. Commands are read with `terminal.resume_records`.
pub(crate) fn resume_changed(core: &Core, st: &mut State, id: u32, reason: &str) {
    if !wanted(st, "resume") || !allowed(st, id, "resume") {
        return;
    }
    let records = st.reg.terminals.get(&id).and_then(|t| t.resume.as_ref()).map_or(0, |r| r.reported().len());
    send(core, st, "resume", id, json!({"records": records, "reason": reason}));
}

/// Tells who came to or left which terminal since the last call.
pub(crate) fn viewers_changed(core: &Core, st: &mut State) {
    let mut now: HashMap<usize, BTreeSet<u32>> = HashMap::new();
    for (&id, viewers) in &st.viewers {
        for viewer in viewers {
            now.entry(Arc::as_ptr(&viewer.conn) as usize).or_default().insert(id);
        }
    }
    let mut events = Vec::new();
    let extras = &mut st.events.extras;
    extras.clients.retain(|key, client| {
        let still = now.get(key);
        for &id in client.terminals.iter().filter(|id| still.is_none_or(|ids| !ids.contains(id))) {
            events.push((id, json!({"change": "detached", "client": client.id(), "gone": still.is_none()})));
        }
        still.is_some()
    });
    for (key, ids) in now {
        let new = !extras.clients.contains_key(&key);
        let client = extras.clients.entry(key).or_insert_with(|| {
            extras.next_client += 1;
            Client { number: extras.next_client, since_ms: now_ms(), terminals: BTreeSet::new() }
        });
        for &id in ids.difference(&client.terminals) {
            events.push((id, json!({"change": "attached", "client": client.id(), "new": new})));
        }
        client.terminals = ids;
    }
    for (id, data) in events {
        send(core, st, "client", id, data);
    }
}

pub(crate) fn forget(st: &mut State, id: u32) {
    let extras = &mut st.events.extras;
    extras.limits.retain(|(terminal, _), _| *terminal != id);
    extras.records.remove(&id);
    extras.pwd.remove(&id);
}
