// FEAT-024, R2, R5 and R6; FEAT-025, T9. A feature from pending to done with the real commands, when every entry of the project calls the program.
import { beforeAll, expect } from 'bun:test'
import { createHash } from 'node:crypto'
import { existsSync, readFileSync, renameSync, symlinkSync } from 'node:fs'
import { alive, beside, MANIFEST, SOURCE, until } from './gates.js'
import { audit, BOOT, build, close, DONE, FULL, ID, KEPT, LIST, NAME, prepare, PROOF, QUEUE, receive, RESULTS, SPEC, start, story, WAITING } from './story.js'
import expected from './rs-story.json'

beforeAll(() => prepare(), 280_000)

/** After the feature: the main line is verified, a hook of Git verifies another branch, and that one is merged and a third one is not. */
async function factory(at) {
  const main = await at.head('main'), ran = await at.step('verify')
  expect(ran.out).toContain(`[PASS] full verification of ${main.slice(0, 12)}`)
  expect(ran.out).toContain(`judged by the commit, with its own program ${at.source}`)
  await at.verified(main)
  const route = async (branch, from, text) => {
    if (branch) await at.g('switch', '-qc', branch, from)
    at.write('route.txt', `${text}\n`)
    return at.save(text)
  }
  const conflict = await route('reef', 'main', 'west'), first = await route('sea', 'main', 'east')
  await at.step('verify', '--queue')
  expect(at.json(QUEUE).map((one) => one.commit)).toEqual([first])
  await at.step('verify', '--install-hooks')
  for (const hook of ['post-commit', 'post-merge']) expect(at.read(`.git/hooks/${hook}`)).toContain('./.agents/bootstrap.sh verify --queue --start')
  // The hook starts the worker. Of the two commits that wait only the last one runs, and the other has no pass of its own.
  const tip = await route(null, null, 'east then north')
  await at.drained(tip)
  expect(at.read('../verify/drain.log')).toContain(`${first.slice(0, 12)} is contained`)
  expect(Object.keys(at.results()).sort()).toEqual([main, tip].sort())
  await at.verified(tip)
  expect((await at.step('verify', '--status')).out).toContain(`[PASS] ${tip.slice(0, 12)}`)
  await at.step('integrate', '--queue', 'sea')
  expect(at.json(WAITING).map((one) => one.branch)).toEqual(['sea'])
  expect((await at.step('integrate', '--drain')).out).toContain('not verified again')
  expect(at.json(WAITING)).toEqual([])
  await at.g('switch', '-q', 'main')
  const received = await at.head('main')
  expect(await at.g('show', '-s', '--format=%P', received)).toBe(`${main} ${tip}`)
  expect(await at.head('main^{tree}')).toBe(await at.head('sea^{tree}'))
  expect(at.read('route.txt')).toBe('east then north\n')
  expect((await at.step('integrate', 'reef', { code: 1 })).out).toContain('reef does not merge cleanly into main')
  expect(await at.head('main')).toBe(received)
  expect(Object.keys(at.results()).sort()).toEqual([main, tip].sort())
  return { [main]: 'done', [tip]: 'verified', [received]: 'merge', [conflict]: 'conflict' }
}

beside('a_feature_goes_from_pending_to_done_and_the_main_line_is_verified_and_receives_another', async () => {
  await using at = await story()
  await start(at)
  await build(at)
  await receive(at)
  await close(at)
  expect(await audit(at, await factory(at))).toEqual(expected)
  const said = await at.call([BOOT, 'on-agent', '--hook-input'], { input: JSON.stringify({ session_id: 'boat', hook_event_name: 'SessionStart' }) })
  expect([said.out, said.err, at.events().at(-1).event]).toEqual(['', '', 'session started'])
  at.untouched()
})

// The check of the delivery fails once the run began: with the program there, or when it went away in the middle.
const FAILS = `
case "\${STORY_FAILURE:-}" in
    missing) mv "$SMFF_PROGRAMS" "$SMFF_PROGRAMS.away" && exit 17 ;;
    ordinary) exit 17 ;;
esac`

beside('a_run_that_fails_takes_the_pass_away_even_if_its_program_goes_in_the_middle', async () => {
  await using at = await story(FAILS)
  const refused = async () => expect((await at.flow('validate', ...DONE, { code: 1 })).err).toContain('no whole run of the checks passed on main')
  await start(at)
  await build(at)
  await receive(at)
  // The commits of the review and of the merge have the code of the last run, so its pass is theirs.
  const main = await at.head('main'), [old] = Object.values(at.json(KEPT))
  expect(old.commit).not.toBe(main)
  expect(old.full).toBe(true)
  await at.flow('validate', ...DONE)
  const gone = await at.step('check.sh', ...FULL, { code: 1, STORY_FAILURE: 'missing' })
  expect(gone.out).toContain('[FAIL] sail-delivery')
  expect([existsSync(at.store), existsSync(`${at.store}.away`)]).toEqual([false, true])
  renameSync(`${at.store}.away`, at.store)
  expect(await at.head()).toBe(main)
  expect(at.calls()).toContain(`delivery ${main}`)
  expect(at.has(KEPT) ? at.json(KEPT) : {}).toEqual({})
  await refused()
  // The same with the program there.
  await at.step('check.sh', ...FULL)
  expect(Object.values(at.json(KEPT))).toEqual([expect.objectContaining({ commit: main, full: true })])
  await at.flow('validate', ...DONE)
  const failed = await at.step('check.sh', ...FULL, { code: 1, STORY_FAILURE: 'ordinary' })
  expect(failed.out).toContain('[FAIL] sail-delivery')
  await refused()
  expect(at.json(KEPT)).toEqual({})
})

beside('a_branch_that_asks_for_another_program_is_neither_verified_nor_merged', async () => {
  await using at = await story()
  const main = await at.head('main'), another = 'b'.repeat(64), record = at.json('.harness/installed.json')
  await at.g('switch', '-qc', 'new-program')
  at.write(SOURCE, `${another}\n`)
  record.files[SOURCE].sha256 = createHash('sha256').update(`${another}\n`).digest('hex')
  at.write('.harness/installed.json', record)
  await at.save('it asks for another program')
  await at.g('switch', '-q', 'main')
  for (const words of [['verify'], ['verify', '--status'], ['integrate']]) {
    const { out, err } = await at.call([BOOT, ...words, 'new-program'], { code: 2 })
    expect([words, out + err]).toEqual([words, expect.stringContaining(`./rs/build.sh ${another}`)])
    expect([await at.head('main'), at.has(RESULTS), at.calls()]).toEqual([main, false, []])
  }
})

const JOURNAL = '.harness/backups/interrupted/journal.json', LAUNCHER = '.agents/program/run.sh', RECORD = '.harness/installed.json', OTHER = 'b'.repeat(64)
/** Why no entry can answer: what is done to the project, the order that each one has to print, and what of the entries it does not stop. */
const STATES = {
  without_its_program: () => ({ env: { SMFF_PROGRAMS: '/nowhere/programs' }, order: (at) => `./rs/build.sh ${at.source}` }),
  with_the_program_of_another_version(at) {
    const record = at.json(RECORD)
    at.write(SOURCE, `${OTHER}\n`)
    record.files[SOURCE].sha256 = createHash('sha256').update(`${OTHER}\n`).digest('hex')
    at.write(RECORD, record)
    return { order: () => `./rs/build.sh ${OTHER}` }
  },
  in_an_update_that_was_cut(at) {
    at.write(JOURNAL, { state: 'started' })
    return { order: (at) => `update-restore '${at.root}'`, works: true }
  },
  in_an_update_that_was_cut_before_its_launcher(at) {
    at.write(JOURNAL, { state: 'started' })
    at.write(LAUNCHER, `${at.read(LAUNCHER)}\n`)
    return { order: () => 'update-restore ' }
  },
}
const PASS = 'a pass that was kept'
for (const [name, made] of Object.entries(STATES)) {
  beside(`each_entry_refuses_before_it_does_anything_${name}`, async () => {
    await using at = await story()
    const id = ['--feature-id', ID], hook = [...id, '--event', 'on_review_start'], person = [...id, '--reviewer', 'Ada', '--evidence-ref', 'x'], edit = ['on-edit', '--file', 'sail.txt']
    at.write(`${SPEC}/design.md`, 'design\n')
    at.write('sail.txt', 'wind\n')
    const head = await at.save('it sails')
    await at.call(['./check.sh', ...FULL])
    const pass = at.read(KEPT), began = `began ${head}`
    expect([PASS, Object.values(JSON.parse(pass))]).toEqual([PASS, [expect.objectContaining({ commit: head, full: true })]])
    const { env = {}, order, works } = made(at)
    const left = async () => [at.read(LIST), at.calls(), at.read(KEPT), await at.head('main'), ...[RESULTS, QUEUE, WAITING, PROOF, '.git/hooks/post-commit', '../other', 'outcomes'].map(at.has)]
    const before = await left()
    const no = async (words, code = 2, more = {}) => {
      const { out, err } = await at.call(words, { code, ...env, ...more })
      expect([words, out, err]).toEqual([words, '', expect.stringContaining(order(at))])
      expect([words, await left()]).toEqual([words, before])
    }
    for (const words of [
      ['workflow-check'], ['workflow-validate', ...id, '--target', 'spec_ready'], ['workflow-transition', ...id, '--target', 'spec_ready'], ['workflow-approve', ...person],
      ['workflow-review', ...person, '--decision', 'approved'], ['workflow-run-hook', ...hook], ['workflow-recover', ...hook, '--authorized-by', 'Ada', '--evidence-ref', 'x'],
      ['workflow-digest', '--spec-dir', SPEC], ['spec-digest', SPEC], ['phase-checks', '--feature-name', NAME], ['suggest-checks'], ['verify'], ['verify', '--status'], ['verify', '--queue'],
      ['verify', '--install-hooks'], ['integrate', 'main'], ['integrate', '--drain'], ['proof-run', 'begin', at.root], ['proof-run', 'end', at.root, began, '0', '--full'], ['check-turn', 'touch', 'outcomes'],
      ['project-checks'], ['brief'], ['panel'], ['next-phase', ...id], ['export', '../other'], ['program', 'verify'],
    ]) await no([BOOT, ...words])
    // Also when the environment says that the project is another one.
    for (const words of [['./check.sh', ...FULL], ['hooks/run-hooks.sh', 'on_spec_created'], ['.githooks/pre-commit'], ['.agents/skills/sync-skills.sh']]) await no(words, 2, { ROOT_DIR: at.base })
    // The hooks of a CLI stop nobody, and the person sees why.
    await no([BOOT, ...edit], works ? 2 : 1)
    await no([BOOT, ...edit, '--hook-input'], 0)
    await no([BOOT, 'on-run-end', '--hook-input'], 0)
    for (const words of [[...edit, '--reply-json'], ['on-edit', '--hook-input', '--reply-json'], ['program', ...edit, '--reply-json']]) {
      const { out, err } = await at.call([BOOT, ...words], env)
      expect([words, out, err]).toEqual([words, '{}\n', expect.stringContaining(order(at))])
    }
    expect(await at.call([BOOT, 'on-agent', '--hook-input'], { input: '{"session_id": "a", "hook_event_name": "SessionStart"}', ...env })).toMatchObject({ code: 0, out: '', err: '' })
    for (const words of [['help'], ['version'], ['program', '--version']]) works ? await at.call([BOOT, ...words], env) : await no([BOOT, ...words])
    expect(await left()).toEqual(before)
    // The end of a run that failed: nobody can write it, and the pass is not left as good.
    for (const words of [['proof-run'], ['program', 'proof-run']]) {
      at.write(KEPT, pass)
      expect((await at.call([BOOT, ...words, 'end', at.root, began, '1'], { code: 2, ...env })).err).toContain(order(at))
      expect([words, at.has(KEPT) ? at.json(KEPT) : {}]).toEqual([words, {}])
    }
    expect(at.json(MANIFEST).quality_checks).toHaveLength(4)
  })
}

const HOLD = `
if [ -n "\${STORY_HELD:-}" ]; then echo $$ > "$STORY_HELD.new"; mv "$STORY_HELD.new" "$STORY_HELD"; exec sleep 100; fi`
beside('a_signal_to_the_number_that_the_person_started_stops_a_verification_and_a_merge_with_their_checks', async () => {
  await using at = await story(HOLD)
  at.write('sail.txt', 'wind\n')
  const main = await at.save('it sails')
  await at.g('switch', '-qc', 'sea')
  at.write('route.txt', 'east\n')
  const tip = await at.save('a route')
  await at.g('switch', '-q', 'main')
  for (const [n, [signal, code, ...words]] of [['SIGTERM', 143, 'verify'], ['SIGINT', 130, 'integrate', 'sea'], ['SIGTERM', 143, 'integrate', 'sea'], ['SIGHUP', 129, 'integrate', 'sea']].entries()) {
    const held = `${at.base}/held${n}`, job = at.start([BOOT, ...words], { STORY_HELD: held })
    await until(() => existsSync(held), 'no check began')
    const pid = Number(readFileSync(held, 'utf8'))
    expect(alive(pid)).toBe(true)
    job.kill(signal)
    expect([words, signal, (await job.ended).code]).toEqual([words, signal, code])
    await until(() => !alive(pid), `the check of ${words.join(' ')} goes on`)
    expect([await at.head('main'), await at.g('status', '--porcelain'), at.has('route.txt'), at.has(RESULTS) ? Object.values(at.results()).filter((row) => row.result === 'pass') : []]).toEqual([main, '', false, []])
  }
  await at.call([BOOT, 'integrate', 'sea'])
  expect([await at.g('show', '-s', '--format=%P', 'main'), at.read('route.txt')]).toEqual([`${main} ${tip}`, 'east\n'])
  at.untouched()
})

beside('the_hook_before_a_commit_refuses_a_large_file_or_that_it_cannot_look_and_says_why', async () => {
  await using at = await story()
  const absent = { SMFF_PROGRAMS: `${at.store} absent` }, commit = (code, more = {}) => at.call(['git', 'commit', '-qm', 'more'], { code, ...more })
  for (const hooks of ['.githooks', '.git/hooks']) {
    if (hooks === '.git/hooks') symlinkSync('../../.githooks/pre-commit', at.path('.git/hooks/pre-commit'))
    await at.g('config', 'core.hooksPath', hooks)
    at.write('large.txt', 'x'.repeat(20_001))
    await at.g('add', '-A')
    const head = await at.head()
    expect((await commit(1)).err).toMatch(/large\.txt[^]*20,001 bytes/)
    at.write('large.txt', `${hooks}\n`)
    await at.g('add', '-A')
    expect((await commit(1, absent)).err).toContain(`./rs/build.sh ${at.source}`)
    renameSync(at.path(BOOT), at.path('away'))
    expect((await commit(1)).err).toContain('Commit blocked: ')
    renameSync(at.path('away'), at.path(BOOT))
    expect(await at.head()).toBe(head)
    await commit(0)
    expect(await at.head()).not.toBe(head)
  }
})
