//! `machine.callbacks`: which machines may reach which terminals here, and
//! taking that away. `machine.rm` takes it away too.

use super::*;
use crate::runtime::State;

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
            take(&mut st, *id, &callback.id);
        }
        core.save(&st);
        core.changed.notify_waiters();
    }
    Ok(MachineCallbacksResult { callbacks: found.into_iter().map(|(_, callback)| callback).collect() })
}

fn take(st: &mut State, id: u32, grant: &str) {
    if let Some(notes) = st.afar_notes.get_mut(&id) {
        notes.retain(|note| note.grant != grant);
        if notes.is_empty() {
            st.afar_notes.remove(&id);
        }
    }
    if let Some(t) = st.reg.terminals.get_mut(&id) {
        t.afar.remove(grant);
    }
}

/// A machine that is forgotten may reach no terminal here.
fn end_access(core: &Core, st: &mut State, grant: &str) {
    let held: Vec<u32> = st.reg.terminals.values().filter(|t| t.afar.contains(grant)).map(Terminal::id).collect();
    if held.is_empty() {
        return;
    }
    for id in held {
        take(st, id, grant);
    }
    core.save(st);
    core.changed.notify_waiters();
}

pub(super) async fn machine_rm(core: Ctx<'_>, p: MachineRmParams) -> Result<RemoveResult, RpcError> {
    let net = core.network();
    let net_member = match net.as_ref().filter(|_| !p.ssh_only) {
        Some(net) => match net.match_member(&p.machine) {
            Ok(found) => found,
            Err(msg) => return Err(RpcError::invalid_params(msg).with_hint("see `dcore machine ls`")),
        },
        None => None,
    };

    let (ssh_match, net_machine_key) = {
        let st = core.lock();
        let ssh_match = st.machines.iter().any(|m| !m.is_network() && m.name == p.machine);
        let net_machine_key = st
            .machines
            .iter()
            .find(|m| !p.ssh_only && m.is_network() && m.name == p.machine)
            .and_then(|m| m.target.strip_prefix(crate::network::TARGET).map(str::to_string));
        (ssh_match, net_machine_key)
    };

    let network_target = net_machine_key.or_else(|| net_member.map(|k| k.to_string()));
    if ssh_match && network_target.is_some() {
        return Err(RpcError::invalid_params(format!(
            "{:?} matches both an SSH machine and a network device",
            p.machine
        ))
        .with_hint(
            "pass a key prefix to revoke the network device, or use `dcore machine rm --ssh` to remove the SSH entry",
        ));
    }

    if ssh_match {
        let mut st = core.lock();
        let i = st
            .machines
            .iter()
            .position(|m| !m.is_network() && m.name == p.machine)
            .ok_or_else(|| crate::machines::unknown(&st.machines, &p.machine))?;
        let gone = st.machines.remove(i);
        end_access(core.core, &mut st, &gone.id);
        crate::remote::forget(core, &mut st, &gone.id);
        crate::machines::save(&core.paths.state, &st.machines);
        let last_on_target = !st.machines.iter().any(|m| m.target == gone.target);
        drop(st);
        if last_on_target {
            crate::machines::logout(&core.paths, gone.reach());
        }
        if let Some(net) = net {
            net.sync_machines(core.core);
        }
        return Ok(RemoveResult { removed: gone.name });
    }

    if let (Some(net), Some(target)) = (net, network_target) {
        if from_afar(core) {
            return Err(RpcError::new("denied", "revoke network devices from this core's console", ""));
        }
        let revoked = net.revoke_member_rpc(core.core, &target).await?;
        let grant = format!("{}{}:{}", crate::network::TARGET, net.id_hex(), revoked.key);
        end_access(core.core, &mut core.lock(), &grant);
        return Ok(RemoveResult { removed: revoked.name });
    }

    Err(crate::machines::unknown(&core.lock().machines, &p.machine))
}
