fn main() {
    const COMMANDS: &[&str] = &[
        "pick_folder",
        "run_job",
        "capture_forms",
        "check_provider",
        "default_output_folder",
        "list_skills",
        "search_online_skills",
        "install_online_skill",
        "add_custom_skill",
        "import_skill_file",
        "remove_custom_skill",
        "save_settings",
        "load_settings",
        "portable_status",
        "create_shortcuts",
        "remove_shortcuts",
        "apps_manage",
        "apps_reply",
        "app_request",
    ];
    tauri_build::try_build(
        tauri_build::Attributes::new()
            .app_manifest(tauri_build::AppManifest::new().commands(COMMANDS)),
    )
    .unwrap();
}
