// Portable mode: the zip build drops a `portable.flag` file next to the exe.
// In that mode the app offers to create its own Desktop / Start-menu shortcuts
// (the installer does this otherwise), repairs them if the folder was moved,
// and can remove them again. Shortcuts are made through WScript.Shell, which
// every Windows install has; no admin rights are needed.

use std::path::PathBuf;
use std::process::Command;

// Own name, so the installer's «الكاتب» shortcuts are never touched; and only links whose
// Description carries PORTABLE_TAG count as ours (STATUS_PS ignores anything else).
const LINK_NAME: &str = "الكاتب (محمول).lnk";
const MARKER: &str = "portable.flag";

fn exe() -> Option<PathBuf> {
    std::env::current_exe().ok()
}

pub fn is_portable() -> bool {
    exe()
        .and_then(|e| e.parent().map(|d| d.join(MARKER).exists()))
        .unwrap_or(false)
}

/// Runs a PowerShell snippet. Values travel in env vars (no quoting issues with
/// Arabic names or spaces in paths). Returns stdout.
fn ps(script: &str, env: &[(&str, String)]) -> Result<String, String> {
    let mut cmd = Command::new("powershell.exe");
    cmd.args(["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script]);
    for (k, v) in env {
        cmd.env(k, v);
    }
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW
    }
    let out = cmd.output().map_err(|e| e.to_string())?;
    if !out.status.success() {
        return Err(String::from_utf8_lossy(&out.stderr).trim().to_string());
    }
    Ok(String::from_utf8_lossy(&out.stdout).trim().to_string())
}

// Prints "<desktop dir>|<programs dir>|<desktop target>|<start target>" (targets empty if no link).
const STATUS_PS: &str = r#"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$sh = New-Object -ComObject WScript.Shell
$d = [Environment]::GetFolderPath('Desktop'); $p = [Environment]::GetFolderPath('Programs')
function T($f) { $l = Join-Path $f $env:AK_LINK; if (Test-Path -LiteralPath $l) { $s = $sh.CreateShortcut($l); if ($s.Description.Contains('[portable]')) { $s.TargetPath } else { '' } } else { '' } }
"$d|$p|$(T $d)|$(T $p)"
"#;

const CREATE_PS: &str = r#"
$sh = New-Object -ComObject WScript.Shell
$dirs = @()
if ($env:AK_DESKTOP -eq '1') { $dirs += [Environment]::GetFolderPath('Desktop') }
if ($env:AK_START -eq '1') { $dirs += [Environment]::GetFolderPath('Programs') }
foreach ($f in $dirs) {
  $s = $sh.CreateShortcut((Join-Path $f $env:AK_LINK))
  $s.TargetPath = $env:AK_EXE
  $s.WorkingDirectory = Split-Path -Parent $env:AK_EXE
  $s.IconLocation = "$($env:AK_EXE),0"
  $s.Description = 'الكاتب — مصنع المستندات [portable]'
  $s.Save()
}
"#;

const REMOVE_PS: &str = r#"
$sh = New-Object -ComObject WScript.Shell
foreach ($f in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {
  $l = Join-Path $f $env:AK_LINK
  if ((Test-Path -LiteralPath $l) -and $sh.CreateShortcut($l).Description.Contains('[portable]')) { Remove-Item -LiteralPath $l -Force }
}
"#;

fn base_env() -> Vec<(&'static str, String)> {
    vec![
        ("AK_LINK", LINK_NAME.to_string()),
        ("AK_EXE", exe().map(|e| e.to_string_lossy().into_owned()).unwrap_or_default()),
    ]
}

fn same_path(a: &str, b: &str) -> bool {
    !a.is_empty() && a.eq_ignore_ascii_case(b)
}

/// Status for the UI. In portable mode, shortcuts that point at an old location
/// (the folder was moved) are rewritten to the current exe first.
#[tauri::command]
pub async fn portable_status() -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(|| {
        let cur = exe().map(|e| e.to_string_lossy().into_owned()).unwrap_or_default();
        if !is_portable() {
            return Ok(serde_json::json!({ "portable": false }));
        }
        let read = || -> Result<(String, String), String> {
            let out = ps(STATUS_PS, &base_env())?;
            let parts: Vec<&str> = out.splitn(4, '|').collect();
            let get = |i: usize| parts.get(i).copied().unwrap_or("").to_string();
            Ok((get(2), get(3)))
        };
        let (mut desk, mut start) = read()?;
        let mut repaired = false;
        let stale_d = !desk.is_empty() && !same_path(&desk, &cur);
        let stale_s = !start.is_empty() && !same_path(&start, &cur);
        if stale_d || stale_s {
            let mut env = base_env();
            env.push(("AK_DESKTOP", if stale_d { "1" } else { "0" }.into()));
            env.push(("AK_START", if stale_s { "1" } else { "0" }.into()));
            ps(CREATE_PS, &env)?;
            repaired = true;
            (desk, start) = read()?;
        }
        Ok(serde_json::json!({
            "portable": true,
            "folder": exe().and_then(|e| e.parent().map(|p| p.to_string_lossy().into_owned())),
            "desktop": !desk.is_empty(),
            "startMenu": !start.is_empty(),
            "repaired": repaired,
        }))
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn create_shortcuts(desktop: bool, start_menu: bool) -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(move || {
        let mut env = base_env();
        env.push(("AK_DESKTOP", if desktop { "1" } else { "0" }.into()));
        env.push(("AK_START", if start_menu { "1" } else { "0" }.into()));
        ps(CREATE_PS, &env).map(|_| ())
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn remove_shortcuts() -> Result<(), String> {
    tauri::async_runtime::spawn_blocking(|| ps(REMOVE_PS, &base_env()).map(|_| ()))
        .await
        .map_err(|e| e.to_string())?
}
