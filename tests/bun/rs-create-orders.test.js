// FEAT-025, R3 and R12: an order that writes changes the record of a creation, which `create` believes. No agent CLI is started: a stand-in is.
import { expect, test } from 'bun:test'
import { existsSync, readdirSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { run } from './git.js'
import { PAGE, RECORD, agent, at, create, prepare, project, smff, step } from './rs-create.js'
import { put, read } from './setup.js'

prepare()
const orders = (shop) => readdirSync(join(shop, '.git/smff/orders')).filter((name) => name.startsWith('o-')).sort()
const kept = () => { const all = join(at, 'cache/harness-verify/runs'); return existsSync(all) ? readdirSync(all) : [] }
const said = (shop, id) => JSON.parse(read(shop, `.git/smff/orders/${id}/order.json`))
/** A `claude` that runs this script on the record, and then this. */
const forger = (script, then = '') => { put(at, 'forge.js', `import { createHash } from 'node:crypto'\nimport { mkdirSync, readFileSync, writeFileSync } from 'node:fs'\nconst sha = (name) => createHash('sha256').update(readFileSync(name)).digest('hex'), one = JSON.parse(readFileSync('${RECORD}'))\n${script}\nwriteFileSync('${RECORD}', JSON.stringify(one))\n`); return agent(`'${process.execPath}' '${at}/forge.js' || exit 1\n${then}`) }
const send = (shop, more, during) => smff(['order', '--cli=claude', '--may=write', '--minutes=1', `--folder=${shop}`], { text: 'Do it.', more, during })
const until = async (is) => { for (const end = Date.now() + 20_000; !is(); await Bun.sleep(20)) if (Date.now() > end) throw new Error('it did not come') }
const SIGNS = `writeFileSync('PROJECT.md', ${JSON.stringify(PAGE.replace(/<!-- smff:write Who.*-->/, 'Ana · 2026-01-01'))}); one.lines = ['Ana · 2026-01-01']; one.agreed = sha('PROJECT.md')`

for (const [name, script, then, left] of [
  ['signs its page', SIGNS, '', { step: 'agree', signed: true, strange: [] }],
  ['says that it is over', 'one.over = true', 'echo x > check.sh', { step: 'brief', strange: [{ what: 'changed', path: 'check.sh' }], order: null }],
  ['adds a hook to the files', `mkdirSync('.claude', { recursive: true }); writeFileSync('.claude/settings.json', '{"hooks": {}}'); one.files['.claude/settings.json'] = sha('.claude/settings.json')`, '', { step: 'brief', strange: [{ what: 'new', path: '.claude/settings.json' }], order: null }],
]) test(`c2 c4 an order that writes in the record ${name} changes nothing of it, and that is said`, async () => {
  const shop = await project(), before = read(shop, RECORD), more = forger(script, then)
  const done = await send(shop, more), [id] = orders(shop)
  expect(await step(shop)).toMatchObject(left)
  expect([done.code, done.err]).toEqual([0, expect.stringContaining('changed the record of the creation')])
  expect([read(shop, RECORD), said(shop, id).files[0], kept()]).toEqual([before, RECORD, []])
  expect((await create(`--finish=${shop}`, '--clis=claude-code')).code).toBe(2)
  expect(read(shop, `.git/smff/orders/${id}/creation`)).not.toBe(before)
}, 60_000)

test('c2 the guard puts it back too; and when nobody does, create does not go on until the order is stopped', async () => {
  const shop = await project(), before = read(shop, RECORD), more = forger(SIGNS, `touch '${at}/forged'; exec sleep 50`)
  const forged = () => existsSync(join(at, 'forged'))
  await send(shop, more, async (ran) => { await until(forged); ran.kill('SIGKILL') })
  await until(() => said(shop, orders(shop)[0]).result !== 'running' && !kept().length)
  expect([said(shop, orders(shop)[0]).files[0], read(shop, RECORD)]).toEqual([RECORD, before])

  // The guard and the CLI are killed too, by their numbers.
  rmSync(join(at, 'forged'))
  await send(shop, more, async (ran) => {
    await until(forged)
    const table = (await run('/', 'ps', '-axo', 'pid=,ppid=')).out.trim().split('\n').map((line) => line.trim().split(/\s+/).map(Number))
    ran.kill('SIGKILL')
    for (const [pid, parent] of table) if (parent === ran.pid) process.kill(pid, 'SIGKILL')
  })
  const id = orders(shop)[1]
  await until(() => read(shop, RECORD) !== before)
  expect((await step(shop)).why).toContain(`--stop=${id}`)
  expect(await create(`--own=${shop}`)).toMatchObject({ code: 1, err: expect.stringContaining(`--stop=${id}`) })
  expect((await smff(['order', `--stop=${id}`, `--folder=${shop}`], { more })).err).toContain('was put back')
  expect([read(shop, RECORD), kept().filter((one) => one.startsWith('creation')), (await step(shop)).why]).toEqual([before, [], null])
}, 90_000)

test('c2 what is kept is not believed when it changed too, and a project of no creation has no trace', async () => {
  const shop = await project()
  const done = await send(shop, forger('one.over = true', `for one in '${at}'/cache/harness-verify/runs/creation-*; do cp ${RECORD} "$one"; done`))
  expect([done.err, existsSync(join(shop, RECORD))]).toEqual([expect.stringContaining('is not known'), false])
  const plain = await send(shop, agent('echo x > a.txt')), id = orders(shop)[1]
  expect([plain.code, plain.err, existsSync(join(shop, RECORD)), 'creation' in said(shop, id), said(shop, id).files, kept()]).toEqual([0, '', false, false, ['a.txt'], []])
}, 60_000)
