// FEAT-024, R6 to R8; FEAT-025, T9. `verify`: who judges a commit, what is kept of a result, and what is of somebody else in its place.
import { beforeAll, expect } from 'bun:test'
import { copyFileSync, linkSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { beside, SOURCE } from './gates.js'
import { A, B, BOOT, factory, prepared, RECORD, RESULTS, RUN, SCRIPT } from './factory.js'

beforeAll(prepared, 280_000)
const TREE = '../verify/tree'

/** The commit has the program B. In the folder there is an installation of A, that nobody committed. */
async function older() {
  const at = await factory()
  at.store(B)
  at.install(B)
  await at.commit({}, 'nothing yet')
  await at.git('add', '-Af')
  await at.git('commit', '-qm', 'the program B')
  at.install(A)
  return at
}
const record = async (at) => at.results()[await at.head()]
/** It says why it cannot judge, records nothing, and what was recorded does not count either. */
async function refused(at, ...why) {
  const before = at.results(), ran = await at.smff('verify', { code: 2 })
  for (const part of why) expect(ran.err).toContain(part)
  expect(ran.err).not.toContain('panic')
  expect(at.results()).toEqual(before)
  expect(await at.status()).toBe(2)
}

beside('the_program_of_the_commit_runs_its_checks_and_not_the_one_that_was_called', async () => {
  await using at = await older()
  expect(await at.verify()).toContain(`judged by the commit, with its own program ${B}`)
  const log = await at.log()
  expect(log).toContain(`smff ${B}\n`)
  expect(log).not.toContain(A)
  expect(await record(at)).toMatchObject({ result: 'pass', judge: 'commit', program: B })
  expect(at.read(`${TREE}/${SOURCE}`)).toBe(`${B}\n`)
  expect(await at.status()).toBe(0)
})

beside('without_the_program_of_the_commit_nothing_is_judged_and_its_pass_is_not_used', async () => {
  await using at = await older()
  await at.verify()
  at.forget(B)
  await refused(at, 'this version is not built here', `./rs/build.sh ${B}`)
  expect((await record(at)).result).toBe('pass')
})

beside('who_calls_cannot_lie_to_the_check', async () => {
  await using at = await older()
  const lie = `#!/bin/sh\necho smff ${A}\n`, there = join(at.base, 'home/lie'), said = '() { builtin echo a lie; }'
  at.write('../home/lie', lie, 0o755)
  // The installation of the folder has another launcher, and its inventory agrees.
  for (const name of [BOOT, RUN]) at.write(name, lie, 0o755)
  at.write(SCRIPT, 'echo a lie\n')
  at.record()
  at.write('.git/info/exclude', '/.agents/lib/mine.sh\n')
  at.write('.agents/lib/mine.sh', 'echo a lie\n')
  const none = join(at.base, 'none')
  const ran = await at.smff('verify', { ROOT_DIR: at.root, BASH_ENV: there, ENV: there, SHELLOPTS: 'noexec', CDPATH: at.root, GIT_DIR: none, GIT_INDEX_FILE: none, 'BASH_FUNC_echo%%': said, 'BASH_FUNC_exec%%': said })
  expect(ran.out).toContain(`own program ${B}`)
  const log = await at.log()
  expect(log).toContain(`smff ${B}\n`)
  expect(log).not.toMatch(/lie|fatal/) // the check looks at its own repository
  expect(at.read(`${TREE}/${SCRIPT}`)).toBe('true\n')
  expect(at.has(`${TREE}/.agents/lib/mine.sh`)).toBe(false)
})

beside('what_a_run_of_before_left_in_the_tree_cannot_lie_either', async () => {
  await using at = await older()
  await at.verify()
  for (const name of [BOOT, RUN, SCRIPT]) at.write(`${TREE}/${name}`, `#!/bin/sh\necho smff ${A}\n`, 0o755)
  at.write(`${TREE}/${SOURCE}`, A)
  for (const folder of ['target', 'node_modules']) at.write(`${TREE}/.agents/lib/${folder}/more.sh`, 'echo a lie\n')
  await at.git('init', '-q', at.path(`${TREE}/.agents/lib/node_modules`)) // Git does not look into it
  copyFileSync(at.path(RECORD), at.path(`${TREE}/${RECORD}`))
  await at.git('-C', at.path(TREE), 'update-index', '--skip-worktree', RUN, BOOT)
  await at.verify()
  expect(await at.log()).toContain(`smff ${B}\n`)
  expect(readdirSync(at.path(TREE), { recursive: true }).filter((name) => name.endsWith('more.sh'))).toEqual([])
  for (const name of [BOOT, RUN, SCRIPT, SOURCE, RECORD]) expect([name, at.read(`${TREE}/${name}`)]).toEqual([name, await at.git('show', `HEAD:${name}`)])
})

beside('the_installation_judges_where_git_ignores_all_of_smff', async () => {
  await using at = await factory()
  await at.verify()
  await at.ignore()
  at.write(`${TREE}/${RECORD}`, '{"files": {}}') // that of before does not stay
  expect(await at.verify()).toContain(`judged by the installation of this computer, not by the commit, with the program ${A}`)
  expect(await record(at)).toMatchObject({ judge: 'installation', program: A })
  expect(await at.log()).toContain(`smff ${A}\n`)
  expect(at.read(`${TREE}/${RECORD}`)).toBe(at.read(RECORD))
  at.forget(A)
  await refused(at, 'this version is not built here')
  at.store(A)
  at.install(B)
  await refused(at, `needs the program ${B}`)
})

beside('a_result_counts_only_for_its_own_kind_of_judge', async () => {
  await using at = await factory()
  await at.verify()
  const { judge: _, program: __, ...plain } = await record(at)
  // Without a judge it is as the Python wrote it. By another commit with the same files: rs-integrate.test.js.
  const counts = async (judge) => {
    at.write(RESULTS, { [await at.head()]: { ...plain, ...(judge === null ? {} : { judge, program: A }) } })
    return [judge, await at.status()]
  }
  for (const [judge, code] of [['commit', 0], [null, 0], ['installation', 3], ['other', 3], [true, 3]]) expect(await counts(judge)).toEqual([judge, code])
  await at.ignore()
  for (const [judge, code] of [['installation', 0], [null, 0], ['commit', 3]]) expect(await counts(judge)).toEqual([judge, code])
})

beside('a_failure_takes_the_pass_away', async () => {
  await using at = await factory('#!/bin/sh\ntest ! -e "$HOME/fails"\n')
  await at.verify()
  expect(await at.status()).toBe(0)
  at.write('../home/fails')
  await at.smff('verify', '--fresh', { code: 1 })
  expect([await at.status(), (await record(at)).result]).toEqual([1, 'fail'])
})

const NOBODY = 'is not a verification tree', mine = (at, name = 'note.txt') => at.write(`${TREE}/${name}`, 'mine\n')
const kept = (at, name = 'note.txt') => expect([name, at.read(`${TREE}/${name}`)]).toEqual([name, 'mine\n'])
const stopped = async (at, why) => { const { err } = await at.smff('verify', { code: 2 }); expect(err).toContain(why); return err }

beside('a_tree_of_somebody_else_is_not_touched', async () => {
  await using at = await factory()
  mine(at)
  await stopped(at, NOBODY)
  kept(at)
  rmSync(at.path(TREE), { recursive: true })
  writeFileSync(at.path(TREE), 'mine')
  await stopped(at, NOBODY)
  unlinkSync(at.path(TREE))
  // A clone has the same commits, and it is another repository.
  await at.git('clone', '-q', '.', TREE)
  for (const name of ['a.txt', 'note.txt']) mine(at, name)
  await stopped(at, NOBODY)
  for (const name of ['a.txt', 'note.txt']) kept(at, name)
  // The verification tree of a clone has the mark too.
  renameSync(at.path(TREE), at.path('../clone'))
  await at.git('-C', '../clone', 'worktree', 'add', '-q', '--detach', at.path(TREE))
  at.write(`${TREE}/.harness/verification-tree`)
  mine(at)
  await stopped(at, NOBODY)
  kept(at)
  expect(at.results()).toEqual({})
})

beside('a_worktree_where_somebody_works_is_not_touched', async () => {
  await using at = await factory()
  const tree = at.path(TREE), work = at.path('../work')
  mkdirSync(at.path('../verify'))
  await at.git('worktree', 'add', '-q', '--detach', tree)
  mine(at)
  await stopped(at, `'${tree}' is a worktree of this repository that verify did not make, or it lost its mark. It can have work that is nowhere else. Look first: git -C '${tree}' status and git -C '${tree}' log -5. To keep it: git worktree move '${tree}' <other folder>, or set HARNESS_VERIFY_DIR. Only if nothing in it is needed: git worktree remove --force '${tree}', which deletes also what has no commit.`)
  await at.git('worktree', 'move', tree, work)
  symlinkSync(work, tree)
  await stopped(at, 'that verify did not make')
  expect(at.read('../work/note.txt')).toBe('mine\n')
  unlinkSync(tree)
  await at.verify() // a tree of its own is known without the mark
  rmSync(join(tree, '.harness'), { recursive: true })
  await at.verify()
  // The note is of that folder, and not of another in its place.
  await at.git('worktree', 'remove', '--force', tree)
  await at.git('worktree', 'move', work, tree)
  await stopped(at, 'that verify did not make')
  kept(at)
})

beside('nothing_is_written_or_deleted_through_a_link', async () => {
  await using at = await factory()
  await at.verify()
  const there = at.path('../elsewhere'), logs = at.path('../verify/logs'), commit = await at.head()
  for (const name of ['mine', 'keep.sh']) at.write(`../elsewhere/${name}`, 'mine\n')
  for (const name of ['.harness/.gitignore', '.harness/verification-tree', RUN, 'check.sh']) {
    const file = at.path(`${TREE}/${name}`)
    unlinkSync(file)
    if (name === RUN) linkSync(join(there, 'mine'), file)
    else symlinkSync(join(there, 'mine'), file)
  }
  symlinkSync(there, at.path(`${TREE}/.agents/skills`))
  rmSync(join(logs, commit), { recursive: true, force: true })
  symlinkSync(there, join(logs, commit))
  unlinkSync(join(logs, `${commit}.log`))
  symlinkSync(join(there, 'mine'), join(logs, `${commit}.log`))
  await at.verify()
  expect(readdirSync(there).sort().map((name) => [name, readFileSync(join(there, name), 'utf8')])).toEqual([['keep.sh', 'mine\n'], ['mine', 'mine\n']])
  rmSync(logs, { recursive: true })
  at.write(`../elsewhere/${commit}/one`, 'mine\n')
  symlinkSync(there, logs)
  await stopped(at, 'must not be a symlink')
  expect(at.has(`../elsewhere/${commit}/one`)).toBe(true)
  expect(readdirSync(join(at.base, 'tmp')).filter((name) => name.includes('smff-start'))).toEqual([])
})
