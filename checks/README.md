<p align="center"><b>English</b> · <a href="README.ru.md">Русский</a></p>

# Open checks

What we say about Glint, you can check yourself. [Results of the runs on GitHub](https://github.com/Tort1k558/Camouflow/actions/workflows/checks.yml) are open:
they run on a clean Windows every Monday. There is no need to trust our computer.

| Check | What it shows |
| --- | --- |
| `proxy_leak.py` | Reads every packet that leaves the computer and asks Windows who sent it. With an HTTP or SOCKS5 proxy Glint must send nothing past it, also after the proxy dies: pages, DNS, WebRTC, prefetch, web sockets. A run without a proxy comes first, and there the browser must be caught. |
| `profiles_differ.py` | Opens twelve profiles twice. No two may look the same as a whole, and none may change between its openings. |

## Run it on your computer

Windows, Python 3.12, a terminal opened as administrator for the first check, no VPN:

```bat
pip install -r requirements.txt
python checks\proxy_leak.py 10
python checks\profiles_differ.py 24
```

Glint, about 200 MB, is downloaded into a temporary folder; your profiles are not touched.
Another build: set `GLINT_EXE` to its `chrome.exe`.

## How to read the result of `proxy_leak.py`

- **PASS**: nothing went past the proxy.
- **FAIL**: something went past it, or the run without a proxy did not notice the browser.
- **UNSURE**: no leak was seen, but the check is not complete: Windows could not say whose some packets were, or a page did not open or answer. Close other programs and repeat.

On GitHub there are always packets to `168.63.129.16`: this is the machine talking to Microsoft's cloud, in which it runs. They are printed and not counted.

## What these checks do not show

- That a site will not recognise the browser. Every site decides in its own way.
- IPv6 leaks: only IPv4 packets are read.
- Variety of graphics cards: the servers of GitHub have none, so all profiles name the same one there. Fonts, sound and the browser version are the same in all profiles of a computer; the check prints it.

Found a leak that the check misses? [Tell us](https://github.com/Tort1k558/Camouflow/issues/new/choose).
