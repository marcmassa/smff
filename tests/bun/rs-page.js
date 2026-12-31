// The page of the panel in the Chrome of this machine, without a window, with a folder of its own and no way out to the network. It is
// pressed as a hand presses it, by the protocol of its own tools: nothing is installed.
import { existsSync, mkdtempSync, readFileSync, realpathSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { until } from './rs-panel.js'

export const chrome = [process.env.CHROME, '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', ...['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser'].map((name) => Bun.which(name))]
  .find((path) => path && existsSync(path))
if (!chrome) console.warn('SKIPPED: there is no Chrome on this machine (CHROME=<its program>), and nothing here looks at the page')

let browser, place, socket, front, last = 0
const waiting = new Map(), heard = new Map()
const call = (method, params = {}, sessionId) => new Promise((done, failed) => {
  waiting.set(++last, [done, failed])
  socket.send(JSON.stringify({ id: last, method, params, sessionId }))
})

export async function begin() {
  place = realpathSync(mkdtempSync(join(tmpdir(), 'page-')))
  browser = Bun.spawn([chrome, '--headless=new', '--remote-debugging-port=0', `--user-data-dir=${place}`, '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
    '--disable-component-update', '--disable-sync', '--disable-extensions', '--disable-gpu', '--renderer-process-limit=1', '--no-startup-window', '--use-mock-keychain', '--password-store=basic', '--lang=en', '--accept-lang=en', '--window-size=1280,900', '--disable-backgrounding-occluded-windows', '--disable-renderer-backgrounding',
    '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'], { env: process.env, stdout: 'ignore', stderr: 'ignore' })
  const port = join(place, 'DevToolsActivePort')
  const [number, path] = await until(() => { const said = existsSync(port) ? readFileSync(port, 'utf8').trim().split('\n') : []; return said.length === 2 && said }, 30)
  socket = new WebSocket(`ws://127.0.0.1:${number}${path}`)
  await new Promise((done, failed) => { socket.onopen = done; socket.onerror = failed })
  socket.onmessage = ({ data }) => {
    const { id, result, error, method, params, sessionId } = JSON.parse(data)
    if (!id) return heard.get(sessionId)?.(method, params)
    const [done, failed] = waiting.get(id)
    waiting.delete(id)
    return error ? failed(new Error(error.message)) : done(result)
  }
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
    let [x, y] = await place()
    await until(async () => { const was = [x, y]; await Bun.sleep(50); [x, y] = await place(); return was[0] === x && was[1] === y })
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
