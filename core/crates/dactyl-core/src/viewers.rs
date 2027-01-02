//! Viewers: raw attach streams on framed connections. First paint, live
//! bytes (minus answered queries), input, and who sets the size.

use crate::holder_proto as proto;
use crate::relay::image_answer_wait;
use crate::rpc::RpcError;
use crate::runtime::{Core, State};
use crate::wire::{self, Conn};
use ghostty_vt::Rgb;
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};
use std::sync::Arc;
use std::sync::atomic::Ordering;
use std::time::Instant;

#[cfg(test)]
mod tests;

/// What a viewer's own terminal looks like, reported by the client.
#[derive(Serialize, Deserialize, JsonSchema, Clone, Default, Debug, PartialEq)]
pub struct Display {
    /// Default foreground as `#rrggbb`.
    pub fg: Option<String>,
    /// Default background as `#rrggbb`.
    pub bg: Option<String>,
    /// Cursor color as `#rrggbb`.
    pub cursor: Option<String>,
    /// Cell size in pixels: `[width, height]`.
    pub cell: Option<[u32; 2]>,
}

pub struct Viewer {
    pub conn: Arc<Conn>,
    pub channel: u32,
    pub observe: bool,
    resize_notifications: bool,
    size_control: bool,
    leads: bool,
    /// When it last took the lead, if it ever did.
    led: Option<Instant>,
    /// Leads without having been typed in, focused or resized since. Clients send facts unasked, so a size in
    /// those does not count.
    given: bool,
    repaint_pending: bool,
    size: (u16, u16),
    display: Display,
    /// An unfinished sequence exceeded continuation tracking; skip its tail.
    pub(crate) recovering: bool,
    answers: crate::relay::Answers,
}

#[derive(Deserialize)]
pub(crate) struct Facts {
    #[serde(flatten)]
    display: Display,
    pub size: Option<proto::Size>,
}

/// How long a grid waits for a leader that lost its connection.
const RETURN: std::time::Duration = std::time::Duration::from_secs(3);
/// And for one that closed its view, which herdr-app does before it draws a layer again.
const REDRAW: std::time::Duration = std::time::Duration::from_millis(500);

pub(crate) type RecoveryPaints = [Option<Vec<u8>>; 2];

impl Viewer {
    pub(crate) fn paint_slot(&self) -> usize {
        usize::from(self.size_control)
    }

    pub(crate) fn leads(&self) -> bool {
        self.leads
    }

    fn can_lead(&self) -> bool {
        !self.observe && self.size.0 > 0 && self.size.1 > 0
    }

    fn size_notice(&self, cols: u16, rows: u16) -> [u8; 5] {
        let [c0, c1] = cols.to_le_bytes();
        let [r0, r1] = rows.to_le_bytes();
        [c0, c1, r0, r1, u8::from(self.leads)]
    }

    pub(crate) fn recover_paint(&self, out: &mut wire::Outbox, cols: u16, rows: u16, paint: &[u8]) {
        if self.size_control {
            out.repaint(self.channel, wire::SIZE_CONTROL, &self.size_notice(cols, rows));
        }
        out.data(self.channel, paint);
    }
}

impl Display {
    /// Answer the program's color and cell-size queries with these facts.
    pub(crate) fn apply(&self, screen: &mut ghostty_vt::Terminal) {
        screen.set_display(rgb(&self.fg), rgb(&self.bg), rgb(&self.cursor), self.cell.map(|[w, h]| (w, h)));
    }
}

fn rgb(hex: &Option<String>) -> Option<Rgb> {
    let hex = hex.as_deref()?.strip_prefix('#')?;
    let n = u32::from_str_radix(hex, 16).ok().filter(|_| hex.len() == 6)?;
    Some([(n >> 16) as u8, (n >> 8) as u8, n as u8])
}

pub struct AttachRequest {
    pub observe: bool,
    pub resize_notifications: bool,
    pub size_control: bool,
    pub history: usize,
    pub size: (u16, u16),
    pub display: Display,
    pub resumed: bool,
}

impl Core {
    /// Adds a viewer: queues the first paint, then every live byte follows in order.
    pub fn attach(&self, conn: &Arc<Conn>, id: u32, req: AttachRequest) -> Result<u32, RpcError> {
        let mut st = self.lock();
        if let Some(t) = st.reg.terminals.get(&id) {
            t.check_program()?;
        }
        if !st.screens.contains_key(&id) {
            return Err(RpcError::new(
                "finished",
                format!("{} has finished", crate::terminals::address(id)),
                format!("read what it left: dcore read {}", crate::terminals::address(id)),
            ));
        }
        let channel = conn.new_channel();
        let recovering = st.screens[&id].continuation().is_none();
        let claim = !req.observe
            && (!req.resumed
                || (!st.viewers.get(&id).is_some_and(|vs| vs.iter().any(|v| v.leads))
                    && ((!st.reg.terminals[&id].sized && req.size.0 > 0 && req.size.1 > 0)
                        || req.size == st.screens[&id].size())));
        let viewers = st.viewers.entry(id).or_default();
        let index = viewers.len();
        viewers.push(Viewer {
            conn: conn.clone(),
            channel,
            observe: req.observe,
            resize_notifications: req.observe && req.resize_notifications && !req.size_control,
            size_control: req.size_control,
            leads: false,
            led: None,
            given: false,
            repaint_pending: false,
            size: req.size,
            display: req.display,
            recovering,
            answers: Default::default(),
        });
        if claim {
            self.apply_size(&mut st, id, index);
            st.viewers.get_mut(&id).unwrap()[index].given = req.resumed;
        } else if st.viewers[&id][index].can_lead() {
            // a view closed while it is still being attached is never detached by herdr-app
            let redraws = matches!(st.vacant.get(&id), Some((at, Some(left)))
                if at.elapsed() < REDRAW && std::ptr::eq(left.as_ptr(), Arc::as_ptr(conn)));
            let given = |v: &&mut Viewer| v.leads && v.given && (redraws || Arc::ptr_eq(&v.conn, conn));
            if let Some(stale) = st.viewers.get_mut(&id).into_iter().flatten().find(given) {
                stale.leads = false;
                self.hand_on(&mut st, id, Some(conn));
            } else if self.returns_over(&st, id, Some(conn)) {
                self.hand_on(&mut st, id, Some(conn));
            }
        }
        let paint = first_paint(&st, id, req.history, req.size_control);
        let t = &st.reg.terminals[&id];
        let (cols, rows) = (t.cols, t.rows);
        let v = st.viewers.get_mut(&id).unwrap().last_mut().unwrap();
        v.repaint_pending = false;
        conn.with(|out| {
            out.open_paused(channel);
            if v.size_control {
                out.size_marker(channel, wire::SIZE_CONTROL, &v.size_notice(cols, rows));
            } else if v.resize_notifications {
                let size = [cols.to_le_bytes(), rows.to_le_bytes()].concat();
                out.repaint(channel, wire::RESIZE, &size);
            }
            out.data(channel, &paint);
        });
        crate::extras::viewers_changed(self, &mut st);
        Ok(channel)
    }

    /// A single runtime task owns image deadlines, including output from holder threads.
    pub async fn expire_image_answers(self: Arc<Self>) {
        loop {
            let next = {
                let mut st = self.lock();
                let now = tokio::time::Instant::now();
                let due: Vec<_> = st
                    .image_deadlines
                    .iter()
                    .filter(|(_, (_, at))| *at <= now)
                    .map(|(&id, &(wait, _))| (id, wait))
                    .collect();
                for (id, wait) in due {
                    st.image_deadlines.remove(&id);
                    let late = st.relays.get_mut(&id).map(|r| r.expire(wait)).unwrap_or_default();
                    let Some(gate) = st.gates.get_mut(&id) else { continue };
                    let late = gate.viewer(&late, false);
                    if let Some(link) = st.link(id) {
                        link.input(id, &late);
                    }
                }
                st.image_deadlines.values().map(|&(_, at)| at).min()
            };
            match next {
                Some(at) => tokio::select! {
                    _ = tokio::time::sleep_until(at) => {}
                    _ = self.image_due.notified() => {}
                },
                None => self.image_due.notified().await,
            }
        }
    }

    /// Program output: through the relay to the screen and every viewer,
    /// then whatever status or title it reported.
    pub fn output(self: &Arc<Self>, st: &mut State, id: u32, bytes: &[u8]) {
        self.resume_output(st, id, bytes, crate::runtime::now_ms());
        let clipboard = crate::extras::wanted(st, "clipboard");
        st.last_output.insert(id, Instant::now());
        *st.output_seq.entry(id).or_default() += 1;
        let mut terminal = st.reg.terminals.get_mut(&id);
        if let Some(t) = &mut terminal {
            // chunks that fit a u8 count: the compiler can then compare many bytes at once
            t.printed +=
                bytes.chunks(255).map(|c| c.iter().map(|b| u8::from(*b == b'\n')).sum::<u8>() as u64).sum::<u64>();
        }
        // While a read scrolls the app, its frames are ours alone: viewers get one repaint after.
        let scrolling = st.stitching.contains(&id);
        let instance = terminal.as_ref().and_then(|t| t.holder.as_ref());
        let State { screens, relays, viewers, holders, output_watch, gates, spare, .. } = st;
        let holder = holders.iter().find(|l| Some(&l.instance) == instance);
        let Some(screen) = screens.get_mut(&id) else { return };
        screen.watch_clipboard(clipboard);
        let relay = relays.entry(id).or_default();
        relay.win32_input = terminal.as_ref().is_some_and(|t| t.win32_input);
        relay.spare = std::mem::take(spare);
        let mut recovery_formats = [false; 2];
        for viewer in viewers.get(&id).into_iter().flatten().filter(|v| v.recovering) {
            recovery_formats[viewer.paint_slot()] = true;
        }
        let (out, recovered) = if recovery_formats.contains(&true) {
            relay.feed_to_ground(screen, bytes, recovery_formats)
        } else {
            (relay.feed(screen, bytes), None)
        };
        if let Some(watchers) = output_watch.get_mut(&id).filter(|_| !scrolling) {
            watchers.retain(|w| w.send(out.clone()).is_ok());
        }
        relay.expect_answers(viewers.get_mut(&id).into_iter().flatten().filter(|v| !v.observe).map(|v| &mut v.answers));
        let viewers_here = viewers.get(&id);
        let (replies, wait) = relay.take_replies(screen, answering(viewers_here), owns_size_reports(viewers_here));
        let replies = ordered_replies(gates.entry(id).or_default(), &replies);
        if let Some(link) = holder {
            link.input(id, &replies);
        }
        if let Some(wait) = wait {
            st.image_deadlines.insert(id, (wait, tokio::time::Instant::now() + image_answer_wait()));
            self.image_due.notify_one();
        }
        let reports = screen.take_status_reports();
        let title = screen.take_title_changed().then(|| screen.title());
        let full_screen = screen.alt_screen();
        // Before any repaint below, so it carries the mode this output just set.
        if let Some(t) = terminal.filter(|t| t.win32_input != relay.win32_input) {
            t.win32_input = relay.win32_input;
            self.save(st);
        }
        let recovered = recovered.map_or([None, None], |(at, paints)| {
            paints.map(|paint| {
                paint.map(|paint| {
                    let mut paint = paint_state(st, id, paint);
                    paint.extend_from_slice(&out[at..]);
                    paint
                })
            })
        });
        let mut behind = Vec::new();
        for (index, v) in st.viewers.get_mut(&id).into_iter().flatten().enumerate().filter(|_| !scrolling) {
            if v.repaint_pending {
                continue;
            }
            let bytes = if v.recovering {
                let Some(paint) = &recovered[v.paint_slot()] else { continue };
                v.recovering = false;
                paint
            } else {
                &out
            };
            v.conn.with(|ob| {
                if !ob.data(v.channel, bytes) {
                    behind.push(index);
                }
            });
        }
        if out.capacity() <= crate::holder_proto::REUSE {
            st.spare = out;
        }
        if !behind.is_empty() {
            let paints = recovery_paints(st, id, behind.iter().map(|&index| &st.viewers[&id][index]));
            let recovering = st.screens[&id].continuation().is_none();
            let t = &st.reg.terminals[&id];
            let viewers = st.viewers.get_mut(&id).expect("viewers with queued output");
            for index in behind {
                let v = &mut viewers[index];
                v.recovering = recovering;
                v.conn.with(|ob| {
                    v.recover_paint(ob, t.cols, t.rows, paints[v.paint_slot()].as_deref().unwrap());
                });
            }
        }
        if full_screen && let Some(t) = st.reg.terminals.get_mut(&id) {
            t.full_screen = true;
        }
        if !reports.is_empty() {
            self.report_status(st, id, &reports);
        }
        if let Some(title) = title {
            st.reg.terminals.get_mut(&id).expect("live terminal").title = title.clone();
            self.save_soon();
            self.emit(st, "title", id, serde_json::json!({"title": title}));
        }
        crate::extras::after_output(self, st, id);
    }

    /// Applies 7501 reports and tells subscribers what changed.
    pub fn report_status(&self, st: &mut State, id: u32, reports: &[ghostty_vt::StatusReport]) {
        let word = |st: &State| crate::status::state(&st.reg.terminals[&id]).map(String::from);
        let mut word_changed = false;
        for r in reports {
            let was = word(st);
            let t = st.reg.terminals.get_mut(&id).expect("live terminal");
            let change = crate::status::apply(t, r);
            if crate::status::state(t) != Some("blocked") {
                st.asked_by.remove(&id);
            } else if r.state == "blocked" {
                st.asked_by.insert(id, None);
            }
            self.status_changed(st, id, change);
            word_changed |= word(st) != was;
        }
        // Losing the holder too (a reboot) leaves no tail to replay: queue a new word,
        // and with it a turn or news, for immediate persistence. Messages and progress can wait.
        if word_changed { self.save(st) } else { self.save_soon() }
    }

    pub fn status_changed(&self, st: &mut State, id: u32, change: crate::status::Change) {
        let t = st.reg.terminals.get_mut(&id).expect("reported terminal");
        let first_task_finished = t.first_task_turn.is_some_and(|turn| {
            t.turn > turn
                || change.stuck
                || (change.root_report
                    && t.status.as_ref().is_some_and(|s| matches!(s.state.as_str(), "done" | "blocked" | "error")))
        });
        if first_task_finished {
            t.first_task_turn = None;
        }
        crate::extras::status_changed(self, st, id);
        let t = &st.reg.terminals[&id];
        let (status, records, turn, reported, status_ms) =
            (t.status.clone(), t.records.clone(), t.turn, t.reported, t.status_ms);
        if change.status {
            self.emit(
                st,
                "status",
                id,
                serde_json::json!({"status": status, "records": records, "reported": reported, "status_ms": status_ms}),
            );
        }
        if change.turn_ended {
            let state = status.map(|s| s.state);
            self.emit(st, "turn", id, serde_json::json!({"turn": turn, "state": state}));
        }
        if (change.turn_ended || change.stuck || first_task_finished) && st.reg.terminals[&id].is_live() {
            self.news(st, id);
        }
    }

    fn viewer<'a>(st: &'a mut State, conn: &Arc<Conn>, channel: u32) -> Option<(u32, usize, &'a mut Viewer)> {
        st.viewers.iter_mut().find_map(|(&id, vs)| {
            vs.iter_mut()
                .enumerate()
                .find(|(_, v)| Arc::ptr_eq(&v.conn, conn) && v.channel == channel)
                .map(|(index, v)| (id, index, v))
        })
    }

    /// Typing, resizing or focusing makes a viewer the one whose size and colors count.
    fn touch(&self, st: &mut State, conn: &Arc<Conn>, channel: u32, f: impl FnOnce(&mut Viewer)) -> Option<u32> {
        let (id, index, v) = Self::viewer(st, conn, channel)?;
        if v.observe {
            return None;
        }
        f(v);
        v.given = false;
        self.apply_size(st, id, index);
        Some(id)
    }

    pub fn viewer_input(&self, conn: &Arc<Conn>, channel: u32, bytes: &[u8], automatic: bool) {
        let mut st = self.lock();
        let Some((id, index, viewer)) = Self::viewer(&mut st, conn, channel) else { return };
        if viewer.observe || bytes.is_empty() {
            return;
        }
        let negotiated = viewer.size_control;
        let (bytes, answered) = if automatic {
            let filtered;
            let bytes = if negotiated || owns_size_reports(st.viewers.get(&id)) {
                filtered = crate::relay::without_resize_reports(bytes);
                &filtered[..]
            } else {
                bytes
            };
            if bytes.is_empty() {
                return;
            }
            st.viewers.get_mut(&id).unwrap()[index].answers.input(bytes, true)
        } else {
            viewer.given = false;
            let input = viewer.answers.input(bytes, false);
            self.apply_size(&mut st, id, index);
            input
        };
        let mut now = Vec::new();
        let mut from = 0;
        let viewer = Some((conn, channel));
        // Insert at the complete answer, before any trailing unfinished APC.
        // Queue both through the gate so expiry cannot overtake them.
        for (end, query) in answered {
            now.extend(st.gates.entry(id).or_default().image_answer(&bytes[from..end], !automatic, viewer));
            let waited = st.relays.get_mut(&id).map(|r| r.answered(&[(end, query)])).unwrap_or_default();
            now.extend(st.gates.entry(id).or_default().viewer(&waited, false));
            from = end;
        }
        now.extend(st.gates.entry(id).or_default().viewer_from(&bytes[from..], !automatic, viewer));
        if let Some(link) = st.link(id) {
            link.input(id, &now);
        }
    }

    pub fn viewer_resize(&self, conn: &Arc<Conn>, channel: u32, cols: u16, rows: u16) {
        if cols > 0 && rows > 0 {
            self.touch(&mut self.lock(), conn, channel, |v| v.size = (cols, rows));
        }
    }

    pub(crate) fn viewer_facts(&self, conn: &Arc<Conn>, channel: u32, facts: Facts) {
        let mut st = self.lock();
        let Some((id, index, v)) = Self::viewer(&mut st, conn, channel) else { return };
        let Facts { display, size } = facts;
        v.display.fg = display.fg.or(v.display.fg.take());
        v.display.bg = display.bg.or(v.display.bg.take());
        v.display.cursor = display.cursor.or(v.display.cursor.take());
        v.display.cell = display.cell.or(v.display.cell);
        if v.size_control
            && let Some(size) = size.filter(|s| s.cols > 0 && s.rows > 0)
        {
            v.size = (size.cols, size.rows);
        }
        if v.leads {
            self.apply_size(&mut st, id, index);
        }
    }

    /// Focus changes count as activity, and reach programs that asked for them.
    pub fn viewer_focus(&self, conn: &Arc<Conn>, channel: u32, focused: bool) {
        let mut st = self.lock();
        let id = if focused {
            self.touch(&mut st, conn, channel, |_| {})
        } else {
            Self::viewer(&mut st, conn, channel).filter(|(_, _, v)| !v.observe).map(|(id, _, _)| id)
        };
        if let Some(id) = id
            && st.screens.get(&id).is_some_and(|s| s.dec_mode(1004))
            && let Some(link) = st.link(id)
        {
            link.input(id, if focused { b"\x1b[I" } else { b"\x1b[O" });
        }
    }

    /// Whether the last leader has had time to come back. One that comes back itself (`by`) need not wait.
    fn returns_over(&self, st: &State, id: u32, by: Option<&Arc<Conn>>) -> bool {
        match st.vacant.get(&id) {
            Some((at, Some(left))) => {
                at.elapsed() >= REDRAW || by.is_some_and(|conn| std::ptr::eq(left.as_ptr(), Arc::as_ptr(conn)))
            }
            Some((at, None)) => at.elapsed() >= RETURN,
            None => self.started.elapsed() >= RETURN,
        }
    }

    /// With no leader, one is chosen: the newest view of the client that just opened or closed one (`by`),
    /// as it draws a view again at a new size, else the viewer that led last, else the only one there is.
    fn hand_on(&self, st: &mut State, id: u32, by: Option<&Arc<Conn>>) {
        let viewers = st.viewers.get(&id).map(Vec::as_slice).unwrap_or_default();
        if viewers.iter().any(|v| v.leads) {
            return;
        }
        let sized = || viewers.iter().enumerate().filter(|(_, v)| v.can_lead());
        let next = by
            .and_then(|conn| sized().rfind(|(_, v)| Arc::ptr_eq(&v.conn, conn)))
            .or_else(|| sized().filter(|(_, v)| v.led.is_some()).max_by_key(|(_, v)| v.led))
            .or_else(|| sized().next().filter(|_| sized().count() == 1));
        if let Some(index) = next.map(|(index, _)| index) {
            self.apply_size(st, id, index);
            st.viewers.get_mut(&id).expect("has a leader")[index].given = true;
        }
    }

    /// Terminals whose leader is gone for good, looked at with the foreground.
    pub(crate) fn fill_vacant(&self, st: &mut State, id: u32) {
        if self.returns_over(st, id, None) {
            self.hand_on(st, id, None);
        }
    }

    /// A viewer left (`channel` = None: the whole connection went away).
    pub fn detach(&self, conn: &Arc<Conn>, channel: Option<u32>) {
        let mut st = self.lock();
        self.unsubscribe(&mut st, conn, channel);
        let mut touched = Vec::new();
        let mut vacated = Vec::new();
        let leaves = |v: &Viewer| Arc::ptr_eq(&v.conn, conn) && channel.is_none_or(|c| c == v.channel);
        let held: Vec<u32> = st.size_holds.keys().copied().collect();
        for id in held {
            if st.viewers.get(&id).into_iter().flatten().any(|v| v.leads && leaves(v)) {
                self.apply_held(&mut st, id);
            }
        }
        for (id, vs) in st.viewers.iter_mut() {
            let mut answering_left = false;
            vs.retain(|v| {
                let leaves = leaves(v);
                if leaves && v.leads {
                    vacated.push(*id);
                }
                answering_left |= leaves && !v.observe;
                !leaves
            });
            if answering_left {
                touched.push(*id);
            }
        }
        st.viewers.retain(|_, vs| !vs.is_empty());
        for id in vacated {
            st.vacant.insert(id, (Instant::now(), channel.map(|_| Arc::downgrade(conn))));
            // another client waits, as this one may be drawing the view again
            if st.viewers.get(&id).into_iter().flatten().any(|v| v.can_lead() && Arc::ptr_eq(&v.conn, conn)) {
                self.hand_on(&mut st, id, Some(conn));
            }
        }
        crate::extras::viewers_changed(self, &mut st);
        for id in touched {
            self.answer_display_change(&mut st, id, false);
        }
    }

    /// Apply the claiming viewer's grid and display facts.
    fn apply_size(&self, st: &mut State, id: u32, leader: usize) {
        let held = st.size_holds.get(&id).is_some_and(|&until| tokio::time::Instant::now() < until);
        let Some(screen) = st.screens.get_mut(&id) else { return };
        let viewers = st.viewers.get_mut(&id).expect("claiming viewer is attached");
        let (cols, rows) = viewers[leader].size;
        // Invalid requested dimensions must not change the actual grid.
        let valid_size = cols > 0 && rows > 0;
        let (cols, rows) = if valid_size && !held { (cols, rows) } else { screen.size() };
        let resized = screen.size() != (cols, rows);
        let old_cell = screen.cell_size();
        let mut display = viewers[leader].display.clone();
        // a cell of the new size with the old grid is a window that never was
        display.cell = display.cell.filter(|_| !held);
        display.apply(screen);
        let cell_changed = old_cell != screen.cell_size();
        if resized {
            screen.resize(cols, rows);
        }
        let relay = st.relays.entry(id).or_default();
        let negotiated = viewers[leader].size_control;
        let report_geometry = negotiated && (resized || cell_changed || relay.geometry_owed);
        if !negotiated {
            relay.geometry_owed = false;
        }
        for (i, v) in viewers.iter_mut().enumerate() {
            let leads = leader == i;
            let changed = v.leads != leads;
            v.leads = leads;
            if leads {
                v.led = Some(Instant::now());
            }
            if v.size_control {
                if resized || changed {
                    v.conn.with(|out| out.size_marker(v.channel, wire::SIZE_CONTROL, &v.size_notice(cols, rows)));
                }
            } else if v.resize_notifications && resized {
                let size = [cols.to_le_bytes(), rows.to_le_bytes()].concat();
                v.repaint_pending = true;
                v.conn.repaints.store(true, Ordering::SeqCst);
                v.conn.with(|out| out.repaint(v.channel, wire::RESIZE, &size));
            }
        }
        let rec = st.reg.terminals.get_mut(&id).expect("live terminal");
        let first_size = valid_size && !rec.sized;
        if valid_size {
            rec.sized = true;
        }
        if resized {
            rec.cols = cols;
            rec.rows = rows;
            if let Some(link) = st.link(id) {
                link.send(&proto::json_frame(proto::RESIZE, id, &proto::Size { cols, rows }));
            }
            if !first_size {
                self.save_soon();
            }
            self.emit(st, "size", id, serde_json::json!({"cols": cols, "rows": rows}));
        }
        if first_size {
            self.save(st);
        }
        self.answer_display_change(st, id, report_geometry);
    }

    /// Sized terminals keep their grid until `ms` have passed, then take their leader's latest size.
    pub(crate) fn hold_sizes(self: &Arc<Self>, ms: u32) -> usize {
        let until = tokio::time::Instant::now() + std::time::Duration::from_millis(ms.into());
        let mut st = self.lock();
        let State { viewers, reg, size_holds, .. } = &mut *st;
        let ids: Vec<u32> = viewers
            .iter()
            .filter(|(id, vs)| vs.iter().any(|v| v.leads) && reg.terminals.get(id).is_some_and(|t| t.sized))
            .map(|(&id, _)| id)
            .collect();
        size_holds.extend(ids.iter().map(|&id| (id, until)));
        drop(st);
        let (held, core) = (ids.len(), self.clone());
        tokio::spawn(async move {
            tokio::time::sleep_until(until).await;
            let mut st = core.lock();
            for id in ids {
                // a later hold has its own end
                if st.size_holds.get(&id) != Some(&until) {
                    continue;
                }
                core.apply_held(&mut st, id);
                st.size_holds.remove(&id);
            }
        });
        held
    }

    /// The leader's latest size now, whatever is left of a hold.
    fn apply_held(&self, st: &mut State, id: u32) {
        let hold = st.size_holds.remove(&id);
        if let Some(leader) = st.viewers.get(&id).and_then(|vs| vs.iter().position(|v| v.leads)) {
            self.apply_size(st, id, leader);
        }
        st.size_holds.extend(hold.map(|until| (id, until)));
    }

    /// Before this core ends: the next one knows only the grid.
    pub(crate) fn end_holds(&self) {
        let mut st = self.lock();
        for id in st.size_holds.keys().copied().collect::<Vec<_>>() {
            self.apply_held(&mut st, id);
            st.size_holds.remove(&id);
        }
    }

    /// Writes the core's own bytes (never a program's) to the screen and every viewer.
    pub(crate) fn inject(&self, st: &mut State, id: u32, bytes: &[u8]) -> Result<(), RpcError> {
        let screen = st.screens.get_mut(&id).expect("live terminal has a screen");
        if screen.continuation().is_none_or(|half| !half.is_empty()) {
            return Err(RpcError::new("conflict", "the program is in the middle of a sequence", "try again"));
        }
        screen.write(bytes);
        screen.take_signals();
        let title = screen.take_title_changed().then(|| screen.title());
        let mut behind = Vec::new();
        for (index, v) in st.viewers.get_mut(&id).into_iter().flatten().enumerate() {
            v.conn.with(|out| {
                if !v.recovering && !v.repaint_pending && !out.data(v.channel, bytes) {
                    behind.push(index);
                }
            });
        }
        if !behind.is_empty() {
            let paints = recovery_paints(st, id, behind.iter().map(|&index| &st.viewers[&id][index]));
            let t = &st.reg.terminals[&id];
            let viewers = st.viewers.get_mut(&id).expect("viewers with queued output");
            for index in behind {
                let v = &viewers[index];
                v.conn.with(|out| v.recover_paint(out, t.cols, t.rows, paints[v.paint_slot()].as_deref().unwrap()));
            }
        }
        if let Some(title) = title {
            st.reg.terminals.get_mut(&id).expect("live terminal").title = title.clone();
            self.save_soon();
            self.emit(st, "title", id, serde_json::json!({"title": title}));
        }
        Ok(())
    }

    /// `terminal.resize`: only while no viewer is setting the size.
    pub(crate) fn resize_unviewed(&self, st: &mut State, id: u32, cols: u16, rows: u16) -> Result<(), RpcError> {
        if st.viewers.get(&id).into_iter().flatten().any(|v| v.leads) {
            return Err(RpcError::new(
                "conflict",
                format!("{} is sized by a viewer", crate::terminals::address(id)),
                "resize that viewer, or detach it first",
            ));
        }
        let screen = st.screens.get_mut(&id).expect("live terminal has a screen");
        let resized = screen.size() != (cols, rows);
        if resized {
            screen.resize(cols, rows);
        }
        for v in st.viewers.get_mut(&id).into_iter().flatten().filter(|_| resized) {
            if v.size_control {
                v.conn.with(|out| out.size_marker(v.channel, wire::SIZE_CONTROL, &v.size_notice(cols, rows)));
            } else if v.resize_notifications {
                v.repaint_pending = true;
                v.conn.repaints.store(true, Ordering::SeqCst);
                v.conn.with(|out| {
                    out.repaint(v.channel, wire::RESIZE, &[cols.to_le_bytes(), rows.to_le_bytes()].concat())
                });
            }
        }
        let rec = st.reg.terminals.get_mut(&id).expect("live terminal");
        rec.sized = true;
        if resized {
            (rec.cols, rec.rows) = (cols, rows);
            if let Some(link) = st.link(id) {
                link.send(&proto::json_frame(proto::RESIZE, id, &proto::Size { cols, rows }));
            }
            self.save_soon();
            self.emit(st, "size", id, serde_json::json!({"cols": cols, "rows": rows}));
            self.answer_display_change(st, id, true);
        }
        Ok(())
    }

    /// Serialize only the latest grid, when a viewer has credit to receive it.
    pub fn prepare_repaints(&self, conn: &Arc<Conn>) {
        // Most wakes have nothing to repaint: they must not wait while output is parsed.
        if !conn.repaints.load(Ordering::SeqCst) {
            return;
        }
        let mut st = self.lock();
        let ids: Vec<u32> = st.viewers.keys().copied().collect();
        for id in ids {
            self.queue_resize_paints(&mut st, id, Some(conn));
        }
        // Still set for a viewer without credit: its paint goes when credit wakes the writer.
        let waiting = st.viewers.values().flatten().any(|v| v.repaint_pending && Arc::ptr_eq(&v.conn, conn));
        conn.repaints.store(waiting, Ordering::SeqCst);
    }

    /// On exit there will be no later writer pass over this screen.
    pub(crate) fn queue_resize_paints(&self, st: &mut State, id: u32, conn: Option<&Arc<Conn>>) {
        let ready = |v: &Viewer| {
            v.repaint_pending && conn.is_none_or(|conn| Arc::ptr_eq(&v.conn, conn) && conn.outbox().can_send(v.channel))
        };
        if !st.viewers.get(&id).into_iter().flatten().any(ready) {
            return;
        }
        let paint = first_paint(st, id, 0, false);
        let recovering = st.screens[&id].continuation().is_none();
        for v in st.viewers.get_mut(&id).into_iter().flatten().filter(|v| ready(v)) {
            v.conn.with(|out| {
                out.data(v.channel, &paint);
            });
            v.repaint_pending = false;
            v.recovering = recovering;
        }
    }

    fn answer_display_change(&self, st: &mut State, id: u32, report_geometry: bool) {
        let answering = answering(st.viewers.get(&id));
        let State { screens, relays, gates, .. } = st;
        let Some(screen) = screens.get_mut(&id) else { return };
        let relay = relays.entry(id).or_default();
        let gate = gates.entry(id).or_default();
        // When the last viewer leaves, release the replies that were already waiting together.
        let mut now = if answering { Vec::new() } else { gate.viewer(&relay.end_wait(), false) };
        // Display changes can notify an idle program, even without a resize or output.
        // In order behind a viewer's image answer; only output begins a wait.
        let (mut replies, _) = relay.take_replies(screen, answering, false);
        if report_geometry && screen.dec_mode(2048) {
            relay.geometry_owed = false;
            let (cols, rows) = screen.size();
            let (width, height) = screen.cell_size();
            let width = width.saturating_mul(cols.into());
            let height = height.saturating_mul(rows.into());
            replies.extend(format!("\x1b[48;{rows};{cols};{height};{width}t").as_bytes());
        }
        now.extend(ordered_replies(gate, &replies));
        if let Some(link) = st.link(id) {
            link.input(id, &now);
        }
    }
}

/// Keep DA1 and image-related status replies behind queued viewer answers.
fn ordered_replies(gate: &mut crate::input::Gate, replies: &[u8]) -> Vec<u8> {
    let marker_len = if gate.has_queued_image_answer() { crate::relay::end_marker_len } else { crate::relay::da1_len };
    let mut now = Vec::with_capacity(replies.len());
    let mut i = 0;
    while i < replies.len() {
        if let Some(n) = marker_len(&replies[i..]) {
            now.extend(gate.viewer(&replies[i..i + n], false));
            i += n;
        } else {
            now.push(replies[i]);
            i += 1;
        }
    }
    now
}

fn owns_size_reports(viewers: Option<&Vec<Viewer>>) -> bool {
    // A follower's local grid can differ from the applied grid.
    viewers.is_some_and(|vs| match vs.iter().find(|v| v.leads) {
        Some(leader) => leader.size_control,
        None => vs.iter().any(|v| !v.observe),
    })
}

/// Whether a viewer could answer an image: observers' replies never reach the program.
fn answering(viewers: Option<&Vec<Viewer>>) -> bool {
    viewers.is_some_and(|vs| vs.iter().any(|v| !v.observe))
}

pub(crate) fn recovery_paints<'a>(st: &State, id: u32, viewers: impl Iterator<Item = &'a Viewer>) -> RecoveryPaints {
    let mut paints = [None, None];
    for viewer in viewers {
        paints[viewer.paint_slot()].get_or_insert_with(|| first_paint(st, id, 0, viewer.size_control));
    }
    paints
}

/// The screen, then the latest 7501 report of every record and whether the
/// program wants win32 key events (both pass through to viewers, so a new one
/// must see them too; a viewer repainted after falling behind gets the mode
/// either way).
fn first_paint(st: &State, id: u32, history: usize, size_control: bool) -> Vec<u8> {
    #[cfg(test)]
    tests::PAINTS.with(|n| n.set(n.get() + 1));
    let screen = &st.screens[&id];
    let mut paint = paint_state(st, id, screen.paint_with_reflow(history, size_control));
    if let Some(continuation) = screen.continuation() {
        paint.extend(continuation);
    }
    paint
}

fn paint_state(st: &State, id: u32, screen: Vec<u8>) -> Vec<u8> {
    // A backlog may have ended in any parser state, not at an escape boundary.
    let mut paint = vec![0x18];
    paint.extend(screen);
    let t = &st.reg.terminals[&id];
    paint.extend(if t.win32_input { b"\x1b[?9001h" } else { b"\x1b[?9001l" });
    let root = t.status.iter().map(|s| ("", s));
    for (rid, status) in root.chain(t.records.iter().map(|(k, s)| (k.as_str(), s))) {
        paint.extend(status.encode(rid).as_bytes());
    }
    paint
}
