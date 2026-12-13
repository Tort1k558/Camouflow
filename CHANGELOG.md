# Changelog

All notable changes to CamouFlow are documented here. The version number lives
in `app/version.py`; releases are tagged on GitHub with a ready-to-run Windows
build attached.

## Unreleased

## 0.4.4 - 2026-12-13

Maintenance release for the desktop app. Glint remains a development preview.

- Fixed Camoufox not starting on new installations. The app now installs the
  tested browser build (152.0.4-beta.30) instead of the newest upstream release;
  upstream v159.0-beta.46 renamed the executable, which the bundled wrapper
  cannot start. A working installed build is kept; an unstartable one is
  replaced by the tested build on the next Camoufox launch.
- Fixed the scenario recorder losing its binding after a page calls
  `document.open`; pending recorded actions are flushed instead of dropped.
- Profile storage reads are now serialized with the atomic writes on Windows,
  removing a window where a reader could observe a half-replaced file.
- Fixed Glint profile-lock cleanup when Playwright driver startup fails or the
  startup task is cancelled. Terminal failed starts now allow a clean retry;
  pending startup and shutdown operations continue to retain profile ownership.
- Extended Glint cleanup to handle a driver that fails while cancelled startup
  teardown is waiting for it, preserving the original cancellation and releasing
  ownership only after the driver task reaches a terminal failed state.
- Exporting a Glint profile with sessions is refused while its browser is open.
- Glint preview settings: persisted media preferences, per-profile pinned
  environment settings, reviewed Windows text-rendering presets and resource
  usage of the owned process tree in the profile list. These are experimental
  and do not change the unfinished Canvas/GPU/audio status.
- Keyboard navigation fixes in the browser settings forms.
- Build: `build.bat` honours `CAMOUFLOW_BUILD_ROOT` for build output and
  temporary files; the package pins the tested Python and JS driver together.

## 0.4.3 - 2026-10-12

- Added the experimental **Glint** engine integration: independent persistent
  Chromium runtime, owned profiles, lifecycle checks, observed diagnostics and
  local checksum-verified release management. Camoufox/CloakBrowser remain available.
- Glint is a development preview, not a bundled production anti-detect engine.
  Own-fork branding/readiness drafts and Canvas/GPU/audio protection are unfinished;
  privacy requests require verified runtime capability admission.
- Added a focused Windows Glint build guide, architecture and capability-status
  table. Consolidated historical verification notes into actionable requirements.
- Removed the autonomous development diary from public tracking while preserving
  it locally. Build outputs, machine-specific reports and private server code stay
  outside public source.
- Added contribution guidelines, Contributor Covenant, security policy, private
  vulnerability reporting and structured bug/feature/engine/PR templates.

## 0.4.2 - 2026-10-11

- Added **Tasks → Team center** and the team-center guide. Desktop credentials
  are never transferred in the console URL; local execution remains unchanged.
- Private team assignments: assignees, deadlines, priorities, discussion,
  matching hosted/local runs and manager review. Runs and assignments remain
  separate; failed runs do not complete assignments.
- Shared manual-intervention queue with exclusive bounded browser claims and
  immediate invalidation when assignment/access permissions are revoked.
- Atomic ownership transfer and stricter invitation/member role ceilings.
- Team-center backend stays private. Requires server revision `0012_team_center`;
  existing team-wide resource permissions and one hosted browser slot remain.

## 0.4.1 - 2026-10-10

- Added **Tasks → Hosted tasks**, opening the configured server's console without
  transferring desktop credentials in a URL. Local workflows remain unchanged.
- Private hosted service: UTF-8 CSV datasets, per-row results/change tracking,
  interval/daily schedules, approval, selected-row retries and signed completion
  webhooks. Runs continue while the desktop is closed.
- Ephemeral hosted JavaScript browser with manual login/CAPTCHA/review checkpoints,
  authenticated screenshots, bounded input controls and cancellation cleanup.
  No saved login state, arbitrary uploaded scripts or CAPTCHA bypass.
- Added hosted-task user documentation. Backend/worker sources remain private;
  administrator-approved domains and one bounded hosted browser slot apply.

## 0.4.0 - 2026-10-02

- AI tasks: starting URL/host policy, action confirmations, operator questions,
  pause/resume and partial action retention on stop; fixed silent click fallback
  and stale provider/profile readiness.
- Bounded table/text extraction, source URLs, preview and JSON/CSV export;
  editable contents excluded from snapshots, typed-password redaction hardened.
- Parameterized drafts, read-only replay/schema checks, workspace-scoped local
  history/restore and reviewed local starters with an isolated catalog demo.
- Local read-only JSON CLI using the existing run queue, shared desktop/CLI
  workspace lock, optional restricted MCP adapter and inactive n8n example.
- Added workflow walkthroughs and real-browser/UI verification scripts; fixed
  write_file traversal outside the outputs directory.

- Removed ~8,700 lines of dead legacy Qt-Widgets UI (`app/ui/main_window`,
  `app/ui/tabs`, `app/ui/scenario_editor.py`, `app/ui/style.py`,
  `app/ui/icons.py`, unused `run`/`cookies` bridges, `app/stages/stage_ads.py`).
  The QML app is the only interface; nothing user-facing changes.
- Added `app/version.py` as the single source of the version: shown in the
  window title and embedded into the Windows version resource of the EXE
  (`version_info.txt`, wired through `camouflow.spec`).
- Added this changelog.

## 0.3.1 — 2026-09-28

- Improved scenario automation release flow (run queue polish).
- Improved desktop workspace, scenario recording and profile lifecycle.
- Modern flat proxies list; fixed row stretching and the stat strip layout.
- Global toast notifications for app events.
- Account page: compact team console, sidebar account pod, non-blocking cloud
  calls with an async-fail fix.

## 0.3.0 — 2026-09-20

- Built-in AI browser agent (any OpenAI-compatible provider, including local
  Ollama) working on both engines; actions can be saved as a replayable
  scenario.
- Python scripting step for scenarios, executed in a supervised process with
  per-workspace approval.
- Run queue: persistent jobs, parallelism 1–8, one job per profile, interrupt
  handling after restart; results with screenshots and Playwright traces.

## 0.2.0 — 2026-09-19

- Teams v2 on the desktop: conflict center, pool sharing, invites UX.
- Google sign-in in the desktop app; cloud connection to camouflow.site by default.
- First public Windows build linked from the READMEs.

## Earlier

- Initial public repository and documentation (bilingual EN/RU README,
  camouflow.site docs).
