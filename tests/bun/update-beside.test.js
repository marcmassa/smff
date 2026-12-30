// The owner, 2026-12-30: a project with a check.sh or a pre-commit of its own goes to the version in Rust with the person's yes. That of
// SMFF goes in, theirs stays beside it with its bytes and mode, undoing gives it back, and the text says how its checks run again.
import { beforeAll, expect, test } from 'bun:test'
import { chmodSync, existsSync, readdirSync, rmSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { ROOT } from './git.js'
import { change, put, read } from './setup.js'
import { BACKUPS, left, older, place, plan, prepare, programs, program, smff, store, whole } from './update.js'

const HOOK = '.githooks/pre-commit', LINT = '.agents/lib/gone.py'
let old, env

prepare()
beforeAll(async () => {
  env = store()
  old = older()
  left(old, HOOK, 'of before')
  left(old, LINT, 'as it was')
  programs((await plan(old, whole, env)).notes)
}, 60_000)

const project = async (mine) => {
  const root = join(place, `b${Math.random()}`)
  await Bun.$`cp -RPp ${old} ${root}`
  for (const [name, text] of Object.entries(mine)) { put(root, name, text); chmodSync(join(root, name), 0o750) }
  return root
}
const said = async (command, root, ...more) => { const ran = await smff(command, [root, ...more], env); expect([ran.code, ran.err]).toEqual([0, '']); return JSON.parse(ran.out) }
const planned = (root) => said('update-plan', root, '--json', '--release', whole)
const applied = async (root) => said('update-apply', root, '--plan', (await planned(root)).plan_digest, '--release', whole)
const files = async (root) => (await Bun.$`cd ${root} && find . -path ./.harness/backups -prune -o -type f -exec sh -c 'ls -l "$1" | cut -c1-10; shasum "$1"' x {} \;`.text()).split('\n').sort().join('\n')
const mode = (root, name) => statSync(join(root, name)).mode & 0o777
/** The check that the text says, in the manifest as it is said, and what `check` does with it. */
const checked = async (root, notes) => {
  const check = JSON.parse(notes.find((note) => note.includes('quality_checks')).match(/as here: (\{.*?\})\./)[1])
  change(root, (manifest) => { manifest.quality_checks = [check] })
  const ran = await Bun.$`${program} project-checks --root ${root}`.cwd(root).env({ ...process.env, ...env }).quiet().nothrow()
  return ran.stdout.toString() + ran.stderr.toString()
}

test('a check.sh of the person: with their yes that of SMFF goes in, theirs stays beside it, and its checks run as the text says', async () => {
  const mine = `#!/usr/bin/env bash\necho ran > mine.txt\n# python3 ${LINT}\n`, root = await project({ 'check.sh': mine }), before = await files(root)
  const shown = await planned(root)
  expect(shown.notes.join('\n')).toMatch(/will refuse this.* in \.harness\/backups and in check\.sh\.yours, run .*update-accept .*check\.sh/)
  // Without a yes nothing changes.
  expect(await smff('update-apply', [root, '--plan', shown.plan_digest, '--release', whole], env)).toMatchObject({ code: 1, out: '' })
  expect(await files(root)).toBe(before)

  const yes = await said('update-accept', root, 'check.sh', '--release', whole), ready = await planned(root)
  const text = /your check\.sh stays in check\.sh\.yours.*\["bash", "check\.sh\.yours"\].*It names what goes with this update.*gone\.py/
  expect([read(root, 'check.sh'), existsSync(join(root, 'check.sh.yours'))]).toEqual([mine, false])
  for (const { notes } of [yes, ready]) expect(notes.join('\n')).toMatch(text)
  expect(ready.actions.find((one) => one.path === 'check.sh.yours')).toMatchObject({ action: 'add', current: null })

  const done = await applied(root)
  expect([read(root, 'check.sh'), read(root, 'check.sh.yours'), mode(root, 'check.sh.yours')]).toEqual([read(whole, 'check.sh'), mine, 0o750])
  expect(done.notes.join('\n')).toMatch(text)
  expect(await checked(root, done.notes)).toMatch(/\[PASS\].*mine/)
  expect(read(root, 'mine.txt')).toBe('ran\n')
}, 60_000)

test('a pre-commit of the person: the same, with another name when that one is taken, and nothing is written over', async () => {
  const mine = '#!/bin/sh\necho ran > mine.txt\n', root = await project({ [HOOK]: mine, [`${HOOK}.yours`]: 'of another' })
  await said('update-accept', root, HOOK, '--release', whole)
  const done = await applied(root)
  expect([HOOK, `${HOOK}.yours`, `${HOOK}.yours-2`].map((name) => read(root, name))).toEqual([read(whole, HOOK), 'of another', mine])
  expect([mode(root, `${HOOK}.yours-2`), done.notes.join('\n')]).toEqual([0o750, expect.stringContaining('["./.githooks/pre-commit.yours-2"]')])
  expect(await checked(root, done.notes)).toMatch(/\[PASS\].*mine/)
  expect(read(root, 'mine.txt')).toBe('ran\n')
}, 60_000)

test('undoing, whole or cut, gives theirs back and takes the copy away, but for one that somebody changed', async () => {
  for (const cut of [false, true]) {
    const root = await project({ 'check.sh': 'mine' }), before = await files(root)
    await said('update-accept', root, 'check.sh', '--release', whole)
    const { applied: id } = await applied(root)
    if (cut) {
      const name = `${BACKUPS}/${id}/journal.json`
      put(root, name, JSON.stringify({ ...JSON.parse(read(root, name)), state: 'started' }))
      rmSync(join(root, 'check.sh.yours'))
    }
    for (let n = 0; n < 2; n++) await said('update-restore', root)
    expect(await files(root)).toBe(before)
    expect(readdirSync(root).filter((name) => name.startsWith('check.sh'))).toEqual(['check.sh'])
  }
  const root = await project({ 'check.sh': 'mine' })
  await said('update-accept', root, 'check.sh', '--release', whole)
  await applied(root)
  put(root, 'check.sh.yours', 'mine, and more')
  expect((await said('update-restore', root)).notes.join('\n')).toMatch(/stay.*check\.sh\.yours/)
  expect([read(root, 'check.sh'), read(root, 'check.sh.yours')]).toEqual(['mine', 'mine, and more'])
}, 120_000)

test('a check.sh that this version does not change is taken at once by the yes, and theirs stays beside it too', async () => {
  const root = await project({}), of = read(whole, 'check.sh')
  await applied(root)
  put(root, 'check.sh', `${of}mine`)
  const done = await said('update-accept', root, 'check.sh', '--release', whole)
  expect([read(root, 'check.sh'), read(root, 'check.sh.yours'), done.notes.join('\n')]).toEqual([of, `${of}mine`, expect.stringContaining('quality_checks')])
  await said('update-restore', root)
  expect([read(root, 'check.sh'), existsSync(join(root, 'check.sh.yours'))]).toEqual([`${of}mine`, false])
}, 60_000)
