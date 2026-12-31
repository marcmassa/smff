// `on-agent` as a CLI calls it in each turn of a session: `bootstrap.sh`, the launcher and the program. It never stops the person, never
// waits without end and never says a word. What the program makes of each event is in rs-gates.test.js.
import { beforeAll, expect } from 'bun:test'
import { closeSync, constants, copyFileSync, existsSync, mkdirSync, openSync, readFileSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { alive, beside, locked, ready, until } from './gates.js'
import { BOOT, digest, INVENTORY, LOG, person, put, quoted, RUN, script, TARGET } from './program.js'

/** The limit of the hook is 2 seconds; the rest is for a computer that has other work. */
const LATE = 8000, LIMIT = 2_000_000
const EVENT = { hook_event_name: 'SessionStart', session_id: 'one', source: 'startup' }
let program, source

beforeAll(() => {
  program = ready()
  source = Bun.spawnSync([program, '--version']).stdout.toString().trim().split(' ')[1]
}, 280_000)

async function session() {
  const at = person(), root = await at.insight(source), log = join(root, LOG)
  const words = [join(root, BOOT), 'on-agent', '--hook-input', '--agent', 'claude-code']
  return Object.assign(at, {
    root, log, words,
    real() {
      const name = digest(readFileSync(program))
      at.own()
      copyFileSync(program, join(at.store, name), constants.COPYFILE_FICLONE)
      put(at.receipt(source), `${source}\n${TARGET}\n${name}\n`, 0o600)
    },
    /** It ends well, in time and without a word. Milliseconds. */
    async hook(event = EVENT, more = {}) {
      const began = performance.now(), { out, err } = await at.run(words, { input: JSON.stringify(event), ...more })
      const took = performance.now() - began
      expect([out, err]).toEqual(['', ''])
      expect(took).toBeLessThan(LATE)
      return took
    },
    lines: () => (existsSync(log) ? readFileSync(log, 'utf8').split('\n').filter(Boolean) : []),
    pid: (name) => (existsSync(join(at.base, name)) ? Number(readFileSync(join(at.base, name), 'utf8')) : 0),
    ended: (pid) => until(() => !alive(pid), `${pid} is still there`, 5),
  })
}

beside('each event leaves a line that has nothing of the conversation', async () => {
  await using at = await session()
  at.real()
  const secret = 'a-secret-of-the-person', said = { session_id: secret, prompt: secret, transcript_path: `/${secret}`, cwd: secret, last_assistant_message: secret, error: secret, reason: secret, model: secret, agent_id: secret, agent_type: 'reviewer' }
  const events = ['SessionStart', 'UserPromptSubmit', 'SubagentStart', 'SubagentStop', 'Stop', 'SessionEnd']
  for (const hook_event_name of events) await at.hook({ ...said, hook_event_name })
  const lines = at.lines().map((line) => JSON.parse(line))
  expect(lines.map(({ event, agent }) => [event, agent])).toEqual(['session started', 'turn started', 'agent started', 'agent finished', 'turn finished', 'session finished'].map((event) => [event, 'claude-code']))
  expect(readFileSync(at.log, 'utf8')).not.toContain('secret')
})

beside('without a program, or with one that is not right, nothing runs and the person goes on', async () => {
  await using at = await session()
  await at.hook()
  const good = at.standIn(source), launcher = join(at.root, RUN), record = join(at.root, INVENTORY)
  await at.hook()
  expect(at.ran()).toBe(true)
  for (const [path, change] of [[good, (whole) => `${whole}# more\n`], [at.receipt(source), (whole) => whole.replace(source, 'a'.repeat(64))], [launcher, (whole) => `touch ${quoted(at.mark)}\n${whole}`], [record, () => '{}']]) {
    const whole = readFileSync(path, 'utf8')
    writeFileSync(path, change(whole))
    await at.hook()
    expect([path, at.ran()]).toEqual([path, false])
    writeFileSync(path, whole)
  }
  await at.run(['chmod', '777', at.store])
  await at.hook()
  expect([at.ran(), at.lines()]).toEqual([false, []])
})

beside('a program that hangs or fails is stopped, also when somebody stops the hook, and none stays', async () => {
  await using at = await session()
  at.standIn(source, `echo said; echo said >&2; sleep 60 & echo $! > ${quoted(join(at.base, 'child'))}; echo $$ > ${quoted(join(at.base, 'pid'))}; wait`)
  expect(await at.hook()).toBeGreaterThan(1500)
  for (const name of ['pid', 'child']) {
    expect(at.pid(name)).toBeGreaterThan(0)
    await at.ended(at.pid(name))
  }
  for (const end of ['echo said >&2; exit 9', 'kill -SEGV $$']) {
    at.standIn(source, end)
    await at.hook()
    expect(at.ran()).toBe(true)
  }
  rmSync(join(at.base, 'pid'))
  at.standIn(source, `echo $$ > ${quoted(join(at.base, 'pid'))}; exec sleep 60`)
  const job = at.start(at.words), pid = await until(() => at.pid('pid'), 'it did not start')
  job.kill('SIGTERM')
  await job.exited
  await at.ended(pid)
})

beside('the launcher never waits for a writer on a pipe in place of a file', async () => {
  await using at = await session()
  const record = join(at.root, INVENTORY), backup = join(at.root, '.harness/backups/one')
  mkdirSync(backup, { recursive: true })
  for (const pipe of [join(at.root, RUN), join(at.root, '.agents/program/source'), record, join(backup, 'journal.json')]) {
    const saved = existsSync(pipe) && readFileSync(pipe)
    if (saved) rmSync(pipe)
    await at.run(['mkfifo', pipe])
    const job = at.start(at.words)
    job.stdin.end()
    // A nonblocking writer opens only if a reader is waiting. Closing it releases that reader.
    const result = await until(() => {
      try {
        closeSync(openSync(pipe, constants.O_WRONLY | constants.O_NONBLOCK))
        return 'waiting for a writer'
      } catch (error) {
        if (error.code !== 'ENXIO') throw error
        return job.exitCode === null ? false : 'finished'
      }
    }, 'hook did not finish', LATE / 1000)
    expect(await job.ended).toMatchObject({ code: 0, out: '', err: '' })
    expect(result).toBe('finished')
    rmSync(pipe)
    if (saved) writeFileSync(pipe, pipe === record ? '{}' : saved)
  }
})

beside('an input without an end, a tool that never answers and a pipe or a link in the place of a file do not keep the person', async () => {
  await using at = await session()
  at.real()
  const began = performance.now(), job = at.start(at.words), { code, out, err } = await job.ended
  expect([code, out, err, performance.now() - began < LATE]).toEqual([0, '', '', true])
  script(join(at.base, 'tools/find'), `echo $$ > ${quoted(join(at.base, 'tool'))}\nexec sleep 60`)
  await at.hook()
  await at.ended(at.pid('tool'))
  at.tool('find')
  const record = join(at.root, INVENTORY), whole = readFileSync(record)
  rmSync(record)
  await at.run(['mkfifo', record])
  await at.hook()
  rmSync(record)
  writeFileSync(record, whole)
  expect(at.lines()).toEqual([])
  await at.hook()
  expect(at.lines()).toHaveLength(1)
  rmSync(at.log)
  const other = put(join(at.base, 'other'), 'of the person')
  for (const make of [() => symlinkSync(other, at.log), () => mkdirSync(at.log), () => at.run(['mkfifo', at.log])]) {
    await make()
    await at.hook()
    rmSync(at.log, { recursive: true })
  }
  expect(readFileSync(other, 'utf8')).toBe('of the person')
})

beside('many at once, when the log is full and its last line was cut, leave only whole lines, and each waits for the lock', async () => {
  await using at = await session()
  at.real()
  const old = `${JSON.stringify({ event: 'of before', fill: 'x'.repeat(170) })}\n`, cut = '{"event": "cut'
  for (let turn = 0; turn < 3; turn++) {
    put(at.log, old.repeat(Math.floor((LIMIT - 400) / old.length)) + cut, 0o600)
    const names = Array.from({ length: 12 }, (_, one) => `${turn} ${one}`)
    await Promise.all(names.map((session_id) => at.hook({ ...EVENT, session_id })))
    const lines = at.lines(), found = lines.filter((line) => line !== cut).map((line) => JSON.parse(line)), now = found.filter(({ event }) => event !== 'of before')
    expect(lines.length - found.length).toBe(1)
    expect(new Set(now.map(({ session }) => session)).size).toBe(now.length)
    expect(now.length).toBeGreaterThan(1)
    expect(readFileSync(at.log).length).toBeLessThan(LIMIT)
  }
  const whole = readFileSync(at.log, 'utf8'), leave = locked(at.log)
  await at.hook()
  expect(readFileSync(at.log, 'utf8')).toBe(whole)
  leave()
  await at.hook()
  expect(readFileSync(at.log, 'utf8').length).toBeGreaterThan(whole.length)
})
