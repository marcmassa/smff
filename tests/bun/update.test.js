// FEAT-025, phase 21: `export` and `update-plan` in Rust, by the contract update.md. An export replaces nothing, a plan writes nothing,
// and what a person changed is told apart from what SMFF left.
import { expect, test } from 'bun:test'
import { chmodSync, existsSync, mkdirSync, readdirSync, rmSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { ROOT } from './git.js'
import { all, change, put, read } from './setup.js'
import { INVENTORY, LIB, copy, empty, left, place, plan, prepare, program, programs, record, refused, smff, store, sum, whole, without } from './update.js'

prepare()

test('c8 an export keeps the README, adds to .gitignore, and with anything else in the way writes nothing', async () => {
  const dest = join(place, 'theirs')
  put(dest, 'README.md', 'mine')
  put(dest, '.gitignore', 'dist/\nmine')
  put(dest, 'check.sh', 'mine')
  symlinkSync(empty, join(dest, 'docs'))
  mkdirSync(join(dest, 'AGENTS.md'))
  const before = all(dest), said = await smff('export', [dest])
  expect(said.code).toBe(1)
  for (const one of ['  check.sh\n', 'docs (a link or a file where a folder goes)', 'AGENTS.md (a folder where a file goes)', 'nothing was written']) expect(said.err).toContain(one)
  expect([all(dest), readdirSync(empty)]).toEqual([before, []])

  for (const name of ['check.sh', 'docs', 'AGENTS.md']) rmSync(join(dest, name), { recursive: true })
  expect(await smff('export', [dest])).toMatchObject({ code: 0, out: expect.stringContaining('Kept as it was: README.md') })
  expect([read(dest, 'README.md'), read(dest, '.gitignore').startsWith('dist/\nmine\n')]).toEqual(['mine', true])
  expect(read(dest, '.gitignore').match(/^dist\/$/gm)).toHaveLength(1)
  record(dest, (files) => expect([files['README.md'], files['.gitignore'], files['check.sh'].ownership]).toEqual([undefined, undefined, 'framework']))
  expect(await smff('export', [join(ROOT, 'docs/new')])).toMatchObject({ code: 1, err: expect.stringContaining('inside the source') })
})

test('c8 an export that is stopped leaves all of it, or nothing', async () => {
  const dest = join(place, 'stopped')
  let stopped = 0
  for (let n = 0; n < 6; n++) {
    put(dest, 'mine/a', 'mine')
    const before = all(dest)
    const said = await smff('export', [dest], {}, async (ran) => {
      while (ran.exitCode === null && !existsSync(join(dest, '.agents/lib'))) await Bun.sleep(1)
      ran.kill('SIGTERM')
    })
    if (said.code) {
      stopped++
      expect([said.code, all(dest)]).toEqual([1, before])
    } else expect(existsSync(join(dest, INVENTORY))).toBe(true)
    rmSync(dest, { recursive: true })
  }
  expect(stopped).toBeGreaterThan(0)
})

test('c1 c2 a plan tells apart what was changed, is not of SMFF or is a link, and writes nothing', async () => {
  const root = copy(), same = (name) => read(root, name)
  left(root, 'docs/sdd.md', 'the one of before')
  left(root, 'docs/gone.md', 'as it was')
  left(root, 'docs/gone-edited.md', 'as it was')
  put(root, 'docs/gone-edited.md', 'mine')
  left(root, 'docs/gone-before.md', 'as it was')
  rmSync(join(root, 'docs/gone-before.md'))
  put(root, 'docs/panel.md', `${same('docs/panel.md')}mine`)
  rmSync(join(root, 'docs/orders.md'))
  record(root, (files) => {
    delete files['docs/create.md']
    delete files['docs/changes.md']
    files['docs/factory.md'].sha256 = null
    files['docs/telemetry.md'].ownership = 'seed'
  })
  put(root, 'docs/create.md', 'a file of theirs')
  rmSync(join(root, 'docs/changes.md'))
  put(root, 'docs/factory.md', 'who knows')
  rmSync(join(root, 'docs/maintenance.md'))
  symlinkSync('/etc/hosts', join(root, 'docs/maintenance.md'))
  put(root, 'steering/mine.md', 'mine')
  const before = all(root), found = await plan(root)
  for (const [name, act, reason] of [
    ['docs/sdd.md', 'replace', 'unchanged since install'], ['docs/gone.md', 'remove', 'no longer shipped'], ['docs/changes.md', 'add', 'new file'],
    ['docs/gone-edited.md', 'conflict', 'no longer shipped, but changed locally'], ['docs/panel.md', 'conflict', 'changed locally'],
    ['docs/orders.md', 'conflict', 'deleted locally'], ['docs/create.md', 'conflict', 'a file of the project occupies this path'],
    ['docs/factory.md', 'conflict', 'uncertain baseline (legacy adoption)'], ['docs/maintenance.md', 'conflict', 'symlink in path'],
    ['docs/telemetry.md', 'keep', 'project-owned or starter file'], ['docs/gone-before.md', 'forget', 'already absent'],
  ]) expect(found.of(name)).toMatchObject({ action: act, reason })
  expect(found.of('steering/mine.md')).toBeUndefined()
  expect(all(root)).toEqual(before)
}, 60_000)

test('c2 what cannot be known stops the plan', async () => {
  const root = copy(), page = join(root, 'docs/sdd.md')
  chmodSync(page, 0)
  await refused(root, 'docs/sdd.md')
  chmodSync(page, 0o644)
  put(root, '.harness/backups/0.9.0-aaa/journal.json', '{"state": "start')
  await refused(root, 'cannot be used')
  put(root, '.harness/backups/0.9.0-aaa/journal.json', '{"state": "started", "actions": []}')
  await refused(root, 'update-restore')
  put(root, '.harness/backups/0.9.0-aaa/journal.json', '{"state": "complete", "actions": []}')
  await plan(root)
  record(root, (_files, said) => { said.framework_version = '0.8.0' })
  await refused(root, 'older than the supported minimum')
  rmSync(join(root, INVENTORY))
  await refused(root, 'update-adopt')
  const changed = copy()
  put(changed, 'docs/sdd.md', 'changed after its export')
  await refused(copy(), 'docs/sdd.md of the release is not what it lists', '--release', changed)
}, 30_000)

test('c1 a module that the project leaves out goes, and one that was retired does not stop its list', async () => {
  const root = copy()
  change(root, (m) => { m.modules = ['insight', 'old']; m.telemetry = true; m.quality_checks = [{ id: 'own', command: ['./.agents/bootstrap.sh', 'order'] }] })
  put(root, 'docs/panel.md', 'mine')
  await refused(root, "'old'")
  const catalogue = JSON.parse(read(root, '.agents/schemas/modules.json'))
  catalogue.modules.old = { purpose: 'x', paths: [], settings: [], commands: [] }
  left(root, '.agents/schemas/modules.json', JSON.stringify(catalogue))
  const found = await plan(root)
  expect(found.of('docs/orders.md')).toMatchObject({ action: 'remove', reason: 'module orders not selected' })
  expect(found.of('docs/panel.md')).toMatchObject({ action: 'conflict', reason: 'module panel not selected' })
  for (const one of ["the module 'old'", "the module 'orders' leaves", "the check 'own' uses the module 'orders'"]) expect(found.notes).toContain(one)
})

test('r9 r18 a plan names what of the project calls something that goes, and what the person will notice', async () => {
  const root = copy()
  for (const name of ['inventory.py', 'spec_paths.py', 'help.txt']) left(root, `${LIB}/${name}`, 'of the version of before')
  put(root, 'hooks/theirs.sh', 'python3 .agents/lib/spec_paths.py x\n')
  put(root, 'hooks/any.sh', './.agents/bootstrap.sh "$1"\n')
  put(root, 'hooks/fine.sh', './.agents/bootstrap.sh project-checks; cat .agents/lib/spec_paths.pyc\n')
  put(root, '.github/workflows/ci.yml', 'run: python3 .agents/lib/inventory.py\n')
  symlinkSync('/etc/hosts', join(root, 'hooks/link.sh'))
  change(root, (m) => { m.quality_checks = [{ id: 'lint', command: ['./.agents/bootstrap.sh', 'workflow-claim'] }] })
  const { notes } = await plan(root)
  for (const one of [
    /hooks\/theirs\.sh .* calls \.agents\/lib\/spec_paths\.py.*specs\/\$FEATURE_ID-\$FEATURE_NAME/, /hooks\/any\.sh .*nobody knows/, /ci\.yml \(a workflow.*inventory\.py/,
    /the check 'lint' uses bootstrap\.sh workflow-claim/, /nobody knows whether these .*hooks\/link\.sh/,
  ]) expect(notes).toMatch(one)
  expect(notes).not.toContain('fine.sh')
  const noticed = notes.split('\n').filter((line) => line.startsWith('note: with this version, '))
  expect(noticed.length).toBeGreaterThan(5)
  expect(noticed.length).toBeLessThanOrEqual(10)
  expect((await plan(copy())).notes).not.toContain('with this version')
})

test('r9 a plan says what stops the update: the program, the policy, Git and the files that change together', async () => {
  const root = copy(), asks = store()
  const refusals = async (env = {}, release) => (await plan(root, release, { ...asks, ...env })).notes.split('\n').filter((line) => line.includes('will refuse'))
  expect(await refusals()).toEqual([expect.stringContaining('does not have the program of this version')])
  programs((await refusals())[0])
  expect(await refusals()).toEqual([])

  const old = join(place, 'old-git')
  put(old, 'git', '#!/bin/sh\necho git version 2.37.9\n')
  chmodSync(join(old, 'git'), 0o755)
  // Its own release: this Git cannot say what the checkout has.
  expect(await refusals({ PATH: `${old}:${process.env.PATH}` }, whole)).toEqual([expect.stringContaining('2.38 or later, and here it says: git version 2.37.9')])

  change(root, (m) => { m.team_policy = { mode: 'x' } })
  expect(await refusals()).toEqual([expect.stringContaining('`team` was retired')])
  change(root, (m) => { delete m.team_policy })

  // Changed by the person: it stops only an update that changes it too.
  put(root, 'check.sh', 'mine')
  expect(await refusals()).toEqual([])
  record(root, (files) => { files['check.sh'].sha256 = sum('before'); files['hooks/run-hooks.sh'] = { ownership: 'seed', sha256: sum('before') } })
  put(root, 'hooks/run-hooks.sh', 'kept')
  left(root, `${LIB}/gone.py`, 'x')
  put(root, `${LIB}/gone.py`, 'mine')
  const [why, more] = await refusals()
  expect(more).toBeUndefined()
  expect(why).toMatch(/update-accept \S+ check\.sh hooks\/run-hooks\.sh.*update-keep \S+ \.agents\/lib\/gone\.py/)
  // An earlier update left that one behind: this one does not change it.
  record(root, (files, said) => { said.unshipped = [`${LIB}/gone.py`]; files['check.sh'].sha256 = sum('mine'); delete files['hooks/run-hooks.sh'] })
  put(root, 'hooks/run-hooks.sh', read(whole, 'hooks/run-hooks.sh'))
  expect(await refusals()).toEqual([])
}, 60_000)
