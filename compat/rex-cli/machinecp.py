"""rex cp: files between this machine and one dactyl-core reaches, and the last step of a copy on this machine

a copy is gathered in a hidden folder beside its destination and moved into place once all of it is there
"""
import base64
import os
import shutil
import stat
import tarfile
import tempfile

CHUNK = 4 << 20
PREFIX = ".rex-cp."


class CopyError(Exception):
    pass


HOME = r'''
home() {
  case $1 in
    "~") at=$HOME ;;
    "~/"*) at=$HOME/${1#"~/"} ;;
    /*) at=$1 ;;
    *) at=$HOME/$1 ;;
  esac
}
'''

# DEST COUNT -> folder, name (empty: DEST is a folder), a hidden folder on the same disk
BEGIN = HOME + r'''
home "$1"
case $at in */) into=1 ;; *) into= ;; esac
[ -d "$at" ] && into=1
if [ -n "$into" ]; then folder=$at name=
elif [ "$2" -gt 1 ]; then echo "with more than one SOURCE, DEST must be a directory" >&2; exit 2
else folder=$(dirname -- "$at") name=$(basename -- "$at"); fi
near=$folder
while [ ! -d "$near" ]; do
  [ -e "$near" ] && { echo "$near is not a directory" >&2; exit 1; }
  near=$(dirname -- "$near")
done
stage=$(mktemp -d "$near/.rex-cp.XXXXXX") || exit 1
printf '%s\0%s\0%s\0' "$folder" "$name" "$stage"
'''

APPEND = 'cat >>"$1/tar"'

# STAGE FOLDER NAME...
FINISH = r'''
stage=$1 folder=$2
shift 2
mkdir "$stage/x" && tar -xpof "$stage/tar" -C "$stage/x" || exit 1
rm -f "$stage/tar"
clash='for f do
  if [ -d "$f" ] && [ ! -L "$f" ]; then
    [ ! -L "$0/$f" ] || { echo "$0/$f: a directory cannot replace a link" >&2; exit 1; }
    [ -d "$0/$f" ] || [ ! -e "$0/$f" ]
  else [ ! -d "$0/$f" ] || [ -L "$0/$f" ]; fi || { echo "$0/$f: a file and a directory cannot replace each other" >&2; exit 1; }
done'
# mv and cp write through a link that is there
unlink='for f do [ ! -L "$0/$f" ] || rm -f "$0/$f" || exit 1; done'
for name do
  [ -e "$folder/$name" ] || [ -L "$folder/$name" ] || continue
  (cd "$stage/x" && find "./$name" -exec sh -c "$clash" "$folder" {} +) || exit 1
done
for name do
  (cd "$stage/x" && find "./$name" ! -type d -exec sh -c "$unlink" "$folder" {} +) || exit 1
done
mkdir -p "$folder" || exit 1
for name do
  if [ -d "$stage/x/$name" ] && [ -d "$folder/$name" ]; then cp -Rpf "$stage/x/$name/." "$folder/$name/" || exit 1
  else mv -f "$stage/x/$name" "$folder/$name" || exit 1; fi
done
'''

# RECURSIVE PATTERN... -> a hidden folder, then d or f and a name for each thing found. their archives are 1, 2, 3...
GATHER = HOME + r'''
deep=$1
shift
left=$#
while [ "$left" -gt 0 ]; do
  home "$1"
  shift
  left=$((left - 1))
  IFS=
  for f in $at; do
    [ -e "$f" ] || { echo "$f: no such file" >&2; exit 1; }
    set -- "$@" "$f"
  done
  unset IFS
done
for f do
  if [ -d "$f" ]; then [ -n "$deep" ] || { echo "$f is a directory (use -r)" >&2; exit 2; }
  elif [ ! -f "$f" ]; then echo "$f is not a file or a directory" >&2; exit 1; fi
done
stage=$(mktemp -d "${TMPDIR:-/tmp}/.rex-cp.XXXXXX") || exit 1
trap 'rm -rf "$stage"' EXIT
n=0
printf '%s\0' "$stage"
for f do
  n=$((n + 1))
  if [ -d "$f" ]; then
    name=$(cd -P "$f" && pwd) && tar -cf "$stage/$n" -C "$f/" . || exit 1
    case $f in */. | */.. | . | .. | */) ;; *) name=$f ;; esac
    printf 'd\0%s\0' "${name##*/}"
  else
    tar -chf "$stage/$n" -C "$(dirname -- "$f")" "./${f##*/}" || exit 1
    printf 'f\0%s\0' "${f##*/}"
  fi
done
trap - EXIT
'''

PART = 'dd if="$1/$2" bs=1048576 skip="$3" count=4 2>/dev/null'
CLEAN = 'case $1 in */.rex-cp.*) rm -rf -- "$1" ;; esac'


class Machine:
    def __init__(self, call, name):
        self.call, self.name = call, name

    def run(self, script, *args, data=None):
        params = {"on": self.name, "argv": ["sh", "-c", script, "rex-cp", *args], "timeout": 600}
        if data is not None:
            params["input"] = base64.b64encode(data).decode()
        done = self.call("machine.exec", params)
        if done.get("code") != 0:
            said = base64.b64decode(done.get("stderr") or "").decode(errors="replace").strip()
            raise CopyError(f"{self.name}: {said or ('it took too long there' if done.get('timed_out') else 'the copy failed there')}")
        if done.get("truncated"):
            raise CopyError(f"{self.name}: the answer was cut short")
        return base64.b64decode(done.get("stdout") or "")

    def clean(self, stage):
        try:
            self.run(CLEAN, stage)
        except Exception:
            pass


def is_plain(path):
    mode = os.stat(path).st_mode
    return stat.S_ISREG(mode) or stat.S_ISDIR(mode)


def base(path):
    name = os.path.basename(path.rstrip("/"))
    return name if name not in ("", ".", "..") else os.path.basename(os.path.realpath(path))


def owned_by_nobody(member):
    if not (member.isreg() or member.isdir() or member.issym() or member.islnk()):
        return None
    member.uid = member.gid = 0
    member.uname = member.gname = ""
    return member


def upload(machine, sources, dest, progress):
    folder, name, stage = (p.decode("utf-8", "surrogateescape")
                           for p in machine.run(BEGIN, dest, str(len(sources))).split(b"\0")[:3])
    try:
        names = [name or base(src) for src in sources]
        if len(set(names)) != len(names):
            raise CopyError("two sources have the same name")
        with tempfile.TemporaryFile() as held:
            with tarfile.open(fileobj=held, mode="w", format=tarfile.PAX_FORMAT) as tar:
                for src, to in zip(sources, names):
                    tar.add(os.path.realpath(src), arcname=to, filter=owned_by_nobody)
            total, sent = held.tell(), 0
            held.seek(0)
            while True:
                part = held.read(CHUNK)
                if not part:
                    break
                machine.run(APPEND, stage, data=part)
                sent += len(part)
                progress(f"{sent * 100 // total}% sent")
        machine.run(FINISH, stage, folder, *names)
    finally:
        machine.clean(stage)
    return [os.path.join(folder, n) for n in names]


def inside():
    """what may leave a machine's archive: each name once and below the folder, nothing through a link, no devices"""
    kinds = {}

    def check(member, path):
        name = os.path.normpath(member.name)
        above = [name[:i] for i, c in enumerate(name) if c == "/"]
        if os.path.isabs(member.name) or ".." in member.name.split("/") or any(kinds.get(a, "dir") != "dir" for a in above):
            raise CopyError(f"{member.name} leads out of the folder")
        if member.issym():
            kind = "link"
        elif member.isdir():
            kind = "dir"
        elif member.isreg() or member.islnk():
            kind = "file"
        else:
            return None
        if name in kinds and (kind, kinds[name]) != ("dir", "dir"):
            raise CopyError(f"{member.name} is there twice")
        if member.islnk() and kinds.get(os.path.normpath(member.linkname)) != "file":
            raise CopyError(f"{member.name} is a link to something else")
        kinds[name] = kind
        return tarfile.tar_filter(member, path).replace(mode=member.mode & 0o777, deep=False)

    return check


def download(machine, patterns, dest, recursive, progress):
    if not hasattr(tarfile, "tar_filter"):
        raise CopyError("copying from a machine needs a newer python (3.12, or a patched 3.8 to 3.11)")
    said = machine.run(GATHER, "1" if recursive else "", *patterns).split(b"\0")
    stage, said = said[0].decode("utf-8", "surrogateescape"), [x.decode("utf-8", "surrogateescape") for x in said[1:-1]]
    try:
        found = list(zip(said[::2], said[1::2]))
        if any(not name or "/" in name or name in (".", "..") for _, name in found):
            raise CopyError(f"{machine.name} named a file that cannot be written here")

        def fetch(n, to):
            kind, name = found[n]
            with tempfile.TemporaryFile() as held:
                at = 0
                while True:
                    part = machine.run(PART, stage, str(n + 1), str(at))
                    held.write(part)
                    at += 4
                    progress(f"{name}: {held.tell()} bytes received")
                    if len(part) < CHUNK:
                        break
                held.seek(0)
                folder = to if kind == "d" else to + ".d"
                os.mkdir(folder)
                with tarfile.open(fileobj=held) as tar:
                    tar.extractall(folder, filter=inside())
                if kind == "f":
                    got = os.path.join(folder, name)
                    if not os.path.isfile(got) or os.path.islink(got):
                        raise CopyError(f"{machine.name} sent something else than {name}")
                    os.rename(got, to)

        return put([(name, lambda to, n=n: fetch(n, to)) for n, (_, name) in enumerate(found)], dest)
    except (tarfile.TarError, EOFError) as e:
        raise CopyError(f"{machine.name} sent an archive that was refused: {e}")
    finally:
        machine.clean(stage)


def local(sources, dest):
    def fetch(src, to):
        if os.path.isdir(src):
            shutil.copytree(src, to, symlinks=True, ignore=lambda folder, names: [
                n for n in names if not os.path.islink(os.path.join(folder, n)) and not is_plain(os.path.join(folder, n))])
        else:
            shutil.copy2(src, to)
    return put([(base(src), lambda to, src=src: fetch(src, to)) for src in sources], dest)


def is_folder(path):
    """a folder itself, not a link to one"""
    return os.path.isdir(path) and not os.path.islink(path)


def clash(new, old):
    """the first place where a file and a directory would replace each other, or a directory a link"""
    if not os.path.lexists(old):
        return None
    folder = is_folder(new)
    if folder != is_folder(old):
        return old
    return next(filter(None, (clash(os.path.join(new, n), os.path.join(old, n)) for n in os.listdir(new))), None) if folder else None


def merge(new, old):
    if is_folder(new) and is_folder(old):
        for n in os.listdir(new):
            merge(os.path.join(new, n), os.path.join(old, n))
    else:
        os.replace(new, old)


def put(items, dest):
    """items are (name, write it to this path). all are written before the first one is moved into place"""
    into = os.path.isdir(dest) or dest.endswith("/")
    if not into and len(items) > 1:
        raise CopyError("with more than one SOURCE, DEST must be a directory")
    folder = dest if into else os.path.dirname(os.path.abspath(dest))
    targets = [os.path.join(dest, name) if into else dest for name, _ in items]
    if len(set(targets)) != len(targets):
        raise CopyError("two sources have the same name")
    near = os.path.abspath(folder)
    while not os.path.isdir(near):
        if os.path.lexists(near):
            raise CopyError(f"{near} is not a directory")
        near = os.path.dirname(near)
    stage = tempfile.mkdtemp(prefix=PREFIX, dir=near)
    try:
        held = [os.path.join(stage, str(n)) for n in range(len(items))]
        for (_, write), to in zip(items, held):
            write(to)
        for new, target in zip(held, targets):
            bad = clash(new, target)
            if bad and os.path.islink(bad):
                raise CopyError(f"{bad}: a directory cannot replace a link")
            if bad:
                raise CopyError(f"{bad}: a file and a directory cannot replace each other")
        os.makedirs(folder, exist_ok=True)
        for new, target in zip(held, targets):
            merge(new, target)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    return targets
