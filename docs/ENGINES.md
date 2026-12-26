# Browser engines and Glint status

CamouFlow runs profiles on third-party engines (Camoufox, CloakBrowser) and on Glint, our own Chromium fork, which the program downloads by itself. Glint has been checked on one computer, with AMD graphics; Intel and NVIDIA are not checked yet. This page keeps the engine details that used to live in the README. [Back to README](../README.md).

## Choose your engine

| Engine | Foundation | Status |
| --- | --- | --- |
| **Camoufox** | Third-party Firefox-based engine | Integrated configurable anti-detect profiles |
| **CloakBrowser** | Third-party Chromium-based engine | Integrated configurable anti-detect profiles |
| **Glint** | **Our public Chromium/Blink fork** | Windows, chosen per profile and downloaded by the program; native C++/Mojo policies |

Settings differ by engine. Glint is not a renamed third-party browser and does
not silently substitute unsupported settings. The desktop release does not
necessarily contain the latest Glint development build.

### Glint: implementation at a glance

| Area | What exists | What remains |
| --- | --- | --- |
| Identity & contexts | Private profile keys; browser-owned partition/surface derivation | Complete coherent device-passport generator |
| Hardware & fonts | Native CPU/memory ceilings and installed Windows-font selection | Cross-platform device emulation |
| WebRTC & automation | Native routing and selected automation/headless/CDP signal policies | External leak checks; **no full CDP invisibility** |
| Worker/document delivery | Native policies checked across frames/workers, concurrent profiles and restarts | Wider compatibility and production admission |
| Canvas / GPU / Audio | Canvas candidates; upstream GPU/audio behavior | **Protection incomplete and not activated** |
| TLS / HTTP | Upstream Chromium/BoringSSL | Same-route measurements; no custom ClientHello spoofing |
| Mobile & platforms | Viewport/touch Web Emulation; verified Windows development runtime | Not real Android/iOS; Linux/macOS runtime checks deferred |

[Public patches](../native/patches) · [Architecture](../native/ARCHITECTURE.md) ·
[Capabilities](NATIVE_ENGINE.md) · [Roadmap (RU)](GLINT_ROADMAP.ru.md)

### Glint: verified, not advertised

**Windows · Chromium 148.0.7778.96 · patches 001–062** — pinned development
baseline, not a production release or a claim of current security updates.

| Check | Recorded result |
| --- | --- |
| Installed Windows package | **160/160 checks passed across 8 local gates**; 261 checksummed files |
| Experimental policy activation | Two concurrent profiles, restarts and frames/workers passed through the manager runtime; reviewed package only |
| Text rendering | Native/grayscale combined checks passed in eight first-script scopes; raw pixels, formats and HDR retained |
| Scenarios & Recorder | Real manager execution, capture and replay passed with experimental policies active |
| Development rollback | Five persistent stores retained across four same-Chromium release switches |
| External fingerprint/bot services | **Not rerun for this package/policy combination** |
| reCAPTCHA / real-key Turnstile / hCaptcha | **No verified scores or universal PASS claim** |

[Full test matrix & build history](GLINT_TEST_MATRIX.md): CreepJS, Pixelscan,
BrowserScan, Sannysoft, BrowserLeaks, Fingerprint Playground, TLS/HTTP and more.
Earlier builds' observations do not transfer. No guaranteed CAPTCHA scores or site access.
