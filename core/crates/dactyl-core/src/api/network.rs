//! `network.*` handlers, moved out of `api.rs` to keep it under the file cap.

use super::*;

pub(super) fn require_local_network(core: Ctx<'_>, action: &str) -> Result<Arc<crate::network::Network>, RpcError> {
    if from_afar(core) {
        return Err(RpcError::new("denied", format!("{action} from this core's console"), ""));
    }
    core.network().ok_or_else(|| {
        RpcError::new(
            "unavailable",
            "this core is not connected to a network",
            "dcore login, dcore join, or dcore network new",
        )
    })
}

pub(super) fn require_invite_network(
    core: Ctx<'_>,
    action: &str,
) -> Result<(Arc<crate::network::Network>, Option<iroh::EndpointId>), RpcError> {
    let denied = || RpcError::new("denied", format!("{action} from this core's console or a live network admin"), "");
    let peer = if from_afar(core) { Some(core.peer.filter(|p| p.is_live_admin()).ok_or_else(denied)?) } else { None };
    let net = core.network().ok_or_else(|| {
        RpcError::new(
            "unavailable",
            "this core is not connected to a network",
            "dcore login, dcore join, or dcore network new",
        )
    })?;
    if peer.is_some_and(|p| !p.same_network(&net)) {
        return Err(denied());
    }
    Ok((net, peer.map(crate::network::Peer::remote_id)))
}

pub(super) async fn network_status(core: Ctx<'_>, _: Empty) -> Result<NetworkStatusResult, RpcError> {
    if from_afar(core) {
        return Err(RpcError::new("denied", "inspect network status from this core's console", ""));
    }
    crate::network::status(core.core)
}

pub(super) async fn network_leave(core: Ctx<'_>, _: Empty) -> Result<NetworkLeaveResult, RpcError> {
    if from_afar(core) {
        return Err(RpcError::new("denied", "leave a network from this core's console", ""));
    }
    core.network_login.cancel();
    crate::network::leave(core.core).await
}

pub(super) fn require_local_login(core: Ctx<'_>) -> Result<(), RpcError> {
    if from_afar(core) {
        return Err(RpcError::new("denied", "manage login from this core's console", ""));
    }
    Ok(())
}

pub(super) async fn network_login_start(
    core: Ctx<'_>,
    params: NetworkLoginStartParams,
) -> Result<NetworkLoginStartResult, RpcError> {
    require_local_login(core)?;
    core.network_login.start(core, params).await
}

pub(super) async fn network_login_wait(core: Ctx<'_>, _: Empty) -> Result<NetworkLoginWaitResult, RpcError> {
    require_local_login(core)?;
    core.network_login.wait(core).await
}

pub(super) async fn network_login_cancel(core: Ctx<'_>, _: Empty) -> Result<NetworkLoginCancelResult, RpcError> {
    require_local_login(core)?;
    Ok(core.network_login.cancel())
}

pub(super) async fn network_invite_create(
    core: Ctx<'_>,
    p: NetworkInviteCreateParams,
) -> Result<NetworkInviteResult, RpcError> {
    let (net, requester) = require_invite_network(core, "create invites")?;
    net.create_invite_rpc(p, requester).await
}

pub(super) async fn network_invite_list(core: Ctx<'_>, _: Empty) -> Result<NetworkInviteListResult, RpcError> {
    let (net, requester) = require_invite_network(core, "list invites")?;
    Ok(NetworkInviteListResult { invites: net.list_invites(requester) })
}

pub(super) async fn network_invite_cancel(
    core: Ctx<'_>,
    p: NetworkInviteCancelParams,
) -> Result<NetworkInviteCancelResult, RpcError> {
    let (net, requester) = require_invite_network(core, "cancel invites")?;
    Ok(net.cancel_invite_rpc(p.id.as_deref(), requester))
}

pub(super) async fn network_relays(core: Ctx<'_>, p: NetworkRelaysParams) -> Result<NetworkRelaysResult, RpcError> {
    let net = require_local_network(core, "update relays")?;
    net.set_relays_rpc(core.core, p.relays, p.claim_token).await
}
