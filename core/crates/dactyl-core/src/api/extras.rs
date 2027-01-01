//! Methods herdr-core does not have, and `terminal.read`'s other formats.

use super::{Ctx, FINISHED_LINES, from_afar, record, resolve};
use crate::input::{Gate, KEY_GAP, PASTE_GAP, Step, paste};
use crate::rpc::RpcError;
use crate::runtime::{Core, State};
use crate::terminals::Terminal;
use ghostty_vt::{Export, Terminal as Screen};
use schemars::JsonSchema;
use serde::{Deserialize, Serialize};

const MAX_PARTS: usize = 1024;
const MAX_INPUT: usize = 1024 * 1024;
const MAX_EXPORT: usize = 8 * 1024 * 1024;
const MAX_SIDE: u16 = 1000;

#[derive(Clone, Copy, Serialize, Deserialize, JsonSchema, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum KeyAction {
    Press,
    Release,
    Repeat,
}

/// One of `text`, `paste` or `key`.
#[derive(Serialize, Deserialize, JsonSchema, Default)]
pub struct WritePart {
    /// Sent exactly as it is, as if typed.
    pub text: Option<String>,
    /// Pasted: bracketed when the program asked for that.
    pub paste: Option<String>,
    /// A key name, as for terminal.keys.
    pub key: Option<String>,
    /// With `key`: press (default), release or repeat.
    pub action: Option<KeyAction>,
}

#[derive(Serialize, Deserialize, JsonSchema)]
pub struct WriteParams {
    /// The terminal: `t7`, a name, or `machine/t7`.
    pub terminal: String,
    /// Delivered in order, at most 1024 parts and 1 MiB of text.
    pub parts: Vec<WritePart>,
    /// Type text even if the program is blocked (it may answer its dialog).
    #[serde(default)]
    pub force: bool,
    pub caller: Option<String>,
}

#[derive(Serialize, JsonSchema)]
pub struct Mode {
    /// The DEC private mode number.
    pub mode: u16,
    pub name: String,
    pub on: bool,
}

#[derive(Serialize, JsonSchema)]
pub struct ModesResult {
    pub cols: u16,
    pub rows: u16,
    pub cell_width_px: u32,
    pub cell_height_px: u32,
    pub alt_screen: bool,
    /// The folder the program last reported (OSC 7), as it wrote it.
    pub pwd: Option<String>,
    pub modes: Vec<Mode>,
}

#[derive(Serialize, Deserialize, JsonSchema)]
pub struct ClearParams {
    /// The terminal: `t7`, a name, or `machine/t7`.
    pub terminal: String,
    /// Even if the program is blocked (it hides its dialog).
    #[serde(default)]
    pub force: bool,
}

#[derive(Serialize, Deserialize, JsonSchema)]
pub struct ResizeParams {
    /// The terminal: `t7`, a name, or `machine/t7`.
    pub terminal: String,
    /// 1 to 1000.
    pub cols: u16,
    /// 1 to 1000.
    pub rows: u16,
}

#[derive(Serialize, Deserialize, JsonSchema)]
pub struct ThemeParams {
    /// The terminal: `t7`, a name, or `machine/t7`.
    pub terminal: String,
    /// `#rrggbb`.
    pub foreground: Option<String>,
    /// `#rrggbb`.
    pub background: Option<String>,
    /// `#rrggbb`.
    pub cursor: Option<String>,
}

#[derive(Serialize, Deserialize, JsonSchema, clap::Args)]
pub struct HoldSizeParams {
    /// 1 to 1000. A later hold replaces the time that is left.
    #[arg(long, value_name = "MS")]
    pub ms: u32,
}

#[derive(Serialize, JsonSchema)]
pub struct HoldSizeResult {
    /// How many terminals keep their grid.
    pub held: usize,
}

#[derive(Serialize, JsonSchema)]
pub struct ScreenResult {
    pub cols: u16,
    pub rows: u16,
}

#[derive(Serialize, JsonSchema)]
pub struct ResumeRecord {
    /// The command the program reported; null when it looked like it held a secret.
    pub command: Option<Vec<String>>,
    pub cwd: Option<String>,
    pub withheld: bool,
}

#[derive(Serialize, JsonSchema)]
pub struct ResumeRecordsResult {
    pub records: Vec<ResumeRecord>,
}

#[derive(Serialize, JsonSchema)]
pub struct AttachedTerminal {
    pub terminal: String,
    pub observe: bool,
    /// It sets the terminal's size.
    pub leads: bool,
}

#[derive(Serialize, JsonSchema)]
pub struct ViewerClient {
    /// `c3`: one connection, for as long as it stays attached to something.
    pub client: String,
    pub since_ms: u64,
    pub terminals: Vec<AttachedTerminal>,
}

#[derive(Serialize, JsonSchema)]
pub struct ViewerListResult {
    pub clients: Vec<ViewerClient>,
}

#[derive(Clone, Copy, Serialize, Deserialize, JsonSchema, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum ReadFormat {
    Text,
    Vt,
    Html,
}

fn finished(id: u32) -> RpcError {
    let address = crate::terminals::address(id);
    RpcError::new("finished", format!("{address} has finished"), format!("dcore read {address}"))
}

fn local(core: Ctx<'_>) -> Result<(), RpcError> {
    if from_afar(core) { Err(RpcError::new("denied", "this is only answered on this machine", "")) } else { Ok(()) }
}

pub(super) async fn terminal_write(core: Ctx<'_>, p: WriteParams) -> Result<super::KeysResult, RpcError> {
    let mut size = 0;
    for part in &p.parts {
        let given = [&part.text, &part.paste, &part.key].iter().filter(|x| x.is_some()).count();
        if given != 1 || (part.action.is_some() && part.key.is_none()) {
            return Err(RpcError::invalid_params("a part is one of text, paste or key; action goes with key"));
        }
        size += [&part.text, &part.paste, &part.key].iter().filter_map(|x| x.as_ref()).map(String::len).sum::<usize>();
    }
    if p.parts.len() > MAX_PARTS || size > MAX_INPUT {
        return Err(RpcError::invalid_params("at most 1024 parts and 1 MiB of text"));
    }
    let id = resolve(core, &p.terminal)?;
    let (status, turn) = core.write_parts(id, &p.parts, p.force).await?;
    core.saw(p.caller.as_deref(), id);
    core.flush_observed().await?;
    Ok(super::KeysResult { status, turn })
}

impl Core {
    async fn write_parts(&self, id: u32, parts: &[WritePart], force: bool) -> Result<(Option<String>, u64), RpcError> {
        if let Some(t) = self.lock().reg.terminals.get(&id) {
            t.check_program()?;
        }
        // Text is a message, held back as terminal.send is; keys alone go as terminal.keys does.
        let text = parts.iter().any(|part| part.key.is_none());
        if text {
            self.settle(id).await?;
        }
        self.type_in(id, crate::input::quiet(), text, |st, t| {
            let word = crate::status::state(t).map(String::from);
            if text && !force && word.as_deref() == Some("blocked") {
                return Err(RpcError::new(
                    "blocked",
                    format!("{} is blocked", crate::terminals::address(id)),
                    "typing would answer its dialog; read its screen first, or set force",
                ));
            }
            let screen = st.screens.get(&id).expect("live terminal has a screen");
            let mut steps = Vec::new();
            for (i, part) in parts.iter().enumerate() {
                if let Some(text) = &part.text {
                    steps.push(Step::Write(text.clone().into_bytes()));
                } else if let Some(text) = &part.paste {
                    steps.push(Step::Write(paste(screen.dec_mode(2004), text)));
                    if i + 1 < parts.len() {
                        steps.push(Step::Pause(t.paste_gap_ms.map_or(PASTE_GAP, std::time::Duration::from_millis)));
                    }
                } else if let Some(key) = &part.key {
                    let action = match part.action.unwrap_or(KeyAction::Press) {
                        KeyAction::Release => 0,
                        KeyAction::Press => 1,
                        KeyAction::Repeat => 2,
                    };
                    let bytes = crate::keys::encode_action(screen, key, action)?;
                    steps.push(if Gate::ends_draft(&bytes) { Step::EndDraft(bytes) } else { Step::Write(bytes) });
                    steps.push(Step::Pause(KEY_GAP));
                }
            }
            Ok(((word, t.turn), steps))
        })
        .await
    }
}

fn live(st: &State, id: u32) -> Result<(&Terminal, &Screen), RpcError> {
    let t = st.reg.terminals.get(&id).filter(|t| t.is_live()).ok_or_else(|| finished(id))?;
    t.check_program()?;
    Ok((t, st.screens.get(&id).ok_or_else(|| finished(id))?))
}

pub(super) async fn terminal_modes(core: Ctx<'_>, p: super::TerminalParams) -> Result<ModesResult, RpcError> {
    let id = resolve(core, &p.terminal)?;
    let st = core.lock();
    let (_, screen) = live(&st, id)?;
    let (cols, rows) = screen.size();
    let (cell_width_px, cell_height_px) = screen.cell_size();
    Ok(ModesResult {
        cols,
        rows,
        cell_width_px,
        cell_height_px,
        alt_screen: screen.alt_screen(),
        pwd: screen.reported_pwd().map(String::from),
        modes: screen.modes().into_iter().map(|(mode, name, on)| Mode { mode, name: name.into(), on }).collect(),
    })
}

fn not_blocked(t: &Terminal, force: bool) -> Result<(), RpcError> {
    if force || crate::status::state(t) != Some("blocked") {
        return Ok(());
    }
    Err(RpcError::new(
        "blocked",
        format!("{} is blocked", t.address),
        "this would hide its dialog; read its screen first, or set force",
    ))
}

fn size_of_terminal(core: Ctx<'_>, id: u32) -> Result<ScreenResult, RpcError> {
    let t = record(core, id)?;
    Ok(ScreenResult { cols: t.cols, rows: t.rows })
}

pub(super) async fn terminal_reset(core: Ctx<'_>, p: ClearParams) -> Result<ScreenResult, RpcError> {
    let id = resolve(core, &p.terminal)?;
    {
        let mut st = core.lock();
        not_blocked(live(&st, id)?.0, p.force)?;
        core.inject(&mut st, id, b"\x1bc")?;
    }
    size_of_terminal(core, id)
}

pub(super) async fn terminal_clear(core: Ctx<'_>, p: ClearParams) -> Result<ScreenResult, RpcError> {
    let id = resolve(core, &p.terminal)?;
    {
        let mut st = core.lock();
        let (t, screen) = live(&st, id)?;
        not_blocked(t, p.force)?;
        if screen.alt_screen() {
            return Err(RpcError::new("conflict", "a full-screen program owns the screen", "clear it from inside"));
        }
        let (x, y) = screen.cursor();
        let mut bytes = String::new();
        if y > 0 {
            bytes = format!("\x1b[{y}S");
        }
        bytes.push_str("\x1b[3J");
        if screen.size().1 > 1 {
            bytes.push_str("\x1b[2;1H\x1b[J");
        }
        bytes.push_str(&format!("\x1b[1;{}H", x + 1));
        core.inject(&mut st, id, bytes.as_bytes())?;
    }
    size_of_terminal(core, id)
}

pub(super) async fn terminal_set_theme(core: Ctx<'_>, p: ThemeParams) -> Result<ScreenResult, RpcError> {
    let mut bytes = String::new();
    for (osc, color) in [(10, &p.foreground), (11, &p.background), (12, &p.cursor)] {
        let Some(color) = color else { continue };
        let hex = color.strip_prefix('#').filter(|h| h.len() == 6 && h.bytes().all(|b| b.is_ascii_hexdigit()));
        let hex = hex.ok_or_else(|| RpcError::invalid_params(format!("a color is #rrggbb, not {color:?}")))?;
        bytes.push_str(&format!("\x1b]{osc};#{hex}\x1b\\"));
    }
    if bytes.is_empty() {
        return Err(RpcError::invalid_params("give foreground, background or cursor"));
    }
    let id = resolve(core, &p.terminal)?;
    {
        let mut st = core.lock();
        live(&st, id)?;
        core.inject(&mut st, id, bytes.as_bytes())?;
    }
    size_of_terminal(core, id)
}

pub(super) async fn terminal_resize(core: Ctx<'_>, p: ResizeParams) -> Result<ScreenResult, RpcError> {
    if !(1..=MAX_SIDE).contains(&p.cols) || !(1..=MAX_SIDE).contains(&p.rows) {
        return Err(RpcError::invalid_params("cols and rows are 1 to 1000"));
    }
    let id = resolve(core, &p.terminal)?;
    {
        let mut st = core.lock();
        live(&st, id)?;
        core.resize_unviewed(&mut st, id, p.cols, p.rows)?;
    }
    size_of_terminal(core, id)
}

pub(super) async fn resume_records(core: Ctx<'_>, p: super::TerminalParams) -> Result<ResumeRecordsResult, RpcError> {
    local(core)?;
    let id = resolve(core, &p.terminal)?;
    let t = record(core, id)?;
    Ok(ResumeRecordsResult { records: t.resume.as_ref().map(|r| r.reported()).unwrap_or_default() })
}

pub(super) async fn hold_size(core: Ctx<'_>, p: HoldSizeParams) -> Result<HoldSizeResult, RpcError> {
    local(core)?;
    if !(1..=1000).contains(&p.ms) {
        return Err(RpcError::invalid_params("ms is 1 to 1000"));
    }
    Ok(HoldSizeResult { held: core.hold_sizes(p.ms) })
}

pub(super) async fn viewer_list(core: Ctx<'_>, _: super::Empty) -> Result<ViewerListResult, RpcError> {
    local(core)?;
    let st = core.lock();
    let mut known: Vec<_> = st.events.extras.clients.iter().collect();
    known.sort_by_key(|(_, client)| client.number);
    let clients = known
        .into_iter()
        .map(|(&key, client)| ViewerClient {
            client: client.id(),
            since_ms: client.since_ms,
            terminals: client
                .terminals
                .iter()
                .filter_map(|&id| {
                    let viewers = st.viewers.get(&id)?;
                    let mine = || viewers.iter().filter(|v| std::sync::Arc::as_ptr(&v.conn) as usize == key);
                    mine().next()?;
                    Some(AttachedTerminal {
                        terminal: crate::terminals::address(id),
                        observe: mine().all(|v| v.observe),
                        leads: mine().any(|v| v.leads()),
                    })
                })
                .collect(),
        })
        .collect();
    Ok(ViewerListResult { clients })
}

/// A program chooses a link's address: only web and mail ones stay clickable in an export.
/// Ghostty escapes text and addresses, so `">` can only close the tag.
fn safe_links(html: &str) -> String {
    let mut parts = html.split("<a href=\"");
    let mut out = parts.next().unwrap_or_default().to_string();
    for part in parts {
        let (address, rest) = part.split_once("\">").unwrap_or((part, ""));
        let lower = address.to_ascii_lowercase();
        if ["http://", "https://", "mailto:"].iter().any(|scheme| lower.starts_with(scheme)) {
            out.push_str(&format!("<a href=\"{address}\">{rest}"));
        } else {
            out.push_str("<a>");
            out.push_str(rest);
        }
    }
    out
}

/// `terminal.read` when a format or `unwrap` is named: the rows themselves, no scrolling of full-screen apps.
pub(super) fn read_formatted(core: Ctx<'_>, p: super::ReadParams) -> Result<super::ReadResult, RpcError> {
    let id = resolve(core, &p.terminal)?;
    core.saw(p.caller.as_deref(), id);
    let format = p.format.unwrap_or(ReadFormat::Text);
    let export = match format {
        ReadFormat::Text => Export::Text,
        ReadFormat::Vt => Export::Vt,
        ReadFormat::Html => Export::Html,
    };
    let unwrap = p.unwrap.unwrap_or(true);
    let st = core.lock();
    let t = st.reg.terminals.get(&id).ok_or_else(|| finished(id))?;
    let lines = if t.is_live() { p.lines } else { p.lines.min(FINISHED_LINES) };
    let restored;
    let screen = match st.screens.get(&id) {
        Some(screen) => Some(screen),
        None => {
            restored = std::fs::read(core.snapshot_path(id))
                .ok()
                .and_then(|bytes| Screen::restore(&bytes, core.history_bytes()));
            restored.as_ref()
        }
    };
    let bytes = screen.map(|s| s.export(export, lines, unwrap)).unwrap_or_default();
    if bytes.len() > MAX_EXPORT {
        return Err(RpcError::invalid_params("that is over 8 MiB; ask for fewer lines"));
    }
    let mut text = String::from_utf8_lossy(&bytes).into_owned();
    if format == ReadFormat::Html {
        text = safe_links(&text);
    }
    if format == ReadFormat::Text {
        let rows: Vec<&str> = text.split('\n').map(str::trim_end).collect();
        text = rows.join("\n").trim_end_matches('\n').into();
    }
    Ok(super::ReadResult {
        text,
        complete: screen.is_some() && t.screen == "exact" && !(t.full_screen && lines > 0),
        how: if lines == 0 { "screen" } else { "history" }.into(),
        why: None,
        format: Some(format),
    })
}
