#!/usr/bin/env python3
"""says which parts of tools/check.sh the changed files can affect, for ci.yml
    git diff --name-only --no-renames -z BASE HEAD | tools/changed.py    a line "part=true" or "part=false" for each
    tools/changed.py --all                                               all of them
a file that no rule knows runs every part, and so does a list with no files
"""
import fnmatch
import os
import sys

PARTS = ("syntax", "mods", "browser", "bench", "install", "site")
CODE = ("syntax", "mods", "install")
# a pattern that ends in / is a folder. the parts of every rule that fits are added up
RULES = (
    (("tools/", ".github/workflows/"), PARTS),
    (("agents/", "clients/", "compat/", "services/"), CODE),
    # the client archive has it
    (("LICENSE",), ("install",)),
    (("VERSION",), ("mods", "install")),
    (("core/distribution/install.sh",), ("syntax", "install")),
    (("bench/",), ("syntax", "bench")),
    (("brand/tools/",), ("syntax",)),
    (("clients/linux/browser/", "compat/rex-cli/weblinks.py", "compat/rex-lua/macproc.py"), ("browser",)),
    (("site/", "clients/linux/mods/dactyl-whats-new/releases/", "clients/linux/shared/dactyl-open-settings.js"), ("site",)),
    (("site/src/components/window-layout.ts", "site/src/components/window-layout.test.mjs", "site/package.json"), ("mods",)),
    # core.yml, compat.yml, nix.yml, aur.yml and linux-packages.yml look at these
    (("core/", "packaging/", "flake.nix", "flake.lock"), ()),
    (("brand/", ".github/ISSUE_TEMPLATE/"), ()),
)
# the site check compares these with README.md
TRANSLATED = "README.*.md"
# no part reads them, wherever they are
UNREAD = ("*.md", "site/img/*")


def fits(path, pattern):
    return path.startswith(pattern) if pattern.endswith("/") else path == pattern


def parts_of(path):
    if fnmatch.fnmatchcase(path, TRANSLATED) and "/" not in path:
        return {"site"}
    # rex prints its SKILL.md, so that one is code
    if not path.startswith("tools/") and not path.endswith("/SKILL.md") and any(fnmatch.fnmatchcase(path, p) for p in UNREAD):
        return set()
    found = [parts for patterns, parts in RULES if any(fits(path, p) for p in patterns)]
    return set().union(*found) if found else set(PARTS)


def wanted(paths):
    return set().union(*map(parts_of, paths)) if paths else set(PARTS)


def main():
    paths = [] if sys.argv[1:] == ["--all"] else [os.fsdecode(p) for p in sys.stdin.buffer.read().split(b"\0") if p]
    run = wanted(paths)
    for part in PARTS:
        print(f"{part}={'true' if part in run else 'false'}")


if __name__ == "__main__":
    main()
