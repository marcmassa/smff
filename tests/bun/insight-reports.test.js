// FEAT-025 R3. A report for the person, its question, and the answer that somebody waits for.
import { beforeAll, expect, test } from 'bun:test'
import { chmodSync, existsSync, linkSync, mkdirSync, readFileSync, readdirSync, realpathSync, rmSync, statSync, symlinkSync, writeFileSync } from 'node:fs'
import { basename, dirname, join } from 'node:path'
import { build } from './built.js'
import { locked } from './gates.js'
import { repository } from './git.js'

let program
beforeAll(() => { program = build() }, 280_000)
const limit = 512 * 1024
const mode = path => statSync(path).mode & 0o777
const number = out => basename(out.split('\n')[0], '.md')
const read = path => readFileSync(path, 'utf8')

async function project() {
  const at = await repository('/dev/null')
  const root = realpathSync(at.root)
  const folder = join(root, '.git/smff/reports')
  const source = join(root, 'status.md')
  writeFileSync(source, '# Result\n')
  const env = { HOME: process.env.HOME, PATH: process.env.PATH, GIT_CONFIG_NOSYSTEM: '1', HARNESS_AGENT: 'driver' }
  const opts = { cwd: root, stdout: 'pipe', stderr: 'pipe', stdin: 'ignore', env }
  const cmd = [program, 'report']
  const run = (words, input = '', extra = {}, command = cmd) => {
    const done = Bun.spawnSync([...command, ...words], { ...opts, stdin: Buffer.from(input), env: { ...env, ...extra }, timeout: 6000 })
    return { code: done.exitCode, out: done.stdout.toString(), err: done.stderr.toString() }
  }
  /** Each report with its header, what it says and its answer. One waits while somebody holds its file. */
  const shown = () => readdirSync(folder).filter(name => /^\d{13}-.*(?<!\.answer)\.md$/.test(name)).sort().reverse().map(file => {
    const [, header = '', text = read(join(folder, file))] = read(join(folder, file)).match(/^---\n([^]*?)\n---\n([^]*)$/) ?? []
    const reply = join(folder, file.replace(/md$/, 'answer.md')), answered = existsSync(reply), free = locked(join(folder, file))
    free?.()
    return { ...Object.fromEntries(header.split('\n').filter(Boolean).map(line => line.match(/^(\w+): (.*)$/).slice(1))), text, waits: !free, answered, ...(answered && { answer: read(reply) }) }
  })
  const start = (words, command = cmd) => Bun.spawn([...command, ...words], opts)
  const leave = (...words) => {
    const done = run([source, ...words])
    expect(done).toMatchObject({ code: 0, err: '' })
    return number(done.out)
  }
  const name = (id, suffix = '.md') => join(folder, id + suffix)
  const reply = id => name(id, '.answer.md')
  return Object.assign(at, { root, folder, source, run, shown, start, leave, name, reply })
}

async function waiting(p, command) {
  const child = p.start([p.source, '--ask=Continue?', '--wait', '--minutes=0.25'], command)
  for (let i = 0; i < 160 && child.exitCode === null; i++) {
    const entry = existsSync(p.folder) && readdirSync(p.folder).find(s => s.endsWith('.md'))
    if (entry) return { child, id: basename(entry, '.md'), async [Symbol.asyncDispose]() {
      if (child.exitCode === null) child.kill()
      await child.exited
    } }
    await Bun.sleep(20)
  }
  if (child.exitCode === null) child.kill()
  throw new Error(await child.stderr.text() || 'no report published')
}

test('r3 a report keeps its header and its body, and its answer approves no spec', async () => {
  await using p = await project()
  const body = '~~~\n# skip\n~~~\n## *Qué* cambió?\r\n\n- first\n- second\n'
  writeFileSync(p.source, '\ufeff' + body)
  const features = join(p.root, 'feature_list.json')
  writeFileSync(features, '{"features":[{"id":"F-1","status":"spec_ready"}]}')
  mkdirSync(join(p.root, 'nested'))
  const id = p.leave('--root=nested', '--feature-id', 'F-1', '--ask', 'Pick one?\n A or\tB')
  expect(id).toMatch(/^\d{13}-que-cambio$/)
  expect(read(p.name(id))).toEndWith('---\n' + body)
  expect([mode(dirname(p.folder)), mode(p.folder), mode(p.name(id))]).toEqual([0o700, 0o700, 0o600])
  expect(p.shown()).toEqual([expect.objectContaining({ title: 'Qué cambió?', by: 'driver', feature: 'F-1', ask: 'Pick one? A or B',
    text: body, waits: false, answered: false })])
  expect(p.run(['--answer=' + id], 'approved').code).toBe(0)
  expect(p.run(['--read-answer', id])).toEqual({ code: 0, out: 'approved\n', err: expect.stringContaining('approves no spec') })
  expect(JSON.parse(read(features))).toEqual({ features: [{ id: 'F-1', status: 'spec_ready' }] })
  expect(existsSync(join(p.root, 'progress'))).toBe(false)
})

test('r3 who waits receives the answer given by --project, exactly once and byte for byte', async () => {
  await using p = await project()
  await using w = await waiting(p)
  const answer = '---\ntitle: still text\n---\n  Sí\r\n'
  const args = ['--answer=' + w.id, '--root=absent', '--project', p.root]
  chmodSync(p.folder, 0o755)
  expect(p.run(args, answer).code).toBe(0)
  expect(p.run(args, 'second').code).toBe(1)
  expect(await w.child.exited).toBe(0)
  expect(await w.child.stdout.text()).toEndWith(answer)
  expect(mode(p.folder)).toBe(0o700)
  expect(mode(p.reply(w.id))).toBe(0o600)
  expect(read(p.reply(w.id))).toBe(answer)
  expect(p.run(['--read-answer=' + w.id], '').out).toBe(answer)
  expect(p.shown()[0]).toMatchObject({ answered: true, waits: false, answer })
}, 20000)

test('r3 a waiter cannot take the answer to a replacement question with the same name', async () => {
  await using p = await project()
  await using w = await waiting(p)
  rmSync(p.name(w.id))
  writeFileSync(p.name(w.id), '---\nask: Something else?\n---\nSecond')
  writeFileSync(p.reply(w.id), 'unrelated')
  expect(await w.child.exited).toBe(1)
  expect(await w.child.stdout.text()).not.toContain('unrelated')
  expect(await w.child.stderr.text()).toContain(w.id)
}, 20000)

test('r3 pruning keeps the one that somebody waits for in addition to the newest 50, then removes both files', async () => {
  await using p = await project()
  await using w = await waiting(p)
  expect(p.shown()[0].waits).toBe(true)
  for (let n = 0; n < 49; n++) writeFileSync(p.name((9000000000000 + n) + '-later'), 'newer')
  writeFileSync(join(p.folder, 'notes.md'), 'keep')
  writeFileSync(join(p.folder, '.writing'), 'interrupted')
  p.leave('--title=Another')
  expect(existsSync(join(p.folder, '.writing'))).toBe(false)
  expect(p.shown()).toHaveLength(51)
  expect(p.run(['--answer=' + w.id], 'continue').code).toBe(0)
  expect(await w.child.exited).toBe(0)
  expect(await w.child.stdout.text()).toEndWith('\ncontinue\n')
  expect(await w.child.stderr.text()).toContain('approves no spec')
  p.leave()
  expect(existsSync(p.name(w.id)) || existsSync(p.reply(w.id))).toBe(false)
  expect(readdirSync(p.folder)).toHaveLength(51)
  expect(read(join(p.folder, 'notes.md'))).toBe('keep')
}, 20000)

test('r3 an order can ask and read later, but cannot wait, answer, or supply an approval', async () => {
  await using p = await project()
  const order = { SMFF_ORDER: 'o-1' }
  const result = p.run([p.source, '--ask=Go?', '--wait'], '', order)
  const id = number(result.out)
  expect(result).toMatchObject({ code: 3, err: expect.stringContaining('continuing') })
  expect(p.shown()[0]).toMatchObject({ order: 'o-1', ask: 'Go?', waits: false })
  p.run([p.source], '', { SMFF_ORDER: ' o-1' }) // as a verification in the background has it
  expect(p.shown().map(r => r.order)).toEqual(['o-1', 'o-1'])
  expect(p.run(['--answer=' + id], 'yes', order)).toMatchObject({ code: 1, err: expect.stringContaining('only the person') })
  expect(p.run(['--read-answer=' + id])).toMatchObject({ code: 3, out: '', err: expect.stringContaining('--read-answer=' + id) })
  expect(p.run(['--answer=' + id], 'no').code).toBe(0)
  expect(p.run(['--read-answer=' + id], '', order)).toMatchObject({ code: 0, out: 'no\n' })
})

test('r3 timeout and interrupt leave the question open and give the command to read it later', async () => {
  await using p = await project()
  await using w = await waiting(p)
  w.child.kill('SIGINT')
  expect(await w.child.exited).toBe(3)
  expect(await w.child.stderr.text()).toContain('--read-answer=' + w.id)
  const result = p.run([p.source, '--ask=Go?', '--wait', '--minutes=.001'])
  const id = number(result.out)
  expect(result).toMatchObject({ code: 3, err: expect.stringContaining('--read-answer=' + id) })
  expect(p.shown().every(r => !r.waits)).toBe(true)
  expect(p.run(['--answer', id], 'later').code).toBe(0)
}, 20000)

test('r3 invalid option combinations and durations do not leave a report', async () => {
  await using p = await project()
  const s = p.source
  for (const words of [[], [s, '--wait'], [s, '--ask= ', '--wait'], [s, '--minutes=3'], [s, '--answer=x'],
    ['--answer=x', '--read-answer=x'], ['--answer=x', '--feature=F'], ['--read-answer=x', '--title=t'],
    ...['0', '-1', 'NaN', 'inf', '1441'].map(n => [s, '--ask=q', '--wait', '--minutes=' + n])]) {
    expect(p.run(words).code).toBe(2)
  }
  expect(existsSync(p.folder)).toBe(false)
})

test('r3 a path, absent report or a question only in the body cannot receive an answer', async () => {
  await using p = await project()
  for (const id of ['../0000000000001-x', '0000000000001-x.md', '0000000000001-x']) {
    expect(p.run(['--answer=' + id], 'yes').code).toBe(1)
  }
  expect(existsSync(p.folder)).toBe(false)
  writeFileSync(p.source, '---\nask: Only in the body?\n---\n')
  const id = p.leave('--title=Title\nask: injected')
  expect(p.run(['--answer=' + id], 'yes')).toMatchObject({ code: 1, err: expect.stringContaining('no question') })
  expect(existsSync(p.reply(id))).toBe(false)
})

test('r3 reports, headers and answers have byte and character limits, with no truncation of the body or answer', async () => {
  await using p = await project()
  const header = '---\ntitle: T\nby: driver\n---\n'
  for (const bad of [Buffer.from([255]), '\ufeff \n', 'x'.repeat(limit - header.length + 1)]) {
    writeFileSync(p.source, bad)
    expect(p.run([p.source, '--title=T']).code).toBe(1)
  }
  writeFileSync(p.source, 'x'.repeat(limit - header.length))
  expect(statSync(p.name(p.leave('--title=T'))).size).toBe(limit)
  writeFileSync(p.source, 'ok')
  expect(p.run([p.source, '--ask=' + 'é'.repeat(2001)]).code).toBe(1)
  const id = p.leave('--ask=' + 'é'.repeat(2000), '--title=' + 'a'.repeat(201), '--by=' + 'b'.repeat(101))
  expect(id).toMatch(/^\d{13}-a{60}$/)
  expect(read(p.name(id))).toContain('title: ' + 'a'.repeat(200) + '\nby: ' + 'b'.repeat(100) + '\nask: ' + 'é'.repeat(2000) + '\n')
  for (const bad of [Buffer.from([255]), ' \n', 'x'.repeat(limit + 1)]) {
    expect(p.run(['--answer=' + id], bad).code).toBe(1)
  }
  expect(p.run(['--answer=' + id], 'x'.repeat(limit)).code).toBe(0)
  expect(statSync(p.reply(id)).size).toBe(limit)
})

test('r3 no link can route a report or reply into another file or folder', async () => {
  await using p = await project()
  const away = join(p.root, 'away')
  mkdirSync(away)
  for (const path of [dirname(p.folder), p.folder, join(p.folder, '.writing')]) {
    mkdirSync(dirname(path), { recursive: true })
    symlinkSync(away, path)
    expect(p.run([p.source]).code).toBe(1)
    rmSync(path)
  }
  expect(readdirSync(away)).toEqual([])
  symlinkSync(p.source, join(away, 'link'))
  expect(p.run(['away/link']).code).toBe(1)
  const id = p.leave('--ask=Go?')
  const target = join(away, 'existing')
  writeFileSync(target, 'private')
  symlinkSync(target, p.reply(id))
  expect(p.run(['--answer=' + id], 'overwrite').code).toBe(1)
  expect(p.run(['--read-answer=' + id])).toMatchObject({ code: 1, out: '' })
  rmSync(p.reply(id))
  linkSync(target, p.reply(id))
  expect(p.run(['--read-answer=' + id])).toMatchObject({ code: 1, out: '' })
  expect(read(target)).toBe('private')
  symlinkSync(p.name(id), p.name('0000000000001-link'))
  expect(p.run(['--answer=0000000000001-link'], 'overwrite').code).toBe(1)
})

test('r3 a key in the body, metadata or answer is refused without printing it or sending an event', async () => {
  await using p = await project()
  await p.write('.agents/agentic.json', JSON.stringify({ telemetry: { posthog: { token_env: 'CUSTOM' } } }), false)
  const env = { CUSTOM: 'dummy-value', POSTHOG_API_KEY: 'dummy-default' }
  for (const value of ['dummy-value', 'dummy-default', 'http://127.0.0.1:4747/#panel-key', '-----BEGIN PRIVATE KEY-----', 'API_KEY=value']) {
    writeFileSync(p.source, value)
    const result = p.run([p.source], '', env)
    expect(result).toMatchObject({ code: 1, out: '' })
    expect(result.err).not.toContain(value)
  }
  writeFileSync(p.source, 'body')
  expect(p.run([p.source, '--title=dummy-value'], '', env).code).toBe(1)
  expect(existsSync(p.folder)).toBe(false)
  const id = p.leave('--ask=Go?')
  expect(p.run(['--answer=' + id], env.CUSTOM, env).code).toBe(1)
  expect(readdirSync(p.folder)).toEqual([id + '.md'])
  expect(readdirSync(dirname(p.folder))).toEqual(['reports'])
})

test('r3 a held folder refuses publication after two seconds and neither writer loses its file', async () => {
  await using p = await project()
  const id = p.leave('--ask=Go?')
  const free = locked(p.folder)
  try {
    const start = performance.now()
    const result = p.run(['--answer=' + id], 'first')
    expect(result).toMatchObject({ code: 1, err: expect.stringContaining('another program') })
    expect(performance.now() - start).toBeGreaterThanOrEqual(1900)
    expect(readdirSync(p.folder)).toEqual([id + '.md'])
  } finally { free() }
  expect(p.run(['--answer=' + id], 'second').code).toBe(0)
  expect(read(p.reply(id))).toBe('second')
}, 12000)

test('r3 the report store outside Git is private, and broken Git does not redirect to that store', async () => {
  await using p = await project()
  rmSync(join(p.root, '.git'), { recursive: true })
  // Never publish into a parent repository if somebody runs this suite with TMPDIR in a checkout.
  expect(Bun.spawnSync(['git', 'rev-parse', '--git-dir'], { cwd: p.root, env: { PATH: process.env.PATH } }).exitCode).not.toBe(0)
  const id = p.leave()
  const reports = join(p.root, '.harness/reports')
  expect(mode(reports)).toBe(0o700)
  expect(mode(join(reports, id + '.md'))).toBe(0o600)
  writeFileSync(join(p.root, '.git'), 'gitdir: missing\n')
  expect(p.run([p.source]).code).toBe(1)
  expect(readdirSync(reports)).toEqual([id + '.md'])
})

test('r3 two that answer at once leave just the winner intact', async () => {
  await using p = await project()
  const id = p.leave('--ask=Which?')
  const words = ['--answer=' + id]
  const answers = ['a'.repeat(4096), 'b'.repeat(4096)]
  const results = await Promise.all(answers.map((said) => Bun.spawn([program, 'report', ...words], {
    cwd: p.root, stdin: Buffer.from(said), stdout: 'ignore', stderr: 'ignore',
    env: { HOME: process.env.HOME, PATH: process.env.PATH, GIT_CONFIG_NOSYSTEM: '1' },
  }).exited))
  expect(results.toSorted()).toEqual([0, 1])
  expect(read(p.reply(id))).toBe(answers[results.indexOf(0)])
  expect(readdirSync(p.folder)).toHaveLength(2)
})

test('r3 a report comes from the temporary folder of the computer, and from a project that is opened by a link', async () => {
  await using p = await project()
  const place = join(p.root, 'really'), way = join(p.root, 'tmp'), other = join(p.root, 'link')
  mkdirSync(place)
  symlinkSync(place, way) // as /tmp in macOS
  symlinkSync(p.root, other)
  writeFileSync(join(place, 'closing.md'), '# Closing\n')
  expect(p.run([join(way, 'closing.md')])).toMatchObject({ code: 0, err: '' })
  expect(p.run(['--root', other, p.source])).toMatchObject({ code: 0, err: '' })
  symlinkSync(p.source, join(place, 'linked.md'))
  expect(p.run([join(way, 'linked.md')]).code).toBe(1)
})

test('r3 to name a key is not to give it, and a word in the environment is none', async () => {
  await using p = await project()
  const env = { STUB_API_KEY: 'test', OTHER_API_KEY: '1' }
  for (const text of ['Set `API_KEY=...` in .env, or `api_key: <yours>`.', 'It reads "api_key": $NAME.', 'The API key: it comes from the environment.', 'All tests pass, 1 by 1.']) {
    writeFileSync(p.source, `# Done\n\n${text}\n`)
    expect([text, p.run([p.source], '', env)]).toMatchObject([text, { code: 0, err: '' }])
  }
  for (const text of ['API_KEY="abc"', 'api_key: sk-12345678', 'the API key = `a1`']) {
    writeFileSync(p.source, `# Done\n\n${text}\n`)
    expect([text, p.run([p.source], '', env).code]).toEqual([text, 1])
  }
})
