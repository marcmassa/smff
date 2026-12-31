// FEAT-025, T8, and FEAT-010, R9 to R11: rules of the approvals and the states that had no test of their own in Rust.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { build } from './built.js'
import { ROOT } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'rs-flow-'))), SPEC = 'specs/F-1-work', LIST = 'feature_list.json', PROOF = 'progress/proofs/work.json'
const env = { ...Object.fromEntries(Object.entries(process.env).filter(([name]) => !/^(GIT_|HARNESS_|SMFF_)/.test(name))), GIT_CONFIG_NOSYSTEM: '1' }
for (const who of ['AUTHOR', 'COMMITTER']) Object.assign(env, { [`GIT_${who}_NAME`]: 'A', [`GIT_${who}_EMAIL`]: 'a@example.invalid' })
let program, copies = 0

const put = (root, name, said) => { mkdirSync(dirname(join(root, name)), { recursive: true }); writeFileSync(join(root, name), typeof said === 'string' ? said : JSON.stringify(said, null, 2)) }
const features = (root) => JSON.parse(readFileSync(join(root, LIST), 'utf8')).features
async function run(root, ...words) {
  const ran = Bun.spawn(words, { cwd: root, env, stdin: 'ignore', stdout: 'pipe', stderr: 'pipe' })
  const [out, err, code] = await Promise.all([ran.stdout.text(), ran.stderr.text(), ran.exited])
  return { code, out: out.trim(), said: out + err }
}
async function must(root, ...words) {
  const ran = await run(root, ...words)
  if (ran.code) throw new Error(`${words.join(' ')}: ${ran.said}`)
  return ran.out
}
const git = (root, ...words) => must(root, 'git', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', ...words)
const commit = async (root) => { await git(root, 'add', '-A'); await git(root, 'commit', '-qm', 'more', '--allow-empty') }
const flow = (root, name, id, ...words) => run(root, program, `workflow-${name}`, '--root', root, '--feature-id', id, ...words)
const to = (root, target, id = 'F-1', ...more) => flow(root, 'transition', id, '--target', target, ...more)
const refused = (ran, why) => expect([ran.code, ran.said]).toEqual([1, expect.stringContaining(why)])
const passed = (ran) => expect([ran.code, ran.code ? ran.said : '']).toEqual([0, ''])
async function approve(root) {
  const digest = await must(root, program, 'spec-digest', '--root', root, '--spec-dir', SPEC)
  passed(await flow(root, 'approve', 'F-1', '--reviewer', 'Ada', '--evidence-ref', 'here', '--spec-digest', digest))
}
const review = async (root) => passed(await flow(root, 'review', 'F-1', '--decision', 'approved', '--reviewer', 'Kim', '--evidence-ref', 'here', '--revision', 'feat/work'))
/** A run of the checks that passed on what is there now. */
async function proof(root, ...full) {
  await must(root, program, 'proof-run', 'end', root, await must(root, program, 'proof-run', 'begin', root), '0', ...full)
}
const project = () => { const root = join(place, `p${copies++}`); cpSync(join(place, 'ready'), root, { recursive: true }); return root }
/** F-1 with its work in a branch. What is not named in `lacks` is as the closing asks for it. */
async function worked(lacks) {
  const root = project()
  await approve(root)
  passed(await to(root, 'in_progress'))
  put(root, `${SPEC}/tasks.md`, readFileSync(join(root, SPEC, 'tasks.md'), 'utf8').replace('[ ]', '[x]'))
  await commit(root)
  await git(root, 'switch', '-qc', 'feat/work')
  put(root, 'work.txt', 'done\n')
  await commit(root)
  if (lacks !== 'review') await review(root)
  await commit(root)
  if (lacks === 'merge') await proof(root, '--full')
  await git(root, 'switch', '-q', 'main')
  if (lacks !== 'merge') await git(root, 'merge', '-q', '--no-ff', '-m', 'receive', 'feat/work')
  else { await git(root, 'checkout', 'feat/work', '--', 'progress'); await commit(root) } // the review is known here, and the work is not
  if (lacks !== 'checks' && lacks !== 'merge') await proof(root, ...(lacks === 'full' ? [] : ['--full']))
  return root
}

beforeAll(async () => {
  program = build()
  const root = join(place, 'ready')
  await must(ROOT, program, 'export', '--root', ROOT, root, '--modules', 'factory')
  const manifest = JSON.parse(readFileSync(join(root, '.agents/agentic.json'), 'utf8'))
  put(root, '.agents/agentic.json', { ...manifest, hooks: [], verification: { require_full_before_done: true } })
  put(root, LIST, { features: [{ id: 'F-1', name: 'work', status: 'pending', sdd: true }] })
  put(root, `${SPEC}/requirements.md`, '### R1 — Sail\nThe boat SHALL sail with wind.\n')
  put(root, `${SPEC}/design.md`, '# Design\nOne line in work.txt.\n')
  put(root, `${SPEC}/tasks.md`, '## Phase 1\n- [ ] T1 — Rig the boat (R1)\n')
  await git(root, 'init', '-q', '-b', 'main')
  passed(await to(root, 'spec_ready'))
  await commit(root)
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))

test('spec_changed_after_approval: it neither starts nor closes until it is approved again', async () => {
  const early = project()
  await approve(early)
  put(early, `${SPEC}/requirements.md`, '### R1 — Sail\nThe boat SHALL sail without wind.\n')
  refused(await to(early, 'in_progress'), 'approved requirements/design changed')
  expect(features(early)[0].status).toBe('spec_ready')
  await approve(early)
  passed(await to(early, 'in_progress'))

  const late = await worked()
  put(late, `${SPEC}/design.md`, '# Design\nTwo lines in work.txt.\n')
  refused(await to(late, 'done'), 'approved requirements/design changed')
  expect(features(late)[0].status).toBe('in_progress')
  await approve(late)
  passed(await to(late, 'done'))
}, 60_000)

test('a_start_without_any_approval: it is refused, and nothing is written', async () => {
  const root = project(), before = readFileSync(join(root, LIST), 'utf8')
  refused(await to(root, 'in_progress'), 'nobody has approved the spec of F-1')
  expect([readFileSync(join(root, LIST), 'utf8'), existsSync(join(root, PROOF))]).toEqual([before, false])
  await approve(root)
  passed(await to(root, 'in_progress'))
}, 60_000)

test('a_change_of_state_that_skips_a_step: it is refused, and nothing is written', async () => {
  const root = project()
  for (const [from, target] of [['pending', 'in_progress'], ['pending', 'done'], ['spec_ready', 'done']]) {
    put(root, LIST, { features: [{ id: 'F-1', name: 'work', status: from, sdd: true }] })
    const before = readFileSync(join(root, LIST), 'utf8')
    refused(await to(root, target), `illegal SDD transition: ${from} -> ${target}`)
    expect([from, target, readFileSync(join(root, LIST), 'utf8'), existsSync(join(root, PROOF))]).toEqual([from, target, before, false])
  }
}, 60_000)

test('a_waived_review_without_a_reason: it is refused and records nothing', async () => {
  const root = await worked('review'), before = readFileSync(join(root, PROOF), 'utf8')
  const waive = (...more) => flow(root, 'review', 'F-1', '--decision', 'waived', '--reviewer', 'Ada', '--evidence-ref', 'here', '--revision', 'feat/work', ...more)
  for (const more of [[], ['--reason', ' ']]) {
    refused(await waive(...more), '--reason, why it is waived')
    expect(readFileSync(join(root, PROOF), 'utf8')).toBe(before)
  }
  refused(await to(root, 'done'), 'nobody has reviewed it')
  passed(await waive('--reason', 'small'))
  expect(JSON.parse(readFileSync(join(root, PROOF), 'utf8')).review).toMatchObject({ decision: 'waived', reviewer: 'Ada', evidence_ref: 'here', reason: 'small' })
}, 60_000)

test('closing_needs_each_proof: with one of them missing it is not closed', async () => {
  const LACKS = { review: 'nobody has reviewed it', merge: 'has not received', checks: 'no whole run of the checks passed', full: 'no whole run of the checks passed' }
  for (const [lacks, why] of Object.entries(LACKS)) {
    const root = await worked(lacks), ran = await to(root, 'done')
    refused(ran, why)
    expect(ran.said.match(/^ {2}- /gm)).toHaveLength(1) // and nothing else is missing
    expect([lacks, features(root)[0].status]).toEqual([lacks, 'in_progress'])
  }
  const root = await worked()
  passed(await to(root, 'done'))
  expect(features(root)[0].status).toBe('done')
}, 60_000)

test('two_changes_of_state_at_once: both are written', async () => {
  const root = project(), ids = Array.from({ length: 8 }, (_, n) => `F-${n + 10}`)
  put(root, LIST, { features: ids.map((id) => ({ id, name: id.toLowerCase(), status: 'pending', sdd: false, notes: 'x'.repeat(50_000) })) })
  for (const ran of await Promise.all(ids.map((id) => to(root, 'blocked', id, '--reason', 'wait')))) passed(ran)
  expect(features(root).map((one) => one.status)).toEqual(ids.map(() => 'blocked'))
}, 60_000)
