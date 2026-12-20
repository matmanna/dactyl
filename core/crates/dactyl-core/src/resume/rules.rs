//! `[[resume.rule]]` in the config: which commands may start again after a
//! loss, and the foreground command line kept for programs that never report.

use super::{Identity, Record, Resume};
use crate::foreground::Foreground;
use serde::{Deserialize, Serialize};

#[derive(Deserialize, Default)]
pub struct Settings {
    /// Checked in order; the first whose `match` fits decides.
    #[serde(default)]
    pub rule: Vec<Rule>,
}

#[derive(Clone, Debug, Deserialize, PartialEq)]
#[serde(deny_unknown_fields)]
pub struct Rule {
    /// The command line, word by word. `*` is any one word; as the last word,
    /// any words or none. The first word also fits a path that ends in it.
    #[serde(rename = "match")]
    pub words: Vec<String>,
    pub action: Action,
}

#[derive(Clone, Copy, Debug, Deserialize, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Action {
    /// Start it again after a loss even though it never reported. A report is allowed too.
    Relaunch,
    /// A reported resume may start: what happens anyway when no rule fits.
    Allow,
    /// Never start it again, reported or not.
    #[serde(alias = "deny")]
    Never,
}

impl Rule {
    fn fits(&self, argv: &[String]) -> bool {
        let Some((last, head)) = self.words.split_last() else { return false };
        let (fixed, rest) = if last == "*" { (head, true) } else { (&self.words[..], false) };
        if argv.len() < fixed.len() || (!rest && argv.len() != fixed.len()) {
            return false;
        }
        let name = |word: &str| word.rsplit(['/', '\\']).next().unwrap_or(word).to_owned();
        fixed
            .iter()
            .zip(argv)
            .enumerate()
            .all(|(i, (want, have))| want == "*" || want == have || (i == 0 && *want == name(have)))
    }
}

/// What the first fitting rule says. A script started through its interpreter
/// (`node /usr/bin/npm run dev`) also fits the rule for the script itself.
pub(super) fn action(rules: &[Rule], argv: &[String]) -> Option<Action> {
    let script = argv.get(1).filter(|word| std::path::Path::new(word).is_absolute()).map(|_| &argv[1..]);
    rules.iter().find(|rule| rule.fits(argv) || script.is_some_and(|script| rule.fits(script))).map(|rule| rule.action)
}

/// The command line as words. Some programs replace theirs with one string
/// (node tools set a title: `npm run dev` shows as the single word "npm run dev");
/// that string is split at spaces, the only form it can be started from again.
fn command(argv: &[String]) -> Vec<String> {
    match argv {
        [title] if title.contains(' ') && !std::path::Path::new(title).is_absolute() => {
            title.split_ascii_whitespace().map(Into::into).collect()
        }
        _ => argv.to_vec(),
    }
}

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
];

/// How well-known keys start.
const PREFIXES: &[&str] = &[
    "sk-",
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

/// A command line that looks like it carries a secret is never written down.
/// The test errs toward yes: a wrong yes costs one relaunch, a wrong no leaves a key on disk.
pub(super) fn secret(argv: &[String]) -> bool {
    argv.iter().enumerate().any(|(i, word)| {
        let (name, value) = word.split_once('=').map_or((word.as_str(), None), |(name, value)| (name, Some(value)));
        let name = name.to_ascii_lowercase();
        // --token=x and TOKEN=x, or --token x
        let valued = value.map_or(word.starts_with('-') && argv.len() > i + 1, |value| !value.is_empty());
        (valued && NAMES.iter().any(|part| name.contains(part))) || key(word) || value.is_some_and(key)
    })
}

fn key(word: &str) -> bool {
    let word = word.trim_matches(['"', '\'']);
    let plain = |extra: &[u8]| word.bytes().all(|b| b.is_ascii_alphanumeric() || extra.contains(&b));
    let known = PREFIXES.iter().any(|prefix| word.starts_with(prefix) && word.len() >= prefix.len() + 16);
    let aws =
        word.len() == 20 && word.starts_with("AKIA") && !word.bytes().any(|b| b.is_ascii_lowercase()) && plain(b"");
    // scheme://user:password@host
    let login = word
        .split_once("://")
        .and_then(|(_, rest)| rest.split(['/', '?', '#']).next()?.rsplit_once('@'))
        .is_some_and(|(user, _)| user.contains(':'));
    // A UUID names something; it opens nothing.
    let uuid = word.len() == 36
        && word
            .bytes()
            .enumerate()
            .all(|(i, b)| if matches!(i, 8 | 13 | 18 | 23) { b == b'-' } else { b.is_ascii_hexdigit() });
    // A key or a hash, not a word or a path.
    let opaque = word.len() >= 32
        && plain(b"_+=-")
        && word.bytes().any(|b| b.is_ascii_digit())
        && word.bytes().any(|b| b.is_ascii_alphabetic())
        && !uuid;
    known || aws || login || opaque || word.starts_with("-----BEGIN")
}

/// The foreground command a `relaunch` rule fitted, kept for the next loss.
#[derive(Clone, Deserialize, PartialEq, Serialize)]
pub(super) struct Seen {
    pub owner: Identity,
    /// Empty: withheld, because the command line looked like it carried a secret.
    pub argv: Vec<String>,
    pub cwd: String,
    pub gone_since: Option<u64>,
}

/// Why a lost program gets a shell instead, when that is worth a line in the log.
pub(super) const NEVER: &str = "a resume rule says never";
pub(super) const WITHHELD: &str = "its command line looked like it carried a secret, so it was not kept";

impl Resume {
    /// Follows a kept terminal's foreground program: one a `relaunch` rule
    /// fits is kept, and dropped when the rule no longer fits it.
    pub(crate) fn observe(&mut self, front: &Foreground, owner: Identity, idle: bool, rules: &[Rule]) -> bool {
        let argv = command(&front.argv);
        if !idle && action(rules, &argv) == Some(Action::Relaunch) {
            let argv = if secret(&argv) { Vec::new() } else { argv };
            let seen = Seen { owner, argv, cwd: front.cwd.clone(), gone_since: None };
            return self.seen.replace(seen.clone()) != Some(seen);
        }
        self.seen.take_if(|seen| seen.owner == owner).is_some()
    }

    /// The record to launch: a report the rules allow, else the kept
    /// foreground command while a `relaunch` rule still fits it.
    pub(super) fn chosen(&self, rules: &[Rule]) -> Result<Record, Option<&'static str>> {
        if let Some(record) = self.choice() {
            let never = action(rules, &record.argv) == Some(Action::Never);
            return if never { Err(Some(NEVER)) } else { Ok(record.clone()) };
        }
        let seen = self.seen.as_ref().ok_or(None)?;
        if seen.argv.is_empty() {
            return Err(Some(WITHHELD));
        }
        match action(rules, &seen.argv) {
            Some(Action::Relaunch) => Ok(Record {
                owner: seen.owner,
                // Under a shell, the shell comes back when it ends, as for a report from there.
                ancestors: self.root.filter(|root| *root != seen.owner).into_iter().collect(),
                argv: seen.argv.clone(),
                reported_cwd: None,
                owner_cwd: Some(seen.cwd.clone()),
                gone_since: None,
            }),
            Some(Action::Never) => Err(Some(NEVER)),
            _ => Err(None),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn words(line: &str) -> Vec<String> {
        line.split(' ').map(Into::into).collect()
    }

    fn rules(list: &[(&str, Action)]) -> Vec<Rule> {
        list.iter().map(|(line, action)| Rule { words: words(line), action: *action }).collect()
    }

    #[test]
    fn the_first_fitting_rule_decides_and_nothing_fits_by_default() {
        let set = rules(&[
            ("npm run dev", Action::Relaunch),
            ("psql *", Action::Never),
            ("ssh * uptime", Action::Allow),
            ("ssh *", Action::Relaunch),
        ]);
        for (line, expected) in [
            ("npm run dev", Some(Action::Relaunch)),
            ("/usr/bin/npm run dev", Some(Action::Relaunch)),
            ("node /usr/bin/npm run dev", Some(Action::Relaunch)),
            ("node npm run dev", None),
            ("npm run dev --host", None),
            ("npm run", None),
            ("psql", Some(Action::Never)),
            ("psql -h db prod", Some(Action::Never)),
            ("ssh box uptime", Some(Action::Allow)),
            ("ssh box", Some(Action::Relaunch)),
            ("mosh box", None),
        ] {
            assert_eq!(action(&set, &words(line)), expected, "{line}");
            assert_eq!(action(&[], &words(line)), None, "{line}");
        }
        let config: crate::config::Config = toml::from_str(
            "[[resume.rule]]\nmatch = ['a', '*']\naction = 'relaunch'\n[[resume.rule]]\nmatch = ['*']\naction = 'deny'",
        )
        .unwrap();
        assert_eq!(config.resume.rule, rules(&[("a *", Action::Relaunch), ("*", Action::Never)]));
        assert!(toml::from_str::<crate::config::Config>("[[resume.rule]]\nmatch = ['a']\naction = 'maybe'").is_err());
    }

    #[test]
    fn a_command_line_replaced_by_a_title_is_split_at_spaces() {
        assert_eq!(command(&["npm run dev".into()]), words("npm run dev"));
        assert_eq!(command(&["/opt/my app/run".into()]), ["/opt/my app/run"]);
        assert_eq!(command(&["tool".into(), "two words".into()]), ["tool", "two words"]);
    }

    #[test]
    fn command_lines_that_look_like_they_carry_a_secret() {
        for line in [
            "curl --token=abc https://example.com",
            "curl --api-key abc",
            "env GITHUB_TOKEN=abc gh run watch",
            "mysql --password=hunter2",
            "psql postgres://me:hunter2@db/prod",
            "tool ghp_0123456789abcdefghijABCDEFGHIJ012345",
            "tool --id=AKIAIOSFODNN7EXAMPLE",
            "tool 0123456789abcdef0123456789abcdef",
            "tool eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.c2ln",
        ] {
            assert!(secret(&words(line)), "{line}");
        }
        for line in [
            "npm run dev",
            "ssh -p 2222 me@box",
            "git clone https://example.com/a/b.git",
            "curl https://me@example.com/",
            "tool --no-auth",
            "tail -f /var/log/0123456789abcdef0123456789abcdef.log",
            "claude --resume 0f8fad5b-d9cb-469f-a165-70867728950e",
            "sleep 600",
        ] {
            assert!(!secret(&words(line)), "{line}");
        }
    }
}
