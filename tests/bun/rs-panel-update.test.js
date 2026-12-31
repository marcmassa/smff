// FEAT-025, phase 43: a project is updated from the panel by the plan that was read, and undone. The checkout is a copy with a main line of its own.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { cpSync, appendFileSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { digest } from './program.js'
import { SMFF, begin, end, git, open, person, program } from './rs-panel.js'

const INVENTORY = '.harness/installed.json', SCENARIOS = 'docs/team-policy/scenarios.json'

beforeAll(begin, 280_000)
afterAll(end)

test('r3 an update applies the plan that was read, and nothing when the project, the file or the release is another', async () => {
  const who = person('update'), { shop, env } = who, checkout = join(who.home, 'checkout'), project = join(who.home, 'code/older')
  const run = (...words) => {
    const ran = Bun.spawnSync(words, { env, cwd: who.home })
    if (ran.exitCode) throw new Error(`${ran.stdout}${ran.stderr}`)
  }
  run('git', 'clone', '-q', '--no-hardlinks', SMFF, checkout)
  cpSync(join(SMFF, '.agents/program/source'), join(checkout, '.agents/program/source'))
  git(who, checkout, 'checkout', '-qB', 'main')
  for (const name of git(who, checkout, 'remote').split('\n')) git(who, checkout, 'remote', 'remove', name)
  run('bash', join(checkout, '.agents/bootstrap.sh'), 'export', project)
  writeFileSync(join(project, 'feature_list.json'), '{"features": [{"id": "F-1", "name": "sample", "status": "pending"}]}')
  git(who, project, 'init', '-qb', 'main')
  git(who, project, 'add', '-A')
  git(who, project, 'commit', '-qm', 'one')
  const DOC = 'docs/sdd.md', read = () => readFileSync(join(project, DOC), 'utf8'), old = read()
  const release = (said) => {
    appendFileSync(join(checkout, DOC), said)
    git(who, checkout, 'commit', '-qam', said.trim())
  }
  release('\nsecond\n')

  mkdirSync(dirname(who.kept), { recursive: true })
  writeFileSync(who.kept, JSON.stringify({ version: 1, projects: [checkout, project] }))
  // The program is in the store and starts in the checkout, as from its launcher.
  const { send, act, yes, ended } = await open({ env, home: checkout, shop: checkout }, undefined, join(env.SMFF_PROGRAMS, digest(readFileSync(program))))
  const look = async (what) => (await send(`/${what}?project=${encodeURIComponent(project)}`)).said
  // What the main line never had is of a newer one, but for what only an export wrote.
  const record = readFileSync(join(project, INVENTORY), 'utf8')
  const installed = (name) => {
    const said = JSON.parse(readFileSync(join(project, INVENTORY), 'utf8'))
    mkdirSync(dirname(join(project, name)), { recursive: true })
    writeFileSync(join(project, name), name)
    said.files[name] = { ownership: 'framework', sha256: digest(name) }
    writeFileSync(join(project, INVENTORY), JSON.stringify(said))
  }
  installed('docs/later.md')
  expect(await look('plan')).toMatchObject({ why: 'ahead', plan: null })
  rmSync(join(project, 'docs/later.md'))
  writeFileSync(join(project, INVENTORY), record)
  installed(SCENARIOS)
  const plan = await look('plan')
  expect(plan.files.gone.map((one) => one.path)).toEqual([SCENARIOS])
  expect(plan).toMatchObject({ why: null, files: { change: [{ path: DOC }], different: [] } })
  expect(plan.plan).toMatch(/^[0-9a-f]{64}$/)
  const update = (from) => act('update', project, { release: from.release, plan: from.plan })
  expect((await act('update', project, { release: plan.release, plan: 'a'.repeat(64) })).said).toEqual({ why: 'name' })
  expect((await act('update', project, { release: dirname(plan.release), plan: plan.plan })).said).toEqual({ why: 'name' })
  expect((await act('undo', project, { update: 'x', through: 'x' })).said).toEqual({ why: 'name' })

  // Somebody edits the file after it was read.
  let code = (await update(plan)).said.code
  appendFileSync(join(project, DOC), 'mine\n')
  await yes(code)
  expect(await ended(code)).toMatchObject({ state: 'refused', why: 'changed' })
  expect(read()).toBe(`${old}mine\n`)
  git(who, project, 'checkout', '-q', DOC)

  // The main line goes on after it was read.
  code = (await update(await look('plan'))).said.code
  release('third\n')
  await yes(code)
  expect(await ended(code)).toMatchObject({ state: 'refused', why: 'moved' })
  expect(read()).toBe(old)

  const now = await look('plan')
  const shown = (await update(now)).said
  expect(shown).toMatchObject({ runs: true, minutes: 15 })
  expect(shown.command).toEndWith(`update-apply ${project} --release=${now.release} --plan=${now.plan} --render`)
  await yes(shown.code)
  expect((await ended(shown.code)).state).toBe('pass')
  expect(read()).toBe(`${old}\nsecond\nthird\n`)

  const { last } = await look('update')
  const undo = (await act('undo', project, { update: last.id, through: last.through })).said
  expect(undo.runs).toBe(false)
  await yes(undo.code)
  expect((await ended(undo.code)).state).toBe('pass')
  expect(read()).toBe(old)
}, 170_000)
