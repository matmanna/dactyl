use super::*;
use crate::wire;
use std::cell::Cell;

thread_local! {
    pub(super) static PAINTS: Cell<usize> = const { Cell::new(0) };
}

#[test]
fn resize_drags_serialize_nothing_without_observers_and_only_latest_when_stalled() {
    let root = crate::test_tmp().join(format!("dcore-resize-{}", crate::platform::random_hex()));
    let paths = crate::paths::Paths {
        socket: root.join("core.sock"),
        holder_socket: root.join("holder.sock"),
        state: root.clone(),
        config: root.join("config.toml"),
    };
    paths.create_dirs().unwrap();
    let core = Core::start(paths, crate::api::CoreInfo { id: "test".into(), name: "test".into() }).unwrap();
    let id = {
        let mut st = core.lock();
        let id = st
            .reg
            .create(
                crate::terminals::NewTerminal { argv: vec!["sh".into()], cols: 80, rows: 24, ..Default::default() },
                0,
            )
            .unwrap();
        st.screens.insert(id, ghostty_vt::Terminal::new(80, 24, 1 << 20));
        id
    };
    let leader = Arc::new(Conn::default());
    let request = |observe, resize_notifications| AttachRequest {
        observe,
        resize_notifications,
        size_control: false,
        history: 0,
        size: (80, 24),
        display: Display::default(),
        resumed: false,
    };
    let channel = core.attach(&leader, id, request(false, false)).unwrap();
    PAINTS.set(0);
    for cols in 81..100 {
        core.viewer_resize(&leader, channel, cols, 24);
    }
    assert_eq!(PAINTS.get(), 0, "desktop-only drags must not serialize paints");
    let now = tokio::time::Instant::now();
    core.lock().size_holds.insert(id, now);
    core.viewer_resize(&leader, channel, 60, 24);
    assert_eq!(core.lock().reg.terminals[&id].cols, 60, "a hold that is over holds nothing");
    core.lock().size_holds.insert(id, now + std::time::Duration::from_secs(60));
    core.viewer_resize(&leader, channel, 99, 24);
    assert_eq!(core.lock().reg.terminals[&id].cols, 60);
    core.end_holds();
    assert_eq!(core.lock().reg.terminals[&id].cols, 99);
    let observer = Arc::new(Conn::default());
    let observed = core.attach(&observer, id, request(true, true)).unwrap();
    observer.with(|out| {
        out.resume(observed);
        out.data(observed, &vec![b'x'; wire::WINDOW]);
        while out.next_frame().is_some() {}
    });
    PAINTS.set(0);
    for cols in 100..200 {
        core.viewer_resize(&leader, channel, cols, 24);
        core.prepare_repaints(&observer);
    }
    assert_eq!(PAINTS.get(), 0, "no serialization while credit stalled");
    observer.with(|out| {
        assert_eq!(out.queued(observed), 0, "no obsolete paints accumulated");
        assert!(out.next_frame().is_none());
        out.credit(observed, wire::WINDOW);
    });
    core.prepare_repaints(&observer);
    assert_eq!(PAINTS.get(), 1);
    observer.with(|out| {
        let frame = out.next_frame().unwrap();
        assert_eq!(frame[4], wire::RESIZE);
        assert_eq!(&frame[wire::HEADER..], &[199, 0, 24, 0]);
        let frame = out.next_frame().unwrap();
        assert_eq!(frame[4], wire::DATA);
        assert_eq!(frame[wire::HEADER], 0x18, "cancel a partial old-grid sequence");
    });
    core.prepare_repaints(&observer);
    assert_eq!(PAINTS.get(), 1, "unchanged grid is not repainted twice");
    // Exit before the writer next wakes must still deliver the final screen.
    core.viewer_resize(&leader, channel, 200, 24);
    core.record_finish(&mut core.lock(), id, proto::Exit { code: Some(0), signal: None }, "exited");
    observer.with(|out| {
        let size = out.next_frame().expect("final resize");
        assert_eq!(size[4], wire::RESIZE);
        assert_eq!(&size[wire::HEADER..], &[200, 0, 24, 0]);
        assert_eq!(out.next_frame().unwrap()[4], wire::DATA);
        while let Some(frame) = out.next_frame() {
            if frame[4] == wire::CLOSE {
                break;
            }
        }
    });
    drop(core);
    std::fs::remove_dir_all(root).unwrap();
}

#[test]
fn a_writer_with_no_repaint_waiting_does_not_wait_for_the_state_lock() {
    let root = crate::test_tmp().join(format!("dcore-repaint-lock-{}", crate::platform::random_hex()));
    let paths = crate::paths::Paths {
        socket: root.join("core.sock"),
        holder_socket: root.join("holder.sock"),
        state: root.clone(),
        config: root.join("config.toml"),
    };
    paths.create_dirs().unwrap();
    let core = Core::start(paths, crate::api::CoreInfo { id: "test".into(), name: "test".into() }).unwrap();
    let viewer = Arc::new(Conn::default());
    // Stands in for output being parsed.
    let parsing = core.lock();
    let (done, prepared) = std::sync::mpsc::channel();
    let c = core.clone();
    let writer = std::thread::spawn(move || {
        c.prepare_repaints(&viewer);
        done.send(()).unwrap();
    });
    let waited = prepared.recv_timeout(std::time::Duration::from_secs(2));
    drop(parsing);
    writer.join().unwrap();
    assert_eq!(waited, Ok(()));
    drop(core);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn a_lone_viewer_and_the_last_to_lead_get_the_size_back() {
    let root = crate::test_tmp().join(format!("dcore-vacant-{}", crate::platform::random_hex()));
    let paths = crate::paths::Paths {
        socket: root.join("core.sock"),
        holder_socket: root.join("holder.sock"),
        state: root.clone(),
        config: root.join("config.toml"),
    };
    paths.create_dirs().unwrap();
    let core = Core::start(paths, crate::api::CoreInfo { id: "test".into(), name: "test".into() }).unwrap();
    let id = {
        let mut st = core.lock();
        let new = crate::terminals::NewTerminal { argv: vec!["sh".into()], cols: 80, rows: 24, ..Default::default() };
        let id = st.reg.create(new, 0).unwrap();
        st.screens.insert(id, ghostty_vt::Terminal::new(80, 24, 1 << 20));
        id
    };
    let attach = |conn: &Arc<Conn>, cols, resumed| {
        let request = AttachRequest {
            observe: false,
            resize_notifications: false,
            size_control: true,
            history: 0,
            size: (cols, 24),
            display: Display::default(),
            resumed,
        };
        core.attach(conn, id, request).unwrap()
    };
    let cols = || core.lock().screens[&id].size().0;
    let leads = |conn: &Arc<Conn>, channel| {
        core.lock().viewers[&id].iter().any(|v| v.leads && v.channel == channel && Arc::ptr_eq(&v.conn, conn))
    };
    let wait_out = || {
        let mut st = core.lock();
        let (at, _) = st.vacant.get_mut(&id).expect("nobody leads");
        *at = at.checked_sub(RETURN).unwrap();
        core.fill_vacant(&mut st, id);
    };
    let (window, phone) = (Arc::new(Conn::default()), Arc::new(Conn::default()));

    let first = attach(&window, 80, false);
    core.detach(&window, Some(first));
    let second = attach(&window, 100, true);
    assert_eq!(cols(), 100, "a view closed and drawn again at another size");
    let third = attach(&window, 110, true);
    core.detach(&window, Some(second));
    assert_eq!(cols(), 110, "also when the new one is there before the old one is closed");
    let second = attach(&window, 100, true);
    core.detach(&window, Some(third));
    assert_eq!(cols(), 100);

    let stale = attach(&window, 90, true);
    core.detach(&window, Some(second));
    let second = attach(&window, 100, true);
    assert_eq!(cols(), 100, "a view that was given the lead and never detached");
    let facts = |channel, cols| {
        let size = Some(proto::Size { cols, rows: 24 });
        core.viewer_facts(&window, channel, Facts { display: Display::default(), size });
    };
    facts(second, 95);
    assert_eq!(cols(), 95);
    let redrawn = attach(&window, 100, true);
    assert_eq!(cols(), 100, "a layout pass is not a person giving it the lead");
    core.detach(&window, Some(second));
    let second = redrawn;
    let unsized_view = attach(&window, 0, true);
    assert!(leads(&window, second) && !leads(&window, unsized_view), "a view with no size never takes the lead");
    core.detach(&window, Some(stale));
    core.viewer_focus(&window, second, true);
    let peek = attach(&window, 60, true);
    assert_eq!(cols(), 100, "a second view does not take a lead that a person gave");
    core.detach(&window, Some(peek));
    assert_eq!(cols(), 100);

    let on_phone = attach(&phone, 50, false);
    assert_eq!(cols(), 50);
    core.detach(&phone, Some(on_phone));
    wait_out();
    assert_eq!(cols(), 100, "the client that led before gets the size back");

    let on_phone = attach(&phone, 50, false);
    core.viewer_focus(&window, second, true);
    core.detach(&window, Some(second));
    assert_eq!(cols(), 100, "a phone that looks on does not get the size while the window draws its view again");
    let unsized_view = attach(&window, 0, true);
    assert_eq!(cols(), 100, "nor because of a view with no size");
    assert!(!leads(&window, unsized_view));
    let tablet = Arc::new(Conn::default());
    let on_tablet = attach(&tablet, 100, true);
    assert!(leads(&tablet, on_tablet), "a client that joins with the same size changes nothing");
    let second = attach(&window, 105, true);
    assert!(leads(&window, second), "and does not keep the lead from the window that draws its view again");
    assert_eq!(cols(), 105);
    core.detach(&tablet, None);
    core.detach(&phone, Some(on_phone));
    assert_eq!(cols(), 105);
    core.viewer_facts(
        &window,
        second,
        Facts { display: Display::default(), size: Some(proto::Size { cols: 100, rows: 24 }) },
    );
    core.viewer_focus(&window, second, true);

    attach(&phone, 50, false);
    core.detach(&phone, None);
    assert_eq!(cols(), 50, "a lost connection may come back");
    let again = attach(&phone, 50, true);
    assert!(core.lock().viewers[&id].last().unwrap().leads);
    core.viewer_focus(&phone, again, true);
    core.detach(&phone, None);
    wait_out();
    assert_eq!(cols(), 100, "it did not");

    core.detach(&window, None);
    let passive = attach(&window, 120, true);
    assert_eq!(cols(), 100, "too early to say the old one is gone");
    wait_out();
    assert_eq!(cols(), 120);
    core.detach(&window, Some(passive));
    core.detach(&window, Some(second));
    drop(core);
    let _ = std::fs::remove_dir_all(root);
}
