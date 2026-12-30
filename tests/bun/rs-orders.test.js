// FEAT-025, R12, phase 33: whose an approval is after an order, and the records and turns that two processes share.
import { afterAll, beforeAll, beforeEach, expect, test } from 'bun:test'
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { build, built } from './built.js'
import { ROOT, run } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-orders-')))
const APPROVAL = { spec_digest: 'a', reviewer: 'Añá 🙂', more: { z: [1.5, null], b: true } }
let program, probe, shop, common, count = 0
const talks = []

/** A process that answers a line for each line. */
function talk(words, env = {}) {
  const ran = Bun.spawn(words, { stdin: 'pipe', stdout: 'pipe', stderr: 'inherit', env: { ...process.env, SMFF_ORDER: '', ...env } })
  const lines = (async function* () { let kept = ''; for await (const part of ran.stdout) { kept += new TextDecoder().decode(part); for (let at; (at = kept.indexOf('\n')) >= 0; kept = kept.slice(at + 1)) yield JSON.parse(kept.slice(0, at)) } })()
  talks.push(ran)
  return async (what, more = {}) => {
    ran.stdin.write(`${JSON.stringify({ do: what, common, root: shop, ...more })}\n`)
    ran.stdin.flush()
    const { value, done } = await lines.next()
    if (done) throw new Error(`it ended at ${what}`)
    return value
  }
}
let rust, other
beforeAll(async () => {
  program = build()
  probe = built('examples/orders_probe', ['-p', 'orders', '--features', 'probe', '--example', 'orders_probe'])
  rust = talk([probe])
  other = talk([probe])
}, 280_000)
afterAll(() => { talks.forEach((one) => one.kill()); rmSync(place, { recursive: true, force: true }) })

const git = async (...words) => { const said = await run(shop, 'git', '-c', 'user.name=A', '-c', 'user.email=a@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=', ...words); if (said.code) throw new Error(said.err) }
const write = (name, said, root = shop) => { mkdirSync(join(root, name, '..'), { recursive: true }); writeFileSync(join(root, name), typeof said === 'string' ? said : JSON.stringify(said)) }
const feature = (id, more = {}) => ({ id, name: id.toLowerCase(), status: 'spec_ready', sdd: true, ...more })
const list = (...features) => write('feature_list.json', { features })
const entry = (id, root = shop) => JSON.parse(readFileSync(join(root, 'feature_list.json'), 'utf8')).features.find((one) => one.id === id)
const ledger = () => JSON.parse(readFileSync(join(common, 'smff/orders/.approvals'), 'utf8'))
const left = (id, root = shop) => rust('left', { root, entry: entry(id, root) })
async function begin(from = rust, fresh = false, more = {}) {
  const id = await rust('new')
  await rust('save', { id, record: { id, result: 'running', pid: 4194305, since: '2020-01-01T00:00:00Z', folder: '.', later: [APPROVAL], ...more } })
  expect(await from('begin', { id, new: fresh })).toBeNull()
  return id
}
beforeEach(async () => {
  shop = join(place, `shop-${++count}`); common = join(shop, '.git')
  mkdirSync(shop)
  await git('init', '-q')
  write('.agents/agentic.json', { version: 1 })
  for (const one of ['modules', 'versions']) write(`.agents/schemas/${one}.json`, readFileSync(join(ROOT, `.agents/schemas/${one}.json`), 'utf8'))
  list(feature('F-1'), feature('F-0', { status: 'in_progress', spec_approval: { reviewer: 'Eva' } }))
})

test('r12 what an order approves, begins or adds is told, and waits for the person', async () => {
  const id = await begin(rust, true)
  list(feature('F-1', { spec_approval: APPROVAL }), entry('F-0'), feature('F-2', { status: 'in_progress' }), feature('F-3'))
  const said = await rust('end', { id })
  expect(said.added).toEqual(['F-2', 'F-3'])
  expect(said.moved.map(({ approval, ...one }) => [one, approval !== null])).toEqual([[{ id: 'F-1', status: 'spec_ready', folder: shop }, true], [{ id: 'F-2', status: 'in_progress', folder: shop }, false]])
  expect(await other('find', { id })).toEqual(said)
  expect([await left('F-1'), await left('F-2'), await left('F-0'), await left('F-3')]).toEqual(['moved', 'moved', null, null])
  await rust('trust', { entry: entry('F-1') })
  expect([await left('F-1'), await left('F-2')]).toEqual([null, 'moved'])
}, 30_000)

test('r12 a feature that an order begins and says that it needs no spec waits too', async () => {
  const own = feature('F-5', { status: 'pending', sdd: false })
  list(feature('F-1', { status: 'pending' }), own)
  const id = await begin(), waits = (one) => rust('left', { entry: entry(one) })
  list(feature('F-1', { status: 'in_progress', sdd: false }), { ...own, status: 'in_progress' })
  expect([await waits('F-1'), await waits('F-5')]).toEqual(['moved', null])
  expect((await rust('end', { id })).moved).toEqual([{ id: 'F-1', status: 'in_progress', approval: null, folder: shop }])
  await rust('end', { id: await begin() })
  expect([await waits('F-1'), await waits('F-5')]).toEqual(['moved', null])
}, 30_000)

test('r12 an approval that an order left only in its commit is told, and waits for the person', async () => {
  const save = async () => { await git('add', '-A'); await git('commit', '-qm', 'one'); return (await run(shop, 'git', 'rev-parse', 'HEAD')).out.trim() }
  const old = readFileSync(join(shop, 'feature_list.json'), 'utf8')
  const id = await begin(rust, false, { commit: await save() })
  list(feature('F-1', { spec_approval: APPROVAL }), entry('F-0'))
  const commit = await save()
  write('feature_list.json', old)
  expect((await rust('end', { id })).moved).toEqual([{ id: 'F-1', status: 'spec_ready', approval: expect.any(String), folder: shop }])
  expect(await left('F-1')).toBeNull() // what is there now has no approval
  await git('checkout', '-q', 'HEAD', '--', 'feature_list.json')
  expect(await left('F-1')).toBe('moved')
  write('feature_list.json', old)
  expect((await rust('end', { id: await begin(rust, false, { commit }) })).moved).toEqual([]) // it has the commit that it began from
}, 30_000)

test('r12 an approval of a terminal is of the person only out of an order and while none may write', async () => {
  const id = await begin()
  list(feature('F-1', { spec_approval: APPROVAL }))
  await rust('end', { id })
  await talk([probe], { SMFF_ORDER: id })('hear', { feature: 'F-1' })
  expect(await left('F-1')).toBe('moved')
  await other('lock', { id, may: 'write' })
  await rust('hear', { feature: 'F-1' })
  expect(await left('F-1')).toBe('moved')
  await other('free')
  await rust('hear', { feature: 'F-1' })
  expect(await left('F-1')).toBeNull()
}, 30_000)

test('r12 an order cannot approve nor waive with the program', async () => {
  const before = readFileSync(join(shop, 'feature_list.json'), 'utf8')
  const inside = (...words) => Bun.spawnSync([program, words[0], '--root', shop, ...words.slice(1)], { env: { ...process.env, SMFF_ORDER: 'o-1' }, stdout: 'pipe', stderr: 'pipe' })
  for (const [words, why] of [[['workflow-approve', '--feature', 'F-1', '--reviewer', 'Ana', '--evidence-ref', 'x'], 'approve a spec'], [['workflow-review', '--feature', 'F-0', '--decision', 'waived', '--reviewer', 'Ana', '--evidence-ref', 'x'], 'waive a review']]) {
    const said = inside(...words)
    expect(said.stderr.toString() + said.stdout.toString()).toContain(why)
    expect(said.exitCode).not.toBe(0)
  }
  expect([readFileSync(join(shop, 'feature_list.json'), 'utf8'), existsSync(join(shop, 'progress'))]).toEqual([before, false])
})

test('r12 what cannot be known at the end is not said to be nothing, and is told when it can be read again', async () => {
  const good = { features: [feature('F-1', { spec_approval: APPROVAL })] }
  for (const hide of [() => write('feature_list.json', '{'), () => rmSync(join(shop, 'feature_list.json')), () => { write('feature_list.json', good); write('progress/work/f-1.json', '{') }]) {
    list(feature('F-1'))
    const id = await begin()
    hide()
    expect(await rust('end', { id })).toMatchObject({ added: null, moved: null })
    rmSync(join(common, 'smff/orders', id), { recursive: true }) // its record can go with the old ones
    rmSync(join(shop, 'progress'), { recursive: true, force: true })
    write('feature_list.json', good)
    expect(await left('F-1')).toBe('moved')
    await rust('end', { id: await begin() }) // the next order settles it
    expect([Object.keys(ledger().open), await left('F-1')]).toEqual([[], 'moved'])
    rmSync(join(common, 'smff'), { recursive: true })
  }
}, 60_000)

test('r12 with a ledger that cannot be read only what the person gives after counts', async () => {
  list(feature('F-1', { spec_approval: APPROVAL }), feature('F-2', { spec_approval: APPROVAL }))
  await rust('end', { id: await begin() })
  expect(await left('F-1')).toBeNull()
  for (const bad of ['{', JSON.stringify({ ...ledger(), person: { 'F-1': 'abc' } }), JSON.stringify({ ...ledger(), open: { x: { new: true, folders: { [shop]: { 'F-1': ['a'] } } } } })]) {
    write('.git/smff/orders/.approvals', bad)
    expect(await left('F-1')).toBe('moved')
    await rust('trust', { entry: entry('F-1') })
    await rust('end', { id: await begin() })
    expect([await left('F-1'), await left('F-2'), ledger().lost]).toEqual([null, 'moved', true])
  }
}, 60_000)

test('r12 a copy inside the folder is looked at too, and the outer order that writes is alone', async () => {
  await git('add', '-A'); await git('commit', '-qm', 'one'); await git('worktree', 'add', '-q', join(shop, 'side'))
  const side = join(shop, 'side'), id = await begin()
  write('feature_list.json', { features: [feature('F-1', { spec_approval: APPROVAL })] }, side)
  expect((await rust('end', { id })).moved.map((one) => [one.id, one.folder])).toEqual([['F-1', side]])
  expect([await left('F-1', side), await left('F-1')]).toEqual(['moved', null])

  for (const [one, two] of [[rust, other], [other, rust]]) {
    expect(await one('lock', { id, may: 'write' })).toBeNull()
    expect((await two('lock', { id, may: 'read' })).error).toContain(`already runs in ${shop}: ${id}`)
    expect((await two('lock', { id, may: 'read', root: side })).error).toContain('one folder is inside the other')
    await one('free')
    expect(await one('lock', { id, may: 'read' })).toBeNull()
    expect(await two('lock', { id, may: 'write', root: side })).toBeNull()
    await one('free'); await two('free')
  }
}, 30_000)
