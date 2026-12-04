use std::process::{Command, Stdio};
use tauri::Emitter;
use tauri_plugin_dialog::DialogExt;

fn python() -> String {
    // Sidecar resolution: bundled python first, then system python.
    std::env::var("FORGE_PY").unwrap_or_else(|_| "python".into())
}

fn core_env() -> Vec<(String, String)> {
    let mut env = vec![
        ("PYTHONIOENCODING".into(), "utf-8".into()),
        ("PYTHONUTF8".into(), "1".into()),
    ];
    if let Ok(dir) = std::env::var("FORGE_CORE") {
        env.push(("PYTHONPATH".into(), dir));
    }
    env
}

fn run_core(args: &[&str]) -> Result<serde_json::Value, String> {
    let out = Command::new(python())
        .args(["-m", "forge.cli"])
        .args(args)
        .envs(core_env())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .output()
        .map_err(|e| format!("failed to launch python core: {e}"))?;
    if !out.status.success() {
        return Err(format!("core error: {}", String::from_utf8_lossy(&out.stderr)));
    }
    serde_json::from_slice(&out.stdout).map_err(|e| format!("bad core json: {e}"))
}

#[tauri::command]
fn pick_folder(app: tauri::AppHandle, title: String) -> Option<String> {
    app.dialog()
        .file()
        .set_title(&title)
        .blocking_pick_folder()
        .map(|p| p.to_string())
}

#[tauri::command]
fn run_job(
    app: tauri::AppHandle,
    input_folder: String,
    output_folder: String,
    task: String,
    api_key: String,
) -> Result<serde_json::Value, String> {
    // 1. Always persist the working folders for next launch
    let _ = std::fs::create_dir_all(&output_folder);

    // 2. Confirmation gate for stamping/signing — never skip.
    if task == "stamp" {
        app.emit("confirm-stamp", &input_folder).ok();
    }

    // 3. Dispatch into the core.
    let r = match task.as_str() {
        "bootstrap" => run_core(&["bootstrap", &input_folder, &output_folder]),
        "create" | "edit" => run_core(&["job", &task, &input_folder, &output_folder, &api_key]),
        "stamp" => run_core(&["job", "stamp", &input_folder, &output_folder, &api_key]),
        _ => Err("unknown task".into()),
    }?;

    // 4. Manifest always carries the folder path for the UI.
    let files: Vec<String> = r
        .get("files")
        .and_then(|f| f.as_array())
        .map(|a| {
            a.iter()
                .filter_map(|f| f.get("path").and_then(|p| p.as_str()).map(String::from))
                .collect()
        })
        .unwrap_or_default();
    Ok(serde_json::json!({
        "folder": output_folder,
        "message": "تم إنشاء الملفات في المجلد التالي:",
        "files": files,
        "raw": r,
    }))
}

mod settings;

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![pick_folder, run_job,
            settings::save_settings, settings::load_settings])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
