use std::fs;
use std::path::PathBuf;
use tauri::Manager;

fn settings_path(app: &tauri::AppHandle) -> PathBuf {
    let dir = app
        .path()
        .app_config_dir()
        .unwrap_or_else(|_| PathBuf::from("."));
    let _ = fs::create_dir_all(&dir);
    dir.join("settings-store.json")
}

use serde_json::{Value, json};
use std::sync::Mutex;
static LOCK: Mutex<()> = Mutex::new(());

#[cfg(windows)]
fn protect(data: &[u8], encrypt: bool) -> Result<Vec<u8>, String> {
    use std::ptr::{null, null_mut};
    use windows_sys::Win32::{Foundation::LocalFree, Security::Cryptography::*};
    let src = CRYPT_INTEGER_BLOB {
        cbData: data.len().try_into().map_err(|_| "settings too large")?,
        pbData: data.as_ptr().cast_mut(),
    };
    let mut dest = CRYPT_INTEGER_BLOB::default();
    // DPAPI owns the output allocation until LocalFree. No machine-wide flag.
    unsafe {
        let ok = if encrypt {
            CryptProtectData(
                &src,
                null(),
                null(),
                null(),
                null(),
                CRYPTPROTECT_UI_FORBIDDEN,
                &mut dest,
            )
        } else {
            CryptUnprotectData(
                &src,
                null_mut(),
                null(),
                null(),
                null(),
                CRYPTPROTECT_UI_FORBIDDEN,
                &mut dest,
            )
        };
        if ok == 0 {
            return Err(std::io::Error::last_os_error().to_string());
        }
        let bytes = std::slice::from_raw_parts(dest.pbData, dest.cbData as usize).to_vec();
        LocalFree(dest.pbData.cast());
        Ok(bytes)
    }
}

#[cfg(not(windows))]
fn protect(_: &[u8], _: bool) -> Result<Vec<u8>, String> {
    Err("يلزم Windows لحفظ الإعدادات".into())
}

fn store(path: &std::path::Path) -> Result<Value, String> {
    match fs::read(path) {
        Ok(bytes) => serde_json::from_slice(&bytes).map_err(|e| e.to_string()),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(json!({})),
        Err(e) => Err(e.to_string()),
    }
}

fn persist(path: &std::path::Path, mut data: Value, key: &str, value: &str) -> Result<(), String> {
    let encrypted = protect(value.as_bytes(), true)?;
    if protect(&encrypted, false)? != value.as_bytes() {
        return Err("تعذّر حفظ الإعدادات".into());
    }
    data[key] = json!({"dpapi": encrypted});
    let f = tempfile::NamedTempFile::new_in(path.parent().unwrap()).map_err(|e| e.to_string())?;
    serde_json::to_writer(f.as_file(), &data).map_err(|e| e.to_string())?;
    f.as_file().sync_all().map_err(|e| e.to_string())?;
    f.persist(path).map_err(|e| e.to_string())?;
    Ok(())
}

fn restore(path: &std::path::Path, key: &str, migrate: bool) -> Result<Option<String>, String> {
    let data = store(path)?;
    let Some(entry) = data.get(key) else {
        return Ok(None);
    };
    if let Some(plain) = entry.as_str() {
        if migrate {
            persist(path, data.clone(), key, plain)?;
        }
        return Ok(Some(plain.to_owned()));
    }
    let bytes: Vec<u8> =
        serde_json::from_value(entry["dpapi"].clone()).map_err(|e| e.to_string())?;
    String::from_utf8(protect(&bytes, false)?)
        .map(Some)
        .map_err(|e| e.to_string())
}

#[tauri::command]
pub fn save_settings(app: tauri::AppHandle, key: String, value: String) -> Result<(), String> {
    let _lock = LOCK.lock().map_err(|e| e.to_string())?;
    let path = settings_path(&app);
    persist(&path, store(&path)?, &key, &value)
}

#[tauri::command]
pub fn load_settings(app: tauri::AppHandle, key: String) -> Result<Option<String>, String> {
    let _lock = LOCK.lock().map_err(|e| e.to_string())?;
    restore(&settings_path(&app), &key, true)
}

#[cfg(all(test, windows))]
#[test]
fn migrate_and_roundtrip() {
    let dir = tempfile::tempdir().unwrap();
    let p = dir.path().join("store.json");
    fs::write(&p, r#"{"settings":"synthetic-key","other":1}"#).unwrap();
    for _ in 0..2 {
        assert_eq!(
            restore(&p, "settings", true).unwrap().unwrap(),
            "synthetic-key"
        );
        assert!(!fs::read_to_string(&p).unwrap().contains("synthetic-key"));
        assert_eq!(store(&p).unwrap()["other"], 1);
    }
}

// The pilot may read the main provider, but never writes the main profile.
pub(crate) fn main_provider(app: &tauri::AppHandle) -> Result<Value, String> {
    let path = app
        .path()
        .config_dir()
        .map_err(|_| "Settings unavailable")?
        .join("com.alkatib.app")
        .join("settings-store.json");
    let _lock = LOCK.lock().map_err(|_| "Settings busy")?;
    let raw = restore(&path, "alkatib.settings.v1", false)?
        .ok_or("Configure the provider in DocForge")?;
    let data: Value = serde_json::from_str(&raw).map_err(|_| "Invalid DocForge settings")?;
    let provider = data["providers"]
        .as_array()
        .and_then(|rows| rows.iter().find(|p| p["active"] == true))
        .filter(|p| p["verified"] == true && p["model"].as_str().is_some_and(|m| !m.is_empty()))
        .ok_or("Verify the active provider in DocForge")?;
    Ok(
        json!({"baseUrl":provider["baseUrl"],"model":provider["model"],"apiKey":provider["apiKey"],"name":provider["name"]}),
    )
}
