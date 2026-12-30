// FEAT-024, T25 and T26; FEAT-025, T8. A plan of checks: what has to pass, and what two runs at once leave kept.
import { beforeAll, expect } from 'bun:test'
import { beside, CACHE, locked, ready, until, world } from './gates.js'

beforeAll(() => { ready() }, 280_000)
const SCOPED = { paths: ['src'] }
const check = (id, command = ['true'], more = {}) => ({ id, command, ...more })
const shell = (id, body, more) => check(id, ['sh', '-ec', body], more)
const project = async (at, ...more) => (await at.smff('project-checks', ...more)).out
const phase = async (at, more) => JSON.parse((await at.smff('phase-checks', '--json', more)).out)
const kept = (at) => Object.keys(at.has(CACHE) ? at.json(CACHE) : {}).sort()
const times = (at) => at.json('.harness/check-times.json')
/** Who chooses, or runs a check, does not have the lock of the project: another run is not held. */
const free = (at) => { const leave = locked(at.root); expect(leave).not.toBeNull(); leave() }

beside('a_phase_needs_its_parts_and_says_what_was_not_run', async () => {
  await using at = world()
  const when = ['phase']
  at.plan([
    check('unit', ['false', '{part}'], { parts: 2, required: false, when }), check('next', ['true'], { needs: ['unit'], when }), check('later', ['true'], { needs: ['next'], when }),
    check('light', ['false'], { required: false, ...SCOPED }), check('big', ['true'], { heavy: true, when }),
  ])
  const said = await phase(at, { code: 2, HARNESS_CHECK_SERIAL: '1' }), lines = said.findings.join('\n')
  expect(said.failed_checks).toEqual(['unit', 'next', 'later'])
  for (const line of ['unit 1/2 (required)', 'unit 2/2 (required)', 'light (optional)', 'not run, it needs unit 1/2', 'not run, it needs next', '[SKIP] big: not run, the light stage failed', 'heavy stage not run']) expect(lines).toContain(line)
  at.plan([check('light', ['false'], { required: false, ...SCOPED })])
  expect((await phase(at, {})).failed_checks).toEqual([])
})

beside('a_full_run_and_a_fresh_group_run_again_what_they_must_and_no_more', async () => {
  await using at = world()
  const same = shell('same', 'echo ran >> log; test ! -f fail', { group: 'api', ...SCOPED })
  at.setup([same])
  await project(at)
  at.write('fail')
  expect(await project(at, '--full')).toContain('unchanged')
  at.plan([same])
  expect(await project(at)).toContain('unchanged')
  expect(await project(at, '--full', { code: 1 })).toContain('exit 1')
  expect(kept(at)).toEqual([])
  await at.run(['rm', 'fail'])
  const dep = check('setup', ['true'], SCOPED), part = check('p', ['true', '{part}'], { parts: 3, needs: ['setup'], group: 'web', ...SCOPED }), names = ['p 1/3', 'p 2/3', 'p 3/3', 'same', 'setup']
  at.plan([same, dep, part])
  await project(at, '--full')
  const was = times(at)
  expect([Object.keys(was).sort(), kept(at)]).toEqual([names, names])
  expect((await project(at)).split('inputs unchanged').length - 1).toBe(5)
  expect(times(at)).toEqual(was)
  expect((await project(at, '--group', 'web', '--fresh')).split('exit 0').length - 1).toBe(4)
  expect(kept(at)).toEqual(names)
  at.plan([same, { ...dep, command: ['false'] }, part])
  await project(at, '--group', 'web', '--fresh', { code: 1 })
  expect(kept(at)).toEqual(['same'])
})

beside('two_runs_at_once_keep_what_each_passed_and_bring_back_nothing', async () => {
  await using at = world()
  const go = await at.pipe('go')
  at.plan([check('old', ['true'], { group: 'old', ...SCOPED })])
  await project(at)
  at.plan([
    check('old', ['true'], { group: 'first', ...SCOPED }), shell('a', 'touch here; read line < go', { group: 'first', needs: ['old'], ...SCOPED }), check('b', ['true'], { group: 'second', ...SCOPED }),
  ])
  const job = at.start([at.program, 'project-checks', '--root', '.', '--group', 'first'])
  await until(() => at.has('here'), 'the first did not begin')
  free(at)
  await project(at, '--group', 'second')
  at.plan([check('old', ['false'], SCOPED)])
  await project(at, '--full', { code: 1 })
  expect(kept(at)).toEqual(['b'])
  go()
  const ran = await job.ended
  expect([ran.code, ran.err]).toEqual([0, ''])
  expect(kept(at)).toEqual(['a', 'b'])
  expect(Object.keys(times(at)).sort()).toEqual(['a', 'b', 'old'])
})

beside('a_full_failure_takes_away_even_a_pass_that_came_after_it_began', async () => {
  await using at = world()
  at.write('.gitignore', '/.harness/\n')
  at.write('a.txt', 'a\n')
  const go = await at.pipe('../go')
  const hold = 'if test -n "$HOLD"; then touch ../here; read line < ../go; exit 4; fi'
  await at.git('init', '-q', '-b', 'main')
  await at.git('add', '.gitignore', 'a.txt')
  await at.git('commit', '-qm', 'start')
  for (const required of [true, false]) {
    at.plan([check('x', ['sh', '-ec', hold, '{affected:cargo}'], { paths: ['a.txt'], required, group: 'g' }), check('unrelated', ['true'], { paths: ['a.txt'], group: 'other' })])
    await project(at)
    expect(kept(at)).toEqual(['unrelated', 'x', 'x#base'])
    await at.run(['rm', '-f', '../here'])
    const job = at.start([at.program, 'project-checks', '--root', '.', '--full', '--group', 'g'], { HOLD: '1' })
    await until(() => at.has('../here'), 'the full run did not begin')
    free(at)
    expect(kept(at)).toEqual(['unrelated'])
    await project(at, '--group', 'g')
    expect(kept(at)).toEqual(['unrelated', 'x', 'x#base'])
    go()
    const ran = await job.ended
    expect([required, ran.code, ran.out]).toEqual([required, Number(required), expect.stringContaining('exit 4')])
    expect(kept(at)).toEqual(['unrelated'])
  }
})
