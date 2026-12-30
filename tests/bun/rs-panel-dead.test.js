// FEAT-025, phase 42: the panel with a project whose disk does not answer (`dead-disk.c`). It stops nothing of the other projects, it
// can leave the list, and Ctrl-C ends the panel.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { begin, deadDisk, end, open, person } from './rs-panel.js'

const dead = []
const revive = () => dead.forEach((file) => rmSync(file, { force: true }))
beforeAll(begin, 280_000)
afterAll(() => { revive(); end() })

/** A person with both projects in the list, and what kills and brings back the disk of `api`. */
function broken(name) {
  const who = person(name), { home, shop, api, kept } = who, [library, file] = [join(home, 'dead-disk'), join(home, 'dead')]
  mkdirSync(dirname(kept), { recursive: true })
  writeFileSync(kept, JSON.stringify({ version: 1, projects: [api, shop] }))
  writeFileSync(join(home, 'gate'), '')
  const made = deadDisk(library)
  if (made.exitCode) throw new Error(made.stderr.toString())
  dead.push(file)
  Object.assign(who.env, { DYLD_INSERT_LIBRARIES: library, LD_PRELOAD: library, DEAD_UNDER: api, DEAD_WHILE: file })
  return { ...who, kill: () => writeFileSync(file, ''), projects: () => JSON.parse(readFileSync(kept, 'utf8')).projects }
}
const quick = async (work, seconds) => {
  const said = await Promise.race([work, Bun.sleep(seconds * 1000)])
  if (said === undefined) throw new Error(`it took more than ${seconds} s`)
  return said
}

test('r1 a disk that dies stops nothing of the other projects, and its project can leave the list', async () => {
  const who = broken('dies'), { shop, api } = who
  const { panel, send, act, yes, ended, approve } = await open(who)
  const [first, second] = [(await approve(api)).said.code, (await approve(shop)).said.code]
  who.kill()
  const looked = send(`/plan?project=${encodeURIComponent(api)}`) // it has what the queue needs after an action
  await yes(first, second)
  expect(await ended(first)).toMatchObject({ state: 'refused', why: 'slow' })
  expect((await ended(second)).state).toBe('pass')
  for (const path of ['/data', '/orders', '/modules', '/agents?day=']) {
    const { said } = await quick(send(path), 12)
    if (path !== '/agents?day=') expect(said.projects.map(({ root }) => root).sort()).toEqual([api, shop])
  }
  // The agent CLIs are looked for in the folders that answer.
  for (let turn = 0; Object.values((await quick(send('/orders'), 12)).said.clis).some(({ why }) => why === 'reading'); turn++) expect(turn).toBeLessThan(10)
  expect((await quick(send('/data'), 5)).said.projects.find(({ root }) => root === shop).features).toHaveLength(1)
  expect((await quick(approve(shop), 10)).status).toBe(200)
  expect((await quick(act('start', api, { feature: 'F-1' }), 10)).said).toEqual({ why: 'slow' })
  expect((await quick(looked, 5)).said).toEqual({ why: 'slow' })
  const away = await quick(act('remove', api), 15)
  expect(away.status).toBe(200)
  await yes(away.said.code)
  expect(await ended(away.said.code)).toMatchObject({ state: 'pass' })
  expect(who.projects()).toEqual([shop])
  panel.kill('SIGINT')
  expect(await quick(panel.exited, 15)).toBe(0)
  revive()
}, 120_000)

test('r1 a panel that begins with a dead disk shows the other projects', async () => {
  const who = broken('begins'), { shop, api } = who
  who.kill()
  const { panel, send } = await open(who, 1)
  const { said } = await quick(send('/data'), 12)
  expect(said.projects.map(({ root, features }) => [root, features?.length])).toEqual([[api, undefined], [shop, 1]])
  panel.kill('SIGINT')
  expect(await quick(panel.exited, 15)).toBe(0)
  revive()
}, 90_000)
