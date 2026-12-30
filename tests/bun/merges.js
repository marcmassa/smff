// A made project with branches to receive, for the tests of `integrate`.
import { readFileSync } from 'node:fs'
import { expect } from 'bun:test'
import { A, CHECK, factory, program, RECORD, RESULTS } from './factory.js'

export const WAITING = '../verify/integrate-queue.json', KEPT = '.git/smff/checks.json', EVENTS = '.git/smff/activity.jsonl'
export const git = Bun.which('git')

export async function merges(check = CHECK) {
  const at = await factory(check)
  return Object.assign(at, {
    /** A branch from the main line with these files, and `check` as its checks: its commit. */
    async topic(name = 'topic', files = { [name]: 'theirs' }, check) {
      await at.git('switch', '-qc', name, 'main')
      if (check) {
        at.write('check.sh', check, 0o755)
        at.record()
      }
      const tip = await at.commit({ ...files, ...(check ? { 'check.sh': check, [RECORD]: readFileSync(at.path(RECORD), 'utf8') } : {}) }, name)
      await at.git('switch', '-q', 'main')
      return tip
    },
    /** What it says, both outputs. One that cannot be known, 2, says why on the second, and the others write nothing there. */
    async integrate(...words) {
      const { code = 0, ...more } = typeof words.at(-1) === 'object' ? words.pop() : {}
      const ran = await at.smff('integrate', ...words, { code, ...more })
      if (code !== 2) expect(ran.err).toBe('')
      else if (!words.includes('--drain')) expect(ran.err).toContain('[FAIL] integrate:')
      return ran.out + ran.err
    },
    /** The passes of `tip`: that of its verification and that of a whole run, with what is given instead. */
    async passes(tip, { verified = {}, full = {}, by = tip } = {}) {
      await at.git('switch', '-q', '--detach', tip)
      const began = (await at.run([program, 'proof-run', 'begin', '.'])).out.trim()
      await at.run([program, 'proof-run', 'end', '.', began, '0', '--full'])
      await at.git('switch', '-q', 'main')
      const [[code, run]] = Object.entries(at.json(KEPT))
      const row = { result: 'pass', exit: 0, tree: await at.head(`${tip}^{tree}`), judge: run.judge, program: A, ...verified }
      at.write(RESULTS, { [by]: row })
      at.write(KEPT, { [code]: { ...run, ...full } })
    },
    /** The main line is the merge of `tip` on `old`, and its files are those. */
    async merged(tip, old = at.first) {
      expect((await at.git('show', '-s', '--format=%P', 'main')).trim().split(' ')).toEqual([old, tip])
      expect(await at.git('status', '--porcelain', '-uno')).toBe('')
    },
    subjects: async (n) => (await at.git('log', `-${n}`, '--first-parent', '--format=%s', 'main')).trim().split('\n'),
    waits: (...names) => at.write(WAITING, names.map((branch) => ({ branch, message: null }))),
    waiting: () => at.json(WAITING).map((one) => one.branch),
    events: (event) => (at.has(EVENTS) ? at.read(EVENTS) : '').split('\n').filter(Boolean).map((row) => JSON.parse(row)).filter((row) => !event || row.event === event),
    /** Where Git is asked for `words`, the lines of `work` run first: a point inside the program that it cannot jump. */
    asked: (words, work) => at.write('../tools/git', `#!/bin/sh\ncase " $* " in ${words})\n${work}\n;; esac\nexec '${git}' "$@"\n`, 0o755),
    unasked: () => at.write('../tools/git', `#!/bin/sh\nexec '${git}' "$@"\n`, 0o755),
  })
}
