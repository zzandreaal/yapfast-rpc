from pathlib import Path
p = Path("crates/yapfast-discord/src/rpc.rs")
s = p.read_text()

def swap(old, new):
    global s
    assert s.count(old) == 1, "yapfast code changed, patch not applied"
    s = s.replace(old, new)

swap('''        if cmd != "SET_ACTIVITY" {
''', '''        eprintln!("rpc in: {cmd} {} {}", packet["evt"], packet["args"]);
        if cmd == "SUBSCRIBE" || cmd == "UNSUBSCRIBE" {
            send(
                &mut output,
                json!({"cmd":cmd,"nonce":nonce,"evt":null,"data":{"evt":packet["evt"]}}),
            )
            .await?;
            continue;
        }
        if cmd != "SET_ACTIVITY" {
''')
swap('''            Err(error) => {
                send(
''', '''            Err(error) => {
                eprintln!("rpc rejected: {error:#}");
                send(
''')
p.write_text(s)

detect = Path("crates/yapfast-discord/src/game_detection")
(detect / "fallback.rs").write_text(r'''//! Names Wine and Heroic games that no other rule knows.

use std::{env, fs, path::Path};

use serde_json::Value;


pub(super) type Library = Vec<(String, String)>;

const SKIP: &[&str] = &[
    "/windows/",
    "/common files/",
    "/rockstar games/launcher/",
    "/social club/",
    "/epic games/launcher/",
    "redist",
    "/steamapps/common/",
    "/compatibilitytools.d/",
    "/heroic/tools/",
    "installer",
    "setup",
    "unins",
];
const GENERIC: &[&str] = &[
    "bin", "bin32", "bin64", "binaries", "win32", "win64", "x86", "x64", "retail", "game", "system",
];

fn clean(path: &str) -> String {
    let path = path.trim_matches('"').replace('\\', "/");
    path.strip_prefix("Z:")
        .or_else(|| path.strip_prefix("z:"))
        .unwrap_or(&path)
        .to_owned()
}

fn json(path: &Path) -> Value {
    fs::read(path)
        .ok()
        .and_then(|data| serde_json::from_slice(&data).ok())
        .unwrap_or_default()
}

fn folder(path: &str) -> Option<&str> {
    path.trim_end_matches('/').rsplit('/').next()
}

fn entry(library: &mut Library, directory: Option<&str>, title: Option<&str>) {
    if let (Some(directory), Some(title)) = (directory, title) {
        let directory = clean(directory).trim_end_matches('/').to_lowercase();
        if directory.len() > 1 {
            library.push((format!("{directory}/"), title.to_owned()));
        }
    }
}

fn read(root: &Path, library: &mut Library) {
    let epic = json(&root.join("legendaryConfig/legendary/installed.json"));
    for game in epic.as_object().into_iter().flatten().map(|(_, game)| game) {
        entry(library, game["install_path"].as_str(), game["title"].as_str());
    }
    let gog = json(&root.join("gog_store/installed.json"));
    for game in gog["installed"].as_array().into_iter().flatten() {
        let directory = game["install_path"].as_str();
        entry(library, directory, directory.and_then(folder));
    }
    let added = json(&root.join("sideload_apps/library.json"));
    for game in added["games"].as_array().into_iter().flatten() {
        let executable = game["install"]["executable"].as_str();
        let directory = executable.and_then(|path| path.rsplit_once('/')).map(|p| p.0);
        entry(library, directory, game["title"].as_str());
    }
}

pub(super) fn library() -> Library {
    let mut library = Library::new();
    if let Some(home) = env::var_os("HOME") {
        for root in [
            ".config/heroic",
            ".var/app/com.heroicgameslauncher.hgl/config/heroic",
        ] {
            read(&Path::new(&home).join(root), &mut library);
        }
    }
    library
}

const FOLDERS: &[&str] = &[
    "games", "downloads", "documents", "desktop", "home", "drivec", "programfiles",
    "programfilesx86", "users", "default", "prefixes", "heroic", "steam", "local",
];

pub(super) fn key(name: &str) -> String {
    name.chars()
        .filter(|c| c.is_alphanumeric())
        .flat_map(char::to_lowercase)
        .collect()
}

/// The title Heroic gives the game, and names it could be listed under.
pub(super) fn candidates(
    path: &str,
    cwd: Option<&Path>,
    wine: bool,
    library: &Library,
) -> (Option<String>, Vec<String>) {
    let mut path = clean(path);
    let drive = path.as_bytes().get(1) == Some(&b':');
    if !path.starts_with('/') && !drive {
        let Some(cwd) = cwd else {
            return (None, Vec::new());
        };
        path = format!("{}/{path}", cwd.to_string_lossy());
    }
    let lower = path.to_lowercase();
    if SKIP.iter().any(|part| lower.contains(part)) {
        return (None, Vec::new());
    }
    let title = library
        .iter()
        .filter(|(directory, _)| lower.starts_with(directory))
        .max_by_key(|(directory, _)| directory.len())
        .map(|(_, title)| title.clone());
    let folders = path
        .rsplit('/')
        .skip(1)
        .filter(|_| wine)
        .map(key)
        .filter(|name| name.len() >= 4 && !FOLDERS.contains(&name.as_str()))
        .take(4);
    let names = title.as_deref().map(key).into_iter().chain(folders).collect();
    (title, names)
}
''')
p = detect.with_suffix(".rs")
s = p.read_text()
swap("mod steam;\n", "mod fallback;\nmod steam;\n")
swap("        for (pid, started, fingerprint, wine, path) in due {\n",
     "        let library = std::cell::LazyCell::new(fallback::library);\n"
     "        for (pid, started, fingerprint, wine, path) in due {\n")
swap('''                            self.steam.matches(&cwd.to_string_lossy())
                        })
''', '''                            self.steam.matches(&cwd.to_string_lossy())
                        })
                        .or_else(|| {
                            let (title, names) =
                                fallback::candidates(&path, process.cwd(), wine, &library);
                            self.catalog.named(&names).or_else(|| {
                                title.map(|name| {
                                    Arc::new(GameInfo {
                                        id: None,
                                        name: name.into(),
                                    })
                                })
                            })
                        })
''')
p.write_text(s)

p = detect / "catalog.rs"
s = p.read_text()
swap('''    /// Has the rules for the file names of these paths read, all at once,''',
'''    /// The listed game called by the first of these names that one is.
    pub(super) fn named(&self, names: &[String]) -> Option<Arc<GameInfo>> {
        if names.is_empty() {
            return None;
        }
        let mut file = self.file.as_ref()?;
        file.seek(SeekFrom::Start(0)).ok()?;
        let mut best: Option<(usize, Arc<GameInfo>)> = None;
        read_games(file, |game| {
            let key = super::fallback::key(&game.name);
            if let Some(rank) = names.iter().position(|name| *name == key)
                && best.as_ref().is_none_or(|(old, _)| rank < *old)
            {
                best = Some((rank, GameInfo::of(&game)));
            }
            Ok(())
        })
        .ok()?;
        best.map(|(_, game)| game)
    }

    /// Has the rules for the file names of these paths read, all at once,''')
p.write_text(s)
