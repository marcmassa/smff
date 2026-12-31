// FEAT-025, phase 31: next-phase and phase-brief by the contract briefs.md. R7: a check that fails or gives no answer gives no phase.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { chmodSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { build } from './built.js'
import { runner } from './gates.js'
import { ROOT, run } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'phases-'))), whole = join(place, 'whole')
let program, copies = 0
const put = (root, name, said) => { mkdirSync(dirname(join(root, name)), { recursive: true }); writeFileSync(join(root, name), typeof said === 'string' ? said : JSON.stringify(said)) }
const read = (root, name) => readFileSync(join(root, name), 'utf8')
const settings = (root, more) => put(root, '.agents/agentic.json', { ...JSON.parse(read(root, '.agents/agentic.json')), ...more })
const WORK = { id: 'F-1', name: 'work', status: 'in_progress', agent: 'implementer' }
const TASKS = 'specs/F-1-work/tasks.md'
const tick = (root, ...ids) => put(root, TASKS, ids.reduce((text, id) => text.replace(`[ ] **${id}**`, `[x] **${id}**`), read(root, TASKS)))
/** The checks of the end of a phase, each a script; every run is written in `ran`. */
const checks = (root, scripts, more = {}) => settings(root, { quality_checks: Object.entries(scripts).map(([id, said]) => ({ id, when: ['phase'], cache: false, required: true, command: ['bash', '-c', `echo ${id} >> ran; ${said}`], ...more })) })

beforeAll(async () => {
  program = build()
  const made = await run(ROOT, program, 'export', '--root', ROOT, whole)
  if (made.code) throw new Error(made.err)
  put(whole, 'feature_list.json', { features: [WORK, { id: 'F-2', name: 'stop', status: 'blocked' }] })
  put(whole, TASKS, '## Phase 1 — One\n- [x] **T1** — Done _(R1)_\n\n## Phase 2 — Two (light)\n- [ ] **T2** — Build it _(R1, R3)_\n- [ ] **T3** — Run `./check.sh`\n\n## Closure\n- [ ] **T4** — Hand it over\n')
  put(whole, 'specs/F-1-work/requirements.md', `### R1 — One\nIt SHALL work.\n### R2 — Two\n${'x'.repeat(20)}\n`)
  put(whole, 'specs/F-1-work/design.md', '# Design\n## Affected Files\n- `src/a.rs`\n## Other\nno\n')
  put(whole, 'progress/impl_work.md', '# Log\n\n## Phase 1 — One\n- R1 → a test\n\n## Other\nno\n')
  settings(whole, { steering: [{ name: 'c', file: 'steering/c.md' }], quality_checks: [], hooks: [] })
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))

function project() {
  const root = join(place, `p${copies++}`)
  cpSync(whole, root, { recursive: true })
  return root
}
const ask = (root, name, ...more) => run(root, program, name, '--root', root, ...more)
const step = async (root, ...more) => {
  const { code, out, err } = await ask(root, 'next-phase', '--json', ...more)
  if (code) throw new Error(`${code} ${err}`)
  return JSON.parse(out)
}

test('r3 the loop goes from phase to phase, and its JSON is the one that the workflow reads', async () => {
  const root = project(), base = { feature: 'F-1', name: 'work', agent: 'implementer', phases: 3, workdir: root, advice: [] }
  checks(root, { unit: 'exit 0' })
  const build = await step(root)
  expect(build).toEqual({ ...base, state: 'build', phase: 2, title: 'Phase 2 — Two (light)', light: true, open_tasks: ['T2'], brief: expect.stringContaining('# Phase brief — F-1 work — phase 2/3: Phase 2 — Two (light)\n') })
  expect((await ask(root, 'next-phase')).out).toBe(`next: build phase 2/3: Phase 2 — Two (light) (open: T2)\n\n${build.brief}\n`)
  expect(read(root, 'ran')).toBe('unit\nunit\n')
  tick(root, 'T2')
  expect(await step(root)).toEqual({ ...base, state: 'done', closure: ['T3', 'T4'] })
  checks(root, { unit: 'echo it broke; exit 3', other: 'exit 0' })
  expect(await step(root, '--no-brief')).toEqual({ ...base, state: 'fix', phase: 2, title: 'Phase 2 — Two (light)', findings: expect.arrayContaining(['it broke']), failed_checks: ['unit'] })
  expect((await step(root, '--no-checks')).state).toBe('done')
  put(root, TASKS, read(root, TASKS).replaceAll('[x]', '[ ]'))
  rmSync(join(root, 'ran'))
  expect(await step(root)).toMatchObject({ state: 'build', phase: 1 })
  expect(existsSync(join(root, 'ran'))).toBe(false)
}, 60_000)

for (const plan of [false, true]) {
  test(`r7 a check that fails, is killed or is out of time gives no next phase${plan ? ', with a plan' : ''}`, async () => {
    const root = project()
    settings(root, { check_plan: { enabled: plan } })
    for (const [said, more] of [['exit 1'], ['kill -9 $$'], ['kill -TERM $$'], ['sleep 30', { timeout_seconds: 1 }], ['no-such-tool-here']]) {
      checks(root, { unit: said }, more)
      const found = await step(root)
      expect([said, found.state, found.phase, found.failed_checks]).toEqual([said, 'fix', 1, ['unit']])
      expect(found.findings.length).toBeGreaterThan(0)
      expect(found.brief).toContain('do not start the next phase')
    }
  }, 90_000)
}

test('r7 what could not be asked is an error or a fix, and never a phase; a stop is told as one', async () => {
  const root = project()
  checks(root, { unit: 'exit 0' }, { timeout_seconds: 'soon' })
  expect(await ask(root, 'next-phase')).toMatchObject({ code: 1, out: '', err: expect.stringContaining('[FAIL] next-phase: ') })
  settings(root, { check_plan: { enabled: true } })
  expect((await step(root)).state).toBe('fix')
  settings(root, { check_plan: { enabled: false } })
  checks(root, { unit: 'sleep 30' })
  rmSync(join(root, 'ran'), { force: true })
  const ran = Bun.spawn([program, 'next-phase', '--root', root], { stdin: 'ignore', stdout: 'pipe', stderr: 'pipe' })
  while (!existsSync(join(root, 'ran'))) await Bun.sleep(20)
  ran.kill('SIGTERM')
  expect([await ran.exited, await ran.stdout.text()]).toEqual([143, ''])
}, 60_000)

test('r7 a hook of the project that says no gives no phase', async () => {
  const root = project()
  put(root, 'hooks/no.sh', '#!/usr/bin/env bash\necho "not yet: $FEATURE_NAME"\nexit 1\n')
  chmodSync(join(root, 'hooks/no.sh'), 0o755)
  put(root, 'hooks/run-hooks.sh', runner(program))
  settings(root, { hooks: [{ name: 'no', event: 'on_phase_complete', script: 'hooks/no.sh', on_error: 'stop' }] })
  const found = await step(root)
  expect([found.state, found.phase, found.failed_checks]).toEqual(['fix', 1, []])
  expect(found.findings.join('\n')).toContain('not yet: work')
}, 60_000)

test('r7 another program, or an update that was cut, is 2 before any check runs', async () => {
  for (const [name, said] of [['.agents/program/source', `${'0'.repeat(64)}\n`], ['.harness/backups/one/journal.json', '{"state": "started"}']]) {
    const root = project()
    checks(root, { unit: 'exit 0' })
    put(root, name, said)
    expect(await ask(root, 'next-phase')).toMatchObject({ code: 2, out: '' })
    expect(existsSync(join(root, 'ran'))).toBe(false)
  }
}, 60_000)

test('r1 r2 a phase that passes is recorded once, and none passes without a check or without running them', async () => {
  const root = project(), told = () => existsSync(join(root, '.harness/activity.jsonl')) ? read(root, '.harness/activity.jsonl').trim().split('\n').map((line) => JSON.parse(line)).filter((one) => one.event === 'phase checked') : []
  const said = () => told().map((one) => `${one.phase} ${one.result}`)
  await step(root, '--no-brief')
  tick(root, 'T2')
  await step(root, '--no-brief', '--no-checks')
  await step(root, '--no-brief')
  expect(said()).toEqual(['2 build', '3 done', '3 done'])
  checks(root, { unit: 'exit 0' })
  await step(root, '--no-brief')
  await step(root, '--no-brief')
  expect(said().slice(3)).toEqual(['2 pass', '3 done', '3 done'])
  expect(told()[3]).toMatchObject({ v: 1, feature: 'F-1', phases: 3, result: 'pass' })
  checks(root, { unit: 'exit 1' })
  await step(root, '--no-brief')
  checks(root, { unit: 'exit 0' })
  await step(root, '--no-brief')
  expect(said().slice(6)).toEqual(['2 checks_failed', '2 pass', '3 done'])
}, 60_000)

test('r2 a phase that was built beside another one gets its pass too', async () => {
  const root = project()
  checks(root, { unit: 'exit 0' })
  put(root, TASKS, '## Phase 1\n- [ ] **T1** — One\n\n## Phase 2\n- [ ] **T2** — Two\n')
  await step(root, '--no-brief')
  tick(root, 'T1', 'T2')
  await step(root, '--no-brief')
  const lines = read(root, '.harness/activity.jsonl').trim().split('\n').map((line) => JSON.parse(line))
  expect(lines.filter((one) => one.result === 'pass').map((one) => one.phase)).toEqual([1, 2])
}, 60_000)

test('r7 none is chosen among several, a blocked one is not built, and cut records are named', async () => {
  const root = project(), say = async (name, ...more) => { const { code, out, err } = await ask(root, name, ...more); return [code, out, err] }
  for (const name of ['next-phase', 'phase-brief']) {
    expect(await say(name, '--feature-id', 'stop')).toEqual([1, '', `[FAIL] ${name}: F-2 is blocked: it is not built\n`])
    expect(await say(name, '--feature-id', 'F-9')).toEqual([1, '', `[FAIL] ${name}: no feature F-9 in feature_list.json\n`])
    expect((await say(name, '--workdir', join(root, 'none')))[0]).toBe(1)
    expect((await say(name, '--lens', 'a'))[0]).toBe(2)
  }
  put(root, '.harness/checks.json', '{"abc": {"commit": "a')
  put(root, 'feature_list.json', { features: [{ ...WORK, proofs: 1 }, { id: 'F-3', name: 'more', status: 'in_progress' }] })
  put(root, 'progress/proofs/work.json', '{"format_version": 1,')
  expect(await say('next-phase')).toEqual([1, '', '[FAIL] next-phase: 2 features are in_progress: pass --feature-id\n'])
  const { advice } = await step(root, '--feature-id', 'F-1')
  expect(advice).toEqual([expect.stringContaining('checks.json is cut or damaged'), expect.stringContaining('progress/proofs/work.json is broken')])
}, 60_000)

test('r7 what nobody approved, or was changed after it, is not built, and the brief says it', async () => {
  const root = project(), list = (more) => put(root, 'feature_list.json', { features: [{ ...WORK, ...more }] }), next = () => ask(root, 'next-phase', '--feature-id', 'work', '--no-brief')
  checks(root, { unit: 'exit 0' })
  for (const status of ['pending', 'spec_ready']) {
    list({ status })
    expect(await next()).toMatchObject({ code: 1, out: '', err: expect.stringMatching(new RegExp(`F-1 is ${status}: nobody approved its spec.*/approve`)) })
    expect(existsSync(join(root, 'ran'))).toBe(false)
    list({ status, sdd: false })
    expect((await next()).code).toBe(0)
    rmSync(join(root, 'ran'))
  }
  list({ status: 'spec_ready' })
  expect(await ask(root, 'workflow-approve', '--feature-id', 'F-1', '--reviewer', 'ana', '--evidence-ref', 'chat')).toMatchObject({ code: 0 })
  const { spec_approval } = JSON.parse(read(root, 'feature_list.json')).features[0]
  expect([spec_approval.spec_digest, spec_approval.task_digest]).toEqual([expect.any(String), expect.any(String)])
  list({ spec_approval })
  tick(root, 'T2')
  expect(await next()).toMatchObject({ code: 0, out: expect.stringContaining('next: done') })
  expect((await ask(root, 'brief')).out).not.toContain('approval: ')
  for (const [name, why] of [[TASKS, 'tasks.md changed beyond its marks'], ['specs/F-1-work/design.md', 'requirements.md or design.md changed']]) {
    const before = read(root, name)
    put(root, name, `${before}more\n`)
    expect(await next()).toMatchObject({ code: 1, out: '', err: expect.stringContaining(why) })
    expect((await ask(root, 'brief')).out).toContain(`  approval: F-1: ${why}`)
    // One of before the digests says nothing of the text.
    list({ spec_approval: { by: 'ana' } })
    expect((await next()).code).toBe(0)
    list({ spec_approval })
    put(root, name, before)
  }
}, 60_000)

test('r3 an open checkbox without a number is told, and never taken for done', async () => {
  const root = project()
  put(root, TASKS, '## Phase 1\n- [x] **T1** — Done\n- [ ] Write the traceability screen\n- [ ](a-link)\n\n## Closure\n- [ ] Tell the team\n')
  expect(await ask(root, 'next-phase')).toMatchObject({ code: 1, out: '', err: expect.stringMatching(/open checkboxes without T<n>.*line 3: Write the traceability screen\. /) })
  const { out } = await ask(root, 'spec-check')
  for (const line of ['- tasks.md line 3 is an open checkbox without T<n>, which nobody is given: Write the traceability screen', '- tasks.md line 7 is an open checkbox without T<n>, which nobody is given: Tell the team']) expect(out).toContain(`${line}\n`)
  expect(out).not.toContain('line 4')
  put(root, TASKS, read(root, TASKS).replace('[ ] Write', '[x] Write'))
  expect(await ask(root, 'next-phase')).toMatchObject({ code: 0, out: expect.stringContaining('next: done') })
}, 60_000)

test('r3 a phase has all that a worker needs, and says what is missing or cut', async () => {
  const root = project(), away = join(place, 'away')
  mkdirSync(away)
  const { out } = await ask(root, 'phase-brief')
  for (const line of ['- [ ] T2 — Build it _(R1, R3)_', '- [ ] T3 — Run `./check.sh` (for `/done`: leave it)', '### R1 — One\nIt SHALL work.', 'R3 — not found in requirements.md: stop and report it.', '- `src/a.rs`', '  - [L3-4] Phase 1 — One (the previous phase: what this phase must know)', '- Read before changing code: steering/c.md.']) expect(out).toContain(`${line}\n`)
  expect(out).not.toContain('### R2')
  put(root, 'specs/F-1-work/requirements.md', `### R1 — One\n${'é'.repeat(2000)}\n`)
  rmSync(join(root, 'specs/F-1-work/design.md'))
  const far = (await ask(root, 'phase-brief', '--phase', 'two', '--workdir', away)).out
  for (const one of [`Work in \`${away}\``, `${root}/steering/c.md`, '[…] (full text in requirements.md)', `\`${root}/specs/F-1-work/design.md\` is not there: stop`]) expect(far).toContain(one)
  expect((await ask(root, 'phase-brief', '--phase', '9')).err).toContain('matches 0 phases; phases: 1. Phase 1 — One; 2. Phase 2 — Two (light); 3. Closure')
}, 60_000)
