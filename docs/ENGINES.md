# Browsers inside CamouFlow

Every profile runs in one of three browsers. Glint is our own; the other two are made by other people.
[Back to README](../README.md).

| Browser | Based on | For whom |
| --- | --- | --- |
| **Glint** | Chromium 159, our build | The default for new profiles on a computer with a video card |
| [Camoufox](https://github.com/daijro/camoucat) | Firefox 152 | The default on a server without a video card, and for those who want Firefox |
| [CloakBrowser](https://github.com/CloakHQ/CloakBrowser) | Chromium 146 | Kept for profiles that were made in it |

The program downloads each of them by itself. Settings differ by browser, and a setting that a browser cannot carry out is
not replaced in silence.

## What a Glint profile changes, and what it leaves

| | |
| --- | --- |
| Processor and memory | Of its own in every profile, in pairs that are sold in ordinary computers |
| Video card | Another model of the same generation as yours, so that what a page can measure fits the name |
| Text drawing and display scale | Of its own in every profile; the scale is real, as set in Windows |
| Fonts | Only those of Windows are shown, not the ones you have installed (profiles made since Glint 1.4) |
| Time zone and language | By the address of the proxy, in pages and in workers |
| WebRTC | With a proxy it goes only through the proxy |
| Sound, TLS and HTTP | As in ordinary Chromium, nothing is invented |
| Automation | The test pages that we checked do not see the connected program since Glint 1.5 |

A profile keeps these values for its whole life: for a site it stays the same computer.

## What we do not claim

- Glint has been checked on one computer, with AMD graphics. Intel and NVIDIA are not checked yet.
- It is for Windows 10 and 11. There is no version for macOS, Linux or phones.
- On a rented server without a video card sites see that there is none.
- It does not solve captchas, and nobody can promise that a site never notices anything.

## Look for yourself

- [Open checks](../checks/README.md) read every packet that Glint sends; their runs on GitHub are public.
- [Patches](../native/patches) and the [build guide](../native/BUILDING.md).
- The [test matrix](GLINT_TEST_MATRIX.md) and the [roadmap](GLINT_ROADMAP.ru.md) (Russian) are a diary of development. Most of
  their records belong to earlier builds.
