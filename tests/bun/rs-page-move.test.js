// FEAT-027, R8 and R9. Pause the browser's own animations as soon as the transition is ready.
import { afterAll, beforeAll, expect, test as always } from 'bun:test'
import { mkdirSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { begin as launch, chrome, end as leave, visit } from './rs-page.js'
import { begin, end, open, person, until } from './rs-panel.js'

const test = always.skipIf(!chrome)
beforeAll(async () => { if (chrome) { begin(); await launch() } }, 280_000)
afterAll(async () => { await leave(); end() })

const link = (view) => `#bar nav a[href$="/${view}"]`
const RUNNING = 'document.getAnimations().filter((one) => one.playState === "running" && one.effect.getComputedTiming().endTime > 0).length'
/** Starts to go to a view and holds the movement, once the new view is there: what moves, and when its last part ends. */
const hold = (page, view) => page.see(`(async () => {
  await holdNext(() => document.querySelector(${JSON.stringify(link(view))}).click())
  const parts = () => document.getAnimations().filter((one) => one.effect.pseudoElement?.startsWith('::view-transition'))
  const all = document.getAnimations()
  const style = document.documentElement.style
  return { names: parts().map((one) => one.effect.pseudoElement + ' ' + one.animationName), last: Math.max(...all.map((one) => one.effect.getComputedTiming().endTime)), side: style.getPropertyValue('--side').trim(), up: style.getPropertyValue('--up').trim() }
})()`)
const moving = (page) => page.see('document.documentElement.dataset.moves ?? null')
const release = (page) => page.see('document.getAnimations().forEach((one) => one.finish())')
const rest = (page) => until(async () => await moving(page) === null && await page.see(RUNNING) === 0)
const shown = (page) => page.see('document.querySelector("#bar [aria-current]").hash.split("/")[1]')
/** Whether the mark of the bar is on the link of the view. */
const marked = (page) => page.see(`(() => { const [mark, on] = ['.here', '[aria-current]'].map((one) => document.querySelector('#bar nav ' + one).getBoundingClientRect())
  return ['x', 'y', 'width', 'height'].every((one) => Math.abs(mark[one] - on[one]) < 1) })()`)
const motion = (page, value) => page.ask('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value }] })
async function begun(name) {
  const who = person(name), panel = await open(who), page = await visit(`${panel.address}/#${panel.key}`)
  await motion(page, 'no-preference')
  await page.shows('shop', '#view .project')
  await rest(page)
  await page.see(`window.holdNext = (action) => new Promise((resolve, reject) => {
    const start = document.startViewTransition
    const limit = setTimeout(() => reject(new Error('No view transition became ready')), 10000)
    document.startViewTransition = function (...args) {
      document.startViewTransition = start
      const transition = start.apply(this, args)
      transition.ready.then(() => {
        clearTimeout(limit)
        document.getAnimations().forEach(one => one.pause())
        resolve(transition)
      }, reject)
      return transition
    }
    action()
  })`)
  return { who, page }
}

test('what comes to the bar with the first data moves no tab: a press never falls on the one beside', async () => {
  const panel = await open(person('still'))
  for (const width of [780, 1000, 1280]) {
    const page = await visit('about:blank')
    await page.ask('Emulation.setDeviceMetricsOverride', { width, height: 780, deviceScaleFactor: 1, mobile: false })
    await page.ask('Page.addScriptToEvaluateOnNewDocument', { source: `window.places = new Set(); window.bars = new Set(); new MutationObserver(() => {
      const tabs = document.querySelector('#bar nav') // each change, for the data can be here before the first frame
      if (tabs) { places.add(tabs.getBoundingClientRect().x); bars.add(document.querySelector('#bar').children.length) }
    }).observe(document, { childList: true, subtree: true })` })
    await page.ask('Page.navigate', { url: `${panel.address}/#${panel.key}` })
    await page.shows('shop', '#view .project')
    await until(() => page.see('bars.size > 1'))
    expect(await page.see('places.size')).toBe(1)
  }
})

test('a view comes from its side in at most 450 ms, with the mark of the bar, and then nothing moves', async () => {
  const { page } = await begun('slides')
  expect(await marked(page)).toBe(true)
  await page.see('document.body.style.minHeight = "3000px"; scrollTo(0, 200)')
  const right = await hold(page, 'modules')
  expect(right.names).toEqual(expect.arrayContaining(['::view-transition-old(view) leave', '::view-transition-new(view) arrive']))
  expect(right).toMatchObject({ side: '1', up: '-200px' })
  expect(right.last).toBeLessThanOrEqual(450)
  await release(page)
  await rest(page)
  expect([await shown(page), await marked(page), await page.see('scrollY')]).toEqual(['modules', true, 0])
  const left = await hold(page, 'line')
  expect(left).toMatchObject({ side: '-1', up: '0px' })
  expect(left.last).toBeLessThanOrEqual(450)
  await release(page)
  await rest(page)
  expect([await marked(page), page.faults]).toEqual([true, []])
}, 60_000)

test('data that comes in the middle waits for the end, and then moves neither the focus nor the page', async () => {
  const { who, page } = await begun('waits')
  await page.see(`document.querySelector(${JSON.stringify(link('line'))}).focus()`)
  await hold(page, 'line')
  await release(page)
  await rest(page)
  await hold(page, 'projects')
  const asked = () => page.asked.filter((one) => one.endsWith('/data')).length, before = asked()
  writeFileSync(join(who.shop, 'feature_list.json'), '{"features": [{"id": "F-1", "name": "sample", "title": "Another title", "status": "spec_ready"}]}')
  await until(() => asked() >= before + 3 && page.see("import('/play.js').then(({page}) => JSON.stringify(page.last()).includes('Another title'))"), 30)
  expect([await moving(page), (await page.text('#view')).includes('Another title')]).toEqual(['on', false])
  await release(page)
  await page.shows('Another title', '#view')
  await rest(page)
  expect(await page.see('document.activeElement.hash?.split("/")[1]')).toBe('line') // who had it keeps it
  // At rest, new data leaves the person where they were.
  const refresh = () => page.see("import('/play.js').then(({page}) => page.ask())")
  await page.see('document.body.style.minHeight = "3000px"; scrollTo(0, 150); document.querySelector(".project [data-do=open]").focus({ preventScroll: true })')
  writeFileSync(join(who.shop, 'feature_list.json'), '{"features": [{"id": "F-1", "name": "sample", "title": "A third title", "status": "spec_ready"}]}')
  await refresh()
  await page.shows('A third title', '#view')
  expect(await page.see('[scrollY, document.activeElement.dataset.do]')).toEqual([150, 'open'])
  // What waits goes from where it was, and what is new appears.
  await page.see('window.flown = []; const animate = Element.prototype.animate; Element.prototype.animate = function (...said) { flown.push([this.dataset.fly?.split("\\n")[2], Object.keys(said[0][0])[0]]); return animate.apply(this, said) }')
  writeFileSync(join(who.shop, 'feature_list.json'), '{"features": [{"id": "F-0", "name": "first", "status": "spec_ready"}, {"id": "F-1", "name": "sample", "title": "A third title", "status": "spec_ready"}]}')
  await refresh()
  await until(() => page.see('document.querySelectorAll(".waiting li").length === 2'))
  expect(await page.see('flown')).toEqual([['F-0', 'opacity'], ['F-1', 'translate']])
  // What leaves fades where it was.
  await rest(page)
  const place = '(one) => { const [mine, its] = [one, one.closest("[data-ground]")].map((some) => some.getBoundingClientRect()); return [mine.x - its.x, mine.y - its.y].map(Math.round) }'
  const was = await page.see(`(${place})(document.querySelector('.waiting [data-fly*="F-0"]'))`)
  await page.see(`{ const animate = Element.prototype.animate; Element.prototype.animate = function (...said) { if (this.dataset.key?.startsWith('gone')) window.gone = [(${place})(this), said[0].map((one) => one.opacity)]; return animate.apply(this, said) } }`)
  writeFileSync(join(who.shop, 'feature_list.json'), '{"features": [{"id": "F-1", "name": "sample", "title": "A third title", "status": "spec_ready"}]}')
  await refresh()
  await until(() => page.see('Boolean(window.gone)'))
  expect(await page.see('gone')).toEqual([was, [1, 0]])
  // A drawing that breaks does not stop the small maps for ever.
  expect(await page.see(`(async () => {
    const [{ asks }, { page }] = await Promise.all([import('/map.js'), import('/play.js')]), { draw, get } = page, asked = []
    const again = () => Promise.resolve(asks({ projects: [{ root: 'none', overview: {} }] }, 9e9)).catch(() => {})
    Object.assign(page, { get: async (path) => { asked.push(path); return null }, draw() { throw new Error() } })
    await again()
    await again()
    Object.assign(page, { draw, get })
    return asked.length
  })()`)).toBe(2)
  expect(page.faults).toEqual([])
}, 90_000)

test('a press or a key in the middle ends the movement and is obeyed at once', async () => {
  const { who, page } = await begun('obeys')
  await hold(page, 'line')
  await page.press(link('agents'))
  await until(async () => await shown(page) === 'agents')
  await rest(page)
  await hold(page, 'projects')
  const row = `.project[data-key=${JSON.stringify(who.shop)}] [data-do=open]`
  await page.press(row)
  expect([await moving(page), await page.see(`document.querySelector(${JSON.stringify(row)}).getAttribute('aria-expanded')`), await page.see('document.activeElement.dataset.do')]).toEqual([null, 'true', 'open'])
  await hold(page, 'line')
  await page.see('document.dispatchEvent(new KeyboardEvent("keydown", { key: "Tab" }))')
  expect([await moving(page), await shown(page)]).toEqual([null, 'line'])
  // Two changes in a row, the second before the first one is drawn.
  await page.see(`['modules', 'projects'].forEach((one) => { location.hash = location.hash.split('/')[0] + '/' + one })`)
  await until(async () => await shown(page) === 'projects')
  await rest(page)
  expect([await marked(page), await page.see('document.querySelectorAll("#view .project").length > 0'), page.faults]).toEqual([true, true, []])
}, 60_000)

test('with less movement, or in a browser without it, each view is there at once and nothing moves', async () => {
  const { page } = await begun('still')
  const at = (view) => page.see(`(async () => { document.querySelector(${JSON.stringify(link(view))}).click(); await new Promise((done) => setTimeout(done))
    return [document.querySelector('#bar [aria-current]').hash.split('/')[1], document.querySelector('#view h1').innerText.length > 0, document.documentElement.dataset.moves ?? null, ${RUNNING}] })()`)
  await motion(page, 'reduce')
  expect(await at('line')).toEqual(['line', true, null, 0])
  await motion(page, 'no-preference')
  await page.see('document.startViewTransition = undefined')
  expect(await at('projects')).toEqual(['projects', true, null, 0])
  expect([await marked(page), page.faults]).toEqual([true, []])
}, 60_000)

test('the map of a project is one thing in both views while they change, and has no name after', async () => {
  const { page } = await begun('grows')
  const said = await page.see(`(async () => {
    const { grow, move } = await import('/move.js'), view = document.querySelector('#view')
    const map = (root) => { const one = document.createElement('div'); one.dataset.grow = root; one.textContent = root; return one }
    view.replaceChildren(map('a'), map('b'))
    const names = () => [...view.querySelectorAll('[data-grow]')].map((one) => one.dataset.grow + ':' + one.style.viewTransitionName)
    const gone = async (from, to, ...maps) => {
      const ready = holdNext(() => move(from, to, 1, () => view.replaceChildren(...maps.map(map))))
      const before = names()
      const transition = await ready
      const during = names(), whole = document.getAnimations().some((one) => one.effect.pseudoElement === '::view-transition-group(map)')
      document.getAnimations().forEach((one) => one.finish())
      await transition.finished
      return [before, during, whole, names()]
    }
    grow('b')
    return [await gone('projects', 'modules', 'b'), await gone('modules', 'projects', 'a', 'b'), await gone('projects', 'line', 'b')]
  })()`)
  expect(said).toEqual([[['a:', 'b:map'], ['b:map'], true, ['b:']], [['b:map'], ['a:', 'b:map'], true, ['a:', 'b:']], [['a:', 'b:'], ['b:'], false, ['b:']]])
  expect(page.faults).toEqual([])
}, 60_000)

test('in Line the bar of the time is below the filters, and stays below the bar of the page where that has one line or two', async () => {
  const who = person('bar')
  mkdirSync(join(who.shop, '.git/smff'), { recursive: true })
  writeFileSync(join(who.shop, '.git/smff/activity.jsonl'), `${JSON.stringify({ v: 1, at: new Date(Date.now() - 9e5).toISOString().replace(/\.\d+/, ''), event: 'spec started', agent: 'claude-code', feature: 'F-1' })}\n`)
  const panel = await open(who), page = await visit(`${panel.address}/#${panel.key}/line`)
  await until(() => page.see('!!document.querySelector(".player.line")'))
  expect(await page.see('[...document.querySelector(".time").children].slice(0, 3).map((one) => one.className)')).toEqual(['top-line', 'player line', 'legend'])
  for (const width of [360, 720, 1000]) {
    await page.ask('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false })
    await page.see('document.querySelector("#view").style.minHeight = "3000px"; scrollTo(0, 900)')
    const [end, top, bottom] = await page.see(`[['#bar', 'bottom'], ['.player.line', 'top'], ['.player.line', 'bottom']].map(([one, side]) => document.querySelector(one).getBoundingClientRect()[side])`)
    expect([width, top >= end || bottom <= end]).toEqual([width, true])
  }
}, 60_000)
