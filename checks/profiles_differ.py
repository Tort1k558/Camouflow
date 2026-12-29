"""Do Glint profiles on one computer look different, and does each stay the same?

Every profile is opened twice. An ordinary page reads what fingerprinting scripts read. Wanted: no two profiles are the
same as a whole, and nothing changes in a profile between its two openings.

    python checks/profiles_differ.py [number of profiles]

Limits: the choice of graphics cards depends on yours; a server without one draws with the processor, and the variety is
smaller there. Values that are the same in all profiles are printed, too: a site can use them to group profiles.
"""
import asyncio
import collections
import json
import sys

from common import browser, finish, glint, serve

COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 12

READ = """async () => {
    const digest = async data => [...new Uint8Array(await crypto.subtle.digest('SHA-256', data))].slice(0, 6).map(x => x.toString(16).padStart(2, '0')).join('');
    const found = {};
    const flat = Object.assign(document.createElement('canvas'), {width: 300, height: 80}), pen = flat.getContext('2d');
    pen.font = '18px Arial'; pen.fillStyle = '#069'; pen.fillText('Fingerprint, 123 \\u00e9', 4, 30); pen.arc(220, 40, 25, 0, 7); pen.fill();
    found['canvas picture'] = await digest(pen.getImageData(0, 0, 300, 80).data);
    pen.font = '72px Georgia';
    found['width of text'] = String(pen.measureText('mmmmmmmmmmlli').width);
    const gl = document.createElement('canvas').getContext('webgl'), names = gl && gl.getExtension('WEBGL_debug_renderer_info');
    found['graphics card'] = names ? gl.getParameter(names.UNMASKED_RENDERER_WEBGL) : 'none';
    const sound = new OfflineAudioContext(1, 5000, 44100), tone = sound.createOscillator(), press = sound.createDynamicsCompressor();
    tone.type = 'triangle'; tone.frequency.value = 10000; tone.connect(press); press.connect(sound.destination); tone.start();
    found['sound'] = await digest((await sound.startRendering()).getChannelData(0));
    found['processor and memory'] = navigator.hardwareConcurrency + ' threads, ' + navigator.deviceMemory + ' GB';
    found['screen'] = [screen.width, screen.height, devicePixelRatio].join(' x ');
    found['language and time zone'] = navigator.languages.join() + ' ' + Intl.DateTimeFormat().resolvedOptions().timeZone;
    found['browser'] = navigator.userAgent;
    return found;
}"""


async def look(name, executable, address):
    profile = browser(name, executable)
    await profile.start()
    try:
        await profile.page.goto(address)
        return await profile.page.evaluate(READ)
    finally:
        await profile.close(force=True)


async def main(executable):
    address = serve(b"<!doctype html><title>check</title><body>check")
    names = [f"check-{number}" for number in range(1, COUNT + 1)]
    first = {name: await look(name, executable, address) for name in names}
    again = {name: await look(name, executable, address) for name in names}

    print(f"\n{COUNT} profiles, each opened twice")
    for what in first[names[0]]:
        values = collections.Counter(first[name][what] for name in names)
        example = "" if len(values) > 1 else f"   the same in all: {next(iter(values))}"
        print(f"  {what:24} {len(values):3} different{example}")
    whole = collections.defaultdict(list)
    for name in names:
        whole[json.dumps(first[name], sort_keys=True)].append(name)
    twins = [same for same in whole.values() if len(same) > 1]
    changed = {name: [what for what in first[name] if first[name][what] != again[name][what]] for name in names}
    changed = {name: what for name, what in changed.items() if what}
    print(f"  different as a whole: {len(whole)} of {COUNT} {twins or ''}")
    print(f"  changed at the second opening: {changed or 'nothing'}", flush=True)
    return not twins and not changed


finish(asyncio.run(main(glint())))
