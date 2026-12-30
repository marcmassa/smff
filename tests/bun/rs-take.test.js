// `program --take`: the file of a program that another computer built is put in the store only when it is the one that the order says,
// and what it finds there stays. The computer that takes it has neither Rust nor Python.
import { expect } from 'bun:test'
import { chmodSync, existsSync, readdirSync, readFileSync, renameSync, rmSync, statSync, symlinkSync, truncateSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { alive, beside, until } from './gates.js'
import { digest, few, MAC, ONE, OTHER, person, put, quoted, script, sourceOf, state, TAKER, TARGET } from './program.js'

/** A person with a program in the store, a project, and a file that arrived. */
function taker() {
  const at = person(), root = at.project(OTHER), path = few(at)
  at.standIn(OTHER)
  /** It leaves a mark when it runs, and as one that arrives it has no permission to run. */
  const file = (body = `echo smff ${ONE}`, name = 'a file') => put(join(at.base, name), `#!/bin/bash\necho ran >> ${quoted(at.mark)}\n${body}\n`, 0o600)
  const order = (from, other = {}) => Object.entries({ take: from, source: ONE, target: TARGET, digest: other.digest ?? digest(readFileSync(from)), ...other }).filter(([, value]) => value !== null).map(([name, value]) => `--${name}=${value}`)
  const take = (words, more = {}) => at.program(root, ...words, { PATH: path, ...more })
  return Object.assign(at, {
    root, few: path, file, order, take,
    /** It says why, the store is as it was, and nothing ran before all that the order says was looked at. */
    async no(words, why, { ran = false, ...more } = {}) {
      const before = state(at.store), { out, err } = await take(words, { code: 2, ...more })
      expect([out, err]).toEqual(['', expect.stringMatching(/^No program was taken: /)])
      expect(err).toMatch(why)
      expect([state(at.store), at.ran()]).toEqual([before, ran])
    },
    /** A tool of that computer that is another. */
    change(name, body) {
      rmSync(join(path, name))
      body === undefined ? symlinkSync(Bun.which(name), join(path, name)) : script(join(path, name), body)
    },
    ended: (pid) => until(() => !alive(pid), `${pid} is still there`, 5),
  })
}

beside('a program is packed, taken with the order that is printed, and run', async () => {
  await using at = taker()
  const here = at.checkout(), source = sourceOf(here)
  at.falseCargo()
  const { out } = await at.build(here, '--pack'), lines = out.split('\n')
  const file = lines.find((line) => line.startsWith('/')), order = lines.find((line) => line.startsWith('./.agents/'))
  expect(Object.keys(state(at.store))).toHaveLength(2)
  renameSync(file, join(at.root, file.split('/').at(-1)))
  for (let turn = 0; turn < 2; turn++) await at.run(['bash', '-c', order], { PATH: at.few })
  const program = at.installed(source)
  expect([program, at.receipt(source), at.store].map((path) => statSync(path).mode & 0o777)).toEqual([0o500, 0o600, 0o700])
  expect(program.endsWith(digest(readFileSync(program)))).toBe(true)
  for (const one of [source, OTHER]) expect((await at.launch(at.project(one, one.slice(0, 5)))).out).toBe(`smff ${one}\n`)
  expect(readdirSync(at.store)).toHaveLength(4)
})

beside('a file that has an odd name is taken, and its name runs nothing', async () => {
  await using at = taker()
  for (const name of ['-rf it is', '$(touch ran)', "it's; touch ran", 'a\nline*', '`touch ran`']) {
    const file = at.file(`/usr/bin/env > ${quoted(join(at.base, 'env'))}\necho smff ${ONE}`)
    renameSync(file, join(at.root, name))
    await at.take(at.order(name, { digest: digest(readFileSync(join(at.root, name))) }))
    expect(existsSync(join(at.root, 'ran'))).toBe(false)
    expect(readFileSync(join(at.base, 'env'), 'utf8')).not.toMatch(/^(HOME|TMPDIR|SMFF_PROGRAMS)=/m)
    expect((await at.launch(at.project(ONE, 'other'))).out).toBe(`smff ${ONE}\n`)
    await at.run(['rm', '-f', at.receipt(ONE), join(at.root, name)])
  }
})

beside('an order with a datum that is false, missing or twice installs nothing', async () => {
  await using at = taker()
  const file = at.file(), order = at.order(file), most = 'once each'
  const wrong = [[{ digest: OTHER }, 'has the digest'], [{ target: 'other-linux' }, 'the order is for other-linux'], [{ source: '../x' }, most], [{ digest: '../x' }, most], [{ source: 'A'.repeat(64) }, most], ...['digest', 'source', 'target'].map((name) => [{ [name]: null }, most])]
  for (const [other, why] of wrong) await at.no(at.order(file, other), why)
  await at.no([...order, order[1]], most)
  await at.no([...order, '--force'], 'is not of this order')
  await at.no(at.order(file, { source: 'c'.repeat(64) }), 'the program answers', { ran: true })
  await at.take(order)
})

beside('a file that is cut, too large or no plain file installs nothing', async () => {
  await using at = taker()
  const whole = at.file(), bytes = readFileSync(whole), name = { digest: digest(bytes) }, place = (name) => join(at.base, name)
  put(place('cut'), bytes.subarray(0, -9))
  symlinkSync(whole, place('link'))
  await at.run(['mkfifo', place('pipe')])
  put(place('large'), bytes)
  truncateSync(place('large'), (16 << 20) + 1)
  for (const [file, why, given = name] of [['cut', 'It is another, or was cut or changed'], ['link', 'is not a plain file'], ['pipe', 'is not a plain file'], ['none', 'there is no file'], ['large', 'more than 16 MB', {}]]) await at.no(at.order(place(file), given), why)
  at.change('mktemp', `/bin/mv ${quoted(whole)} ${quoted(place('away'))}; /bin/ln -s away ${quoted(whole)}; exec ${quoted(Bun.which('mktemp'))} "$@"`)
  await at.no(at.order(whole, name), 'changed or could not be copied')
  if (MAC) {
    at.change('mktemp')
    const marked = at.file(undefined, "it's marked")
    await at.run(['/usr/bin/xattr', '-w', 'com.apple.quarantine', '0081;00000000;Example;', marked])
    await at.no(at.order(marked), 'has the mark of a download')
  }
})

beside('a program that lies, fails or changes itself is not installed', async () => {
  await using at = taker()
  for (const [body, why] of [[`echo smff ${OTHER}`, 'answers'], ['', 'answers'], [`echo smff ${ONE}; echo more`, 'answers'], [`echo smff ${ONE}; exit 3`, 'exit 3'], ['kill -9 $$', 'exit 137'], [`/bin/chmod 700 "$0"; echo '# more' >> "$0"; echo smff ${ONE}`, 'was changed']]) {
    await at.no(at.order(at.file(body)), why, { ran: true })
  }
})

beside('a program that hangs is stopped with all that it started, and so is one that the person stops', async () => {
  await using at = taker()
  const pids = join(at.base, 'pids'), order = at.order(at.file(`PATH=/bin:/usr/bin\nsleep 60 & echo $! $$ > ${quoted(pids)}; echo smff ${ONE}; wait`))
  const all = () => (existsSync(pids) ? readFileSync(pids, 'utf8').trim().split(/\s+/).filter(Boolean).map(Number) : [])
  const began = Date.now()
  await at.no(order, 'did not end in 5 seconds', { ran: true })
  expect(Date.now() - began).toBeLessThan(20_000)
  for (const pid of all()) await at.ended(pid)
  rmSync(pids)
  const before = state(at.store), job = at.start([join(at.root, '.agents/bootstrap.sh'), 'program', ...order], { PATH: at.few })
  const started = await until(() => all().length === 2 && all(), 'it did not start')
  job.kill('SIGTERM')
  expect(await job.exited).not.toBe(0)
  for (const pid of started) await at.ended(pid)
  expect(state(at.store)).toEqual(before)
})

beside('what is in its place in the store is not written over, and a store open to others gets nothing', async () => {
  await using at = taker()
  const file = at.file(), order = at.order(file), program = join(at.store, digest(readFileSync(file)))
  for (const path of [program, at.receipt(ONE)]) {
    symlinkSync(at.base, path)
    await at.no(order, 'Delete it', { ran: true })
    rmSync(path)
  }
  put(program, 'another', 0o500)
  await at.no(order, 'was changed. Delete it', { ran: true })
  rmSync(program, { force: true })
  chmodSync(at.store, 0o777)
  await at.no(order, 'others can use or change')
  chmodSync(at.store, 0o700)
  await at.no(order, 'is inside', { SMFF_PROGRAMS: join(at.root, 'one/two') })
  expect(existsSync(join(at.root, 'one'))).toBe(false)
  await at.take(order)
})

beside('a take that is cut or fails leaves the program of before, and one after it ends well', async () => {
  await using at = taker()
  const order = at.order(at.file()), was = state(at.store), now = at.project(ONE, 'now')
  for (const tool of ['chmod', 'ln', 'mv']) {
    at.change(tool, 'exit 1')
    await at.no(order, /cannot write|hard links/, { ran: tool !== 'chmod' })
    at.change(tool, `${quoted(Bun.which(tool))} "$@"\nkill -9 $PPID`)
    expect((await at.take(order, { code: null })).code).not.toBe(0)
    at.change(tool)
    expect(state(at.store)).toMatchObject(was)
    expect((await at.launch(at.root)).out).toBe(`smff ${OTHER}\n`)
    at.ran()
    if (tool !== 'mv') await at.refused(now, 'this version is not built here')
  }
  await at.take(order)
  expect((await at.launch(now)).out).toBe(`smff ${ONE}\n`)
})

beside('many takes at once all end well', async () => {
  await using at = taker()
  const file = at.file(), order = at.order(file), program = quoted(join(at.store, digest(readFileSync(file))))
  await at.run(['rm', '-r', join(at.base, 'data')])
  at.change('ln', `/bin/cp ${quoted(file)} ${program}; /bin/chmod 500 ${program}; exec ${quoted(Bun.which('ln'))} "$@"`) // another puts it just before
  await at.take(order)
  at.change('ln')
  await at.run(['rm', '-r', join(at.base, 'data')])
  await Promise.all(Array.from({ length: 8 }, () => at.take(order)))
  expect(readdirSync(at.store)).toHaveLength(2)
  expect((await at.launch(at.project(ONE, 'now'))).out).toBe(`smff ${ONE}\n`)
})

beside('what takes is the one that SMFF installed', async () => {
  await using at = taker()
  const path = join(at.root, TAKER), whole = readFileSync(path, 'utf8'), order = at.order(at.file())
  for (const text of [`touch ${quoted(at.mark)}\n${whole}`, whole.slice(0, whole.indexOf('    # As build.sh does')), '']) {
    writeFileSync(path, text)
    for (const words of [order, [...order].reverse()]) await at.no(words, 'is not the one that SMFF installed')
  }
  writeFileSync(path, whole)
  await at.take(order)
})
