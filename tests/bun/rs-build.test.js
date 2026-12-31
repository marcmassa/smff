// `rs/build.sh`: what it puts in the store is whole and of the source that it says. Cargo is the real one in the first test, with a small
// crate, and a script in the others.
import { expect } from 'bun:test'
import { appendFileSync, existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { beside } from './gates.js'
import { ASKS, digest, ONE, person, put, quoted, script, sourceOf, state, TARGET } from './program.js'

const mode = (path) => statSync(path).mode & 0o7777
const programs = (at) => readdirSync(at.store).filter((name) => !name.includes('.'))

beside('a normal build checks for old programs only after publishing its source and receipt', async () => {
  await using at = person()
  const here = at.checkout()
  put(join(here, 'rs/smff/src/bin/old-programs.rs'), `use std::{env, fs, path::PathBuf};
fn main() {
    let mut args = env::args_os().skip(1);
    let store = PathBuf::from(args.next().unwrap());
    let target = args.next().unwrap().into_string().unwrap();
    let source = fs::read_to_string(".agents/program/source").unwrap();
    assert_eq!(source.trim(), env!("SMFF_SOURCE"));
    let receipt = fs::read_to_string(store.join(format!("{}.{target}", source.trim()))).unwrap();
    assert!(store.join(receipt.lines().nth(2).unwrap()).is_file());
    fs::write(store.join(".checked"), source).unwrap();
}`)
  await at.build(here)
  expect(readFileSync(join(at.store, '.checked'), 'utf8')).toBe(sourceOf(here) + '\n')
}, 90_000)

beside('the real Cargo builds the source of the checkout, and nothing that the person has set runs', async () => {
  await using at = person()
  const here = at.checkout(), source = sourceOf(here), planted = script(join(at.base, 'planted'), `touch ${quoted(at.mark)}\nexec "$@"`)
  put(join(here, 'rs/target/local'), 'not a source file')
  put(join(at.env.HOME, '.cargo/config.toml'), `[build]\nrustc-wrapper = "${planted}"\n`)
  await at.run(['cargo', 'check', '-q', '--offline', '--locked', '--manifest-path', join(here, 'rs/Cargo.toml'), '--target-dir', join(at.base, 'alone')], { SMFF_SOURCE: ONE })
  expect(at.ran()).toBe(true)
  const { out } = await at.build(here, { RUSTC_WRAPPER: planted, CARGO_BUILD_RUSTC_WRAPPER: planted, RUSTFLAGS: `-Clinker=${planted}`, CARGO_ENCODED_RUSTFLAGS: `-Clinker=${planted}`, RUSTC: planted, CARGO_TARGET_DIR: join(at.base, 'elsewhere') })
  expect([out, at.ran(), existsSync(join(at.base, 'elsewhere'))]).toEqual([`Built smff ${source}\n`, false, false])
  const program = at.installed(source)
  expect(readFileSync(at.receipt(source), 'utf8')).toBe(`${source}\n${TARGET}\n${digest(readFileSync(program))}\n`)
  expect([at.store, at.receipt(source), program].map(mode)).toEqual([0o700, 0o600, 0o500])
  expect(readFileSync(program).includes(at.base)).toBe(false)
  expect(readFileSync(join(here, ASKS), 'utf8')).toBe(`${source}\n`)
  expect((await at.launch(at.project(source))).out).toBe(`smff ${source}\n`)
  expect(readdirSync(join(here, 'rs/target'))).toEqual(['local'])
}, 90_000)

beside('a build that is cut leaves the program of before, and nothing that is not whole', async () => {
  await using at = person()
  const here = at.checkout(), end = 'kill -9 $PPID; exit'
  at.falseCargo()
  await at.build(here)
  const before = sourceOf(here), old = at.project(before), was = state(at.store)
  appendFileSync(join(here, 'rs/smff/src/main.rs'), '// another version\n')
  const source = sourceOf(here), now = at.project(source, 'now')
  for (const [tool, first, last] of [['cat', `head -c 20 "$@"\n${end}`], ['cat', '', end], ['chmod', '', end], ['ln', end], ['ln', '', end], ['mv', end]]) {
    at.tool(tool, first, last)
    expect((await at.build(here, { code: null })).signal).toBe('SIGKILL')
    at.tool(tool)
    expect(state(at.store)).toMatchObject(was)
    for (const name of programs(at)) expect(digest(readFileSync(join(at.store, name)))).toBe(name)
    expect((await at.launch(old)).out).toBe(`smff ${before}\n`)
    await at.refused(now, 'this version is not built here')
  }
  await at.build(here)
  expect((await at.launch(now)).out).toBe(`smff ${source}\n`)
  expect((await at.launch(old)).out).toBe(`smff ${before}\n`)
})

beside('a build publishes no copy that is not whole, and no program of another source', async () => {
  await using at = person()
  const here = at.checkout()
  at.falseCargo()
  script(join(at.base, 'tools/cat'), 'head -c 20 "$@"')
  expect((await at.build(here, { code: 2 })).err).toContain('is not whole')
  at.tool('cat')
  expect(readdirSync(at.store)).toEqual([])
  const cargo = join(at.base, 'rust/bin/cargo')
  writeFileSync(cargo, readFileSync(cargo, 'utf8').replace('echo smff $SMFF_SOURCE', `echo smff ${ONE}`))
  expect((await at.build(here, { code: 2 })).err).toContain('does not answer with its source digest')
  expect(readdirSync(at.store).filter((name) => name.includes('.'))).toEqual([])
})

beside('a build does not write over a program that was changed, nor over one that is right', async () => {
  await using at = person()
  const here = at.checkout()
  at.falseCargo()
  await at.build(here)
  const program = at.installed(sourceOf(here)), { ino, mtimeMs } = statSync(program)
  await at.build(here)
  expect(statSync(program)).toMatchObject({ ino, mtimeMs })
  await at.run(['chmod', '700', program])
  appendFileSync(program, `touch ${quoted(at.mark)}\n`)
  const changed = readFileSync(program)
  expect((await at.build(here, { code: 2 })).err).toContain(`${program} was changed. Delete it`)
  expect([readFileSync(program).equals(changed), at.ran()]).toEqual([true, false])
})

beside('what is compiled is the source of the digest, though it is edited meanwhile, and a planted one is refused', async () => {
  await using at = person()
  const here = at.checkout(), source = sourceOf(here), crate = 'registry/cache/index.crates.io-1/one-1.0.0.crate', lock = join(here, 'rs/Cargo.lock')
  at.falseCargo()
  await at.build(here)
  const whole = at.installed(source)
  await at.run(['rm', '-rf', at.store])
  script(join(at.base, 'during'), `echo '// an edit' >> ${quoted(join(here, 'rs/smff/src/main.rs'))}`)
  await at.build(here)
  expect(sourceOf(here)).not.toBe(source)
  expect(at.installed(source)).toBe(whole)
  const builds = at.builds()
  put(join(at.env.HOME, '.cargo', crate), 'changed')
  const before = readFileSync(lock)
  appendFileSync(lock, `\n[[package]]\nname = "one"\nversion = "1.0.0"\nchecksum = "${digest('whole')}"\n`)
  expect((await at.build(here, { code: 2 })).err).toContain('is not the crate that Cargo.lock names')
  writeFileSync(lock, before)
  put(join(here, 'rs/.cargo/config.toml'), '[build]\n')
  expect((await at.build(here, { code: 2 })).err).toContain('the source has settings of Cargo: rs/.cargo/config.toml')
  await at.run(['rm', '-r', join(here, 'rs/.cargo')])
  await at.run(['ln', '-s', '/etc/hosts', join(here, 'rs/link')])
  expect((await at.build(here, { code: 2 })).err).toContain('Not a plain source path: rs/link')
  expect(at.builds()).toBe(builds)
})

beside('an older version is built from the history, and a digest that is not in it builds nothing', async () => {
  await using at = person()
  const here = at.checkout(), git = (...words) => at.run(['git', '-C', here, ...words]), first = sourceOf(here)
  at.falseCargo()
  put(join(here, '.gitignore'), '/.agents/program/source\n')
  for (const words of [['init', '-q'], ['add', '-A'], ['commit', '-qm', 'one']]) await git(...words)
  put(join(here, 'pages/start.html'), 'another page')
  await git('commit', '-qam', 'two')
  appendFileSync(join(here, 'rs/smff/src/main.rs'), '// not in a commit\n')
  for (const source of [sourceOf(here), ONE]) expect((await at.build(here, source, { code: 2 })).err).toContain(`has no source ${source}`)
  expect(at.builds()).toBe(0)
  const before = sourceOf(here)
  await at.build(here, first)
  expect((await at.launch(at.project(first))).out).toBe(`smff ${first}\n`)
  expect([sourceOf(here), existsSync(join(here, ASKS))]).toEqual([before, false])
})
