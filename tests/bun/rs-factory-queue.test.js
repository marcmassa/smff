// FEAT-024, R2 to R8; FEAT-025, T9. `verify` that is stopped, killed or at work at once with others, and its queue: no result is of what was
// not whole, and no commit that is waiting is lost.
import { beforeAll, expect } from 'bun:test'
import { rmSync, symlinkSync } from 'node:fs'
import { beside, locked } from './gates.js'
import { A, BOOT, factory, HELD, prepared, program, QUEUE, RESULTS } from './factory.js'

beforeAll(prepared, 280_000)
const LOCK = '../verify/state.lock', VERIFY = () => [program, 'verify', '--root', '.']
const start = (at, ...words) => at.start([...VERIFY(), ...words])

beside('a_run_that_is_killed_leaves_no_result_and_does_not_stop_the_next_one', async () => {
  await using at = await factory(HELD)
  async function killed() {
    const go = await at.hold(), job = start(at), check = await at.inside(), meanwhile = at.results()
    job.kill('SIGKILL')
    expect((await job.ended).signal).toBe('SIGKILL')
    go()
    await at.over(check)
    return meanwhile
  }
  await killed()
  expect([at.results(), await at.status()]).toEqual([{}, 3])
  await at.verify()
  expect(await at.status()).toBe(0)
  expect(await killed()).toEqual({}) // what is judged again has no result until it ends
  expect(await at.status()).toBe(3)
  // A failure stays: without it, a pass of another commit with the same files would count.
  const fail = { [at.first]: { result: 'fail', exit: 1 } }
  at.write(RESULTS, fail)
  await killed()
  expect(at.results()).toEqual(fail)
})

beside('a_check_that_was_stopped_and_says_that_it_is_well_did_not_pass', async () => {
  await using at = await factory('#!/bin/sh\ntrap "exit 0" TERM\necho $$ >"$HOME/in.new"; mv "$HOME/in.new" "$HOME/in"\nwhile :; do sleep 0.1; done\n')
  const job = start(at), check = await at.inside()
  job.kill('SIGTERM')
  expect((await job.ended).code).toBe(143)
  await at.over(check)
  expect(at.results()).toEqual({})
})

beside('a_run_that_is_told_to_stop_stops_its_check', async () => {
  await Promise.all([['SIGINT', 130], ['SIGTERM', 143], ['SIGHUP', 129]].map(async ([signal, code]) => {
    await using at = await factory(HELD)
    await at.hold()
    const job = start(at), check = await at.inside()
    job.kill(signal)
    expect([signal, (await job.ended).code]).toEqual([signal, code])
    await at.over(check)
    expect(at.results()).toEqual({})
  }))
})

beside('a_result_that_another_writes_meanwhile_is_not_lost', async () => {
  await using at = await factory(HELD)
  const go = await at.hold(), job = start(at), check = await at.inside(), leave = locked(at.path(LOCK)), other = 'c'.repeat(40)
  go()
  await at.over(check)
  await Bun.sleep(400)
  expect([job.exitCode, at.results()]).toEqual([null, {}]) // it waits for its turn
  at.write(RESULTS, { [other]: { result: 'pass' } })
  leave()
  expect((await job.ended).code).toBe(0)
  expect(Object.keys(at.results()).sort()).toEqual([at.first, other].sort())
})

beside('the_queue_counts_a_pass_only_for_its_commit_and_its_kind_of_judge', async () => {
  await using at = await factory()
  const commit = await at.ignore()
  at.write(RESULTS, { [commit]: { result: 'pass', judge: 'commit', program: A, tree: await at.head('HEAD^{tree}') } })
  expect(await at.status()).toBe(3)
  at.queue(commit)
  expect(await at.verify('--drain')).toContain('judged by the installation')
  expect(at.results()[commit].judge).toBe('installation')
  expect(await at.verify('--status')).toContain('judged by the installation')
  await at.commit()
  expect(await at.status()).toBe(3) // the same files are not a result of this commit
  at.forget(A)
  const ran = await at.smff('verify', '--status', commit, { code: 2 })
  expect(ran.err).toContain(`./rs/build.sh ${A}`)
})

beside('a_queue_that_is_broken_or_not_its_own_is_not_written', async () => {
  await using at = await factory()
  const refused = async (option, ...why) => {
    const { err } = await at.smff('verify', option, { code: 2 })
    for (const part of why) expect([option, err]).toEqual([option, expect.stringContaining(part)])
  }
  for (const text of ['', '[', '{}', '[null]', '[{"commit":"HEAD"}]', '[{"commit":1}]']) {
    at.write(QUEUE, text)
    for (const option of ['--drain', '--queue']) {
      await refused(option, 'queue.json', 'move it away', 'verify --queue <commit>')
      expect(at.read(QUEUE)).toBe(text)
    }
  }
  rmSync(at.path(QUEUE))
  for (const [name, option] of [['queue.json', '--queue'], ['verified.json', '--status'], ['state.lock', '--queue'], ['drain.lock', '--drain']]) {
    const link = at.path(`../verify/${name}`)
    at.write('../mine', '[]')
    rmSync(link, { force: true })
    symlinkSync(at.path('../mine'), link)
    await refused(option, name, ...(name.endsWith('.lock') ? ['delete that file'] : []))
    expect(at.read('../mine')).toBe('[]')
    rmSync(link)
    await at.run(['mkfifo', link])
    await refused(option, name)
    rmSync(link)
  }
})

beside('a_queue_that_is_written_only_in_part_stays_as_it_was', async () => {
  await using at = await factory()
  at.queue(...Array.from({ length: 30 }, (_, n) => `${n}`.padStart(40, 'a')))
  const before = at.read(QUEUE)
  expect(before.length).toBeGreaterThan(2048)
  // The system lets it write 1 KB, and then says that the file is too large. Git writes nothing here.
  const ran = await at.run(['bash', '-c', 'trap "" XFSZ; ulimit -f 1; exec "$@"', 'bash', ...VERIFY(), '--queue'], { code: 2 })
  expect(ran.err).toContain('queue.json')
  expect(at.read(QUEUE)).toBe(before)
  expect((await at.run(['ls', '-A', '../verify'])).out).not.toContain('tmp')
})

beside('a_git_that_is_killed_does_not_say_no', async () => {
  await using at = await factory()
  at.queue(at.first, await at.commit())
  at.write('../tools/git', `#!/bin/sh\ncase " $* " in *" merge-base "*) kill -9 $$ ;; esac\nexec '${Bun.which('git')}' "$@"\n`, 0o755)
  const ran = await at.smff('verify', '--drain', { code: 2 })
  expect(ran.out + ran.err).toContain('killed')
  expect([at.queued().length, at.results()]).toEqual([2, {}])
})

beside('a_commit_that_cannot_be_checked_does_not_stand_for_those_before_it', async () => {
  await using at = await factory()
  await at.git('update-index', '--chmod=-x', 'check.sh')
  await at.git('commit', '-qm', 'its checks cannot run')
  const bad = await at.head()
  at.queue(at.first, bad)
  const ran = await at.smff('verify', '--drain', { code: 2 })
  expect(ran.out).toContain(`[PASS] full verification of ${at.first.slice(0, 12)}`)
  expect(ran.out).not.toContain('[SKIP]')
  expect(at.queued()).toEqual([bad])
})

beside('a_drain_that_is_told_to_stop_stops_only_its_check_and_keeps_the_queue', async () => {
  await using at = await factory(HELD)
  await at.verify('--queue')
  await at.hold()
  const other = at.start(['cat']), job = start(at, '--drain'), check = await at.inside()
  job.kill('SIGTERM')
  expect((await job.ended).code).toBe(143)
  await at.over(check)
  expect([other.exitCode, at.results(), at.queued()]).toEqual([null, {}, [at.first]])
  await at.verify('--drain')
  expect(at.queued()).toEqual([])
})

beside('a_drain_that_is_killed_is_taken_up_by_the_next_one', async () => {
  await using at = await factory(HELD)
  await at.verify('--queue')
  const go = await at.hold(), job = start(at, '--drain'), check = await at.inside()
  job.kill('SIGKILL')
  expect((await job.ended).signal).toBe('SIGKILL')
  go()
  await at.over(check)
  expect([at.results(), at.queued()]).toEqual([{}, [at.first]])
  await at.verify('--drain')
  expect([at.queued(), at.calls()]).toEqual([[], [at.first, at.first]])
})

beside('a_commit_never_waits_for_the_queue_and_is_verified_after_it', async () => {
  await using at = await factory(HELD)
  await at.verify('--install-hooks')
  at.write(BOOT, `#!/bin/sh\nexec '${program}' "$@"\n`, 0o755)
  const made = (says) => at.run(['git', 'commit', '--allow-empty', '-qm', says])
  const go = await at.hold(), leave = (at.write(LOCK), locked(at.path(LOCK))), began = performance.now()
  await made('with its hook') // another has the turn all this time: a hook that waited for it would never end
  expect(performance.now() - began).toBeGreaterThan(900)
  const commit = await at.head()
  expect(at.read('../verify/drain.log').split('\n')[0]).toContain(`verify --queue ${commit}`)
  await at.commit({}, 'the branch moved')
  leave()
  await at.inside()
  expect([at.calls(), at.queued()]).toEqual([[commit], [commit]])
  go()
  await at.drained()
  expect(at.results()[commit].result).toBe('pass')
  at.write(QUEUE, 'broken')
  await made('it works all the same')
  expect(at.read(QUEUE)).toBe('broken')
})

beside('a_check_that_an_order_left_at_work_has_not_the_exact_name_of_the_order', async () => {
  // An order ends all that has it, and what a check leaves at work is not of the order.
  await using at = await factory('#!/bin/bash\nprintf %s "$SMFF_ORDER" >"$HOME/order"\n')
  for (const [given, seen] of [['o-1', ' o-1'], ['', '']]) {
    await at.verify('--queue', '--start', { SMFF_ORDER: given })
    await at.drained()
    expect([given, at.read('../home/order')]).toEqual([given, seen])
    await at.commit()
  }
})
