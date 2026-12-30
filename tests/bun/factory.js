// A made project that has SMFF as an installation leaves it, with a place of its own for the verification and a store of programs that
// only say which one they are. The program that is asked is the one of this checkout. For the tests of `verify` and `integrate`.
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { alive, locked, MANIFEST, MODULES, ready, SOURCE, until, VERSIONS, world } from './gates.js'
import { ROOT } from './git.js'

export const RUN = '.agents/program/run.sh', BOOT = '.agents/bootstrap.sh', RECORD = '.harness/installed.json', SCRIPT = '.agents/lib/bootstrap-program.sh'
export const RESULTS = '../verify/verified.json', QUEUE = '../verify/queue.json', B = 'b'.repeat(64)
const START = ['check.sh', BOOT, RUN, SOURCE, SCRIPT]
const TARGET = `${{ arm64: 'aarch64', x64: 'x86_64' }[process.arch]}-${process.platform}`, PROGRAMS = '../home/.local/share/smff/programs'
const LAUNCH = '#!/bin/sh\nset -e\ntest "$1" = program\nshift\nexec ./.agents/program/run.sh "${ROOT_DIR:-$PWD}" "$@"\n'
/** It says which program would run the checks, and whether the tree looks changed to it. */
export const CHECK = '#!/bin/sh\necho "args $*"\n./.agents/bootstrap.sh program --version\ngit status --porcelain\ncat a.txt one 2>/dev/null\nexit 0\n'
/** It says its commit. Once `hold()` was called, it stops until its `go()`. */
export const HELD = '#!/bin/sh\ngit rev-parse HEAD >>"$HOME/calls"\nif [ -e "$HOME/armed" ]; then rm "$HOME/armed"; echo $$ >"$HOME/in.new"; mv "$HOME/in.new" "$HOME/in"; read line <"$HOME/go"; fi\nexit 0\n'
const digest = (bytes) => createHash('sha256').update(bytes).digest('hex')

export let A, program
export function prepared() {
  program = ready()
  A = Bun.spawnSync([program, '--version']).stdout.toString().trim().split(' ')[1]
}

/** The project, in its first commit: what an installation writes, and `check` as its checks. */
export async function factory(check = CHECK) {
  const at = world('gates ')
  delete at.env.HARNESS_CHECK_SESSION
  at.env.HARNESS_VERIFY_DIR = join(at.base, 'verify')
  Object.assign(at, {
    store(...sources) {
      mkdirSync(at.path(PROGRAMS), { recursive: true, mode: 0o700 })
      for (const source of sources) {
        const said = `#!/bin/sh\ntest "$1" = --version || exit 2\necho smff ${source}\n`, binary = digest(said)
        at.write(`${PROGRAMS}/${source}.${TARGET}`, `${source}\n${TARGET}\n${binary}\n`)
        at.write(`${PROGRAMS}/${binary}`, said, 0o755)
      }
    },
    forget: (source) => rmSync(at.path(`${PROGRAMS}/${source}.${TARGET}`)),
    /** The inventory of what is there now. */
    record: () => at.write(RECORD, { files: Object.fromEntries(START.map((name) => [name, { ownership: 'framework', sha256: digest(readFileSync(at.path(name))) }])), framework_version: '0.9.0', format_version: 1, manifest_format: 1, work_record_format: 1 }),
    install(source = A) {
      at.write(BOOT, LAUNCH, 0o755)
      at.write(RUN, readFileSync(join(ROOT, RUN)), 0o755)
      at.write(SOURCE, `${source}\n`)
      at.write(SCRIPT, 'true\n')
      for (const name of [MODULES, VERSIONS]) at.write(name, readFileSync(join(ROOT, name)))
      const { modules } = JSON.parse(readFileSync(join(ROOT, MODULES), 'utf8'))
      for (const name of [...modules.factory.paths, ...modules.insight.paths]) if (!/[*]|\/$/.test(name)) at.write(name)
      at.record()
    },
    head: async (name = 'HEAD') => (await at.git('rev-parse', name)).trim(),
    /** All that is there, or only what is named, in a commit: its id. */
    async commit(files = {}, says = 'more') {
      for (const [name, text] of Object.entries(files)) at.write(name, text, name === 'check.sh' ? 0o755 : undefined)
      if (Object.keys(files).length) await at.git('add', '-f', '--', ...Object.keys(files))
      await at.git('commit', '-q', '--allow-empty', '-m', says)
      return at.head()
    },
    /** Git ignores the whole of SMFF, and follows nothing of it. */
    async ignore() {
      at.write('.git/info/exclude', '/.agents/\n/.harness/\n/check.sh\n/specs/\n')
      await at.git('rm', '-rq', '--cached', '--ignore-unmatch', '.agents', '.harness', 'check.sh')
      return at.commit({}, 'without SMFF')
    },
    /** What is known of the last commit: 0 it passed, 1 it failed, 2 nobody can say, 3 nothing. */
    status: async (...words) => (await at.smff('verify', '--status', ...words, { code: null })).code,
    verify: async (...words) => { const ran = await at.smff('verify', ...words); return ran.out + ran.err },
    results: () => (at.has(RESULTS) ? at.json(RESULTS) : {}),
    queued: () => at.json(QUEUE).map((one) => one.commit),
    queue: (...commits) => at.write(QUEUE, commits.map((commit) => ({ commit, root: at.root }))),
    calls: () => (at.has('../home/calls') ? at.read('../home/calls').split('\n').filter(Boolean) : []),
    log: async () => at.read(`../verify/logs/${await at.head()}.log`),
    /** The next check stops in its middle: the way to let it go. `inside()` waits for it and gives its number. */
    async hold() {
      if (!at.go) at.go = await at.pipe('../home/go')
      at.write('../home/armed')
      return at.go
    },
    async inside() {
      await until(() => at.has('../home/in'), 'no check began')
      const pid = Number(at.read('../home/in'))
      rmSync(at.path('../home/in'))
      return pid
    },
    over: (pid) => until(() => !alive(pid), `${pid} is at work`),
    /** The worker that a hook or `--start` left has done all of its work and let its lock go. */
    async drained() {
      await until(() => {
        if (!existsSync(at.path('../verify/drain.lock')) || at.queued().length) return false
        const leave = locked(at.path('../verify/drain.lock'))
        leave?.()
        return leave
      }, () => `the queue is not empty: ${at.has('../verify/drain.log') ? at.read('../verify/drain.log') : 'no log'}`, 30)
    },
  })
  at.write('check.sh', check, 0o755)
  at.store(A)
  at.install()
  at.write(MANIFEST, { quality_checks: [] })
  at.write('a.txt', 'a\n')
  at.write('one', 'first\n')
  await at.git('init', '-q', '-b', 'main')
  await at.git('config', 'commit.gpgsign', 'false')
  await at.git('add', '-Af')
  await at.git('commit', '-qm', 'start')
  at.first = await at.head()
  return at
}
