# Local API

Open profiles and run scenarios from your own scripts. The API is off until you enable it in
**Settings → AI agents and local API**. It works in the local workspace while the application is open.

- It listens only on `127.0.0.1` and refuses requests from web pages. Since 0.10.43 a port of its own is chosen when the API is
  turned on for the first time. Settings shows it: put it into the examples below instead of `36120`.
- Every request needs the key from Settings: `Authorization: Bearer KEY`.
- Answers are JSON. An unsuccessful answer has an `error` text.

| Request | Body | Result |
| --- | --- | --- |
| `GET /v1/status` | | application version |
| `GET /v1/profiles` | | names, browsers, tags, whether a profile is open |
| `POST /v1/profiles` | `name`, optional `browser` (`camoufox`, `cloakbrowser`, `native` for Glint), `tag`, `proxy` | creates a profile |
| `POST /v1/profiles/open` | `name`, optional `hidden` | waits for the browser and returns its `cdp` address |
| `POST /v1/profiles/close` | `name` | closes the browser and saves the session |
| `GET /v1/scenarios` | | names and descriptions |
| `POST /v1/runs` | `scenario`, `profiles` (a list) | starts the scenario and returns run ids |
| `GET /v1/runs?id=ID` | | status and error of one run; without `id`, of all |

## AI agents (MCP)

An agent with MCP support can work in your profiles, in all three browsers including Camoufox.

1. Turn the API on and press **Connect an AI agent**. The settings, with your key, are now in the clipboard.
2. Paste them into the MCP settings of your agent (an `mcpServers` block, for example `.mcp.json` of Claude Code
   or `mcp.json` of Cursor). In Claude Code one command does the same:

```
claude mcp add --transport http camouflow http://127.0.0.1:36120/mcp --header "Authorization: Bearer AGENT_KEY"
```

3. Ask, for example: "Open the profile Shop 01 and tell me what is new in the orders".

Choose **What AI agents may do** in the same place. A change works at once.

| Level | The agent can |
| --- | --- |
| Only read | open and close profiles, open addresses, read pages and tables, take screenshots, see scenarios and runs |
| Work on pages (default) | also click, type, choose and run saved scenarios |
| Also manage profiles | also create profiles, change tags and notes, and move profiles to Deleted profiles |

At no level can it open local files or run its own code. The agent has its own key, which works only at `/mcp`, so the
level cannot be bypassed through the rest of the API. If you connected an agent before version 0.6.1, press
**Connect an AI agent** again to give it this key.

- It acts with the sign-ins of the profile. Give it only the profiles and tasks you would give to a person.
- What it reads, including page text and screenshots, goes to the provider of that agent.
- A page can contain text written to mislead an agent. Watch actions that send, buy or delete something.
- Do not commit the file with the key. **New key** disconnects everyone who has the old one.

## Playwright

```python
import httpx
from playwright.sync_api import sync_playwright

api = httpx.Client(base_url="http://127.0.0.1:36120", headers={"Authorization": "Bearer KEY"}, timeout=180)
opened = api.post("/v1/profiles/open", json={"name": "Shop 01"}).raise_for_status().json()

with sync_playwright() as p:
    browser = p.chromium.connect_over_cdp(opened["cdp"])
    page = browser.contexts[0].new_page()
    page.goto("https://example.com")
    print(page.title())

api.post("/v1/profiles/close", json={"name": "Shop 01"})
```

Use `browser.contexts[0]`: it is the profile itself, with its cookies. A new context would be empty.
Puppeteer connects with `puppeteer.connect({ browserWSEndpoint: opened.cdp, defaultViewport: null })`.

## Limits

- The `cdp` address exists for CloakBrowser and Glint. Camoufox is a Firefox and has none; run
  scenarios on Camoufox profiles instead.
- A profile already opened by hand has no address. Close it and open it through the API.
- While a profile is open through the API, any program on this computer can control that browser
  through its address, as with every CDP connection. The address changes at every launch.
- A scenario with Python code must be approved once in the application window.
