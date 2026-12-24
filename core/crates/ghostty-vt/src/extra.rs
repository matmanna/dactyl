//! What dactyl-core asks of libghostty-vt beyond herdr-core: signals a program
//! sends (bell, OSC 9/777, OSC 9;4, clipboard writes), styled exports and modes.

use super::*;

const MAX_PENDING: usize = 64;
const MAX_TITLE: usize = 256;
const MAX_BODY: usize = 4 * 1024;
/// A bigger clipboard write is reported by size alone.
pub const MAX_CLIPBOARD_TEXT: usize = 64 * 1024;

const OPT_BELL: i32 = 2;
const OPT_CLIPBOARD_WRITE: i32 = 26;
const OPT_DESKTOP_NOTIFICATION: i32 = 29;
const OPT_PROGRESS_REPORT: i32 = 30;
const FORMAT_HTML: i32 = 2;

#[derive(Clone, Debug, PartialEq)]
pub enum Signal {
    Bell,
    Notification { title: String, body: String },
    Progress { state: &'static str, progress: Option<u8> },
    Clipboard { location: &'static str, text: Option<String>, bytes: usize },
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Export {
    Text,
    Vt,
    Html,
}

/// The DEC private modes a program can turn on, by number.
const MODES: &[(u16, &str)] = &[
    (1, "cursor_keys"),
    (6, "origin"),
    (7, "wraparound"),
    (9, "mouse_x10"),
    (25, "cursor_visible"),
    (66, "keypad_application"),
    (1000, "mouse_normal"),
    (1002, "mouse_button"),
    (1003, "mouse_any"),
    (1004, "focus_events"),
    (1006, "mouse_sgr"),
    (1007, "alternate_scroll"),
    (1049, "alternate_screen"),
    (2004, "bracketed_paste"),
    (2026, "synchronized_output"),
    (2027, "grapheme_cluster"),
    (2031, "color_scheme_reports"),
    (2048, "in_band_resize"),
];

#[repr(C)]
struct Notification {
    size: usize,
    title: ffi::Str,
    body: ffi::Str,
}

#[repr(C)]
struct Progress {
    size: usize,
    state: i32,
    progress: i8,
}

#[repr(C)]
struct Content {
    mime: ffi::Str,
    data: ffi::Str,
}

#[repr(C)]
struct WriteReply {
    size: usize,
    result: i32,
    remember: bool,
}

#[repr(C)]
struct ClipboardWrite {
    size: usize,
    location: i32,
    contents: *const Content,
    contents_len: usize,
    name: ffi::Str,
    granted: bool,
    can_remember: bool,
    ctx: *const c_void,
    reply: extern "C" fn(*const ClipboardWrite, *const WriteReply),
}

fn bytes(s: &ffi::Str) -> &[u8] {
    if s.ptr.is_null() {
        return &[];
    }
    unsafe { std::slice::from_raw_parts(s.ptr, s.len) }
}

fn clipped(s: &ffi::Str, max: usize) -> String {
    let all = bytes(s);
    String::from_utf8_lossy(&all[..all.len().min(max)]).into_owned()
}

fn push(ud: *mut c_void, signal: Signal) {
    let hooks = unsafe { &mut *ud.cast::<Hooks>() };
    if hooks.signals.len() < MAX_PENDING {
        hooks.signals.push(signal);
    }
}

extern "C" fn on_bell(_: ffi::Terminal, ud: *mut c_void) {
    push(ud, Signal::Bell);
}

extern "C" fn on_notification(_: ffi::Terminal, ud: *mut c_void, n: *const Notification) {
    let n = unsafe { &*n };
    push(ud, Signal::Notification { title: clipped(&n.title, MAX_TITLE), body: clipped(&n.body, MAX_BODY) });
}

extern "C" fn on_progress(_: ffi::Terminal, ud: *mut c_void, p: *const Progress) {
    let p = unsafe { &*p };
    let states = ["remove", "set", "error", "indeterminate", "pause"];
    let Some(state) = states.get(p.state as usize) else { return };
    push(ud, Signal::Progress { state, progress: u8::try_from(p.progress).ok() });
}

extern "C" fn on_clipboard(_: ffi::Terminal, ud: *mut c_void, w: *const ClipboardWrite) {
    let write = unsafe { &*w };
    let contents = if write.contents.is_null() {
        &[][..]
    } else {
        unsafe { std::slice::from_raw_parts(write.contents, write.contents_len) }
    };
    let text = contents.iter().find(|c| bytes(&c.mime).starts_with(b"text/plain"));
    if let Some(content) = text {
        let data = bytes(&content.data);
        let location = ["clipboard", "selection", "primary"].get(write.location as usize).unwrap_or(&"clipboard");
        let text = (data.len() <= MAX_CLIPBOARD_TEXT).then(|| String::from_utf8_lossy(data).into_owned());
        push(ud, Signal::Clipboard { location, text, bytes: data.len() });
    }
    // The core has no clipboard: the program is told the same as without this callback.
    let reply = WriteReply { size: size_of::<WriteReply>(), result: 2, remember: false };
    (write.reply)(w, &reply);
}

impl Terminal {
    pub(super) fn set_signal_hooks(&self) {
        unsafe {
            let set = |opt, value: *const c_void| ffi::ghostty_terminal_set(self.raw, opt, value);
            set(OPT_BELL, on_bell as *const c_void);
            set(OPT_DESKTOP_NOTIFICATION, on_notification as *const c_void);
            set(OPT_PROGRESS_REPORT, on_progress as *const c_void);
        }
    }

    /// Clipboard writes are read only while someone asked for them.
    pub fn watch_clipboard(&mut self, watch: bool) {
        let callback = if watch { on_clipboard as *const c_void } else { ptr::null() };
        unsafe { ffi::ghostty_terminal_set(self.raw, OPT_CLIPBOARD_WRITE, callback) };
    }

    pub fn take_signals(&mut self) -> Vec<Signal> {
        std::mem::take(&mut self.hooks.signals)
    }

    /// Up to `history` scrollback rows and the screen. `unwrap` joins soft-wrapped lines.
    pub fn export(&self, format: Export, history: usize, unwrap: bool) -> Vec<u8> {
        let (cols, rows) = self.size();
        let last = (cols.saturating_sub(1), rows.saturating_sub(1) as u32);
        let available = self.history_rows();
        let from = available.saturating_sub(u32::try_from(history).unwrap_or(u32::MAX));
        let start = if from < available {
            self.grid_ref(ffi::POINT_HISTORY, 0, from)
        } else {
            self.grid_ref(ffi::POINT_ACTIVE, 0, 0)
        };
        let Some((start, end)) = start.zip(self.grid_ref(ffi::POINT_ACTIVE, last.0, last.1)) else {
            return Vec::new();
        };
        let selection = ffi::Selection { size: size_of::<ffi::Selection>(), start, end, rectangle: false };
        let emit = match format {
            Export::Text => ffi::FORMAT_PLAIN,
            Export::Vt => ffi::FORMAT_VT,
            Export::Html => FORMAT_HTML,
        };
        self.format_with(emit, Some(&selection), false, unwrap)
    }

    /// Each known DEC private mode and whether it is on.
    pub fn modes(&self) -> Vec<(u16, &'static str, bool)> {
        MODES.iter().map(|&(mode, name)| (mode, name, self.dec_mode(mode))).collect()
    }
}

impl Terminal {
    /// The cursor's column and row on the screen, from 0.
    pub fn cursor(&self) -> (u16, u16) {
        let (mut x, mut y) = (0u16, 0u16);
        unsafe {
            ffi::ghostty_terminal_get(self.raw, 3, (&raw mut x).cast());
            ffi::ghostty_terminal_get(self.raw, 4, (&raw mut y).cast());
        }
        (x, y)
    }
}
