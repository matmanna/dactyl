use super::*;

#[tokio::test]
async fn provisional_grants_survive_only_successful_or_ambiguous_launches() {
    let root = crate::test_tmp().join(format!("dcore-run-grants-{}", crate::platform::random_hex()));
    let paths = crate::paths::Paths {
        socket: root.join("core.sock"),
        holder_socket: root.join("holder.sock"),
        state: root.clone(),
        config: root.join("config.toml"),
    };
    paths.create_dirs().unwrap();
    let core = Core::start(paths, crate::api::CoreInfo { id: "here".into(), name: "here".into() }).unwrap();
    let machine: Machine = serde_json::from_value(json!({
        "name": "away", "target": "away", "id": "away", "host": "away", "version": "test"
    }))
    .unwrap();
    let failed = || Err(RpcError::new("spawn_failed", "bad program", ""));
    for (first, second, retained) in [
        (Some(failed()), Some(failed()), false),
        (Some(failed()), Some(Ok(json!({}))), true),
        (Some(Ok(json!({}))), Some(failed()), true),
        (Some(failed()), None, true), // The forwarding future was cancelled.
        (Some(failed()), Some(Err(RpcError::new("unavailable", "lost the line", ""))), true),
        (Some(failed()), Some(Err(RpcError::new("spawn_failed", "the holder did not answer", ""))), true),
        (Some(failed()), Some(Err(RpcError::new("internal", "cannot save terminals", ""))), true),
    ] {
        let parent = core
            .lock()
            .reg
            .create(crate::terminals::NewTerminal { argv: vec!["true".into()], ..Default::default() }, 0)
            .unwrap();
        let params = json!({"caller": format!("here/{}", crate::terminals::address(parent))});
        let a = RunGrant::start(&core, &machine, "terminal.run", &params).unwrap();
        let b = RunGrant::start(&core, &machine, "terminal.run", &params).unwrap();
        a.answered(&first.unwrap());
        assert!(core.lock().reg.terminals[&parent].afar.contains("away"), "another run still needs the grant");
        match second {
            Some(result) => b.answered(&result),
            None => drop(b),
        }
        assert_eq!(core.lock().reg.terminals[&parent].afar.contains("away"), retained);
        if retained {
            RunGrant::start(&core, &machine, "terminal.run", &params).unwrap().answered(&failed());
            assert!(core.lock().reg.terminals[&parent].afar.contains("away"));
        }
        assert!(core.lock().afar_runs.is_empty());
    }
    core.flush_saved().await.unwrap();
    drop(core);
    std::fs::remove_dir_all(root).unwrap();
}

#[tokio::test]
async fn access_ends_once_everything_started_there_is_known_to_have_ended() {
    let root = crate::test_tmp().join(format!("dcore-access-ends-{}", crate::platform::random_hex()));
    let paths = crate::paths::Paths {
        socket: root.join("core.sock"),
        holder_socket: root.join("holder.sock"),
        state: root.clone(),
        config: root.join("config.toml"),
    };
    paths.create_dirs().unwrap();
    let core = Core::start(paths, crate::api::CoreInfo { id: "here".into(), name: "here".into() }).unwrap();
    let machine: Machine = serde_json::from_value(json!({
        "name": "box", "target": "box", "id": "away", "host": "box", "version": "test"
    }))
    .unwrap();
    let parent = {
        let mut st = core.lock();
        st.machines.push(machine.clone());
        let new = crate::terminals::NewTerminal { argv: vec!["true".into()], ..Default::default() };
        st.reg.create(new, 0).unwrap()
    };
    let key = (parent, "away".to_string());
    let params = json!({"caller": crate::terminals::address(parent)});
    let start = |result: Result<Value, RpcError>| {
        RunGrant::start(&core, &machine, "terminal.run", &params).unwrap().answered(&result);
    };
    let record = |id: &str, state: &str| json!({"address": id, "state": state});
    let has = || core.lock().reg.terminals[&parent].afar.contains("away");
    let ending = || core.lock().afar_ending.contains(&key);

    start(Ok(json!({"address": "t1"})));
    start(Ok(json!({"address": "t2"})));
    assert!(!ending(), "nothing is known about the machine's terminals yet");
    mirror_replace(&core, &machine, vec![record("t1", "live"), record("t2", "live")]);
    let finished = |id: &str| json!({"type": "finished", "terminal": id, "data": {"reason": "exited"}});
    mirror_event(&core, &machine, finished("t1"));
    assert!(!ending(), "one still runs");
    mirror_event(&core, &machine, finished("t2"));
    assert!(ending());

    start(Ok(json!({"address": "t3"})));
    mirror_event(&core, &machine, json!({"type": "created", "terminal": "t3", "data": record("t3", "live")}));
    end_callbacks(core.clone(), key.clone()).await;
    assert!(has() && !ending(), "a new child turned up meanwhile");

    mirror_replace(&core, &machine, vec![]);
    assert!(ending(), "gone from the list after a reconnect");
    let note = crate::notes::AfarNote { seq: 1, text: "exited".into(), grant: "away".into(), peer: None };
    core.lock().afar_notes.insert(parent, vec![note]);
    let end = end_callbacks(core.clone(), key.clone());
    tokio::pin!(end);
    assert!(tokio::time::timeout(ENDING * 3, &mut end).await.is_err(), "its last note is typed first");
    assert!(has());
    core.lock().afar_notes.clear();
    end.await;
    assert!(!has());
    assert_eq!(machines_with_children(&core.lock(), parent).len(), 1, "a wait on its children still asks there");

    start(Err(RpcError::new("unavailable", "lost the line", "")));
    start(Ok(json!({"address": "t4"})));
    mirror_replace(&core, &machine, vec![record("t4", "finished")]);
    assert!(has() && !ending(), "a start without an answer may have left a program there");

    core.flush_saved().await.unwrap();
    drop(core);
    let _ = std::fs::remove_dir_all(root);
}
