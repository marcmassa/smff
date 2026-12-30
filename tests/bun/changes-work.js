// The repository of changes.js with more in it, for what `changes` saves and for the next steps that it prints: a worktree whose files can
// be saved, or the real SMFF, whose commands are run as a person copies them.
import { closeSync, constants, existsSync, ftruncateSync, mkdirSync, openSync, readFileSync, readdirSync, rmSync, statSync, writeSync } from 'node:fs'
import { ROOT, after, chmod, found, has, join, lacks, lines, repository, same, settings, split, tests, text, yes } from './changes.js'
import { libc } from './gates.js'

function saving(kind) {
  const at = repository(kind)
  return Object.assign(at, {
    /** The tree that --diff gives to be saved. */
    told(...given) {
      const [words, { name = 'total', ...more }] = split(given)
      const trees = found(at.changes(name, '--diff', ...words, more), /--save=([0-9a-f]{40})$/gm)
      same(trees.length, 1)
      return trees[0]
    },
    keep(tree, ...given) {
      const [words, { name = 'total', text = 'Sums\n', ...more }] = split(given)
      return at.changes(name, `--save=${tree}`, ...words, { text, ...more })
    },
    own: (folder = at.work) => at.git('rev-parse', '--absolute-git-dir', { cwd: folder }).trim(),
    index: (folder) => readFileSync(join(at.own(folder), 'index')).toString('latin1'),
    /** The files that a commit changes. */
    files(...given) {
      const [[commit = 'HEAD'], { folder = at.work }] = split(given)
      return at.git('diff-tree', '-r', '--no-commit-id', '--name-only', '-z', commit, { cwd: folder }).split('\0').slice(0, -1)
    },
    status: (folder = at.work) => at.git('status', '--porcelain', '-uall', { cwd: folder }).split('\n').slice(0, -1),
    hook: (name, said) => chmod(at.write(`.git/hooks/${name}`, `#!/bin/sh\n${said}`), 0o755),
    /** Nothing changes: neither the commit, nor what is prepared, nor the files, nor what is left in the Git folder. */
    refuse(...given) {
      const [words, { tree = at.told(), code = 1, folder = at.work, ...more }] = split(given)
      // Git keeps there the message of a commit that failed.
      const now = () => [at.commit({ cwd: folder }), at.index(folder), at.bytes(folder), readdirSync(at.own(folder)).filter((name) => name !== 'COMMIT_EDITMSG').sort()]
      const was = now(), said = at.keep(tree, ...words, { code, ...more })
      same(now(), was)
      return said
    },
    /** The variables of a Git that does something once, when a command of it is asked for: `git` in `then` is the real one. */
    fake(when, then) {
      const once = join(at.root, 'once'), real = Bun.which('git')
      rmSync(once, { recursive: true, force: true })
      const place = at.write('bin/git', `#!/bin/sh
export PATH='${at.env.PATH}'
real='${real}'
case "$*" in ${when}) if mkdir '${once}' 2>/dev/null; then
${then}
fi ;; esac
exec "$real" "$@"
`, at.root)
      chmod(place, 0o755)
      return { PATH: `${join(at.root, 'bin')}:${at.env.PATH}` }
    },
    /** The command that `changes` gives for a save that was cut after its commit, as it is. Its lock can be left or not: the process can end before it takes it away. */
    recover(left) {
      const said = at.changes(), [command] = found(said, /To go on:\n {2}((?:rm -f \S+ && )?git .*)/g)
      has(said, 'was made, and what is prepared does not have it yet')
      has(at.refuse({ tree: '0'.repeat(40) }), 'was cut')
      at.sh(['sh', '-c', command])
      same(at.status(), left)
      lacks(at.changes(), 'was cut')
    },
    /** It is killed while a hook waits; what it says is that of the next one. */
    async cut(hook) {
      at.write('a.txt', 'mine\n', at.work)
      at.write('.env', 'KEY=1\n', at.work)
      at.git('add', '.env', { cwd: at.work })
      const tree = at.told(), waiting = join(at.root, 'waiting')
      at.hook(hook, `touch '${waiting}'; sleep 60\n`)
      const child = at.begin(['total', `--save=${tree}`], { stdin: Buffer.from('Sums\n') })
      yes(await at.until(() => existsSync(waiting)), 'the hook began')
      child.kill('SIGKILL')
      yes(await at.until(() => !at.alive().length && !at.left().length), 'neither the hook nor its Git stay')
      rmSync(join(at.shop, '.git/hooks', hook))
    },
    /** An order that works in a folder: the way to end it, or null when another has its turn. */
    order(folder, name) {
      const orders = join(at.shop, '.git/smff/orders'), { dev, ino } = statSync(folder)
      mkdirSync(orders, { recursive: true, mode: 0o700 })
      const turn = openSync(join(orders, `.turn-${dev}-${ino}`), constants.O_RDWR | constants.O_CREAT, 0o600)
      if (libc.flock(turn, 2 | 4) !== 0) { // exclusive, and without a wait
        closeSync(turn)
        return null
      }
      ftruncateSync(turn, 0)
      writeSync(turn, `${name} write`, 0)
      return () => closeSync(turn)
    },
    /** Who has the turn of a folder. */
    turn(folder) {
      const { dev, ino } = statSync(folder)
      return text(join(at.shop, `.git/smff/orders/.turn-${dev}-${ino}`)).split(' ')[0]
    },
  })
}
function work() {
  const at = saving('saving')
  at.work = at.tree('work', 'feat/total')
  return at
}

const KNOWN = { '<who>': 'Eva', '<where they said it>': 'chat', '<why>': 'small', '<role>': 'human-reviewer', '<what>': 'records', '<message>': 'Sums' }
export function steps() {
  const at = saving('steps')
  Object.assign(at.env, { HOME: at.home, TMPDIR: at.tmp, PYTHONDONTWRITEBYTECODE: '1', SMFF_PROGRAMS: join(at.root, 'programs') })
  return Object.assign(at, {
    settings: (more) => settings(at, more),
    /** The one line of a command that has a word, as a person copies it, with what only they know. */
    commandOf(said, word) {
      const all = lines(said).filter((line) => line.startsWith('  ') && line.includes(word))
      same(all.length, 1, `${word} in:\n${said}`)
      return Object.entries(KNOWN).reduce((line, [name, known]) => line.replaceAll(name, known), all[0].slice(2))
    },
    /** Runs it in a folder that is not of the project, unless it is one for the folder where it was asked. */
    do(said, word, { cwd = at.root, ok = true, text: message = 'work\n' } = {}) {
      const command = at.commandOf(said, word), place = at.write('message.txt', message, cwd)
      const done = at.sh(['bash', '-c', command], { cwd, ok: false })
      rmSync(place)
      same(done.code === 0, ok, `${command}\n${done.out}${done.err}`)
      return done.out + done.err
    },
    /** With the program in the place of the launcher, which is not built in this project. */
    saves({ name = 'total', root } = {}) {
      const said = at.changes(name, '--diff', { root })
      at.keep(said.match(/--save=(\w+)/)[1], { name, root })
    },
    letsIn(said, commit, line = 'main') {
      has(said, `integrate ${commit} --into=main --message=`)
      has(at.do(said, ' integrate '), '[PASS] main moved to')
      same(at.commit(`${line}^2`), commit)
      same(at.git('log', '-1', '--format=%s', line).trim(), 'Merge branch feat/total')
    },
    json: (name, folder = at.shop) => JSON.parse(text(join(folder, name))),
    /** The command after `mark`, in the one line that has it. */
    after(said, mark) {
      const all = lines(said).filter((line) => line.includes(mark))
      same(all.length, 1, `${mark} in:\n${said}`)
      return after(all[0], mark)
    },
  })
}
export const onWork = tests(work), onSteps = tests(steps)
