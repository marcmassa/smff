// A copy of this checkout for an export, and a Python that nobody may call (FEAT-025, R1).
import { cpSync, existsSync, mkdirSync, readFileSync } from 'node:fs'
import { basename, dirname, join } from 'node:path'
import { ROOT } from './git.js'
import { digest, put, script, TARGET } from './program.js'

/** The first `python3` of the PATH of a world only leaves what it was asked. `at.untouched()` fails if somebody called it. */
export function withoutPython(at) {
  const mark = join(at.base, 'python')
  for (const name of ['python3', 'python']) script(join(at.base, 'tools', name), `echo "$0 $*" >> '${mark}'\nexit 93`)
  at.untouched = () => { if (existsSync(mark)) throw new Error(`an entry called Python: ${readFileSync(mark, 'utf8')}`) }
}

/** The program of the tests in a store, with its receipt. */
export function stored(store, program, source) {
  const bytes = readFileSync(program), binary = digest(bytes)
  mkdirSync(store, { recursive: true, mode: 0o700 })
  put(join(store, binary), bytes, 0o700)
  put(join(store, `${source}.${TARGET}`), `${source}\n${TARGET}\n${binary}\n`, 0o600)
}

/** This checkout without its tests, in a commit of its own. */
export function distribution(here) {
  const away = { any: ['.git', '.DS_Store', '__pycache__', 'target', '.harness'], [ROOT]: ['tests', '.claude', '.codex', '.cursor', '.gemini'], [join(ROOT, '.agents/program')]: ['source'] }
  cpSync(ROOT, here, { recursive: true, verbatimSymlinks: true, filter: (path) => path === ROOT || !away.any.includes(basename(path)) && !away[dirname(path)]?.includes(basename(path)) })
  for (const words of [['init', '-q'], ['add', '-A'], ['-c', 'user.name=A', '-c', 'user.email=a@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', 'commit', '-qm', 'A version']]) {
    const { exitCode, stderr } = Bun.spawnSync(['git', '-C', here, ...words])
    if (exitCode) throw new Error(`git ${words[0]}: ${stderr}`)
  }
  return here
}

/** That copy with the program of the tests, in it and in the store: its entries run. It gives the program that is in it. */
export function served(here, store, program) {
  const source = Bun.spawnSync([program, '--version']).stdout.toString().trim().split(' ')[1], own = join(distribution(here), 'rs/target/debug/smff')
  stored(store, program, source)
  put(own, readFileSync(program), 0o755)
  put(join(here, '.agents/program/source'), `${source}\n`)
  return own
}
