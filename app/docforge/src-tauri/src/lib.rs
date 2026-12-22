use std::io::{BufRead, BufReader};
use std::process::{Command, Stdio};
use tauri::{Emitter, Manager};
use tauri_plugin_dialog::DialogExt;

mod apps;
pub mod settings;
pub mod portable;

fn python(app: &tauri::AppHandle) -> String {
    if app.config().identifier == "com.alkatib.ctasportable" {
        return app.path().resource_dir().expect("resource directory").join("resources/python/python.exe").to_string_lossy().into_owned();
    }
    // 1. explicit override  2. bundled runtime (installer)  3. system python
    if let Ok(p) = std::env::var("FORGE_PY") {
        return p;
    }
    if let Ok(res) = app.path().resource_dir() {
        let bundled = res.join("resources/python/python.exe");
        if bundled.exists() {
            return bundled.to_string_lossy().into_owned();
        }
    }
    "python".into()
}

fn user_skills_dir(app: &tauri::AppHandle) -> String {
    let dir = app.path().app_config_dir().unwrap_or_else(|_| std::path::PathBuf::from(".")).join("skills");
    let _ = std::fs::create_dir_all(&dir);
    dir.to_string_lossy().into_owned()
}

fn core_env(app: &tauri::AppHandle, api_key: Option<&str>) -> Vec<(String, String)> {
    let mut env = vec![
        ("PYTHONIOENCODING".into(), "utf-8".into()),
        ("PYTHONUTF8".into(), "1".into()),
        ("FORGE_USER_SKILLS_DIR".into(), user_skills_dir(app)),
    ];
    if let Ok(dir) = std::env::var("FORGE_CORE") {
        env.push(("PYTHONPATH".into(), dir));
    }
    // API key travels via env, never via argv (visible in process listings).
    if let Some(k) = api_key {
        env.push(("FORGE_API_KEY".into(), k.to_string()));
    }
    env
}

const PROGRESS_PREFIX: &str = "@@forge ";

/// Runs `python -m forge.cli <args>`. Progress lines the core writes on stderr
/// (`@@forge {json}`) are forwarded live to the UI as `forge-progress` events.
fn run_core(app: &tauri::AppHandle, args: &[&str], api_key: Option<&str>) -> Result<serde_json::Value, String> {
    let mut cmd = Command::new(python(app));
    cmd.args(["-m", "forge.cli"])
        .args(args)
        .envs(core_env(app, api_key))
        .env("FORGE_PROGRESS", "1")
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        cmd.creation_flags(0x0800_0000); // CREATE_NO_WINDOW — never flash a terminal window
    }
    let mut child = cmd
        .spawn()
        .map_err(|e| format!("فشل تشغيل محرك الكاتب — تأكد من تثبيت بايثون: {e}"))?;

    let stderr = child.stderr.take().expect("stderr piped");
    let app2 = app.clone();
    let reader = std::thread::spawn(move || {
        let mut rest = String::new();
        for line in BufReader::new(stderr).lines().map_while(Result::ok) {
            if let Some(json) = line.strip_prefix(PROGRESS_PREFIX) {
                if let Ok(ev) = serde_json::from_str::<serde_json::Value>(json) {
                    let _ = app2.emit("forge-progress", ev);
                    continue;
                }
            }
            rest.push_str(&line);
            rest.push('\n');
        }
        rest
    });

    let out = child.wait_with_output().map_err(|e| format!("فشل محرك المعالجة: {e}"))?;
    let stderr_text = reader.join().unwrap_or_default();
    // the CLI prints a JSON result even when ok=false (exit 1); prefer it over raw stderr
    if let Ok(v) = serde_json::from_slice::<serde_json::Value>(&out.stdout) {
        return Ok(v);
    }
    if !out.status.success() {
        return Err(format!("فشل محرك المعالجة: {stderr_text}"));
    }
    Err("مخرجات غير صالحة من المحرك".into())
}

// Commands that block (dialogs, the Python core) are async and run their work on a
// blocking thread, so the window never freezes while an agent job runs.
#[tauri::command]
async fn pick_folder(app: tauri::AppHandle, title: String) -> Result<Option<String>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        app.dialog()
            .file()
            .set_title(&title)
            .blocking_pick_folder()
            .map(|p| p.to_string())
    })
    .await
    .map_err(|e| e.to_string())
}

/// Test a provider key and pick a working tool-calling model (forge.cli models).
#[tauri::command]
async fn check_provider(
    app: tauri::AppHandle,
    base_url: String,
    api_key: String,
    prefer: Vec<String>,
    current: String,
) -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let prefer = prefer.join(";;");
        run_core(&app, &["models", "--base-url", &base_url, "--prefer", &prefer, "--current", &current],
                 Some(&api_key))
    })
    .await
    .map_err(|e| e.to_string())?
}

#[allow(clippy::too_many_arguments)]
#[tauri::command]
async fn run_job(
    app: tauri::AppHandle,
    input_folder: String,
    output_folder: String,
    task: String,
    task_text: String,
    base_url: String,
    model: String,
    api_key: String,
    disabled_skills: Option<Vec<String>>,
) -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        run_job_blocking(app, input_folder, output_folder, task, task_text, base_url, model, api_key, disabled_skills.unwrap_or_default())
    })
    .await
    .map_err(|e| e.to_string())?
}

fn default_output_dir() -> String {
    if let Ok(home) = std::env::var("USERPROFILE").or_else(|_| std::env::var("HOME")) {
        let p = std::path::PathBuf::from(home).join("Desktop").join("DocForge");
        return p.to_string_lossy().into_owned();
    }
    std::env::temp_dir().join("DocForge").to_string_lossy().into_owned()
}

#[tauri::command]
async fn default_output_folder() -> Result<String, String> {
    let p = default_output_dir();
    let _ = std::fs::create_dir_all(&p);
    Ok(p)
}

#[allow(clippy::too_many_arguments)]
fn run_job_blocking(
    app: tauri::AppHandle,
    input_folder: String,
    output_folder: String,
    task: String,
    task_text: String,
    base_url: String,
    model: String,
    api_key: String,
    disabled_skills: Vec<String>,
) -> Result<serde_json::Value, String> {
    let output_folder = if output_folder.trim().is_empty() { default_output_dir() } else { output_folder };
    let _ = std::fs::create_dir_all(&output_folder);

    let r = match task.as_str() {
        "bootstrap" => run_core(&app, &["bootstrap", &input_folder, &output_folder], None),
        "stamp" => {
            // SERVER-SIDE gate: the confirmation dialog runs HERE, so a crafted invoke
            // cannot skip it. Refuse without explicit consent or empty text.
            if task_text.trim().is_empty() {
                return Err("نص الختم فارغ — اكتب نص الختم أولًا".into());
            }
            let summary = format!(
                "سيتم ختم ملفات PDF في «{}» بالنص: «{}» وحفظها في «{}». هل تريد المتابعة؟",
                input_folder, task_text, output_folder
            );
            let confirmed = app.dialog()
                .message(&summary)
                .title("تأكيد الختم/التوقيع")
                .buttons(tauri_plugin_dialog::MessageDialogButtons::OkCancelCustom(
                    "تأكيد والختم".into(), "إلغاء".into()))
                .blocking_show();
            if !confirmed {
                return Ok(serde_json::json!({
                    "folder": output_folder, "message": "أُلغي الختم بناءً على اختيارك.",
                    "files": [], "ok": false
                }));
            }
            // every PDF in the input folder -> <output>/<name>_stamped.pdf (originals untouched)
            run_core(&app, &["stamp", &input_folder, "--text", &task_text, "--out", &output_folder], None)
        }
        // create/edit: full agent pipeline (المخطط → الكاتب → المراجع)
        _ => {
            // agents work on COPIES in the output folder; the input folder is never edited
            let source = if input_folder.trim().is_empty() { None } else { Some(input_folder.clone()) };
            let mut spec = serde_json::json!({
                "task": task_text, "workdir": output_folder, "base_url": base_url, "model": model,
                "disabled_skills": disabled_skills
            });
            if let Some(src) = source {
                spec["source"] = serde_json::Value::String(src);
            }
            let nonce = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_nanos()).unwrap_or(0);
            let spec_path = std::env::temp_dir()
                .join(format!("alkatib-spec-{}-{}.json", std::process::id(), nonce));
            std::fs::write(&spec_path, serde_json::to_string_pretty(&spec).unwrap())
                .map_err(|e| e.to_string())?;
            let res = run_core(&app, &["agent", &spec_path.to_string_lossy()], Some(&api_key));
            let _ = std::fs::remove_file(&spec_path); // wipe spec (contains task details)
            res
        }
    }?;

    // bootstrap: attach the harvested profile (style/samples/forms) for the sample pane
    let mut payload = r.clone();
    if task == "bootstrap" {
        let prof = format!("{}/forge-profile", output_folder.trim_end_matches(['\\', '/']));
        let read_json = |name: &str| -> serde_json::Value {
            std::fs::read_to_string(format!("{}/{}", prof, name))
                .ok()
                .and_then(|s| serde_json::from_str(&s).ok())
                .unwrap_or(serde_json::Value::Null)
        };
        payload["profile"] = serde_json::json!({
            "style": read_json("style.json"),
            "forms": read_json("forms.json"),
            "profile": read_json("profile.json"),
        });
    }

    let files: Vec<String> = payload.get("manifest").and_then(|m| m.get("files")).and_then(|f| f.as_array())
        .map(|a| a.iter().filter_map(|f| f.get("path").and_then(|p| p.as_str()).map(String::from)).collect())
        .unwrap_or_default();
    let folder = payload.get("arabic_summary").and_then(|s| s.get("folder")).and_then(|f| f.as_str())
        .map(String::from).unwrap_or_else(|| output_folder.clone());
    let message = payload.get("arabic_summary").and_then(|s| s.get("message")).and_then(|m| m.as_str())
        .map(String::from).unwrap_or_else(|| "انتهت المعالجة.".into());
    Ok(serde_json::json!({ "folder": folder, "message": message, "files": files, "ok": payload.get("ok"), "profile": payload.get("profile"), "raw": payload }))
}

// Rust: run the capture model (LLM-assisted style & forms extraction)
#[tauri::command]
async fn capture_forms(app: tauri::AppHandle, folder: String, output: String, base_url: String, model: String, api_key: String) -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        run_core(&app, &["capture", &folder, &output, "--base-url", &base_url, "--model", &model], Some(&api_key))
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn list_skills(app: tauri::AppHandle) -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(move || run_core(&app, &["skills"], None))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn search_online_skills(app: tauri::AppHandle, query: String, limit: Option<u32>) -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let lim = limit.unwrap_or(15).to_string();
        run_core(&app, &["skills_search", &query, "--limit", &lim], None)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn install_online_skill(app: tauri::AppHandle, source: String, skill_id: String) -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        run_core(&app, &["skills_install", &source, &skill_id], None)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn add_custom_skill(app: tauri::AppHandle, spec: serde_json::Value) -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let nonce = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_nanos()).unwrap_or(0);
        let spec_path = std::env::temp_dir()
            .join(format!("alkatib-skill-{}-{}.json", std::process::id(), nonce));
        std::fs::write(&spec_path, serde_json::to_string_pretty(&spec).unwrap())
            .map_err(|e| e.to_string())?;
        let res = run_core(&app, &["skills_add", &spec_path.to_string_lossy()], None);
        let _ = std::fs::remove_file(&spec_path);
        res
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn import_skill_file(app: tauri::AppHandle) -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let picked = app.dialog()
            .file()
            .set_title("اختر ملف المهارة (SKILL.md)")
            .add_filter("Markdown", &["md", "markdown", "txt"])
            .blocking_pick_file();
        match picked {
            Some(p) => run_core(&app, &["skills_import", &p.to_string()], None),
            None => Ok(serde_json::json!({ "ok": false, "cancelled": true })),
        }
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn remove_custom_skill(app: tauri::AppHandle, name: String) -> Result<serde_json::Value, String> {
    tauri::async_runtime::spawn_blocking(move || {
        run_core(&app, &["skills_remove", &name], None)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .register_uri_scheme_protocol("dfapp", |ctx, req| apps::asset(ctx.webview_label(),req.uri().path()))
        .invoke_handler(tauri::generate_handler![apps::apps_manage, apps::apps_reply, apps::app_request, pick_folder, run_job, capture_forms, check_provider, default_output_folder,
            list_skills, search_online_skills, install_online_skill, add_custom_skill, import_skill_file, remove_custom_skill,
            settings::save_settings, settings::load_settings,
            portable::portable_status, portable::create_shortcuts, portable::remove_shortcuts])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
