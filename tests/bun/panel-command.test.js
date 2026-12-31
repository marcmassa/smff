// `panel.command`: one gesture starts the panel and opens the browser, and the key of the page is in no command that others can see.
import { expect, test } from 'bun:test'
import { chmodSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const place = (bootstrap) => {
  const root = mkdtempSync(join(tmpdir(), 'panel command '))
  const put = (name, text) => { mkdirSync(join(root, name, '..'), { recursive: true }); writeFileSync(join(root, name), `#!/usr/bin/env bash\n${text}\n`); chmodSync(join(root, name), 0o755) }
  copyFileSync(join(import.meta.dir, '../../panel.command'), join(root, 'panel.command'))
  put('.agents/bootstrap.sh', bootstrap)
  put('rs/build.sh', 'echo built >> built')
  put('tools/cargo', '')
  put('tools/open', 'echo "$*" > opened; cp "$1" page')
  const run = (...words) => Bun.spawnSync([join(root, 'panel.command'), ...words], { cwd: '/', env: { ...process.env, PATH: `${join(root, 'tools')}:${process.env.PATH}` } })
  const read = (name) => existsSync(join(root, name)) ? readFileSync(join(root, name), 'utf8') : null
  return { root, run, read, end: () => rmSync(root, { recursive: true, force: true }) }
}

test('it starts the panel, opens the browser with its key out of sight, and leaves nothing behind', () => {
  const { run, read, end } = place('[ "$2" = --help ] && exit; echo "$*" > asked; echo "panel: http://127.0.0.1:4747/#KEY"')
  const ran = run('--port', '5000')
  expect([ran.exitCode, read('asked'), read('built')]).toEqual([0, 'panel --port 5000\n', null])
  expect(ran.stdout.toString()).toContain('http://127.0.0.1:4747/#KEY')
  expect(read('page')).toContain('url=http://127.0.0.1:4747/#KEY"')
  expect(read('opened')).not.toContain('KEY')
  expect(existsSync(read('opened').trim())).toBe(false)
  end()
})

test('a version that is not built is built first, and only then', () => {
  const { run, read, end } = place('[ -e built ] || { echo "No program was run. Build it: ./rs/build.sh" >&2; exit 2; }')
  expect([run().exitCode, run().exitCode, read('built')]).toEqual([0, 0, 'built\n'])
  end()
})
