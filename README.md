<p align="center">
  <img src="images/logo.svg" width="84" alt="CamouFlow" />
</p>

<h1 align="center">CamouFlow</h1>

<p align="center"><b>English</b> · <a href="README.ru.md">Русский</a></p>

<p align="center">
  <b>Describe a browser task once. Review it. Replay it on every profile.</b><br/>
  Open-source desktop app: isolated browser profiles with a built-in AI agent,
  action recorder, visual scenario editor and run queue.
</p>

<p align="center">
  <a href="https://github.com/Tort1k558/Camouflow/releases/latest"><img alt="Latest desktop release" src="https://img.shields.io/github/v/release/Tort1k558/Camouflow?label=release&color=202820&labelColor=d1f366" /></a>
  <a href="https://github.com/Tort1k558/Camouflow/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/Tort1k558/Camouflow/total?color=202820&labelColor=d1f366" /></a>
  <img alt="Windows desktop" src="https://img.shields.io/badge/platform-Windows-202820?labelColor=d1f366" />
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-202820?labelColor=d1f366" /></a>
</p>

<p align="center">
  <a href="https://github.com/Tort1k558/Camouflow/releases/latest"><b>Download for Windows</b></a> ·
  <a href="https://camouflow.site/docs">Documentation</a> ·
  <a href="docs/AI_WORKFLOWS.md">AI quickstart</a> ·
  <a href="CHANGELOG.md">Changelog</a>
</p>

![An AI task extracted a catalog, the result was checked and saved as a repeatable scenario](images/ai-workflow-demo.png)

## How it works

| 1. Describe | 2. Review | 3. Replay |
| --- | --- | --- |
| Write the task in plain words, or press **Record** and do it once by hand. | Inspect every action, the extracted table and its sources; edit steps on the canvas. | Run the saved scenario on selected profiles from the queue, without another model request. |

The AI agent works with any OpenAI-compatible provider, including a local Ollama
model. A scenario saved from an AI task is ordinary steps: it replays the same way
each time and does not spend tokens.

[Watch the UI demo](images/ai-workflow-demo.gif) · [AI quickstart](docs/AI_WORKFLOWS.md) ·
[CLI / MCP / n8n](docs/AI_WORKFLOWS.md#local-cli)

> Model-reported success is not verified replay. Page content goes to your chosen
> AI provider; editable-field exclusion does not remove every possible secret.

## What is inside

| Work with profiles | Build visual scenarios |
| :---: | :---: |
| ![Persistent profiles, tags and per-profile settings](images/profiles.png) | ![Visual scenario editor](images/scenarios.png) |
| Separate sessions, engine settings and proxy assignments. | Connect actions with success/error paths. |

| Capability | What you get |
| --- | --- |
| **AI task → scenario** | Describe an extraction or navigation task; confirm actions; save the result as a parameterized scenario. |
| **Action recorder** | Record clicks, typing and navigation in a Camoufox profile as editable steps. |
| **Visual editor** | A node canvas with success/error branches, variables, tabs, file output and a Python step. |
| **Run queue & debugging** | 1–8 parallel runs, one per profile; step through a failure; screenshots and Playwright traces. |
| **Profiles** | Persistent sessions, tags, per-profile engine settings; unlimited, stored on your disk. |
| **Proxy pools** | Import, health checks, pool assignment; an unavailable proxy fails the run instead of going direct. |
| **Backup & restore** | Checksummed profile archives; restore under a new identity. |
| **Optional team server** | Assignments, linked runs and shared pools through a private server. Local mode needs no account. |

## How it differs from a profile manager

Most open-source anti-detect tools manage profiles and expose an API or MCP server
for an external script or agent. CamouFlow keeps the automation in the app.

| | Typical profile manager | CamouFlow |
| --- | --- | --- |
| Profiles, proxies, fingerprints | Yes | Yes, on Camoufox and CloakBrowser |
| AI | External agent through MCP | Built-in agent; result saved as a replayable scenario |
| Automation without code | Rare | Recorder and node canvas |
| Running on many profiles | Your own script | Built-in queue with history, screenshots and traces |
| Platforms | Often Windows, macOS, Linux | **Windows only for now** |

CamouFlow does not build its fingerprint engine in the stable app: profiles run on
[Camoufox](https://github.com/daijro/camoucat) and
[CloakBrowser](https://github.com/CloakHQ/CloakBrowser). Engine details and the
experimental Glint fork are described in [docs/ENGINES.md](docs/ENGINES.md).

## Get started

**[Download the Windows desktop app](https://github.com/Tort1k558/Camouflow/releases/latest)** →
unpack → run `CamouFlow.exe`. Browser engines download on first launch.
Local mode requires no server login.

<details>
<summary>Run from source · Windows, Python 3.12</summary>

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

Build the desktop app with `build.bat`.
Output: `dist\<build-id>\CamouFlow\CamouFlow.exe`.
To keep desktop packages, work files and temporary files on another drive:

```powershell
$env:CAMOUFLOW_BUILD_ROOT = 'D:\CamouFlowDesktopBuilds'
.\build.bat
```

Output then goes to `D:\CamouFlowDesktopBuilds\dist\<build-id>`;
work and temporary files stay under its `build` directory. This changes only
desktop packaging paths, not user profiles or the separate Chromium workspace.
An unavailable output directory fails the build; it never falls back to C:.
Glint has a separate [Chromium build guide](native/BUILDING.md).

</details>

## Explore

[Desktop reference](docs/DESKTOP_REFERENCE.md) ·
[Hosted tasks](docs-site/docs/hosted-tasks.md) ·
[Team center](docs-site/docs/team-center.md) ·
[Python scenarios](docs-site/docs/python-scripting.md) ·
[Local API](docs/LOCAL_API.md) ·
[API](https://camouflow.site/api) · [Changelog](CHANGELOG.md)

<details>
<summary>Proxy management & workspace overview</summary>

| Proxy pools | Overview |
| :---: | :---: |
| ![Proxy pools and health checks](images/proxies.png) | ![Workspace overview](images/dashboard.png) |

</details>

**Local-first, not a sandbox:** profiles and data are stored locally; optional
cloud work and configured AI providers have separate data flows. Keep archives,
traces and session files private. The optional server is not in this repository.

[Contribute](CONTRIBUTING.md) · [Report a bug](https://github.com/Tort1k558/Camouflow/issues/new/choose) ·
[Code of conduct](CODE_OF_CONDUCT.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
