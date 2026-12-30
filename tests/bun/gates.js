// A made project for the gates, in a place of its own with its HOME, and the program at work in it. Tests that use it can go side by side.
import { dlopen, FFIType } from 'bun:ffi'
import { chmodSync, closeSync, constants, existsSync, mkdirSync, mkdtempSync, openSync, readFileSync, realpathSync, rmSync, statSync, writeFileSync, writeSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { test } from 'bun:test'
import { build } from './built.js'
import { ROOT } from './git.js'

export const MANIFEST = '.agents/agentic.json', SOURCE = '.agents/program/source', CACHE = '.harness/check-cache.json'
export const MODULES = '.agents/schemas/modules.json', VERSIONS = '.agents/schemas/versions.json'
const int = FFIType.i32
export const { symbols: libc } = dlopen(process.platform === 'darwin' ? 'libSystem.B.dylib' : 'libc.so.6', {
  flock: { args: [int, int], returns: int }, getsid: { args: [int], returns: int }, getpgid: { args: [int], returns: int },
})
const EXCLUSIVE = 2 | 4 // LOCK_EX | LOCK_NB
/** The lock of a file or a folder that is there: the way to leave it, or null if another has it. */
export function locked(path) {
  const fd = openSync(path, 'r')
  if (libc.flock(fd, EXCLUSIVE) === 0) return () => closeSync(fd)
  closeSync(fd)
  return null
}

let program, source
export function ready() {
  program ??= build()
  source ??= Bun.spawnSync(['bash', 'rs/source.sh'], { cwd: ROOT }).stdout.toString()
  return program
}

/** `hooks/run-hooks.sh` with the program of the test in the place of the entry. */
export const runner = (made = ready()) => `#!/bin/sh\nexec '${made}' run-hooks --root . "$@"\n`

let working = 0
const waiting = []
/** A test at the side of the others, at most four at once. */
export const beside = (name, body, limit = 60_000) => test.concurrent(name, async () => {
  if (working === 4) await new Promise((go) => waiting.push(go))
  else working++
  try { await body() } finally { waiting.length ? waiting.shift()() : working-- }
}, limit * 3)

export async function until(what, why, seconds = 20) {
  for (const end = Date.now() + seconds * 1000; Date.now() < end; await Bun.sleep(5)) {
    const found = await what()
    if (found) return found
  }
  throw new Error(`it did not happen in ${seconds} s: ${typeof why === 'function' ? why() : why}`)
}
export const alive = (pid) => { try { process.kill(pid, 0) } catch (error) { return error.code !== 'ESRCH' } return !/^Z/.test(Bun.spawnSync(['ps', '-o', 'stat=', '-p', `${pid}`]).stdout.toString().trim() || 'Z') }

export function world(name = 'gates-') {
  const base = realpathSync(mkdtempSync(join(tmpdir(), name))), root = join(base, 'project'), jobs = [], open = []
  for (const name of ['project', 'home', 'tmp', 'tools']) mkdirSync(join(base, name))
  const env = {
    PATH: `${join(base, 'tools')}:${process.env.PATH}`, HOME: join(base, 'home'), TMPDIR: join(base, 'tmp'), LC_ALL: 'C', TZ: 'UTC', GIT_CONFIG_NOSYSTEM: '1', GIT_TERMINAL_PROMPT: '0',
    GIT_CEILING_DIRECTORIES: base, GIT_AUTHOR_NAME: 'A', GIT_COMMITTER_NAME: 'A', GIT_AUTHOR_EMAIL: 'a@example.invalid', GIT_COMMITTER_EMAIL: 'a@example.invalid', HARNESS_CHECK_SESSION: 'outer',
  }
  const at = {
    base, root, env, program, locks: join(base, 'tmp', `harness-checks-${process.getuid()}`),
    path: (name) => join(root, name),
    has: (name) => existsSync(join(root, name)),
    read: (name) => readFileSync(join(root, name), 'utf8'),
    json: (name) => JSON.parse(readFileSync(join(root, name), 'utf8')),
    write(name, said = '', mode) {
      const path = join(root, name)
      mkdirSync(dirname(path), { recursive: true })
      writeFileSync(path, typeof said === 'string' || said instanceof Uint8Array ? said : JSON.stringify(said))
      if (mode) chmodSync(path, mode)
    },
    /** What a gate asks of a project of its version, with these checks. */
    setup(checks, settings = {}) {
      at.write(MANIFEST, { quality_checks: checks, ...settings })
      at.write(SOURCE, source)
      at.write('rs/smff/Cargo.toml')
      for (const name of [MODULES, VERSIONS]) at.write(name, readFileSync(join(ROOT, name)))
      for (const name of JSON.parse(readFileSync(join(ROOT, MODULES), 'utf8')).modules.pace.paths) if (!at.has(name)) at.write(name)
    },
    plan: (checks, settings) => at.setup(checks, { check_plan: { enabled: true }, ...settings }),
    /** A command at work: its process, and `ended` with what it said. */
    start(words, more = {}) {
      const job = Bun.spawn(words, { cwd: root, env: { ...env, ...more }, stdin: 'pipe', stdout: 'pipe', stderr: 'pipe' })
      job.ended = Promise.all([job.stdout.text(), job.stderr.text(), job.exited]).then(([out, err]) => ({ code: job.signalCode ? -1 : job.exitCode, signal: job.signalCode, out, err }))
      jobs.push(job)
      return job
    },
    async run(words, { code = 0, input, ...more } = {}) {
      const job = at.start(words, more)
      if (input) job.stdin.write(input)
      job.stdin.end()
      const ran = await job.ended
      if (code !== null && ran.code !== code) throw new Error(`${words.join(' ')}: ${ran.code} ${ran.signal ?? ''}, not ${code}\n${ran.out}${ran.err}`)
      return ran
    },
    smff: (name, ...rest) => {
      const more = typeof rest.at(-1) === 'object' ? rest.pop() : {}
      return at.run([program, name, '--root', '.', ...rest], more)
    },
    git: async (...words) => (await at.run(['git', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', ...words])).out,
    /** A pipe with a name: who reads from it waits for `go()`. */
    async pipe(name) {
      await at.run(['mkfifo', name])
      const fd = openSync(join(root, name), constants.O_RDWR | constants.O_NONBLOCK)
      open.push(fd)
      return () => writeSync(fd, 'go\n')
    },
    pids: (name) => (at.has(name) ? at.read(name).split(/\s+/).filter(Boolean).map(Number) : []),
    async [Symbol.asyncDispose]() {
      for (const job of jobs) if (job.exitCode === null && !job.signalCode) job.kill('SIGKILL')
      for (const pid of at.pids('live')) if (alive(pid)) process.kill(pid, 'SIGKILL')
      open.forEach((fd) => closeSync(fd))
      rmSync(base, { recursive: true, force: true })
    },
  }
  return at
}
export const inode = (path) => (existsSync(path) ? statSync(path).ino : 0)
