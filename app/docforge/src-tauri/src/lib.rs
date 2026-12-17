use std::process::{Command, Stdio};
use tauri::Manager;
use tauri_plugin_dialog::DialogExt;

pub mod settings;

fn python(app: &tauri::AppHandle) -> String {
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

fn core_env(api_key: Option<&str>) -> Vec<(String, String)> {
    let mut env = vec![
        ("PYTHONIOENCODING".into(), "utf-8".into()),
        ("PYTHONUTF8".into(), "1".into()),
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

fn run_core(app: &tauri::AppHandle, args: &[&str], api_key: Option<&str>) -> Result<serde_json::Value, String> {
    let out = Command::new(python(app))
        .args(["-m", "forge.cli"])
        .args(args)
        .envs(core_env(api_key))
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .output()
        .map_err(|e| format!("فشل تشغيل محرك الكاتب — تأكد من تثبيت بايثون: {e}"))?;
    if !out.status.success() {
        return Err(format!("فشل محرك المعالجة: {}", String::from_utf8_lossy(&out.stderr)));
    }
    serde_json::from_slice(&out.stdout).map_err(|e| format!("مخرجات غير صالحة من المحرك: {e}"))
}

#[tauri::command]
fn pick_folder(app: tauri::AppHandle, title: String) -> Option<String> {
    app.dialog()
        .file()
        .set_title(&title)
        .blocking_pick_folder()
        .map(|p| p.to_string())
}

// Native confirmation dialog for stamping/signing — the UI must call this BEFORE run_job(task=stamp).
#[tauri::command]
fn confirm_stamp(app: tauri::AppHandle, summary: String) -> bool {
    app.dialog()
        .message(summary)
        .title("تأكيد الختم/التوقيع")
        .buttons(tauri_plugin_dialog::MessageDialogButtons::OkCancelCustom("تأكيد والختم".into(), "إلغاء".into()))
        .blocking_show()
}

#[tauri::command]
fn run_job(
    app: tauri::AppHandle,
    input_folder: String,
    output_folder: String,
    task: String,
    task_text: String,
    base_url: String,
    model: String,
    api_key: String,
) -> Result<serde_json::Value, String> {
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
                "سيتم ختم الملفات في «{}» بالنص: «{}» وحفظها في «{}». هل تريد المتابعة؟",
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
            run_core(&app, &["stamp", &input_folder, "--text", &task_text, "--out",
                       &format!("{}/{}_stamped.pdf", output_folder.trim_end_matches(['\\','/']),
                                std::path::Path::new(&input_folder).file_stem().and_then(|s| s.to_str()).unwrap_or("doc"))],
                     None)
        }
        // create/edit: full agent pipeline (المخطط → الكاتب → المراجع)
        _ => {
            let spec = serde_json::json!({
                "task": task_text, "workdir": input_folder,
                "base_url": base_url, "model": model
            });
            let spec_path = std::env::temp_dir().join(format!("alkatib-spec-{}.json", std::process::id()));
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
fn capture_forms(app: tauri::AppHandle, folder: String, output: String, base_url: String, model: String, api_key: String) -> Result<serde_json::Value, String> {
    run_core(&app, &["capture", &folder, &output, "--base-url", &base_url, "--model", &model], Some(&api_key))
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![pick_folder, run_job, confirm_stamp, capture_forms,
            settings::save_settings, settings::load_settings])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
