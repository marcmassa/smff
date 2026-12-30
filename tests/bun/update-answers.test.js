// FEAT-025, phase 24: what the person decides on a file (`update-keep`, `update-accept`), `--modules` and `update-adopt` in Rust. A
// decision is only of the files that they name, is remembered and can be undone; what runs the commands changes whole or not at all.
import { beforeAll, expect, test } from 'bun:test'
import { existsSync, rmSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { change, put, read } from './setup.js'
import { BACKUPS, INVENTORY, copy, left, older, place, plan, prepare, program, programs, smff, store, sum, whole } from './update.js'

const CATALOGUE = '.agents/schemas/modules.json', MANIFEST = '.agents/agentic.json', FIX = '.agents/commands/fix.md'
let old, env

prepare()
beforeAll(async () => {
  env = store()
  old = older()
  programs((await plan(old, whole, env)).notes)
}, 60_000)

const project = async (from = old) => { const root = join(place, `a${Math.random()}`); await Bun.$`cp -RPp ${from} ${root}`; return root }
const said = async (command, root, ...more) => { const ran = await smff(command, [root, ...more], env); expect([ran.code, ran.err]).toEqual([0, '']); return JSON.parse(ran.out) }
const stops = async (command, root, code, why, ...more) => {
  const before = await files(root)
  expect(await smff(command, [root, ...more], env)).toMatchObject({ code, out: '', err: expect.stringContaining(why) })
  expect(await files(root)).toBe(before)
}
const RELEASE = () => ['--release', whole]
const planned = (root, ...more) => said('update-plan', root, '--json', ...RELEASE(), ...more)
const applied = async (root, ...more) => said('update-apply', root, '--plan', (await planned(root, ...more)).plan_digest, ...RELEASE(), ...more)
const files = async (root) => (await Bun.$`cd ${root} && find . -path ./.harness/backups -prune -o -type f -exec shasum {} + | sort -k2`.text())
const line = (root, name) => JSON.parse(read(root, INVENTORY)).files[name]

test('r9 the files that run the commands change together: one that is accepted waits for the rest, and undoing gives all back', async () => {
  const root = await project()
  put(root, 'check.sh', 'my check')
  put(root, CATALOGUE, 'my catalogue')
  rmSync(join(root, '.agents/bootstrap.sh'))
  const before = await files(root)
  const one = await said('update-accept', root, 'check.sh', ...RELEASE(), '--current', sum('my check'))
  expect(one).toMatchObject({ accepted: ['check.sh'], notes: expect.arrayContaining([expect.stringContaining('not changed yet'), expect.stringMatching(/will refuse this.*bootstrap\.sh.*modules\.json/)]) })
  expect([read(root, 'check.sh'), line(root, 'check.sh')]).toEqual(['my check', { accepted: sum('my check'), ownership: 'framework', sha256: null }])
  await stops('update-apply', root, 1, 'change together or not at all', '--plan', (await planned(root)).plan_digest, ...RELEASE())

  const rest = await said('update-accept', root, '.agents/bootstrap.sh', CATALOGUE, ...RELEASE()), ready = await planned(root)
  expect([existsSync(join(root, '.agents/bootstrap.sh')), rest.notes.join('\n')]).toEqual([false, expect.stringContaining(ready.plan_digest)])
  expect(rest.notes.join()).not.toContain('will refuse')
  // One that changes again after it was accepted is not replaced.
  const again = await project(root)
  put(again, 'check.sh', 'my check of later')
  await stops('update-apply', again, 1, 'changed after it was accepted', '--plan', (await planned(again)).plan_digest, ...RELEASE())

  await said('update-apply', root, '--plan', ready.plan_digest, ...RELEASE())
  for (const name of ['check.sh', CATALOGUE, '.agents/bootstrap.sh']) expect([read(root, name), line(root, name).sha256]).toEqual([read(whole, name), sum(read(whole, name))])
  for (let n = 0; n < 3; n++) await said('update-restore', root)
  expect(await files(root)).toBe(before)
}, 60_000)

test('r9 c1 a changed file that goes stops the update until the person says; kept, it stays theirs through this update and the next', async () => {
  const root = await project()
  left(root, '.agents/lib/gone.py', 'as it was')
  put(root, '.agents/lib/gone.py', 'my python')
  await stops('update-apply', root, 1, 'update-keep', '--plan', (await planned(root)).plan_digest, ...RELEASE())
  await stops('update-accept', root, 1, 'update-keep', '.agents/lib/gone.py', ...RELEASE())
  expect(await said('update-keep', root, '.agents/lib/gone.py')).toEqual({ project_owned: ['.agents/lib/gone.py'] })
  await applied(root)
  expect([read(root, '.agents/lib/gone.py'), read(root, 'check.sh')]).toEqual(['my python', read(whole, 'check.sh')])
  expect((await planned(root)).actions.find((one) => one.path === '.agents/lib/gone.py').action).toBe('keep')
}, 60_000)

test('c1 c2 c7 a decision is of a file that is named, as it was shown, and never through a link', async () => {
  const root = await project()
  await stops('update-keep', root, 1, 'not in the inventory', 'docs/panel.md', 'mine/a')
  await stops('update-keep', root, 1, 'at least one')
  await stops('update-accept', root, 3, 'no longer as it was shown', 'docs/panel.md', '--current', 'absent', ...RELEASE())
  await stops('update-accept', root, 1, 'for one file', 'docs/panel.md', 'docs/create.md', '--current', 'absent', ...RELEASE())
  await stops('update-accept', root, 1, 'not a conflict', 'AGENTS.md', ...RELEASE())
  expect((await said('update-keep', root, 'check.sh')).notes.join()).toContain('update-accept')
  await stops('update-apply', root, 1, "kept as the project's", '--plan', (await planned(root)).plan_digest, ...RELEASE())
  put(place, 'outside', 'of another')
  rmSync(join(root, 'docs/panel.md'))
  symlinkSync(join(place, 'outside'), join(root, 'docs/panel.md'))
  await stops('update-accept', root, 1, 'symlink in path', 'docs/panel.md', ...RELEASE())
  expect(read(place, 'outside')).toBe('of another')
}, 60_000)

test('c1 c9 a module that leaves takes only what nobody changed, a setting that needs it stops it, and undoing brings it back', async () => {
  const root = await project()
  put(root, FIX, `${read(root, FIX)}mine`)
  put(root, MANIFEST, read(root, MANIFEST).replace('"version": 1,', '"version":   1, "mine": "\\u00e9 é",'))
  const before = await files(root), text = read(root, MANIFEST), shown = await planned(root, '--modules', 'insight')
  expect([shown.modules.list, shown.modules.come, shown.modules.leave.includes('factory'), shown.modules.commands.take]).toEqual([['insight'], [], true, ['fix']])
  expect(shown.actions.find((one) => one.path === FIX)).toMatchObject({ action: 'conflict', reason: 'module factory not selected' })
  await applied(root, '--modules', 'insight')
  const now = JSON.parse(read(root, MANIFEST))
  expect([now.modules, now.commands.some((one) => one.name === 'fix'), read(root, FIX).endsWith('mine'), existsSync(join(root, '.agents/lib/verify.py'))]).toEqual([['insight'], false, true, false])
  expect(read(root, MANIFEST)).toStartWith(text.slice(0, text.indexOf('"commands"')))
  await said('update-restore', root)
  expect(await files(root)).toBe(before)
  // A project from before there were modules has no catalogue: they leave it all the same.
  rmSync(join(root, CATALOGUE))
  expect((await planned(root, '--modules', 'insight')).modules.leave).toEqual(shown.modules.leave)
  change(root, (m) => { m.verification = { require_full_before_done: true } })
  await stops('update-plan', root, 1, "needs the module 'factory', which would leave", '--modules', 'none', ...RELEASE())
  await stops('update-plan', root, 1, "names no module with 'nope'", '--modules', 'nope', ...RELEASE())
}, 60_000)

test('c1 a project of 0.9.0 without an inventory is adopted once, and what nobody knows is asked', async () => {
  const root = await project()
  rmSync(join(root, '.harness'), { recursive: true })
  await stops('update-plan', root, 1, 'update-adopt', ...RELEASE())
  const adopted = await said('update-adopt', root, ...RELEASE()), found = JSON.parse(read(root, INVENTORY))
  expect(adopted).toMatchObject({ created: INVENTORY, framework_version: 'legacy', uncertain: 6, notes: [expect.stringMatching(/nobody knows.*check\.sh.*docs\/panel\.md/)] })
  expect([found.files['docs/panel.md'].sha256, found.files['docs/orders.md'].sha256, found.adopted.matched]).toEqual([null, sum(read(whole, 'docs/orders.md')), adopted.matched])
  await stops('update-adopt', root, 1, 'already', ...RELEASE())
  await stops('update-apply', root, 1, 'uncertain baseline', '--plan', (await planned(root)).plan_digest, ...RELEASE())
  await said('update-keep', root, 'docs/panel.md')
  await said('update-accept', root, 'check.sh', '.agents/bootstrap.sh', CATALOGUE, '.agents/program/source', 'docs/sdd.md', ...RELEASE())
  await applied(root)
  expect([read(root, 'docs/panel.md'), read(root, 'check.sh')]).toEqual(['mine', read(whole, 'check.sh')])

  const other = join(place, 'other')
  put(other, 'README.md', 'mine')
  await stops('update-adopt', other, 1, 'is SMFF installed here', ...RELEASE())
  expect(existsSync(join(other, '.harness'))).toBe(false)
  expect(existsSync(join(root, BACKUPS))).toBe(true)
}, 60_000)

test('r6 keep and accept take the files after --, and no option is read there', async () => {
  const root = await project()
  expect(await said('update-keep', root, '--', 'docs/orders.md')).toMatchObject({ project_owned: ['docs/orders.md'] })
  await said('update-accept', root, ...RELEASE(), '--', 'docs/panel.md')
  await stops('update-keep', root, 1, '--json is not in the inventory', '--', '--json')
})
