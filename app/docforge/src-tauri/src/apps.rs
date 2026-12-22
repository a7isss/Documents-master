use crate::{core_env, python, settings};
use serde_json::{Value, json};
use std::{
    io::Write,
    process::{Command, Stdio},
    sync::{
        Mutex,
        atomic::{AtomicU64, Ordering},
    },
    time::{Duration, Instant},
};
use tauri::{AppHandle, Emitter, Manager, WebviewUrl, WebviewWindow, WebviewWindowBuilder};
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons};

static ACTIVE: Mutex<Option<(String, Value)>> = Mutex::new(None);
static MANAGER: Mutex<()> = Mutex::new(());
static REQUEST: Mutex<()> = Mutex::new(());
static NEXT: AtomicU64 = AtomicU64::new(1);

fn current(label: &str) -> bool {
    ACTIVE
        .lock()
        .unwrap()
        .as_ref()
        .is_some_and(|(id, _)| id == label)
}

fn worker(app: &AppHandle, args: Value, label: Option<&str>) -> Result<Value, String> {
    let mut cmd = Command::new(python(app));
    cmd.args(["-m", "forge.apps"])
        .envs(core_env(app, None))
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x08000000);
    }
    if label.is_some_and(|l| !current(l)) {
        return Err("Cancelled".into());
    }
    let mut child = cmd.spawn().map_err(|_| "Runtime unavailable")?;
    let mut input = child.stdin.take().unwrap();
    let writer = std::thread::spawn(move || input.write_all(args.to_string().as_bytes()));
    let mut stdout = child.stdout.take().unwrap();
    let reader = std::thread::spawn(move || serde_json::from_reader::<_, Value>(&mut stdout));
    let start = Instant::now();
    loop {
        if child.try_wait().map_err(|_| "Worker failed")?.is_some() {
            break;
        }
        if label.is_some_and(|l| !current(l)) || start.elapsed() > Duration::from_secs(80) {
            let _ = child.kill();
            let _ = child.wait();
            return Err("Cancelled or timed out".into());
        }
        std::thread::sleep(Duration::from_millis(40));
    }
    let _ = writer.join();
    let mut result = reader
        .join()
        .ok()
        .and_then(Result::ok)
        .ok_or("Apps runtime unavailable")?;
    if let Some(e) = result["error"].as_str() {
        return Err(e.into());
    }
    Ok(result["value"].take())
}

pub fn asset(label: &str, path: &str) -> tauri::http::Response<Vec<u8>> {
    let guard = ACTIVE.lock().unwrap();
    let denied = || {
        tauri::http::Response::builder()
            .status(404)
            .body(vec![])
            .unwrap()
    };
    let Some((id, app)) = guard.as_ref() else {
        return denied();
    };
    if id != label {
        return denied();
    }
    let (mime, data) = match path {
        "/sdk.js" => (
            "text/javascript",
            include_str!("../../../../apps/sdk.js").to_string(),
        ),
        "/index.html" => (
            "text/html",
            app["assets"]["index.html"].as_str().unwrap().replacen(
                "<head>",
                "<head><script src=\"sdk.js\"></script>",
                1,
            ),
        ),
        "/app.js" => (
            "text/javascript",
            app["assets"]["app.js"].as_str().unwrap().into(),
        ),
        "/style.css" => (
            "text/css",
            app["assets"]["style.css"].as_str().unwrap().into(),
        ),
        _ => return denied(),
    };
    let camera = app["manifest"]["permissions"]
        .as_array()
        .unwrap()
        .contains(&json!("camera"));
    tauri::http::Response::builder()
        .header("Content-Type",format!("{mime}; charset=utf-8"))
        .header("Cache-Control","no-store")
        .header("Permissions-Policy",if camera {"camera=(self), microphone=(), geolocation=()"}else{"camera=(), microphone=(), geolocation=()"})
        .header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; img-src data:; connect-src ipc: http://ipc.localhost; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
        .body(data.into_bytes()).unwrap()
}

fn open(app: &AppHandle, package: Value) -> Result<Value, String> {
    let label = format!("addin-{}", NEXT.fetch_add(1, Ordering::Relaxed));
    let title = format!("الكاتب · {}", package["manifest"]["name"].as_str().unwrap());
    let mut guard = ACTIVE.lock().unwrap();
    if guard.is_some() {
        return Err("Close the current app first".into());
    }
    *guard = Some((label.clone(), package));
    drop(guard);
    let view = WebviewWindowBuilder::new(
        app,
        &label,
        WebviewUrl::CustomProtocol("dfapp://localhost/index.html".parse().unwrap()),
    )
    .title(title)
    .inner_size(880., 680.)
    .incognito(true)
    .on_navigation(|url| {
        matches!(
            url.as_str(),
            "http://dfapp.localhost/index.html" | "dfapp://localhost/index.html"
        )
    })
    .on_new_window(|_, _| tauri::webview::NewWindowResponse::Deny)
    .on_download(|_, _| false)
    .build();
    match view {
        Ok(win) => {
            win.on_window_event(move |event| {
                if matches!(event, tauri::WindowEvent::Destroyed) {
                    let mut guard = ACTIVE.lock().unwrap();
                    if guard.as_ref().is_some_and(|(id, _)| id == &label) {
                        *guard = None
                    }
                }
            });
            Ok(Value::Null)
        }
        Err(e) => {
            *ACTIVE.lock().unwrap() = None;
            Err(e.to_string())
        }
    }
}

#[tauri::command]
pub async fn apps_manage(
    window: WebviewWindow,
    action: String,
    key: String,
) -> Result<Value, String> {
    let bundled = window.app_handle().config().identifier == "com.alkatib.ctasportable";
    if window.label() != "main"
        || (!bundled && std::env::var("DOCFORGE_APPS").as_deref() != Ok("1"))
    {
        return Err("Disabled".into());
    }
    let app = window.app_handle().clone();
    tauri::async_runtime::spawn_blocking(move || manage(app, action, key))
        .await
        .map_err(|_| "Manager failed")?
}

fn approved(info: &Value) -> Result<(), String> {
    let digest = info["digest"].as_str().ok_or("Missing digest")?;
    let extra = std::env::var("DOCFORGE_APP_DIGESTS").unwrap_or_default();
    if include_str!("../../../../apps/pilot-digests.txt")
        .lines()
        .chain(extra.split(','))
        .any(|item| item.trim().eq_ignore_ascii_case(digest))
    {
        Ok(())
    } else {
        Err("Package is not on the internal pilot allowlist".into())
    }
}

fn manage(app: AppHandle, action: String, key: String) -> Result<Value, String> {
    let _guard = MANAGER.try_lock().map_err(|_| "Busy")?;
    if action != "list" && ACTIVE.lock().unwrap().is_some() {
        return Err("Close the current app first".into());
    }
    let root = app
        .path()
        .app_local_data_dir()
        .map_err(|_| "Unavailable")?
        .join("apps-v1");
    // Seed only a new profile. An explicit uninstall leaves the registry in place.
    if app.config().identifier == "com.alkatib.ctasportable"
        && action == "list"
        && !root.join("registry.json").exists()
    {
        let path = app
            .path()
            .resource_dir()
            .map_err(|_| "Missing runtime")?
            .join("resources/ctas.dfapp");
        return worker(
            &app,
            json!({"root":root,"action":"install","path":path,
            "key":include_str!("../../../../apps/ctas.sha256").trim()}),
            None,
        );
    }
    if action == "install" {
        let path = app
            .dialog()
            .file()
            .add_filter("DocForge App", &["dfapp"])
            .blocking_pick_file()
            .ok_or("Cancelled")?
            .to_string();
        let info = worker(
            &app,
            json!({"root":root,"path":path,"action":"inspect"}),
            None,
        )?;
        approved(&info)?;
        let m = &info["manifest"];
        let msg = format!(
            "Install trusted internal app?\n{}  {}\n{}\nPermissions: {}\nSHA-256\n{}",
            m["name"], m["version"], m["id"], m["permissions"], info["digest"]
        );
        if !app
            .dialog()
            .message(msg)
            .buttons(MessageDialogButtons::OkCancel)
            .blocking_show()
        {
            return Err("Cancelled".into());
        }
        return worker(
            &app,
            json!({"root":root,"path":path,"action":"install","key":info["digest"]}),
            None,
        );
    }
    let data = worker(&app, json!({"root":root,"action":action,"key":key}), None)?;
    if action == "open" {
        approved(&data)?;
        open(&app, data)
    } else {
        Ok(data)
    }
}
#[tauri::command]
pub async fn app_request(
    window: WebviewWindow,
    method: String,
    payload: Value,
) -> Result<Value, String> {
    let label = window.label().to_owned();
    let app = window.app_handle().clone();
    tauri::async_runtime::spawn_blocking(move || {
        let _lock = REQUEST.try_lock().map_err(|_| "Busy")?;
        let (name, triage) = {
            let guard = ACTIVE.lock().unwrap();
            let (id, pkg) = guard.as_ref().ok_or("Denied")?;
            if id != &label
                || !pkg["manifest"]["permissions"]
                    .as_array()
                    .unwrap()
                    .contains(&json!(if method == "ai.provider" {
                        "ai.generate"
                    } else {
                        &method
                    }))
            {
                return Err("Denied".into());
            }
            let triage = pkg["manifest"]["id"] == "org.docforge.ctas"
                && pkg["digest"] == include_str!("../../../../apps/ctas.sha256").trim();
            (pkg["manifest"]["name"].as_str().unwrap().to_owned(), triage)
        };
        if payload.to_string().len() > 5_000_000 {
            return Err("Too large".into());
        }
        let mut args = json!({"method":method,"payload":payload});
        match method.as_str() {
            "files.readSelected" => {
                let paths = app
                    .dialog()
                    .file()
                    .set_title(format!("{name} · PDF"))
                    .add_filter("PDF", &["pdf"])
                    .blocking_pick_files()
                    .ok_or("Cancelled")?;
                args["paths"] = json!(paths.iter().map(|p| p.to_string()).collect::<Vec<_>>());
            }
            "files.saveAs" => {
                let fmt = if payload["format"] == "docx" {
                    "docx"
                } else {
                    "txt"
                };
                args["path"] = json!(
                    app.dialog()
                        .file()
                        .set_title(name)
                        .add_filter(fmt, &[fmt])
                        .blocking_save_file()
                        .ok_or("Cancelled")?
                        .to_string()
                );
            }
            "camera" => {}
            "ai.generate" | "ai.provider" => {
                let fixture = app.config().identifier == "com.alkatib.ctaspilot"
                    && std::env::var("DOCFORGE_APPS_FIXTURE").as_deref() == Ok("1");
                let provider = if triage && app.config().identifier == "com.alkatib.ctasportable" {
                    let local = settings::load_settings(app.clone(), "alkatib.settings.v1".into())?
                        .and_then(|raw| serde_json::from_str::<Value>(&raw).ok())
                        .and_then(|s| {
                            s["providers"]
                                .as_array()?
                                .iter()
                                .find(|p| p["active"] == true && p["verified"] == true)
                                .cloned()
                        });
                    match local {
                        Some(p) => p,
                        None => settings::main_provider(&app).map_err(
                            |_| "Set up an AI provider in DocForge Settings, then reopen CTAS.",
                        )?,
                    }
                } else if triage && !fixture {
                    settings::main_provider(&app)?
                } else {
                    let raw = settings::load_settings(app.clone(), "alkatib.settings.v1".into())?
                        .ok_or("Configure a provider first")?;
                    let s: Value = serde_json::from_str(&raw).map_err(|_| "Invalid settings")?;
                    s["providers"]
                        .as_array()
                        .and_then(|a| {
                            a.iter()
                                .find(|p| p["active"] == true && p["verified"] == true)
                        })
                        .ok_or("Verify the active provider first")?
                        .clone()
                };
                if method == "ai.provider" {
                    return Ok(json!({"name":provider["name"],"model":provider["model"]}));
                }
                if !triage {
                    if payload
                        .get("history")
                        .is_some_and(|h| h.as_array().is_none_or(|a| !a.is_empty()))
                    {
                        return Err("History requires the bundled CTAS app".into());
                    }
                    consent(&app, &label, &name, &provider, &payload)?;
                }
                args["provider"] = provider;
            }
            _ => return Err("Denied".into()),
        }
        worker(&app, args, Some(&label))
    })
    .await
    .map_err(|_| "Request failed")?
}

static PENDING: Mutex<Option<(u64, std::sync::mpsc::Sender<bool>)>> = Mutex::new(None);

#[tauri::command]
pub fn apps_reply(window: WebviewWindow, id: u64, approved: bool) -> Result<(), String> {
    if window.label() != "main" {
        return Err("Denied".into());
    }
    let mut pending = PENDING.lock().unwrap();
    if pending.as_ref().is_some_and(|(number, _)| *number == id) {
        if let Some((_, reply)) = pending.take() {
            let _ = reply.send(approved);
        }
    }
    Ok(())
}

fn consent(
    app: &AppHandle,
    label: &str,
    name: &str,
    provider: &Value,
    payload: &Value,
) -> Result<(), String> {
    let id = NEXT.fetch_add(1, Ordering::Relaxed);
    let (tx, rx) = std::sync::mpsc::channel();
    let main = app
        .get_webview_window("main")
        .ok_or("Main window unavailable")?;
    let input = payload["input"].as_str().ok_or("Missing input")?;
    let system = payload["system"].as_str().ok_or("Missing instructions")?;
    if input.is_empty() || input.chars().count() > 40000 || system.chars().count() > 50000 {
        return Err("Invalid request size".into());
    }
    *PENDING.lock().unwrap() = Some((id, tx));
    let _ = main.unminimize();
    let _ = main.set_focus();
    let start = Instant::now();
    let sent=main.emit_to("main","apps-review",json!({
        "id":id,"name":name,"destination":provider["baseUrl"],"model":provider["model"],"system":system,"input":input
    })).is_ok();
    let mut accepted = false;
    while sent && current(label) && start.elapsed() < Duration::from_secs(180) {
        match rx.recv_timeout(Duration::from_millis(150)) {
            Ok(answer) => {
                accepted = answer;
                break;
            }
            Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => break,
            Err(_) => {}
        }
    }
    PENDING.lock().unwrap().take();
    let _ = main.emit_to("main", "apps-dismiss", id);
    if let Some(view) = app.get_webview_window(label) {
        let _ = view.set_focus();
    }
    if accepted && current(label) {
        Ok(())
    } else {
        Err("Cancelled".into())
    }
}
