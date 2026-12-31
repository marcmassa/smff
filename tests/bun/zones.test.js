// FEAT-025, R14: which suites run-suites.sh runs with SMFF_ZONES, and that the list says what it must.
import { afterAll, expect, test } from 'bun:test'
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, utimesSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const ROOT = join(import.meta.dir, '../..')
const runner = readFileSync(join(ROOT, 'tests/run-suites.sh'), 'utf8')
const registered = runner.match(/^SUITES="(.*)"$/m)[1].split(' ')
const root = mkdtempSync(join(tmpdir(), 'zones-'))
afterAll(() => rmSync(root, { recursive: true, force: true }))

/** Three suites that do nothing, and a program that says `answer` and ends with `code`; null: there is none. */
function ran(answer, code = 0, env = { SMFF_ZONES: 'abc' }, before = () => {}) {
  const at = mkdtempSync(join(root, 'one-'))
  before(at)
  mkdirSync(join(at, 'tests'))
  writeFileSync(join(at, 'tests/run-suites.sh'), runner.replace(/^SUITES=.*$/m, 'SUITES="test_a test_b test_c"'))
  writeFileSync(join(at, 'tests/isolated.sh'), '')
  for (const name of ['a', 'b', 'c']) writeFileSync(join(at, `tests/test_${name}.sh`), '. "$(dirname "$0")/isolated.sh"\n[ -z "${SMFF_ZONES:-}" ]\n')
  if (answer !== null) {
    mkdirSync(join(at, '.agents/program'), { recursive: true })
    writeFileSync(join(at, '.agents/program/said'), answer)
    writeFileSync(join(at, '.agents/program/run.sh'), `echo "$@" > "$1/asked"; cat "$1/.agents/program/said"; exit ${code}\n`)
  }
  const done = Bun.spawnSync(['bash', join(at, 'tests/run-suites.sh')], { env: { PATH: process.env.PATH, TMPDIR: at, ...env }, stderr: 'pipe' })
  const out = done.stdout.toString()
  return { at, code: done.exitCode, out, suites: [...out.matchAll(/\[PASS\] (\S+)/g)].map((one) => one[1]).join(' ') }
}

test('CI runs all page tests once on both platforms', () => {
  const at = mkdtempSync(join(root, 'page-'))
  mkdirSync(join(at, 'tests'))
  writeFileSync(join(at, 'tests/test_rs_page.sh'), readFileSync(join(ROOT, 'tests/test_rs_page.sh')))
  writeFileSync(join(at, 'tests/isolated.sh'), 'uname() { echo "$SYSTEM"; }\n')
  writeFileSync(join(at, 'tests/bun.sh'), 'bun_tests() { printf "%s\\n" "$@"; }\n')
  const pages = files.filter(name => /^tests\/bun\/rs-page(?:-.*)?\.test\.js$/.test(name)).map(name => name.split('/').pop()).sort()
  expect(pages).toContain('rs-page-move.test.js')
  for (const SYSTEM of ['Darwin', 'Linux']) {
    const result = Bun.spawnSync(['bash', 'tests/test_rs_page.sh'], { cwd: at, env: { PATH: process.env.PATH, HOME: at, GITHUB_ACTIONS: 'true', SYSTEM } })
    expect(result.exitCode).toBe(0)
    expect(result.stdout.toString().trim().split('\n').sort()).toEqual(pages)
  }
})

test('CI assigns every suite once per platform and starts the longest first', () => {
  const plan = runner.split('\ncpus=')[0]
  const longest = ['test_rust_code', 'test_rs_panel', 'test_rs_orders', 'test_rs_going'].sort()
  expect(new Set(registered).size).toBe(registered.length)
  for (const parts of [2, 4]) {
    const groups = Array.from({ length: parts }, (_, index) => {
      const env = { PATH: process.env.PATH, CI: 'true', HARNESS_CHECK_PART: `${index + 1}/${parts}` }
      const done = Bun.spawnSync(['bash', '-c', plan], { cwd: root, env })
      expect(done.exitCode).toBe(0)
      return done.stdout.toString().match(/Part .*? of the suites: (.*)/)[1].trim().split(/\s+/)
    })
    expect(groups.flat().sort()).toEqual(registered.toSorted())
    expect(groups.flatMap((group) => group.slice(0, 4 / parts)).sort()).toEqual(longest)
  }
})

test('what a killed run left goes after two days, and nothing else does', () => {
  const old = new Date(Date.now() - 3 * 86_400_000), ours = ['smff-suite.abc123', 'smff-logs.abc123'], others = ['smff-suite.new123', 'smff-rust-501', 'tmp.abc123']
  const { at } = ran('all "x is of no zone"\n', 0, {}, (at) => {
    for (const name of [...ours, ...others]) mkdirSync(join(at, name, 'in'), { recursive: true })
    chmodSync(join(at, ours[0], 'in'), 0)
    for (const name of [...ours, ...others.slice(1)]) utimesSync(join(at, name), old, old)
  })
  expect(readdirSync(at).filter((name) => /^(smff|tmp)/.test(name)).sort()).toEqual(others.sort())
})

test('r14 only the suites of the zones run, and it says so', () => {
  const said = ran('zones always x\nsuites test_c\ttest_a\n')
  expect(said).toMatchObject({ code: 0, suites: 'test_a test_c' })
  expect(said.out).toContain('Only zones always x')
  expect(readFileSync(join(said.at, 'asked'), 'utf8')).toBe(`${said.at} zones --root ${said.at} abc\n`)
})

test('r14 with any doubt every suite runs', () => {
  const doubts = {
    'it says all': ['all "x is of no zone"\n'], 'it fails': ['zones a\nsuites test_a\n', 2], 'no program': [null], 'nothing': [''],
    'no suites': ['zones a\n'], 'empty suites': ['zones a\nsuites \n'], 'another order': ['suites test_a\nzones a\n'],
    'a suite that is none': ['zones a\nsuites test_a test_gone\n'], 'nobody asks': ['zones a\nsuites test_a\n', 0, {}],
  }
  for (const [name, given] of Object.entries(doubts)) expect([name, ran(...given).suites]).toEqual([name, 'test_a test_b test_c'])
}, 60000)

const lines = readFileSync(join(ROOT, 'tests/zones.txt'), 'utf8').split('\n').filter((line) => line && !line.startsWith('#')).map((line) => line.split(/\s+/))
const patterns = lines.filter(([kind]) => kind === 'files').flatMap(([, , ...names]) => names)
const holds = (pattern, name) => {
  const [start, end] = pattern.split('*')
  if (end === undefined) return name === pattern || (pattern.endsWith('/') && name.startsWith(pattern))
  return name.length >= start.length + end.length && name.startsWith(start) && name.endsWith(end) && !name.slice(start.length, name.length - end.length).includes('/')
}
// This also runs before the first commit of a suite, when its new paths are still unstaged.
const files = Bun.spawnSync(['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'], { cwd: ROOT }).stdout.toString().split('\0').filter(Boolean)

test('r14 what every part uses is of no zone', () => {
  const all = files.filter((name) => /^rs\/(kernel|base|smff|gates)\/|Cargo\.(toml|lock)$|^\.agents\/(bootstrap\.sh|lib\/(bootstrap|checks\/)|schemas\/modules\.json)|^check\.sh$|^tests\/(run-suites|isolated|bun)\.sh$|^tests\/(zones\.txt|bun\/git\.js)$/.test(name))
    // The parts of a zone have these: their own Cargo file.
    .filter((name) => !/^rs\/(?!kernel|base|smff|gates)\w+\/Cargo/.test(name))
    // The hooks have their own zone. The dispatcher and the zone selector still need every suite.
    .filter((name) => !/^rs\/gates\/src\/(pre_commit|run_hooks|skills)\.rs$/.test(name))
  expect(all.length).toBeGreaterThan(50)
  expect(all.filter((name) => patterns.some((pattern) => holds(pattern, name)))).toEqual([])
})

test('r14 each line names something that exists, and each suite is registered', () => {
  const suites = lines.filter(([kind]) => kind === 'suites').flatMap(([, , ...names]) => names)
  expect(suites.filter((name) => !registered.includes(name))).toEqual([])
  expect(suites).toContain('test_zones')
  expect(patterns.filter((pattern) => !files.some((name) => holds(pattern, name)))).toEqual([])
})
