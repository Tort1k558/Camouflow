"""Pages must not meet the names of the automation driver.

A page can read them: an error thrown inside a call of the driver lists "UtilityScript" in its stack, and every page is
asked for "__pwClock". The driver runs in Node, and Node loads a small file before it. The file gives those names other
letters in memory, new ones at every start; the files of the driver stay as they were published.

A page can also measure the driver. Once it listens, Chromium writes down up to 200 frames for every error. In a deep
call 40 errors took 2700 microseconds instead of 70, and deviceandbrowserinfo.com calls that a bot. The driver needs
only the words of an error, so no frames are asked for, and errors cost the same as without it.
"""

from __future__ import annotations

import logging
from pathlib import Path

from app.storage.db import DATA_ROOT

LOGGER = logging.getLogger(__name__)
SCRIPT = r"""// Written by CamouFlow, loaded only into the automation driver. See app/core/driver_names.py
'use strict';
try {
  const {prototype} = require('module');
  const letters = 'abcdefghijklmnopqrstuvwxyz';
  const word = () => Array.from({length: 7 + Math.floor(Math.random() * 4)}, () => letters[Math.floor(Math.random() * 26)]).join('');
  const names = {UtilityScript: word(), InjectedScript: word(), __pwClock: '_' + word()};
  const depth = '"Runtime.setMaxCallStackSizeToCapture", { size: 0 }';
  const listening = [
    ['this._client.send("Runtime.enable", {})', `this._client.send("Runtime.enable", {}), this._client._sendMayFail(${depth})`],
    ['session2._sendMayFail("Runtime.enable")', `session2._sendMayFail("Runtime.enable"), session2._sendMayFail(${depth})`],
    ['session2.send("Runtime.enable", {})', `(session2._sendMayFail("Runtime.enable"), session2._sendMayFail(${depth}))`],
  ];
  const compile = prototype._compile;
  prototype._compile = function (content, filename, ...rest) {
    if (filename.endsWith('coreBundle.js')) {
      prototype._compile = compile;
      for (const [name, other] of Object.entries(names)) content = content.replaceAll(name, other);
      for (const [asked, more] of listening) content = content.replaceAll(asked, more);
    }
    return compile.call(this, content, filename, ...rest);
  };
} catch (_) {}
"""


def _place() -> Path:
    path = Path(DATA_ROOT) / "engines" / "driver-names.js"
    if not path.is_file() or path.read_text(encoding="utf-8") != SCRIPT:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(SCRIPT, encoding="utf-8", newline="\n")
    return path


def with_other_names(environment: dict) -> dict:
    """The environment of the driver only: other programs of the person that run in Node are not touched."""
    try:
        path = _place().as_posix().replace('"', '\\"')
    except OSError:
        LOGGER.warning("The names of the driver stay as they are", exc_info=True)
        return environment
    given = environment.get("NODE_OPTIONS", "")
    return {**environment, "NODE_OPTIONS": f'{given} --require "{path}"'.strip()}


def hide_names() -> None:
    from playwright._impl import _transport

    given = _transport.get_driver_env
    if not getattr(given, "other_names", False):
        def environment() -> dict:
            return with_other_names(given())

        environment.other_names = True
        _transport.get_driver_env = environment
