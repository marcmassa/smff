// FEAT-025, phase 22: `update-apply` and `update-restore` in Rust. A project is as before or as after, what a person changed is never
// lost, and the journals of the Python and of the program are undone by both. Killed after each write: rs/update/tests/unit/write.rs.
import { beforeAll, expect, test } from 'bun:test'
import { existsSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { locked } from './gates.js'
import { put, read } from './setup.js'
import { BACKUPS, INVENTORY, older, place, plan, prepare, program, programs, record, smff, store, whole } from './update.js'

let old, digest, env

prepare()
beforeAll(async () => {
  env = store()
  old = older()
  const said = await plan(old, whole, env)
  programs(said.notes)
  digest = said.plan_digest
}, 60_000)

const project = async () => { const root = join(place, `u${Math.random()}`); await Bun.$`cp -RPp ${old} ${root}`; return root }
const apply = (root, plan = digest, during) => smff('update-apply', [root, '--plan', plan, '--release', whole], env, during)
const restore = (root, ...more) => smff('update-restore', [root, ...more], env)
/** All but the copies. */
const files = async (root) => (await Bun.$`cd ${root} && find . -path ./.harness/backups -prune -o -type f -exec shasum {} + | sort -k2`.text())
const journal = (root, id, how) => { const name = `${BACKUPS}/${id}/journal.json`, said = JSON.parse(read(root, name)); how?.(said); put(root, name, JSON.stringify(said)); return said }

test('r10 while an update is not finished every other command says so, and update-restore ends it', async () => {
  const root = await project(), before = await files(root), said = JSON.parse((await apply(root)).out)
  expect(said).toMatchObject({ backup: `${BACKUPS}/${said.applied}`, conflicts: ['docs/panel.md'] })
  journal(root, said.applied, (one) => { one.state = 'started' })
  for (const command of ['project-checks', 'phase-checks', 'verify']) {
    const ran = await Bun.$`${program} ${command} --root ${root}`.cwd(root).quiet().nothrow()
    expect([command, ran.exitCode, ran.stderr.toString()]).toEqual([command, 2, expect.stringMatching(/was cut and not finished.*update-restore/)])
  }
  expect(await apply(root)).toMatchObject({ code: 1, err: expect.stringContaining('update-restore') })
  expect(await smff('update-plan', [root, '--release', whole], env)).toMatchObject({ code: 1, err: expect.stringContaining('update-restore') })
  record(root, (_files, all) => { all.framework_version = '99.0.0' })
  expect(JSON.parse((await restore(root, '--id', said.applied)).out)).toMatchObject({ restored: said.applied })
  // By its name the inventory is written again, with what was kept since.
  const but = (all) => all.split('\n').filter((line) => !line.endsWith(INVENTORY))
  expect([but(await files(root)), JSON.parse(read(root, INVENTORY)), readdirSync(join(root, BACKUPS))]).toEqual([but(before), JSON.parse(read(old, INVENTORY)), [`${said.applied}.restored-1`]])
  expect(await restore(root)).toMatchObject({ code: 1, err: expect.stringContaining('no update to restore') })
})

test('c2 c3 c4 an update that is not the one that was read, that cannot begin, or that is not alone changes nothing', async () => {
  const root = await project(), before = await files(root)
  const nothing = async (said, code, why) => { expect(said).toMatchObject({ code, out: '', err: expect.stringContaining(why) }); expect([await files(root), existsSync(join(root, BACKUPS))]).toEqual([before, false]) }
  await nothing(await apply(root, 'f'.repeat(64)), 3, 'Run update-plan again')
  await nothing(await smff('update-apply', [root, '--release', whole], env), 1, '--plan')
  await nothing(await smff('update-apply', [root, '--plan', digest, '--release', whole, '--modules', 'none'], env), 3, '--modules')
  await nothing(await smff('update-apply', [root, '--plan', digest, '--release', whole, '--render'], env), 3, '--render')
  await nothing(await smff('update-apply', [root, '--plan', digest, '--release', whole], { SMFF_PROGRAMS: join(place, 'nothing') }), 1, 'does not have the program')
  const free = locked(join(root, '.harness'))
  await nothing(await apply(root), 1, 'another update of this project is running')
  free()
})

test('c4 one that is stopped gives all back, and says it', async () => {
  let stopped = 0
  for (const [signal, code] of [['SIGTERM', 143], ['SIGINT', 130], ['SIGHUP', 129], ['SIGTERM', 143]]) {
    const root = await project(), before = await files(root)
    const said = await apply(root, digest, async (ran) => {
      while (ran.exitCode === null && !existsSync(join(root, BACKUPS))) await Bun.sleep(1)
      ran.kill(signal)
    })
    if (said.code) {
      stopped++
      expect([said.code, said.err, await files(root)]).toEqual([code, expect.stringContaining('nothing was applied'), before])
    } else expect(await files(root)).not.toBe(before)
  }
  expect(stopped).toBeGreaterThan(0)
}, 60_000)

test('r11 c6 what the person changed after an update stops its undoing, and is copied when they ask for it', async () => {
  const root = await project(), before = await files(root), { applied } = JSON.parse((await apply(root)).out)
  put(root, 'docs/sdd.md', 'mine after')
  rmSync(join(root, 'check.sh'))
  put(root, 'docs/gone/away.md', 'mine again')
  record(root, (all) => { all['docs/sdd.md'].ownership = 'seed' })
  const after = await files(root), said = await restore(root)
  expect(said.code).toBe(1)
  for (const name of ['docs/sdd.md', 'check.sh', 'docs/gone/away.md', '--overwrite-edits']) expect(said.err).toContain(name)
  expect(await restore(root, '--through', 'another')).toMatchObject({ code: 3 })
  expect(await restore(root, '--id', 'another')).toMatchObject({ code: 1, err: expect.stringContaining('no update another') })
  expect(await files(root)).toBe(after)

  const done = JSON.parse((await restore(root, '--overwrite-edits')).out), copies = `${BACKUPS}/${applied}.restored-1/edited`
  expect([await files(root), read(root, `${copies}/docs/sdd.md`), read(root, `${copies}/docs/gone/away.md`)]).toEqual([before, 'mine after', 'mine again'])
  expect(done.notes.join('\n')).toContain(`${copies}/docs/sdd.md`)
  expect(done.notes.join('\n')).toMatch(/update-keep .*docs\/sdd\.md/)

  // A copy that is not whole stops it before any change.
  const again = JSON.parse((await apply(root)).out).applied
  writeFileSync(join(root, BACKUPS, again, 'before/check.sh'), 'half')
  const now = await files(root)
  expect(await restore(root)).toMatchObject({ code: 1, err: expect.stringContaining('the copy of check.sh') })
  expect(await files(root)).toBe(now)
}, 30_000)
