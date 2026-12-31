// FEAT-028, phase 4: the chain of a feature in the view Line, in a real browser and with what a real panel answers of a small project.
import { afterAll, beforeAll, expect, test as always } from 'bun:test'
import { mkdirSync, realpathSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { begin as launch, chrome, end as leave, visit } from './rs-page.js'
import { begin, end, git, open, person, until } from './rs-panel.js'

const test = always.skipIf(!chrome)
let who, panel // no case changes the project
beforeAll(async () => { if (chrome) { begin(); await launch(); who = made('chain'); panel = await open(who) } }, 280_000)
afterAll(async () => { await leave(); end() })

const EVIL = 'The web <img src=x onerror=alert(1)>', SESSION = 'a'.repeat(12), START = Math.floor(Date.now() / 1000) - 200 * 60, Q = JSON.stringify
const put = (file, text) => { mkdirSync(join(file, '..'), { recursive: true }); writeFileSync(file, typeof text === 'string' ? text : Q(text)) }
const iso = (minute) => new Date((START + minute * 60) * 1000).toISOString().replace(/\.\d+Z/, 'Z')
const line = (minute, event, more) => `${Q({ v: 1, at: iso(minute), event, agent: 'claude-code', feature: 'F-1', ...more })}\n`

/** A project with a feature in its worktree: one phase done and two at the same time, by a log that says no feature of its agents. */
function made(name) {
  const who = person(name), { home, shop } = who, tree = join(realpathSync(home), 'code/work'), tasks = 'specs/F-1-sample/tasks.md'
  const list = (mark) => `# Tasks\n\n${[['The core', 'core'], [EVIL, 'web'], ['The server', 'api']].map(([title, piece], index) => `## Phase ${index + 1} — ${title}\n\n*Owns:* \`${piece}/\`\n\n- [${index ? ' ' : mark}] **T${index + 1}** — Does it\n\n`).join('')}## Closure\n\n- [ ] **T4** — Reviewed\n`
  put(join(shop, '.agents/schemas/modules.json'), { format_version: 1, gates: 1, modules: { insight: { purpose: 'x', paths: ['docs/told.md'], settings: [], commands: [] } } })
  put(join(shop, 'docs/told.md'), 'x')
  put(join(shop, '.agents/agentic.json'), { version: 1 })
  put(join(shop, 'package.json'), { name: 'shop', private: true, workspaces: ['web', 'core', 'api'] })
  for (const piece of ['web', 'core', 'api']) put(join(shop, piece, 'package.json'), { name: piece, dependencies: piece === 'web' ? { react: '1', core: 'workspace:*' } : {} })
  put(join(shop, 'feature_list.json'), { features: [{ id: 'F-1', name: 'sample', title: 'The basket', status: 'in_progress', sdd: true }, { id: 'F-2', name: 'later', title: 'The one that waits', status: 'spec_ready', sdd: true }] })
  put(join(shop, tasks), list(' '))
  put(join(shop, 'specs/F-2-later/tasks.md'), list(' '))
  git(who, shop, 'checkout', '-qB', 'main')
  git(who, shop, 'add', '.')
  git(who, shop, 'commit', '-qm', 'the start')
  git(who, shop, 'worktree', 'add', '-q', '-b', 'feat/sample', tree)
  put(join(tree, tasks), list('x'))
  git({ env: { ...who.env, GIT_COMMITTER_DATE: `${START + 100 * 60} +0000` } }, tree, 'commit', '-qam', 'T1')
  const agent = (minute, one) => line(minute, 'agent started', { feature: null, session: SESSION, id: one.repeat(12), type: 'implementer' })
  put(join(shop, '.git/smff/activity.jsonl'), [line(1, 'session started', { feature: null, session: SESSION }), line(5, 'spec started'), line(10, 'feature transitioned', { from: 'pending', to: 'spec_ready' }),
    line(70, 'approval recorded'), line(70, 'feature transitioned', { from: 'spec_ready', to: 'in_progress' }),
    line(75, 'phase checked', { phase: 1, phases: 3, result: 'build' }),
    line(110, 'phase checked', { phase: 2, phases: 3, result: 'build' }), agent(111, 'b'), line(112, 'phase checked', { phase: 3, phases: 3, result: 'build' }), agent(113, 'c')].join(''))
  put(join(shop, '.git/smff/titles.jsonl'), [['b', 'F-1 phase 2: the web'], ['c', 'F-1 phase 3: the server']].map(([one, title]) => `${Q({ at: iso(1), session: SESSION, id: one.repeat(12), title })}\n`).join(''))
  return who
}

const FEATURE = '.stations [data-do="line-pick"][data-id$="F-1"]', step = (id) => `.chain [data-id="${id}"]`
const there = (page, where) => until(() => page.see(`!document.documentElement?.dataset.moves && Boolean(document.querySelector(${Q(where)})?.checkVisibility())`))
const text = (page, where) => page.see(`document.querySelector(${Q(where)})?.innerText ?? null`)
async function begun() {
  const page = await visit(`${panel.address}/#${panel.key}/line`)
  await there(page, FEATURE)
  return page
}
async function key(page, name) {
  const [code, text] = { Tab: [9], Enter: [13, '\r'], Escape: [27], Home: [36] }[name]
  for (const type of ['keyDown', 'keyUp']) await page.ask('Input.dispatchKeyEvent', { type, key: name, code: name, windowsVirtualKeyCode: code, ...(type === 'keyDown' && text && { text }) })
}
async function reach(page, where) {
  const on = () => page.see(`Boolean(document.activeElement?.matches(${Q(where)}))`)
  for (let left = 60; left && !(await on()); left--) await key(page, 'Tab')
  expect([where, await on()]).toEqual([where, true])
}

test('r1 r2 r3 r6 r7 by keyboard: a chain opens, says its steps, its waits and what comes next, and Escape leaves each thing; before, it was as it was', async () => {
  const page = await begun()
  await reach(page, FEATURE)
  await key(page, 'Enter')
  await there(page, step('phase-2'))
  expect(await page.see(`[...document.querySelectorAll('.chain .leg:not(.wait)')].map((one) => [...one.querySelectorAll('[data-id]')].map((each) => each.dataset.id))`)).toEqual([['spec'], ['approval'], ['phase-1'], ['phase-2', 'phase-3'], ['review-1'], ['main']])
  expect(await text(page, '.chain .wait')).toContain('for a person')
  expect(await text(page, '.sum')).toMatch(/of work · .* of waiting/)
  expect(await text(page, '.onward')).toMatch(/Build phases 2, 3[^]*\/implement F-1/)
  expect(await text(page, '.chain')).toContain(EVIL)
  await reach(page, step('phase-1'))
  await key(page, 'Enter')
  await there(page, '.aside .facts')
  expect(await text(page, '.aside')).toMatch(/Phase 1 · The core[^]*the project declares none[^]*core/)
  await key(page, 'Escape')
  await until(() => page.see(`!document.querySelector('.aside .facts') && document.activeElement.matches(${Q(step('phase-1'))})`))
  await page.see('document.querySelector(".strip input").focus()')
  await key(page, 'Home')
  await until(() => page.see(`document.querySelectorAll('.chain .is-done').length === 0`))
  expect(await page.see('Boolean(document.querySelector(".onward"))')).toBe(false)
  await key(page, 'Escape')
  await there(page, '.stations')
  expect(page.faults).toEqual([])
}, 120_000)

test('r4 r5 from a phase to its pieces and to its agents, from a piece to the chain, and back', async () => {
  const page = await begun()
  await page.press('#bar nav a[href$="/agents"]')
  await page.press('[data-state=finished]')
  await there(page, '[data-state=finished][aria-pressed=true]')
  await page.press('#bar nav a[href$="/line"]')
  await there(page, '.stations')
  expect(await text(page, '.stations')).not.toContain('feat/sample')
  await page.press(FEATURE)
  await page.press(step('phase-2'))
  await page.press('[data-do="map-light"]')
  await there(page, '.map.lit')
  expect(await page.see('[...document.querySelectorAll(".map .near")].map((one) => one.dataset.id)')).toEqual(['map:web'])
  await page.press('.map [data-id="map:web"]')
  expect(await text(page, '.aside .feed')).toMatch(/^The basket\n.*\(in progress\)$/) // and not F-2, which nobody has begun
  await page.press('.aside [data-do="line-open"][data-step="phase-2"]')
  await there(page, `${step('phase-2')}[aria-pressed="true"]`)
  await page.press('[data-do="agents-of"]')
  await there(page, '.only')
  await there(page, '[data-state=""][aria-pressed=true]')
  expect(await text(page, '.cells')).toContain('F-1 phase 2: the web')
  expect(await text(page, '.cells')).not.toContain('phase 3')
  await page.press('.only [data-do="line-open"]')
  await there(page, `${step('phase-2')}[aria-pressed="true"]`)
  await page.press('#bar nav a[href$="/agents"]') // by the bar, all of them
  await there(page, '.cells')
  expect([await page.see('Boolean(document.querySelector(".only"))'), await text(page, 'h1')]).toEqual([false, expect.stringContaining('2 agents work')])
  expect(page.faults).toEqual([])
}, 120_000)

test('r3 r7 work, waits and what is not recorded are all of the time, and work never goes down; what is folded has its own past', async () => {
  const page = await begun()
  const said = await page.see(`import('/chain.js').then(({ sums, stepsAt }) => {
    const one = (id, kind, column, from, to, state = 'done') => ({ id, kind, column, from, to, state, source: 'log' })
    const chain = { steps: [one('spec', 'spec', 0, 0, 100), one('approval', 'approval', 1, 100, 200), one('phase-1', 'phase', 2, 250, 300), one('phase-2', 'phase', 3, 400, null, 'now')], waits: [{ after: 'approval', seconds: 50, for: null }] }
    const group = { ...one('phases', 'phase', 0, 0, 100), inside: [one('phase-1', 'phase', 0, 0, 40), one('phase-2', 'phase', 0, 60, 100)] }
    const states = (at) => stepsAt([group], at).flatMap(({ state, inside }) => [state, ...inside.map((each) => each.state)])
    return { now: sums(chain, null, 1000), before: sums(chain, 900, 1000), early: sums(chain, 260, 1000), whole: states(null), half: states(70),
      first: sums(chain, -1, 1000), none: sums({ steps: [one('main', 'main', 0, null, null)], waits: [] }, null, 1000) }
  })`)
  expect(said).toEqual({ now: [750, 150, 100], before: [650, 150, 100], early: [110, 150, 0], whole: ['done', 'done', 'done'], half: ['now', 'done', 'now'], first: [0, 0, 0], none: [0, 0, 0] })
}, 120_000)

test('r7 a chain fits from 360 px to a wide window, and all of it is read in both themes', async () => {
  const page = await begun()
  await page.press(FEATURE)
  await page.press(step('phase-2'))
  await there(page, '.aside .facts')
  for (const theme of ['light', 'dark']) {
    await page.see(`document.documentElement.dataset.theme = '${theme}'`)
    for (const width of [360, 1000, 1600]) {
      await page.ask('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false })
      await Bun.sleep(500)
      const said = await page.see(`(() => {
        const box = (one) => one.getBoundingClientRect(), numbers = (said) => said.match(/[\\d.]+/g).map(Number)
        const light = (said) => { const [r, g, b] = numbers(said).map((one) => (one /= 255) <= 0.04045 ? one / 12.92 : ((one + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b }
        const behind = (one) => { for (let up = one; up; up = up.parentElement) { const said = getComputedStyle(up).backgroundColor; if (said.startsWith('rgb') && (numbers(said)[3] ?? 1) === 1) return said } return getComputedStyle(document.body).backgroundColor }
        const texts = [...document.querySelectorAll('.opened *, .aside *')].filter((one) => one.checkVisibility() && !one.closest('svg, .heard') && [...one.childNodes].some((each) => each.nodeType === 3 && each.data.trim()))
        const faint = texts.filter((one) => { const [a, b] = [light(getComputedStyle(one).color), light(behind(one))]; return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) < 4.5 })
        const out = [...document.querySelectorAll('.chain .leg, .onward > *')].filter((one) => box(one).left < 0 || box(one).right > innerWidth)
        const [first, second] = ['phase-2', 'phase-3'].map((id) => box(document.querySelector('.chain [data-id="' + id + '"]')))
        return { wider: document.documentElement.scrollWidth > innerWidth, out: out.map((one) => one.innerText), faint: faint.map((one) => one.innerText), beside: innerWidth < 720 ? first.top === second.top : first.left === second.left }
      })()`)
      expect([theme, width, said]).toEqual([theme, width, { wider: false, out: [], faint: [], beside: true }])
    }
  }
  expect(page.faults).toEqual([])
}, 120_000)
