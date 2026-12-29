import json
import shlex

home = "/home/alice/.herdr-app-dactyl"
mine = {
    f"{home}/settings.json": '{"telemetry": false, "appearance": "light"}',
    f"{home}/shared.json": '{"frame.welcomed": "done", "dactyl.news.offer": false}',
    f"{home}/dactyl/telemetry.json": '{"share": false, "chosen": true}',
    "/home/alice/.config/dactyl-core/config.toml": "# alice wrote this\nrestore_screen = false\n",
}


def as_alice(command: str) -> str:
    env = f"export DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/1000 HERDR_APP_HOME={home}; "
    return "su - alice -c " + shlex.quote(env + command)


def alice(command: str) -> str:
    return machine.succeed(as_alice(command), timeout=120)


def until(command: str) -> str:
    return machine.wait_until_succeeds(as_alice(command), timeout=120)


def status() -> dict:
    return json.loads(alice(f"{app} status"))


def no_errors() -> None:
    errors = status()["errors"]
    assert errors == [], f"the window reports {errors}"
    # a view that fails to draw is a panel with a solid bar in this color, and status does not list it
    panel = alice(
        "xwd -root -silent | convert xwd:- -fill black +opaque '#C2410C' -fill white -opaque '#C2410C'"
        " -morphology Erode rectangle:60x2 -format '%[fx:maxima>0]' info:"
    )
    assert panel.strip() == "0", "a view could not be drawn"
    logged = machine.succeed(f"grep -E 'ERROR.*herdr_(shell|app)' {home}/app.log || true")
    assert logged == "", logged


start_all()

with subtest("alice logs in"):
    machine.wait_for_x()
    machine.wait_for_file("/run/user/1000/bus")
    machine.wait_for_file("/home/alice/.Xauthority")
    for path, text in mine.items():
        alice(f"mkdir -p $(dirname {path}) && printf %s {shlex.quote(text)} > {path}")

with subtest("dactyl-core starts and runs a command"):
    alice("dactyl-core server start > /dev/null")
    alice("dactyl-core run --bg --name probe > /dev/null")
    alice("dactyl-core send probe 'echo first-$((6*7))' > /dev/null")
    until("dactyl-core read probe | grep -x first-42")

with subtest("the window opens with Dactyl's layout"):
    alice("dactyl-app")
    layout = status()["layout"]
    assert layout.startswith("dactyl"), f"the layout is {layout}"
    pane = json.loads(alice(f"{app} do space.new"))["terminal"]
    until(f"dactyl-core send {pane} 'echo second-$((6*8))' > /dev/null")
    until(f"dactyl-core read {pane} | grep -x second-48")
    machine.sleep(3)
    machine.screenshot("window")
    no_errors()

with subtest("terminals outlive the window"):
    alice(f"{app} do window.close")
    machine.wait_until_fails("pgrep -u alice -x herdr-app", timeout=30)
    for terminal, before in (("probe", "first-42"), (pane, "second-48")):
        alice(f"dactyl-core read {terminal} | grep -x {before}")
        alice(f"dactyl-core send {terminal} 'echo third-$((6*9))' > /dev/null")
        until(f"dactyl-core read {terminal} | grep -x third-54")

with subtest("the window opens again on the same terminal"):
    alice("dactyl-app")
    alice(f"{app} ls | grep -F '\"terminal\": \"{pane}\"'")
    no_errors()

with subtest("alice's own settings are kept"):
    config = machine.succeed("cat /home/alice/.config/dactyl-core/config.toml")
    assert config == mine["/home/alice/.config/dactyl-core/config.toml"], config
    settings = json.loads(machine.succeed(f"cat {home}/settings.json"))
    for key, value in json.loads(mine[f"{home}/settings.json"]).items():
        assert settings.get(key) == value, f"{key} is now {settings.get(key)}"
