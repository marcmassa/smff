// FEAT-024, R2 to R8; FEAT-025, T9. `integrate` and its queue when it is killed or stopped, and when the main line, a pass or a file changes
// in the middle: the main line is at the commit of before or at the whole merge, and what waits is not lost. A Git of the test stops the
// program at each point, so nothing here depends on how fast it goes, but the cut after its last write, which says so.
import { afterAll, beforeAll, expect } from 'bun:test'
import { rmSync } from 'node:fs'
import { alive, beside, inode, libc, locked, until } from './gates.js'
import { CHECK, HELD, prepared, program, RESULTS } from './factory.js'
import { git, merges, WAITING } from './merges.js'

const guards = []
beforeAll(prepared, 280_000)
// The one that ends the group of a check when its integration was killed waits 15 seconds to do it.
afterAll(() => Promise.all(guards.map((pid) => until(() => !alive(pid), `the guard ${pid} did not end`, 20))), 30_000)
const LOCK = '../verify/state.lock', FAST = '*" merge --ff-only "*', KILL = 'kill -9 $PPID; exit 1'
const start = (at, ...words) => at.start([program, 'integrate', '--root', '.', ...words])
/** The lines for a Git that says it is there and waits: the test does its part, and lets it go. */
const HOLD = 'echo $$ >"$HOME/git.new"; mv "$HOME/git.new" "$HOME/git"; read line <"$HOME/go"'

beside('the_queue_goes_in_order_and_a_branch_that_fails_does_not_stop_it', async () => {
  await using at = await merges()
  for (const name of ['first', 'broken', 'third']) {
    await at.topic(name, undefined, name === 'broken' ? '#!/bin/sh\nexit 1\n' : undefined)
    await at.integrate('--queue', name)
  }
  await at.integrate('--queue', 'first', '--message', 'first again')
  expect(at.waiting()).toEqual(['broken', 'third', 'first'])
  expect(await at.integrate('--drain', { code: 1 })).toContain('verification; main stays at')
  expect([at.waiting(), await at.subjects(2)]).toEqual([[], ['first again', "Merge branch 'third'"]])
  expect([at.has('broken'), at.has('../verify/drain.lock')]).toEqual([false, false])
})

beside('an_integration_that_is_killed_leaves_no_check_at_work_and_keeps_the_queue', async () => {
  await using at = await merges(HELD)
  await at.topic()
  at.waits('topic')
  await at.hold()
  const job = start(at, '--drain'), check = await at.inside()
  guards.push(libc.getpgid(check))
  job.kill('SIGKILL')
  expect((await job.ended).signal).toBe('SIGKILL')
  await at.over(check)
  expect([at.results(), await at.head(), at.waiting()]).toEqual([{}, at.first, ['topic']])
  expect(await at.integrate('--drain')).toContain('[PASS]')
})

beside('an_integration_that_is_told_to_stop_stops_its_check_and_keeps_the_queue', async () => {
  await using at = await merges(HELD)
  for (const name of ['one-more', 'topic']) await at.topic(name)
  at.waits('topic', 'one-more')
  await at.hold()
  const job = start(at, '--drain'), check = await at.inside()
  job.kill('SIGTERM')
  expect((await job.ended).code).toBe(143)
  await at.over(check)
  expect([at.results(), await at.head(), at.waiting()]).toEqual([{}, at.first, ['topic', 'one-more']])
})

beside('a_main_line_that_never_stops_moving_is_left_after_three_attempts', async () => {
  await using at = await merges()
  await at.topic('topic', { topic: 'theirs' }, `#!/bin/sh
set -e
cd "$HOME/../project"
n=$(git rev-list --count '${at.first}..main')
echo "$n" >main-work
git add main-work
git commit -qm "another $n"
`)
  const said = await at.integrate('topic', { code: 1 })
  expect(said.match(/\[RETRY\]/g)).toHaveLength(3)
  expect(said).toContain('after 3 attempts')
  expect([Object.keys(at.results()).length, await at.git('show', 'main:main-work'), await at.subjects(1), at.has('topic')]).toEqual([3, '2\n', ['another 2'], false])
})

beside('a_main_line_that_moves_in_the_last_moment_is_not_written_over', async () => {
  await using at = await merges()
  const tip = await at.topic(), next = await at.topic('next')
  await at.git('switch', '-q', '--detach')
  at.asked('*" update-ref --no-deref refs/heads/main "*', `[ -e "$HOME/moved" ] || { touch "$HOME/moved"; '${git}' update-ref refs/heads/main ${next}; }`)
  expect(await at.integrate('topic')).toContain('[RETRY]')
  await at.merged(tip, next)
  expect([Object.keys(at.results()).length, await at.head()]).toEqual([2, at.first])
})

beside('a_pass_that_changes_while_it_is_looked_at_does_not_serve', async () => {
  await using at = await merges()
  const tip = await at.topic()
  await at.passes(tip)
  // It is when the pass was read once and the whole run is being looked for.
  at.asked('*" ls-tree -r -z "[0-9a-f]*', `echo '{}' >'${at.path(RESULTS)}'; touch "$HOME/changed"`)
  expect(await at.integrate('topic')).toContain('full verification of')
  expect(at.has('../home/changed')).toBe(true)
  await at.merged(tip)
  expect(at.results()[await at.head()].result).toBe('pass')
})

beside('a_file_that_is_written_in_the_last_moment_is_not_lost', async () => {
  await using at = await merges()
  await at.topic()
  await at.git('config', 'merge.autoStash', 'true')
  at.asked(FAST, `printf mine >'${at.path('topic')}'`)
  expect(await at.integrate('topic', { code: 2 })).toContain('git status')
  expect([await at.head(), at.read('topic')]).toEqual([at.first, 'mine'])
})

beside('a_kill_while_git_moves_the_main_line_leaves_the_whole_merge', async () => {
  // The hook runs after the files are written and before the branch is.
  await using at = await merges()
  const tip = await at.topic(), go = await at.pipe('../home/go')
  at.write('.git/hooks/reference-transaction', `#!/bin/sh\n[ "$1" = prepared ] && grep -q ' refs/heads/main$' || exit 0\necho $PPID >"$HOME/git.new"; mv "$HOME/git.new" "$HOME/git"\nread line <"$HOME/go"\n`, 0o755)
  const job = start(at, 'topic')
  await until(() => at.has('../home/git'), 'Git did not move the main line')
  const mover = Number(at.read('../home/git'))
  expect([await at.head(), at.read('topic'), await at.git('show', ':topic')]).toEqual([at.first, 'theirs', 'theirs'])
  job.kill('SIGKILL')
  expect((await job.ended).signal).toBe('SIGKILL')
  go()
  await at.over(mover)
  rmSync(at.path('.git/hooks/reference-transaction'))
  await at.merged(tip)
  expect(at.results()[await at.head()].result).toBe('pass')
  await at.commit({ 'a.txt': 'person' })
  expect(await at.git('show', 'main:topic')).toBe('theirs')
  expect(await at.integrate('topic')).toContain('[SKIP]')
})

const drained = (at, code = -1) => at.run([program, 'integrate', '--root', '.', '--drain'], { code })
/** `at`: where Git is asked for it, these lines kill the program. Without them, `cut` does it. */
const CUTS = {
  once_its_tree_is_ready: ['*" symbolic-ref -q HEAD "*', KILL],
  once_it_merged: ['*" merge --no-ff "*', `'${git}' "$@"; ${KILL}`],
  once_it_knows_who_judges: ['*"^{tree} "*', KILL],
  once_its_checks_ended: ['nothing', '', (at) => drained(at)],
  once_it_passed: ['*', `if grep -qs '"result": "pass"' "$HOME/../verify/verified.json"; then ${KILL}; fi`],
  before_the_main_line_moves: [FAST, KILL],
  once_the_main_line_moved: [FAST, `'${git}' "$@"; ${KILL}`],
  // Another has the turn of the queue from before the move: it told of the merge, and cannot take it out of the queue.
  once_it_told_of_the_merge: [FAST, HOLD, async (at) => {
    const go = await at.pipe('../home/go'), job = start(at, '--drain')
    await until(() => at.has('../home/git'), 'Git was not asked to move the main line')
    const leave = locked(at.path(LOCK))
    go()
    await until(() => at.events('merge finished').length, 'it did not tell of the merge')
    job.kill('SIGKILL')
    expect((await job.ended).signal).toBe('SIGKILL')
    leave()
  }],
  // It is killed as soon as the queue is another. If it is slow to die it can have ended by itself: it has nothing more to write.
  once_it_is_out_of_the_queue: ['nothing', '', async (at) => {
    const before = inode(at.path(WAITING)), job = start(at, '--drain'), end = Date.now() + 20_000
    while (inode(at.path(WAITING)) === before && Date.now() < end) await Bun.sleep(1)
    job.kill('SIGKILL')
    await job.ended
  }],
}
for (const [name, [words, lines, cut = drained]] of Object.entries(CUTS)) {
  beside(`a_drain_that_is_killed_${name}_can_be_repeated`, async () => {
    await using at = await merges()
    const moved = ['once_the_main_line_moved', 'once_it_told_of_the_merge', 'once_it_is_out_of_the_queue'].includes(name)
    // This check kills who started it when it has done all.
    const dying = name === 'once_its_checks_ended' && `${CHECK.replace('exit 0\n', '')}[ -e "$HOME/cut" ] || { touch "$HOME/cut"; ps -o pgid= -p $$ >"$HOME/group"; kill -9 $PPID; }\n`
    const tip = await at.topic('topic', { topic: 'theirs', 'a.txt': 'changed' }, dying)
    at.waits('topic')
    at.asked(words, lines)
    const ran = await cut(at)
    if (ran) expect(ran.signal).toBe('SIGKILL')
    at.unasked()
    if (dying) guards.push(Number(at.read('../home/group')))
    expect([at.waiting(), await at.head() !== at.first]).toEqual([name === 'once_it_is_out_of_the_queue' ? [] : ['topic'], moved])
    if (moved || name === 'once_it_passed' || name === 'before_the_main_line_moves') expect(Object.values(at.results()).map((one) => one.result)).toEqual(['pass'])
    else expect(at.results()).toEqual({})
    // A person goes on with their work, and the drain is repeated.
    const person = await at.commit({ other: 'person\n' })
    if (moved) expect([await at.git('show', 'main:a.txt'), await at.git('show', 'main:topic')]).toEqual(['changed', 'theirs'])
    else expect(await at.head('main^')).toBe(at.first)
    await at.integrate('--drain')
    expect(at.waiting()).toEqual([])
    if (moved) expect([await at.head(), await at.head('main^^2')]).toEqual([person, tip])
    else await at.merged(tip, person)
    expect([at.read('topic'), at.read('other')]).toEqual(['theirs', 'person\n'])
    expect(at.events('merge finished').map((one) => one.result)).toEqual(name === 'once_the_main_line_moved' ? [] : ['merged'])
  })
}
