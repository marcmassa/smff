// The store of the program and its launcher, `.agents/program/run.sh`: what is not whole, private and of the version that a project asks
// for never runs.
import { expect } from 'bun:test'
import { chmodSync, cpSync, mkdirSync, readFileSync, renameSync, rmSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { beside } from './gates.js'
import { ASKS, INVENTORY, MAC, ONE, OTHER, person, put, quoted, RUN, script, TARGET } from './program.js'

beside('a program with another digest is not run, and the right one is', async () => {
  await using at = person()
  const root = at.project(ONE), program = at.standIn(ONE), whole = readFileSync(program)
  expect(await at.launch(root)).toMatchObject({ out: `smff ${ONE}\n`, err: '' })
  writeFileSync(program, `#!/bin/sh\ntouch ${quoted(at.mark)}\n`)
  await at.run([program])
  expect(at.ran()).toBe(true)
  await at.refused(root, `delete ${program}, which was changed`)
  writeFileSync(program, whole)
  await at.refused(at.project(OTHER, 'other'), 'this version is not built here')
  const tools = join(at.base, 'broken')
  for (const name of ['sha256sum', 'openssl', 'shasum']) script(join(tools, name), 'echo no digest')
  await at.refused(root, 'cannot trust or read', { PATH: `${tools}:${at.env.PATH}` })
  rmSync(program)
  await at.refused(root, 'is missing')
})

beside('a receipt that is of another or names a path runs nothing, and no link in the store is followed', async () => {
  await using at = person()
  const root = at.project(ONE), program = at.standIn(ONE), receipt = at.receipt(ONE), name = program.split('/').at(-1)
  at.standIn(OTHER)
  const planted = script(join(at.base, 'data/planted'), `touch ${quoted(at.mark)}`)
  for (const lines of [readFileSync(at.receipt(OTHER), 'utf8').trim().split('\n'), [ONE, 'other-system', name], [ONE, TARGET, '../planted'], [ONE, TARGET, planted], [ONE, TARGET, ''], []]) {
    writeFileSync(receipt, lines.map((line) => `${line}\n`).join(''))
    await at.refused(root, 'which is not its receipt')
  }
  at.standIn(ONE)
  const away = join(at.base, 'away')
  for (const [path, why] of [[program, 'cannot trust or read'], [at.receipt(ONE), 'not its receipt'], [at.store, 'is not a folder']]) {
    renameSync(path, away)
    symlinkSync(away, path)
    await at.refused(root, why)
    rmSync(path)
    renameSync(away, path)
  }
  await at.launch(root)
})

beside('a store that others can change, or that the project has inside, is not used', async () => {
  await using at = person()
  const root = at.project(ONE), program = at.standIn(ONE), data = join(at.base, 'data')
  for (const [path, own, ...modes] of [[at.store, 0o700, 0o750, 0o704, 0o777], [data, 0o755, 0o775, 0o757]]) {
    for (const mode of modes) {
      chmodSync(path, mode)
      await at.refused(root, 'others can use or change')
    }
    chmodSync(path, own)
  }
  for (const path of MAC ? [data, at.store, program, at.receipt(ONE)] : []) {
    await at.run(['/bin/chmod', '+a', 'group:everyone allow write', path])
    await at.refused(root, 'others can use or change')
    await at.run(['/bin/chmod', '-N', path])
  }
  const open = join(at.base, 'open')
  mkdirSync(open)
  chmodSync(open, 0o777)
  symlinkSync(data, join(open, 'link'))
  await at.refused(root, 'others can use or change', { SMFF_PROGRAMS: join(open, 'link/programs') })
  cpSync(at.store, join(root, 'store'), { recursive: true })
  chmodSync(join(root, 'store'), 0o700)
  symlinkSync(root, join(at.base, 'link'))
  symlinkSync(join(root, 'store'), join(at.base, 'last'))
  for (const [place, why] of [[join(root, 'store'), 'is inside'], [`${at.base}/link/store`, 'is inside'], [`${at.base}/home/../project/store/`, 'is inside'], [`${at.base}/last`, 'is not a folder'], ['store', 'absolute path']]) {
    await at.refused(root, why, { SMFF_PROGRAMS: place })
  }
  await at.launch(root)
})

beside('a project runs no launcher, request or rs/ that SMFF did not install in it', async () => {
  await using at = person()
  const root = at.project(ONE), planted = `touch ${quoted(at.mark)}\n`
  at.standIn(ONE)
  for (const name of ['build.sh', 'source.sh']) script(join(root, 'rs', name), planted)
  put(join(root, 'rs/Cargo.toml'), '[workspace]\n')
  put(join(root, 'rs/inputs'), '')
  expect((await at.program(root, '--version')).out).toBe(`smff ${ONE}\n`)
  for (const [name, text] of [[RUN, planted + readFileSync(join(root, RUN), 'utf8')], [ASKS, `${OTHER}\n`], [ASKS, '../planted\n'], [INVENTORY, '{}']]) {
    const path = join(root, name), whole = readFileSync(path)
    for (const change of [() => writeFileSync(path, text), () => rmSync(path)]) {
      change()
      const { out, err } = await at.program(root, '--version', { code: 2 })
      expect([out, err, at.ran()]).toEqual(['', expect.stringContaining('is not the one that SMFF installed'), false])
      writeFileSync(path, whole)
    }
  }
  writeFileSync(join(root, ASKS), '../planted\n')
  await at.refused(root, 'has no source digest')
})
