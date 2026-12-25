//! `[[resume.rule]]` in the config: which commands may start again after a
//! loss, and the foreground command line kept for programs that never report.

use super::{Identity, Record, Resume};
use crate::foreground::Foreground;
use crate::secrets::secret;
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
pub(super) const ENV_WITHHELD: &str = "a variable it was given looked like a secret, so it was not kept";

impl Resume {
    /// Follows a kept terminal's foreground program: one a `relaunch` rule
    /// fits is kept, and dropped when the rule no longer fits it.
    pub(crate) fn observe(&mut self, front: &Foreground, owner: Identity, idle: bool, rules: &[Rule]) -> bool {
        // a program being ended loses its command line first, and a stop must not forget what to start again
        if front.argv.is_empty() {
            return false;
        }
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
            if record.argv.is_empty() || secret(&record.argv) {
                return Err(Some(WITHHELD));
            }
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
    fn a_program_on_its_way_out_keeps_its_command_until_the_exit_grace_decides() {
        let owner = Identity { pid: 7, start: 1 };
        let set = rules(&[("npm *", Action::Relaunch)]);
        let front = |argv: &str| Foreground { pid: 7, name: "npm".into(), argv: words(argv), cwd: "/".into() };
        let mut resume = Resume::for_test();
        assert!(resume.observe(&front("npm start"), owner, false, &set));
        let dying = Foreground { argv: Vec::new(), ..front("") };
        assert!(!resume.observe(&dying, owner, false, &set));
        assert_eq!(resume.chosen(&set).ok().unwrap().argv, words("npm start"));
        assert!(resume.observe(&front("vi"), owner, false, &set), "it became another program");
        assert!(resume.seen.is_none());
    }
}
