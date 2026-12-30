// FEAT-025, phase 30: brief, approvals and archive-log by the contract briefs.md. R3: what they say; R6: what they leave; R7: a cut record is named.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { chmodSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, statSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { build } from './built.js'
import { ROOT, run } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'briefs-'))), whole = join(place, 'whole')
let program, copies = 0
const put = (root, name, said) => { mkdirSync(dirname(join(root, name)), { recursive: true }); writeFileSync(join(root, name), typeof said === 'string' ? said : JSON.stringify(said)) }
const read = (root, name) => readFileSync(join(root, name), 'utf8')
const settings = (root, more) => put(root, '.agents/agentic.json', { ...JSON.parse(read(root, '.agents/agentic.json')), ...more })
const FEATURES = [
  { id: 'F-1', name: 'work', status: 'in_progress', title: 'Active work' },
  { id: 'F-2', name: 'wait', status: 'spec_ready' },
  { id: 'F-3', name: 'stop', status: 'blocked' },
  ...[4, 5, 6, 7].map((n) => ({ id: `F-${n}`, name: `n${n}`, status: 'pending' })),
]

beforeAll(async () => {
  program = build()
  const made = await run(ROOT, program, 'export', '--root', ROOT, whole)
  if (made.code) throw new Error(made.err)
  put(whole, 'feature_list.json', { features: FEATURES })
  put(whole, 'specs/F-1-work/tasks.md', '## Phase 1 — One\n- [x] **T1** — Done _(R1)_\n- [ ] **T2** — Build it _(R1)_\n')
  put(whole, 'specs/F-2-wait/requirements.md', '### R1 — One\n### R2 — Two\n| Q1 | Which limit? | 10 MB |\n')
  put(whole, 'specs/F-2-wait/design.md', '| A1 | This |\nIt uses F-1, not F-10.\n')
  put(whole, 'specs/F-2-wait/tasks.md', '## Phase 1 — All (light)\n- [ ] **T1** — One _(R1)_\n- [ ] **T2** — Stray _(R9)_\n')
  put(whole, 'progress/current.md', '# Now\nNext: T2\n')
  put(whole, 'progress/history.md', '# History\n\nold\n')
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))

/** A copy of the project; with `git`, a repository with all in one commit. */
async function project(git = false) {
  const root = join(place, `p${copies++}`)
  cpSync(whole, root, { recursive: true })
  if (git) for (const words of [['init', '-q'], ['add', '-A'], ['-c', 'user.name=A', '-c', 'user.email=a@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=', 'commit', '-qm', 'one']]) expect(await run(root, 'git', ...words)).toMatchObject({ code: 0 })
  return root
}
const ask = (root, name, ...more) => run(root, program, name, '--root', root, ...more)

test('r3 the brief says where the work is, and stays short as the project grows', async () => {
  const root = await project()
  const { code, out } = await ask(root, 'brief')
  expect(code).toBe(0)
  for (const line of ['features: 7 — in_progress 1, spec_ready 1, blocked 1, pending 4', 'active: F-1 work [in_progress, sdd] — Active work', '  spec: specs/F-1-work/ · tasks 1/2 · next: T2 — Build it _(R1)_', 'awaiting human approval: F-2 wait (specs/F-2-wait/)', 'blocked: F-3 stop', 'next pending: F-4 n4, F-5 n5, F-6 n6 (+1 more)', 'Next: T2']) expect(out).toContain(`${line}\n`)
  expect(out).toMatch(/ {2}to finish: .*start was not noted/)
  const done = Array.from({ length: 300 }, (_, n) => ({ id: `D-${n}`, name: `d${n}`, status: 'done', description: 'x'.repeat(400) }))
  const waits = Array.from({ length: 12 }, (_, n) => ({ id: `W-${n}`, name: `w${n}`, status: 'spec_ready' }))
  put(root, 'feature_list.json', { features: [...FEATURES, ...done, ...waits] })
  put(root, 'progress/current.md', 'é'.repeat(9000))
  const long = (await ask(root, 'brief')).out
  expect(long).toContain('(+5 more: ./.agents/bootstrap.sh approvals)')
  expect(long).toContain(`${'é'.repeat(2000)}\n[truncated: 2000 of 9000 characters shown; the rest is in progress/current.md]`)
  expect(long).toContain('progress/current.md is 18.0 KB (budget 3 KB')
  expect([...long].length).toBeLessThan(5000)
}, 60_000)

test('r7 a record that is cut is named with what to do, and never taken as empty', async () => {
  const root = await project(true), verified = join(root, 'verified')
  const look = () => run(root, 'env', `HARNESS_VERIFY_DIR=${verified}`, program, 'brief', '--root', root)
  put(root, '.git/smff/checks.json', '{}')
  put(root, 'verified/verified.json', '{}')
  expect((await look()).out).not.toContain('record: ')
  put(root, '.git/smff/checks.json', '{"abc": {"commit": "a')
  put(root, 'verified/verified.json', '')
  const cut = await look()
  expect(cut.code).toBe(0)
  expect(cut.out).toContain(`record: ${root}/.git/smff/checks.json is cut or damaged, and what passed is not known: delete it, and run \`./check.sh\``)
  expect(cut.out).toContain(`record: ${verified}/verified.json is cut or damaged`)
  put(root, 'feature_list.json', { features: [{ ...FEATURES[0], proofs: 1 }] })
  put(root, 'progress/proofs/work.json', '{"format_version": 1,')
  expect((await look()).out).toMatch(/ {2}to finish: progress\/proofs\/work\.json is broken.*restore it from Git/)
}, 60_000)

test('r7 a list or a manifest that is cut is a refusal that names it', async () => {
  for (const [name, said, why] of [['feature_list.json', '{"features": [', 'is not valid JSON'], ['feature_list.json', '{}', 'has no features array'], ['feature_list.json', '{"features": [3]}', 'entry 1 of features'], ['.agents/agentic.json', '{', 'is not valid JSON']]) {
    const root = await project()
    put(root, name, said)
    const refused = await ask(root, 'brief')
    expect([refused.code, refused.out]).toEqual([1, ''])
    expect(refused.err).toStartWith(`[FAIL] brief: ${name}`)
    expect(refused.err).toContain(why)
  }
  const root = await project()
  rmSync(join(root, '.agents/agentic.json'))
  expect(await ask(root, 'brief')).toMatchObject({ code: 0, out: expect.stringContaining('manifest: .agents/agentic.json is missing\n') })
  expect((await ask(root, 'brief', 'more')).code).toBe(2)
}, 60_000)

test('r3 budgets that are passed, or that cannot be used, are said; so are a retired team and a spec that leads out', async () => {
  const root = await project()
  put(root, 'progress/history.md', 'x'.repeat(200))
  put(place, 'out/tasks.md', '- [ ] T1 — secret\n')
  rmSync(join(root, 'specs/F-1-work'), { recursive: true })
  symlinkSync(join(place, 'out'), join(root, 'specs/F-1-work'))
  settings(root, { team_policy: { mode: 'x' }, context_budget: { 'progress/history.md': 100, 'AGENTS.md': -1, '../out': 1 } })
  const { code, out } = await ask(root, 'brief')
  expect(code).toBe(0)
  for (const one of ['`team` was retired', 'archive-log progress/history.md', 'that of AGENTS.md is no whole number above 0', '../out is no path of the project', 'specs/F-1-work/tasks.md cannot be read: it is a link that leaves the project']) expect(out).toContain(one)
  expect(out).not.toContain('secret')
}, 60_000)

test('r3 approvals counts what waits, with its gaps and questions, and changes nothing', async () => {
  const root = await project()
  const { code, out } = await ask(root, 'approvals', '--questions')
  expect(code).toBe(0)
  for (const line of ['# Specs awaiting approval (1)', '| F-2 | wait | 2 | 2 | 1 (1, 2) | 1 | 1 | F-1 |', '- F-2: R2 has no task', '- F-2: R9 is cited by a task but not defined', '- Q1 Which limit? → default: 10 MB']) expect(out).toContain(`${line}\n`)
  expect(await ask(root, 'approvals', '--feature-id', 'F-404')).toEqual({ code: 1, out: '', err: '[FAIL] approvals: no feature F-404 in feature_list.json\n' })
  put(root, 'feature_list.json', { features: [] })
  expect(await ask(root, 'approvals')).toEqual({ code: 0, out: 'No spec awaits approval.\n', err: '' })
}, 60_000)

test('r3 a log is whole in the archive, and nothing there is replaced', async () => {
  const root = await project()
  const bytes = Buffer.concat([Buffer.from('# History\n\n'), Buffer.from([0xff, 0x0d, 0x0a])])
  writeFileSync(join(root, 'progress/history.md'), bytes)
  chmodSync(join(root, 'progress/history.md'), 0o600)
  const first = (await ask(root, 'archive-log', 'progress/history.md')).out.match(/^archived to (progress\/archive\/history-\d{8}\.md)\n$/)[1]
  expect(readFileSync(join(root, first))).toEqual(bytes)
  expect(statSync(join(root, first)).mode & 0o777).toBe(0o600)
  expect(read(root, 'progress/history.md')).toBe(`# History\n\n> Earlier entries: \`${first}\`. Read them only when history is needed.\n`)
  expect((await ask(root, 'archive-log', 'progress/history.md')).out).toContain(first.replace('.md', '-2.md'))
  expect(readFileSync(join(root, first))).toEqual(bytes)
}, 60_000)

test('r3 what is no log, or goes through a link, is not archived; and a log stays when the archive cannot be written', async () => {
  const root = await project(), log = 'progress/history.md', before = read(root, log)
  put(root, 'progress/a/b.md', 'x')
  symlinkSync(join(root, 'README.md'), join(root, 'progress/link.md'))
  for (const name of ['README.md', 'progress/a/b.md', 'progress/../README.md', join(root, log), 'progress/a', 'progress/link.md', 'progress/none.md']) expect([name, (await ask(root, 'archive-log', name)).code]).toEqual([name, 1])
  expect((await ask(root, 'archive-log')).code).toBe(1)
  mkdirSync(join(root, 'progress/archive'), { recursive: true })
  chmodSync(join(root, 'progress/archive'), 0o500)
  expect((await ask(root, 'archive-log', log)).code).toBe(1)
  chmodSync(join(root, 'progress/archive'), 0o700)
  rmSync(join(root, 'progress/archive'), { recursive: true })
  mkdirSync(join(root, 'away'))
  symlinkSync(join(root, 'away'), join(root, 'progress/archive'))
  expect((await ask(root, 'archive-log', log)).err).toContain('progress/archive must be a folder, and no link')
  expect(read(root, log)).toBe(before)
  expect(readdirSync(join(root, 'away'))).toEqual([])
  expect(existsSync(join(root, 'README.md'))).toBe(true)
}, 60_000)
