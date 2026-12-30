// What the next steps of `changes` would lose, or let in without a yes: the printed commands are run as they are (R5, R10, R11, R13).
import { chmodSync, existsSync, mkdirSync, readdirSync, rmSync, rmdirSync, writeFileSync } from 'node:fs'
import { FEATURES, PROOF, after, bytes, each, has, join, lacks, lines, same, split, text, yes } from './changes.js'
import { onSteps } from './changes-work.js'

const SERVER = 'refs/remotes/origin/main'

function in_the_way(at, ...given) {
  const [names, { name = 'total', place = at.shop }] = split(given)
  const said = at.changes(name)
  has(said, `IN THE WAY, not saved in ${place || at.shop} and also in the merge: ${each(names).join(', ')}.\n`)
  return said
}

onSteps('r11_a_file_in_the_place_of_a_folder_that_git_ignores', (at) => {
  at.branch('feat/total', { dir: 'a file\n' })
  at.write('.gitignore', '.env\n.harness/\n__pycache__/\nother/\n')
  at.write('dir/.env', 'KEY=1\n')
  at.write('other/x', 'x\n')
  at.save()
  const said = in_the_way(at, 'dir', 'dir/.env')
  has(at.do(said, ' integrate ', { ok: false }), 'nothing was checked: main cannot move')
  same(text(join(at.shop, 'dir/.env')), 'KEY=1\n')
  rmSync(join(at.shop, 'dir/.env'))
  rmdirSync(join(at.shop, 'dir'))
  lacks(at.changes('total'), 'IN THE WAY')
})

// The change was made on it: its difference does not have what came from there, and the merge writes it.
onSteps('r11_what_only_the_main_line_of_the_server_has_enters_too', (at) => {
  at.git('switch', '-q', '-c', 'there')
  at.write('build/picture.bin', bytes('\0\u0001'))
  at.git('add', '-f', 'build/picture.bin')
  const there = at.save()
  at.git('switch', '-q', 'main')
  at.git('update-ref', SERVER, there)
  at.branch('feat/total', { 'a.txt': 'mine\n' }, 'there')
  at.git('branch', '-q', '-D', 'there')
  at.write('build/picture.bin', 'of the person\n')
  const said = in_the_way(at, 'build/picture.bin')
  has(said, 'changes: 1 file')
  has(said, 'NOT TEXT, and it enters with the others: build/picture.bin (2 bytes).')
})

onSteps('r11_a_file_that_the_main_line_renamed', (at) => {
  at.branch('feat/total', { 'a.txt': 'one\ntwo\nthree\nmine\n' })
  at.git('mv', 'a.txt', 'z.txt')
  at.save()
  at.write('a.txt', 'another with the old name\n')
  lacks(at.changes('total'), 'IN THE WAY')
  at.write('z.txt', 'one\ntwo\nthree\nfour\nof the person\n')
  in_the_way(at, 'z.txt')
})

onSteps('r11_what_is_only_prepared_or_was_not_looked_at_is_in_the_way', (at) => {
  const commit = at.branch('feat/total', { 'b.txt': 'mine\n', 'in/file.txt': 'mine\n' })
  at.write('b.txt', 'prepared\n')
  at.git('add', 'b.txt')
  at.write('b.txt', 'other\n') // as in the last commit
  in_the_way(at, 'b.txt')
  at.git('reset', '-q')
  at.sh(['git', 'init', '-q', join(at.shop, 'in')])
  at.write('in/x', 'x\n')
  in_the_way(at, 'in')
  has(at.changes('total'), `integrate ${commit}`)
})

// No option of Git protects what it ignores in a merge that is no fast-forward.
onSteps('r11_by_hand_nothing_is_merged_over_a_file', (at) => {
  at.git('rm', '-q', 'docs/factory.md')
  at.save()
  at.git('switch', '-q', '-c', 'feat/total')
  at.write('.env', 'KEY=0\n')
  at.git('add', '-f', '.env')
  const commit = at.save()
  at.git('switch', '-q', 'main')
  at.write('.env', 'KEY=1\n')
  for (const folder of ['main', 'other']) {
    // with the folder of the main line, and without one
    if (folder === 'other') {
      at.git('switch', '-q', '-c', folder)
    }
    const said = in_the_way(at, '.env')
    has(said, 'is given once nothing is in the way')
    lacks(said, 'merge --no-ff')
  }
  rmSync(join(at.shop, '.env'))
  at.do(at.changes('total'), 'merge --no-ff')
  same(at.commit('main^2'), commit)
})

// Neither the change of branch nor the merge that it gives.
onSteps('r11_a_conflict_does_not_write_over_a_file', (at) => {
  at.git('switch', '-q', '-c', 'feat/total')
  at.write('.env', 'KEY=0\n')
  at.write('a.txt', 'mine\n')
  at.git('add', '-f', '.env')
  at.save()
  at.git('switch', '-q', 'main')
  at.write('a.txt', 'theirs\n')
  at.save()
  let said = at.changes('total')
  at.write('.env', 'KEY=1\n') // after it was looked at
  at.do(said, ' merge ', { ok: false })
  same(text(join(at.shop, '.env')), 'KEY=1\n')
  same(at.git('branch', '--show-current').trim(), 'main')
  said = in_the_way(at, '.env')
  has(said, 'it cannot enter main with its conflict in a.txt')
  lacks(said, ' merge refs/')
  // In the folder of the change, what the main line brings.
  at.git('add', '-f', '.env')
  at.save()
  at.work = join(at.root, 'work')
  at.git('worktree', 'add', '-q', '-b', 'feat/other', at.work, at.first)
  at.write('.git/info/exclude', '.env\n')
  at.write('.env', 'KEY=2\n', at.work)
  at.write('a.txt', 'mine\n', at.work)
  at.save({ cwd: at.work })
  lacks(in_the_way(at, '.env', { name: 'other', place: at.work }), ' merge refs/')
})

onSteps('r13_the_way_back_to_the_main_line_does_not_write_over_a_file', (at) => {
  at.write('.env', 'KEY=0\n')
  at.git('add', '-f', '.env')
  at.save()
  at.git('switch', '-q', '-c', 'feat/late', 'main~1')
  at.write('.env', 'KEY=1\n')
  at.git('sparse-checkout', 'set', '--no-cone', '/*', '!/docs/factory.md') // there no option of Git protects it
  lacks(in_the_way(at, '.env', { name: 'late' }), 'To go on in the main line')
  rmSync(join(at.shop, '.env'))
  const [line] = lines(at.changes('late')).filter((line) => line.startsWith('To go on in the main line: '))
  // One that comes after the command was given.
  at.git('sparse-checkout', 'disable')
  at.write('.gitignore', '.env\n')
  at.write('.env', 'KEY=1\n')
  yes(at.sh(['sh', '-c', after(line, ': ')], { cwd: at.root, ok: false }).code !== 0)
  same(text(join(at.shop, '.env')), 'KEY=1\n')
  for (const name of ['.env', '.gitignore']) rmSync(join(at.shop, name))
  at.sh(['sh', '-c', after(line, ': ')], { cwd: at.root })
  same(text(join(at.shop, '.env')), 'KEY=0\n')
})

// Nor after it was looked at.
onSteps('r11_what_the_server_has_does_not_write_over_a_file', (at) => {
  at.write('.env', 'KEY=0\n')
  at.git('add', '-f', '.env')
  at.git('update-ref', SERVER, at.save())
  at.git('reset', '-q', '--hard', 'HEAD~1')
  let said = at.changes()
  at.write('.env', 'KEY=1\n')
  at.do(said, 'merge --ff-only', { ok: false })
  same(text(join(at.shop, '.env')), 'KEY=1\n')
  at.git('sparse-checkout', 'set', '--no-cone', '/*', '!/docs/factory.md')
  said = at.changes()
  has(said, 'is ahead of the one of here.\nIN THE WAY, not saved in')
  lacks(said, 'merge --ff-only')
})

// The folder where the merge runs cannot be read.
onSteps('r11_what_is_not_known_is_not_clear', (at) => {
  at.git('rm', '-q', 'docs/factory.md')
  at.save()
  at.branch('feat/total', { 'dir/x': 'mine\n' })
  const shut = join(at.shop, 'dir')
  mkdirSync(shut)
  writeFileSync(join(shut, 'mine'), 'mine\n')
  chmodSync(shut, 0)
  const said = at.changes('total')
  has(said, `Nobody knows what a merge would lose in ${at.shop}: `)
  lacks(said, ' merge --no-ff')
})

// Git refuses such a merge, and first it puts back the files that it was told not to look at.
onSteps('r11_by_hand_nothing_is_merged_over_what_is_prepared', (at) => {
  at.git('rm', '-q', 'docs/factory.md')
  at.write('kept.txt', 'one\n')
  at.save()
  at.branch('feat/total', { 'a.txt': 'mine\n' })
  at.git('update-index', '--assume-unchanged', 'kept.txt')
  at.write('kept.txt', 'of the person\n')
  at.write('new.txt', 'x\n')
  const said = at.changes('total')
  at.git('add', 'new.txt')
  has(at.do(said, ' merge --no-ff', { ok: false }), 'new.txt')
  same(text(join(at.shop, 'kept.txt')), 'of the person\n')
  at.git('reset', '-q')
  at.do(said, ' merge --no-ff')
  same(text(join(at.shop, 'kept.txt')), 'of the person\n')
})

// It is clean, in no branch and in the main line, and Git keeps apart what the person had.
onSteps('r13_a_folder_with_a_rebase_half_done_stays', (at) => {
  done(at)
  at.write('a.txt', 'of the person\n', at.work)
  at.sh(['git', '-C', at.work, 'rebase', '-q', '-i', '--autostash', 'main'], { env: { ...at.env, GIT_SEQUENCE_EDITOR: 'echo break >' } })
  same(at.status(at.work), [])
  const said = at.changes(at.work)
  has(said, `Its folder stays: a rebase is half done in ${at.work}`)
  lacks(said, 'worktree remove')
})

onSteps('r13_a_folder_with_another_in_it_by_other_capitals_stays', (at) => {
  done(at)
  const inner = join(at.root, 'WORK/build/inner')
  if (!existsSync(join(at.root, 'WORK'))) {
    console.log(`SKIPPED: here WORK is another folder`)
    return
  }
  at.git('worktree', 'add', '-q', '--orphan', '-b', 'new', inner)
  // Git writes the name of the disk: the file where it keeps it can have another, as after the folder got other capitals.
  const [place] = readdirSync(join(at.shop, '.git/worktrees')).map((name) => join(at.shop, '.git/worktrees', name, 'gitdir')).filter((place) => text(place).includes('inner'))
  writeFileSync(place, `${inner}/.git\n`)
  at.write('notes.txt', 'x\n', inner)
  lacks(at.changes('total'), 'worktree remove')
})

// Its last commit is in the main line, and its work is not.
onSteps('r2_a_new_branch_with_work_that_nobody_saved', (at) => {
  at.work = at.tree('work', 'feat/total')
  at.write('a.txt', 'mine\n', at.work)
  has(at.changes('total'), 'conflicts: not known of what is not saved, its last commit is in main\n')
})

/** A change that is in the main line, with its folder. */
function done(at) {
  at.work = at.tree('work', 'feat/total')
  at.write('a.txt', 'mine\n', at.work)
  at.write('progress/changes/said.jsonl', '{}\n', at.work)
  at.save({ cwd: at.work })
  at.git('merge', '-q', '--no-ff', '-m', 'in', 'feat/total')
  const said = at.changes('total')
  has(said, 'worktree remove')
  return said
}

// `git worktree remove` believes `git status`, which can be told to say nothing.
onSteps('r13_a_folder_with_remarks_that_nobody_saved_stays', (at) => {
  const was = done(at)
  at.git('config', 'status.showUntrackedFiles', 'no')
  const draft = at.write('progress/changes/draft', 'the only copy\n', at.work)
  const [last] = lines(was).filter((line) => line.includes('worktree remove'))
  at.sh(['sh', '-c', after(last, ': ')], { cwd: at.root, ok: false })
  yes(existsSync(draft))
  for (const more of [[], ['--diff']]) {
    const said = at.changes('total', ...more)
    has(said, 'has remarks that nobody saved. Save them or take them away before it goes: progress/changes/draft')
    lacks(said, 'worktree remove')
  }
  rmSync(draft)
  at.git('update-index', '--assume-unchanged', 'progress/changes/said.jsonl', { cwd: at.work })
  at.write('progress/changes/said.jsonl', '{"a": 1}\n', at.work)
  lacks(at.changes('total'), 'worktree remove')
})

onSteps('r13_a_folder_with_another_of_the_project_in_it_stays', (at) => {
  done(at)
  const inner = join(at.work, 'build/inner')
  at.git('worktree', 'add', '-q', '--orphan', '-b', 'new', inner)
  at.write('notes.txt', 'x\n', inner)
  const said = at.changes('total')
  has(said, `Its folder cannot go: ${inner}, another one of the project, is in it.`)
  lacks(said, 'worktree remove')
})

onSteps('r13_commits_without_a_branch_do_not_go_with_their_folder', (at) => {
  at.work = join(at.root, 'loose')
  at.git('worktree', 'add', '-q', '--detach', at.work)
  at.write('a.txt', 'mine\n', at.work)
  const commit = at.save({ cwd: at.work })
  at.git('merge', '-q', '--squash', commit)
  at.save('squashed')
  const said = at.changes(at.work)
  lacks(said, 'worktree remove')
  const [line] = lines(said).filter((line) => line.includes('its commits would be lost with its folder'))
  at.sh(['sh', '-c', after(line, 'keep them: ').replaceAll('<name>', 'kept')], { cwd: at.root })
  same(at.commit('feat/kept'), commit)
  has(at.changes('kept'), 'worktree remove')
})

onSteps('r11_what_git_replace_gives_is_not_what_was_shown', (at) => {
  const commit = at.branch('feat/total', { 'a.txt': 'mine\n' })
  const other = at.branch('other', { 'a.txt': 'nobody saw it\n' })
  at.git('replace', commit, other)
  const said = at.changes('total')
  has(said, 'NEXT: `git replace` gives something here another content')
  for (const word of ['integrate', 'workflow-review', ' merge ']) {
    lacks(said.split('NEXT')[1].replaceAll('a merge would', ''), word)
  }
  at.git('replace', '-d', commit)
  has(at.changes('total'), `integrate ${commit}`)
})

onSteps('r11_two_records_that_do_not_say_the_same', (at) => {
  at.branch('feat/total', { 'a.txt': 'mine\n' })
  at.review(at.commit('feat/total'))
  at.save()
  at.git('switch', '-q', 'feat/total')
  at.git('merge', '-q', '--no-edit', 'main')
  has(at.changes('total'), 'lets this version in')
  at.review(at.commit(), { decision: 'changes_requested' })
  at.save()
  at.git('switch', '-q', 'main')
  at.review(at.commit('feat/total'))
  has(at.changes('total'), 'nobody has approved this version of the feature F-1')
  // Also the other way round.
  at.git('checkout', '-q', '--', 'progress')
  at.git('switch', '-q', 'feat/total')
  at.review(at.commit())
  at.save()
  at.git('switch', '-q', 'main')
  at.review(at.commit('feat/total'), { decision: 'changes_requested' })
  has(at.changes('total'), 'nobody has approved this version of the feature F-1')
})

onSteps('r11_another_feature_with_the_same_name', (at) => {
  const commit = at.branch('feat/total', { 'a.txt': 'mine\n' })
  at.git('switch', '-q', 'feat/total')
  at.review(commit)
  at.write('feature_list.json', JSON.stringify({ features: [{ ...FEATURES.features[0], id: 'F-9' }] }))
  at.write(PROOF, text(join(at.shop, PROOF)).replaceAll('F-1', 'F-9'))
  at.save()
  at.git('switch', '-q', 'main')
  const said = at.changes('total')
  has(said, 'nobody knows whether it was reviewed: total is the feature F-1 in the main line, and F-9 in the change')
  lacks(said, 'lets this version in')
})
