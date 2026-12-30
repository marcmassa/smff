// What Cargo builds for the tests, in a copy of its own for each process. On macOS each `cargo build` takes its result away and puts it
// again, also when nothing changed: with several suites at once, the program of one was not there for a moment.
import { copyFileSync, mkdirSync, readdirSync, rmSync } from 'node:fs'
import { basename, join, resolve } from 'node:path'

const RS = resolve(import.meta.dir, '../../rs'), TARGET = join(RS, 'target')
const alive = (pid) => { try { process.kill(pid, 0); return true } catch (error) { return error.code === 'EPERM' } }
/** The process that uses them: another one when it builds for a whole suite. */
const OWNER = process.env.SMFF_BUILT_FOR ?? process.pid
let folder

/** Builds with these words, and gives a copy of `name`, a file of rs/target/debug. */
export function built(name, words, env = process.env) {
  const ran = Bun.spawnSync(['cargo', 'build', '--offline', '--locked', '-q', '-j2', '--target-dir', TARGET, ...words], { cwd: RS, env, stdout: 'ignore', stderr: 'pipe' })
  if (ran.exitCode !== 0) throw new Error(`cargo build ${words.join(' ')}: ${ran.stderr}`)
  if (!folder) {
    for (const one of readdirSync(TARGET)) if (/^suite-\d+$/.test(one) && !alive(+one.slice(6))) rmSync(join(TARGET, one), { recursive: true, force: true })
    folder = join(TARGET, `suite-${OWNER}`) // as deep as `debug`: the program finds its checkout from where it is
    mkdirSync(folder, { recursive: true })
    if (OWNER === process.pid) process.on('exit', () => rmSync(folder, { recursive: true, force: true }))
  }
  const own = join(folder, basename(name))
  for (let turn = 0; ; turn++) {
    try { copyFileSync(join(TARGET, 'debug', name), own); return own } catch (error) { if (error.code !== 'ENOENT' || turn > 100) throw error }
    Bun.sleepSync(50)
  }
}

/** The program of the tests, with the digest of the source of this checkout. */
export function build() {
  const said = Bun.spawnSync(['bash', 'rs/source.sh'], { cwd: join(RS, '..'), stdout: 'pipe', stderr: 'pipe' })
  if (said.exitCode !== 0) throw new Error(`rs/source.sh: ${said.stderr}`)
  return built('smff', ['-p', 'smff', '--bin', 'smff'], { ...process.env, SMFF_SOURCE: said.stdout.toString().trim() })
}
