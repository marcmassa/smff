// FEAT-025, phase 42: the actions of the panel from outside, as its page asks for them. A home, a list and a port of its own.
import { afterAll, beforeAll, expect, test } from 'bun:test'
import { appendFileSync, existsSync, mkdirSync, readFileSync, readdirSync, realpathSync, utimesSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { SMFF, begin, end, git, open, person, program, until } from './rs-panel.js'

beforeAll(begin, 280_000)
afterAll(end)

test('R8 room exports its own page and guide only when selected', () => {
  const { home, env } = person('exports')
  for (const modules of ['room', 'none']) {
    const root = join(home, modules)
    const ran = Bun.spawnSync([program, 'export', '--root', SMFF, root, '--modules', modules], { env, cwd: home })
    if (ran.exitCode) throw new Error(`${ran.stdout}${ran.stderr}`)
    for (const file of ['docs/room.md', '.agents/room/room.js', '.agents/room/text-room.js', '.agents/room/room.css']) {
      expect(existsSync(join(root, file))).toBe(modules === 'room')
    }
  }
}, 60_000)

const room = (project) => `/room?project=${encodeURIComponent(project)}`
const measured = (send, root) => until(async () => {
  const { status, said } = await send(room(root))
  expect(status).toBe(200)
  expect(said.error).toBeNull()
  return said.done && said
})

/** Each copy has a build and one file Git ignores that must survive a build cleanup. */
function copies(name) {
  const who = person(name), { home, shop, env } = who
  const bin = join(home, 'bin')
  mkdirSync(bin)
  const tool = (name, body) => writeFileSync(join(bin, name), `#!/bin/sh\n${body}\n`, { mode: 0o755 })
  env.REAL_GIT = Bun.which('git')
  tool('git', `if [ "$3" = --no-replace-objects ]; then echo scan >> "$HOME/scans"; fi
  exec "$REAL_GIT" "$@"`)
  tool('lsof', 'printf "p1\\0n/\\0"')
  tool('ps', `case "$*" in *rss=*)
    echo "$PPID" >> "$HOME/samples"
    echo "$PPID 1 0 1 Tue Dec  1 01:02:03 2026"
    echo "900000001 1 2.5 10 Tue Dec  1 01:02:03 2026"
    echo "900000002 900000001 3 2 Tue Dec  1 01:02:03 2026"
    exit 0;;
  esac
  exec /bin/ps "$@"`)
  env.PATH = `${bin}:${env.PATH}`
  writeFileSync(join(shop, '.gitignore'), 'target/\nlocal\n')
  git(who, shop, 'symbolic-ref', 'HEAD', 'refs/heads/main')
  git(who, shop, 'add', '-A')
  git(who, shop, 'commit', '-qm', 'one')
  const add = (branch) => {
    const copy = join(home, `copy ${branch}`)
    git(who, shop, 'worktree', 'add', '-b', branch, copy)
    mkdirSync(join(copy, 'target'))
    writeFileSync(join(copy, 'target/CACHEDIR.TAG'), 'cache')
    writeFileSync(join(copy, 'local'), 'keep')
    return copy
  }
  return { ...who, add }
}

test('R2 R3 R8 room measures only on an authenticated request for a listed project', async () => {
  const who = copies('observe'), { home, shop, api } = who, copy = who.add('topic')
  const paths = Array.from({ length: 103 }, (_, n) => `local/file ${100 + n}`)
  mkdirSync(join(shop, 'local'))
  for (const path of paths) writeFileSync(join(shop, path), 'keep')
  const log = join(shop, '.git/smff'), session = 'abc012345678', at = new Date().toISOString().replace(/\.\d+Z$/, 'Z')
  mkdirSync(log, { recursive: true })
  writeFileSync(join(log, 'activity.jsonl'), JSON.stringify({ v: 1, at, event: 'session started', session, feature: null, agent: 'codex', worktree: 'copy topic' }) + '\n')
  writeFileSync(join(log, 'processes.jsonl'), JSON.stringify({ at, session, pid: 900000001, started: 'Tue Dec  1 01:02:03 2026' }) + '\n')
  const { send, address } = await open(who)
  expect((await fetch(address + room(shop))).status).toBe(403)
  expect((await send(room(api))).status).toBe(404)
  expect((await send('/room')).status).toBe(404)
  await send('/agents')
  await send('/data')
  expect(existsSync(join(home, 'samples'))).toBe(false)
  expect(existsSync(join(home, 'scans'))).toBe(false)
  const data = await measured(send, shop)
  expect(data.age).toBeWithin(0, 10000)
  expect(data.version).toBeString()
  const recent = (await send(room(shop) + '&since=' + data.version)).said
  expect(recent).not.toHaveProperty('copies')
  expect(recent.sessions).toEqual(data.sessions)
  expect((await send(room(shop) + '&since=old')).said.copies).toEqual(data.copies)
  const main = data.copies.find((one) => one.path === shop)
  expect(main.ignoredCount).toBe(paths.length)
  expect(main.ignored).toEqual(paths.slice(0, 50))
  const names = (from) => `${room(shop)}&digest=${main.digest}&from=${from}`
  expect((await fetch(address + names(50))).status).toBe(403)
  expect((await send(names(50))).said).toEqual(paths.slice(50, 100))
  expect((await send(names(100))).said).toEqual(paths.slice(100))
  expect((await send(names(50).replace(main.digest, '0'.repeat(64)))).status).not.toBe(200)
  expect(existsSync(join(home, 'samples'))).toBe(true)
  expect(existsSync(join(home, 'scans'))).toBe(true)
  expect(data.sessions).toEqual([{ session, cli: 'codex', cpu: 5.5, memory: 12288, processes: 2, shared: false }])
  expect(data.copies.find((one) => one.path === copy)).toMatchObject({
    branch: 'topic', builds: 5, folders: [{ path: 'target', size: 5 }], ignored: ['local'], joined: true, sessions: [`codex/${session}`], stays: 'session', selected: false,
  })
  const worker = Number(readFileSync(join(home, 'samples'), 'utf8').split('\n')[0])
  expect(worker).toBeGreaterThan(1)
  await until(() => {
    try { process.kill(worker, 0); return false } catch (error) { return error.code === 'ESRCH' }
  }, 5)
}, 60_000)

test('R3 R8 two projects finish one at a time, keep both lists and recover from a dead observer', async () => {
  const who = copies('two'), { shop, api, home } = who
  git(who, api, 'add', '-A')
  git(who, api, 'commit', '-qm', 'one')
  const { send, act, yes, ended } = await open(who)
  await send('/look', { folder: api })
  const { code } = (await act('add', api)).said
  await yes(code)
  expect((await ended(code)).state).toBe('pass')
  const tool = join(home, 'bin/git')
  writeFileSync(tool, readFileSync(tool, 'utf8').replace('echo scan', `case "$*" in *" status "*)
    if [ ! -f "$HOME/release" ]; then
      touch "$HOME/stalled"
      while [ ! -f "$HOME/release" ]; do sleep 0.05; done
    fi;;
  esac; echo scan`))
  const get = async (root) => (await send(room(root))).said
  expect((await get(shop)).done).toBe(false)
  await until(() => existsSync(join(home, 'stalled')))
  expect(await get(api)).toMatchObject({ waiting: true, done: false })
  expect((await get(shop)).done).toBe(false)
  writeFileSync(join(home, 'release'), '')
  const [a, b] = await until(async () => {
    const first = await get(shop), second = await get(api)
    return first.done && second.done && [first, second]
  })
  expect(a.copies[0].path).toBe(shop)
  expect(b.copies[0].path).toBe(api)
  const count = () => readFileSync(join(home, 'scans'), 'utf8').length
  const scans = count()
  expect((await get(shop)).version).toBe(a.version)
  expect((await get(api)).version).toBe(b.version)
  expect(count()).toBe(scans)
  const worker = Number(readFileSync(join(home, 'samples'), 'utf8').split('\n')[0])
  expect(worker).toBeGreaterThan(1)
  process.kill(worker, 'SIGKILL')
  await until(async () => {
    const next = await get(shop)
    return next.done && !next.error && next.version !== a.version
  }, 10)
}, 60_000)

test('R4 R5 cleanup pauses observation until the last cleanup, even with other actions queued', async () => {
  const who = copies('pause'), { shop, home } = who, paths = [who.add('first'), who.add('second')]
  const last = who.add('zzz')
  const tool = join(home, 'bin/git')
  writeFileSync(tool, readFileSync(tool, 'utf8').replace('echo scan', `case "$*" in *" status "*)
    if [ "$2" = "${last}" ] && [ ! -e "$HOME/holding" ]; then
      echo "$PPID" > "$HOME/holding"
      sleep 12
    elif [ -e "$HOME/holding" ]; then
      touch "$HOME/cleaning"
      sleep 0.2
    fi;;
  esac; echo scan`))
  const { send, act, yes, ended, approve } = await open(who)
  const data = await until(async () => {
    const { said } = await send(room(shop))
    return said.copies.length === 3 && existsSync(join(home, 'holding')) && said
  })
  expect(data.done).toBe(false)
  const worker = Number(readFileSync(join(home, 'holding'), 'utf8'))
  expect(worker).toBeGreaterThan(1)
  const codes = []
  for (const copy of paths) {
    const digest = data.copies.find(one => one.path === copy).digest
    codes.push((await act('room-builds', shop, { copy, digest, ignored: 'no' })).said.code)
  }
  const later = (await approve()).said.code
  await yes(...codes, later)
  await until(() => existsSync(join(home, 'cleaning')))
  expect(() => process.kill(worker, 0)).toThrow()
  expect((await send(room(shop))).said).toMatchObject({ waiting: true, done: false })
  expect((await ended(codes[0])).state).toBe('pass')
  expect((await send(room(shop))).said.waiting).toBe(true)
  expect((await ended(codes[1])).state).toBe('pass')
  await until(() => who.ran() === 'ran\n')
  try {
    expect((await send(room(shop))).said.waiting).toBe(false)
    const after = await measured(send, shop)
    expect(after.version).not.toBe(data.version)
    expect(after.copies.filter(one => one.builds > 0).map(one => one.path)).toEqual([last])
    expect(who.ran()).toBe('ran\n')
  } finally {
    writeFileSync(join(home, 'gate'), '')
  }
  expect((await ended(later)).state).toBe('pass')
}, 60_000)

test('R4 R5 room keeps a changed copy and continues with the next confirmation', async () => {
  const who = copies('clean'), { shop } = who, keep = who.add('keep'), remove = who.add('remove')
  const old = new Date(Date.now() - 7200_000)
  for (const root of [remove, git(who, remove, 'rev-parse', '--absolute-git-dir')]) {
    for (const item of ['', ...readdirSync(root, { recursive: true })]) utimesSync(join(root, item), old, old)
  }
  const { send, act, yes, ended } = await open(who)
  const request = (data, copy, ignored = 'no') => ({ copy, ignored, digest: data.copies.find((one) => one.path === copy).digest })
  const first = await measured(send, shop), clean = request(first, keep), free = request(first, remove, 'yes')
  expect((await send('/act', { action: 'room-free', project: shop, ...free }, { 'X-Panel-Secret': 'x' })).status).toBe(403)
  expect((await act('room-free', shop, { ...free, force: 'yes' })).status).toBe(409)
  expect((await act('room-builds', shop, free)).status).toBe(409)
  const one = (await act('room-builds', shop, clean)).said, two = (await act('room-free', shop, free)).said
  for (const preview of [one, two]) expect(preview).toMatchObject({ minutes: 15, runs: false, project: shop })
  expect(two.command).toEndWith(`--shown ${free.digest} --with-ignored`)
  expect(existsSync(remove)).toBe(true)
  const marker = join(keep, 'target/CACHEDIR.TAG')
  writeFileSync(marker, 'another')
  expect((await yes(one.code, two.code)).said.actions.map(({ id }) => id)).toEqual([one.code, two.code])
  expect(await ended(one.code)).toMatchObject({ state: 'fail', result: { freed: 0, error: 'changed since shown' } })
  expect(readFileSync(marker, 'utf8')).toBe('another')
  expect(await ended(two.code)).toMatchObject({ state: 'pass', result: { path: remove, error: null } })
  expect(existsSync(remove)).toBe(false)
  expect(git(who, shop, 'branch', '--list', 'remove')).toBe('remove')
  const next = await measured(send, shop)
  expect(next.copies.map((one) => one.path)).not.toContain(remove)
  const { code } = (await act('room-builds', shop, request(next, keep))).said
  await yes(code)
  expect(await ended(code)).toMatchObject({ state: 'pass', result: { freed: 7, error: null } })
  expect(existsSync(marker)).toBe(false)
  expect(readFileSync(join(keep, 'local'), 'utf8')).toBe('keep')
  expect(who.ran()).toBe('')
}, 90_000)

test('R4 room refuses both actions inside an order', async () => {
  const who = person('inside')
  who.env.SMFF_ORDER = 'yes'
  const { act } = await open(who)
  for (const action of ['room-free', 'room-builds']) {
    expect((await act(action, who.shop, { copy: who.shop, digest: 'c'.repeat(64), ignored: 'no' })).said).toEqual({ why: 'order' })
  }
}, 60_000)

test('r1 the list is changed as it was shown, once, and nobody from outside presses a button', async () => {
  const who = person('list'), { shop, api, kept } = who
  const { send, act, yes, ended } = await open(who)
  const ask = { action: 'add', project: api }
  expect((await act('add', api)).said).toEqual({ why: 'name' }) // the page did not see it
  expect((await send('/look', { folder: api })).status).toBe(200)
  for (const headers of [{ 'X-Panel-Secret': 'x' }, { Origin: 'http://evil.example' }]) expect((await send('/act', ask, headers)).status).toBe(403)
  expect((await send('/act', ask, { 'Content-Type': 'text/plain' })).status).toBe(415)
  expect((await send('/act', { ...ask, command: 'touch ran' })).said).toEqual({ why: 'request' })
  const shown = await act('add', api)
  expect(shown).toMatchObject({ status: 200, said: { action: 'add', project: api, minutes: 1, runs: false, open: [], text: '', hidden: 0 } })
  expect(shown.said.command).toBe(`bash ${join(realpathSync(SMFF), '.agents/bootstrap.sh')} panel --root=${shop} --add=${api}`)
  expect(existsSync(kept)).toBe(false)
  const { code } = shown.said
  expect((await yes(code, 'other')).said).toEqual({ why: 'code' })
  expect((await yes(code)).said.actions).toMatchObject([{ id: code, action: 'add' }])
  expect(await ended(code)).toMatchObject({ state: 'pass', command: shown.said.command })
  expect((await yes(code)).said.actions).toMatchObject([{ id: code, state: 'pass' }]) // a page that lost the answer
  expect(JSON.parse(readFileSync(kept, 'utf8')).projects).toEqual(['~/code/shop', '~/code/api'])
  const away = (await act('remove', api)).said.code
  await yes(away)
  expect((await ended(away)).state).toBe('pass')
  expect(JSON.parse(readFileSync(kept, 'utf8')).projects).toEqual(['~/code/shop'])
  writeFileSync(kept, '{')
  expect((await act('remove', shop)).status).toBe(400)
  expect(readFileSync(kept, 'utf8')).toBe('{')
}, 90_000)

test('r1 what changed after it was shown does not run', async () => {
  const who = person('changed'), { shop, api, ran } = who
  const { send, act, yes, ended, approve } = await open(who)
  const changes = [() => appendFileSync(join(shop, '.agents/bootstrap.sh'), '\n# other'), () => appendFileSync(join(shop, 'specs/F-1-sample/design.md'), 'more\n'),
    () => appendFileSync(join(shop, '.git/config'), '[core]\n\tpager = other\n')]
  for (const change of changes) {
    const { code } = (await approve()).said
    change()
    await yes(code)
    expect((await ended(code)).state).toBe('refused')
  }
  await send('/look', { folder: api })
  const { code } = (await act('add', api)).said
  appendFileSync(join(api, '.agents/agentic.json'), '\n')
  await yes(code)
  expect(await ended(code)).toMatchObject({ state: 'refused', why: 'changed' })
  expect(ran()).toBe('')
}, 90_000)

test('r1 two panels do one thing at a time in a project, and what a dead panel began goes on', async () => {
  const who = person('two'), { home, ran } = who
  const [one, other] = [await open(who), await open(who)]
  const [first, second] = [(await one.approve()).said.code, (await other.approve()).said.code]
  await one.yes(first)
  await until(() => ran() === 'ran\n')
  await other.yes(second)
  expect(await other.ended(second)).toMatchObject({ state: 'refused', why: 'busy' })
  one.panel.kill('SIGKILL')
  await one.panel.exited
  const seen = (await other.send('/data')).said.actions.find(({ id }) => id === first)
  expect(seen).toMatchObject({ state: 'running', action: 'approve', feature: 'F-1' })
  expect((await other.send(`/action?id=${first}`)).said).toMatchObject({ command: null, output: null }) // of another panel
  const late = (await other.approve()).said.code
  writeFileSync(join(home, 'gate'), '')
  await until(() => ran() === 'ran\nend\n')
  await until(async () => !(await other.send('/data')).said.actions.some(({ id, state }) => id === first && state === 'running'))
  // It was confirmed before that one ended: it would do the same again.
  await other.yes(late)
  expect(await other.ended(late)).toMatchObject({ state: 'refused', why: 'done' })
  expect(ran()).toBe('ran\nend\n')
}, 90_000)

test('r1 a turn that a cut left half written stops the actions and is named', async () => {
  const who = person('torn'), { home, ran } = who
  writeFileSync(join(home, 'gate'), '')
  const { approve, yes, ended } = await open(who)
  const whole = (await approve()).said.code
  await yes(whole)
  expect((await ended(whole)).state).toBe('pass')
  const turns = join(home, '.config/smff/turns'), [name] = readdirSync(turns)
  expect(JSON.parse(readFileSync(join(turns, name), 'utf8')).running).toBeNull()
  writeFileSync(join(turns, name), '{"running": {"what"')
  const { code } = (await approve()).said
  await yes(code)
  expect(await ended(code)).toMatchObject({ state: 'refused', why: 'damaged', output: join(turns, name) })
  expect(readFileSync(join(turns, name), 'utf8')).toBe('{"running": {"what"')
  expect(ran()).toBe('ran\nend\n')
}, 90_000)

test('r1 what a crash cut is told as cut, and the first retry runs', async () => {
  const who = person('crash'), { home, shop, ran } = who
  const one = await open(who), { code } = (await one.approve()).said
  await one.yes(code)
  const { pid } = await until(async () => { const { said } = await one.send(`/action?id=${code}`); return said?.pid && said })
  await until(() => ran() === 'ran\n')
  const parent = Number(Bun.spawnSync(['ps', '-o', 'ppid=', '-p', `${pid}`]).stdout.toString())
  one.panel.kill('SIGKILL')
  process.kill(parent, 'SIGKILL')
  process.kill(-pid, 'SIGKILL')
  await until(() => !Bun.spawnSync(['ps', '-o', 'pid=', '-g', `${pid}`]).stdout.toString().trim())
  writeFileSync(join(home, 'gate'), '')
  const other = await open(who)
  expect((await other.send('/data')).said.actions).toMatchObject([{ id: code, project: shop, state: 'lost', why: 'cut' }])
  const again = (await other.approve()).said.code
  await other.yes(again)
  expect(await other.ended(again)).toMatchObject({ state: 'pass' })
  expect((await other.send('/data')).said.actions.map(({ id }) => id)).toEqual([again])
}, 90_000)

test('r1 what was asked for before a cut that nobody saw is refused as cut, and not as done', async () => {
  const who = person('unseen'), { home, ran } = who
  writeFileSync(join(home, 'gate'), '')
  const { approve, yes, ended } = await open(who)
  const first = (await approve()).said.code
  await yes(first)
  await ended(first)
  const turns = join(home, '.config/smff/turns'), file = join(turns, readdirSync(turns)[0])
  const [what] = Object.keys(JSON.parse(readFileSync(file, 'utf8')).ended)
  const { code } = (await approve()).said
  writeFileSync(file, JSON.stringify({ running: { id: 'x', what, action: 'approve' }, ended: {} }))
  await yes(code)
  expect(await ended(code)).toMatchObject({ state: 'refused', why: 'cut' })
  expect(ran()).toBe('ran\nend\n')
}, 90_000)
