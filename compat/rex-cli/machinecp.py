"""rex cp: files between this machine and one dactyl-core reaches, and the last step of a copy on this machine

a copy is gathered in a hidden folder beside its destination and moved into place once all of it is there
"""
import base64
import contextlib
import os
import re
import shutil
import stat
import tarfile
import tempfile
import time

CHUNK = 4 << 20
BLOCK = 64 << 10
# seconds one piece should take: typing in a terminal of that machine waits behind it
PIECE = 0.35
STEP = 120
# the most the core gives one step, which it ends together with all it started
LONGEST = 600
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

# DEST COUNT -> folder, name (empty: DEST is a folder), the nearest folder that is there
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
near=$(cd -P -- "$near" && pwd && echo x) || exit 1
printf '%s\0%s\0%s\0' "$folder" "$name" "${near%??}"
'''

TEMPORARY = 'near=$(cd -P -- "${TMPDIR:-/tmp}" && pwd && echo x) || exit 1; printf %s "${near%??}"'

# STAGE
MAKE = 'umask 077; mkdir -- "$1" && echo "*" >"$1/.gitignore" && : >"$1/tar"'

# wc reads the whole file on some systems
SIZE = r'''
size() { set -- $(ls -lnL "$1"); echo "${5:-0}"; }
'''

# STAGE OFFSET. a piece sent again takes the place of what the first try left
APPEND = SIZE + r'''
size=$(size "$1/tar")
[ "$size" -ge "$2" ] || { echo "a part of the copy is missing there" >&2; exit 1; }
[ "$size" -eq "$2" ] || dd if=/dev/null of="$1/tar" bs=1 seek="$2" count=0 2>/dev/null || exit 1
cat >>"$1/tar"
'''

# rm and mv need to write in a folder they remove or move
FOLDERS = r'''
wipe() { find "$1" -type d ! -perm -700 -exec chmod u+rwx {} \; 2>/dev/null; rm -rf -- "$1" 2>/dev/null; }
move() {
  if [ -d "$1" ] && [ ! -w "$1" ]; then chmod u+w "$1" && mv -f "$1" "$2" && chmod u-w "$2"
  else mv -f "$1" "$2"; fi
}
'''

# STAGE SIZE
UNPACK = SIZE + FOLDERS + r'''
[ "$(size "$1/tar")" -eq "$2" ] || { echo "a part of the copy is missing there" >&2; exit 1; }
wipe "$1/x"
mkdir "$1/x" && tar -xpof "$1/tar" -C "$1/x"
'''

# STAGE FOLDER NAME... -> the names they were given: NAME, or NAME-2 and so on when that is taken
PLACE = FOLDERS + r'''
stage=$1 folder=$2
shift 2
mkdir "$stage/placing.$$" || exit 1
mkdir -p "$folder" || exit 1
taken() { [ -e "$folder/$to" ] || [ -L "$folder/$to" ]; }
for name do
  stem=$name end= n=1 to=$name
  if [ ! -d "$stage/x/$name" ]; then case $name in ?*.*) stem=${name%.*} end=.${name##*.} ;; esac; fi
  while :; do
    if ! taken; then
      if [ -d "$stage/x/$name" ]; then move "$stage/x/$name" "$folder/$to" || exit 1; break; fi
      ln "$stage/x/$name" "$folder/$to" 2>/dev/null && break
      taken || { move "$stage/x/$name" "$folder/$to" || exit 1; break; }
    fi
    n=$((n + 1)) to=$stem-$n$end
  done
  printf '%s\0' "$to"
done
'''

# STAGE FOLDER NAME...
FINISH = FOLDERS + r'''
stage=$1 folder=$2
shift 2
mkdir "$stage/placing.$$" || exit 1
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
  else move "$stage/x/$name" "$folder/$name" || exit 1; fi
done
'''

# STAGE RECURSIVE PATTERN... -> d or f, a name, its archive's size and a file's own size for each thing found. their archives are 1, 2, 3...
GATHER = HOME + SIZE + r'''
stage=$1 deep=$2
shift 2
left=$#
while [ "$left" -gt 0 ]; do
  home "$1"
  shift
  left=$((left - 1))
  # a name such as [id].tsx is a pattern too
  [ -e "$at" ] && set -- "$@" "$at" && continue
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
trap 'rm -rf "$stage"' EXIT
# what ends this one signals its rm too
trap 'trap "" HUP INT TERM; exit 1' HUP INT TERM
n=0
for f do
  n=$((n + 1))
  if [ -d "$f" ]; then
    name=$(cd -P "$f" && pwd) && tar -cf "$stage/$n" -C "$f/" . || exit 1
    case $f in */. | */.. | . | .. | */) ;; *) name=$f ;; esac
    printf 'd\0%s\0%d\0\0' "${name##*/}" "$(size "$stage/$n")"
  else
    # tar takes a backslash in a name for an escape
    ln -s "$f" "$stage/file" && tar -chf "$stage/$n" -C "$stage" file && rm -f "$stage/file" || exit 1
    printf 'f\0%s\0%d\0%d\0' "${f##*/}" "$(size "$stage/$n")" "$(size "$f")"
  fi
done
trap - EXIT
'''

# STAGE N SKIP COUNT, the last two in blocks
PART = 'dd if="$1/$2" bs=65536 skip="$3" count="$4" 2>/dev/null'
# what a stopped copy still had running there can write for a moment
# STAGE. ends well only when it is gone
CLEAN = FOLDERS + '''
LC_ALL=C name=${1##*/}
hex=${name#.rex-cp.}
case $hex in *[!0-9a-f]*) exit 2 ;; esac
[ "$name" = ".rex-cp.$hex" ] && [ "${#hex}" -eq 16 ] && [ ! -L "$1" ] || exit 2
case $1 in *//* | */./* | */../*) exit 2 ;; /*) ;; *) exit 2 ;; esac
for n in 1 2 3 4 5; do
  # one that moves files out of it may still be at work after its line was lost
  busy=
  for at in "$1"/placing.*; do [ -d "$at" ] && kill -0 "${at##*.}" 2>/dev/null && busy=1; done
  [ -n "$busy" ] || wipe "$1"
  [ -e "$1" ] || exit 0
  sleep 1
done
exit 1'''
OURS = re.compile(r"/(?:.*/)?\.rex-cp\.[0-9a-f]{16}", re.S)


def named(*names):
    """a name goes there as JSON"""
    for name in names:
        try:
            name.encode()
        except UnicodeEncodeError:
            raise CopyError(f"{ascii(name)[1:-1]}: only a name that is valid UTF-8 can be sent to another machine")


class Machine:
    def __init__(self, call, name, again=None, holds=lambda stage: None):
        """again(error, tries) waits and returns True when a step that can be repeated should be. holds(stage) is
        told of a hidden folder before it is made there, and holds(None) once it is gone"""
        self.call, self.name, self.again, self.holds = call, name, again, holds

    def repeat(self, script, *args, data=None, timeout=LONGEST, doing=None):
        tries = 0
        while True:
            try:
                return self.run(script, *args, data=data, timeout=timeout, doing=doing)
            except CopyError:
                raise
            except Exception as e:
                tries += 1
                if not self.again or not self.again(e, tries):
                    raise

    def run(self, script, *args, data=None, timeout=LONGEST, doing=None):
        named(*args)
        params = {"on": self.name, "argv": ["sh", "-c", script, "rex-cp", *args], "timeout": timeout}
        if data is not None:
            params["input"] = base64.b64encode(data).decode()
        done = self.call("machine.exec", params)
        if done.get("timed_out"):
            raise CopyError(f"{self.name}: {doing or 'a step of the copy'} took longer than {timeout // 60} minutes there"
                            + (". Copy it in smaller parts" if doing else ""))
        if done.get("code") != 0:
            said = base64.b64decode(done.get("stderr") or "").decode(errors="replace").strip()
            raise CopyError(f"{self.name}: {said or 'the copy failed there'}")
        if done.get("truncated"):
            raise CopyError(f"{self.name}: the answer was cut short")
        return base64.b64decode(done.get("stdout") or "")

    @contextlib.contextmanager
    def stage(self, near):
        path = re.sub("/+", "/", near + "/") + PREFIX + os.urandom(8).hex()
        named(path)
        try:
            self.holds(path)
            self.run(MAKE, path)
            yield path
        finally:
            if self.clean(path):
                self.holds(None)

    def clean(self, stage, timeout=LONGEST):
        """whether it is gone"""
        try:
            if not OURS.fullmatch(stage):
                return False
            self.run(CLEAN, stage, timeout=timeout)
            return True
        except Exception:
            return False


class Pace:
    """how much to send at once, from what the last piece showed the line to carry"""

    def __init__(self):
        self.size, self.least = BLOCK, None

    def took(self, seconds, full=True):
        self.least = seconds if self.least is None else min(self.least, seconds)
        if full:
            fits = self.size * PIECE / max(seconds - self.least, 0.001)
            self.size = max(BLOCK, int(min(fits, self.size * 2, CHUNK)) // BLOCK * BLOCK)


class Sender:
    """the file a tar is written to: it goes to the machine in pieces, and none of it is kept here"""

    def __init__(self, machine, stage, sent):
        self.machine, self.stage, self.sent = machine, stage, sent
        self.held, self.at, self.pace, self.over = bytearray(), 0, Pace(), False

    def write(self, data):
        if self.over:
            return len(data)
        self.held += data
        while len(self.held) >= self.pace.size:
            self.piece(self.pace.size)
        return len(data)

    def piece(self, size):
        data = bytes(self.held[:size])
        began = time.monotonic()
        self.machine.repeat(APPEND, self.stage, str(self.at), data=data, timeout=STEP)
        self.pace.took(time.monotonic() - began)
        del self.held[:size]
        self.at += len(data)
        self.sent(self.at)

    def finish(self):
        if self.held:
            self.piece(len(self.held))


def weight(path):
    """bytes a tar of path takes, about, and those of its files"""
    def one(p):
        st = os.lstat(p)
        return st.st_size if stat.S_ISREG(st.st_mode) else 0
    path = os.path.realpath(path)
    n, size = 1, one(path)
    for top, folders, files in os.walk(path):
        n += len(folders) + len(files)
        size += sum(one(os.path.join(top, name)) for name in folders + files)
    return 1024 * n + size, size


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


def upload(machine, sources, dest, progress, keep=False, placing=lambda: None):
    """progress(text, archive bytes so far, those in all, bytes of the files or None while they are not known). keep gives a name that is taken there a number instead of
    replacing what has it. placing() is called once nothing may stop the copy any more"""
    folder, name, near = (p.decode("utf-8", "surrogateescape")
                          for p in machine.run(BEGIN, dest, str(len(sources))).split(b"\0")[:3])
    with machine.stage(near) as stage:
        names = [name or base(src) for src in sources]
        if len(set(names)) != len(names):
            raise CopyError("two sources have the same name")
        named(*names)
        total, size = map(sum, zip(*map(weight, sources)))

        def sent(at):
            progress(f"{min(at * 100 // max(total, 1), 100)}% sent", min(at, total), total, size)

        out = Sender(machine, stage, sent)
        with tarfile.open(fileobj=out, mode="w|", bufsize=BLOCK, format=tarfile.PAX_FORMAT) as tar:
            try:
                for src, to in zip(sources, names):
                    tar.add(os.path.realpath(src), arcname=to, filter=owned_by_nobody)
            except BaseException:
                # closing it writes what is left
                out.over = True
                raise
        out.finish()
        progress("100% sent", total, total, size)
        machine.repeat(UNPACK, stage, str(out.at), doing="unpacking")
        placing()
        if keep:
            names = [n.decode("utf-8", "surrogateescape") for n in machine.run(PLACE, stage, folder, *names).split(b"\0")[:-1]]
        else:
            machine.run(FINISH, stage, folder, *names)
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


def download(machine, patterns, dest, recursive, progress, keep=False, placing=lambda: None):
    if not hasattr(tarfile, "tar_filter"):
        raise CopyError("copying from a machine needs a newer python (3.12, or a patched 3.8 to 3.11)")
    try:
        with machine.stage(machine.run(TEMPORARY).decode("utf-8", "surrogateescape")) as stage:
            return fetched(machine, stage, patterns, dest, recursive, progress, keep, placing)
    except (tarfile.TarError, EOFError) as e:
        raise CopyError(f"{machine.name} sent an archive that was refused: {e}")


def fetched(machine, stage, patterns, dest, recursive, progress, keep, placing):
    said = [x.decode("utf-8", "surrogateescape") for x in machine.run(GATHER, stage, "1" if recursive else "", *patterns, doing="packing").split(b"\0")[:-1]]
    found = list(zip(said[::4], said[1::4], map(int, said[2::4])))
    sizes = said[3::4]
    if any(not name or "/" in name or name in (".", "..") for _, name, _ in found):
        raise CopyError(f"{machine.name} named a file that cannot be written here")
    total, pace, before = sum(size for _, _, size in found), Pace(), 0
    # a folder there is not walked only to know its size
    known, got_size = sum(map(int, sizes)) if all(sizes) else None, 0

    def fetch(n, to):
        nonlocal before, got_size
        kind, name, size = found[n]
        with tempfile.TemporaryFile(dir=os.path.dirname(to)) as held:
            while held.tell() < size:
                blocks, began = pace.size // BLOCK, time.monotonic()
                part = machine.repeat(PART, stage, str(n + 1), str(held.tell() // BLOCK), str(blocks), timeout=STEP)
                if len(part) != min(blocks * BLOCK, size - held.tell()):
                    raise CopyError(f"{machine.name} sent only a part of {name}")
                pace.took(time.monotonic() - began, len(part) == blocks * BLOCK)
                held.write(part)
                progress(f"{name}: {held.tell()} bytes received", before + held.tell(), total, known)
            before += size
            held.seek(0)
            folder = to if kind == "d" else to + ".d"
            os.mkdir(folder)
            with tarfile.open(fileobj=held, mode="r:") as tar:
                got_size += sum(member.size for member in tar if member.isreg())
                tar.extractall(folder, filter=inside())
            if kind == "f":
                got = os.path.join(folder, "file")
                if not os.path.isfile(got) or os.path.islink(got):
                    raise CopyError(f"{machine.name} sent something else than {name}")
                os.rename(got, to)

    made = put([(name, lambda to, n=n: fetch(n, to)) for n, (_, name, _) in enumerate(found)], dest, keep, placing)
    progress("", total, total, got_size)
    return made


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


def move(new, to):
    """a folder that may not be written in cannot be moved to another one either"""
    mode = stat.S_IMODE(os.lstat(new).st_mode)
    closed = is_folder(new) and not os.access(new, os.W_OK)
    if closed:
        os.chmod(new, mode | stat.S_IWUSR)
    os.replace(new, to)
    if closed:
        os.chmod(to, mode)


def wipe(path):
    for top, folders, _ in os.walk(path):
        for name in folders:
            inner = os.path.join(top, name)
            if not os.path.islink(inner) and not os.access(inner, os.R_OK | os.W_OK | os.X_OK):
                os.chmod(inner, 0o700)
    shutil.rmtree(path, ignore_errors=True)


def merge(new, old):
    if is_folder(new) and is_folder(old):
        if not os.access(new, os.W_OK):
            os.chmod(new, 0o700)
        for n in os.listdir(new):
            merge(os.path.join(new, n), os.path.join(old, n))
    else:
        move(new, old)


def place(new, folder, name):
    """moves new into folder as name, or as name-2 and so on when that is taken. returns where it is"""
    stem, end = (name, "") if is_folder(new) else os.path.splitext(name)
    n = 1
    while True:
        to = os.path.join(folder, name if n == 1 else f"{stem}-{n}{end}")
        n += 1
        if os.path.lexists(to):
            continue
        try:
            if is_folder(new):
                # an empty folder of ours is the one thing a folder can replace
                os.mkdir(to)
                try:
                    move(new, to)
                except OSError:
                    os.rmdir(to)
                    raise
            else:
                try:
                    os.link(new, to, follow_symlinks=False)
                except FileExistsError:
                    raise
                except (OSError, NotImplementedError):
                    if os.path.lexists(to):
                        continue
                    os.rename(new, to)
            return to
        except FileExistsError:
            continue


def put(items, dest, keep=False, placing=lambda: None):
    """items are (name, write it to this path). all are written before the first one is moved into place"""
    into = os.path.isdir(dest) or dest.endswith("/")
    if not into and len(items) > 1:
        raise CopyError("with more than one SOURCE, DEST must be a directory")
    folder = dest if into else os.path.dirname(os.path.abspath(dest))
    targets = [os.path.join(dest, name) if into else dest for name, _ in items]
    if len(set(targets)) != len(targets) and not keep:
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
        placing()
        if keep:
            os.makedirs(folder, exist_ok=True)
            return [place(new, folder, os.path.basename(target)) for new, target in zip(held, targets)]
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
        wipe(stage)
    return targets
