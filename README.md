<p align="center"><b>English</b> · <a href="README.ru.md">Русский</a></p>

<a href="https://camouflow.site"><img src="images/hero-en.webp" alt="CamouFlow: show a browser task once and it repeats itself on every profile" /></a>

<p align="center">
  <a href="https://github.com/Tort1k558/Camouflow/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/Tort1k558/Camouflow?label=release&style=for-the-badge&color=18231c&labelColor=d1f366" /></a>
  <a href="https://github.com/Tort1k558/Camouflow/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/Tort1k558/Camouflow/total?style=for-the-badge&color=18231c&labelColor=d1f366" /></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-18231c?style=for-the-badge&labelColor=d1f366" /></a>
</p>

<h3 align="center">
  <a href="https://github.com/Tort1k558/Camouflow/releases/latest">Download for Windows</a> ·
  <a href="https://camouflow.site/#try">Try it in the browser</a> ·
  <a href="https://camouflow.site/docs">Docs</a> ·
  <a href="https://camouflow.site/changelog">What's new</a>
</h3>

**An antidetect browser for people who do not write code.** Every account gets its own profile
with its own cookies, fingerprint and proxy. Show a task once with the mouse, and CamouFlow repeats
it on all profiles and puts the answers into one table. Free, with no limit on profiles.

![Recording a task: right-click the price, Save this text, run on three profiles, one table](images/demo-record-en.gif)

## Automation without code

| Take a ready one | Show it with the mouse | Describe it in words |
| --- | --- | --- |
| Save a table, watch a price, see where you were signed out. Enter the address of your page and run. | Press **Record** and do it once. A right click saves a text, a price or a whole table. Passwords are not recorded. | Write “collect the names and prices”. AI finds the answer, and you save its steps as a task. From then on it works without AI. You need a key of an AI provider. |

You can edit what was recorded on a canvas of steps. No CSS selectors to write: press
**Show on the page** and click the element you need. A Python step covers the rest.

![A price-watching scenario: open the catalog, read the price, compare it with 100 and write it to a file](images/scenarios.webp)

## One task, every profile and page

![One task ran on three profiles, repeats every three hours and gives one table](images/many-en.webp)

- **Fill it in once.** Tick the profiles and run. The answers of all of them come as one table, no Excel needed.
- **Paste a list of pages,** up to 100 at a time. Every profile goes through it in one window, and the table tells which answer is from which page.
- **Prices in shops.** On 30 December 2026 we tried Ozon, Wildberries, Yandex Market and DNS, four products each: all 16 prices were read. Avito did not let us in. [How to do it](https://camouflow.site/guides/ozon-prices).
- **Let it repeat,** from every 15 minutes to once a day. CamouFlow tells you when an answer changes: a price dropped, or a profile was signed out.
- **It goes on at night and after a restart.** A switch keeps the computer awake, and when your own internet is gone, the task waits instead of raising a false alarm.

## Profiles that never mix

![Profiles with tags, browsers, proxies and status](images/profiles.webp)

- **Everything comes back.** Tabs, cookies and logins return after closing and after a crash.
- **One identity.** Fingerprint, language and time zone stay the same and fit the proxy country.
- **Its own computer.** Text is drawn differently in every profile; the graphics card, processor, memory and display scale are picked from variants that suit your computer, so on a modest one they can repeat. The settings show what sites see. A team that shares sign-ins shares the computer of a profile, too.
- **Many at once.** Select profiles to open, tag, delete or give each its own proxy.
- **Nothing is lost by accident.** Deleted profiles can be restored for 30 days.
- **Extensions** from the Chrome and Firefox stores, for all profiles or for one. An extension that can change the proxy, such as a free VPN, does not load in a profile that has its own.
- **Moving in is easy.** One file exported from AdsPower brings names, sign-ins and proxies of all profiles. A table made from Dolphin's template is read too, and so are cookies of other browsers in JSON or cookies.txt.

![The settings of a profile: which graphics card, processor, memory and screen sites see](images/computer-en.webp)

Choose a browser for every profile. It downloads by itself:

| Browser | Inside | Good to know |
| --- | --- | --- |
| **Glint** | Chromium 159 | Our own build, the newest of the three and the default for new profiles. Checked so far on one computer, with AMD graphics. Not for a rented server without a video card: sites see that |
| [Camoufox](https://github.com/daijro/camoucat) | Firefox 152 | The default on a server without a video card |
| [CloakBrowser](https://github.com/CloakHQ/CloakBrowser) | Chromium 146 | Kept for profiles made in it. On a screen smaller than 1920×1080, or with a Windows scale of 125% and more, its window is larger than the screen |

<table>
  <tr>
    <td width="50%"><img src="images/runs.webp" alt="Run queue with results and a failed step" /><br/><b>Run queue.</b> Up to eight browsers at once. A failed step keeps a screenshot and the reason.</td>
    <td width="50%"><img src="images/proxies.webp" alt="Proxy list with countries, speed and errors" /><br/><b>Proxies.</b> Country, speed and the reason of a failure. A dead proxy stops the run instead of showing your address.</td>
  </tr>
</table>

## How it differs from paid ones

| | CamouFlow | Dolphin Anty, AdsPower, GoLogin |
| --- | --- | --- |
| Free profiles | no limit | 3, 2 and 3 |
| Scenarios, synchronized windows, API | free | Dolphin: from the Starter plan, $10 a month and up |
| Team | free | Dolphin: from the Base plan, $89 a month |
| Code | open | closed |
| **Where they are stronger** | Windows only, help comes in Discussions | macOS and Linux, a support service, years of work |

From the pages of the programs themselves on 30 December 2026. [More, and how to move](https://camouflow.site/switch).

## What test pages say

A Glint profile opened by a person, 30 December 2026, on one computer through a VPN:

| Page | Answer |
| --- | --- |
| [rebrowser bot detector](https://bot-detector.rebrowser.net/) | 24 signs, none red |
| [deviceandbrowserinfo](https://deviceandbrowserinfo.com/are_you_a_bot) | “You are human!”, the same as for ordinary Chrome |
| [Sannysoft](https://bot.sannysoft.com/), [BrowserScan](https://www.browserscan.net/) | nothing suspicious |
| [CreepJS](https://abrahamjuliot.github.io/creepjs/) | 0% headless, 0% stealth, 25% like headless. Ordinary Chrome on the same computer gets the same |
| [Pixelscan](https://pixelscan.net/) | sees no masking and no automation, but marks the proxy and says “inconsistent”. It said the same about ordinary Chrome through this VPN |

These are the signs that show at once. Sites also look at the address, behavior and history of an account, so
nobody can promise to stay unnoticed. Check your own profile on [our page](https://camouflow.site/check).

## Start in three minutes

1. [Download](https://github.com/Tort1k558/Camouflow/releases/latest) the file that ends with `-setup.exe` and run it. Windows may warn that the program is not signed: **More info → Run anyway**.
2. Press **Next**. No administrator rights are needed. Prefer an archive? Take `-windows.zip` and unpack it before the start.
3. Choose what you want to do: keep several accounts apart or automate a task. The browser downloads once.

Does GitHub open badly where you are? The program tells how to get the browser and updates another way, and takes a file from your disk only if it is the real one.

Not sure what to automate? Install a [ready scenario](https://camouflow.site/scenarios):
watch a price, save a table, check that a site works, find a phrase, or see the IP of every profile.
Or follow a [lesson with pictures](https://camouflow.site/guides/all): what an antidetect browser is, a proxy for a profile,
moving cookies, one task for a whole list of pages.

## Use it from your code

Switch on **Settings → AI agents and local API**, and a profile opens for Playwright or Puppeteer:

```python
import httpx
from playwright.sync_api import sync_playwright

api = httpx.Client(base_url="http://127.0.0.1:36120", headers={"Authorization": "Bearer KEY"}, timeout=180)
opened = api.post("/v1/profiles/open", json={"name": "Shop"}).json()

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp(opened["cdp"])
    page = browser.contexts[0].new_page()
    page.goto("https://example.com")
```

This works with Chromium profiles; Camoufox profiles run scenarios. See [Local API](docs/LOCAL_API.md)
and [CLI, MCP and n8n](docs/AI_WORKFLOWS.md#local-cli).

## Good to know

- **Windows only** for now.
- **You can check for leaks yourself.** [Open checks](checks/README.md) read every packet that Glint sends, and the results of the runs on GitHub are public.
- **Your data stays with you.** Profiles and cookies live on your disk. Page content goes only to the AI provider you choose, during an AI task. Profile archives and traces are not encrypted, so keep them private.
- **A server is optional** and only for teams. It is not in this repository.

## Documentation

[Desktop reference](docs/DESKTOP_REFERENCE.md) · [AI tasks](docs/AI_WORKFLOWS.md) ·
[Python steps](docs-site/docs/python-scripting.md) · [Browser engines](docs/ENGINES.md) ·
[Assignments in a team](docs-site/docs/assignments.md)

<details>
<summary><b>Run or build from source</b></summary>

Windows, Python 3.12:

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

`build.bat` makes the desktop package in `dist\<build-id>\CamouFlow`. To keep packages and
temporary files on another drive, set `$env:CAMOUFLOW_BUILD_ROOT = 'D:\CamouFlowDesktopBuilds'`
first; an unavailable directory fails the build instead of falling back to C:.
Our own Chromium engine, Glint, has a separate [build guide](native/BUILDING.md).

</details>

## Take part

Tell us [what broke](https://github.com/Tort1k558/Camouflow/issues/new/choose), share a scenario
in [Discussions](https://github.com/Tort1k558/Camouflow/discussions), or read
[how to contribute](CONTRIBUTING.md). If CamouFlow saved you time, a star helps others find it.

[Changelog](CHANGELOG.md) · [Security](SECURITY.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [MIT license](LICENSE)
