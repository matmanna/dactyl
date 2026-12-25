//! Guessing which command lines and variables carry a secret, so they are
//! never written to disk. A guess: docs/security.md lists what it misses.

use crate::terminals::Terminal;

/// In an option or variable name: its value is a secret.
const NAMES: &[&str] = &[
    "token",
    "secret",
    "passw",
    "passphrase",
    "credential",
    "apikey",
    "api-key",
    "api_key",
    "auth",
    "bearer",
    "private",
    "access-key",
    "access_key",
    "sshpass",
    "_pwd",
];

/// A name ending so says where something is, not what it is.
const POINTERS: &[&str] = &["sock", "file", "path", "dir"];

/// Headers whose value is a secret.
const HEADERS: &[&str] = &["authorization", "proxy-authorization", "x-api-key", "x-auth-token", "api-key", "cookie"];

/// How well-known keys start.
const PREFIXES: &[&str] = &[
    "sk-",
    "sk_live_",
    "rk_live_",
    "ghp_",
    "gho_",
    "ghu_",
    "ghs_",
    "ghr_",
    "github_pat_",
    "glpat-",
    "xoxb-",
    "xoxp-",
    "xoxa-",
    "xoxs-",
    "eyJ",
];

struct Word<'a> {
    text: &'a str,
    /// Part of an argument that holds a whole command, where `$NAME` is a reference.
    shell: bool,
}

/// The words of a command line. An argument with spaces in it (`sh -c "..."`,
/// a title, a header) is also read word by word.
fn words(argv: &[String]) -> Vec<Word<'_>> {
    let mut words = Vec::new();
    for arg in argv {
        let shell = arg.contains(char::is_whitespace);
        let parts = arg.split_whitespace().map(|part| if shell { part.trim_matches(['"', '\'', ';']) } else { part });
        words.extend(parts.filter(|text| !text.is_empty()).map(|text| Word { text, shell }));
    }
    words
}

/// Something to hide: not empty, and not a `$NAME` or `$(command)` the shell fills in.
fn literal(value: &str, shell: bool) -> bool {
    let reference = shell
        && value.trim_start_matches(['"', '\'']).strip_prefix('$').is_some_and(|rest| {
            let name = rest.trim_end_matches(['"', '\'', ';']).trim_start_matches('{').trim_end_matches('}');
            rest.starts_with('(') || (!name.is_empty() && name.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_'))
        });
    !value.is_empty() && !reference
}

fn secret_name(name: &str) -> bool {
    let name = name.to_ascii_lowercase();
    !POINTERS.iter().any(|end| name.ends_with(end))
        && (NAMES.iter().any(|part| name.contains(part)) || name == "--pass" || name == "--pwd")
}

/// A command line that looks like it carries a secret is never written down.
/// The test errs toward yes: a wrong yes costs one relaunch, a wrong no leaves a key on disk.
pub(crate) fn secret(argv: &[String]) -> bool {
    let words = words(argv);
    let mut programs: Vec<&str> = Vec::new();
    words.iter().enumerate().any(|(i, word)| {
        let next = words.get(i + 1);
        let next_literal = next.is_some_and(|next| literal(next.text, next.shell));
        let (name, value) = word.text.split_once('=').map_or((word.text, None), |(name, value)| (name, Some(value)));
        // --token=x and TOKEN=x, or --token x
        let valued = value.map_or(word.text.starts_with('-') && next_literal, |value| literal(value, word.shell));
        let named = !word.text.contains("://") && valued && secret_name(name);
        // base64 padding is not an assignment
        let bare = value.is_none_or(|value| value.bytes().all(|b| b == b'='));
        let found = named
            || url(word.text)
            || key(if bare { word.text } else { value.unwrap_or_default() })
            || header(&words[i..])
            || programs.iter().any(|program| option(program, word.text, next.map(|next| next.text)));
        let program = word.text.rsplit(['/', '\\']).next().unwrap_or(word.text);
        let stem = program.len().saturating_sub(4);
        let exe = program.get(stem..).is_some_and(|end| end.eq_ignore_ascii_case(".exe"));
        programs.push(if exe { &program[..stem] } else { program });
        found
    })
}

/// A variable whose value should not be written down.
fn secret_var(name: &str, value: &str) -> bool {
    (!value.is_empty() && secret_name(name)) || secret(&[value.into()])
}

/// `Authorization: Bearer x`, as one argument or as words of a shell line,
/// alone or attached to its option (`--header=Authorization: Bearer x`).
fn header(words: &[Word]) -> bool {
    let Some((name, rest)) = words[0].text.split_once(':') else { return false };
    let attached = ["--header=", "--proxy-header=", "-H"].iter().find_map(|option| name.strip_prefix(option));
    let name = attached.unwrap_or(name).trim_start_matches(['"', '\'']);
    if !HEADERS.iter().any(|header| name.eq_ignore_ascii_case(header)) {
        return false;
    }
    let scheme = |word: &str| ["bearer", "basic", "token"].iter().any(|s| word.eq_ignore_ascii_case(s));
    std::iter::once((rest, words[0].shell))
        .chain(words[1..].iter().map(|word| (word.text, word.shell)))
        .find(|(word, _)| !word.is_empty() && !scheme(word))
        .is_some_and(|(word, shell)| literal(word, shell))
}

/// Short options that take a password in one program and mean something else in others.
fn option(program: &str, word: &str, next: Option<&str>) -> bool {
    // the value of `-p`, attached or as the next word
    let value = |flag: &str| word.strip_prefix(flag).and_then(|rest| if rest.is_empty() { next } else { Some(rest) });
    match program {
        "mysql" | "mysqladmin" | "mysqldump" | "mysqlimport" | "mariadb" | "mariadb-dump" => {
            word.len() > 2 && word.starts_with("-p")
        }
        "sshpass" => value("-p").is_some(),
        "redis-cli" => value("-a").is_some(),
        "login" => value("-p").is_some(),
        "curl" => {
            let login = match word.strip_prefix('-').filter(|rest| !rest.starts_with('-')) {
                Some(letters) => curl_user(letters).and_then(|rest| if rest.is_empty() { next } else { Some(rest) }),
                None => value("--user").or_else(|| value("--proxy-user")),
            };
            login.is_some_and(|login| login.contains(':'))
        }
        _ => false,
    }
}

/// What follows `u` or `U` in curl's joined one-letter options (`su` in `-su me:x`).
/// The first letter that takes a value takes the rest of the word.
fn curl_user(letters: &str) -> Option<&str> {
    let at = letters.find(|c| "AbcCdDeEFhHKmoPQrtTuUwxXyYz".contains(c))?;
    letters[at..].strip_prefix(['u', 'U'])
}

/// `scheme://user:password@host`, a key as the user, or a secret in the query.
fn url(word: &str) -> bool {
    let Some((_, rest)) = word.split_once("://") else { return false };
    let authority = rest.split(['/', '?', '#']).next().unwrap_or_default();
    let login = authority
        .rsplit_once('@')
        .is_some_and(|(user, _)| user.split_once(':').is_some_and(|(_, password)| !password.is_empty()) || key(user));
    let query = rest.split(['?', '#', '&']).skip(1).filter_map(|pair| pair.split_once('=')).any(|(name, value)| {
        !value.is_empty() && (secret_name(name) || ["key", "sig", "signature"].contains(&name) || key(value))
    });
    login || query
}

fn key(word: &str) -> bool {
    let word = word.trim_matches(['"', '\'']);
    let plain = |extra: &[u8]| word.bytes().all(|b| b.is_ascii_alphanumeric() || extra.contains(&b));
    let known = PREFIXES.iter().any(|prefix| word.starts_with(prefix) && word.len() >= prefix.len() + 16);
    let aws =
        word.len() == 20 && word.starts_with("AKIA") && !word.bytes().any(|b| b.is_ascii_lowercase()) && plain(b"");
    // A UUID names something; it opens nothing. Session ids are often one with a word in front.
    let uuid = word.len() >= 36
        && word.as_bytes()[word.len() - 36..]
            .iter()
            .enumerate()
            .all(|(i, b)| if matches!(i, 8 | 13 | 18 | 23) { *b == b'-' } else { b.is_ascii_hexdigit() });
    // A key or a hash, not a word or a path.
    let opaque = word.len() >= 32
        && plain(b"_+=-")
        && word.bytes().any(|b| b.is_ascii_digit())
        && word.bytes().any(|b| b.is_ascii_alphabetic())
        && !uuid;
    known || aws || opaque || word.starts_with("-----BEGIN")
}

impl Terminal {
    /// Empties whatever looks like it holds a secret, for the copy that goes to
    /// disk. True if anything changed.
    pub(crate) fn withhold_secrets(&mut self) -> bool {
        let text = |text: &mut String| {
            let found = !text.is_empty() && secret(std::slice::from_ref(text));
            if found {
                text.clear();
            }
            found
        };
        let argv = |argv: &mut Vec<String>| {
            let found = secret(argv);
            if found {
                argv.clear();
            }
            found
        };
        let mut changed = argv(&mut self.argv);
        if let Some(front) = &mut self.foreground {
            changed |= argv(&mut front.argv);
        }
        let vars = self.restart_env.len();
        self.restart_env.retain(|name, value| !secret_var(name, value));
        if self.restart_env.len() != vars {
            self.withheld_env = true;
            changed = true;
        }
        changed |= text(&mut self.title);
        for status in self.status.iter_mut().chain(self.records.values_mut()) {
            changed |= text(&mut status.title);
            changed |= text(&mut status.msg);
        }
        if let Some(resume) = &mut self.resume {
            changed |= resume.withhold_secrets();
        }
        changed
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn line(line: &str) -> Vec<String> {
        line.split(' ').map(Into::into).collect()
    }

    #[test]
    fn command_lines_that_look_like_they_carry_a_secret() {
        for text in [
            "curl --token=abc https://example.com",
            "curl --api-key abc",
            "env GITHUB_TOKEN=abc gh run watch",
            "API_KEY=abc ./run",
            "mysql --password=hunter2",
            "mysql -u root -phunter2 shop",
            "/usr/bin/mariadb-dump -phunter2 shop",
            "sshpass -p hunter2 ssh me@box",
            "sshpass -phunter2 ssh me@box",
            "docker login -u me -p hunter2",
            "redis-cli -a hunter2 ping",
            "curl -u me:hunter2 https://example.com",
            "curl -su me:hunter2 https://example.com",
            "curl -fsSLume:hunter2 https://example.com",
            "curl -U me:hunter2 -x proxy https://example.com",
            "curl --proxy-user me:hunter2 https://example.com",
            "C:\\mysql\\bin\\mysql.exe -phunter2 shop",
            "curl.EXE -u me:hunter2 https://example.com",
            "sshpass.exe -p hunter2 ssh me@box",
            "redis-cli.exe -a hunter2 ping",
            "tool --pass hunter2",
            "env MYSQL_PWD=hunter2 mysql",
            "psql postgres://me:hunter2@db/prod",
            "git clone https://ghp_0123456789abcdefghijABCDEFGHIJ012345@github.com/a/b",
            "curl https://example.com/x?page=2&access_token=abc",
            "curl https://example.com/x?key=abc",
            "tool ghp_0123456789abcdefghijABCDEFGHIJ012345",
            "tool --id=AKIAIOSFODNN7EXAMPLE",
            "tool 0123456789abcdef0123456789abcdef",
            "tool eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln",
            "tool --password=$abc",
        ] {
            assert!(secret(&line(text)), "{text}");
        }
        for argv in [
            vec!["curl", "-H", "Authorization: Bearer abc", "https://example.com"],
            vec!["curl", "-H", "X-Api-Key:abc"],
            vec!["wget", "--header=Authorization: Bearer abc", "https://example.com"],
            vec!["curl", "-HCookie: id=abc", "https://example.com"],
            vec!["curl", "--proxy-header=Proxy-Authorization: Basic abc", "https://example.com"],
            vec!["sh", "-c", "wget --header='Authorization: Bearer abc' https://example.com"],
            vec!["C:\\Program Files\\MySQL\\mysql.exe", "-phunter2"],
            vec!["sh", "-c", "PGPASSWORD=hunter2 psql -h db"],
            vec!["sh", "-c", "curl -H 'Authorization: token abc' https://example.com"],
            vec!["zsh", "-c", "cd /srv; mysql -phunter2"],
            vec!["tool --token abc"],
        ] {
            assert!(secret(&argv.iter().map(|w| w.to_string()).collect::<Vec<_>>()), "{argv:?}");
        }
        for text in [
            "npm run dev",
            "ssh -p 2222 me@box",
            "mysql -u root -p shop",
            "mysql -P 3307 -h db",
            "mkdir -p /srv/x",
            "docker run -p 80:80 nginx",
            "git clone https://example.com/a/b.git",
            "curl https://me@example.com/",
            "curl -u me https://example.com/",
            "curl -su me https://example.com/",
            "curl -sofu https://example.com/",
            "curl -fsSL https://example.com/",
            "wget --header=Accept:text/html https://example.com/",
            "mysql.exe -u root -p shop",
            ".exe -phunter2",
            "curl https://example.com/x?page=2",
            "tool --no-auth",
            "tool --token-file /run/secrets/t",
            "env SSH_AUTH_SOCK=/run/user/1/ssh ssh box",
            "tail -f /var/log/0123456789abcdef0123456789abcdef.log",
            "claude --resume 0f8fad5b-d9cb-469f-a165-70867728950e",
            "amp threads continue T-0f8fad5b-d9cb-469f-a165-70867728950e",
            "sleep 600",
        ] {
            assert!(!secret(&line(text)), "{text}");
        }
        for text in [
            "curl -H \"Authorization: Bearer $TOKEN\" https://example.com",
            "wget --header=\"Authorization: Bearer $TOKEN\" https://example.com",
            "GITHUB_TOKEN=$(gh auth token) ./run",
            "export API_KEY=\"${KEY}\"; ./run",
            "fix the auth tests",
        ] {
            assert!(!secret(&["sh".into(), "-c".into(), text.into()]), "{text}");
        }
    }

    #[test]
    fn a_terminal_loses_only_what_looks_secret() {
        let mut registry = crate::terminals::Registry::default();
        let new = crate::terminals::NewTerminal { argv: line("sleep 600"), cwd: "/".into(), ..Default::default() };
        let id = registry.create(new, 0).unwrap();
        let t = registry.terminals.get_mut(&id).unwrap();
        t.restart_env = [("PATH".into(), "/usr/bin:/bin".into()), ("SSH_AUTH_SOCK".into(), "/run/agent".into())].into();
        t.title = "~/projects/auth".into();
        let before = t.clone();
        assert!(!t.withhold_secrets());
        assert_eq!(*t, before);
        t.restart_env.insert("GH_TOKEN".into(), "abc".into());
        t.restart_env.insert("DB".into(), "postgres://me:hunter2@db/x".into());
        t.title = "mysql -phunter2".into();
        assert!(t.withhold_secrets());
        assert_eq!((t.restart_env.len(), t.withheld_env, t.title.as_str()), (2, true, ""));
        assert_eq!(t.argv, before.argv);
    }
}
