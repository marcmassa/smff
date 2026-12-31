import { expect } from 'bun:test'
import { existsSync, mkdirSync, readFileSync, readdirSync, utimesSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { visit } from './rs-page.js'
import { git, open, person, until } from './rs-panel.js'

export const focused = (page, selector) => page.see(`document.querySelector(${JSON.stringify(selector)}).focus()`)
export const key = async (page, key = 'Enter') => {
  for (const type of ['keyDown', 'keyUp']) await page.ask('Input.dispatchKeyEvent', { type, key, code: key, windowsVirtualKeyCode: key === 'Tab' ? 9 : 13, ...(type === 'keyDown' && key === 'Enter' && { text: '\r' }) })
}

const copy = (path, more) => ({ path, branch: 'feat/jobs', size: 157286400, builds: 125829120, joined: true, changes: [], ignored: [], more: false,
  stays: null, keeps: null, only: [], sessions: [], selected: true, digest: 'c'.repeat(64), ...more })

export async function liveResources({ who, page }) {
  const folder = '/projects/shop', active = copy(folder, { branch: 'main', changes: [' M src/index.js'], stays: 'main', keeps: 'session', selected: false, sessions: ['claude-code/s'] })
  const other = copy('/projects/jobs', { digest: 'd'.repeat(64), ignored: ['local.env'], joined: false, selected: false })
  const answer = { copies: [active], sessions: [{ cli: 'claude-code', session: 's', cpu: 14.5, memory: 41943040, processes: 3, shared: true }], age: 400, done: false, total: active.size, error: null }
  await page.see(`window.samples = []; window.report = ${JSON.stringify(answer)}; window.server = window.fetch; window.received = [];
    const card = { project: ${JSON.stringify(who.shop)}, id: 'one', action: 'order', state: 'pass' }
    window.fetch = async (path, options) => {
      if (path === '/data') {
        const data = await (await server(path, options)).json()
        return Response.json({ ...data, actions: [card] })
      }
      if (path.startsWith('/room?')) {
        samples.push([path, options.headers['X-Panel-Secret'] === history.state.key])
        if (samples.length === 1) return Response.json({ copies: [], sessions: [], age: null, total: 0, waiting: true, done: false })
        if (!report) return new Promise(() => {})
        const reply = structuredClone(report)
        if (path.includes('since=known') && reply.version === 'known') delete reply.copies
        await new Promise(resolve => setTimeout(resolve, 300))
        return Response.json(reply)
      }
      if (path === '/action?id=one') return Response.json({ ...card, result: { id: 'o-1' } })
      if (path === '/act') {
        const request = JSON.parse(options.body); received.push(request)
        return Response.json(request.codes ? {} : { ...request, code: 'stop', command: 'order --stop=o-1', minutes: 1 })
      }
      if (path === '/action?id=stop') return Response.json({ id: 'stop', action: 'order-stop', project: card.project, state: 'pass' })
      return server(path, options)
    }
    document.dispatchEvent(new Event('visibilitychange'))`)
  expect(await page.see('samples.length')).toBe(0)
  await focused(page, '[data-do=room-open]')
  await key(page)
  await page.shows('Waiting for another scan', '.room')
  await page.shows('Not measured yet', '.room .use')
  await page.shows('Measuring working copies', '.room')
  await page.shows('CPU 14.5% · 40 MiB memory', '.room .use')
  expect(await page.text('.room .use')).toContain('Session with you')
  expect(await page.text('.room')).toContain('On Linux, CPU usage is the average since each process started.')
  expect(await page.text('.room .use')).toContain('process shared across sessions')
  const large = copy('/projects/large', { digest: 'e'.repeat(64), size: 314572800, builds: 1048576, selected: false })
  const recent = copy('/projects/recent', { digest: 'f'.repeat(64), builds: 83886080, stays: 'recent', selected: false })
  const kept = '.room details[data-key=room-kept]'
  const visible = () => page.see(`[...document.querySelectorAll('.room .copy')].filter(el => el.checkVisibility()).map(el => el.dataset.key)`)
  expect(await visible()).toEqual([])
  expect(await page.text(kept + ' > summary')).toContain('1')
  await focused(page, kept + ' > summary')
  await key(page)
  expect(await visible()).toEqual([folder])
  expect(await page.text('.room .use')).toContain(folder)
  for (const word of ['main folder', 'session has no recorded end', 'Sessions claude-code/s', '150 MiB', '120 MiB']) expect(await page.text('.room .copy')).toContain(word)
  await page.press('.room .copy summary')
  await page.shows('src/index.js', '.room .copy')
  await page.see(`window.gaps = []; const row = document.querySelector('.use[data-key="claude-code/s"]')
    window.observer = new MutationObserver(() => { if (!row.innerText.includes('CPU')) gaps.push(row.innerText) })
    observer.observe(row, { subtree: true, characterData: true, childList: true })
    report.copies.push(...${JSON.stringify([other, large, recent])}); report.done = true; report.version = 'known'; report.total *= 5; report.sessions[0].cpu = 5.2`)
  await page.shows('CPU 5.2%', '.room .use')
  await page.shows('outside the main line', '.room')
  await page.shows('Stop', '.use[data-key="claude-code/o-1"]')
  expect(await page.text('.use[data-key="claude-code/o-2"]')).toContain('Unknown process')
  expect(await page.see(`[...document.querySelectorAll('.room [data-do=room-stop]')].map(button => button.closest('li').dataset.key)`)).toEqual(['claude-code/o-1'])
  expect(await page.see('samples.every(([path, secret]) => secret && new URL(path, location).searchParams.get("project") === ' + JSON.stringify(who.shop) + ')')).toBe(true)
  await page.see('report.sessions[0].cpu = 7')
  await page.shows('CPU 7%', '.room .use')
  expect(await page.see('observer.disconnect(); [gaps, samples.at(-1)[0].includes("since=known"), document.querySelectorAll(".copy").length]')).toEqual([[], true, 4])
  expect(await visible()).toEqual([large.path, other.path, folder, recent.path])
  expect(await page.text(kept + ' > summary')).toContain('2')
  await page.press(kept + ' > summary')
  expect(await visible()).toEqual([large.path, other.path])
  await page.press('[data-mode=builds]')
  expect(await visible()).toEqual([other.path, recent.path, large.path])
  expect(await page.text(kept + ' > summary')).toContain('1')
  await page.press(kept + ' > summary')
  await page.press('[data-do=room-pick]')
  const hide = (hidden) => page.see(`Object.defineProperty(document, 'hidden', { value: ${hidden}, configurable: true }); document.dispatchEvent(new Event('visibilitychange')); samples.length`)
  const paused = await hide(true)
  await Bun.sleep(2200)
  expect(await page.see('samples.length')).toBe(paused)
  await page.see("report.sessions[0].cpu = 8; report.version = 'new'")
  await hide(false)
  await page.shows('CPU 8%', '.room .use')
  expect(await page.see(`[...document.querySelectorAll('.room [aria-pressed=true]')].map(one => one.dataset.do)`)).toEqual(['room-mode', 'room-pick'])
  expect(await page.see(`document.querySelector('[data-mode=builds]').getAttribute('aria-pressed')`)).toBe('true')
  await page.shows('src/index.js', kept + ' .copy')
  await page.ask('Emulation.setDeviceMetricsOverride', { width: 360, height: 800, deviceScaleFactor: 1, mobile: false })
  for (const theme of ['light', 'dark']) {
    await page.ask('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: theme }] })
    await until(() => page.see(`getComputedStyle(document.documentElement).colorScheme === '${theme}' || matchMedia('(prefers-color-scheme: ${theme})').matches`))
    expect(await page.see(`[document.documentElement.scrollWidth - document.documentElement.clientWidth, ...[...document.querySelectorAll('.room, .room .copy, .room .use')].filter(el => el.scrollWidth > el.clientWidth + 1).map(el => el.className)]`)).toEqual([0])
  }
  await focused(page, '[data-do=room-stop]')
  await key(page)
  await page.shows('order --stop=o-1', '#act')
  expect(await page.see('received')).toEqual([{ action: 'order-stop', project: who.shop, order: 'o-1' }])
  await page.yes()
  await until(() => page.see('received.some(request => request.codes?.[0] === "stop") && !document.getElementById("act").open'))
  await page.press('[data-do=room-open]')
  const asked = await page.see('samples.length')
  await Bun.sleep(2200)
  expect(await page.see('samples.length')).toBe(asked)
  await page.see('report.age = 7500')
  await page.press('[data-do=room-open]')
  await page.shows('CPU 8%', '.room .use')
  await page.see('window.report = null')
  await page.shows('No recent reading', '.use[data-key="claude-code/s"]')
  expect(page.faults).toEqual([])
}

function workingCopies() {
  const who = person('working-copies'), { home, shop, env } = who, tools = join(home, 'bin')
  mkdirSync(tools)
  writeFileSync(join(tools, 'lsof'), '#!/bin/sh\nprintf "p1\\0n/\\0"\n', { mode: 0o755 })
  // The first removal fails after freeing its build. The queue must continue to the next copy.
  writeFileSync(join(tools, 'git'), `#!/bin/sh
case "$*" in *"worktree remove -- $HOME/broken") exit 1 ;; esac
exec "$REAL_GIT" "$@"
`, { mode: 0o755 })
  env.REAL_GIT = Bun.which('git')
  env.PATH = `${tools}:${env.PATH}`
  writeFileSync(join(shop, '.gitignore'), 'target/\nlocal*\n')
  git(who, shop, 'symbolic-ref', 'HEAD', 'refs/heads/main')
  git(who, shop, 'add', '-A')
  git(who, shop, 'commit', '-qm', 'one')
  const add = (branch, files) => {
    const dir = join(home, branch)
    git(who, shop, 'worktree', 'add', '-b', branch, dir)
    mkdirSync(join(dir, 'target'))
    writeFileSync(join(dir, 'target/CACHEDIR.TAG'), branch === 'broken' ? 'x'.repeat(1024) : 'cache')
    for (let i = 1; i <= files; i++) writeFileSync(join(dir, 'local' + String(i).padStart(3, '0')), 'mine')
    const old = new Date(Date.now() - 7200_000)
    for (const root of [dir, git(who, dir, 'rev-parse', '--absolute-git-dir')]) {
      for (const item of ['', ...readdirSync(root, { recursive: true })]) utimesSync(join(root, item), old, old)
    }
    return dir
  }
  return { who, broken: add('broken', 0), gone: add('gone', 103), keep: add('keep', 1) }
}

export async function reviewCopies() {
  const { who, broken, gone, keep } = workingCopies(), panel = await open(who)
  const page = await visit(`${panel.address}/#${panel.key}/agents`)
  await page.shows('Resources', '.room')
  expect(page.asked.some(path => path.includes('/room?'))).toBe(false)
  const row = dir => `.copy[data-key=${JSON.stringify(dir)}]`, pick = dir => `${row(dir)} [data-do=room-pick]`
  await page.press('[data-do=room-open]')
  await page.shows('Other files ignored by Git (103)', row(gone))
  expect(await page.see('document.querySelectorAll("[data-do=room-pick][aria-pressed=true]").length')).toBe(0)
  expect(await page.see(`Boolean(document.querySelector(${JSON.stringify(pick(who.shop))}))`)).toBe(false)
  for (const dir of [broken, gone]) await page.press(pick(dir))
  await page.press('[data-do=room-review]')
  await page.shows('1–50 of 103', '#act')
  expect(await page.see('document.querySelectorAll("#act .part").length')).toBe(2)
  expect(await page.see('document.querySelectorAll("#act .room-files li").length')).toBe(50)
  expect(await page.text('#act')).not.toContain('local051')
  expect(await page.see('document.querySelector("#act [data-do=act-send]").disabled')).toBe(true)
  await page.shows('First accept the ignored files of 1 copy', '#act footer')
  await page.shows('Files created during removal may be lost', '#act')
  await page.shows('2 copies of shop', '#act h2')
  for (const dir of [broken, gone]) await page.shows(dir, `#act .part[data-key=${JSON.stringify(dir)}] h3`)
  expect(page.posts.map(({ action, copy, ignored }) => [action, copy, ignored])).toEqual([['room-free', broken, 'no'], ['room-free', gone, 'yes']])
  await page.ask('Emulation.setDeviceMetricsOverride', { width: 360, height: 800, deviceScaleFactor: 1, mobile: false })
  await page.see(`window.real = window.fetch
    window.fetch = (path, options) => {
      if (!path.includes('from=50')) return real(path, options)
      window.fetch = real
      return Promise.resolve(new Response('', {status: 404}))
    }`)
  const next = '#act [data-do=room-page][data-to="50"]'
  await page.press(next)
  await page.shows('Could not load the page', '#act')
  expect(await page.see('document.querySelector("#act [data-do=room-agree]").disabled')).toBe(true)
  await page.press(next)
  await page.shows('local100', '#act')
  expect(page.asked.some(path => path.includes('digest=') && path.includes('from=50'))).toBe(true)
  await page.see('document.querySelector("#act input").select()')
  await page.write('#act input', '3')
  await key(page)
  await page.shows('101–103 of 103', '#act')
  await page.shows('local103', '#act')
  expect(await page.see('document.querySelectorAll("#act .room-files li").length')).toBe(3)
  expect(await page.see('document.querySelector("#act .act").scrollWidth <= document.querySelector("#act .act").clientWidth')).toBe(true)
  expect([page.sent(), existsSync(gone)]).toEqual([[], true])
  await focused(page, '#act [data-do=room-agree]')
  await key(page)
  await key(page, 'Tab')
  await page.shows('Remove working copy (2)', '#act footer')
  await page.yes()
  await until(() => page.see(`[...document.querySelectorAll('#act .part')].filter(el => el.innerText.includes('Freed')).length === 2`))
  await page.shows('Freed 1 KiB', '#act')
  await page.shows('The copy stays because', '#act')
  expect([page.sent()[0].codes.length, existsSync(broken), existsSync(join(broken, 'target')), existsSync(gone)]).toEqual([2, true, false, false])
  expect(git(who, who.shop, 'branch', '--list', 'gone')).toBe('gone')
  await page.escape()
  await until(() => page.see(`!document.querySelector(${JSON.stringify(row(gone))}) && Boolean(document.querySelector(${JSON.stringify(row(keep))}))`))
  await page.press('[data-mode=builds]')
  await page.press(pick(keep))
  await page.press('[data-do=room-review]')
  await page.shows('The working copy stays', '#act')
  await page.shows('target · 5 B', '#act .room-files')
  expect(page.posts.at(-1)).toMatchObject({ action: 'room-builds', copy: keep, ignored: 'no' })
  await page.yes()
  await page.shows('Freed 5 B', '#act')
  expect([existsSync(join(keep, 'target')), readFileSync(join(keep, 'local001'), 'utf8')]).toEqual([false, 'mine'])
  await page.ask('Page.addScriptToEvaluateOnNewDocument', { source: "Object.defineProperty(navigator, 'languages', { value: ['es'] })" })
  await page.ask('Page.reload')
  await page.shows('Subagentes por estado', '#view')
  await page.press('[data-do=room-open]')
  await page.press('.room [data-key=room-kept] > summary')
  await page.shows('Otros archivos que Git ignora (1)', row(keep))
  expect(await page.see('document.documentElement.scrollWidth - document.documentElement.clientWidth')).toBe(0)
  const examples = ['not listed', 'an order already runs in folder', 'confirm ignored files with --with-ignored', 'Permission denied (os error 13)']
  await page.see(`window.real = window.fetch; window.fetch = (path, options) => path.startsWith('/room?') ? Promise.resolve(Response.json({
    error: 'measurement interrupted', done: true, total: 0, sessions: [], age: null,
    copies: ${JSON.stringify(examples.map((stays, i) => copy('/test/' + i, { stays })))}
  })) : real(path, options)`)
  await page.shows('Se interrumpió la medición.', '.room')
  await page.shows('Se conservan (4)', '.room [data-key=room-kept] > summary')
  const words = await page.text('.room')
  for (const reason of ['Git ya no la incluye', 'hay una orden en curso', 'falta confirmar los archivos ignorados', 'faltan permisos']) expect(words).toContain(reason)
  expect(page.faults).toEqual([])
}

export async function reviewQueue({ page, who }) {
  const copies = [copy('/one', { branch: null, ignored: ['ignore.one'] }), copy('/two', { branch: 'feat/two', digest: 'd'.repeat(64), ignored: ['ignore.two'] })]
  await page.see(`window.api = window.fetch; window.finish = false
    window.fetch = async (path, options) => {
      if (path.startsWith('/room?')) return Response.json({ copies: ${JSON.stringify(copies)}, sessions: [], age: 0, done: true, total: 0 })
      if (path === '/act') {
        const request = JSON.parse(options.body)
        return Response.json(request.codes ? {} : { ...request, code: request.copy.slice(1), command: 'room --free ' + request.copy, minutes: 15 })
      }
      if (path.startsWith('/action?')) {
        const id = new URL(path, location).searchParams.get('id')
        return Response.json({ id, project: ${JSON.stringify(who.shop)}, action: 'room-free', state: id === 'one' ? (finish ? 'refused' : 'running') : (finish ? 'lost' : 'waiting') })
      }
      return api(path, options)
    }`)
  await page.press('[data-do=room-open]')
  for (const { digest } of copies) await page.press(`[data-do=room-pick][data-id="${digest}"]`)
  await page.press('[data-do=room-review]')
  await page.shows('First accept the ignored files of 2 copies', '#act footer')
  const first = '#act .part[data-key="/one"]'
  await page.shows('Another branch or tag holds the commit', first)
  expect(await page.text(first)).not.toContain('The branch stays')
  const headings = () => page.see(`[...document.querySelectorAll('#act .part h3')].map(one => one.innerText)`)
  const expected = ['Detached HEAD /one', 'feat/two /two']
  expect(await headings()).toEqual(expected)
  await page.press(`${first} [data-do=room-agree]`)
  await page.shows('First accept the ignored files of 1 copy', '#act footer')
  await page.press('#act .part[data-key="/two"] [data-do=room-agree]')
  await page.yes()
  await until(() => page.see('Boolean(document.querySelector(\'#act .part[data-key=one]\'))'))
  expect(await headings()).toEqual(expected)
  await page.see('window.finish = true')
  await page.shows('The command did not run', '#act .part[data-key=one]')
  await page.shows('No result was reported', '#act .part[data-key=two]')
  expect(await headings()).toEqual(expected)
  expect(page.faults).toEqual([])
}
