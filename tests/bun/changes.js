// A small repository with a main line, and what `rs/changes` says of it: the command, as a person gives it, and the probe, for what only
// the inside gives. An `origin` is a folder of the test. Each test has a copy of one repository, that is made once.
import { test, expect } from 'bun:test'
import { createHash } from 'node:crypto'
import { chmodSync, cpSync, existsSync, lstatSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { basename, dirname, isAbsolute, join as joined } from 'node:path'
import { built } from './built.js'
import { ready } from './gates.js'
import { ROOT } from './git.js'
import { ASKS, BOOT, digest, INVENTORY, RUN, TAKER } from './program.js'
import { stored } from './switch.js'

export { ROOT, basename, dirname }
export const FEATURES = { features: [{ id: 'F-1', name: 'total', status: 'in_progress', proofs: 1 }] }
export const PROOF = 'progress/proofs/total.json', ORDER = 'o-0000000000001-abcdef'

export const join = (first, ...more) => more.reduce((at, name) => (isAbsolute(name) ? name : joined(at, name)), first)
export const text = (path) => readFileSync(path, 'utf8')
export const bytes = (said) => Buffer.from(said, 'latin1')
export const set = (all) => [...new Set(all)].sort()
export const each = (all) => (all?.[Symbol.iterator] ? [...all] : Object.keys(all))
export const allOf = (names, value) => Object.fromEntries(names.map((name) => [name, value]))
export const lines = (said) => said.replace(/\n$/, '').split('\n')
export const before = (said, mark) => said.split(mark)[0]
export const after = (said, mark) => said.split(mark).slice(1).join(mark)
export const count = (said, part) => said.split(part).length - 1
/** Of each place where it is: its first group, or all of it. */
export const found = (said, how) => [...said.matchAll(how)].map((one) => one[1] ?? one[0])
export const isFile = (path) => existsSync(path) && statSync(path).isFile()
export const chmod = (path, mode) => { chmodSync(path, mode); return path }
export const touch = (path) => writeFileSync(path, '', { flag: 'a' })
export const quoted = (word) => `'${word.replaceAll("'", `'"'"'`)}'`

const clip = (value) => { const said = typeof value === 'string' ? value : JSON.stringify(value, null, 1); return said.length > 4000 ? `${said.slice(0, 4000)}…` : said }
const inside = (whole, part) => (whole?.[Symbol.iterator] ? whole : Object.keys(whole)).includes(part)
export function has(whole, part, why = '') {
  if (!inside(whole, part)) throw new Error(`${why} it has not ${JSON.stringify(part)}:\n${clip(whole)}`)
}
export function lacks(whole, part, why = '') {
  if (inside(whole, part)) throw new Error(`${why} it has ${JSON.stringify(part)}:\n${clip(whole)}`)
}
export const same = (one, other, why) => expect(one, why).toEqual(other)
export const differs = (one, other, why) => expect(one, why).not.toEqual(other)
export const yes = (it, why) => expect(!!it, why).toBe(true)
export const no = (it, why) => expect(!!it, why).toBe(false)
export const fails = (body, why) => expect(body).toThrow(why)
/** One case of a table: what fails says which. */
export function within(name, body) {
  try { return body() } catch (error) {
    error.message = `in the case ${JSON.stringify(name)}: ${error.message}`
    throw error
  }
}

function start(words, { cwd, env, input, limit = 70_000 }) {
  const ran = Bun.spawnSync(words, { cwd, env, stdin: input === undefined ? 'ignore' : Buffer.from(input), stdout: 'pipe', stderr: 'pipe', timeout: limit })
  if (ran.exitedDueToTimeout) throw new Error(`${words.join(' ')} did not end in ${limit / 1000} s`)
  return { code: ran.exitCode ?? `signal ${ran.signalCode}`, out: ran.stdout.toString(), err: ran.stderr.toString() }
}
/** What are the words of a command for a shell. */
export const words = (order) => start(['sh', '-c', `printf '%s\\0' ${order}`], { cwd: tmpdir() }).out.split('\0').slice(0, -1)

/** The program and the probe. A suite builds them once, and gives them to each of its files. */
let program = process.env.CHANGES_SMFF
function ours() {
  if (program) return program
  const made = ready()
  built('examples/probe', ['-p', 'changes', '--features', 'changes/probe', '--example', 'probe'])
  return (program = made)
}

const plain = (one) => one?.constructor === Object
/** What is given in order, and what is given by its name, which goes last. */
export const split = (args) => (plain(args.at(-1)) ? [args.slice(0, -1), args.at(-1)] : [args, {}])

function place(root) {
  const at = {
    root, shop: join(root, 'shop'), home: join(root, 'home'), tmp: join(root, 'tmp'), first: null,
    env: { PATH: process.env.PATH, HOME: join(root, 'person'), TMPDIR: join(root, 'tests'), GIT_CONFIG_GLOBAL: '/dev/null', GIT_CONFIG_NOSYSTEM: '1' },
    get smff() { return ours() },
    /** The settings of the person are those of a home of the test. */
    theirs: (more) => ({ PATH: at.env.PATH, HOME: at.home, TMPDIR: at.tmp, ...more }),
    sh(words, { cwd = root, env = at.env, input, ok = true } = {}) {
      const ran = start(words, { cwd, env, input })
      if (ok && ran.code !== 0) throw new Error(`${words.join(' ')}: ${ran.code}\n${ran.out}${ran.err}`)
      return ran
    },
    git(...given) {
      const [words, { cwd = at.shop, ok }] = split(given)
      return at.sh(['git', '-c', 'user.name=T', '-c', 'user.email=t@example.com', '-c', 'commit.gpgSign=false', '-c', 'core.hooksPath=/dev/null', ...words], { cwd, ok }).out
    },
    write(name, said, folder = at.shop) {
      const path = join(folder, name)
      mkdirSync(dirname(path), { recursive: true })
      writeFileSync(path, said)
      return path
    },
    save(...given) {
      const [[message = 'work'], { cwd }] = split(given)
      at.git('add', '-A', { cwd })
      at.git('commit', '-q', '--allow-empty', '-m', message, { cwd })
      return at.commit({ cwd })
    },
    commit(...given) {
      const [[name = 'HEAD'], { cwd }] = split(given)
      return at.git('rev-parse', name, { cwd }).trim()
    },
    /** The commit of a new branch with these files; the folder goes back to the main line. */
    branch(name, files, from = 'main') {
      at.git('switch', '-q', '-c', name, from)
      for (const [file, said] of Object.entries(files)) at.write(file, said)
      const made = at.save(name)
      at.git('switch', '-q', 'main')
      return made
    },
    /** The folder of a new worktree. */
    tree(name, branch, from = 'main') {
      at.git('worktree', 'add', '-q', '-b', branch, join(root, name), from)
      return join(root, name)
    },
    /** The digest of the code of a commit: all its files but the records, and the specs of a feature. */
    code(commit) {
      const record = /^(feature_list\.json$|progress\/|\.harness\/|(\.kiro\/)?specs\/(?!templates\/)[^/]+\/(requirements|design|tasks)\.md$)/
      const files = at.git('ls-tree', '-r', '-z', commit).split('\0').filter((one) => !one || !record.test(after(one, '\t')))
      return createHash('sha256').update(files.join('\0')).digest('hex')
    },
    /** The record of a review of a commit. */
    review(commit, more = {}) {
      at.write('feature_list.json', JSON.stringify(FEATURES))
      const review = { decision: 'approved', reviewer: 'Eva', evidence_ref: 'chat', at: '2026-12-28T10:00:00Z', revision: commit, branch: 'feat/total', code: at.code(commit), ...more }
      at.write(PROOF, JSON.stringify({ format_version: 1, feature_id: 'F-1', since: at.first, review }))
    },
    /** A whole run of the checks on the last commit of a folder, that passed, as check.sh leaves it noted. */
    passed(folder) {
      const commit = at.commit({ cwd: folder })
      at.write('.git/smff/checks.json', JSON.stringify({ [at.code(commit)]: { commit, at: '2026-12-28T10:00:00Z', full: false } }))
    },
    /** The lines of a change that begin with a word. */
    line: (word, name = 'total') => lines(at.changes(name)).filter((line) => [': ', ' with ', ' of '].some((next) => line.startsWith(`  ${word}${next}`))).map((line) => line.trim()),
    clean: () => same(at.left(), [], 'the temporary folder goes at the end'),
    /** What the inside gives; an Error for its error. */
    ask({ env, ...question }) {
      const ran = at.sh([joined(dirname(ours()), 'probe')], { env: at.theirs(env), input: JSON.stringify({ root: at.shop, ...question }) })
      at.clean()
      const said = JSON.parse(ran.out)
      if ('raised' in said) throw new Error(said.raised)
      return said.gave
    },
    /** What the command prints; of one that fails, its error. */
    changes(...given) {
      const [words, { root = at.shop, code = 0, env, text: input }] = split(given)
      const ran = at.sh([ours(), 'changes', '--root', root, ...words], { env: at.theirs(env), input, ok: false })
      if (ran.code !== code) throw new Error(`changes ${words.join(' ')}: ${ran.code}, not ${code}\n${clip(ran.err + ran.out)}`)
      at.clean()
      return code ? ran.err : ran.out
    },
    /** {name of a change: its lines} of what waits, and the notes, which begin at the margin, under ''. */
    listed(more = {}) {
      const all = {}
      for (const part of at.changes(more).trim().split('\n\n').slice(1)) {
        const [head, ...rest] = part.split('\n')
        if (rest.length) all[head] = rest.join('\n')
        else all[''] = `${all[''] ?? ''}${head}\n`
      }
      return all
    },
    /** The names of what waits. */
    names: (more) => Object.keys(at.listed(more)).filter(Boolean).sort(),
    /** What a folder has over its commit; `files` by their names. */
    read(...given) {
      const [[folder = at.shop], more] = split(given), head = at.commit({ cwd: folder })
      const all = at.ask({ folder, head, before: head, ...more })
      return { ...all, files: Object.fromEntries(all.files.map((one) => [one.name, one])) }
    },
    /** [tree, files in conflict], or why it is not known. */
    merged(onto, commit) {
      const all = at.ask({ onto, commit })
      return all.merged ?? all['not known']
    },
    /** Every file of a folder, with what it has and when it was written. */
    bytes: (folder) => Object.fromEntries(readdirSync(folder, { recursive: true }).sort().map((name) => {
      const path = join(folder, name)
      return [name, isFile(path) && [readFileSync(path).toString('latin1'), lstatSync(path, { bigint: true }).mtimeNs]]
    })),
    left: () => readdirSync(at.tmp).filter((name) => name.startsWith('smff-changes-')).map((name) => join(at.tmp, name)),
    /** [number, that of its parent, its words] of each process of this test. */
    alive: () => start(['ps', '-axo', 'pid=,ppid=,command='], {}).out.split('\n').filter((line) => line.includes(root)).map((line) => line.trim().match(/^(\d+)\s+(\d+)\s+(.*)$/s).slice(1)),
    async until(what, seconds = 10) {
      for (const end = Date.now() + seconds * 1000; Date.now() < end; await Bun.sleep(20)) if (await what()) return true
      return !!(await what())
    },
    /** `changes` at work, in a session of its own. */
    begin(words, { env, ...more } = {}) {
      at.loose = true
      return Bun.spawn([ours(), 'changes', '--root', at.shop, ...words], { cwd: root, env: at.theirs(env), stdin: 'ignore', stdout: 'ignore', stderr: 'ignore', detached: true, ...more })
    },
    /** From here on Git waits for a file that nobody writes. */
    waits() {
      at.loose = true
      at.sh(['mkfifo', join(root, 'waits')])
      at.git('config', 'core.excludesFile', join(root, 'waits'))
    },
    /** Nothing stays, also of a test that fails: each Git is in a group of its own, and one that waits for a file has no other end. */
    async end() {
      if (at.loose) await at.until(() => {
        const all = at.alive()
        for (const [pid] of all) try { process.kill(Number(pid), 'SIGKILL') } catch {}
        return !all.length
      })
      try { rmSync(root, { recursive: true, force: true }) } catch {
        start(['chmod', '-R', 'u+rwx', root], {})
        rmSync(root, { recursive: true, force: true })
      }
    },
  }
  return at
}

const kept = {}
const fresh = () => realpathSync(mkdtempSync(join(process.env.SMFF_TEST_PLACE ?? tmpdir(), 'changes-')))
/** The repository in its first commit; `steps`, with the real SMFF too, whose only check of its own is that `broken` is not there. */
function first(kind) {
  if (kept[kind]) return kept[kind]
  const at = place(fresh())
  for (const name of ['shop', 'home', 'tmp', 'person', 'tests']) mkdirSync(join(at.root, name))
  at.git('init', '-q', '--template=', '-b', 'main')
  at.write('a.txt', 'one\ntwo\nthree\nfour\n')
  at.write('b.txt', 'other\n')
  const commit = at.save('start')
  if (kind !== 'plain') for (const [name, value] of [['user.name', 'Eva'], ['user.email', 'eva@example.com'], ['commit.gpgSign', 'false']]) at.git('config', name, value)
  if (kind === 'steps') {
    for (const name of ['check.sh', BOOT, RUN, '.agents/lib', '.agents/schemas', 'hooks/run-hooks.sh']) cpSync(join(ROOT, name), join(at.shop, name), { recursive: true, filter: (one) => basename(one) !== '__pycache__' })
    const { modules } = JSON.parse(text(join(ROOT, '.agents/schemas/modules.json')))
    for (const name of ['factory', 'changes'].flatMap((name) => modules[name].paths)) if (!name.endsWith('/') && !existsSync(join(at.shop, name))) at.write(name, readFileSync(join(ROOT, name)))
    settings(at)
    at.write('.gitignore', '.harness/*\n!.harness/installed.json\n__pycache__/\n.env\nbuild/\nprogress/work/.workflow.lock\n')
    at.write('feature_list.json', JSON.stringify(FEATURES))
    at.write(PROOF, JSON.stringify({ format_version: 1, feature_id: 'F-1', since: commit }))
    const source = at.sh([ours(), '--version']).out.trim().split(' ')[1], started = ['check.sh', BOOT, RUN, ASKS, TAKER]
    stored(join(at.root, 'programs'), ours(), source)
    at.write(ASKS, `${source}\n`)
    at.write(INVENTORY, JSON.stringify({ format_version: 1, framework_version: '0.9.0', manifest_format: 1, work_record_format: 1, files: Object.fromEntries(started.map((name) => [name, { ownership: 'framework', sha256: digest(readFileSync(join(at.shop, name))) }])) }))
    at.save('SMFF')
  }
  process.on('exit', () => rmSync(at.root, { recursive: true, force: true }))
  return (kept[kind] = { root: at.root, commit })
}
export const settings = (at, more = {}) => at.write('.agents/agentic.json', JSON.stringify({ subagents: [], quality_checks: [{ id: 'own', command: ['sh', '-c', '! test -e broken'] }], ...more }))

export function repository(kind = 'plain') {
  const from = first(kind), at = place(fresh())
  start(['cp', process.platform === 'darwin' ? '-cRp' : '-Rp', `${from.root}/.`, at.root], {})
  at.first = from.commit
  at.git('update-index', '-q', '--refresh') // the copies are other files for its index
  return at
}
/** A test for each kind of project: `make` gives it, and it goes at the end. */
export const tests = (make) => (name, body) => test(name, async () => {
  const at = await make()
  try { await body(at) } finally { await at.end() }
}, 150_000)
export const on = tests(() => repository())

if (import.meta.main) console.log(ours())
