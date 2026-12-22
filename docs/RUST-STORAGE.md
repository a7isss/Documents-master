# Rust build storage in DocForge

Run Cargo commands from `app/docforge/src-tauri`. This repository has other worktrees and the repository root has no Cargo manifest.

## Why the directory grows

Cargo trades disk space for rebuild speed. Development builds normally include full debug information and incremental compiler state. Dependency revisions, feature combinations, target triples, compiler versions and incompatible profiles can leave multiple sets of artifacts. Checks and tests may share some artifacts. Old project outputs can persist even when Cargo manages its separate download cache.

## Routine for a small disk

1. Review the changes and run Python and frontend checks before starting Rust. Use `cargo check --locked` during development. It skips the final executable link but still builds host tools, build scripts and procedural macros.
2. Build an executable once when the changes are ready for native verification. Keep one isolated target through that verification, copy out only the deliverables, then clean the target. Never run a broad cleanup against another worktree.
3. From PowerShell use `./scripts/isolated-cargo.ps1 -Mode check` from `app/docforge`. For a disposable desktop build, build the frontend and prepare the bundled Python resources first, then run `./scripts/isolated-cargo.ps1 -Mode build -OutputDirectory D:/my-preview`. The helper preserves the binary only. Tauri installer and portable packaging require the normal release scripts and runtime resources.
4. For manual cleanup, first confirm the target path using `cargo metadata --format-version 1 --no-deps`. Stop that build. Run `cargo clean --target-dir <confirmed-path>` or plain `cargo clean` only when the resolved default target belongs to this checkout. Check the reported bytes and verify the folder is absent or empty in Explorer. On Unix use `du -sh target` before cleanup.
5. Reserve space for temporary linker files and Windows paging. A source-only check cannot prove runtime behavior. Keep WSL builds in the Linux filesystem when targeting Linux.

## Optional settings

For faster repeated local development, consider these project-local settings in `.cargo/config.toml`. Start with line tables. Disable incremental state if disk space is more important than rebuild speed. No global changes are required.

```toml
[profile.dev]
debug = "line-tables-only"
# debug = 0       # alternative when symbols aren't needed
# incremental = false
```

For frequent builds across projects, a bounded compiler cache can reuse some compilations. It still needs a target directory. Install with `cargo install sccache`, set `rustc-wrapper = "sccache"` under `[build]` and choose a budget such as `$env:SCCACHE_CACHE_SIZE = "1G"` only if space permits. Check `sccache --show-stats` after rebuilding. Do not assume a fixed percentage of savings.

For older inactive workspaces, `cargo install cargo-sweep` provides optional age-based cleanup. Review its help and restrict `cargo sweep --time 14 --recursive <projects-dir>` to directories you own and intend to clean. This is separate from cleaning the disposable target after each verification run.
