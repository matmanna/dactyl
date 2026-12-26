//! `machine.callbacks`: which machines may reach which terminals here, and
//! taking that away.

use super::*;

pub(super) async fn machine_callbacks(
    core: Ctx<'_>,
    p: MachineCallbacksParams,
) -> Result<MachineCallbacksResult, RpcError> {
    if from_afar(core) {
        return Err(RpcError::new("denied", "this is only answered on this machine", ""));
    }
    if p.revoke && p.machine.is_none() {
        return Err(
            RpcError::invalid_params("name the machine to take access from").with_hint("see `dcore machine callbacks`")
        );
    }
    let only = p.terminal.as_deref().map(|t| resolve(core, t)).transpose()?;
    let mut st = core.lock();
    let mut found = Vec::new();
    let mut known = p.machine.as_ref().is_none_or(|want| st.machines.iter().any(|m| m.name == *want));
    for t in st.reg.terminals.values() {
        for grant in &t.afar {
            let machine = st
                .machines
                .iter()
                .find(|m| crate::remote::grant_key(st.network_id, m).as_deref() == Some(grant))
                .map(|m| m.name.clone());
            if p.machine.as_ref().is_some_and(|want| want != grant && Some(want) != machine.as_ref()) {
                continue;
            }
            known = true;
            if only.is_none_or(|id| id == t.id()) {
                let callback = MachineCallback {
                    terminal: t.address.clone(),
                    terminal_name: t.name.clone(),
                    machine,
                    id: grant.clone(),
                };
                found.push((t.id(), callback));
            }
        }
    }
    if let Some(want) = p.machine.as_ref().filter(|_| !known) {
        return Err(crate::machines::unknown(&st.machines, want));
    }
    if p.revoke && !found.is_empty() {
        for (id, callback) in &found {
            if let Some(t) = st.reg.terminals.get_mut(id) {
                t.afar.remove(&callback.id);
            }
            if let Some(notes) = st.afar_notes.get_mut(id) {
                notes.retain(|note| note.grant != callback.id);
                if notes.is_empty() {
                    st.afar_notes.remove(id);
                }
            }
        }
        core.save(&st);
        core.changed.notify_waiters();
    }
    Ok(MachineCallbacksResult { callbacks: found.into_iter().map(|(_, callback)| callback).collect() })
}
