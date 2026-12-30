// FEAT-025, phase 42: the actions of the panel from outside, as its page asks for them. A home, a list and a port of its own.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { appendFileSync, existsSync, readFileSync, readdirSync, realpathSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { SMFF, begin, end, open, person, until } from './rs-panel.js'

beforeAll(begin, 280_000)
afterAll(end)

test('r1 the list is changed as it was shown, once, and nobody from outside presses a button', async () => {
  const who = person('list'), { shop, api, kept } = who
  const { send, act, yes, ended } = await open(who)
  const ask = { action: 'add', project: api }
  expect((await act('add', api)).said).toEqual({ why: 'name' }) // the page did not see it
  expect((await send('/look', { folder: api })).status).toBe(200)
  for (const headers of [{ 'X-Panel-Secret': 'x' }, { Origin: 'http://evil.example' }]) expect((await send('/act', ask, headers)).status).toBe(403)
  expect((await send('/act', ask, { 'Content-Type': 'text/plain' })).status).toBe(415)
  expect((await send('/act', { ...ask, command: 'touch ran' })).said).toEqual({ why: 'request' })
  const shown = await act('add', api)
  expect(shown).toMatchObject({ status: 200, said: { action: 'add', project: api, minutes: 1, runs: false, open: [], text: '', hidden: 0 } })
  expect(shown.said.command).toBe(`bash ${join(realpathSync(SMFF), '.agents/bootstrap.sh')} panel --root=${shop} --add=${api}`)
  expect(existsSync(kept)).toBe(false)
  const { code } = shown.said
  expect((await yes(code, 'other')).said).toEqual({ why: 'code' })
  expect((await yes(code)).said.actions).toMatchObject([{ id: code, action: 'add' }])
  expect(await ended(code)).toMatchObject({ state: 'pass', command: shown.said.command })
  expect((await yes(code)).said.actions).toMatchObject([{ id: code, state: 'pass' }]) // a page that lost the answer
  expect(JSON.parse(readFileSync(kept, 'utf8')).projects).toEqual(['~/code/shop', '~/code/api'])
  const away = (await act('remove', api)).said.code
  await yes(away)
  expect((await ended(away)).state).toBe('pass')
  expect(JSON.parse(readFileSync(kept, 'utf8')).projects).toEqual(['~/code/shop'])
  writeFileSync(kept, '{')
  expect((await act('remove', shop)).status).toBe(400)
  expect(readFileSync(kept, 'utf8')).toBe('{')
}, 90_000)

test('r1 what changed after it was shown does not run', async () => {
  const who = person('changed'), { shop, api, ran } = who
  const { send, act, yes, ended, approve } = await open(who)
  const changes = [() => appendFileSync(join(shop, '.agents/bootstrap.sh'), '\n# other'), () => appendFileSync(join(shop, 'specs/F-1-sample/design.md'), 'more\n'),
    () => appendFileSync(join(shop, '.git/config'), '[core]\n\tpager = other\n')]
  for (const change of changes) {
    const { code } = (await approve()).said
    change()
    await yes(code)
    expect((await ended(code)).state).toBe('refused')
  }
  await send('/look', { folder: api })
  const { code } = (await act('add', api)).said
  appendFileSync(join(api, '.agents/agentic.json'), '\n')
  await yes(code)
  expect(await ended(code)).toMatchObject({ state: 'refused', why: 'changed' })
  expect(ran()).toBe('')
}, 90_000)

test('r1 two panels do one thing at a time in a project, and what a dead panel began goes on', async () => {
  const who = person('two'), { home, ran } = who
  const [one, other] = [await open(who), await open(who)]
  const [first, second] = [(await one.approve()).said.code, (await other.approve()).said.code]
  await one.yes(first)
  await until(() => ran() === 'ran\n')
  await other.yes(second)
  expect(await other.ended(second)).toMatchObject({ state: 'refused', why: 'busy' })
  one.panel.kill('SIGKILL')
  await one.panel.exited
  const seen = (await other.send('/data')).said.actions.find(({ id }) => id === first)
  expect(seen).toMatchObject({ state: 'running', action: 'approve', feature: 'F-1' })
  expect((await other.send(`/action?id=${first}`)).said).toMatchObject({ command: null, output: null }) // of another panel
  const late = (await other.approve()).said.code
  writeFileSync(join(home, 'gate'), '')
  await until(() => ran() === 'ran\nend\n')
  await until(async () => !(await other.send('/data')).said.actions.some(({ id, state }) => id === first && state === 'running'))
  // It was confirmed before that one ended: it would do the same again.
  await other.yes(late)
  expect(await other.ended(late)).toMatchObject({ state: 'refused', why: 'done' })
  expect(ran()).toBe('ran\nend\n')
}, 90_000)

test('r1 a turn that a cut left half written stops the actions and is named', async () => {
  const who = person('torn'), { home, ran } = who
  writeFileSync(join(home, 'gate'), '')
  const { approve, yes, ended } = await open(who)
  const whole = (await approve()).said.code
  await yes(whole)
  expect((await ended(whole)).state).toBe('pass')
  const turns = join(home, '.config/smff/turns'), [name] = readdirSync(turns)
  expect(JSON.parse(readFileSync(join(turns, name), 'utf8')).running).toBeNull()
  writeFileSync(join(turns, name), '{"running": {"what"')
  const { code } = (await approve()).said
  await yes(code)
  expect(await ended(code)).toMatchObject({ state: 'refused', why: 'damaged', output: join(turns, name) })
  expect(readFileSync(join(turns, name), 'utf8')).toBe('{"running": {"what"')
  expect(ran()).toBe('ran\nend\n')
}, 90_000)

test('r1 what a crash cut is told as cut, and the first retry runs', async () => {
  const who = person('crash'), { home, shop, ran } = who
  const one = await open(who), { code } = (await one.approve()).said
  await one.yes(code)
  const { pid } = await until(async () => { const { said } = await one.send(`/action?id=${code}`); return said?.pid && said })
  await until(() => ran() === 'ran\n')
  const parent = Number(Bun.spawnSync(['ps', '-o', 'ppid=', '-p', `${pid}`]).stdout.toString())
  one.panel.kill('SIGKILL')
  process.kill(parent, 'SIGKILL')
  process.kill(-pid, 'SIGKILL')
  await until(() => !Bun.spawnSync(['ps', '-o', 'pid=', '-g', `${pid}`]).stdout.toString().trim())
  writeFileSync(join(home, 'gate'), '')
  const other = await open(who)
  expect((await other.send('/data')).said.actions).toMatchObject([{ id: code, project: shop, state: 'lost', why: 'cut' }])
  const again = (await other.approve()).said.code
  await other.yes(again)
  expect(await other.ended(again)).toMatchObject({ state: 'pass' })
  expect((await other.send('/data')).said.actions.map(({ id }) => id)).toEqual([again])
}, 90_000)

test('r1 what was asked for before a cut that nobody saw is refused as cut, and not as done', async () => {
  const who = person('unseen'), { home, ran } = who
  writeFileSync(join(home, 'gate'), '')
  const { approve, yes, ended } = await open(who)
  const first = (await approve()).said.code
  await yes(first)
  await ended(first)
  const turns = join(home, '.config/smff/turns'), file = join(turns, readdirSync(turns)[0])
  const [what] = Object.keys(JSON.parse(readFileSync(file, 'utf8')).ended)
  const { code } = (await approve()).said
  writeFileSync(file, JSON.stringify({ running: { id: 'x', what, action: 'approve' }, ended: {} }))
  await yes(code)
  expect(await ended(code)).toMatchObject({ state: 'refused', why: 'cut' })
  expect(ran()).toBe('ran\nend\n')
}, 90_000)
