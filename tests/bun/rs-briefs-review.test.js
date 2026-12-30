// FEAT-025, phase 32: review-brief, review-copy, spec-check and trace by the contract briefs.md. B5: a copy touches nothing of another; B6, B7: the table of tests.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { chmodSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, statSync, symlinkSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { build } from './built.js'
import { ROOT, run } from './git.js'

const place = realpathSync(mkdtempSync(join(tmpdir(), 'review-'))), whole = join(place, 'whole'), LOG = 'progress/impl_work.md'
let program, copies = 0
const put = (root, name, said) => { mkdirSync(dirname(join(root, name)), { recursive: true }); writeFileSync(join(root, name), typeof said === 'string' ? said : JSON.stringify(said)) }
const read = (root, name) => readFileSync(join(root, name), 'utf8')
const git = async (root, ...words) => { const said = await run(root, 'git', '-c', 'user.name=A', '-c', 'user.email=a@example.invalid', '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=', ...words); if (said.code) throw new Error(said.err); return said.out.trim() }
const commit = async (root, said) => { await git(root, 'add', '-A'); await git(root, 'commit', '-qm', said) }

beforeAll(async () => {
  program = build()
  const made = await run(ROOT, program, 'export', '--root', ROOT, whole)
  if (made.code) throw new Error(made.err)
  put(whole, 'feature_list.json', { features: [{ id: 'F-1', name: 'work', status: 'in_progress' }, { id: 'F-2', name: 'new', status: 'pending' }] })
  put(whole, 'specs/F-1-work/requirements.md', '### R1 — One\nIt SHALL work.\n### R2 — Two\n### R3 — Three\n| Q1 | Which? | This |\n')
  put(whole, 'specs/F-1-work/design.md', '# Design\nIt uses F-2.\n| A1 | This |\n')
  put(whole, 'specs/F-1-work/tasks.md', '## Phase 1 — One\n- [x] **T1** — Build _(R1, R2)_\n')
  put(whole, LOG, '# Log\n\n## Deviations\n- one\n')
  put(whole, 'steering/c.md', '# C\n')
  put(whole, '.agents/reviews/own.md', '---\nname: own\nuse_when: Always.\n---\nLook at the doors.\n')
  put(whole, '.agents/agentic.json', { ...JSON.parse(read(whole, '.agents/agentic.json')), steering: [{ name: 'c', file: 'steering/c.md' }], quality_checks: [], hooks: [] })
  put(whole, 'src/old.rs', 'fn r3_of_another() {}\n')
  await git(whole, 'init', '-q', '-b', 'main')
  await commit(whole, 'one')
}, 280_000)
afterAll(() => rmSync(place, { recursive: true, force: true }))

function project() {
  const root = join(place, `p${copies++}`)
  cpSync(whole, root, { recursive: true })
  return root
}
const ask = (root, name, ...more) => run(root, program, name, '--root', root, ...more)

test('r3 a reviewer and who checks a spec are told all that they need, and what is missing', async () => {
  const root = project(), away = join(place, 'reviewed')
  mkdirSync(away)
  const { code, out } = await ask(root, 'review-brief', '--workdir', away, '--lens', 'own, tests')
  expect(code).toBe(0)
  for (const line of ['# Review brief — F-1 work', `Work only inside \`${away}\`, a copy made for you. Build, add throwaway tests and break`, '  - [L3-4] Deviations (declared deviation)', '- `steering/c.md`', '## Requirements (3)', '- R1 — One', '## Lens: own\n\nLook at the doors.', '## Lens: tests']) expect(out).toContain(`${line}\n`)
  expect((await ask(root, 'review-brief', '--lenses')).out).toContain('own — Always.\n')
  expect(await ask(root, 'review-brief', '--lens', 'none')).toMatchObject({ code: 1, out: '', err: expect.stringContaining("no review lens 'none'; available: architecture, ") })
  // The reviewer breaks things there.
  expect(await ask(root, 'review-brief', '--workdir', root)).toMatchObject({ code: 1, err: expect.stringContaining('--workdir is the project') })
  const check = (await ask(root, 'spec-check', '--feature-id', 'work')).out
  for (const line of ['  - F-2 has no spec yet: what this one says of it cannot be checked', '- R3 has no task', 'Open questions: 1 (Q1). Answers in the design: 1.']) expect(check).toContain(`${line}\n`)
  rmSync(join(root, 'specs/F-1-work/design.md'))
  expect((await ask(root, 'review-brief')).out).toContain('- `specs/F-1-work/design.md` is not there: stop and report it.\n')
  expect((await ask(root, 'spec-check')).out).toContain('- design.md is not there\n')
  expect(await ask(root, 'spec-check', '--feature-id', 'F-2')).toMatchObject({ code: 1, out: '' })
  expect((await ask(root, 'spec-check', '--what')).code).toBe(2)
}, 60_000)

test('r3 a copy has what Git has, new files and the texts of the feature, and says what it left out', async () => {
  const root = project(), to = join(place, 'made/copy')
  put(root, '.gitignore', 'secret\nspecs/\n')
  await git(root, 'rm', '-rq', '--cached', 'specs')
  put(root, 'secret', 'key')
  put(root, 'new é.sh', 'echo\n')
  chmodSync(join(root, 'new é.sh'), 0o755)
  symlinkSync('/etc/hosts', join(root, 'out'))
  mkdirSync(join(place, 'other'))
  put(place, 'other/private', 'mine')
  symlinkSync(join(place, 'other'), join(root, 'folder'))
  put(root, '.agents/agentic.json', { ...JSON.parse(read(root, '.agents/agentic.json')), steering: [{ file: 'folder/private' }, { file: '../other/private' }, { file: join(place, 'other/private') }] })
  const { code, out, err } = await ask(root, 'review-copy', '--to', to)
  expect([code, out]).toEqual([0, expect.stringMatching(new RegExp(`^${to} \\(\\d+ files\\)\n$`))])
  expect(err).toContain('5 not copied, as they are links, special files or other repositories: ')
  for (const name of ['new é.sh', 'src/old.rs', 'specs/F-1-work/tasks.md', LOG]) expect(read(to, name)).toBe(read(root, name))
  expect(statSync(join(to, 'new é.sh')).mode & 0o777).toBe(0o755)
  for (const name of ['secret', '.git', 'out', 'folder']) expect(existsSync(join(to, name))).toBe(false)
  expect(JSON.parse(read(to, '.harness/review-copy.json'))).toBe(root)
  expect(read(place, 'other/private')).toBe('mine')
}, 60_000)

test('b5 a copy is refused inside the project, its worktree or a folder with something, and nothing changes', async () => {
  const root = project(), tree = join(place, 'tree'), full = join(place, 'full'), link = join(place, 'link')
  await git(root, 'worktree', 'add', '-q', tree, '-b', 'side')
  put(full, 'mine', 'mine')
  symlinkSync(root, link)
  const before = await git(root, 'status', '--porcelain', '--ignored'), upper = join(dirname(root), root.split('/').pop().toUpperCase())
  const places = [[root], [join(root, 'a/b')], [join(link, 'a')], [join(tree, 'a'), '--from', tree], [join(root, 'a'), '--from', tree], [full], [join(full, 'mine')], ...(existsSync(upper) ? [[join(upper, 'a')]] : [])]
  for (const [to, ...more] of places) expect([to, await ask(root, 'review-copy', '--to', to, ...more)]).toEqual([to, { code: 1, out: '', err: expect.stringContaining('[FAIL] review-copy: ') }])
  expect((await ask(root, 'review-copy', '--workdir', tree)).err).toContain(`the worktree is --from ${tree}`)
  expect(await git(root, 'status', '--porcelain', '--ignored')).toBe(before)
  expect([readdirSync(full), readdirSync(tree).includes('a')]).toEqual([['mine'], false])
}, 60_000)

test('b5 a copy that fails is taken away, but never a folder that was there', async () => {
  const root = project(), own = join(place, 'own'), made = join(place, 'half')
  mkdirSync(own)
  put(root, 'zz-closed', 'x')
  chmodSync(join(root, 'zz-closed'), 0)
  expect((await ask(root, 'review-copy', '--to', made)).code).toBe(1)
  expect(existsSync(made)).toBe(false)
  expect(await ask(root, 'review-copy', '--to', own)).toMatchObject({ code: 1, out: '', err: expect.stringContaining(`${own} has a part of the copy: delete it`) })
  expect(existsSync(join(own, '.harness'))).toBe(false)
  await Bun.write(join(root, '.git/index'), 'broken')
  expect((await ask(root, 'review-copy', '--to', made)).code).toBe(1)
  expect(existsSync(made)).toBe(false)
}, 60_000)

test('b7 only the tests that the feature added count, before and after its merge', async () => {
  const root = project(), base = await git(root, 'rev-parse', 'HEAD')
  expect(await ask(root, 'trace')).toMatchObject({ code: 1, err: expect.stringContaining('HEAD has no commit that the main line lacks') })
  await git(root, 'switch', '-qc', 'feat/work')
  put(root, 'src/old.rs', 'fn r3_of_another() {}\nfn r1_works() {}\n')
  put(root, 'a b/é.py', '++ no header\ndef test_r2_waits(): pass\n')
  await commit(root, 'work')
  await git(root, 'switch', '-q', 'main')
  put(root, 'src/main.rs', 'fn r3_of_the_main_line() {}\n')
  await commit(root, 'other')
  await git(root, 'switch', '-q', 'feat/work')
  await git(root, 'merge', '-q', '--no-edit', 'main')
  // The settings of a person do not change the answer.
  for (const [name, said] of [['diff.noprefix', 'true'], ['color.ui', 'always'], ['diff.context', '9'], ['diff.external', '/bin/false']]) await git(root, 'config', name, said)
  const first = await ask(root, 'trace')
  expect([first.code, first.err]).toEqual([1, ''])
  for (const line of ['without a test: R3', '| R1 | `src/old.rs::r1_works` |', '| R2 | `a b/é.py::test_r2_waits` |', '| R3 | — |']) expect(first.out).toContain(`${line}\n`)
  put(root, 'web/new.test.ts', 'it("R3: it is new", () => {})\n')
  expect(await ask(root, 'trace')).toMatchObject({ code: 0, out: expect.stringContaining('`web/new.test.ts::R3: it is new`') })
  rmSync(join(root, 'web'), { recursive: true })
  await git(root, 'switch', '-q', 'main')
  await git(root, 'merge', '-q', '--no-ff', '--no-edit', 'feat/work')
  const after = await ask(root, 'trace', '--base', base)
  // This time the commit of the main line is since the base too.
  for (const one of ['src/old.rs::r1_works', 'src/main.rs::r3_of_the_main_line']) expect(after.out).toContain(one)
  expect(after.out).not.toContain('r3_of_another')
  expect((await ask(root, 'trace', '--all')).out).toContain('r3_of_another')
  expect(await ask(root, 'trace', '--base', 'nothing')).toMatchObject({ code: 1, out: '', err: expect.stringContaining('--base nothing is no commit') })
  put(root, 'src/large.rs', `fn r2_large() {}\n${'x'.repeat(2 * 1024 * 1024)}`)
  expect((await ask(root, 'trace')).out).toContain('note: src/large.rs was not searched: it is over 2 MB\n')
}, 90_000)

test('b6 a table of a person is not replaced with less, and the log is written whole', async () => {
  const root = project(), table = (...rows) => `# Log\n\n## Traceability R<n> ↔ test\n\n| R | Tests |\n|---|---|\n${rows.join('\n')}\n\n## After\nkept\n`
  put(root, 'src/new.rs', 'fn r1_works() {}\n')
  const mine = table('| R1 | `a::r1_b`<br>`a::r1_c`<br>`a::r1_d`<br>`a::r1_e` |', '| R2 | seen by hand |', '| R3 | — |')
  put(root, LOG, mine)
  expect(await ask(root, 'trace', '--write')).toMatchObject({ code: 2, out: '', err: expect.stringContaining('names 5 tests and the new one only 2') })
  expect(read(root, LOG)).toBe(mine)
  chmodSync(join(root, LOG), 0o600)
  expect(await ask(root, 'trace', '--write', '--force')).toMatchObject({ code: 1, out: expect.stringContaining('without a test: R3\n') })
  const written = read(root, LOG)
  for (const part of ['# Log\n\n## Trace', '| R1 | `src/new.rs::r1_works` |\n| R2 | seen by hand |\n| R3 | — |\n\n## After\nkept\n']) expect(written).toContain(part)
  expect([(await ask(root, 'trace', '--write')).code, read(root, LOG), statSync(join(root, LOG)).mode & 0o777]).toEqual([1, written, 0o600])
  const other = '# Log\n## Mine\n| R | Test |\n|---|---|\n| **R1** | `a::b` |\n'
  put(root, LOG, other)
  expect(await ask(root, 'trace', '--write')).toMatchObject({ code: 2, err: expect.stringContaining('under "Mine" (1 tests named)') })
  expect(read(root, LOG)).toBe(other)
  // What cannot be read whole is not written again.
  writeFileSync(join(root, LOG), Buffer.from([0x23, 0x20, 0xff, 0x0a]))
  expect((await ask(root, 'trace', '--write')).code).toBe(1)
  expect(readFileSync(join(root, LOG))).toEqual(Buffer.from([0x23, 0x20, 0xff, 0x0a]))
  rmSync(join(root, LOG))
  symlinkSync(join(root, 'src/new.rs'), join(root, LOG))
  expect((await ask(root, 'trace', '--write')).code).toBe(1)
  expect(read(root, 'src/new.rs')).toBe('fn r1_works() {}\n')
}, 60_000)

test('b6 a row whose test is not there any more, is off or is only a text is without a test, and stays', async () => {
  const root = project(), row = (one, cell) => `| R${one} | ${cell} |`, table = (...rows) => put(root, LOG, `# Log\n\n## Traceability R<n> ↔ test\n\n| R | Tests |\n|---|---|\n${rows.join('\n')}\n`)
  put(root, 'src/new.test.js', 'test("R1 it works", f)\ntest("R2 it waits", f)\ntest("R3 it ends", f)\n')
  expect((await ask(root, 'trace', '--write')).code).toBe(0)
  put(root, 'src/new.test.js', '// test("R1 it works", f)\ntest.skip("R2 it waits", f)\n')
  put(root, 'docs/how.md', '```js\ntest("R3 it ends", f)\n```\n')
  expect(await ask(root, 'trace', '--write')).toMatchObject({ code: 1, out: expect.stringContaining('without a test: R1, R2, R3\nnote: the table names no test that is there and runs for R1, R2, R3\n') })
  for (const line of [row(1, '`src/new.test.js::R1 it works`'), row(3, '`src/new.test.js::R3 it ends`')]) expect(read(root, LOG)).toContain(`${line}\n`)
  // A person names one of before this feature, and others in a form that `trace` does not write.
  table(row(1, '`src/old.rs::r3_of_another`'), row(2, '`check.sh::the links`'), row(3, '`src/old.rs::r3_of_another`<br>`src/gone.rs::r3_gone`<br>`check.sh::the end`'))
  put(root, 'src/more.rs', 'fn r3_more() {}\n')
  expect(await ask(root, 'trace', '--write')).toMatchObject({ code: 0, out: expect.stringContaining('without a test: none\n') })
  expect(read(root, LOG)).toContain([row(1, '`src/old.rs::r3_of_another`'), row(2, '`check.sh::the links`'), row(3, '`src/more.rs::r3_more`<br>`src/old.rs::r3_of_another`<br>`check.sh::the end`')].join('\n'))
}, 60_000)
