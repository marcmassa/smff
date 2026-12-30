// What the documents of SMFF promise to who uses it: the commands and the files that they name are there, and nothing private is published.
import { expect, test } from 'bun:test'
import { existsSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { ROOT } from './git.js'

const read = (name) => readFileSync(join(ROOT, name), 'utf8')
const files = Bun.spawnSync(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], { cwd: ROOT }).stdout.toString().split('\0').filter((name) => name && existsSync(join(ROOT, name)))
const documents = files.filter((name) => name.endsWith('.md') && !/^(progress|specs|examples|releases)\//.test(name))
/** What each document says that `wrong` finds, as `document: words`. */
const said = (pattern, wrong) => documents.flatMap((name) => [...read(name).matchAll(pattern)].filter((found) => wrong(found[1], name)).map((found) => `${name}: ${found[1]}`))

test('each command that a document names exists', () => {
  // Those of the program, and the one that the entry has by itself.
  const units = read('rs/smff/src/main.rs').match(/const UNITS[^]*?\n\];/)[0], entry = read('.agents/bootstrap.sh')
  const known = new Set([...units.matchAll(/"([a-z-]+)"/g)].map((found) => found[1]))
  for (const [, labels] of entry.matchAll(/^ {4}([a-z|-]+)\)/gm)) for (const label of labels.split('|')) known.add(label)
  if (entry.includes('taken')) known.add('program')
  expect(known.size).toBeGreaterThan(60)
  expect(documents.length).toBeGreaterThan(50)
  // The page of maintenance also calls a version of before, in smff-old.
  expect(said(/(?<!smff-old\/\.agents\/)bootstrap\.sh\s+((?:--)?[a-z][a-z-]*)/g, (name) => !known.has(name))).toEqual([])
  expect(said(/(?<![\w/-])(workflow-[a-z]+(?:-[a-z]+)*)(?![\w.-])/g, (name) => !known.has(name))).toEqual([])
})

test('each file that a document names is there', () => {
  const other = ['.agents/hooks.json', 'docs/previous/', 'specs/FEAT-010-web-foundation/'] // made in a project, or an example
  expect(said(/(?<!!)\[[^\]]+\]\(([^)\s]+)\)/g, (to, name) => !/^([a-z]+:|#)/.test(to) && !existsSync(join(ROOT, dirname(name), to.split('#')[0])))).toEqual([])
  expect(said(/`((?:\.agents|\.githooks|docs|tests|rs|steering|specs)\/[\w./-]+)`/g, (path) => !other.includes(path) && !existsSync(join(ROOT, path)))).toEqual([])
})

test('no file has a path of the computer of a person', () => {
  const path = /[/-]Users[/-]\w[\w.-]*/, home = /(?<![\w}"'])\/home\/\w[\w.-]*\//
  expect(`/${"Users"}/one`).toMatch(path)
  expect(files.filter((name) => path.test(read(name)))).toEqual([])
  expect(files.filter((name) => !name.startsWith('tests/') && home.test(read(name)))).toEqual([])
})
