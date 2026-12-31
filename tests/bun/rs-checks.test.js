// FEAT-024, T10 and T20; FEAT-025, T8. The checks of a project: no pass that is not true, and the program is asked before anything.
import { beforeAll, expect } from 'bun:test'
import { linkSync, readFileSync, readdirSync, rmSync, statSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { beside, CACHE, ready, SOURCE, until, world } from './gates.js'

beforeAll(() => { ready() }, 280_000)
const CHECK = { id: 'x', command: ['true', 'é☃🐚', '\t"\\\n'], paths: ['a.txt'] }
const checks = (at, ...more) => at.smff('project-checks', ...more)

beside('clippy_on_edit_is_local_to_the_smff_checkout', async () => {
  await using at = world()
  at.setup([])
  const file = 'rs/sample/src/lib.rs'
  at.write(file, 'pub fn run() {}')
  at.write('rs/Cargo.toml', '[workspace]')
  at.write('../tools/cargo', '#!/bin/sh\necho "$*" >> called\n', 0o755)
  const edit = (name) => at.smff('on-edit', '--hook-input', '--reply-json', {
    input: JSON.stringify({ tool_input: { file_path: at.path(name) } }),
  })
  await edit('readme.md')
  expect(at.has('called')).toBe(false)
  expect((await edit('rs/Cargo.toml')).out).toBe('{}\n')
  expect(at.read('called')).toContain('clippy --quiet --locked --offline --manifest-path rs/Cargo.toml')
  rmSync(at.path('called'))
  await edit(file)
  expect(at.has('called')).toBe(false)
  at.write('.harness/installed.json', '{}')
  at.write(file, 'pub fn changed() {}')
  await edit(file)
  expect(at.has('called')).toBe(false)
})

beside('a_kept_pass_that_is_wrong_cut_linked_or_too_large_is_no_pass', async () => {
  await using at = world()
  at.write('a.txt', 'a\n')
  at.setup([CHECK])
  const cache = at.path(CACHE), run = async () => (await checks(at)).out, again = async (what) => expect([what, await run()]).toEqual([what, expect.stringContaining('exit 0')])
  await again('nothing kept')
  const good = readFileSync(cache)
  expect(await run()).toContain('inputs unchanged')
  const bad = { list: '[]', cut: good.subarray(0, -2), number: '{"x":3}', base: '{"x#base":{"commit":"dead"}}', large: Buffer.concat([good, Buffer.alloc(8_000_000, ' ')]) }
  for (const [what, bytes] of Object.entries(bad)) {
    writeFileSync(cache, bytes)
    await again(what)
  }
  writeFileSync(at.path('valid'), good)
  for (const [what, make] of Object.entries({ link: symlinkSync, 'second name': linkSync })) {
    unlinkSync(cache)
    make(at.path('valid'), cache)
    const said = await checks(at, { code: null })
    expect([what, said.out]).toEqual([what, expect.stringContaining('exit 0')])
    expect(readFileSync(at.path('valid'))).toEqual(good)
  }
  rmSync(cache, { force: true })
  await at.run(['mkfifo', CACHE])
  expect((await checks(at, { code: null })).out).toContain('exit 0')
})

beside('what_changes_the_program_or_begins_an_update_while_it_runs_leaves_no_pass', async () => {
  const orders = { source: `echo other > ${SOURCE}`, update: `mkdir -p .harness/backups/x && echo '{"state":"started"}' > .harness/backups/x/journal.json` }
  for (const [why, order] of Object.entries(orders)) {
    await using at = world()
    at.write('a.txt')
    at.setup([{ ...CHECK, command: ['sh', '-ec', order], paths: ['*.txt'] }])
    const said = await checks(at, { code: 2 })
    expect(said.err).toContain(why)
    expect([why, at.has(CACHE)]).toEqual([why, false])
  }
})

beside('a_file_that_changes_between_its_digest_and_the_check_stops_it', async () => {
  await using at = world()
  at.write('a.txt', 'a\n')
  const go = await at.pipe('go')
  // The map stays open until the end: macOS can delay the marks of the file while another process sees the byte already.
  const data = Bun.mmap(at.path('a.txt'))
  at.setup([{ id: 'queued', paths: ['a.txt'], command: ['touch', 'ran'], stack: 'db' }], { test_stacks: [{ id: 'db', up: ['sh', '-c', 'touch up; read line < go'], down: ['true'], timeout_seconds: 30 }] })
  const job = at.start([at.program, 'project-checks', '--root', '.'])
  await until(() => at.has('up'), 'the stack did not begin')
  data[0] = 'b'.charCodeAt(0)
  go()
  const said = await job.ended
  expect([said.code, said.out]).toEqual([1, expect.stringContaining('changed before the check')])
  expect(at.has('ran')).toBe(false)
  expect(at.json(CACHE)).toEqual({})
  expect(data[0]).toBe('b'.charCodeAt(0))
})

beside('a_failure_of_a_fresh_full_run_is_kept_out_though_a_later_check_cuts_the_run', async () => {
  await using at = world()
  const command = ['sh', '-ec', `if test -f fail; then cp ${CACHE} observed; exit 1; fi`]
  at.write('a.txt', 'a\n')
  at.write('second', '#!/bin/sh\nexit 0\n', 0o755)
  at.setup([{ id: 'one', paths: ['a.txt'], command }, { id: 'two', paths: ['a.txt'], command: ['./second'] }])
  await checks(at)
  const old = at.json(CACHE)
  expect(Object.keys(old).sort()).toEqual(['one', 'two'])
  at.write('fail', 'yes')
  at.write('second', '#!/absent-interpreter\n')
  // Before the check of `one` runs, its pass is away from the disk: with its base, and only that.
  for (const [more, left] of [[[], { two: old.two }], [['--full', '--fresh'], {}]]) {
    at.write(CACHE, { ...old, 'one#base': { commit: 'c'.repeat(40), command, dirty: {} } })
    at.write('a.txt', 'b\n')
    expect((await checks(at, ...more, { code: 1 })).out).toContain('[FAIL] one')
    expect(at.json('observed')).toEqual(left)
    expect(at.json(CACHE)).toEqual({})
  }
  at.write('second', '#!/bin/sh\nexit 0\n')
  expect((await checks(at, { code: 1 })).out).toContain('[FAIL] one')
})

beside('the_hook_of_an_edit_asks_for_the_program_before_anything', async () => {
  await using at = world()
  const TASKS = 'specs/one/tasks.md'
  at.setup([{ id: 'lint', when: ['edit'], paths: ['*.txt'], command: ['sh', '-c', 'printf "%s\\n" "$1" >> ran; if grep -q bad -- "$1"; then seq 30; echo "found in $1"; exit 1; fi', 'sh', '{file}'] }])
  at.write('a.txt', 'bad')
  at.write(TASKS, '## One\n- [x] T1 a\n')
  const edit = [at.program, 'on-edit', '--root', '.']
  const tree = () => Object.fromEntries(readdirSync(at.root, { recursive: true }).map((name) => [name, statSync(at.path(name)).mtimeMs]))
  const planted = [[SOURCE, `${'b'.repeat(64)}\n`, 'needs the program', 1], [SOURCE, '', '', 1], ['.harness/backups/1/journal.json', '{"state": "started"}', 'was cut', 2]]
  for (const [name, text, why, hand] of planted) {
    const before = at.has(name) ? at.read(name) : null
    at.write(name, text)
    const was = tree()
    for (const words of [['--file', 'a.txt', '--file', TASKS], ['--changed']]) {
      for (const [more, code, out] of [[[], hand, ''], [['--reply-json'], 0, '{}\n']]) {
        const ran = await at.run([...edit, ...words, ...more], { code })
        expect([ran.out, ran.err]).toEqual([out, expect.stringContaining(why)])
      }
    }
    // The event is not read either: its writer never ends.
    // A CLI asks with --hook-input: while an update is cut that is said, and is no error.
    for (const [words, code, out] of [[['--hook-input'], why === 'was cut' ? 0 : hand, ''], [['--hook-input', '--reply-json'], 0, '{}\n']]) {
      const ran = await Promise.race([at.start([...edit, ...words]).ended, Bun.sleep(20_000)])
      expect([words, ran?.code, ran?.out]).toEqual([words, code, out])
    }
    expect(tree()).toEqual(was)
    if (before === null) unlinkSync(at.path(name))
    else at.write(name, before)
  }
  expect((await at.run([...edit, '--file', 'a.txt'], { code: 2 })).out).toBe('')
})
