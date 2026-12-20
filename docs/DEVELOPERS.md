# الكاتب (Al-Katib) — developer notes

| Part | Path |
|---|---|
| Python core (`forge`: read / search / outline / patch / validate / manifest / bootstrap / stamp / agents) | `core/` |
| Tauri 2 desktop app (Rust bridge + vanilla TS, RTL UI) | `app/docforge/` |
| OpenCode skill | `.opencode/skills/forge/`, `app/skill/forge/` |
| Agent Skills (SKILL.md registry, triggers, budgets) | `core/forge/skills/registry.json`, `core/forge/skills/*/` |
| RTL audit/repair + Hijri tools | `core/forge/rtl.py`, `core/forge/hijri.py` |
| AI providers: catalog, key guides, model preferences | `app/docforge/src/providers.ts` (UI `provider-setup.ts`); key check + model choice `core/forge/providers.py` |
| Gate tests | `work/phase*_gate.py` |
| Social images + logo build | `marketing/build.py`, `brand/` |
| Plan and decision record | `docs/PLAN.md` |

## Build the installer

```powershell
python app\docforge\scripts\bundle_python.py   # bundled Python runtime, pinned by scripts\constraints.txt, + THIRD_PARTY_NOTICES
cd app\docforge; npm ci; npm run tauri build   # -> src-tauri\target\release\bundle\nsis\
python scripts\make_portable.py                # portable zip -> src-tauri\target\release\bundle\portable\ (--out DIR to change)
```

`bundle_python.py` installs the exact package set in `app/docforge/scripts/constraints.txt`
and self-tests the installed core (read, agents imports, Arabic stamp). Regenerate the
constraints file deliberately when upgrading dependencies.

## Run the gates

```powershell
work\venv\Scripts\python.exe -I work\phase1_gate.py
work\venv\Scripts\python.exe -I work\phase_agents_gate.py
work\venv\Scripts\python.exe -I work\phase_forms_gate.py
work\venv\Scripts\python.exe -I work\phase_stamp_gate.py
work\venv\Scripts\python.exe work\phase_skills_gate.py
work\venv\Scripts\python.exe work\phase_providers_gate.py
```

## Adding or tuning a skill

1. Put the skill folder in `core/forge/skills/<name>/` (`SKILL.md`, `references/`, `LICENSE`). Vendor only MIT/Apache/BSD skills and pin the commit.
2. Add an entry to `core/forge/skills/registry.json`: `roles`, `formats` (+ `auto_formats` to load whenever those files are in the job), `triggers` (Arabic + English words in the request), a short Arabic `contract` (≤ `budget.contract_chars`, injected into the prompt when triggered), `references`, `source`.
3. Run `work\phase_skills_gate.py` — it checks files, licences, budgets and roles.
4. Rebuild the runtime (`bundle_python.py`) so the skill ships and its licence lands in THIRD_PARTY_NOTICES.

## Portable build

The zip holds the same `docforge.exe` (renamed `AlKatib.exe`), the bundled `resources/`, and a
`portable.flag` file. That flag switches on portable mode (`src-tauri/src/portable.rs`,
`src/portable.ts`): a one-time banner offers Desktop / Start-menu shortcuts (made with
WScript.Shell via PowerShell, no admin), Settings gets a «النسخة المحمولة» card to re-create or
remove them, and shortcuts pointing at an old location are rewritten on launch when the folder was
moved. Settings still live in the user's AppData, shared with the installed version.

## Publish a release

1. Bump the version in `app/docforge/src-tauri/tauri.conf.json`, `app/docforge/package.json`,
   `app/docforge/src-tauri/Cargo.toml`, `core/pyproject.toml`, `core/forge/__init__.py`.
2. Build the installer (above) and smoke-test it on a clean Windows machine without Python.
3. Hash it: `Get-FileHash <installer> -Algorithm SHA256`.
4. Create a GitHub release `vX.Y.Z`, attach the installer and the portable zip (with both hashes), and paste the release notes from
   `docs/RELEASE-NOTES-X.Y.Z.md` plus the SHA-256.

## Regenerate the social images

```powershell
work\venv\Scripts\python.exe marketing\build.py
```
