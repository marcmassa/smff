// The page of the panel in the Chrome of this machine, without a window, with a folder of its own and no way out to the network. It is
// pressed as a hand presses it, by the protocol of its own tools: nothing is installed.
import { existsSync, mkdtempSync, readFileSync, realpathSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { until } from './rs-panel.js'

export const chrome = [process.env.CHROME, '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ...['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser'].map((name) => Bun.which(name))]
  .find((path) => path && existsSync(path))
if (!chrome) console.warn('SKIPPED: there is no Chrome on this machine (CHROME=<its program>), and nothing here looks at the page')

let browser, place, socket, front, call
const heard = new Map()

/** One connection per suite. After Bun ends a test it can also kill its Chrome. */
export function devtools(wire, timeout = 30_000) {
  const waiting = new Map()
  let last = 0, closed
  const stop = (why) => {
    closed ??= why
    for (const finish of waiting.values()) finish(closed)
    waiting.clear()
  }
  wire.onclose = () => stop('connection closed')
  wire.onerror = () => stop('connection failed')
  wire.onmessage = ({ data }) => {
    const { id, result, error, method, params, sessionId } = JSON.parse(data)
    if (!id) return heard.get(sessionId)?.(method, params)
    waiting.get(id)?.(error?.message, result)
  }
  return (method, params = {}, sessionId) => new Promise((done, failed) => {
    if (closed || wire.readyState !== 1) return failed(new Error(`Chrome ${method}: ${closed || 'not connected'}`))
    const id = ++last
    const timer = setTimeout(() => stop(`${method} timed out after ${timeout} ms`), timeout)
    waiting.set(id, (why, result) => {
      clearTimeout(timer)
      waiting.delete(id)
      if (why) failed(new Error(`Chrome ${method}: ${why}`))
      else done(result)
    })
    try { wire.send(JSON.stringify({ id, method, params, sessionId })) } catch (error) { stop(error.message) }
  })
}

export async function begin() {
  place = realpathSync(mkdtempSync(join(tmpdir(), 'page-')))
  browser = Bun.spawn([chrome, '--headless=new', '--remote-debugging-port=0', `--user-data-dir=${place}`, '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
    '--disable-component-update', '--disable-sync', '--disable-extensions', '--disable-component-extensions-with-background-pages', '--disable-gpu', '--renderer-process-limit=1', '--no-startup-window', '--use-mock-keychain', '--password-store=basic', '--lang=en', '--accept-lang=en', '--window-size=1280,900', '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding',
    '--blink-settings=primaryHoverType=2,availableHoverTypes=2,primaryPointerType=4,availablePointerTypes=4', // a mouse, also where the machine has none
    '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'], { env: process.env, stdout: 'ignore', stderr: 'ignore' })
  const port = join(place, 'DevToolsActivePort')
  const [number, path] = await until(() => { const said = existsSync(port) ? readFileSync(port, 'utf8').trim().split('\n') : []; return said.length === 2 && said }, 30)
  socket = new WebSocket(`ws://127.0.0.1:${number}${path}`)
  await new Promise((done, failed) => { socket.onopen = done; socket.onerror = failed })
  call = devtools(socket)
  front = null
  heard.clear()
}

export async function end() {
  if (!browser) return
  if (socket?.readyState === 1) call('Browser.close').catch(() => {})
  await Promise.race([browser.exited, Bun.sleep(3000)])
  browser.kill('SIGKILL')
  await browser.exited
  rmSync(place, { recursive: true, force: true, maxRetries: 5 })
}

/** A page of a person: `asked`, every address that it asked for; `posts`, what it sent; `faults`, what broke or was not let run. */
export async function visit(address) {
  if (front) await call('Target.disposeBrowserContext', { browserContextId: front }) // one behind another is hidden, and a hidden page waits
  const { browserContextId } = await call('Target.createBrowserContext')
  const { targetId } = await call('Target.createTarget', { url: 'about:blank', browserContextId })
  front = browserContextId
  const { sessionId } = await call('Target.attachToTarget', { targetId, flatten: true })
  const ask = (method, params) => call(method, params, sessionId)
  const [asked, posts, faults] = [[], [], []]
  heard.set(sessionId, (method, said) => {
    if (method === 'Network.requestWillBeSent') {
      asked.push(said.request.url)
      if (said.request.method === 'POST') posts.push(JSON.parse(said.request.postData))
    } else if (method === 'Runtime.exceptionThrown') faults.push(said.exceptionDetails.exception?.description ?? said.exceptionDetails.text)
    else if (method === 'Log.entryAdded' && said.entry.level === 'error' && said.entry.source !== 'network') faults.push(said.entry.text)
    else if (method === 'Page.javascriptDialogOpening') faults.push(`a dialog: ${said.message}`)
  })
  for (const one of ['Page', 'Network', 'Runtime', 'Log']) await ask(`${one}.enable`)
  await ask('Emulation.setFocusEmulationEnabled', { enabled: true })
  await ask('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }] }) // the Macs of GitHub ask for less
  await ask('Page.navigate', { url: address })
  /** What some code gives in the page. */
  const see = async (code) => {
    const { result, exceptionDetails } = await ask('Runtime.evaluate', { expression: code, returnByValue: true, awaitPromise: true })
    if (exceptionDetails) throw new Error(`${code}: ${exceptionDetails.exception?.description}`)
    return result.value
  }
  const text = (where = 'body') => see(`document.querySelector(${JSON.stringify(where)})?.innerText ?? null`)
  const shows = async (said, where) => {
    try { return await until(async () => (await text(where))?.includes(said)) } catch { throw new Error(`the page does not show «${said}» but «${await text(where)}»`) }
  }
  /** Presses where the element is once it is still, `times` in a row: what is over it would get the press. */
  const press = async (where, times = 1) => {
    const find = `document.querySelector(${JSON.stringify(where)})`
    await until(() => see(`Boolean(${find}?.checkVisibility())`))
    const place = () => see(`(() => { const one = ${find}; one.scrollIntoView({ block: 'center', behavior: 'instant' }); const { x, y, width, height } = one.getBoundingClientRect(); return [x + width / 2, y + height / 2] })()`)
    let [x, y] = await place(), still = 0
    // The page can go down by itself to what arrives: it is pressed once it has been still for a while, and is what is there.
    await until(async () => { const was = [x, y]; await Bun.sleep(50); [x, y] = await place(); still = was[0] === x && was[1] === y ? still + 1 : 0; return still > 2 && see(`(() => { const one = ${find}, on = document.elementFromPoint(${x}, ${y}); return Boolean(on && (one.contains(on) || on.contains(one))) })()`) })
    for (let count = 1; count <= times; count++) {
      for (const type of ['mousePressed', 'mouseReleased']) await ask('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: count })
    }
  }
  const write = async (where, said) => {
    await see(`document.querySelector(${JSON.stringify(where)}).focus()`)
    await ask('Input.insertText', { text: said })
  }
  /** Closes the sheet that is on top, and waits until the page knows it. */
  const escape = async () => {
    const top = await see('document.querySelector("#act[open]") ? "#act" : "#tray"')
    for (const type of ['keyDown', 'keyUp']) await ask('Input.dispatchKeyEvent', { type, key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 })
    await until(() => see(`!document.querySelector("${top}").open && !document.querySelector("${top}").firstChild`))
  }
  /** The yes of a confirmation, once a press on it counts. */
  const yes = async (times) => { await until(() => see('Boolean(document.querySelector("#act [data-do=act-send]:not([aria-disabled])"))')); await press('#act [data-do=act-send]', times) }
  const sent = () => posts.filter((one) => one.codes)
  return { ask, asked, posts, faults, see, text, shows, press, write, escape, yes, sent }
}

/** The texts with less contrast than 4.5 with what is behind them. */
export const faint = (page) => page.see(`(() => {
  const numbers = (said) => said.match(/[\\d.]+/g).map(Number)
  const light = (said) => { const [r, g, b] = numbers(said).map((one) => (one /= 255) <= 0.04045 ? one / 12.92 : ((one + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b }
  const behind = (one) => { for (let up = one; up; up = up.parentElement) { const said = getComputedStyle(up).backgroundColor; if ((numbers(said)[3] ?? 1) === 1) return said } return 'rgb(255, 255, 255)' }
  const texts = [...document.querySelectorAll('#view *')].filter((one) => one.checkVisibility() && [...one.childNodes].some((each) => each.nodeType === 3 && each.data.trim()) && !one.closest('svg, :disabled'))
  return texts.map((one) => { const [a, b] = [light(getComputedStyle(one).color), light(behind(one))]; return [one.innerText, (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)] }).filter(([, ratio]) => ratio < 4.5)
})()`)
