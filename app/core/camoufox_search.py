"""Search from the address bar and saved passwords in Camoufox.

Its authors removed all search engines: right for robots, but a person types words, presses Enter and nothing
happens. The list that belongs to this Firefox is inside Camoufox; three small files next to the program turn it
on. Pages see no difference. When Camoufox changes, the addition may stop working; the browser then starts as before.
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path

LOGGER = logging.getLogger(__name__)
START, END = "// ===== CamouFlow: search from the address bar, 3 =====", "// ===== CamouFlow: end ====="
_MARK = "// ===== CamouFlow: search"
_lock = threading.Lock()
# At every start uBlock downloaded its lists again, through the proxy of the profile and from a random mirror. One mirror
# has a list 15 times larger; a profile that got it froze all pages for 12 seconds at every start from then on.
UBLOCK = "uBlock0@raymondhill.net"
UBLOCK_RULE = {"userSettings": [["autoUpdate", "false"]]}
SCRIPT = r'''
// Offer to save passwords and fill them in, as Firefox does. Defaults only: a choice in the settings wins.
defaultPref("signon.rememberSignons", true);
defaultPref("signon.autofillForms", true);
defaultPref("signon.formlessCapture.enabled", true);
// Camoufox replaces the list of search engines by a stub that its own Firefox can no longer read, so the search
// service fails and words typed into the address bar go nowhere. The real list is a part of Camoufox; use it.
try {
  const readBundledEngines = () => {
    const uri = Services.io.newURI("resource://app/defaults/settings/main/search-config-v2.json");
    const channel = Services.io.newChannelFromURI(uri, null, Services.scriptSecurityManager.getSystemPrincipal(), null,
      Ci.nsILoadInfo.SEC_ALLOW_CROSS_ORIGIN_SEC_CONTEXT_IS_NULL, Ci.nsIContentPolicy.TYPE_OTHER);
    const input = Cc["@mozilla.org/intl/converter-input-stream;1"].createInstance(Ci.nsIConverterInputStream);
    input.init(channel.open(), "UTF-8", 0, 0);
    let text = "";
    const part = {};
    while (input.readString(65536, part)) text += part.value;
    input.close();
    return JSON.parse(text).data;
  };
  const useThem = () => {
    try {
      const { SearchEngineSelector } = ChromeUtils.importESModule(
        "moz-src:///toolkit/components/uniffi-bindgen-gecko-js/components/generated/RustSearch.sys.mjs");
      const original = SearchEngineSelector.prototype.setSearchConfig;
      SearchEngineSelector.prototype.setSearchConfig = function (text) {
        if (!text.includes('"recordType"')) {
          try {
            text = JSON.stringify({ data: readBundledEngines() });
          } catch (error) {
            dump("CamouFlow search: " + error + "\n");
          }
        }
        return original.call(this, text);
      };
      dump("CamouFlow search: ready\n");
    } catch (error) {
      dump("CamouFlow search: " + error + "\n");
    }
  };
  Services.obs.addObserver(useThem, "final-ui-startup");
} catch (error) {
  dump("CamouFlow search: " + error + "\n");
}
'''
PREFS = '// CamouFlow: lets camoufox.cfg reach the search service.\npref("general.config.sandbox_enabled", false);\n'


def _write(path: Path, data: bytes) -> None:
    """Another profile may be starting right now: the file is replaced at once, never half-written."""
    if path.exists() and path.read_bytes() == data:
        return
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temporary.write_bytes(data)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def enable(folder: Path) -> bool:
    """Prepare an installed Camoufox. Returns whether search is on; never raises."""
    settings, policies, prefs = folder / "camoufox.cfg", folder / "distribution" / "policies.json", folder / "defaults" / "pref"
    try:
        with _lock:
            if not settings.is_file() or not policies.is_file() or not prefs.is_dir():
                return False
            rules = json.loads(policies.read_text(encoding="utf-8-sig"))
            before = json.dumps(rules)
            engines = rules.get("policies", {}).get("SearchEngines")
            if engines is not None and engines.get("Default") == "None":  # the stub of Camoufox, not a choice of the person
                del rules["policies"]["SearchEngines"]
            for name in ("PasswordManagerEnabled", "OfferToSaveLogins"):  # forbidden by the authors of Camoufox for robots
                if rules.get("policies", {}).get(name) is False:
                    del rules["policies"][name]
            add_ons = rules.setdefault("policies", {}).setdefault("3rdparty", {}).setdefault("Extensions", {})
            add_ons.setdefault(UBLOCK, UBLOCK_RULE)
            if json.dumps(rules) != before:
                original = policies.with_name("policies.before-camouflow.json")
                if not original.exists():
                    _write(original, policies.read_bytes())
                _write(policies, json.dumps(rules, indent=2, ensure_ascii=False).encode("utf-8"))
            text = settings.read_bytes().decode("utf-8")
            if START not in text:
                if _MARK in text:  # an older version of this addition
                    text = text[:text.index(_MARK)].rstrip() + "\n"
                _write(settings, f"{text.rstrip()}\n\n{START}\n{SCRIPT.strip()}\n{END}\n".encode("utf-8"))
            _write(prefs / "camouflow.js", PREFS.encode("ascii"))
        return True
    except (OSError, ValueError, AttributeError):
        LOGGER.warning("Search from the address bar was not turned on in Camoufox", exc_info=True)
        return False


def enable_installed() -> bool:
    try:
        from camoufox.pkgman import launch_path

        return enable(Path(launch_path()).parent)
    except Exception:
        LOGGER.warning("The folder of Camoufox was not found", exc_info=True)
        return False
