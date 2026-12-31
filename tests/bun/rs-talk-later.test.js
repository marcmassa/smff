// FEAT-029: what a talk leaves for later, with an invented Claude Code: settings that Git would run, checks that changed, what works after
// the end of a turn, and which talks stay.
import { expect, test } from 'bun:test'
import { existsSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import { run } from './git.js'
import { at, bash, begin, person, put, ran, read, shop, talk, until, write } from './talk-invented.js'

begin()

const rest = async (one) => { one.tell({ do: 'rest' }); await one.child.exited }

test('R6: a program that a talk leaves for Git is not run by SMFF at the end of the turn, at the end of the talk, nor when it goes on', async () => {
  await run(shop, 'git', 'config', 'include.path', '../tools/gitconfig')
  const one = await talk('write', [write('tools/gitconfig', `[core]\n\tfsmonitor = "touch '${at}/pwned'; false"\n`)])
  one.answer(await one.asked(), true) // the person did not see what it is
  await one.is('ended')
  expect(one.lines('note').at(-1).unknown.join()).toContain('Git would run core.fsmonitor')
  await rest(one)
  for (const _ of [1, 2]) await expect(talk('write', [write('src/z')], 1_800_000, `--resume=${one.id}`)).rejects.toThrow(/Git would run core\.fsmonitor, set since .*If that was you, delete \/.*\/runs\/t-\S+ once the order or talk is over/)
  expect(existsSync(join(at, 'pwned'))).toBe(false)
}, 60_000)

test('R5: a check that changed is asked with its difference also after the talk rested, or when it gets `checks` later', async () => {
  for (const [may, name] of [['checks', 'one'], ['write', 'two']]) {
    put(join(shop, 'run.sh'), 'echo checked\n')
    const one = await talk(may, [write('run.sh', `echo ${name}\n`)])
    await one.is('ended')
    await rest(one)
    const two = await talk('checks', [bash('bash run.sh')], 1_800_000, `--resume=${one.id}`)
    const asked = await two.asked()
    expect(asked.changed).toEqual([{ what: join(shop, 'run.sh'), before: 'echo checked\n', after: `echo ${name}\n` }])
    two.answer(asked, false)
    await two.is('ended')
    await rest(two)
  }
}, 60_000)

test('R4, R7: what the CLI does after its turn ended is a turn: it asks, says what changed and can be stopped', async () => {
  put(join(at, 'later'), JSON.stringify([bash('touch made')]))
  const one = await talk('write', [write('src/x')])
  const asked = await one.asked()
  one.answer(asked, true)
  await one.is('ended')
  expect(one.lines('note').filter((line) => line.over).map((line) => line.files)).toEqual([['src/x'], ['made']])
  one.use(write('src/y'))
  const other = await one.asked(asked.digest)
  one.tell({ do: 'stop' })
  await one.is('ended')
  expect([one.lines('answer').at(-1).yes, one.record().question, other.command]).toEqual([false, null, 'touch made'])
  await one.end()
}, 60_000)

test('R4: a question that is open when the turn ends still waits, and the CLI gets its answer', async () => {
  put(join(at, 'loose'), '')
  const one = await talk('write', [write('src/x')])
  await until(() => one.lines('note').some((line) => line.over))
  const seen = [] // from the end of the turn until its answer it never says that it ended
  for (let look = 0; look < 40; look++) { seen.push(one.record().state); await Bun.sleep(10) }
  expect([...new Set(seen)]).toEqual(['asks'])
  const asked = await one.asked()
  expect([asked.command, read(join(at, 'heard'))]).toEqual(['touch made', ''])
  one.answer(asked, false, { text: 'not now' })
  await one.is('ended')
  expect(read(join(at, 'heard'))).toContain('not now')
  await one.end()
}, 60_000)

test('R4, R7: with a message that waits, a question that is open when the turn ends is shown too', async () => {
  put(join(at, 'loose'), '')
  const one = await talk('write', [bash('true')])
  const first = await one.asked()
  one.use(write('src/x'))
  await until(() => one.record().waits.length === 1)
  one.answer(first, true)
  await until(() => one.lines('person').length === 2)
  const asked = await one.asked(first.digest)
  expect([asked.command, one.record().waits]).toEqual(['touch made', []])
  one.tell({ do: 'stop' })
  await one.end()
}, 60_000)

test('R4: a command that failed and was not asked here ends the talk too', async () => {
  person({ lets: true })
  const one = await talk('write', [bash('touch made; false')])
  expect(await Promise.race([one.child.exited, Bun.sleep(10_000)])).toBe(0)
  expect([one.record().why, ran().length]).toEqual(['wrong', 1])
}, 60_000)

test('R9: of those that rest, the fifty that ended last stay, and always the one that ends now', async () => {
  const one = await talk('read', []), talks = join(shop, '.git/smff/talks')
  await one.is('ended')
  // They began later, and the last that began is the first that ended.
  const other = (number) => `t-99999999999${number}-aaaaaa`
  for (let number = 10; number < 60; number++) put(join(talks, other(number), 'talk.json'), JSON.stringify({ ...one.record(), id: other(number), result: 'over', at: `2020-01-01T00:${69 - number}:00Z` }))
  await one.end()
  const stay = readdirSync(talks)
  expect([stay.length, stay.includes(one.id), stay.includes(other(59)), stay.includes(other(58))]).toEqual([50, true, false, true])
}, 60_000)
