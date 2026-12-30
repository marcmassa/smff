// FEAT-024, T35 and T36; FEAT-025, T8. A command of the states that is cut in the middle, or that finds what another wrote: nothing is lost,
// it can be repeated, and a hook does not run twice by itself.
import { beforeAll, expect } from 'bun:test'
import { beside, inode, locked, MANIFEST, ready, runner, world } from './gates.js'

let program
beforeAll(() => { program = ready() }, 280_000)
const LIST = 'feature_list.json', SPEC = 'specs/F-1-one', PROOF = 'progress/proofs/one.json', RECORD = 'progress/work/one.json'
const LOCK = 'progress/work/.workflow.lock', JOURNAL = 'progress/work/.transition-journal.json', RUNNER = 'hooks/run-hooks.sh', EVENT = 'on_review_start'
const OFF = { approval: false, checks: false, merged: false, review: false }, START = { format_version: 1, feature_id: 'F-1', since: null }
const ID = ['--feature-id', 'F-1'], APPROVE = ['workflow-approve', ...ID, '--reviewer', 'Éva', '--evidence-ref', 'chat']
const to = (target, reason) => ['workflow-transition', ...ID, '--target', target, ...(reason ? ['--reason', reason] : [])]
const WAIVE = ['workflow-review', ...ID, '--reviewer', 'Éva', '--evidence-ref', 'chat', '--decision', 'waived', '--reason', 'owner']
const HOOK = ['workflow-run-hook', ...ID, '--event', EVENT]
const recover = (event = EVENT, evidence = 'chat') => ['workflow-recover', ...ID, '--event', event, '--authorized-by', 'Éva', '--evidence-ref', evidence]

function project(feature, more = {}) {
  const at = world()
  at.setup([], { proofs: OFF, ...more })
  at.write(LIST, { features: [{ id: 'F-1', name: 'one', sdd: false, status: 'in_progress', proofs: 1, ...feature }] })
  if (feature.sdd) for (const [name, text] of Object.entries({ requirements: 'requirements\n', design: 'design\n', tasks: '- [x] T1 one\n' })) at.write(`${SPEC}/${name}.md`, text)
  return at
}
const SPECIFIED = { sdd: true, status: 'spec_ready' }
const feature = (at) => at.json(LIST).features[0]
const order = ([name, ...words]) => [program, name, '--root', '.', ...words]
const passes = (at, words) => at.run(order(words))
async function refused(at, words, why) {
  const ran = await at.run(order(words), { code: 1 })
  expect([ran.out, ran.err]).toEqual(['', expect.stringContaining(why)])
}
const sound = (at) => passes(at, ['workflow-check'])
const free = (at) => { const leave = locked(at.path(LOCK)); expect(leave).not.toBeNull(); leave() }

/** It is killed as soon as `file` has been written: what it had left to write is not there. */
async function cut(at, file, words) {
  const before = inode(at.path(file)), job = at.start(order(words)), end = Date.now() + 20_000
  while (inode(at.path(file)) === before && Date.now() < end);
  job.kill('SIGKILL')
  await job.ended
  expect(inode(at.path(file))).not.toBe(before)
  free(at)
}

beside('a_decision_that_is_cut_once_written_is_whole', async () => {
  await using at = project(SPECIFIED)
  await cut(at, LIST, APPROVE)
  expect(feature(at).spec_approval.reviewer).toBe('Éva')
  await sound(at)
  await cut(at, LIST, to('blocked', 'why'))
  expect(feature(at)).toMatchObject({ status: 'blocked', blocked_from: 'spec_ready' })
  await sound(at)
  await using other = project({})
  other.write(PROOF, START)
  await cut(other, PROOF, WAIVE)
  expect(other.json(PROOF).review.decision).toBe('waived')
  await sound(other)
})

// The runner of the project itself: the program that starts it is its parent, and dies before or after the hook did its work.
const DYING = (work) => `#!/bin/sh\n${work}touch in\nread line < go\nkill -9 $PPID\n`
async function dies(at, work, words) {
  const go = await at.pipe('go')
  at.write(RUNNER, DYING(work), 0o755)
  const job = at.start(order(words))
  while (!at.has('in') && job.exitCode === null) await Bun.sleep(5)
  free(at) // a hook can take as long as it wants, and others work meanwhile
  go()
  expect((await job.ended).signal).toBe('SIGKILL')
  at.write(RUNNER, '#!/bin/sh\necho again >> count\n', 0o755)
}
const hooks = (event = EVENT) => ({ hooks: [{ event, script: 'hooks/fixture.sh', description: 'é | Ω', on_failure: 'error' }] })

beside('a_hook_that_was_cut_is_not_run_again_until_a_person_says_so', async () => {
  const ways = {
    before: ['started', '', (at) => dies(at, '', HOOK)],
    after: ['started', 'once\n', (at) => dies(at, 'echo once >> count\n', HOOK)],
    settled: ['failed', 'once\n', async (at) => {
      at.write(RUNNER, runner(), 0o755)
      at.write('hooks/fixture.sh', '#!/bin/false\necho once >> count; exit 8\n', 0o755)
      await at.run(order(HOOK), { code: 1 })
    }],
  }
  for (const [way, [state, count, make]] of Object.entries(ways)) {
    await using at = project({}, hooks())
    await make(at)
    await refused(at, ['workflow-check'], 'workflow-recover')
    expect([way, feature(at).pending_hook.state]).toEqual([way, state])
    await refused(at, HOOK, 'workflow-recover')
    await refused(at, recover('wrong'), 'not pending')
    await refused(at, recover(EVENT, ' '), 'authorizer')
    await cut(at, LIST, recover())
    expect(feature(at).last_hook_recovery.decision).toBe('human-confirmed-no-automatic-rerun')
    expect(feature(at).pending_hook).toBeUndefined()
    await sound(at)
    expect([way, at.has('count') ? at.read('count') : '']).toEqual([way, count])
  }
})

beside('a_change_of_state_that_is_cut_before_its_hook_says_which_hook_it_lacks', async () => {
  await using at = project({ status: 'pending' }, hooks('on_spec_approved'))
  await dies(at, '', to('in_progress'))
  await refused(at, ['workflow-check'], 'workflow-recover')
  expect([at.has('count'), feature(at).status, feature(at).pending_hook.target]).toEqual([false, 'in_progress', 'in_progress'])
})

beside('the_mark_of_a_hook_goes_in_the_record_of_a_feature_that_has_one', async () => {
  await using at = project({}, hooks())
  at.write(RECORD, { untouched: true })
  await dies(at, '', HOOK)
  await refused(at, HOOK, 'workflow-recover')
  expect(at.json(RECORD)).toMatchObject({ untouched: true, pending_hook: { state: 'started' } })
  expect(feature(at).pending_hook).toBeUndefined()
  at.write(RECORD, { untouched: true })
  at.write(RUNNER, '#!/bin/sh\nexit 0\n', 0o755)
  await passes(at, HOOK)
  expect(at.json(RECORD)).toEqual({ untouched: true })
})

/** A repository whose Git, the first time that it is asked for `word`, puts `text` in `file`: as a person who edits it by hand in the middle. */
async function edited(at, word, file, text) {
  const git = Bun.which('git')
  await at.git('init', '-q', '-b', 'main')
  await at.git('add', '-A')
  await at.git('commit', '-qm', 'start')
  at.write('../newer', text)
  at.write('../tools/git', `#!/bin/sh\ncase " $* " in *' ${word} '*) asked=1 ;; esac\nif [ "$asked" ] && [ ! -e '${at.base}/edited' ]; then touch '${at.base}/edited'; mkdir -p "$(dirname '${at.path(file)}')"; cp '${at.base}/newer' '${at.path(file)}'; fi\nexec '${git}' "$@"\n`, 0o755)
}

beside('a_start_that_finds_the_list_changed_writes_nothing_and_can_be_repeated', async () => {
  // While it judges, and while it writes the proof of the start.
  for (const word of ['for-each-ref', 'merge-base']) {
    await using at = project(SPECIFIED)
    const newer = `${at.read(LIST)}  \n`
    await edited(at, word, LIST, newer)
    await refused(at, to('in_progress'), 'changed since')
    expect([at.has('../edited'), at.read(LIST), at.has(JOURNAL)]).toEqual([true, newer, false])
    expect(JSON.parse((await passes(at, to('in_progress'))).out).status).toBe('in_progress')
    expect(feature(at).status).toBe('in_progress')
  }
})

beside('a_start_that_finds_the_proof_changed_does_not_write_over_the_review', async () => {
  await using at = project({ status: 'pending' })
  await edited(at, 'for-each-ref', PROOF, JSON.stringify({ ...START, review: { decision: 'approved' } }))
  await refused(at, to('in_progress'), 'changed after validation')
  expect([at.json(PROOF).review, feature(at).status, at.has(JOURNAL)]).toEqual([{ decision: 'approved' }, 'pending', false])
})

beside('an_approval_or_a_block_never_writes_over_what_another_wrote', async () => {
  // A list that takes a while to read. The edit falls in some moment of the command: those that come after it was read are refused.
  for (const words of [APPROVE, to('blocked', 'why')]) {
    await using at = project({ ...SPECIFIED, notes: 'x'.repeat(3_000_000) })
    const old = at.read(LIST), newer = old.replace('"notes"', '"theirs":true,"notes"'), began = Date.now()
    await passes(at, words)
    // The time of the last one, for a computer that others load meanwhile.
    let whole = Date.now() - began, refusals = 0
    for (let turn = 0; turn < 40 && refusals < 2; turn++) {
      at.write(LIST, old)
      const start = Date.now(), job = at.start(order(words))
      await Bun.sleep(whole * (0.3 + 0.05 * (turn % 12)))
      if (job.exitCode !== null) { whole *= 0.8; continue }
      at.write('../newer', newer)
      await at.run(['mv', '../newer', LIST])
      const ran = await job.ended
      whole = Date.now() - start
      expect(at.read(LIST)).toContain('"theirs"')
      if (ran.code === 1) {
        expect(ran.err).toContain('changed since')
        expect(at.read(LIST) === newer).toBe(true)
        refusals++
      }
    }
    expect([words[0], refusals]).toEqual([words[0], 2])
  }
})

beside('a_change_of_state_that_is_cut_between_the_proof_and_the_list_is_repeated', async () => {
  for (const [old, target] of [['pending', 'in_progress'], ['in_progress', 'done'], ['done', 'in_progress']]) {
    for (const where of ['proof', 'list']) {
      await using at = project({ status: old, proofs: old === 'pending' ? undefined : 1, notes: 'x'.repeat(50_000) })
      if (old !== 'pending') at.write(PROOF, old === 'done' ? { ...START, closed: {} } : START)
      const words = to(target, 'again')
      if (where === 'list') await cut(at, LIST, words)
      else {
        // The system kills it when it writes a file of more than 8 KB, which is the list: the proof is written already.
        const ran = await at.run(['bash', '-c', 'ulimit -c 0; ulimit -f 8; exec "$@"', 'bash', ...order(words)], { code: -1 })
        expect(ran.signal).toBe('SIGXFSZ')
        free(at)
      }
      const what = [old, where]
      expect([...what, feature(at).status, 'closed' in at.json(PROOF), at.has(JOURNAL)]).toEqual([...what, where === 'proof' ? old : target, target === 'done', false])
      if (where === 'proof') expect(JSON.parse((await passes(at, words)).out).status).toBe(target)
      else await refused(at, words, 'must change status')
      expect(feature(at).status).toBe(target)
      await sound(at)
    }
  }
})

beside('each_command_that_writes_waits_for_the_one_that_is_writing', async () => {
  const pending = { pending_hook: { event: EVENT, target: 'in_progress', state: 'failed', recovery: 'human-confirmation-required' } }
  const all = [[SPECIFIED, LIST, APPROVE], [{}, LIST, to('blocked', 'why')], [{}, PROOF, WAIVE], [pending, LIST, recover()], [{}, 'count', HOOK]]
  for (const [start, file, words] of all) {
    await using at = project(start, hooks())
    at.write(RUNNER, '#!/bin/sh\necho once >> count\n', 0o755)
    if (file === PROOF) at.write(PROOF, START)
    at.write(LOCK)
    const before = inode(at.path(file)), leave = locked(at.path(LOCK)), job = at.start(order(words))
    await Bun.sleep(400)
    expect([words[0], job.exitCode, inode(at.path(file))]).toEqual([words[0], null, before])
    leave()
    expect([words[0], (await job.ended).code, inode(at.path(file)) === before]).toEqual([words[0], 0, false])
  }
})
