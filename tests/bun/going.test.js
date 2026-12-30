// FEAT-025, T49 (R9, R10, R11, D10): a project of the version of before goes to this one, is cut, comes back by both doors and goes again.
// What an update does with each file is in update*.test.js; here is what is left for a person to work with. going.js has the project.
import { beforeAll, expect, test } from 'bun:test'
import { statSync } from 'node:fs'
import { join } from 'node:path'
import { MANIFEST } from './gates.js'
import { BACKUPS, INVENTORY, MINE, prepareGoing, project, THEIRS } from './going.js'
import { BOOT, build, close, FULL, ID, LIST, NAME, prepared, receive } from './story.js'
import { script } from './program.js'

const HOOK = '.githooks/pre-commit', LAUNCHER = '.agents/program/run.sh', CATALOGUE = '.agents/schemas/modules.json', RESTORE = 'update-restore'
let gone, was
beforeAll(async () => {
  await prepareGoing()
  await using at = await project()
  was = at.files()
  gone = (await at.plan()).actions.filter((one) => one.action === 'remove').map((one) => one.path)
}, 280_000)

/** The gates of before answer, and read what there is; the checks pass when the feature is closed. */
async function python(at, closed) {
  expect(at.read(BOOT)).toContain('python3')
  await at.run([BOOT, 'workflow-check'], at.real)
  if (!closed) return
  const said = await at.run(['./check.sh', ...FULL], at.real)
  expect(said.out).toContain('Workflow state, approvals, and evidence are consistent')
  expect(said.out).toContain('All checks passed')
}

test('r9 r11 it goes with a feature in progress, which is approved, merged and closed here; both doors take it back, and it goes again', async () => {
  await using at = await project()
  const [before, records] = [at.files(), at.files(THEIRS)], commits = await at.g('rev-list', '--all')
  expect(at.json(LIST).features.map((one) => one.status)).toEqual(['in_progress', 'done'])
  expect(await at.apply()).toMatchObject({ conflicts: ['docs/sdd.md'], notes: expect.arrayContaining([expect.stringContaining('no longer needs Python')]) })
  const after = at.files()
  expect([at.files(THEIRS), await at.g('rev-list', '--all')]).toEqual([records, commits])
  for (const [name, text] of Object.entries(MINE)) expect(at.read(name)).toBe(text)
  expect(Object.keys(after).filter((name) => name.endsWith('.py'))).toEqual([])
  await at.save('SMFF in Rust')
  await at.call([BOOT, 'workflow-check'])

  await at.g('switch', '-q', `feat/${NAME}`)
  await at.g('merge', '-q', '--ff-only', 'main')
  await build(at)
  await receive(at)
  await close(at)
  await at.call(['./check.sh', ...FULL])
  expect(at.json(LIST).features.map((one) => one.status)).toEqual(['done', 'done'])
  const [kept, tip] = [at.files(THEIRS), await at.head('main')]

  for (const door of [at.now, at.before]) {
    expect(JSON.parse((await door(RESTORE)).out).restored).toMatch(/^0\./)
    expect([at.files(THEIRS), await at.head('main')]).toEqual([kept, tip])
    const now = at.files(), smff = (files) => Object.fromEntries(Object.entries(files).filter(([name]) => !THEIRS.some((one) => name === one || name.startsWith(`${one}/`)) && !name.startsWith('.harness/')))
    expect(smff(now)).toEqual(smff(before))
    await python(at, true)
    await at.run([BOOT, 'workflow-validate', '--feature-id', ID, '--target', 'done'], at.real)
    await at.apply()
    expect(smff(at.files())).toEqual(smff(after))
    await at.call(['./check.sh', ...FULL])
    await at.call([BOOT, 'workflow-check'])
  }
}, 200_000)

/** Which of these files are no longer those of when this was called; `first` and `last`, of those that go, whether they are there. */
function places(at) {
  const names = { program: LAUNCHER, boot: BOOT, check: 'check.sh', hook: HOOK, inventory: INVENTORY, catalogue: CATALOGUE }
  const node = (name) => statSync(at.path(name), { throwIfNoEntry: false })?.ino, was = Object.entries(names).map(([key, name]) => [key, name, node(name)])
  return () => ({ ...Object.fromEntries(was.map(([key, name, had]) => [key, node(name) !== had])), first: at.has(gone[0]), last: at.has(gone.at(-1)), begun: at.stage() === 'started' })
}
/** Each gate refuses with 2 and says what to do, a hook of an agent bothers nobody, and nothing of the project changes. */
async function refuses(at) {
  const files = at.files(), head = await at.head(), id = ['--feature-id', ID]
  for (const words of [
    ['./check.sh'], [BOOT, 'project-checks'], [BOOT, 'verify'], [BOOT, 'integrate', `feat/${NAME}`], [BOOT, 'workflow-check'], [`./${HOOK}`],
    [BOOT, 'workflow-validate', ...id, '--target', 'done'], [BOOT, 'workflow-approve', ...id, '--reviewer', 'Ada', '--evidence-ref', 'x'], [BOOT, 'order', '--cli=claude', '--may=read'],
  ]) {
    const { out, err } = await at.call(words, { code: 2 })
    expect([words, out, err]).toEqual([words, '', expect.stringContaining(RESTORE)])
  }
  expect((await at.call([BOOT, 'on-edit', '--hook-input', '--reply-json'], { input: '{}' })).out).toBe('{}\n')
  expect([at.files(), await at.head()]).toEqual([files, head])
}
/** A project where this was killed at that moment. When it was late, another one. */
async function killed(undoing, when) {
  for (let turn = 0; turn < 15; turn++) {
    const at = await project()
    try {
      if (undoing) await at.apply()
      const words = undoing ? [RESTORE] : await at.applies(), order = await at.order(), now = places(at), is = () => { const one = now(); return one.begun && when(one) }
      if (await at.cut(words, is) && is()) return { at, order }
    } catch (error) { await at[Symbol.asyncDispose](); throw error }
    await at[Symbol.asyncDispose]()
  }
  throw new Error('it was never killed there')
}
/**
 * What a person does with one that was cut. `old`: what runs the commands is still, or again, that of before, whole and in Python. The Python
 * cannot stop an order that the program began, so then it is stopped from the checkout of this version.
 */
async function mends({ at, order }, undoing, old, door) {
  if (old) await python(at)
  else await refuses(at)
  expect((await at.now('update-plan', { code: null })).err).toContain(RESTORE)
  const from = undoing && old ? [join(prepared().from, BOOT), 'program', 'order', '--root', at.root] : [BOOT, 'order']
  await at.run([...from, `--stop=${order.id}`], old && !undoing ? at.real : {})
  expect(await order.ended).toMatchObject({ code: 1 })
  expect(at.json(`.git/smff/orders/${order.id}/order.json`)).toMatchObject({ result: 'stopped', why: 'signal' })
  await at[door](RESTORE)
  expect([at.files(), at.journals()]).toEqual([was, []])
  if (undoing) return python(at)
  await at.apply()
  await at.call([BOOT, 'workflow-check'])
}
/** All these moments, three at once. */
async function each(undoing, moments) {
  const next = async () => {
    for (let one; (one = moments.shift());) {
      const [name, old, when, door] = one, found = await killed(undoing, when)
      await using _ = found.at
      try { await mends(found, undoing, old, door) } catch (error) { throw new Error(name, { cause: error }) }
    }
  }
  await Promise.all([next(), next(), next()])
}

test('r10 d10 cut while it goes: each gate says the order that ends it, an order can be stopped, and either door leaves all as it was', () => each(false, [
  ['before the first file', true, (now) => !now.program && !now.boot, 'now'],
  ['before what runs the commands', true, (now) => now.program && !now.boot, 'before'],
  ['between two files', false, (now) => now.boot && now.check && !now.inventory, 'now'],
  ['before the catalogue', false, (now) => now.inventory && !now.catalogue, 'before'],
  ['among those that go', false, (now) => now.catalogue && !now.first && now.last, 'now'],
  ['before it is closed', false, (now) => !now.last, 'before'],
]), 200_000)

test('r10 d10 cut while it comes back: the same', () => each(true, [
  ['before the first file', false, (now) => !now.first, 'before'],
  ['between two files', false, (now) => now.last && now.catalogue && !now.inventory, 'now'],
  ['before what runs the commands', false, (now) => now.inventory && !now.boot, 'before'],
  ['before it is closed', true, (now) => now.boot && now.check && now.hook && now.program, 'now'],
]), 200_000)

test('r9 what cannot end does not begin: it writes nothing, says what to do, and the plan had said it', async () => {
  for (const [name, change, why, env = {}] of [
    ['the policy', (at) => at.write(MANIFEST, { ...at.json(MANIFEST), team_policy: { mode: 'x' } }), 'stay on this version, or take `team_policy` out'],
    ['an old Git', (at) => script(join(at.base, 'old/git'), `case " $* " in *" --version "*) echo git version 2.37.1; exit;; esac\nexec '${Bun.which('git')}' "$@"`), 'SMFF needs Git 2.38 or later', { old: true }],
    ['a changed one', (at) => at.write('hooks/run-hooks.sh', `${at.read('hooks/run-hooks.sh')}# ours\n`, 0o755), /hooks\/run-hooks\.sh \(changed locally\).*update-accept .*hooks\/run-hooks\.sh/],
    ['a changed one that goes', (at) => at.write('.agents/lib/verify.py', '# ours\n'), /verify\.py .*update-keep .*verify\.py/],
    ['a kept one', (at) => at.before('update-keep', CATALOGUE), /modules\.json \(kept as the project's\).*update-accept .*modules\.json/],
  ]) {
    await using at = await project()
    await change(at)
    const more = env.old ? { PATH: `${at.base}/old:${at.env.PATH}` } : {}, files = at.files(), said = JSON.parse((await at.now('update-plan', '--release', prepared().made, '--render', '--json', more)).out)
    expect([name, said.notes.filter((note) => note.includes('will refuse'))]).toEqual([name, [expect.stringMatching(why)]])
    const { out, err } = await at.now('update-apply', '--release', prepared().made, '--render', '--plan', said.plan_digest, { ...more, code: 1 })
    expect([name, out, err]).toEqual([name, '', expect.stringMatching(why)])
    expect([name, at.files(), at.has(BACKUPS)]).toEqual([name, files, false])
  }
  // Without the program of this version not even its checkout answers.
  await using at = await project()
  const files = at.files()
  for (const words of [['update-plan'], ['update-apply', '--plan', 'x']]) expect(await at.now(...words, { code: 2, SMFF_PROGRAMS: join(at.base, 'none') })).toMatchObject({ out: '', err: expect.stringContaining(`./rs/build.sh ${at.source}`) })
  expect(at.files()).toEqual(files)
}, 120_000)

test('r9 the plan names what of the project calls something that goes', async () => {
  await using at = await project()
  at.write('.github/workflows/ci.yml', 'run: python3 .githooks/pre-commit\n')
  at.write('hooks/theirs.sh', 'python3 .agents/lib/spec_paths.py "$FEATURE_NAME"\n')
  at.write('steering/ours.md', 'Run ./.agents/bootstrap.sh workflow-claim first.\n')
  const manifest = at.json(MANIFEST)
  at.write(MANIFEST, { ...manifest, quality_checks: [...manifest.quality_checks, { id: 'theirs', command: ['python3', '.agents/lib/verify.py'] }] })
  const notes = (await at.plan()).notes.join('\n')
  for (const one of [/ci\.yml \(a workflow.*pre-commit/, /hooks\/theirs\.sh \(a hook.*spec_paths\.py/, /steering\/ours\.md \(instructions.*workflow-claim/, /the check 'theirs'.*verify\.py/]) expect(notes).toMatch(one)
})

test('d a check.sh and a pre-commit of their own stay until they say yes; then they are beside, their checks run, and going back returns them', async () => {
  await using at = await project()
  const own = { 'check.sh': '#!/bin/bash\necho theirs >> theirs.log\n', [HOOK]: '#!/bin/sh\necho ours >> theirs.log\n' }
  for (const [name, text] of Object.entries(own)) at.write(name, text, 0o755)
  const files = at.files(), no = await at.plan()
  expect(await at.now('update-apply', '--release', prepared().made, '--render', '--plan', no.plan_digest, { code: 1 })).toMatchObject({ out: '', err: expect.stringMatching(/check\.sh.*update-accept .*check\.sh/) })
  expect(at.files()).toEqual(files)

  await at.now('update-accept', ...Object.keys(own), '--release', prepared().made)
  for (const [name, text] of Object.entries(own)) expect(at.read(name)).toBe(text)
  await at.apply()
  for (const [name, text] of Object.entries(own)) expect([at.read(name) === text, at.read(`${name}.yours`), statSync(at.path(`${name}.yours`)).mode & 0o777]).toEqual([false, text, 0o755])
  const manifest = at.json(MANIFEST)
  at.write(MANIFEST, { ...manifest, quality_checks: [...manifest.quality_checks, { id: 'theirs', command: ['bash', 'check.sh.yours'] }] })
  at.write('sail.txt', 'wind\n')
  expect((await at.call(['./check.sh'])).out).toMatch(/\[PASS\] theirs/)
  expect(at.read('theirs.log')).toBe('theirs\n')
  // One step each time, until it is the update; then what was accepted before it.
  const steps = []
  while (at.journals().length) steps.push(JSON.parse((await at.before(RESTORE)).out).restored)
  expect(steps).toEqual([expect.stringMatching(/^0\./), expect.stringMatching(/^accept-/)])
  for (const [name, text] of Object.entries(own)) expect([at.read(name), at.has(`${name}.yours`)]).toEqual([text, false])
}, 60_000)
