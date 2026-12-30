// FEAT-024, R5; FEAT-023, R8; FEAT-025, T9. Without its judge nothing passes: a project that asks for another program, or whose update was
// cut, gets no answer of a gate, not even one that was kept, and nothing of it is written. And the log has nothing of what a session says.
// The program that judges, at each write of an update and by each name: rs/{kernel,update}/tests/unit.
import { beforeAll, expect } from 'bun:test'
import { chmodSync, readdirSync, readFileSync, renameSync, rmSync, statSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { beside, CACHE, MANIFEST, MODULES, SOURCE } from './gates.js'
import { A, B, factory, prepared, program, RESULTS } from './factory.js'
import { EVENTS, KEPT } from './merges.js'
import { ROOT } from './git.js'

beforeAll(prepared, 280_000)
const LIST = 'feature_list.json', SPEC = 'specs/F-1-one', ID = ['--feature-id', 'F-1'], WHO = ['--reviewer=Éva', '--evidence-ref', 'réf']
const BACKUPS = '.harness/backups', BLOCK = [...ID, '--target', 'blocked', '--reason=x'], HOOK = [...ID, '--event', 'on_review_start']

/** Each gate, with words that it would answer. `check-turn` works where it is; the others are told the project. */
function* forms(root, began) {
  yield ['check-turn', 'touch', 'ran']
  yield ['proof-run', 'begin', root]
  yield ['proof-run', 'end', root, began, '0', '--full']
  for (const [name, ...words] of [
    ['project-checks'], ['phase-checks', '--json'], ['on-edit', '--file', 'a.txt'], ['on-edit', '--reply-json', '--file', 'a.txt'],
    ['spec-digest', '--spec-dir', SPEC], ['workflow-check'], ['workflow-validate', ...BLOCK], ['workflow-transition', ...BLOCK], ['workflow-approve', ...ID, ...WHO],
    ['workflow-review', ...ID, ...WHO, '--decision', 'approved'], ['workflow-recover', ...HOOK, '--authorized-by=A', '--evidence-ref=x'], ['workflow-run-hook', ...HOOK],
    ['verify'], ['verify', '--status'], ['verify', '--queue'], ['verify', '--drain'], ['verify', '--install-hooks'], ['verify', '--start'],
    ['integrate', 'topic'], ['integrate', '--queue', 'topic'], ['integrate', '--status'], ['integrate', '--drain'],
  ]) yield [name, '--root', root, ...words]
  yield ['check-worker', 'phase', root, root, join(root, 'outcomes')]
}

/** A project where each gate has an answer that was kept: its start, and how its whole run began. */
async function answered() {
  const at = await factory()
  for (const [name, text] of Object.entries({ requirements: 'requirements\n', design: 'design\n', tasks: '- [x] T1 one\n' })) at.write(`${SPEC}/${name}.md`, text)
  at.write(LIST, { features: [{ id: 'F-1', name: 'one', sdd: true, status: 'spec_ready' }] })
  at.write(MANIFEST, { quality_checks: [{ id: 'unit', command: ['touch', 'ran'], paths: ['a.txt'], when: ['edit', 'phase', 'delivery'], cache: true }] })
  at.write('.git/info/exclude', '/.harness/\n/ran\n')
  await at.smff('workflow-approve', ...ID, ...WHO)
  await at.smff('workflow-transition', ...ID, '--target', 'in_progress')
  await at.git('add', '-A')
  const head = await at.commit({}, 'a feature that began')
  await at.git('branch', 'topic')
  const began = (await at.run([program, 'proof-run', 'begin', at.root])).out.trim()
  expect(began).toBe(`began ${head}`)
  await at.run([program, 'proof-run', 'end', at.root, began, '0', '--full'])
  expect(Object.keys(at.json(KEPT))).toHaveLength(1)
  at.write(RESULTS, { [head]: { result: 'pass', judge: 'commit', program: A, tree: await at.head('HEAD^{tree}') } })
  expect(await at.verify('--status')).toContain('[PASS]')
  expect((await at.smff('workflow-check')).err).toBe('')
  await at.smff('project-checks')
  expect(Object.keys(at.json(CACHE))).toContain('unit')
  rmSync(at.path('ran'))
  await at.smff('project-checks')
  expect(at.has('ran')).toBe(false) // with its program, the pass is used
  return { at, began, head }
}

/** What the gates write: the kept answers, proofs, branches, queue, feature and hooks, and what a check would leave. */
function snapshot(at) {
  const found = {}
  const look = (path) => {
    const info = statSync(path, { throwIfNoEntry: false })
    if (info?.isDirectory()) for (const name of readdirSync(path)) look(join(path, name))
    else if (info?.isFile()) found[path] = readFileSync(path, 'latin1')
  }
  for (const name of ['../verify', '.git/smff', '.git/refs', '.git/hooks', 'progress', '.harness', LIST, 'outcomes', 'ran', '../ran']) look(at.path(name))
  return found
}

async function refused({ at, began, head }, why, edit) {
  const before = snapshot(at)
  for (const words of forms(at.root, began)) {
    const reply = words.includes('--reply-json'), ran = await at.run([program, ...words], { code: null })
    expect([words, ran.code, ran.out, ran.err]).toEqual([words, reply ? 0 : words[0] === 'on-edit' ? edit : 2, reply ? '{}\n' : '', expect.stringContaining(why)])
    expect(ran.err).not.toContain('panic')
    expect([words, snapshot(at)]).toEqual([words, before])
  }
  // A run that failed takes its pass away also when who calls is refused.
  const text = at.read(KEPT), others = Object.fromEntries(Object.entries(JSON.parse(text)).filter(([, run]) => run.commit !== head))
  expect(Object.keys(others)).toHaveLength(Object.keys(JSON.parse(text)).length - 1)
  for (const status of ['1', '7']) {
    at.write(KEPT, text)
    const ran = await at.run([program, 'proof-run', 'end', at.root, began, status], { code: 2 })
    expect([ran.out, ran.err, at.json(KEPT)]).toEqual(['\n', expect.stringContaining(why), others])
    expect(snapshot(at)).toEqual({ ...before, [at.path(KEPT)]: at.read(KEPT) })
  }
}

beside('a_file_that_changed_since_the_pass_is_checked_again_by_each_gate', async () => {
  const { at } = await answered()
  await using _ = at
  for (const [index, words] of [['phase-checks'], ['on-edit', '--file', 'a.txt'], ['project-checks']].entries()) {
    at.write('a.txt', `${index}`)
    const ran = await at.smff(...words)
    expect(ran.out + ran.err).not.toContain('inputs unchanged')
    expect([words, at.has('ran')]).toEqual([words, true])
    rmSync(at.path('ran'))
  }
})

beside('no_gate_answers_in_a_project_that_asks_for_another_program', async () => {
  const kept = await answered()
  await using at = kept.at
  at.write(SOURCE, `${B}\n`)
  at.record()
  await refused(kept, `needs the program ${B}`, 1)
  expect((await at.run([program, 'proof-run', 'begin', at.root], { code: 2 })).err).toContain(`./rs/build.sh ${B}`)
})

beside('no_gate_answers_in_a_project_whose_update_was_cut', async () => {
  const kept = await answered()
  await using at = kept.at
  at.write(`${BACKUPS}/interrupted/journal.json`, { state: 'started' })
  await refused(kept, 'was cut and not finished', 2)
  at.write(SOURCE, `${B}\n`)
  at.record()
  const said = (await at.run([program, 'proof-run', 'begin', at.root], { code: 2 })).err // also for another program, and as a shell reads it
  expect([said, said]).toEqual([expect.stringContaining('was cut and not finished'), expect.stringContaining(`update-restore '${at.root}'`)])
})

beside('a_journal_of_an_update_that_nobody_can_read_is_not_taken_for_one_that_ended', async () => {
  await using at = await factory()
  const name = `${BACKUPS}/one/journal.json`, journal = at.path(name), whole = { id: 'one', state: 'complete' }
  const judged = () => at.run([program, 'proof-run', 'begin', '.'])
  const no = async (why) => expect((await at.run([program, 'proof-run', 'begin', '.'], { code: 2 })).err).toMatch(why)
  at.write(name, whole)
  await judged()
  for (const text of ['', '{"state": ', '[]', '{}', { ...whole, state: 'other' }, { ...whole, state: ['complete'] }]) {
    at.write(name, text)
    await no(/may be half done: .*update-restore/)
  }
  rmSync(journal)
  await judged() // without one it changed nothing
  await at.run(['mkfifo', journal])
  await no(/may be half done/)
  rmSync(journal)
  symlinkSync(at.path('check.sh'), journal)
  await no(/may be half done/)
  rmSync(journal)
  at.write(name, whole)
  await judged()
  chmodSync(journal, 0)
  await no(/may be half done.*Permission denied/)
  chmodSync(journal, 0o600)
  at.write(name, { ...whole, state: 'started' })
  let folder = 'one'
  const called = (other) => { renameSync(at.path(`${BACKUPS}/${folder}`), at.path(`${BACKUPS}/${other}`)); folder = other }
  for (const other of ['x.restored-', 'x.restored-a']) {
    called(other)
    await no(/was cut/)
  }
  called('x.restored-12')
  await judged()
  chmodSync(at.path(BACKUPS), 0)
  try { await no(/Permission denied/) } finally { chmodSync(at.path(BACKUPS), 0o700) }
})

beside('nothing_that_a_session_says_is_written_in_the_log', async () => {
  // The fields of the hooks of each CLI, all of them with the same secret.
  const both = 'session_id cwd transcript_path', agent = 'agent_id agent_type prompt_id turn_id model permission_mode'
  const inputs = {
    SessionStart: `${both} scratchpad_dir source model session_title permission_mode`,
    SubagentStart: `${both} scratchpad_dir ${agent}`,
    SubagentStop: `${both} scratchpad_dir ${agent} stop_hook_active effort context_window agent_transcript_path last_assistant_message background_tasks session_crons workspace_roots`,
    SessionEnd: `${both} scratchpad_dir reason`,
  }
  await using at = await factory()
  const secret = 'hunter2-the-merger'
  let lines = 0
  for (const [event, fields] of Object.entries(inputs)) {
    const given = Object.fromEntries([...fields.split(' '), secret, 'feature', 'session', 'id', 'type', 'worktree'].map((name) => [name, secret]))
    const began = performance.now()
    const ran = await at.smff('on-agent', '--hook-input', { input: JSON.stringify({ ...given, hook_event_name: event, ...(given.agent_type && { agent_type: 'backend-implementer' }) }) })
    expect([ran.out, ran.err, performance.now() - began < 2000]).toEqual(['', '', true]) // R8
    expect(at.read(EVENTS).trim().split('\n')).toHaveLength(++lines)
  }
  expect(at.read(EVENTS)).not.toContain(secret)
})
