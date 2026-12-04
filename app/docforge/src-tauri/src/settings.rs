use std::fs;
use std::path::PathBuf;
use tauri::Manager;

fn settings_path(app: &tauri::AppHandle) -> PathBuf {
    let dir = app.path().app_config_dir().unwrap_or_else(|_| PathBuf::from("."));
    let _ = fs::create_dir_all(&dir);
    dir.join("settings-store.json")
}

#[tauri::command]
pub fn save_settings(app: tauri::AppHandle, key: String, value: String) -> Result<(), String> {
    let path = settings_path(&app);
    let mut store: serde_json::Value = fs::read_to_string(&path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_else(|| serde_json::json!({}));
    store[key] = serde_json::Value::String(value);
    fs::write(&path, serde_json::to_string_pretty(&store).unwrap())
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub fn load_settings(app: tauri::AppHandle, key: String) -> Result<Option<String>, String> {
    let path = settings_path(&app);
    let store: serde_json::Value = fs::read_to_string(&path)
        .ok()
        .and_then(|s| serde_json::from_str(&s).ok())
        .unwrap_or_else(|| serde_json::json!({}));
    Ok(store.get(key).and_then(|v| v.as_str()).map(String::from))
}
