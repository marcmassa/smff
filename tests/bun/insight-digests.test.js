// FEAT-025 R6, R8. Synthetic project logs, never a real session or a model.
import { beforeAll, expect, test } from 'bun:test'
import { createHash } from 'node:crypto'
import { chmodSync, existsSync, readFileSync, rmSync, statSync, symlinkSync } from 'node:fs'
import { join } from 'node:path'
import { build } from './built.js'
import { repository } from './git.js'

let program
beforeAll(() => { program = build() }, 280_000)
const src = 'progress/impl_sample.md'
const dst = 'progress/digest/impl_sample.md'
const event = [{ event: 'on_run_end' }]
const active = { min_source_bytes: 0 }
const success = { code: 0, out: '', err: '' }

async function project() {
  const at = await repository('/dev/null')
  const path = name => join(at.root, name)
  const write = (name, data) => at.write(name, data, false)
  const read = name => readFileSync(path(name), 'utf8')
  const configure = (context_digest, hooks) => write('.agents/agentic.json', JSON.stringify({ context_digest, hooks }))
  const hook = async body => {
    await write('hooks/run-hooks.sh', '#!/bin/sh\n' + body + '\n')
    chmodSync(path('hooks/run-hooks.sh'), 0o755)
  }
  const opts = { cwd: at.root, env: { PATH: process.env.PATH, HOME: process.env.HOME }, stdout: 'pipe', stderr: 'pipe', timeout: 5000 }
  const run = (command, args, input = '') => {
    const result = Bun.spawnSync([program, command, '--root', at.root, ...args], { ...opts, stdin: Buffer.from(input) })
    return { code: result.exitCode, out: result.stdout.toString(), err: result.stderr.toString() }
  }
  const digest = (...args) => run('digest', args)
  const end = (...args) => run('on-run-end', args, 'Decision: never publish this session')
  await configure(active)
  await write(src, '## Decisions\n- Keep the data.\n')
  return { ...at, path, write, read, configure, hook, opts, digest, end }
}

test('r6 explicit files work even when automatic refresh is off and check never publishes', async () => {
  await using p = await project()
  await p.configure(undefined)
  for (const args of [[], ['--check'], ['--file'], ['--source', src], ['--all', '--file', src]]) {
    expect(p.digest(...args).code).toBe(2)
  }
  const file = 'doc/log one.md'
  const text = '# Step\r\n- Decision: keep the original bytes.\r\n'
  await p.write(file, text)
  expect(p.digest('--all').code).toBe(0)
  expect(p.digest('--file', src, '--check')).toMatchObject({ code: 1, out: expect.stringContaining('stale') })
  expect(existsSync(p.path('progress/digest'))).toBe(false)
  const result = p.digest('--file=' + src, '--file', p.path(file))
  expect(result.code).toBe(0)
  expect(result.out.match(/^written /gm)).toHaveLength(2)
  const hash = createHash('sha256').update(text).digest('hex')
  expect(p.read('progress/digest/' + file).split('\n')[0]).toMatch(
    new RegExp('^<!-- harness-digest v2 source=doc/log%20one.md sha256=' + hash + ' generator=deterministic config=[0-9a-f]{12} -->$'))
})

test('r6 refresh selects project files once and invalidates on either source or budget changes', async () => {
  await using p = await project()
  await p.configure({})
  expect(p.digest('--all').out).toContain('small')
  expect(existsSync(p.path(dst))).toBe(false)
  await p.write('progress/sub/impl_a.md', '# Stage')
  const config = { ...active, files: ['progress/**/impl_*.md', 'progress/sub/impl_[a-c].?d'] }
  await p.configure(config)
  expect(p.digest('--all').out.match(/^written /gm)).toHaveLength(2)
  const old = p.read(dst)
  const inode = statSync(p.path(dst)).ino
  expect(p.digest('--all').out.match(/^fresh /gm)).toHaveLength(2)
  expect(statSync(p.path(dst)).ino).toBe(inode)
  await p.write(src, '## Decisions\n- Keep the logs.\n')
  expect(p.digest('--all', '--check').code).toBe(1)
  expect(p.read(dst)).toBe(old)
  expect(p.digest('--all').code).toBe(0)
  await p.configure({ ...config, budget: { ratio: 0.4 } })
  expect(p.digest('--all', '--check').out.match(/^stale /gm)).toHaveLength(2)
  expect(existsSync(p.path('progress/digest/digest'))).toBe(false)
})

test('r6 source and output links cannot redirect a read, write or freshness check', async () => {
  await using p = await project()
  await p.write('other/impl_sample.md', 'untouched')
  symlinkSync(p.path('other'), p.path('linked'))
  symlinkSync(p.path(src), p.path('progress/impl_alias.md'))
  expect(p.digest('--all').out.match(/^written /gm)).toHaveLength(1)
  for (const name of [dst, 'linked/impl_sample.md', 'progress/impl_alias.md', '../outside', '/dev/null', 'missing']) {
    expect(p.digest('--file', name).code).toBe(1)
  }
  const original = p.read(dst)
  rmSync(p.path(dst))
  symlinkSync(p.path('other/impl_sample.md'), p.path(dst))
  expect(p.digest('--all').code).toBe(1)
  rmSync(p.path(dst))
  await p.write('progress/sub/impl_sample.md', p.read(src))
  await p.write('other/impl_sample.md', original)
  symlinkSync(p.path('other'), p.path('progress/digest/sub'))
  expect(p.digest('--file', 'progress/sub/impl_sample.md', '--check').code).toBe(1)
  expect(p.digest('--file', 'progress/sub/impl_sample.md').code).toBe(1)
  expect(p.read('other/impl_sample.md')).toBe(original)
})

test('r8 a damaged source leaves the last whole digest in place, and the hook reports the fault', async () => {
  await using p = await project()
  expect(p.end()).toEqual(success)
  const saved = p.read(dst)
  await p.write(src, Buffer.from([0xff, 0x80]))
  expect(p.digest('--all')).toMatchObject({ code: 1, err: expect.stringContaining('UTF-8') })
  expect(p.end()).toMatchObject({ code: 0, out: '', err: expect.stringContaining('UTF-8') })
  expect(p.read(dst)).toBe(saved)
  expect(p.digest('--all', '--check').code).toBe(1)
  await p.write(src, '## Recovered\n')
  expect(p.end()).toEqual(success)
  expect(p.read(dst)).toContain('## Recovered')
})

test('r6 invalid settings refuse refresh, retired settings cannot run commands or add words', async () => {
  await using p = await project()
  for (const cfg of [true, { typo: true }, { enabled: 1 }, { files: [] }, { files: ['../*'] }, { files: ['/tmp/*'] },
    { min_source_bytes: false }, { budget: { ratio: 2 } }, { budget: { bytes: 0 } }]) {
    await p.configure(cfg)
    expect(p.digest('--file', src)).toMatchObject({ code: 1, err: expect.stringContaining('context_digest') })
  }
  expect(existsSync(p.path(dst))).toBe(false)
  await p.write(src, '## Changes\n- zebra\n')
  await p.configure({ ...active, markers: { open: ['zebra'] }, summariser: { kind: 'command', command: ['touch', 'ran'] } })
  const run = p.digest('--all')
  expect(run.code).toBe(0)
  expect(run.err).toContain('summariser')
  expect(run.err).toContain('markers')
  expect(existsSync(p.path('ran'))).toBe(false)
  expect(p.read(dst)).not.toContain('zebra')
  await p.configure({ ...active, summariser: [], markers: 'bad' })
  expect(p.digest('--all', '--check')).toMatchObject({ code: 0, err: expect.stringContaining('ignored') })
})

test('r6 the map keeps the ranges, open issues, reasons and review fixes, even on a tight budget', async () => {
  await using p = await project()
  const log = [
    '# Work', '## Next', '- Replace the queue.', '- Q3 still open: how many?', '',
    '## Phase two', '- The `open` counter is temporary.', 'The code is in src/store.rs. Unrelated story.',
    '~~~', '# Fake heading', 'Decision: fake', 'running tests', 'exit', '~~~', '',
    'Desviaciones:', '- Usamos la cola porque el orden importa.', '- Usamos la cola porque el orden importa.',
    '- Decision: keep the queue. ' + 'Some more prose. '.repeat(30) + 'Limit `MAX` to 64 KiB for 120 s at "low load".',
    '## Review', '1. B1: The lock came too late. It now guards the read. The old version could race.',
    '2. m2: not changed. The owner answered yes.', 'Verdict: CHANGES REQUIRED.',
    '## Next', '- Finish the queue.', '',
  ]
  await p.write(src, log.join('\n'))
  await p.configure({ ...active, budget: { bytes: 50, ratio: 0.01 } })
  expect(p.end().err).toContain('over budget')
  const map = p.read(dst)
  for (const word of ['Over budget', '# Work [L1-25]', '## Next [L2-4]', '## Phase two [L6-19]', 'Q3 still open', 'src/store.rs',
    'porque el orden importa', '`MAX`', '64 KiB', '120 s', '"low load"', 'It now guards the read', 'The owner answered yes',
    'CHANGES REQUIRED', 'Finish the queue']) expect(map).toContain(word)
  expect(map.match(/Usamos/g)).toHaveLength(1)
  for (const word of ['Replace the queue', 'Fake heading', 'Decision: fake', 'temporary', 'Unrelated story', 'Some more prose']) {
    expect(map).not.toContain(word)
  }
})

test('r6 shared test rows retain their owners, full paths and pointers to omitted names', async () => {
  await using p = await project()
  await p.write(src, ['- R1 → `tests/io.rs::shared`', '## Traceability', '| R | Tests |', '|---|---|',
    '| R1–R2 | `crate/tests/io.rs::r2_only`, `::r1_r2_both`, `::shared` |', '| R3 | — (manual) |',
    '| R4 | `io.rs::r4_a`, `::r4_b`, `::r4_c`, `::r4_d`, `::r4_e`, `::r4_f`, `::r4_g` |',
    'R5 → `reader.test.js::verifies the bytes, once`', 'R6 → `reader.test.js::leaves the original`'].join('\n'))
  expect(p.digest('--all').code).toBe(0)
  const map = p.read(dst)
  expect(map).toContain('R1: `crate/tests/io.rs`: `r1_r2_both`, `shared`\n')
  expect(map).toContain('R2: `crate/tests/io.rs`: `r2_only`, `r1_r2_both`, `shared`')
  expect(map).toContain('R3: no test name — (manual) (L6)')
  expect(map).toContain('`r4_f` … +1 more, all at L7')
  expect(map).toContain('R5: `reader.test.js`: `verifies the bytes, once`')
  expect(map).toContain('R6: `reader.test.js`: `leaves the original`')
  await p.configure({ ...active, budget: { bytes: 50, ratio: 0.01 } })
  expect(p.digest('--all').out).toContain('over budget')
  expect(p.read(dst)).toContain('`r4_b` … +5 more, all at L7')
})

test('r8 the project runner sees the new digest once, with no session text on stdin or disk', async () => {
  await using p = await project()
  await p.configure(active, event)
  await p.hook(`test -f ${dst} || exit 1
if read line; then exit 2; fi
echo "$1 $HARNESS_RUN_END_DIGESTED" >> called
echo quiet
echo quiet >&2`)
  expect(p.end('--hook-input')).toEqual(success)
  expect(p.read(dst)).not.toContain('never publish')
  await p.write(src, '# Later\n')
  expect(p.end('--no-hooks')).toEqual(success)
  expect(p.read(dst)).toContain('# Later')
  await p.configure(active, [{ event: 'on_edit' }])
  expect(p.end()).toEqual(success)
  expect(p.read('called')).toBe('on_run_end 1\n')
})

test('r8 an open input pipe cannot keep the session running', async () => {
  await using p = await project()
  const child = Bun.spawn([program, 'on-run-end', '--hook-input'], { ...p.opts, stdin: 'pipe', timeout: 2500 })
  try {
    child.stdin.write('Decision: not a log\n')
    expect(await child.exited).toBe(0)
    expect(await child.stderr.text()).toBe('')
    expect(p.read(dst)).not.toContain('not a log')
  } finally { child.stdin.end() }
})

test('r8 failures stay on one bounded line, a bad digest does not cancel hooks and an unreadable manifest starts none', async () => {
  await using p = await project()
  await p.hook('echo first; echo final >&2; echo fired >> called; exit 7')
  await p.configure({ files: [] }, event)
  const failure = p.end()
  expect(failure.code).toBe(0)
  expect(failure.out).toBe('')
  expect(failure.err).toContain('context_digest')
  expect(failure.err).toContain('final')
  expect(failure.err).not.toContain('first')
  await p.write('.agents/agentic.json', '{')
  expect(p.end()).toMatchObject({ code: 0, out: '', err: expect.stringContaining('agentic.json') })
  rmSync(p.path('.agents/agentic.json'))
  expect(p.end()).toMatchObject({ code: 0, out: '', err: expect.stringContaining('agentic.json') })
  expect(p.read('called')).toBe('fired\n')
  await p.configure({ ['x'.repeat(300)]: 1 }, event)
  await p.hook('echo "' + 'é'.repeat(400) + '"; exit 1')
  for (const result of [p.end(), p.end('--invalid')]) {
    expect(result.code).toBe(0)
    expect(result.out).toBe('')
    expect(result.err).toMatch(/^[^\n]+\n$/)
    expect([...result.err.trim()].length).toBeLessThanOrEqual(240)
  }
})
