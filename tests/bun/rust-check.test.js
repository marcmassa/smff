// R10 of FEAT-024: what tests/bun/rust-check.js refuses, over small checkouts. Only the first test asks the real Cargo.
import { afterAll, expect, test } from 'bun:test'
import { chmodSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, utimesSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { ROOT } from './git.js'
import { digest, put, quoted, script } from './program.js'

const all = realpathSync(mkdtempSync(join(tmpdir(), 'rust check ')))
afterAll(() => rmSync(all, { recursive: true, force: true }))
const read = (path) => (existsSync(path) ? readFileSync(path, 'utf8') : '')
const until = async (ready) => { while (!ready()) await Bun.sleep(20) }
const alive = (pid) => { try { process.kill(+pid, 0); return true } catch { return false } }
const LOCK = 'version = 4\n\n[[package]]\nname = "base"\nversion = "0.1.0"\n\n[[package]]\nname = "smff"\nversion = "0.1.0"\n'
const crate = (name) => `[package]\nname = "${name}"\nversion = "0.1.0"\nedition = "2024"\n\n[lints]\nworkspace = true\n`

/** A checkout that passes, with a Cargo that is a script unless `real`. `at.when(command, lines)` says what that one does more. */
function small(real) {
  const base = mkdtempSync(join(all, 'one ')), env = { PATH: process.env.PATH, RUSTUP_HOME: process.env.RUSTUP_HOME, TMPDIR: base, BASE_REGISTRY: join(base, 'registry'), RUST_KEPT: join(base, 'kept') }
  const at = {
    base, env, here: join(base, 'checkout'), work: join(base, 'kept/1'),
    /** With a date of long ago: Cargo alone would not see the change. */
    put(name, said) { utimesSync(put(join(at.here, name), said), 1e9, 1e9) },
    when: (command, lines) => put(join(base, `do-${command}`), lines),
    start(here = at.here) {
      const ran = Bun.spawn([process.execPath, join(here, 'tests/bun/rust-check.js')], { env, stdout: 'pipe', stderr: 'pipe' })
      return Object.assign(ran, { said: Promise.all([ran.stdout.text(), ran.stderr.text(), ran.exited]).then(([out, err, code]) => ({ code, said: out + err })) })
    },
    passes: async (said = '') => expect(await at.start().said).toEqual({ code: 0, said: expect.stringContaining(said) }),
    refuses: async (why) => expect(await at.start().said).toEqual({ code: 1, said: expect.stringContaining(why) }),
    checkout(here = at.here) {
      for (const name of ['tests/bun/rust-check.js', 'rs/source.sh', '.agents/program/run.sh']) {
        mkdirSync(dirname(join(here, name)), { recursive: true })
        copyFileSync(join(ROOT, name), join(here, name))
      }
      for (const [name, said] of Object.entries({ 'rs/inputs': 'pages\n', 'pages/start.html': 'a page', 'rs/crates.txt': '# None.\n', 'rs/Cargo.lock': LOCK,
        'rs/Cargo.toml': '[workspace]\nresolver = "3"\nmembers = ["base", "smff"]\n\n[workspace.lints.rust]\nunsafe_code = "forbid"\n',
        'rs/base/Cargo.toml': crate('base'), 'rs/base/src/lib.rs': 'pub mod part;\n', 'rs/base/src/part.rs': 'pub const ONE: u8 = 1;\n',
        'rs/smff/Cargo.toml': crate('smff'), 'rs/smff/src/main.rs': 'fn main() {}\n', 'rs/smff/tests/one.rs': '#[test]\nfn one() {\n    assert_eq!(1, 1);\n}\n' })) put(join(here, name), said)
      return here
    },
  }
  at.checkout()
  if (!real) {
    script(join(base, 'rust/bin/rustc'), `case "$1" in --print) echo ${quoted(join(base, 'rust'))} ;; *) echo rustc 1 ;; esac`)
    script(join(base, 'rust/bin/cargo'), `base=${quoted(base)}
[ ! -e "$base/do-$1" ] || . "$base/do-$1"
case "$1" in
metadata) [ -e "$base/metadata" ] && cat "$base/metadata" || echo '{"packages": [], "workspace_members": []}' ;;
build) mkdir -p "$CARGO_TARGET_DIR/release/deps"; echo built | tee "$CARGO_TARGET_DIR/release/smff" > "$CARGO_TARGET_DIR/release/deps/one" ;;
esac`)
    env.PATH = `${join(base, 'rust/bin')}:${env.PATH}`
  }
  return at
}

test('a fault in the Rust is refused, also over what was built when there was none', async () => {
  const at = small(true)
  await at.passes('nothing was built here')
  const built = read(join(at.work, 'built.json'))
  for (const [name, said, why] of [
    ['rs/smff/src/main.rs', 'fn main()  {}\n', 'cargo fmt failed'],
    ['rs/smff/src/main.rs', 'fn main() {\n    let one = 1;\n}\n', 'cargo clippy failed'],
    ['rs/smff/tests/one.rs', '#[test]\nfn one() {\n    assert_eq!(1, 2);\n}\n', 'cargo test failed'],
    ['rs/base/src/part/mod.rs', 'pub const ONE: u8 = 1;\n', 'failed'],
    ['rs/base/Cargo.toml', crate('base').split('\n[lints]')[0], 'does not take the lints'],
  ]) {
    const before = read(join(at.here, name))
    at.put(name, said)
    const done = await at.start().said
    expect([name, done]).toEqual([name, { code: 1, said: expect.stringContaining(why) }])
    expect(done.said).not.toContain('from nothing')
    if (before) at.put(name, before)
    else rmSync(join(at.here, name))
  }
  expect(built).toContain('"made"')
  await at.passes()
})

test('what stays is used again only when it is what was built', async () => {
  const at = small(), record = join(at.work, 'built.json'), one = join(at.work, 'target/release/deps/one')
  await at.passes('nothing was built here')
  expect((await at.start().said).said).not.toContain('from nothing')
  const kept = (change) => writeFileSync(record, JSON.stringify(Object.assign(JSON.parse(read(record)), change)))
  for (const [why, change] of Object.entries({
    'has changed': () => writeFileSync(one, 'other'), 'has changed ': () => utimesSync(one, 1e9, 1e9), 'has changed  ': () => put(join(at.work, 'target/debug/planted'), ''),
    'did not end': () => rmSync(record), 'the clock went back': () => kept({ at: Date.now() + 1e6 }), 'cannot be read': () => writeFileSync(record, '{'),
    'the compiler': () => script(join(at.base, 'rust/bin/rustc'), `[ "$1" = -vV ] && echo rustc 2 || echo ${quoted(join(at.base, 'rust'))}`) })) {
    change()
    await at.passes(why.trim())
    expect([why, (await at.start().said).said]).toEqual([why, expect.not.stringContaining('from nothing')])
  }
  at.when('test', 'echo left > "$CARGO_TARGET_DIR/release/deps/one"') // a test that writes where the build is
  await at.passes()
  await at.passes('has changed')
})

test('each crate and each file has its limit, and no code is outside rs/', async () => {
  const at = small(), line = (bytes) => `//${'x'.repeat(bytes - 3)}\n`
  const parts = (folder, bytes) => { for (let part = 0; part < 4; part++) at.put(`rs/base/${folder}/p${part}.rs`, line(bytes)) }
  parts('tests', 20_000)
  parts('src', 19_980)
  await at.passes()
  for (const [name, bytes, why] of [['rs/base/src/p4.rs', 100, 'base has 80057 bytes without tests, exceeds 80000'], ['rs/smff/src/p4.rs', 20_001, 'has 20001 bytes, exceeds 20000'],
    ['rs/other/src/lib.rs', 10, 'other needs a source limit'], ['pages/one.rs', 10, 'is code outside rs/']]) {
    at.put(name, line(bytes))
    await at.refuses(why)
    rmSync(join(at.here, name))
  }
})

test('a crate from outside is one that is allowed, whole and with a good licence', async () => {
  const at = small(), archive = join(at.base, 'registry/cache/index.crates.io-1/one-1.0.0.crate'), index = join(at.base, 'registry/index/index.crates.io-1')
  const lock = (source) => at.put('rs/Cargo.lock', `${LOCK}\n[[package]]\nname = "one"\nversion = "1.0.0"\nsource = "${source}"\nchecksum = "${digest('one')}"\n`)
  const licence = (license, source = 'registry') => put(join(at.base, 'metadata'), JSON.stringify({ workspace_members: ['smff'], packages: [{ id: 'smff', source: null }, { id: 'one', name: 'one', source, license }] }))
  const good = () => {
    lock('registry+https://github.com/rust-lang/crates.io-index')
    at.put('rs/crates.txt', 'one  A reason.\n')
    put(archive, 'one')
    licence('MIT OR Unlicense')
  }
  put(join(index, 'config.json'), '{}')
  put(join(index, '.cache/3/o/one'), 'one')
  good()
  await at.passes()
  for (const [why, change] of [['disagree on one', () => at.put('rs/crates.txt', '')], ['with a reason for one', () => at.put('rs/crates.txt', 'one\n')], ['only crates.io', () => lock('git+https://example.invalid/one')],
    ['does not match Cargo.lock', () => put(archive, 'two')], ['cargo fetch', () => rmSync(archive)], ["has 'GPL-3.0'", () => licence('GPL-3.0')], ['outside the workspace', () => licence('MIT', null)]]) {
    change()
    await at.refuses(why)
    good()
  }
})

test('a program that is too large is refused', async () => {
  const at = small()
  at.when('build', 'mkdir -p "$CARGO_TARGET_DIR/release"; dd if=/dev/zero of="$CARGO_TARGET_DIR/release/smff" bs=1 count=1 seek=14000000 2>/dev/null; exit')
  await at.refuses('release/smff has 14000001 bytes, exceeds 14000000')
})

test('a command that hangs ends with all that it started, and so when the check is stopped', async () => {
  const at = small(), tool = join(at.here, 'tests/bun/rust-check.js'), pid = join(at.base, 'pid'), code = read(tool)
  at.when('clippy', `sleep 50 & echo $! > ${quoted(pid)}; sleep 50`)
  const ran = at.start()
  await until(() => read(pid).endsWith('\n'))
  ran.kill('SIGTERM')
  expect((await ran.said).code).toBe(143)
  await until(() => !alive(read(pid)))
  expect(code).toContain('const SECONDS = 180 ')
  writeFileSync(tool, code.replace('const SECONDS = 180 ', 'const SECONDS = 1 '))
  await at.refuses('cargo clippy timed out after 1 seconds')
  await until(() => !alive(read(pid)))
}, 20_000)

test('two at once have a folder each, also when one was killed and its Cargo goes on', async () => {
  const at = small(), other = at.checkout(join(at.base, 'other')), go = join(at.base, 'go'), folders = join(at.base, 'folders')
  at.when('clippy', `echo "$CARGO_TARGET_DIR" >> ${quoted(folders)}; [ -e "$base/first" ] || { : > "$base/first"; while [ ! -e ${quoted(go)} ]; do sleep 0.1; done; }`)
  const first = at.start()
  await until(() => read(folders).endsWith('\n'))
  expect((await at.start(other).said).code).toBe(0)
  first.kill('SIGKILL')
  await first.exited
  await at.passes()
  put(go, '')
  expect(read(folders).trim().split('\n').map((name) => name.split('/').at(-2))).toEqual(['1', '2', '2'])
}, 20_000)

test('nothing of others decides: neither an open folder nor the settings of a folder above', async () => {
  const at = small(), place = at.env.RUST_KEPT
  for (const name of ['.cargo/config.toml', 'clippy.toml']) {
    put(join(at.base, name), '')
    await at.refuses(`would read ${join(at.base, name)}`)
    rmSync(join(at.base, name))
  }
  chmodSync(place, 0o777)
  await at.refuses('is not a private folder')
  chmodSync(place, 0o700)
  await at.passes()
  expect(readdirSync(place).sort()).toEqual(['1', '1.lock'])
})
