// The Rust itself, without a network: sizes, crates, licences, format, clippy, the program and every test, over a copy in a folder that
// stays. tests/test_rust_code.sh runs it. RUST_KEPT says where those folders are; --fresh begins with an empty one.
import { dlopen } from 'bun:ffi'
import { spawn, spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { closeSync, existsSync, ftruncateSync, lstatSync, mkdirSync, openSync, readFileSync, readdirSync, realpathSync, rmSync, statSync, writeFileSync, writeSync } from 'node:fs'
import { basename, dirname, join, resolve } from 'node:path'

const PROGRAM_BYTES = 14_000_000
// Without tests. Each unit of FEAT-023 has 2.2 times the bytes that it had in Python, and one that needs more stops
// and asks. `changes` has the limit of its own spec.
const MODULE_BYTES = {
  base: 80_000, kernel: 150_000, log: 33_000, insight: 163_000, checks: 200_000, pace: 118_000, proofs: 130_000,
  flow: 81_000, briefs: 140_000, factory: 140_000, render: 243_000, gates: 109_000, shell: 120_000,
  update: 203_000, changes: 200_000, look: 83_000, map: 90_000, chain: 70_000, orders: 90_000, held: 92_000, talk: 160_000, create: 79_000, panel: 560_000, desk: 60_000, past: 40_000,
  room: 60_000 }
const FILE_BYTES = 20_000
const SECONDS = 180 // for one command
// How many checkouts are checked at once without waiting, and what one folder may have before it begins from nothing.
const FOLDERS = 3
const KEPT_BYTES = 1_000_000_000
const NOTES = '.rustc_info.json' // what Cargo asked the compiler. Each command writes it, so it is asked again each time

const ROOT = resolve(import.meta.dir, '../..')
const refuse = (why) => { throw new Error(why) }
const text = (path) => readFileSync(path, 'utf8')
const sha256 = (data) => createHash('sha256').update(data).digest('hex')

let group, lock
const end = () => { try { process.kill(-group, 'SIGKILL') } catch {} }
for (const [name, number] of [['SIGHUP', 1], ['SIGINT', 2], ['SIGTERM', 15]]) process.on(name, () => { if (group) end(); process.exit(128 + number) })

/** What a command says. It has a group of its own, and nothing of that stays: not after its time, nor what a test left sleeping. */
async function run(cwd, env, ...order) {
  // The lock goes to each child: one that outlives this process still holds the folder.
  const child = spawn(order[0], order.slice(1), { cwd, env, detached: true, stdio: ['ignore', 'pipe', 'pipe', lock] })
  const said = { stdout: [], stderr: [] }, what = order.slice(0, 2).join(' ')
  for (const name in said) child[name].on('data', (part) => said[name].push(part))
  let timer
  try {
    const code = await new Promise((done, fail) => {
      child.on('error', fail).on('close', done)
      group = child.pid
      timer = setTimeout(() => fail(new Error(`${what} timed out after ${SECONDS} seconds`)), SECONDS * 1000)
    })
    const [out, err] = Object.values(said).map((parts) => Buffer.concat(parts).toString())
    return code === 0 ? out : refuse(`${what} failed\n${(out + err).trim()}`)
  } finally {
    clearTimeout(timer)
    if (group) end()
    group = undefined
  }
}

/** Deletes it, also when a test closed a folder in it. */
function away(path) {
  if (!lstatSync(path, { throwIfNoEntry: false })) return
  if (lstatSync(path).isDirectory()) spawnSync('chmod', ['-R', 'u+rwx', path])
  rmSync(path, { recursive: true, force: true })
}

/** Each thing under a folder that is no folder, with its state. It follows no link. */
function* walk(folder, under = '') {
  for (const one of readdirSync(join(folder, under))) {
    const name = under + one, info = lstatSync(join(folder, name), { bigint: true })
    if (info.isDirectory()) yield* walk(folder, `${name}/`)
    else yield [name, info]
  }
}

function limits(files) {
  const totals = {}
  for (const [name, { length }] of files) {
    if (!name.endsWith('.rs')) continue
    const [top, module, ...inner] = name.split('/')
    if (top !== 'rs') refuse(`${name} is code outside rs/, which no limit counts`)
    if (length > FILE_BYTES) refuse(`${name} has ${length} bytes, exceeds ${FILE_BYTES}`)
    if (inner.length && inner[0] !== 'tests') totals[module] = (totals[module] ?? 0) + length
  }
  delete totals.smff // the dispatcher, measured as the linked program
  for (const [module, size] of Object.entries(totals)) {
    if (!Object.hasOwn(MODULE_BYTES, module)) refuse(`${module} needs a source limit in MODULE_BYTES`)
    if (size > MODULE_BYTES[module]) refuse(`${module} has ${size} bytes without tests, exceeds ${MODULE_BYTES[module]}`)
  }
}

/** The crates of Cargo.lock from outside. Each is in crates.txt with its reason. */
function crates(files) {
  // Without the lints of the workspace a crate could have `unsafe` in what only a release compiles.
  for (const [name, data] of files) {
    if (/^rs\/[^/]+\/Cargo\.toml$/.test(name) && Bun.TOML.parse(data.toString()).lints?.workspace !== true) refuse(`${name} does not take the lints of the workspace`)
  }
  const allowed = new Set()
  for (const line of files.get('rs/crates.txt').toString().split('\n')) {
    if (!line.trim() || line.trim().startsWith('#')) continue
    const [name, reason] = line.trim().split(/\s+/)
    if (!reason || allowed.has(name)) refuse(`crates.txt needs one entry with a reason for ${name}`)
    allowed.add(name)
  }
  const outside = Bun.TOML.parse(files.get('rs/Cargo.lock').toString()).package.filter((one) => one.source)
  if (outside.some((one) => one.source !== 'registry+https://github.com/rust-lang/crates.io-index')) refuse('Cargo.lock may use only crates.io')
  const differ = [...allowed.symmetricDifference(new Set(outside.map((one) => one.name)))]
  if (differ.length) refuse(`crates.txt and Cargo.lock disagree on ${differ.sort().join(', ')}`)
  return outside
}

/** Copies those crates from the registry of the person, and nothing else of it. */
function bring(outside, registry, to) {
  const absent = []
  const caches = existsSync(join(registry, 'cache')) ? readdirSync(join(registry, 'cache')).filter((name) => name.startsWith('index.crates.io-')) : []
  for (const { name, version, checksum } of outside) {
    const low = name.toLowerCase(), size = low.length
    const place = size < 3 ? `${size}/${low}` : size === 3 ? `3/${low[0]}/${low}` : `${low.slice(0, 2)}/${low.slice(2, 4)}/${low}`
    const found = caches.map((cache) => [`cache/${cache}/${name}-${version}.crate`, `index/${cache}/.cache/${place}`, `index/${cache}/config.json`])
      .filter((three) => three.every((file) => existsSync(join(registry, file))))
    if (!found.length) absent.push(`${name} ${version}`)
    for (const file of found.flat()) {
      const data = readFileSync(join(registry, file))
      if (file.endsWith('.crate') && sha256(data) !== checksum) refuse(`${file} does not match Cargo.lock`)
      mkdirSync(dirname(join(to, file)), { recursive: true })
      writeFileSync(join(to, file), data)
    }
  }
  if (absent.length) refuse(`This suite needs crates from crates.io (${absent.join(', ')}). Download them: cargo fetch --locked --manifest-path='${ROOT}/rs/Cargo.toml'`)
}

function licences({ packages, workspace_members }) {
  for (const { id, name, source, license } of packages) {
    if (workspace_members.includes(id)) continue
    if (!source) refuse(`${name} is outside the workspace and crates.io`)
    if (!(license ?? '').split(/ OR |\//).some((one) => ['MIT', 'Apache-2.0'].includes(one))) refuse(`${name} needs MIT or Apache-2.0, has '${license ?? ''}'`)
  }
}

/** One of the folders that stay, for this run alone: the one this checkout had, or the oldest that is free, or a new one. */
async function hold(place) {
  mkdirSync(place, { recursive: true, mode: 0o700 })
  const info = lstatSync(place)
  if (!info.isDirectory() || info.uid !== process.getuid() || info.mode & 0o077) refuse(`${place} is not a private folder of this person. Delete it`)
  const { symbols: { flock } } = dlopen(process.platform === 'darwin' ? 'libSystem.B.dylib' : 'libc.so.6', { flock: { args: ['i32', 'i32'], returns: 'i32' } })
  const locks = Array.from({ length: FOLDERS }, (_, at) => join(place, `${at + 1}.lock`))
  const order = (path) => (!existsSync(path) ? Infinity : text(path) === ROOT ? 0 : statSync(path).mtimeMs)
  for (let waits = false; ; waits = true) {
    for (const [, path] of locks.map((path) => [order(path), path]).sort(([one], [other]) => (one < other ? -1 : +(one > other)))) {
      lock = openSync(path, 'a', 0o600)
      if (flock(lock, 2 | 4) === 0) { // LOCK_EX | LOCK_NB
        ftruncateSync(lock)
        writeSync(lock, ROOT)
        return join(realpathSync(place), basename(path, '.lock'))
      }
      closeSync(lock)
    }
    if (!waits) console.error(`Waiting: the ${FOLDERS} folders in ${place} are in use, by ${locks.map(text).join(', ')}`)
    await Bun.sleep(300)
  }
}

/**
 * Makes `to` those files and nothing else. Cargo looks at dates, and sees no file that comes to be, as a second `a/mod.rs`: so a crate
 * with any change is written whole, with the date of now. What is stopped in the middle is still different the next time.
 */
function mirror(files, to) {
  const part = (name) => name.split('/').slice(0, 2).join('/')
  const same = new Set(), changed = new Set()
  for (const [name, info] of existsSync(to) ? walk(to) : []) {
    if (info.isFile() && info.nlink === 1n && files.get(name)?.equals(readFileSync(join(to, name)))) same.add(name)
    else changed.add(part(name))
  }
  for (const name of files.keys()) if (!same.has(name)) changed.add(part(name))
  for (const one of changed) away(join(to, one))
  for (const [name, data] of files) {
    if (!changed.has(part(name))) continue
    mkdirSync(dirname(join(to, name)), { recursive: true })
    writeFileSync(join(to, name), data)
  }
}

/** The sum and the date of each file that was built: by the dates Cargo decides. Programs and examples are copied again each time. */
function contents(target) {
  const files = {}
  let size = 0, last = 0
  for (const [name, info] of walk(target)) {
    if (name === NOTES) continue
    files[name] = [info.isFile() ? sha256(readFileSync(join(target, name))) : 'no file', /^[^/]+\/(examples\/)?[^/]+$/.test(name) ? '' : `${info.mtimeNs}`]
    size += Number(info.size)
    last = Math.max(last, Number(info.mtimeNs / 1_000_000n))
  }
  return { files, size, last }
}

/** Why nothing that was built before can be used, or nothing. */
function useless(target, record, made) {
  try {
    if (!lstatSync(target).isDirectory()) return 'the folder of what was built is a link'
    if (!existsSync(record)) return 'the run of before did not end'
    const kept = JSON.parse(text(record)), { files, size } = contents(target)
    if (kept.made !== made) return 'the compiler, its settings or the crates are others'
    if (!Bun.deepEquals(kept.files, files)) return 'what was built has changed since then'
    // What is written now would be older than what was built, and Cargo would not see it.
    if (!(kept.at <= Date.now())) return 'the clock went back'
    if (size > KEPT_BYTES) return `it had ${size} bytes`
  } catch (error) {
    return error.code === 'ENOENT' ? 'nothing was built here' : `what was built cannot be read: ${error.message}`
  }
}

async function check(fresh) {
  const work = await hold(process.env.RUST_KEPT ?? refuse('RUST_KEPT has to say where the folders that stay are'))
  const [target, record, source, cache] = ['target', 'built.json', 'src', 'cargo'].map((name) => join(work, name)), rs = join(source, 'rs')
  if (fresh || !lstatSync(work, { throwIfNoEntry: false })?.isDirectory()) away(work)
  mkdirSync(work, { recursive: true, mode: 0o700 })
  for (const name of readdirSync(work)) if (!['target', 'built.json', 'src'].includes(name)) away(join(work, name))
  for (const name of ['home', 'cargo', 'tmp']) mkdirSync(join(work, name))
  const cargo = Bun.which('cargo') ?? refuse('Rust checks need cargo in PATH')
  // Without what a debugger reads: with it a build of today is over KEPT_BYTES, and nothing would ever be kept.
  const env = { PATH: '/usr/bin:/bin', HOME: join(work, 'home'), TMPDIR: join(work, 'tmp'), CARGO_HOME: cache, CARGO_INCREMENTAL: '0', CARGO_NET_OFFLINE: 'true', CARGO_PROFILE_DEV_DEBUG: '0',
    RUSTUP_HOME: process.env.RUSTUP_HOME, RUSTUP_AUTO_INSTALL: '0', GIT_CONFIG_GLOBAL: '/dev/null', GIT_CONFIG_NOSYSTEM: '1' }

  // The same files as build.sh: with those of rs/inputs, and never rs/target.
  const names = (await run(ROOT, env, 'bash', '-c', 'source rs/source.sh && source_files')).split('\n').filter(Boolean)
  const files = new Map(names.map((name) => [name, readFileSync(join(ROOT, name))]))
  limits(files)
  bring(crates(files), process.env.BASE_REGISTRY, join(cache, 'registry'))
  for (let folder = rs; ; folder = dirname(folder)) {
    for (const name of ['.cargo/config', '.cargo/config.toml', ...(folder === rs ? [] : ['clippy.toml', '.clippy.toml'])]) {
      if (folder === rs ? files.has(`rs/${name}`) : existsSync(join(folder, name))) refuse(`Cargo or Clippy would read ${join(folder, name)}. Use a clean source and TMPDIR`)
    }
    if (folder === '/') break
  }

  // rustup is asked outside the checkout, and then its toolchain is used directly.
  const sysroot = (await run('/', { ...env, PATH: `${dirname(cargo)}:/usr/bin:/bin` }, 'rustc', '--print', 'sysroot')).trim()
  Object.assign(env, { PATH: `${sysroot}/bin:/usr/bin:/bin`, DYLD_FALLBACK_LIBRARY_PATH: `${sysroot}/lib`, CARGO_TARGET_DIR: target,
    SMFF_SOURCE: sha256(names.map((name) => `${name} ${sha256(files.get(name))}\n`).join('')),
    CARGO_ENCODED_RUSTFLAGS: `--remap-path-prefix=${work}=/smff\x1f--remap-path-prefix=${sysroot}=/rust` })
  // What decides how all the crates are built. Of the files of no crate, the lists and the scripts do not.
  const shared = names.filter((name) => /^rs\/[^/]+$/.test(name) && !/\.(txt|sh)$/.test(name)).map((name) => [name, sha256(files.get(name))])
  const made = JSON.stringify([await run('/', env, 'rustc', '-vV'), env.CARGO_ENCODED_RUSTFLAGS, shared])
  const why = useless(target, record, made) // before a file is written: by its date Cargo has to see it
  if (why) {
    console.error(`${work}: from nothing, ${why}`)
    away(target)
  }
  rmSync(join(target, NOTES), { force: true })
  try { mirror(files, source) } catch { away(source); mirror(files, source) }

  const build = ['--offline', '--locked', '--target-dir', target, '-j', '4'], all = ['--workspace', '--all-features']
  licences(JSON.parse(await run(rs, env, 'cargo', 'metadata', '--offline', '--locked', '--format-version', '1')))
  // The first git in a new TMPDIR looks for the tools of Xcode, and a test of base gives it two seconds.
  if (process.platform === 'darwin') await run(rs, env, 'git', '--version')
  await run(rs, env, 'cargo', 'fmt', '--all', '--check')
  rmSync(record, { force: true })
  try {
    await run(rs, env, 'cargo', 'clippy', ...build, ...all, '--all-targets', '--no-deps', '--', '-D', 'warnings', '-F', 'unsafe-code')
    await run(rs, env, 'cargo', 'test', ...build, ...all, '--no-run')
    await run(rs, env, 'cargo', 'build', ...build, '--release', '--bin', 'smff')
  } finally {
    // Before any test runs: what one leaves in the target is not taken for something that was built.
    if (existsSync(target)) {
      const { files, last } = contents(target)
      writeFileSync(record, JSON.stringify({ made, files, at: Math.max(last, Date.now()) })) // the clock can go back during the build
    }
  }
  const { size } = statSync(join(target, 'release/smff'))
  if (size > PROGRAM_BYTES) refuse(`release/smff has ${size} bytes, exceeds ${PROGRAM_BYTES}`)
  await run(rs, env, 'cargo', 'test', ...build, ...all)
  console.log(`release/smff has ${size} bytes of ${PROGRAM_BYTES}`)
}

const asked = process.argv.slice(2)
if (asked.length > 1 || (asked.length && asked[0] !== '--fresh')) {
  console.error('Usage: bash tests/test_rust_code.sh [--fresh]')
  process.exit(2)
}
try {
  await check(asked.length === 1)
  process.exit(0)
} catch (error) {
  console.error(error.message)
  process.exit(1)
}
