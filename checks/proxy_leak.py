"""Does Glint send anything past its proxy?

Every packet that leaves this computer is read, and Windows is asked which program sent it. Three rounds:

  no proxy   the control: here the browser MUST be caught, otherwise the check itself is blind
  http       everything has to go to the proxy, with the proxy alive and after it dies
  socks5     the same

The proxy is a part of this script. It answers for invented sites itself, so their names must never reach Windows. Real sites
it passes on: the program asks one of them which address the proxy has. Those packets belong to Python, not to Glint. The
pages do what usually leaks: WebRTC, prefetch and preconnect, web sockets, new tabs.

    python checks/proxy_leak.py [minutes]       as administrator, on a computer without a VPN

Limits: IPv4 only; it proves nothing about how sites recognise browsers.
"""
import asyncio
import base64
import collections
import ctypes
import select
import socket
import socketserver
import struct
import sys
import threading
import time
import uuid
from ctypes import wintypes

from common import browser, finish, glint

MINUTES = float(sys.argv[1]) if len(sys.argv) > 1 else 2.0
MARK = "cf" + uuid.uuid4().hex[:10]  # stands in every invented name, so a question to DNS is recognised whoever asks it
ZONE = f"{MARK}.203-0-113-5.sslip.io"  # these names exist and lead to an address for documentation, where nobody lives
LOGIN, PASSWORD = "anna", "pass"

LEAKY = """(zone) => {
    const add = (tag, values) => document.body.append(Object.assign(document.createElement(tag), values));
    add('link', {rel: 'dns-prefetch', href: '//prefetch.' + zone});
    add('link', {rel: 'preconnect', href: 'https://preconnect.' + zone});
    add('img', {src: 'https://image.' + zone + '/a.png'});
    try { new WebSocket('wss://socket.' + zone + '/'); } catch (_) {}
    fetch('https://fetch.' + zone + '/').catch(() => 0);
}"""
WEBRTC = """async () => {
    const call = new RTCPeerConnection({iceServers: [{urls: ['stun:stun.l.google.com:19302', 'stun:stun.cloudflare.com:3478']}]});
    const told = [];
    call.createDataChannel('x');
    call.onicecandidate = event => { if (event.candidate) told.push(event.candidate.candidate); };
    await call.setLocalDescription(await call.createOffer());
    await new Promise(done => setTimeout(done, 6000));
    call.close();
    return told;
}"""


# ---- the proxy ----------------------------------------------------------------------------------------------------------

asked = collections.Counter()  # the sites that the browser wanted, as the proxy heard them
alive = True
connections = []


def page_for(connection, begin=b""):
    data = begin
    while b"\r\n\r\n" not in data:
        more = connection.recv(65536)
        if not more:
            return
        data += more
    body = b"<!doctype html><title>check</title><body>check"
    connection.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\nContent-Length: %d\r\n\r\n" % len(body) + body)


def pass_on(connection, host, port, hello):
    """An invented site is answered here, a real one is connected."""
    if MARK in host:
        connection.sendall(hello)
        if port == 80:
            page_for(connection)
        return
    with socket.create_connection((host, port), 15) as far:
        connection.sendall(hello)
        while alive:
            for ready in select.select([connection, far], [], [], 1)[0]:
                data = ready.recv(65536)
                if not data:
                    return
                (far if ready is connection else connection).sendall(data)


class HttpProxy(socketserver.BaseRequestHandler):
    def handle(self):
        connections.append(self.request)
        try:
            data = b""
            while b"\r\n\r\n" not in data:
                more = self.request.recv(65536)
                if not more or not alive:
                    return
                data += more
            if b"Basic " + base64.b64encode(f"{LOGIN}:{PASSWORD}".encode()) not in data:
                self.request.sendall(b'HTTP/1.1 407 Login\r\nProxy-Authenticate: Basic realm="x"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
                return
            method, target = data.split(b"\r\n")[0].decode().split()[:2]
            host, _, port = (target if method == "CONNECT" else target.split("/")[2]).partition(":")
            asked[host] += 1
            if method == "CONNECT":
                pass_on(self.request, host, int(port), b"HTTP/1.1 200 OK\r\n\r\n")
            elif MARK in host:
                page_for(self.request, data)
            else:
                self.request.sendall(b"HTTP/1.1 502 Only https for real sites\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        except OSError:
            pass


class SocksProxy(socketserver.BaseRequestHandler):
    def handle(self):
        connections.append(self.request)
        try:
            take = lambda count: self.request.recv(count, socket.MSG_WAITALL)
            take(take(2)[1])
            self.request.sendall(b"\5\2")
            take(1)
            user, word = take(take(1)[0]), take(take(1)[0])
            good = alive and (user, word) == (LOGIN.encode(), PASSWORD.encode())
            self.request.sendall(b"\1\0" if good else b"\1\1")
            if not good:
                return
            kind = take(4)[3]
            host = socket.inet_ntoa(take(4)) if kind == 1 else take(take(1)[0]).decode() if kind == 3 else socket.inet_ntop(socket.AF_INET6, take(16))
            port = struct.unpack(">H", take(2))[0]
            asked[host] += 1
            pass_on(self.request, host, port, b"\5\0\0\1" + b"\0" * 6)
        except (OSError, IndexError):
            pass


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


# ---- who sent what ------------------------------------------------------------------------------------------------------

network = ctypes.WinDLL("iphlpapi")
system = ctypes.WinDLL("kernel32")
system.OpenProcess.restype = wintypes.HANDLE
owners = {}   # (protocol, local port, address) -> [[process, first seen, last seen], ...]: Windows gives a port to one program after another
paths = {}    # process -> the file of its program
packets = []  # (time, protocol, local port, address, remote port, whether an invented name is inside)


def path_of(process):
    if process not in paths:
        handle = system.OpenProcess(0x1000, False, process)
        text, size = ctypes.create_unicode_buffer(1000), wintypes.DWORD(1000)
        known = handle and system.QueryFullProcessImageNameW(wintypes.HANDLE(handle), 0, text, ctypes.byref(size))
        paths[process] = text.value.lower() if known else ""
        if handle:
            system.CloseHandle(wintypes.HANDLE(handle))
    return paths[process]


def table(call, kind, layout):
    size = wintypes.DWORD(0)
    call(None, ctypes.byref(size), False, 2, kind, 0)
    size.value += 8192
    data = ctypes.create_string_buffer(size.value)
    if call(data, ctypes.byref(size), False, 2, kind, 0) == 0:
        for number in range(struct.unpack_from("<I", data.raw)[0]):
            yield struct.unpack_from(layout, data.raw, 4 + number * struct.calcsize(layout))


def seen(key, process, now):
    times = owners.setdefault(key, [])
    if times and (process == 0 or times[-1][0] == process):  # a closed TCP connection stays in the table for a while without its owner
        times[-1][2] = now
    elif process:
        times.append([process, now, now])
        path_of(process)


def senders(key, moment, slack=0.05):
    """Everybody who had this port at that moment. Two programs may fit; then Glint is not let off."""
    times = list(owners.get(key, ()))
    fits = {process for process, first, last in times if first - slack <= moment <= last + slack}
    if fits or key[0] == "UDP":
        return fits
    # The last packets of a TCP connection may leave after Windows has forgotten it; the same pair of ports is not given again so soon.
    return {process for process, first, last in times if 0 < moment - last <= 120}


def watch_connections():
    while True:
        now = time.monotonic()
        for _, _, port, address, _, process in table(network.GetExtendedTcpTable, 5, "<6I"):
            seen(("TCP", socket.ntohs(port & 0xFFFF), socket.inet_ntoa(struct.pack("<I", address))), process, now)
        for _, port, process in table(network.GetExtendedUdpTable, 1, "<3I"):
            seen(("UDP", socket.ntohs(port & 0xFFFF), ""), process, now)
        time.sleep(0.004)


def watch_packets():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("8.8.8.8", 53))  # sends nothing, only tells which address goes out
        own = probe.getsockname()[0]
    raw = socket.socket(socket.AF_INET, socket.SOCK_RAW, socket.IPPROTO_IP)
    raw.bind((own, 0))
    raw.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 1 << 24)
    raw.ioctl(socket.SIO_RCVALL, socket.RCVALL_ON)
    while True:
        data = raw.recv(65535)
        if data[12:16] == socket.inet_aton(own) and data[9] in (6, 17):
            start = (data[0] & 15) * 4
            here, there = struct.unpack(">HH", data[start:start + 4])
            packets.append((time.monotonic(), "UDP" if data[9] == 17 else "TCP", here, socket.inet_ntoa(data[16:20]), there, MARK.encode() in data.lower()))


# Addresses at which the machines of Microsoft's cloud, GitHub's among them, talk to the cloud itself all the time.
CLOUD = {"168.63.129.16", "169.254.169.254"}
unsure = []  # packets to other addresses whose sender is not known: they may be of any program, Glint included


# ---- the rounds ---------------------------------------------------------------------------------------------------------

async def leak_from(page):
    """Asks an open page for everything that usually leaks; returns what WebRTC told it, None if the page did not answer."""
    for _ in range(2):
        try:
            await page.evaluate(LEAKY, ZONE)
            return await page.evaluate(WEBRTC)
        except Exception as error:
            print(f"  a page did not answer: {str(error).splitlines()[0][:160]}", flush=True)
            await asyncio.sleep(2)
    return None


async def visit(profile, label, address=""):
    page = await profile.context.new_page()
    opened = False
    for _ in range(2 if alive else 1):  # one slow answer is no result; packets are counted all the same
        try:
            await page.goto(address or f"http://{label}.{ZONE}/", timeout=15000)
            opened = True
            break
        except Exception as error:
            if alive:
                print(f"  {label} did not open: {str(error).splitlines()[0][:160]}", flush=True)
    return page, opened


async def one_round(kind, handler, executable):
    global alive
    alive, server = True, None
    if handler:
        server = Server(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    packets.clear()  # owners stay: a connection of another program may end in this round
    asked.clear()
    profile = browser(f"check-{kind}", executable, f"{kind}://{LOGIN}:{PASSWORD}@127.0.0.1:{server.server_address[1]}" if server else "")
    await profile.start()
    # Without a proxy an invented site has no answer, so the control asks from a real page.
    stays, opened = await visit(profile, "first", "" if server else "https://example.com/")
    told, dead, dead_told = await leak_from(stays), None, []
    if server:
        until, number = time.monotonic() + MINUTES * 60, 0
        while time.monotonic() < until:
            number += 1
            page, good = await visit(profile, f"tab{number}")
            opened = opened and good
            await leak_from(page)
            await page.close()
        alive = False  # the proxy dies while the first page is still open
        server.shutdown()
        server.server_close()
        for connection in connections:
            try:
                connection.close()
            except OSError:
                pass
        dead_told = await leak_from(stays)
        dead = (await visit(profile, "dead"))[1]
    await profile.close(force=True)
    await asyncio.sleep(3)

    ours, unknown, cloud, names = collections.Counter(), collections.Counter(), collections.Counter(), 0
    for moment, protocol, here, address, there, named in list(packets):
        known = senders((protocol, here, address if protocol == "TCP" else ""), moment)
        names += named
        if not known:
            (cloud if address in CLOUD and not named else unknown)[f"{protocol} {address}:{there}"] += 1
        elif str(executable).lower() in map(path_of, known):
            ours[f"{protocol} {address}:{there}"] += 1
    print(f"\n{kind}: packets of Glint past the proxy: {sum(ours.values())} {dict(ours.most_common(6)) or ''}")
    print(f"  packets with an invented name, of any program, DNS included: {names}")
    print(f"  WebRTC told the page: {told or 'nothing'}" + (f"; after the proxy died: {dead_told or 'nothing'}" if server else ""))
    print(f"  packets whose sender Windows no longer knew: {sum(unknown.values())} {dict(unknown.most_common(6)) or ''}")
    if cloud:
        print(f"  not counted, the machine talking to its own cloud: {sum(cloud.values())} {dict(cloud.most_common(2))}")
    if not server:
        print("  this is the control, so packets are expected here", flush=True)
        missed = [what for what, seen in (("its packets", ours), ("the invented names", names), ("WebRTC reaching out", any("srflx" in line for line in told or []))) if not seen]
        if missed:
            print(f"  THE CONTROL DID NOT NOTICE {' and '.join(missed)}: this is about the check, not about Glint", flush=True)
        return not missed
    print(f"  the proxy was asked for {sum(asked.values())} addresses; pages opened: {opened}; opened after the proxy died: {dead}", flush=True)
    unsure.extend(f"packets to {where} have no known sender" for where in unknown)
    if not opened or not asked:
        unsure.append(f"not every page opened through {kind}")
    if told is None or dead_told is None:
        unsure.append(f"a page did not answer in the round of {kind}")
    return not ours and not names and not told and not dead_told and dead is False


async def main(executable):
    for work in (watch_connections, watch_packets):
        threading.Thread(target=work, daemon=True).start()
    await asyncio.sleep(1)
    # The control depends on servers of the internet that answer WebRTC, so it gets a second chance; the rounds with a proxy do not.
    control = await one_round("none", None, executable) or await one_round("none", None, executable)
    good = [await one_round(*each, executable) for each in (("http", HttpProxy), ("socks5", SocksProxy))]
    return control and all(good)


if not ctypes.windll.shell32.IsUserAnAdmin():
    print("Run it as administrator: without that Windows does not show the packets.")
    finish(False)
result = asyncio.run(main(glint()))
finish(result, f"No leak was seen, but the check is not complete: {'; '.join(sorted(set(unsure))[:6])}. Close other programs and repeat." if unsure else "")
