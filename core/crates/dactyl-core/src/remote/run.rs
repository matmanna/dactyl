//! Forward a call after granting a remote run access to its local parent.

use super::*;

#[cfg(test)]
mod tests;

/// A new grant is shared by concurrent runs until each launch has an outcome.
/// Cancellation or a lost reply may hide a started child, so retain by default.
struct RunGrant<'a> {
    core: &'a Core,
    key: (u32, String),
    /// What was started there, empty when unknown. None: provably nothing.
    child: Option<String>,
}

/// Callback grant key stored in `t.afar`. Network grants are bound to the
/// authenticated `(network_id, member_key)` so a new key reusing a retired core id
/// cannot inherit a former member's callback grant.
pub(crate) fn grant_key(network_id: Option<[u8; 32]>, m: &Machine) -> Option<String> {
    if let Some(member) = m.target.strip_prefix(crate::network::TARGET) {
        Some(format!("net:{}:{member}", crate::network::chain::hex_encode(&network_id?)))
    } else {
        Some(m.id.clone())
    }
}

impl<'a> RunGrant<'a> {
    fn start(core: &'a Core, m: &Machine, method: &str, params: &Value) -> Option<Self> {
        // An explicit parent is resolved on the destination, not on this core.
        if method != "terminal.run" || params["no_parent"] == true || !params["parent"].is_null() {
            return None;
        }
        let caller = crate::addr::local(params["caller"].as_str()?, &core.info.id, &core.info.name).ok()?;
        let parent = crate::terminals::parse_id(caller)?;
        let network_id = core.network().map(|n| n.id());
        let grant = grant_key(network_id, m)?;
        let key = (parent, grant.clone());
        let mut st = core.lock();
        let t = st.reg.terminals.get(&parent).filter(|t| t.is_live())?;
        let had = t.afar.contains(&grant);
        let pending = st.afar_runs.contains_key(&key);
        let run = st.afar_runs.entry(key.clone()).or_default();
        run.0 += 1;
        run.1 |= had && !pending; // a previous launch made it
        let t = st.reg.terminals.get_mut(&parent)?;
        t.afar.insert(grant.clone());
        if had && !pending && !t.afar_children.contains_key(&grant) {
            // made by an older core, which did not write down what it started
            t.afar_children.entry(grant).or_default().insert(String::new());
        }
        core.save(&st);
        Some(Self { core, key, child: Some(String::new()) })
    }

    fn answered(mut self, result: &Result<Value, RpcError>) {
        self.child = match result {
            Ok(r) => {
                let address = r["address"].as_str().filter(|a| crate::terminals::parse_id(a).is_some());
                Some(address.unwrap_or_default().to_owned())
            }
            Err(e) if not_started(e) => None,
            Err(_) => Some(String::new()),
        };
    }
}

impl Drop for RunGrant<'_> {
    fn drop(&mut self) {
        let mut st = self.core.lock();
        let child = self.child.take();
        let Some((pending, keep)) = st.afar_runs.get_mut(&self.key) else { return };
        *keep |= child.is_some();
        *pending -= 1;
        let (last, keep) = (*pending == 0, *keep);
        if last {
            st.afar_runs.remove(&self.key);
        }
        let Some(t) = st.reg.terminals.get_mut(&self.key.0) else { return };
        if let Some(child) = child {
            t.afar_children.entry(self.key.1.clone()).or_default().insert(child);
        } else if !last {
            return;
        } else if !keep {
            t.afar.remove(&self.key.1);
        }
        self.core.save(&st);
        if last {
            end_later(self.core, &mut st, &self.key);
        }
    }
}

/// How long the end of the last child must stand before the access ends: its
/// exit note, and a new child's record, may still be on their way.
const ENDING: Duration = Duration::from_millis(if cfg!(test) { 100 } else { 5000 });

/// Whether everything the parent started on the machine is known to have ended.
/// Not known: a start without an answer, a machine not heard from since this
/// core started, or one with more terminals than are mirrored here.
fn all_ended(st: &State, (parent, grant): &(u32, String)) -> bool {
    let Some(t) = st.reg.terminals.get(parent).filter(|t| t.afar.contains(grant)) else { return false };
    let Some(children) = t.afar_children.get(grant).filter(|c| !c.is_empty() && !c.contains("")) else { return false };
    let Some(m) = st.machines.iter().find(|m| grant_key(st.network_id, m).as_deref() == Some(grant)) else {
        return false;
    };
    let Some(there) = st.mirrors.get(&m.id) else { return false };
    let cut = [TERMINALS, RECORD_BYTES].iter().any(|what| st.limits_logged.contains_key(&(m.id.clone(), *what)));
    let live = |c: &String| there.get(&format!("{}/{c}", m.name)).is_some_and(|t| t["state"] == "live");
    !cut && !st.afar_runs.contains_key(&(*parent, grant.clone())) && !children.iter().any(live)
}

fn end_later(core: &Core, st: &mut State, key: &(u32, String)) {
    if all_ended(st, key) && st.afar_ending.insert(key.clone()) {
        let _ = core.jobs.send(crate::notes::Job::CallbacksEnding(key.0, key.1.clone()));
    }
}

/// Something ended on `m`: the access it no longer needs ends soon.
pub(super) fn children_ended(core: &Core, st: &mut State, m: &Machine) {
    let Some(grant) = grant_key(st.network_id, m) else { return };
    let parents: Vec<u32> = st.reg.terminals.values().filter(|t| t.afar.contains(&grant)).map(|t| t.id()).collect();
    for parent in parents {
        end_later(core, st, &(parent, grant.clone()));
    }
}

/// Ends the access unless a child turned up meanwhile. Notes that wait to be
/// typed are typed first.
pub(crate) async fn end_callbacks(core: Arc<Core>, key: (u32, String)) {
    loop {
        tokio::time::sleep(ENDING).await;
        let mut st = core.lock();
        let ended = all_ended(&st, &key);
        if ended && st.afar_notes.get(&key.0).is_some_and(|q| q.iter().any(|note| note.grant == key.1)) {
            continue;
        }
        st.afar_ending.remove(&key);
        if ended && let Some(t) = st.reg.terminals.get_mut(&key.0) {
            t.afar.remove(&key.1);
            t.afar_children.entry(key.1.clone()).or_default().clear();
            core.save(&st);
            core.changed.notify_waiters();
        }
        return;
    }
}

/// Only errors that prove no child started permit revoking a new grant.
/// In particular, spawn timeouts and persistence errors can follow a real spawn.
fn not_started(e: &RpcError) -> bool {
    match e.kind.as_str() {
        "invalid_params" | "invalid_template" | "config" | "name_taken" | "not_found" | "machine_unknown"
        | "unknown_method" => true,
        "spawn_failed" => e.message != "the holder did not answer",
        "unavailable" => {
            e.message == "the core is stopping"
                || e.message.starts_with("no holder:")
                || e.message == "this core has used every terminal id"
        }
        _ => false,
    }
}

pub(super) async fn forward_once(core: &Core, m: &Machine, method: &str, mut params: Value) -> Result<Value, RpcError> {
    if method == "terminal.run" {
        // An older core ends a child with its parent only when asked to.
        params["die_with_parent"] = json!(params["outlive_parent"] != true);
    }
    let deadline = if method == "terminal.send" { Duration::MAX } else { deadline_for(core, method, &params) };
    let line = line(core, m).await?;
    // An older core would read no program as "nothing to run".
    let own_shell = params["argv"].as_array().is_none_or(Vec::is_empty) || params.get("line").is_some();
    if method == "terminal.run" && own_shell && !line.features.iter().any(|f| f == "shell") {
        return Err(RpcError::new(
            "needs_update",
            format!("{}'s dcore is older and can't pick its own shell", m.name),
            crate::machines::update_hint(&m.name, m.is_network()),
        ));
    }
    if method == "terminal.interrupt"
        && params["unless_blocked"] == true
        && !line.features.iter().any(|f| f == "interrupt_unless_blocked")
    {
        return Err(RpcError::new(
            "needs_update",
            format!("{}'s dcore is older and can't check for a blocked program first", m.name),
            crate::machines::update_hint(&m.name, m.is_network()),
        ));
    }
    let grant = RunGrant::start(core, m, method, &params);
    let result = line.call(&m.name, method, params, deadline).await;
    if let Some(grant) = grant {
        grant.answered(&result);
    }
    let reply = result.map_err(|e| match e.kind.as_str() {
        "unknown_method" => RpcError::new(
            "needs_update",
            format!("{}'s dcore is older and has no {method}", m.name),
            crate::machines::update_hint(&m.name, m.is_network()),
        ),
        _ => e,
    })?;
    // Document contents are opaque: address-shaped keys belong to the client.
    if method.starts_with("doc.") {
        return Ok(reply);
    }
    route::localize_reply(core, &m.name, &[], reply)
}
