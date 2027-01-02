#!/usr/bin/env python3
"""run: python3 tools/test_changed.py"""
import fnmatch
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import changed  # noqa: E402

failed = 0
ALL = set(changed.PARTS)
CODE = {"syntax", "mods", "install"}


def check(what, got, want):
    global failed
    failed += got != want
    print("ok  " if got == want else "FAIL", what, "" if got == want else f"{sorted(got)}, wanted {sorted(want)}")


for what, paths, want in (
    ("docs only", ["README.md", "CONTRIBUTING.md", "compat/rex-cli/PARITY.md", "site/img/hero.webp", "brand/icons/omp.svg"], set()),
    ("a page of the docs", ["site/content/docs/keys.mdx"], {"site"}),
    ("a translated readme", ["README.zh-CN.md"], {"site"}),
    ("one mod", ["clients/linux/mods/dactyl-topbar/main.js"], CODE),
    ("a mod and the notes of what is new", ["clients/linux/mods/dactyl-topbar/main.js", "clients/linux/mods/dactyl-whats-new/releases/next/notes.json"], CODE | {"site"}),
    ("the list of settings", ["clients/linux/shared/dactyl-open-settings.js"], CODE | {"site"}),
    ("the skill rex prints", ["compat/rex-cli/SKILL.md"], CODE),
    ("the browser", ["clients/linux/browser/dactyl-browser"], CODE | {"browser"}),
    ("a part of rex the browser uses", ["compat/rex-cli/weblinks.py"], CODE | {"browser"}),
    ("core only", ["core/crates/dactyl-core/src/main.rs", "core/Cargo.lock"], set()),
    ("core's installer", ["core/distribution/install.sh"], {"syntax", "install"}),
    ("the site's window, which mods tests", ["site/src/components/window-layout.ts"], {"site", "mods"}),
    ("another component of the site", ["site/src/components/star-note.tsx"], {"site"}),
    ("a benchmark", ["bench/compare.py"], {"syntax", "bench"}),
    ("a release", ["VERSION"], {"mods", "install"}),
    ("tools", ["tools/check.sh"], ALL),
    ("notes for a tool", ["tools/phone-test/README.md"], ALL),
    ("a workflow", [".github/workflows/windows.yml"], ALL),
    ("docs and a workflow", ["README.md", ".github/workflows/ci.yml"], ALL),
    ("an unknown file at the root", ["Makefile"], ALL),
    ("an unknown folder", ["plugins/x.py"], ALL),
    ("a name that only starts like a folder", ["sitemap.xml"], ALL),
    ("no files", [], ALL),
):
    check(what, changed.wanted(paths), want)

# a name is data: it can hold a line of its own, and it is never printed
said = subprocess.run([sys.executable, os.path.join(ROOT, "tools/changed.py")], input=b"README\nsite=true.md\0brand/\xff $(id).svg\0", capture_output=True, check=True).stdout.decode()
check("odd names", said.splitlines(), [f"{part}=false" for part in changed.PARTS])
said = subprocess.run([sys.executable, os.path.join(ROOT, "tools/changed.py"), "--all"], input=b"README.md\0", capture_output=True, check=True).stdout.decode()
check("all of them", said.splitlines(), [f"{part}=true" for part in changed.PARTS])

# what git says of a deleted and of a renamed file
git = lambda *a: subprocess.run(["git", "-C", work, "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *a], capture_output=True, check=True).stdout  # noqa: E731
with tempfile.TemporaryDirectory(prefix="dactyl-changed-") as work:
    git("init", "-q")
    for path in ("clients/linux/mods/a/main.js", "bench/old.py", "README.md"):
        os.makedirs(os.path.dirname(os.path.join(work, path)) or work, exist_ok=True)
        with open(os.path.join(work, path), "w") as f:
            f.write("the same text on both sides of a rename\n" * 5)
    git("add", ".")
    git("commit", "-qm", "one")

    def after(*steps):
        git("reset", "-q", "--hard", "HEAD")
        for step in steps:
            git(*step)
        git("commit", "-qm", "two")
        names = git("diff", "--name-only", "--no-renames", "-z", "HEAD^1", "HEAD")
        git("reset", "-q", "--hard", "HEAD^1")
        return changed.wanted([os.fsdecode(p) for p in names.split(b"\0") if p])

    check("a deleted file", after(["rm", "-q", "clients/linux/mods/a/main.js"]), CODE)
    os.makedirs(work + "/brand")
    check("a renamed file counts where it was", after(["mv", "bench/old.py", "old.md"]), {"syntax", "bench"})
    check("and where it is now", after(["mv", "README.md", "Makefile"]), ALL)

# each file tools/check.sh names has to run the part that names it
tracked = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], capture_output=True).stdout.decode().split("\0")
with open(os.path.join(ROOT, "tools/check.sh")) as f:
    script = f.read()
for part in changed.PARTS if len(tracked) > 1 else ():
    words = set(re.findall(r"[\w.*/-]+/[\w.*-]+", re.search(rf"^{part}\(\) {{\n(.*?)^}}", script, re.S | re.M)[1]))
    named = [path for word in words for path in tracked if fnmatch.fnmatchcase(path, word)] if part != "site" else ["site/tools/whats-new.mjs"]
    check(f"the files of {part} ({len(named)}) run it", {p for p in named if part not in changed.parts_of(p)}, set())
    if not named:
        sys.exit(f"FAIL no files found for {part}")

if failed:
    sys.exit(f"{failed} failed")
print("passed")
