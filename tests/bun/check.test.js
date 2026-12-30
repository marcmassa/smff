// FEAT-025, phase 25: check.sh by the contract gate-sections.md. Nothing passes because it was not looked at (R7), and a run that
// does not pass, for whatever reason, leaves no pass that was kept before.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { chmodSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { build } from './built.js'
import { ROOT } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'check-'))), whole = join(place, 'whole'), MANIFEST = '.agents/agentic.json'
const env = { ...Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^(GIT_|HARNESS_|SMFF_)/.test(name))), TMPDIR: join(place, 'tmp'), HOME: join(place, 'home'), PYTHONDONTWRITEBYTECODE: '1', GIT_CONFIG_NOSYSTEM: '1' }
let program, copies = 0
const put = (root, name, said, mode) => { mkdirSync(dirname(join(root, name)), { recursive: true }); writeFileSync(join(root, name), typeof said === 'string' ? said : JSON.stringify(said, null, 2)); if (mode) chmodSync(join(root, name), mode) }
const read = (root, name) => readFileSync(join(root, name), 'utf8')
const change = (root, how) => { const manifest = JSON.parse(read(root, MANIFEST)); how(manifest); put(root, MANIFEST, manifest) }
const start = (root, words, more = {}) => Bun.spawn(words, { cwd: root, env: { ...env, HOW: 'true', ...more }, stdin: 'ignore', stdout: 'pipe', stderr: 'pipe' })
const ended = async (ran) => { const [out, err, code] = await Promise.all([ran.stdout.text(), ran.stderr.text(), ran.exited]); return { code, said: out + err } }
const run = (root, words, more) => ended(start(root, words, more))
const must = async (root, ...words) => { const ran = await run(root, words); if (ran.code) throw new Error(`${words.join(' ')}: ${ran.said}`); return ran.said }
const check = (root, words = [], more = {}) => run(root, [program, 'check', '--root', root, ...words], more)
const commit = async (root) => { await must(root, 'git', 'add', '-A'); await must(root, 'git', 'commit', '-qm', 'more') }
const kept = (root) => { try { return Object.keys(JSON.parse(read(root, '.git/smff/checks.json'))).length } catch { return 0 } }
const close = (root) => run(root, [program, 'workflow-transition', '--root', root, '--feature-id', 'F-1', '--target', 'done'])
const project = () => { const root = join(place, `p${copies++}`); cpSync(whole, root, { recursive: true }); return root }
/** One whose code has a pass, to see if a run takes it away. */
const passed = async () => { const root = project(), ran = await check(root, ['--quiet']); expect([ran.code, kept(root)]).toEqual([0, 1]); return root }

beforeAll(async () => {
  program = build()
  for (const name of ['tmp', 'home']) mkdirSync(join(place, name))
  await must(ROOT, program, 'export', '--root', ROOT, whole)
  change(whole, (m) => {
    m.subagents = m._template_subagents_examples.filter((one) => one.name === 'implementer').map(({ _lifecycle, _intent, category, ...one }) => one)
    for (const name of Object.keys(m)) if (/^_template/.test(name)) delete m[name]
    Object.assign(m, { target_clis: ['claude-code', 'cursor'], steering: [{ name: 'c', file: 'steering/c.md' }], hooks: [{ event: 'on_run_end', script: 'hooks/own.sh' }] })
    m.quality_checks = [{ id: 'unit', command: ['bash', '-c', 'eval "$HOW"'], cache: false }]
  })
  for (const name of readdirSync(join(whole, 'steering'))) rmSync(join(whole, 'steering', name), { recursive: true })
  for (const name of readdirSync(join(whole, '.agents/subagents'))) if (!['implementer', 'agent-template'].includes(name)) rmSync(join(whole, '.agents/subagents', name), { recursive: true })
  put(whole, 'steering/c.md', '---\nname: c\ndescription: d\n---\n\nWrite it well.\n')
  for (const name of ['PROJECT.md', 'DESIGN.md', 'README.md']) put(whole, name, '# A\n\nIt is written.\n')
  put(whole, 'hooks/own.sh', '#!/bin/bash\n', 0o755)
  put(whole, 'feature_list.json', { project: 'p', features: [{ id: 'F-1', name: 'work', status: 'pending', sdd: false }] })
  for (const cli of ['claude-code', 'cursor']) await must(whole, program, cli, '--root', whole)
  await must(whole, 'git', 'init', '-q', '-b', 'main')
  for (const [name, value] of [['user.name', 'A'], ['user.email', 'a@example.invalid'], ['commit.gpgsign', 'false'], ['core.hooksPath', '/dev/null']]) await must(whole, 'git', 'config', name, value)
  await commit(whole)
  // A feature with all for its closing but the checks.
  await must(whole, program, 'workflow-transition', '--root', whole, '--feature-id', 'F-1', '--target', 'in_progress')
  put(whole, 'work.txt', 'done\n')
  await commit(whole)
  await must(whole, program, 'workflow-review', '--root', whole, '--feature-id', 'F-1', '--decision', 'waived', '--reviewer', 'O', '--evidence-ref', 'here', '--reason', 'small', '--revision', 'HEAD')
  await commit(whole)
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))

test('r3 a whole run says each section, is a proof, and a feature closes with it', async () => {
  const root = project()
  expect((await close(root)).code).toBe(1)
  const { code, said } = await check(root)
  expect([code, said]).toEqual([0, expect.stringContaining('[PASS] unit (required): exit 0')])
  expect([...said.matchAll(/━\n {2}(.+)\n━/g)].map(([, title]) => title)).toEqual(['Modules', 'Project Checks', 'Adapter Consistency', 'Adapter Hygiene', 'Feature List Validation', 'SDD Workflow Contract', 'Progress Files', 'Sub-Agents', 'Subagent Consistency', 'Init Validation', 'SDD Infrastructure', 'Hooks Validation', 'Steering Validation', 'CLI Adapter Tests', 'Result'])
  expect(said).not.toMatch(/WARN|FAIL|\x1b/)
  expect((await check(root, ['--quiet', '--full', '--fresh'])).said).toMatch(/^check\.sh: PASS \(\d+ checks passed\)\n$/)
  expect(Object.values(JSON.parse(read(root, '.git/smff/checks.json')))).toMatchObject([{ full: true }])
  expect(read(root, '.git/smff/activity.jsonl').match(/checks finished/g)).toHaveLength(2)
  expect((await close(root)).code).toBe(0)
  expect(readdirSync(env.TMPDIR).filter((name) => name.startsWith('smff-check-'))).toEqual([])
}, 60_000)

/** A fault in each section: its title, how to make it, and what it says. */
const FAULTS = [
  ['Modules', (root) => change(root, (m) => { m.modules = ['changes', 'nothing-like-it'] }), "names no module with 'nothing-like-it'"],
  ['Project Checks', (root) => change(root, (m) => { m.quality_checks[0].command = ['false'] }), 'Mandatory project checks failed (exit 1)'],
  ['Adapter Consistency', (root) => put(root, '.cursor/rules/harness-sdd.mdc', read(root, '.cursor/rules/harness-sdd.mdc') + 'more\n'), 'Generated adapter drift detected'],
  ['Feature List Validation', (root) => put(root, 'feature_list.json', { rules: { maxConcurrent: 1 }, features: [{ id: 'F-2', name: 'x', status: 'soon' }, ...['F-3', 'F-4'].map((id) => ({ id, name: `n${id}`, status: 'in_progress', sdd: true }))] }), "F-2: invalid status 'soon'"],
  ['SDD Workflow Contract', () => {}, 'Workflow contract violations block this check'],
  ['Sub-Agents', (root) => rmSync(join(root, '.agents/subagents/implementer/SOUL.md')), "Subagent 'implementer': missing SOUL.md"],
  ['Init Validation', (root) => put(root, 'DESIGN.md', '# A\n\n<!-- smff:write Say it -->\n'), 'something is left to write in it'],
  ['SDD Infrastructure', (root) => { rmSync(join(root, 'specs/README.md')); symlinkSync('nowhere', join(root, 'specs/README.md')) }, 'specs/README.md is a link to something that is not there'],
  ['Hooks Validation', (root) => { put(root, 'hooks/own.sh', ''); change(root, (m) => m.hooks.push({ event: 'on_run_end', script: '../out.sh' })) }, "'../out.sh' is outside the project"],
  ['Steering Validation', (root) => put(root, 'steering/c.md', '---\nname: c\n---\n- {Rule}\n'), 'still has an unfilled {placeholder} line'],
  ['CLI Adapter Tests', (root) => put(root, 'tests/run-suites.sh', 'exit 3\n'), 'tests/run-suites.sh failed (exit 3)'],
]
test('r3 a fault in each section: all of them are said, each with its line, and it is a failure', async () => {
  const root = project()
  for (const [, make] of FAULTS) make(root)
  const { code, said } = await check(root, ['--quiet'])
  const sections = Object.fromEntries(said.split(/\n?━+\n {2}(?=.+\n━)/).slice(1).map((one) => [one.split('\n')[0], one]))
  expect([code, Object.keys(sections)]).toEqual([1, FAULTS.map(([title]) => title)])
  for (const [title, , words] of FAULTS) expect([title, sections[title].split('\n').filter((line) => line.startsWith('  [FAIL] ')).join('\n')]).toEqual([title, expect.stringContaining(words)])
  expect(said).toEndWith('check.sh: FAIL (run ./check.sh for the full output)\n')
}, 60_000)

/** What cannot run or be looked at, with the same code: what is broken is outside of the commit. */
const BLIND = {
  'a check that fails': { HOW: 'exit 1' },
  'a check that is killed': { HOW: 'kill -9 $$' },
  'a check out of its time': [(root) => change(root, (m) => { m.quality_checks[0].timeout_seconds = 1 }), { HOW: 'sleep 30' }],
  'a check without its tool': [(root) => change(root, (m) => { m.quality_checks[0].command = ['./tool'] }), {}, (root) => rmSync(join(root, 'tool'))],
  'the project checks are killed': { HOW: 'kill -9 $PPID' },
  'an adapter that was changed': [, {}, (root) => put(root, '.claude/settings.json', '{}')],
  'a file that cannot be read': [, {}, (root) => chmodSync(join(root, '.claude/settings.json'), 0)],
}
test('r7 what fails and what cannot run are the same: the run fails, the pass goes, and the feature does not close', async () => {
  for (const [name, made] of Object.entries(BLIND)) {
    const [before, more, after] = Array.isArray(made) ? made : [, made], root = project()
    before?.(root)
    put(root, 'tool', '#!/bin/sh\n', 0o755)
    put(root, '.gitignore', `${read(root, '.gitignore')}\n/tool\n`)
    await commit(root)
    expect([name, (await check(root, ['--quiet'])).code, kept(root)]).toEqual([name, 0, 1])
    after?.(root)
    const { code, said } = await check(root, ['--quiet'], more)
    expect([name, code, kept(root), said]).toEqual([name, 1, 0, expect.stringMatching(/\[FAIL\][^]*check\.sh: FAIL/)])
    expect([name, await close(root)]).toEqual([name, { code: 1, said: expect.stringContaining('check.sh') }])
  }
}, 120_000)

test('r7 a module that is asked for and is not here is a failure, by its name or by a check of its own; a path that leaves the project too', async () => {
  const root = project(), list = '.agents/schemas/modules.json', as = (name, paths) => {
    const said = JSON.parse(read(root, list))
    said.modules[name].paths = paths
    put(root, list, said)
  }
  as('orders', ['.agents/orders/']) // as the catalogue is once no Python is left
  as('pace', ['docs/check-plan.md'])
  for (const name of ['.agents/orders', 'docs/check-plan.md']) rmSync(join(root, name), { recursive: true, force: true })
  const unit = JSON.parse(read(root, MANIFEST)).quality_checks[0]
  for (const [how, name] of [
    [(m) => { m.modules = ['orders'] }, 'orders'],
    [(m) => { delete m.modules; m.quality_checks = [unit, { id: 'phase', command: ['cargo', 'test', '{affected:cargo}'], when: ['phase'] }] }, 'pace'],
  ]) {
    change(root, how)
    await commit(root)
    const { code, said } = await check(root, ['--quiet'])
    expect([name, code, kept(root), said]).toEqual([name, 1, 0, expect.stringMatching(new RegExp(`\\[FAIL\\] modules: .*${name}`))])
  }
  as('orders', ['../../x'])
  expect(await check(root, ['--quiet'])).toMatchObject({ code: 2, said: expect.stringContaining('invalid module path') })
}, 60_000)

test('r7 a run that is over its memory, or is killed, leaves no pass; it did before', async () => {
  // The processes above a check: this program with its checks, and the run that who watches started.
  const inner = 'up() { ps -o ppid= -p $1 | tr -d " "; }; kill -9 $(up $PPID); sleep 5'
  for (const [more, code, why] of [[{ HOW: 'sleep 20', HARNESS_CHECK_RSS_MIB: '1' }, 125, 'over its memory'], [{ HOW: inner }, 137, 'signal 9 ended it']]) {
    const root = await passed(), ran = await check(root, ['--quiet'], more)
    expect([ran.code, kept(root), ran.said]).toEqual([code, 0, expect.stringContaining(why)])
    expect((await close(root)).code).toBe(1)
  }
}, 60_000)

test('r7 who stops a run takes its pass away only if something had failed', async () => {
  for (const [first, left] of [['true', 1], ['false', 0]]) {
    const root = project()
    change(root, (m) => { m.quality_checks.unshift({ id: 'first', command: ['bash', '-c', '${FIRST:-true}'], cache: false }) })
    await commit(root)
    expect((await check(root, ['--quiet'])).code).toBe(0)
    const ran = start(root, [program, 'check', '--root', root, '--quiet'], { FIRST: first, HOW: `touch ${root}.at; sleep 30` })
    while (!existsSync(`${root}.at`) && ran.exitCode === null) await Bun.sleep(20)
    ran.kill('SIGTERM')
    expect([(await ended(ran)).code, kept(root)]).toEqual([143, left])
  }
}, 60_000)

test('r7 without a manifest that can be read, each section that needs it fails, and the others are looked at', async () => {
  for (const make of [(root) => put(root, MANIFEST, '{'), (root) => rmSync(join(root, MANIFEST))]) {
    const root = project()
    make(root)
    chmodSync(join(root, '.agents/bootstrap.sh'), 0o644)
    const { code, said } = await check(root)
    expect([code, said]).toEqual([1, expect.stringContaining('[PASS] Exists progress/current.md')])
    for (const title of ['Adapter Hygiene', 'Sub-Agents', 'Init Validation', 'Hooks Validation', 'Steering Validation']) expect(said).toContain(`[FAIL] ${title} could not be looked at: `)
    expect(said).toContain('.agents/bootstrap.sh is not executable')
  }
}, 60_000)

test('r3 a part of the checks says that it delivers nothing, and touches no pass', async () => {
  const none = project()
  change(none, (m) => { m.check_plan = { enabled: true }; Object.assign(m.quality_checks[0], { group: 'one' }) })
  await commit(none)
  for (const words of [['--group', 'one'], ['--py-only'], ['--spec-only'], ['--ts-only'], ['--go-only']]) expect([words, (await check(none, [...words, '--quiet'])).code, existsSync(join(none, '.git/smff/checks.json'))]).toEqual([words, 0, false])
  expect([(await check(none, ['--quiet'])).code, kept(none)]).toEqual([0, 1])
  const root = await passed()
  for (const how of ['true', 'false']) {
    const { code, said } = await check(root, ['--py-only', '--quiet'], { HOW: how })
    expect([code, kept(root), said]).toEqual([how === 'true' ? 0 : 1, 1, expect.stringContaining('[WARN] this run does not count as a proof: --py-only leaves checks out')])
  }
  change(root, (m) => { m.check_plan = { enabled: true }; Object.assign(m.quality_checks[0], { group: 'one' }) })
  const { code, said } = await check(root, ['--group', 'one', '--quiet'])
  expect([code, said]).toEqual([0, expect.stringMatching(/partial run: only group one[^]*check\.sh: PARTIAL, only group one \(1 checks passed\)\n$/)])
  expect((await check(root, ['--group', 'other'])).code).toBe(1)
}, 60_000)

test('r7 what cannot begin is 2, and nothing runs', async () => {
  const root = await passed()
  for (const words of [['--nothing'], ['--group'], ['--group', '--quiet'], ['--group', ''], ['--group', 'a', '--py-only'], ['--inside', place]]) expect([words, (await check(root, words)).code]).toEqual([words, 2])
  const broken = [
    (root) => rmSync(join(root, '.agents/bootstrap.sh')),
    (root) => change(root, (m) => { m.version = 99 }),
    (root) => put(root, '.harness/backups/one/journal.json', { state: 'started' }),
    (root) => put(root, '.agents/program/source', `${'0'.repeat(64)}\n`),
  ]
  for (const make of broken) {
    const other = project()
    make(other)
    const { code, said } = await check(other, [], { HOW: `touch ${other}.ran` })
    expect([String(make), code, existsSync(`${other}.ran`), said.length > 0]).toEqual([String(make), 2, false, true])
  }
  expect(kept(root)).toBe(1)
}, 60_000)

test('r3 a list that still names a module that went is said, and breaks nothing', async () => {
  const root = project()
  change(root, (m) => { m.modules = ['team', 'insight'] })
  await commit(root)
  const { code, said } = await check(root, ['--quiet'])
  expect([code, said]).toEqual([0, expect.stringContaining("has the module 'team', and this version no longer has it")])
}, 60_000)
