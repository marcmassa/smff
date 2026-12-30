// FEAT-024, T24; FEAT-025, T8. A planned run whose planner or supervisor is killed: nothing of it stays at work, and its services are stopped.
import { beforeAll, expect } from 'bun:test'
import { readFileSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { alive, beside, libc, locked, ready, until, world } from './gates.js'

beforeAll(() => { ready() }, 280_000)
// The check leaves one process in its group and another in a group of its own, and says when both are there.
const actor = (deaf) => `sh -c '${deaf ? 'trap "" TERM; ' : ''}echo $$ >> live; touch "ready$1"; exec sleep 50' sh`
const CHECK = (deaf) => ['bash', '-c', `
[ "$HARNESS_CHECK_INSIDE" = 1 ] && [ -z "\${HARNESS_CHECK_GROUPS+x}" ] || { touch wrong; exit 9; }
[ "$(ps -o pgid= -p $$ | tr -d ' ')" = $$ ] || { touch wrong; exit 9; }
echo $$ >> live
${actor(deaf)} 1 &
set -m
${actor(deaf)} 2 &
until [ -e ready1 ] && [ -e ready2 ]; do sleep 0.02; done
touch begun
wait
sleep 50`]
const STACK = { id: 'service', up: ['true'], down: ['sh', '-c', 'echo $$ > down; until [ -e seen ]; do sleep 0.02; done; touch stopped'], timeout_seconds: 6 }

function planned({ stack, deaf } = {}) {
  const at = world()
  delete at.env.HARNESS_CHECK_SESSION
  at.plan([{ id: 'family', command: CHECK(deaf), ...(stack && { stack: 'service' }) }], { test_stacks: [STACK] })
  return at
}
const children = async (at, pid) => (await at.run(['ps', '-axo', 'pid=,ppid=,command='])).out.split('\n').map((line) => line.trim().split(/\s+/)).filter(([, parent]) => parent === `${pid}`)
/** The process of the planner: the program again, under the supervisor or under the shell that it runs. */
async function planner(at, pid) {
  for (const [child, , ...words] of await children(at, pid)) {
    if (words[0] === at.program && words[1] === 'project-checks') return Number(child)
    const below = await planner(at, child)
    if (below) return below
  }
}
const registry = (at) => join(at.locks, 'stacks.json')
/** While its down is at work: in a session of its own (`own`), or in that of the planner. */
async function down(at, session) {
  const pid = await until(() => at.pids('down')[0], 'the service was not stopped')
  expect([libc.getpgid(pid), libc.getsid(pid)]).toEqual([pid, session ?? pid])
  at.write('seen')
}

beside('a_planner_that_is_killed_leaves_no_check_and_no_service_of_its_own', async () => {
  await using at = planned({ stack: true, deaf: true })
  const job = at.start([at.program, 'project-checks', '--root', '.'])
  await until(() => at.has('begun') || at.has('wrong'), 'the check did not begin')
  // The service of another run whose owner is gone: only the next run may take it.
  const gone = Bun.spawnSync(['true']).pid, entries = JSON.parse(readFileSync(registry(at), 'utf8')), other = { ...entries[0], pid: gone, name: 'previous-owner' }
  writeFileSync(registry(at), JSON.stringify([other, ...entries]))
  const pid = await planner(at, job.pid)
  expect([libc.getsid(pid), libc.getpgid(pid)]).toEqual([pid, pid])
  process.kill(pid, 'SIGKILL')
  await down(at)
  const ran = await job.ended
  expect([ran.code, ran.err]).toEqual([137, expect.stringContaining('stopped stack')])
  expect([at.has('stopped'), at.has('wrong'), at.pids('live').length, at.pids('live').filter(alive)]).toEqual([true, false, 3, []])
  expect(JSON.parse(readFileSync(registry(at), 'utf8'))).toEqual([other])
  expect((await at.run(['ls', at.locks])).out).not.toContain('groups-')
})

/** The supervisor is killed when `begun` is there: its turn is free at once, and the planner ends all by itself. */
async function lost(at, words, session) {
  const log = join(at.base, 'log')
  const job = Bun.spawn(words, { cwd: at.root, env: at.env, stdin: 'ignore', stdout: Bun.file(log), stderr: Bun.file(log) })
  const said = () => readFileSync(log, 'utf8')
  try {
    await until(() => at.has('begun') || at.has('wrong'), said)
    const pid = await planner(at, job.pid)
    expect(pid).toBeGreaterThan(1)
    job.kill('SIGKILL')
    await job.exited
    const leave = locked(join(at.locks, 'checks.gate'))
    expect(leave).not.toBeNull()
    leave()
    if (session) await down(at, pid)
    await until(() => !alive(pid), said, 12)
    expect(said()).toContain('the supervisor of this run is gone')
    await until(() => !at.pids('live').some(alive), said, 2)
    expect(at.has('wrong')).toBe(false)
  } finally {
    job.kill('SIGKILL')
  }
}

beside('a_supervisor_that_is_killed_under_a_shell_or_not_leaves_no_check', async () => {
  for (const words of [['project-checks', '--root', '.'], ['check-turn', 'sh', '-c', '"$@" 9>&-; exit $?', 'sh', null, 'project-checks', '--root', '.']]) {
    await using at = planned()
    await lost(at, [at.program, ...words.map((word) => word ?? at.program)])
    expect(at.pids('live')).toHaveLength(3)
  }
})

beside('a_supervisor_that_is_killed_leaves_no_service', async () => {
  await using at = planned({ stack: true, deaf: true })
  await lost(at, [at.program, 'project-checks', '--root', '.'], true)
  expect([at.has('stopped'), JSON.parse(readFileSync(registry(at), 'utf8'))]).toEqual([true, []])
})

beside('a_supervisor_that_is_killed_while_a_check_is_chosen_leaves_no_cargo_and_starts_nothing', async () => {
  await using at = planned()
  await at.git('init', '-q', '-b', 'main')
  at.write('.gitignore', '/.harness/\n')
  at.write('lib.rs')
  await at.git('add', '.gitignore', 'lib.rs')
  await at.git('commit', '-qm', 'start')
  const chosen = { id: 'chosen', command: ['cargo', 'test', '{affected:cargo}'], paths: ['lib.rs'] }
  at.write('../tools/cargo', `#!/bin/bash\nif [ "$1" != metadata ]; then touch ran; exit 0; fi\n[ -e kept ] || exit 1\necho $$ >> live\n${actor(true)} 1 &\nuntil [ -e ready1 ]; do sleep 0.02; done\ntouch begun\nwait\n`, 0o755)
  at.plan([chosen])
  await at.smff('project-checks')
  await at.run(['rm', 'ran'])
  at.write('lib.rs', 'changed')
  at.write('kept')
  await lost(at, [at.program, 'project-checks', '--root', '.'])
  expect([at.has('ran'), at.pids('live').length]).toEqual([false, 2])
})
