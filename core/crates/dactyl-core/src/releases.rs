//! Released builds on `DACTYL_RELEASES_URL` (default: `DEFAULT_RELEASES_URL`): the list (`core/latest.json`, or
//! `core/<version>/manifest.json` for one version) and its checked
//! downloads. The list itself is checked against `SHA256SUMS`, which Dactyl's
//! release key signs. curl, ssh-keygen, sha256sum/shasum (Windows: its own
//! crypto) and tar do the work: no HTTP or crypto code in dcore for something
//! run this rarely.

use crate::rpc::RpcError;
use serde::Deserialize;
use std::collections::BTreeMap;
use std::path::{Path, PathBuf};
use std::process::Command;

#[derive(Deserialize)]
pub struct Manifest {
    pub version: String,
    pub generation: u32,
    pub targets: BTreeMap<String, Target>,
}

#[derive(Deserialize)]
pub struct Target {
    pub url: String,
    pub sha256: String,
}

/// Dactyl's own release host. herdr-core's must never be installed over this fork.
const DEFAULT_RELEASES_URL: &str = "https://get.dactyl.fly/releases";

/// services/install/release-key.pub: the installers check the same signature.
const SIGNER: &str = "dactyl-release ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOWete7jYfCfoctBsogzyeAr9Si/BL26/N/eXeho2FIc";

fn base() -> Result<String, RpcError> {
    match std::env::var("DACTYL_RELEASES_URL") {
        Ok(url) if !url.trim().is_empty() => Ok(url.trim().trim_end_matches('/').into()),
        _ => Ok(DEFAULT_RELEASES_URL.into()),
    }
}

fn unavailable(why: String) -> RpcError {
    RpcError::new("unavailable", why, "check your connection and DACTYL_RELEASES_URL")
}

fn curl(url: &str, to: &Path) -> Result<(), RpcError> {
    // Quiet: our error says what failed, and piped stderr is one JSON error.
    let ok = Command::new("curl")
        .args(["-fsL", "--retry", "2", "--connect-timeout", "10", "-o"])
        .arg(to)
        .arg(url)
        .stderr(std::process::Stdio::null())
        .status();
    match ok {
        Ok(s) if s.success() => Ok(()),
        _ => Err(unavailable(format!("cannot download {url}"))),
    }
}

/// The latest release's list, or one version's.
pub fn manifest(version: Option<&str>, scratch: &Path) -> Result<Manifest, RpcError> {
    let base = base()?;
    let path = match version {
        Some(v) => format!("core/{v}/manifest.json"),
        None => "core/latest.json".into(),
    };
    let url = format!("{base}/{path}");
    let file = scratch.join("manifest.json");
    curl(&url, &file)?;
    if std::env::var("DACTYL_UNSIGNED").as_deref() != Ok("1") {
        check_signed(&base, &path, &file, scratch, SIGNER)?;
    }
    let bytes = std::fs::read(&file).map_err(|e| unavailable(e.to_string()))?;
    serde_json::from_slice(&bytes).map_err(|e| unavailable(format!("{url} is not a release list: {e}")))
}

/// `file`, downloaded from `path`, is what the signed `SHA256SUMS` says it is.
fn check_signed(base: &str, path: &str, file: &Path, scratch: &Path, signer: &str) -> Result<(), RpcError> {
    let refused = |why: String| {
        RpcError::new("refused", why, "nothing was changed; for a release host of your own, set DACTYL_UNSIGNED=1")
    };
    let [sums, sig, signers] = ["SHA256SUMS", "SHA256SUMS.sig", "signers"].map(|name| scratch.join(name));
    let unsigned = |_| refused(format!("cannot get a signed checksum list from {base}"));
    curl(&format!("{base}/SHA256SUMS"), &sums).map_err(unsigned)?;
    curl(&format!("{base}/SHA256SUMS.sig"), &sig).map_err(unsigned)?;
    std::fs::write(&signers, format!("{signer}\n")).map_err(|e| RpcError::internal(e.to_string()))?;
    let list = std::fs::read(&sums).map_err(|e| RpcError::internal(e.to_string()))?;
    let signed = std::fs::File::open(&sums).map_err(|e| RpcError::internal(e.to_string()))?;
    let verified = Command::new("ssh-keygen")
        .args(["-Y", "verify", "-q", "-I", "dactyl-release", "-n", "dactyl-release", "-f"])
        .arg(&signers)
        .arg("-s")
        .arg(&sig)
        .stdin(signed)
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .status()
        .map_err(|e| refused(format!("cannot run ssh-keygen (openssh) to check the release signature: {e}")))?;
    if !verified.success() {
        return Err(refused("the release signature does not verify".into()));
    }
    let listed = String::from_utf8_lossy(&list).lines().find_map(|line| {
        let (sum, name) = line.split_once("  ")?;
        (name == path).then(|| sum.to_string())
    });
    if listed.is_none() || listed != sha256(file) {
        return Err(refused(format!("{path} does not match the signed checksum list")));
    }
    Ok(())
}

/// Windows' own tar opens zips; Git Bash's GNU tar, often first on PATH there, can't.
fn tar_program() -> PathBuf {
    match std::env::var_os("SystemRoot") {
        Some(root) if cfg!(windows) => Path::new(&root).join(r"System32\tar.exe"),
        _ => "tar".into(),
    }
}

#[cfg(windows)]
fn sha256(file: &Path) -> Option<String> {
    crate::platform::sha256(&std::fs::read(file).ok()?)
}

#[cfg(unix)]
fn sha256(file: &Path) -> Option<String> {
    let run =
        |cmd: &str, args: &[&str]| Command::new(cmd).args(args).arg(file).output().ok().filter(|o| o.status.success());
    let out = run("sha256sum", &[]).or_else(|| run("shasum", &["-a", "256"]))?;
    String::from_utf8_lossy(&out.stdout).split_whitespace().next().map(String::from)
}

/// Downloads `m`'s build for `target` (`linux-x86_64`) into `scratch`,
/// checks it against the list, unpacks it: the path of its dactyl-core.
/// Windows builds are a zip (the exe and its ConPTY); Windows' own tar
/// unpacks it.
pub fn download(m: &Manifest, target: &str, scratch: &Path, bundle: bool) -> Result<PathBuf, RpcError> {
    let tar = fetch(m, target, scratch)?;
    let exe = if target.starts_with("windows") { "dactyl-core.exe" } else { "dactyl-core" };
    let ok =
        Command::new(tar_program()).arg("-xf").arg(&tar).arg("-C").arg(scratch).status().is_ok_and(|s| s.success());
    // Root executable remains in macOS archives for old updaters. New ones
    // carry the entire signed bundle through installation instead.
    let bundled = scratch.join("Dactyl Core.app/Contents/MacOS/dactyl-core");
    let bin = if bundle && target.starts_with("macos-") && bundled.is_file() { bundled } else { scratch.join(exe) };
    if !ok || !bin.is_file() {
        return Err(RpcError::new(
            "refused",
            format!("dcore {}'s download for {target} holds no dactyl-core", m.version),
            "",
        ));
    }
    crate::platform::verify_release_bundle(&bin)
        .map_err(|e| RpcError::new("refused", format!("invalid release signature: {e}"), ""))?;
    Ok(bin)
}

/// Downloads `m`'s archive for `target` into `scratch` and checks it against
/// the list: its path, still packed.
pub fn fetch(m: &Manifest, target: &str, scratch: &Path) -> Result<PathBuf, RpcError> {
    let t = m.targets.get(target).ok_or_else(|| {
        RpcError::new(
            "refused",
            format!("dcore {} has no build for {target}", m.version),
            "install dcore there yourself",
        )
    })?;
    let archive = if target.starts_with("windows") { "zip" } else { "tar.gz" };
    let file = scratch.join(format!("dactyl-core-{target}.{archive}"));
    curl(&t.url, &file)?;
    if sha256(&file).as_deref() != Some(t.sha256.as_str()) {
        return Err(RpcError::new(
            "refused",
            format!("the download of dcore {} for {target} is damaged (checksum mismatch)", m.version),
            "try again",
        ));
    }
    Ok(file)
}

/// A private folder for one download, removed when dropped.
pub struct Scratch(pub PathBuf);

impl Scratch {
    pub fn new() -> Result<Scratch, RpcError> {
        let dir = std::env::temp_dir().join(format!(
            "dcore-download-{}-{}",
            std::process::id(),
            crate::platform::random_hex()
        ));
        std::fs::create_dir_all(&dir).map_err(|e| RpcError::internal(e.to_string()))?;
        Ok(Scratch(dir))
    }
}

impl Drop for Scratch {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

/// This machine as release targets name it: `linux-x86_64`, `macos-aarch64`.
pub fn this_target() -> String {
    format!("{}-{}", std::env::consts::OS, std::env::consts::ARCH)
}

#[cfg(all(test, unix))]
mod tests {
    use super::*;

    fn keygen(args: &[&std::ffi::OsStr]) {
        assert!(Command::new("ssh-keygen").args(args).output().unwrap().status.success());
    }

    #[test]
    fn a_release_list_needs_the_release_keys_signature() {
        let dir = Scratch::new().unwrap();
        let site = dir.0.join("site");
        std::fs::create_dir_all(site.join("core")).unwrap();
        let key = |name: &str| {
            let key = dir.0.join(name);
            keygen(&[
                "-q".as_ref(),
                "-t".as_ref(),
                "ed25519".as_ref(),
                "-N".as_ref(),
                "".as_ref(),
                "-f".as_ref(),
                key.as_ref(),
            ]);
            let public = std::fs::read_to_string(key.with_extension("pub")).unwrap();
            (key, format!("dactyl-release {}", public.trim()))
        };
        let ((ours, signer), (theirs, _)) = (key("ours"), key("theirs"));
        let latest = site.join("core/latest.json");
        let sums = site.join("SHA256SUMS");
        let sign = |key: &Path| {
            let _ = std::fs::remove_file(site.join("SHA256SUMS.sig"));
            keygen(&[
                "-Y".as_ref(),
                "sign".as_ref(),
                "-q".as_ref(),
                "-f".as_ref(),
                key.as_ref(),
                "-n".as_ref(),
                "dactyl-release".as_ref(),
                sums.as_ref(),
            ]);
        };
        let check = |path: &str| {
            let base = format!("file://{}", site.display());
            check_signed(&base, path, &latest, &dir.0, &signer).map_err(|e| (e.kind, e.message))
        };
        let refused = |path: &str, why: &str| {
            let (kind, message) = check(path).unwrap_err();
            assert!(kind == "refused" && message.contains(why), "{kind}: {message}");
        };
        std::fs::write(&latest, "one").unwrap();
        refused("core/latest.json", "signed checksum list from");
        std::fs::write(&sums, format!("{}  core/latest.json\n", sha256(&latest).unwrap())).unwrap();
        refused("core/latest.json", "signed checksum list from");
        sign(&ours);
        assert_eq!(check("core/latest.json"), Ok(()));
        refused("core/0.0.1/manifest.json", "does not match");
        std::fs::write(&latest, "two").unwrap();
        refused("core/latest.json", "does not match");
        std::fs::write(&sums, format!("{}  core/latest.json\n", sha256(&latest).unwrap())).unwrap();
        refused("core/latest.json", "does not verify");
        sign(&theirs);
        refused("core/latest.json", "does not verify");
    }

    #[test]
    fn the_key_is_the_one_the_installers_check() {
        let public = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../services/install/release-key.pub");
        let public = std::fs::read_to_string(public).unwrap();
        assert!(public.contains(SIGNER.strip_prefix("dactyl-release ").unwrap()), "{public}");
    }
}
