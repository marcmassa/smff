// FEAT-027, R6 and R7: the view Agents in a real browser.
import { afterAll, beforeAll, expect, test as always } from 'bun:test'
import { writeFileSync } from 'node:fs'
import { begin as launch, chrome, end as leave, visit } from './rs-page.js'
import { begin, end, open, person, until } from './rs-panel.js'
import { crossProject, separateSessions } from './rs-page-cli.js'
import { focused, key, liveResources, reviewCopies, reviewQueue } from './rs-page-room.js'

const test = always.skipIf(!chrome)
beforeAll(async () => { if (chrome) { begin(); await launch() } }, 280_000)
afterAll(async () => { await leave(); end() })

const NOW = Math.floor(Date.now() / 1000)
const RUNNING = 'document.getAnimations().filter((one) => one.playState === "running").map((one) => one.animationName || one.transitionProperty || "moved")'
const session = (root, more) => ({ kind: 'session', session: 's', cli: 'claude-code', from: NOW - 600, to: null, started: true, turns: [[NOW - 600, null, null]], working: true, home: root, orders: [], ...more })
const agent = (root, id, more) => ({ kind: 'agent', session: 's', id, cli: 'claude-code', type: 'implementer', from: NOW - 500, to: null, ended: null, working: true, home: root, orders: [],
  feature: null, phase: null, work: null, source: null, ...more })
const task = (text, done, at = null) => ({ text, done, at })
const built = { feature: 'F-1', phase: 2, work: 'build', source: 'log', given: 'Phase 2 of F-1', pieces: [{ id: 'rs/map', name: 'map' }], pieces_source: 'deduced',
  tasks: { phase: 2, of: 3, /* without the closure */ title: 'Phase 2 — The reader', source: 'log', list: [task('An old one', true), task('A late one', true, NOW - 100), task('The third', false), task('The last', false)] } }

/** The view, with an answer that the test changes: `tell(agents)`. */
async function team(name, agents, tasks) {
  const who = person(name)
  if (tasks) writeFileSync(`${who.shop}/specs/F-1-sample/tasks.md`, tasks)
  const panel = await open(who), page = await visit(`${panel.address}/#${panel.key}`)
  await page.shows('shop', '#view .project')
  await page.see('window.real = window.fetch; window.fetch = (address, more) => String(address).startsWith("/agents") ? Promise.resolve(Response.json(window.told)) : window.real(address, more)')
  const tell = (some) => page.see(`window.told = ${JSON.stringify({ projects: [{ root: who.shop, agents: some, days: Array(14).fill(1) }] })}; document.dispatchEvent(new Event('visibilitychange'))`)
  await tell(agents(who.shop))
  await page.press('#bar nav a[href$="/agents"]')
  await until(() => page.see('document.querySelectorAll(".cell").length > 0'))
  return { who, page, tell }
}
const card = (id) => `.duty[data-key*="\\a ${id}\\a "]`
const tasks = (page, id) => page.see(`[...document.querySelectorAll(${JSON.stringify(card(id))} + ' .tasks li')].map((one) => [one.className, one.querySelector('span').innerText])`)
const part = (page, id) => page.see(`(() => { const one = document.querySelector(${JSON.stringify(card(id))} + ' .ring .done'); return one && Number(one.style.getPropertyValue('--part')) })()`)

test('R25 each CLI has its own session and its own card even with the same IDs', separateSessions, 60_000)

test('a Codex task filtered by feature project reads resources from its session project', () => crossProject(session, agent, built), 60_000)

test('a card says what its agent does, with its tasks, the part that is done and the way to the map, or that nothing is recorded', async () => {
  const { who, page } = await team('duty', (root) => [session(root), agent(root, 'a', built), agent(root, 'b', { given: 'Look for <b>one</b> name', pieces: [], pieces_source: null, tasks: null }), agent(root, 'c'), agent(root, 'r', { feature: 'F-1', work: 'review', pieces: [], tasks: null })])
  expect(await tasks(page, 'a')).toEqual([['done', 'An old one'], ['done', 'A late one'], ['going', 'The third'], ['todo', 'The last']])
  expect(await part(page, 'a')).toBe(0.5)
  const said = await page.text(card('a'))
  for (const one of ['Builds', 'phase 2 of 3', '2 of 4 done', 'The reader', 'in progress · deduced', 'map']) expect(said).toContain(one)
  expect(await page.text(card('b'))).toContain('Look for <b>one</b> name')
  expect(await page.text(card('c'))).toContain('Its task is not recorded') // also what a server without the new fields gives
  expect([await part(page, 'b'), await part(page, 'c')]).toEqual([null, null])
  expect([await part(page, 'r'), await tasks(page, 'r'), /phase|done/.test(await page.text(card('r')))]).toEqual([null, [], false]) // a review has no tasks
  expect(await page.see('document.querySelectorAll(".ties.across path").length')).toBe(4)
  expect(await page.see(RUNNING)).toContain('turn')
  // The card is picked, and all of it is beside.
  await page.see(`document.querySelector(${JSON.stringify(`${card('a')} .aim`)}).click()`)
  await page.shows('Phase 2 of F-1', '.aside')
  expect(await page.see('document.querySelectorAll(".aside .tasks li").length')).toBe(4)
  const way = `${card('a')} [data-do=map-open]`
  expect(await page.see(`({ ...document.querySelector(${JSON.stringify(way)}).dataset })`)).toEqual({ do: 'map-open', root: who.shop, id: 'rs/map' })
  await until(async () => { const was = await page.see('scrollY'); await Bun.sleep(200); return was === await page.see('scrollY') }) // the pick brings what is beside to sight
  await page.press(way)
  await until(() => page.see('document.querySelector("#bar [aria-current]").hash.endsWith("/modules")'))
  expect(page.faults).toEqual([])
}, 60_000)

test('in a past moment a mark has the time of its commit, or is not recorded, and nothing turns', async () => {
  const { page } = await team('past', (root) => [session(root), agent(root, 'a', built)])
  await page.see('(() => { const bar = document.querySelector("[data-slide=agents-slide]"); bar.value = 500; bar.dispatchEvent(new Event("input", { bubbles: true })) })()') // some 300 seconds ago
  await until(async () => (await tasks(page, 'a'))[0]?.[0] === 'lost')
  expect(await tasks(page, 'a')).toEqual([['lost', 'An old one'], ['going', 'A late one'], ['todo', 'The third'], ['todo', 'The last']])
  expect([await part(page, 'a'), (await page.text(card('a'))).includes('0 of 4 done · 1 not recorded')]).toEqual([0, true])
  await until(async () => (await page.see(RUNNING)).length === 0)
  expect(page.faults).toEqual([])
}, 60_000)

test('who comes and who goes move from where they were, and when nobody works nothing does', async () => {
  const { who, page, tell } = await team('moves', (root) => [session(root), agent(root, 'a', built), agent(root, 'b')])
  await until(async () => (await page.see(RUNNING)).every((one) => ['turn', 'ping'].includes(one)))
  await page.see(`window.first = document.querySelector(${JSON.stringify(card('b'))}); window.seen = []; document.addEventListener('transitionrun', ({ target, propertyName }) => { if (target === first) seen.push(propertyName) })`)
  await tell([session(who.shop), agent(who.shop, 'a', { ...built, to: NOW - 200, ended: 'log' }), agent(who.shop, 'b'), agent(who.shop, 'c')])
  await until(() => page.see(`document.querySelector(${JSON.stringify(card('a'))}).matches('.past') && Boolean(document.querySelector(${JSON.stringify(card('c'))}))`))
  await until(() => page.see('seen.includes("translate")'))
  expect(await page.see(`first.isConnected && first === document.querySelector(${JSON.stringify(card('b'))})`)).toBe(true)
  await tell([session(who.shop, { turns: [[NOW - 600, NOW - 200, 'log']], working: false }), agent(who.shop, 'b', { to: NOW - 200, ended: 'log' })])
  await page.shows('nobody works', '.say')
  expect(await page.see('[document.querySelectorAll(".duty:not(.past)").length, document.querySelector("[data-state=finished]").innerText]')).toEqual([0, '1 finished'])
  await until(async () => (await page.see(RUNNING)).length === 0)
  expect(page.faults).toEqual([])
}, 60_000)

test('twenty agents fit, the rest are counted, and with little room the session goes above its cards', async () => {
  const { who, page, tell } = await team('many', (root) => [session(root), ...Array.from({ length: 22 }, (_, index) => agent(root, `n${index}`, built))])
  await page.see('document.querySelector("#view").style.width = "360px"')
  await page.shows('and 2 more', '.host')
  const looked = await page.see(`(() => {
    const all = [...document.querySelectorAll('.duty')].map((one) => [one, one.offsetTop + parseFloat(getComputedStyle(one).translate.split(' ')[1])])
    const host = document.querySelector('.host'), ground = document.querySelector('.ground')
    return { cards: all.length, over: all.filter(([one, top], index) => index && top < all[index - 1][1] + all[index - 1][0].offsetHeight).length, wide: ground.scrollWidth > ground.clientWidth,
      cut: all.filter(([one]) => [...one.children].some((part) => part.offsetTop < 0 || part.offsetTop + part.offsetHeight > one.clientHeight)).length, above: host.offsetHeight + 12 <= all[0][1] }
  })()`)
  expect(looked).toEqual({ cards: 20, over: 0, wide: false, cut: 0, above: true })
  await tell([session(who.shop), ...Array.from({ length: 25 }, (_, index) => agent(who.shop, `n${index}`, { to: NOW - 200 + index, ended: 'log' }))])
  await page.shows('21 more sub-agents', '.swarm')
  await page.press('[data-do=agents-rest]')
  await page.shows('Show less · and 5 more', '.swarm')
  expect(page.faults).toEqual([])
}, 60_000)

test('an order with a long text has room for its time below it, alone and beside its agents', async () => {
  const order = { orders: [[NOW - 900, { order: 'o-1', title: 'Look at every file of the project, and say which of them nobody uses any more, and why' }, null]], turns: [[NOW - 900, null, null]] }
  const { page } = await team('order-room', (root) => [session(root, order), session(root, { ...order, session: 't' }), agent(root, 'a', built)])
  await page.shows('Order', '.cell')
  expect(await page.see(`[...document.querySelectorAll('.cell')].map((one) => one.getBoundingClientRect().bottom - one.querySelector('.host > div').getBoundingClientRect().bottom >= 8)`)).toEqual([true, true])
  expect(page.faults).toEqual([])
}, 60_000)

test('one that finishes becomes a row of its session and stays; the rest of them unfold, and stay so with new data', async () => {
  const over = (root, index, more) => agent(root, `o${index}`, { type: null, given: `Errand ${index}`, work: 'fix', from: NOW - 460 + index * 10, to: NOW - 200 + index * 10, ended: 'log', ...more })
  const all = (root, last) => [session(root), last, ...Array.from({ length: 6 }, (_, index) => over(root, index))]
  const { who, page, tell } = await team('over', (root) => all(root, agent(root, 'a', built)))
  const rows = () => page.see('[...document.querySelectorAll(".duty.past .aim")].map((one) => one.innerText)')
  expect(await rows()).toEqual(['Errand 5', 'Errand 4', 'Errand 3', 'Errand 2'])
  await page.shows('1 works', '[data-state=working]')
  await page.shows('6 finished', '[data-state=finished]')
  expect(await page.text('.host')).not.toContain('6 finished')
  await page.see(`window.first = document.querySelector(${JSON.stringify(card('a'))}); window.seen = []; first.addEventListener('transitionrun', ({ propertyName }) => seen.push(propertyName))`)
  const on = () => page.see('[document.activeElement.dataset.id?.split("\\n").at(-2), document.activeElement.matches(".aim")]')
  await page.see(`document.querySelector(${JSON.stringify(`${card('a')} .aim`)}).focus()`)
  await tell(all(who.shop, agent(who.shop, 'a', { ...built, to: NOW, ended: 'session' })))
  await until(async () => (await rows())[0] === 'Phase 2 of F-1')
  expect([await page.see(`first.isConnected && first.matches('.past')`), await on()]).toEqual([true, ['a', true]])
  await until(() => page.see('seen.includes("height")')) // it goes from where it was
  // The row that is folded away leaves the focus to its session.
  await page.see(`document.querySelector(${JSON.stringify(`${card('o3')} .aim`)}).focus()`)
  await tell([...all(who.shop, agent(who.shop, 'a', { ...built, to: NOW, ended: 'session' })), over(who.shop, 9, { to: NOW - 1 })])
  await until(async () => (await rows()).includes('Errand 9'))
  expect(await on()).toEqual(['', true])
  await tell(all(who.shop, agent(who.shop, 'a', { ...built, to: NOW, ended: 'session' })))
  await until(async () => !(await rows()).includes('Errand 9'))
  expect(await page.text(card('a'))).toMatch(/built · 8.3 min · left with its session/)
  await page.shows('3 more sub-agents', '.swarm')
  await page.see('document.querySelector("[data-do=agents-rest]").focus()')
  await page.press('[data-do=agents-rest]')
  await until(async () => (await rows()).length === 7)
  await tell(all(who.shop, agent(who.shop, 'a', { ...built, to: NOW, ended: 'log' })))
  await page.shows('finished', card('a'))
  expect([(await rows()).length, await page.see('document.activeElement.dataset.do')]).toEqual([7, 'agents-rest'])
  await page.press(`${card('o0')} .aim`)
  await page.shows('Errand 0', '.aside h2')
  await page.press('[data-do=agents-rest]')
  await until(async () => (await rows()).length === 4)
  await tell([session(who.shop, { turns: [[NOW - 600, NOW - 100, 'log']], working: false }), ...all(who.shop, agent(who.shop, 'a', { ...built, to: NOW, ended: 'log' })).slice(1)])
  await until(async () => (await page.see(RUNNING)).length === 0)
  expect(page.faults).toEqual([])
}, 60_000)

test('an agent that was asked to go on is one row or one card, and a session whose turn ended waits for those at work', async () => {
  const stretch = (root, id, from, to) => agent(root, id, { given: `Review ${id}`, work: 'review', from: NOW - from, to: to === null ? null : NOW - to, ended: to === null ? null : 'log', working: to === null })
  const over = { title: 'Review the orders', turns: [[NOW - 600, NOW - 100, 'log']], working: false }
  const { page } = await team('again', (root) => [session(root, over), stretch(root, 'x', 500, 440), stretch(root, 'x', 300, 180), stretch(root, 'y', 400, 340), stretch(root, 'y', 90, null)])
  expect(await page.see('[...document.querySelectorAll(".duty.past")].map((one) => one.innerText.replace(/\\s+/g, " ").trim())')).toEqual(['Review x reviewed · in 2 stretches · 3 min · finished'])
  expect(await page.see('document.querySelectorAll(".duty").length')).toBe(2)
  expect(await page.text(card('y'))).toContain('in 2 stretches')
  expect(await page.text('.host')).toContain('waits for its agents')
  await page.press('.host .aim')
  await page.shows('waits for its agents', '.aside')
  await page.press('.aside [data-do=room-open]')
  await page.shows('Unknown process', '.aside')
  await page.shows('Claude Code · Review the orders', '.room .use')
  expect(page.faults).toEqual([])
}, 60_000)

test('a session says once the feature of its agents, with a segment for each phase but the closure, and only now', async () => {
  const { who, page, tell } = await team('goal', (root) => [session(root)], `# T\n\n## Phase 1 — One\n- [x] T1 — a\n\n## Phase 2 — Delivery of mail\n- [ ] T2 — b\n\n## Phase 3 — Three\n- [ ] T3 — c\n\n## Closure\n- [x] T4 — d\n`)
  await page.see('window.first = document.querySelector(".host .aim"); first.focus()')
  await tell([session(who.shop), agent(who.shop, 'a', built), agent(who.shop, 'b', { feature: 'F-1', work: 'build' })])
  await page.shows('1 of 3 phases', '.goal')
  await page.shows('phase 2 of 3', card('a'))
  expect(await page.see('document.activeElement === first && first.isConnected')).toBe(true)
  expect(await page.see('[...document.querySelectorAll(".legs i")].map((one) => [one.className, one.title])')).toEqual([['done', 'Phase 1 — One · done'], ['going', 'Phase 2 — Delivery of mail · in progress'], ['todo', 'Phase 3 — Three · to do']])
  expect(await page.see('document.querySelector(".legs").offsetHeight')).toBe(8)
  expect(await page.see('document.querySelector(".legs").getAttribute("aria-label")')).toBe('1 of 3 phases · in progress: Phase 2 — Delivery of mail')
  expect(await page.see('[document.querySelectorAll(".goal [data-do=spec]").length, document.querySelectorAll(".duty [data-do=spec]").length]')).toEqual([1, 0])
  await page.see('(() => { const bar = document.querySelector("[data-slide=agents-slide]"); bar.value = 500; bar.dispatchEvent(new Event("input", { bubbles: true })) })()')
  await until(() => page.see('!document.querySelector(".goal")'))
  expect(page.faults).toEqual([])
}, 60_000)

test('R1 only sub-agents count, and a state filters the cards and the table', async () => {
  const { page } = await team('states', (root) => [session(root), session(root, { session: 'other' }), agent(root, 'a', built),
    agent(root, 'b', { to: NOW - 200, ended: 'log' }), agent(root, 'c', { to: NOW - 100, ended: 'session' }), agent(root, 'd', { to: NOW - 50, ended: 'limit' })])
  await page.shows('1 works', '[data-state=working]')
  await page.shows('2 finished', '[data-state=finished]')
  await page.shows('1 with no recorded end', '[data-state=limit]')
  await page.shows('1 works · 2 finished · 1 with no recorded end', '.host')
  await page.press('[data-do=agents-table]')
  for (const [state, expected] of [['working', ['a']], ['finished', ['c', 'b']], ['limit', ['d']]]) {
    await focused(page, `[data-state=${state}]`)
    await key(page)
    await until(() => page.see(`document.activeElement.matches('[data-state=${state}][aria-pressed=true]')`))
    expect(await page.see(`[...document.querySelectorAll('.cell:not([inert]) .duty[data-key]')].map(one => one.dataset.key.split('\\n').at(-2))`)).toEqual(expected)
    expect(await page.see(`[document.querySelectorAll('.cell:not([inert])').length, document.querySelectorAll('#day tbody tr').length]`)).toEqual([1, expected.length])
  }
  await focused(page, '.cell:not([inert]) .host .aim')
  await key(page)
  await page.shows('Session with you', '.aside')
  expect(page.faults).toEqual([])
})

test('R2 R3 R6 R8 live resources follow visibility, only a panel order can stop, and both themes fit 360 px', async () => {
  const order = (id, title) => ({ session: id, orders: [[NOW - 700, { order: id, title }, null]] })
  const live = await team('resources', (root) => [session(root), agent(root, 'a', built), session(root, order('o-1', 'Run the tests')), session(root, order('o-2', 'Write documentation'))])
  await liveResources(live)
})

test('R3 R4 R5 review ignored files by page, confirm the entire list, see partial and full results and keep a copy', reviewCopies, 120_000)

test('R4 identify copies while queued and after a refusal or a missing result', async () => {
  await reviewQueue(await team('queue', root => [session(root)]))
})
