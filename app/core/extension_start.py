"""The lines put before the worker of an extension. In a Python file, because the package takes no loose scripts along."""

SCRIPT = """/* Added by CamouFlow. Chromium takes an extension that a program loads for a newly installed one at every start,
   and it opens its welcome page again. The event itself stays, extensions build their menus in it; only pages opened
   on their own right after it are left out, when this profile has seen them once. What a person presses is not touched. */
(() => {
  const api = globalThis.chrome
  if (!api?.runtime?.onInstalled) return
  let until = 0, seen = Promise.resolve(false)
  const before = () => new Promise(done => {
    const open = indexedDB.open("camouflow-start", 1)
    open.onupgradeneeded = () => open.result.createObjectStore("start")
    open.onerror = () => done(false)
    open.onsuccess = () => {
      const store = open.result.transaction("start", "readwrite").objectStore("start"), got = store.get("greeted")
      got.onsuccess = () => { store.put(true, "greeted"); done(got.result === true) }
      got.onerror = () => done(false)
    }
  })
  api.runtime.onInstalled.addListener(event => { if (event.reason === "install") { until = Date.now() + 10000; seen = before() } })
  const person = () => { until = 0 }
  for (const event of [api.action?.onClicked, api.commands?.onCommand, api.contextMenus?.onClicked, api.notifications?.onClicked]) try { event?.addListener(person) } catch {}
  const hold = (owner, name, nothing) => {
    const real = owner?.[name]
    if (typeof real !== "function") return
    try {
      owner[name] = function (...given) {
        if (Date.now() > until) return real.apply(owner, given)
        const back = typeof given.at(-1) === "function" ? given.pop() : null
        const result = seen.then(known => known && Date.now() <= until ? nothing : real.apply(owner, given))
        if (!back) return result
        result.then(back, () => back())
      }
    } catch {}
  }
  hold(api.tabs, "create", {id: -1, index: -1, windowId: -1, active: false, highlighted: false, pinned: false, incognito: false})
  hold(api.windows, "create", {id: -1, focused: false, alwaysOnTop: false, incognito: false, tabs: []})
  hold(api.runtime, "openOptionsPage", undefined)
})()
"""
