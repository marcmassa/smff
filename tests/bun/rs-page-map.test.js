// FEAT-027, R1 to R8: Architecture, the small maps and Agents, in a real browser and with what a real panel answers of a small project that is
// made here: it has SMFF, a page, a server, a library and a store, and two sub-agents that a log and its branch tell of.
import { afterAll, beforeAll, expect, test as always } from 'bun:test'
import { cpSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { begin as launch, chrome, end as leave, visit } from './rs-page.js'
import { SMFF, begin, end, git, open, person, until } from './rs-panel.js'

const test = always.skipIf(!chrome)
let who, panel // nothing here changes that project, so each case is another visit to it
beforeAll(async () => { if (chrome) { begin(); await launch(); who = peopled('map'); panel = await open({ ...who, shop: who.checkout }, 1) } }, 280_000)
afterAll(async () => { await leave(); end() })

const EVIL = '<img src=x onerror=alert(1)>', SESSION = 'a'.repeat(12)
const put = (file, text) => { mkdirSync(dirname(file), { recursive: true }); writeFileSync(file, typeof text === 'string' ? text : JSON.stringify(text)) }
const TASKS = (mark) => `# Tasks\n\n## Phase 1 — The library\n\n- [${mark}] **T1** — Reads the \`list\` _(R1)_\n- [ ] **T2** — Writes it\n\n## Phase 2 — The page\n\n*Owns:* \`web/\`\n\n- [ ] **T3** — Draws the list\n\n## Closure\n\n- [ ] **T4** — Ends\n`

/** A person with that project, `made`, and with `api`, which declares nothing. */
function peopled(name) {
  const who = person(name), made = join(who.home, 'code/made'), tree = join(realpathSync(who.home), 'code/work')
  const checkout = join(who.home, 'checkout'), run = (...words) => { const ran = Bun.spawnSync(words, { env: who.env, cwd: who.home }); if (ran.exitCode) throw new Error(`${ran.stdout}${ran.stderr}`) }
  run('git', 'clone', '-q', '--no-hardlinks', SMFF, checkout) // with a main line: without it no module can be changed
  cpSync(join(SMFF, '.agents/program/source'), join(checkout, '.agents/program/source'))
  git(who, checkout, 'checkout', '-qB', 'main')
  run('bash', join(checkout, '.agents/bootstrap.sh'), 'export', made, '--modules', 'factory,insight,panel,measures')
  put(join(made, 'package.json'), { name: 'made', private: true, workspaces: ['web', 'api', 'core'] })
  put(join(made, 'web/package.json'), { name: 'web', dependencies: { react: '1', api: 'workspace:*', core: 'workspace:*' } })
  put(join(made, 'api/package.json'), { name: 'api', dependencies: { express: '1', pg: '1', core: 'workspace:*' } })
  put(join(made, 'core/package.json'), { name: 'core' })
  put(join(made, 'core/src/list.js'), '')
  put(join(made, 'old/package.json'), '{')
  put(join(made, 'compose.yml'), 'services:\n  db:\n    image: postgres:17\n')
  const manifest = join(made, '.agents/agentic.json')
  put(manifest, { ...JSON.parse(readFileSync(manifest, 'utf8')), map: { names: { api: EVIL } } })
  put(join(made, 'feature_list.json'), { features: [{ id: 'F-1', name: 'sample', title: 'The list', status: 'in_progress', sdd: true }] })
  put(join(made, 'specs/F-1-sample/tasks.md'), TASKS(' '))
  git(who, made, 'init', '-qb', 'main')
  git(who, made, 'add', '-A')
  git(who, made, 'commit', '-qm', 'the start')
  git(who, made, 'worktree', 'add', '-q', '-b', 'feat/F-1-sample', tree)
  put(join(tree, 'specs/F-1-sample/tasks.md'), TASKS('x'))
  put(join(tree, 'core/src/list.js'), 'export {}\n')
  const line = (ago, event, more) => `${JSON.stringify({ v: 1, at: new Date(Date.now() - ago * 1000).toISOString().replace(/\.\d+Z/, 'Z'), event, agent: 'claude-code', ...more })}\n`
  const agent = (ago, one) => line(ago, 'agent started', { session: SESSION, id: one.repeat(12), type: 'implementer', feature: 'F-1' })
  put(join(made, '.git/smff/activity.jsonl'), [line(400, 'session started', { session: SESSION }), line(390, 'turn started', { session: SESSION }), ...[...'defghi'].map((one, index) => agent(380 - index, one)), ...[...'defghi'].map((one, index) => line(350 - index, 'agent finished', { session: SESSION, id: one.repeat(12) })),
    line(300, 'phase checked', { feature: 'F-1', phase: 1, phases: 2, result: 'build' }), agent(290, 'b'), agent(280, 'c')].join(''))
  // Both had the phase that was handed out last, until the title of one said another.
  put(join(made, '.git/smff/titles.jsonl'), line(370, '', { session: SESSION, id: 'i'.repeat(12), title: 'Look in every file of the project for what nobody uses any more, and say it' }) + line(280, '', { session: SESSION, id: 'c'.repeat(12), title: 'Phase 2 of F-1' }))
  put(who.kept, { version: 1, projects: [checkout, made, who.api] })
  return { ...who, made, checkout }
}

const Q = JSON.stringify, small = (root) => `.small-map[data-root=${Q(root)}]`, block = (id) => `.map [data-id="map:${id}"]`, card = (one) => `.duty[data-key*="\\a ${one.repeat(12)}\\a "]`
async function begun() {
  const page = await visit(`${panel.address}/#${panel.key}`)
  await until(() => page.see(`document.querySelectorAll(${Q(`${small(who.made)} rect`)}).length === 4`), 90)
  return page
}
const at = (page, view) => until(() => page.see(`location.hash.endsWith('/${view}') && !document.documentElement.dataset.moves && Boolean(document.querySelector('#view :is(.map, .cell)'))`))
const go = async (page, root) => { await page.press(small(root)); await at(page, 'modules') }
const wide = (page, width) => page.ask('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false })
async function key(page, name, modifiers = 0) {
  const [code, text] = { Tab: [9], Enter: [13, '\r'], Escape: [27] }[name]
  for (const type of ['keyDown', 'keyUp']) await page.ask('Input.dispatchKeyEvent', { type, key: name, code: name, windowsVirtualKeyCode: code, modifiers, ...(type === 'keyDown' && text && { text }) })
}
/** Goes with Tab until the focus is there, and it is seen where it is. */
async function reach(page, where) {
  const on = () => page.see(`Boolean(document.activeElement?.matches(${Q(where)}))`)
  for (let left = 90; left && !(await on()); left--) await key(page, 'Tab')
  expect([where, await on()]).toEqual([where, true])
  expect(await page.see('document.activeElement.matches(":focus-visible")')).toBe(true)
}
/** In this window: what is wider than the page, and what leaves its card, its circle or its map. */
const amiss = (page) => page.see(`(() => {
  const box = (one) => one.getBoundingClientRect(), all = (what) => [...document.querySelectorAll('#view ' + what)].filter((one) => one.checkVisibility())
  const out = (one, of) => { const [a, b] = [box(one), box(of)]; return a.left < b.left - 1 || a.right > b.right + 1 || a.top < b.top - 1 || a.bottom > b.bottom + 1 }
  return [document.documentElement.scrollWidth > innerWidth && 'the page', ...all(':is(.disc, .sign, .bead, .here-now)').filter((one) => one.querySelector(':scope > .icon') && out(one.querySelector(':scope > .icon'), one)).map((one) => 'an icon of ' + one.className),
    ...all('.map .block').filter((one) => out(one, one.closest('.map'))).map((one) => one.title), ...all('.host, .duty').filter((one) => out(one, one.closest('.cell'))).map((one) => one.className),
    ...all('.duty .what > *, .duty .tasks > *, .past > *, .goal > *').filter((one) => out(one, one.closest('.duty, .cell'))).map((one) => one.innerText),
    ...all('.goal, .host').filter((one, index, both) => index && both[index - 1].matches('.goal') && box(one).top < box(both[index - 1]).bottom).map(() => 'the bar over the session'),
    ...all('.tasks li > *').filter((one) => out(one, one.parentNode) || one.matches('span:not(.heard)') && one.offsetWidth < 60).map((one) => one.innerText || one.className)].filter(Boolean)
})()`)
/** The texts with less contrast than 4.5 with what is behind them. */
const faint = (page) => page.see(`(() => {
  const numbers = (said) => said.match(/[\\d.]+/g).map(Number)
  const light = (said) => { const [r, g, b] = numbers(said).map((one) => (one /= 255) <= 0.04045 ? one / 12.92 : ((one + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b }
  const behind = (one) => { for (let up = one; up; up = up.parentElement) { const said = getComputedStyle(up).backgroundColor; if ((numbers(said)[3] ?? 1) === 1) return said } return 'rgb(255, 255, 255)' }
  const texts = [...document.querySelectorAll('#view *')].filter((one) => one.checkVisibility() && [...one.childNodes].some((each) => each.nodeType === 3 && each.data.trim()) && !one.closest('svg, :disabled'))
  return texts.map((one) => { const [a, b] = [light(getComputedStyle(one).color), light(behind(one))]; return [one.innerText, (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)] }).filter(([, ratio]) => ratio < 4.5)
})()`)

test('the small map of a project grows into the large one, which is there from the first moment', async () => {
  const page = await begun()
  const said = await page.see(`(async () => {
    document.querySelector(${Q(small(who.made))}).click()
    while (!document.getAnimations().some((one) => one.effect.pseudoElement === '::view-transition-group(map)')) await new Promise((done) => setTimeout(done, 5))
    document.getAnimations().forEach((one) => one.pause())
    const large = document.querySelector('#view .map')
    return [large.style.viewTransitionName, large.querySelectorAll('.block').length, large.querySelectorAll('.wires path').length]
  })()`)
  expect(said).toEqual(['map', 4, 3])
  expect(page.faults).toEqual([])
}, 120_000)

test('by keyboard: the small map opens, a piece lights what it uses and says it beside, and Escape leaves it; a name is only text', async () => {
  const page = await begun()
  await reach(page, small(who.made))
  await key(page, 'Enter')
  await at(page, 'modules')
  expect(await page.see('[...document.querySelectorAll(".map .column")].map((one) => one.textContent)')).toEqual(['Interface', 'Applications', 'Modules', 'Data'])
  expect(await page.see('[document.querySelectorAll("#view img").length, document.querySelectorAll(".map .bead").length, document.querySelectorAll(".wires .deduced").length]')).toEqual([0, 0, 1])
  expect(await page.see('[".deduced", ".declared"].map((one) => getComputedStyle(document.querySelector(".wires " + one)).strokeDasharray)')).toEqual(['4px, 5px', '1px, 1px']) // a line of 1 in all is whole
  expect(await page.text('.troubles')).toContain('old/package.json')
  await reach(page, block('core'))
  await key(page, 'Enter')
  await page.shows('If you change it, it affects', '.aside')
  await page.shows('Working here now', '.aside') // who works comes with the next look
  const beside = await page.text('.aside')
  for (const words of ['It needs', EVIL, 'web', 'not drawn', 'src', 'the start', 'Working here now', 'Phase 1 — The library', 'implementer']) expect(beside).toContain(words)
  expect(await page.see('[document.querySelectorAll(".wires .on").length, document.querySelectorAll(".map .bead").length, document.querySelectorAll(".block.near").length]')).toEqual([1, 1, 2])
  await key(page, 'Escape')
  expect(await page.see(`[document.querySelectorAll(".map .bead").length, document.activeElement.matches(${Q(block('core'))})]`)).toEqual([0, true])
  await page.see('{ const asks = matchMedia; window.matchMedia = (said) => said.includes("reduced-motion") ? { matches: true } : asks.call(window, said) }')
  await key(page, 'Enter')
  expect(await page.see('[document.querySelectorAll(".wires .on").length, document.querySelectorAll(".map .bead").length]')).toEqual([1, 0])
  expect([page.posts, page.faults]).toEqual([[], []])
}, 120_000)

test('the project that is shown stays, its map has those who work in it and moves only for them, and the focus stays beside it', async () => {
  const page = await begun()
  await page.see(`window.told = []; window.last = ${Q(who.made)}; window.real = window.fetch; window.fetch = async (address, more) => {
    if (String(address).startsWith('/agents')) return Response.json({ projects: told })
    const answer = await real(address, more)
    if (address !== '/data') return answer
    const said = await answer.json(), made = said.projects.find((one) => one.root === ${Q(who.made)})
    for (const { root, overview } of said.projects) overview.commit = { ...overview.commit, at: root === last ? 2e9 : 1e9 }
    Object.assign(made.overview.stages, { building: 0, unknown: 1 })
    made.features[0].status = 'odd'
    made.moments = {}
    return Response.json(said)
  }`)
  const kick = async (code) => {
    const asked = () => page.asked.filter((one) => one.endsWith('/data')).length, before = asked()
    await page.see(`${code}; document.dispatchEvent(new Event('visibilitychange'))`)
    await until(() => asked() > before)
    await Bun.sleep(700)
  }
  const works = (log, home) => `told = ${Q([{ root: log, days: [], agents: [{ kind: 'agent', session: 's', id: 'x', type: 'implementer', from: 1, to: null, working: true, home, pieces: [{ id: 'core', name: 'core' }] }] }])}`
  const here = () => page.see('document.querySelectorAll(".map .here-now").length')
  await kick('last')
  await page.press('#bar nav a[href$="/modules"]')
  await at(page, 'modules')
  await page.shows('made', 'h1.say')
  await page.shows('The stage of 1 feature is not known: its list says "odd".', '.flow')
  await kick(`last = ${Q(who.api)}`)
  await page.shows('made', 'h1.say')
  await kick(works(who.made, who.api))
  expect(await here()).toBe(0)
  await page.press(block('core'))
  await until(async () => await page.see('document.getAnimations().filter((one) => one.playState === "running").length') === 0)
  expect(await page.see('document.querySelectorAll(".wires .on").length')).toBe(1)
  await page.see('document.querySelector(".aside .links [data-id]").focus()')
  const on = () => page.see('[document.activeElement.dataset.id ?? document.activeElement.innerText, Boolean(document.activeElement.closest(".aside"))]')
  const [linked] = await on()
  await kick(works(who.api, who.made))
  await page.shows('Working here now', '.aside')
  expect([await here(), await page.see('document.querySelectorAll(".map .bead").length'), await on()]).toEqual([1, 1, [linked, true]])
  const name = await page.see('document.activeElement.firstChild.data')
  await key(page, 'Enter')
  await page.shows(name, '.aside h2')
  expect(await on()).toEqual([name, true])
  expect(page.faults).toEqual([])
}, 120_000)

test('a project that declares nothing says so and gives the setting to copy', async () => {
  const page = await begun()
  await go(page, who.api)
  await page.shows('No file of this project declares its pieces.', '.map')
  expect(await page.see('document.querySelector(".map [data-do=add-copy]").dataset.text')).toContain('"map": {')
  expect(page.faults).toEqual([])
}, 120_000)

test('each agent has its own phase, by its title, and by keyboard its card opens, and its piece in the map', async () => {
  const page = await begun()
  await reach(page, '#bar nav a[href$="/agents"]')
  await key(page, 'Enter')
  await at(page, 'agents')
  await page.shows('Phase 2 of F-1', card('c'))
  const [first, second] = [await page.text(card('b')), await page.text(card('c'))]
  for (const one of ['The library', 'phase 1 of 2', 'deduced', '1 of 2 done', 'core']) expect(first).toContain(one)
  for (const one of ['phase 2 of 2 · The page', '0 of 1 done', 'Draws the list', 'web']) expect(second).toContain(one)
  expect(await page.text(`${card('b')} .spot`)).toMatch(/core.* · deduced$/)
  await reach(page, `${card('c')} .aim`)
  await key(page, 'Enter')
  await page.shows('Phase 2 of F-1', '.aside h2')
  await page.shows('Draws the list', '.aside .tasks')
  await key(page, 'Escape')
  await until(() => page.see('!document.querySelector(".aside .back")'))
  await reach(page, `${card('c')} [data-do=map-open]`)
  await key(page, 'Enter')
  await at(page, 'modules')
  await page.shows('Phase 2 of F-1', '.aside')
  expect(await page.see('document.querySelectorAll(".map .here-now").length')).toBe(2)
  expect([page.posts, page.faults]).toEqual([[], []])
}, 120_000)

test('both views fit in a window of 360 and of 1920, in light and in dark: nothing is cut, no text is faint, no icon leaves its circle', async () => {
  const page = await begun()
  const looks = async (view) => {
    for (const width of [360, 1920]) {
      await wide(page, width)
      for (const theme of ['light', 'dark']) {
        if (await page.see('getComputedStyle(document.documentElement).backgroundColor') !== { light: 'rgb(245, 245, 247)', dark: 'rgb(15, 15, 17)' }[theme]) await page.press('[data-do=theme]')
        let [bad, pale] = []
        await until(async () => { [bad, pale] = [await amiss(page), await faint(page)]; return !bad.length && !pale.length }, 4).catch(() => {}) // once its movement ends
        expect([view, width, theme, bad, pale]).toEqual([view, width, theme, [], []])
      }
      const mark = await page.see(`['.here', '[aria-current]'].map((one) => { const { x, width } = document.querySelector('#bar nav ' + one).getBoundingClientRect(); return [x, width] })`)
      for (const side of [0, 1]) expect(Math.abs(mark[0][side] - mark[1][side])).toBeLessThan(1.5) // each one is rounded apart
    }
  }
  await go(page, who.made)
  await page.press('.moments summary')
  await looks('modules')
  await page.press('#bar nav a[href$="/agents"]')
  await at(page, 'agents')
  await page.press('[data-do=agents-rest]')
  await looks('agents')
  expect(page.faults).toEqual([])
}, 120_000)

test('a module is put or taken with its button or a drag, up to the confirmation and nothing before the yes; the moments are folded', async () => {
  const page = await begun()
  await go(page, who.made)
  await until(() => page.see('document.querySelectorAll("[data-carry]").length > 3'), 60) // once its files are compared with those of SMFF
  const lists = await page.see(`['put', 'take'].map((zone) => [...document.querySelectorAll('[data-drop=' + zone + '] [data-carry]')].map((one) => one.dataset.carry))`)
  expect(lists).toEqual([expect.arrayContaining(['factory', 'measures']), expect.arrayContaining(['pace', 'fleet'])])
  expect(await page.see('document.querySelector(".moments details").open')).toBe(false)
  /** The sheet of a change, whole, with its yes. */
  const confirmed = async (asks, name) => {
    await until(() => page.asked.some((one) => one.includes('/plan') && one.endsWith(asks)))
    await page.press('#act [data-do=act-update]')
    await until(() => page.see('Boolean(document.querySelector("#act [data-do=act-send]"))'))
    expect(await page.text('#act .typed')).toContain(`update-apply ${who.made} --release=`)
    expect(await page.text('#act')).toContain(name)
    await page.escape()
  }
  await page.press('[data-do=modules-change][data-id=measures]')
  await confirmed('put=&take=measures', 'measures')
  const place = (where) => page.see(`(() => { const { x, y, width, height } = document.querySelector(${Q(where)}).getBoundingClientRect(); return [x + width / 2, y + height / 2] })()`)
  await page.see('document.querySelector(".lists").scrollIntoView({ block: "start" })')
  await page.see('scrollBy(0, -80)')
  const [from, to] = [await place('[data-carry=fleet] b'), await place('[data-drop=put] h3')]
  const mouse = (type, [x, y], buttons) => page.ask('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons, clickCount: 1 })
  await mouse('mousePressed', from, 1)
  await mouse('mouseMoved', [from[0] - 40, from[1]], 1)
  await mouse('mouseMoved', to, 1)
  await until(() => page.see('Boolean(document.querySelector(".units.over") && document.querySelector(".ghost"))'))
  await mouse('mouseReleased', to, 0)
  await confirmed('put=fleet&take=', 'fleet')
  expect([page.sent(), page.faults]).toEqual([[], []])
}, 120_000)
