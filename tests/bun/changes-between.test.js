// What comes between the look and the commit of `changes --save`, and what runs in it (R8, R9, R10).
import { existsSync, rmSync, writeFileSync } from 'node:fs'
import { each, found, has, join, lacks, no, quoted, same, set, text, within, yes } from './changes.js'
import { onWork } from './changes-work.js'

const THEIRS = '(for name in $(env | sed -n \'s/^\\(GIT_[A-Z_]*\\)=.*/\\1/p\'); do unset "$name"; done; cd \'{work}\' && {more}\nprintf \'theirs\\n\' >theirs.txt && "$real" add theirs.txt && "$real" -c core.hooksPath=/dev/null commit -q -m theirs -- theirs.txt) >&2'
const QUIET = '(for name in $(env | sed -n \'s/^\\(GIT_[A-Z_]*\\)=.*/\\1/p\'); do unset "$name"; done; cd \'{work}\'\nexport GIT_INDEX_FILE=\'{work}/../theirs\' && "$real" read-tree HEAD && {change}\n"$real" update-ref HEAD "$("$real" commit-tree "$("$real" write-tree)" -p HEAD -m theirs)") >&2'
const NEW = 'printf \'theirs\\n\' >theirs.txt && "$real" add theirs.txt &&'

function theirs(at, more = '') {
  return THEIRS.replaceAll('{work}', at.work).replace('{more}', () => more)
}

function quiet(at, change = NEW) {
  return QUIET.replaceAll('{work}', at.work).replace('{change}', () => change)
}

function last(at) {
  return at.git('log', '-1', '--format=%s', { cwd: at.work }).trim()
}

// One that comes before the folder is compared, and one while the index of the commit is made.
onWork('r8_a_commit_of_another_is_not_undone', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  for (const when of ['*"ls-files --others --exclude-standard"*', '*"update-index --add"*']) {
    within(when, () => {
      const tree = at.told()
      // The second one is of the index that has objects in the project, and not that of the look.
      const then = (when.includes('ls-files')) ? theirs(at) : `[ -z "$GIT_OBJECT_DIRECTORY" ] && ${theirs(at)} || rmdir "${at.root}/once"`
      const said = at.keep(tree, { code: 3, env: at.fake(when, then) })
      has(said, 'its last commit is another now, so nothing was saved. Look at it again')
      same([last(at), at.files()], ['theirs', ['theirs.txt']])
      no(existsSync(join(at.own(), 'smff-index')))
      same(at.status(), [' M a.txt'])
      at.git('reset', '-q', '--hard', 'HEAD^', { cwd: at.work })
      at.write('a.txt', 'mine\n', at.work)
    })
  }
})

onWork('r8_one_that_comes_in_the_last_moment_is_named_as_undone', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  const said = at.keep(at.told(), { code: 3, env: at.fake('*" commit -q "*', quiet(at)) })
  has(said, 'it does not come right after the commit that was shown, and undoes what the one before it has in theirs.txt.')
  same(at.files(), ['a.txt', 'theirs.txt'])
  same(text(join(at.work, 'theirs.txt')), 'theirs\n')
})

onWork('r8_ours_fails_and_another_made_a_commit', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  at.hook('pre-commit', ('real=git\n' + quiet(at)) + '\nexit 1\n')
  has(at.keep(at.told(), { code: 1 }), 'nothing was saved')
  same(last(at), 'theirs')
  no(existsSync(join(at.own(), 'smff-index')))
  no(existsSync(join(at.own(), 'index.lock')))
  same(at.status(), [' M a.txt', 'D  theirs.txt', '?? theirs.txt'])
})

onWork('r8_no_other_git_works_in_the_folder_until_the_commit_is_made', (at) => {
  let other
  // One that goes to another branch would take the commit there, and one that commits would be undone.
  at.git('branch', 'other', at.branch('there', { 'b.txt': 'x\n' }))
  for (let other of ['"$real" switch -q other', theirs(at).slice(0, -' >&2'.length)]) {
    within(other, () => {
      at.write('a.txt', other + '\n', at.work)
      const tree = at.told()
      // In a shell of its own: what a Git of ours gives to its programs is not in it.
      other = `env -u GIT_INDEX_FILE -u GIT_OBJECT_DIRECTORY real="$real" sh -c 'cd "$1"; '${quoted(other)} - '${at.work}' 2>'${at.root}/heard'`
      at.keep(tree, { env: at.fake('*" commit -q "*', other) })
      has(text(join(at.root, 'heard')), 'index.lock')
      same([last(at), at.files('feat/total')], ['Sums', ['a.txt']])
      same(at.git('branch', '--show-current', { cwd: at.work }).trim(), 'feat/total')
      no(existsSync(join(at.own(), 'index.lock')))
      rmSync(join(at.work, 'theirs.txt'), { force: true })
    })
  }
})

// Git goes to it without a lock.
onWork('r8_a_branch_at_the_same_commit_gets_the_commit_and_it_is_said', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  for (const [more, name] of [['-c other', 'refs/heads/other'], ['--detach', 'no branch']]) {
    within(more, () => {
      const said = at.keep(at.told(), { code: 3, env: at.fake('*" commit -q "*', `"$real" -C '${at.work}' switch -q ${more}`) })
      has(said, `it is in ${name}, where its folder went meanwhile`)
      same(at.commit('feat/total'), at.first)
      at.git('switch', '-q', 'feat/total', { cwd: at.work })
      at.write('a.txt', 'mine\n', at.work)
    })
  }
})

// It is at the same commit: only its name says that it is another.
onWork('r8_a_branch_that_comes_before_the_lock_gets_nothing', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  const other = `[ -z "$GIT_OBJECT_DIRECTORY" ] && "$real" -C '${at.work}' switch -q -c other || rmdir '${at.root}/once'`
  const said = at.keep(at.told(), { code: 3, env: at.fake('*"update-index --add"*', other) })
  has(said, 'its last commit is another now, so nothing was saved')
  same(set([at.commit('other'), at.commit('feat/total')]), set([at.first]))
})

onWork('r8_a_lock_that_cannot_be_made_says_why', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  const there = `[ -z "$GIT_OBJECT_DIRECTORY" ] && : > '${at.own()}/index.lock' || rmdir '${at.root}/once'`
  const said = at.keep(at.told(), { code: 1, env: at.fake('*"update-index --add"*', there) })
  has(said, 'or its lock cannot be made: File exists')
})

onWork('r8_no_command_to_save_while_something_is_half_done', (at) => {
  at.save({ cwd: at.work })
  at.write('a.txt', 'theirs\n')
  at.save()
  at.write('a.txt', 'mine\n', at.work)
  at.save({ cwd: at.work })
  at.git('merge', '-q', 'main', { cwd: at.work, ok: false })
  const said = at.changes('total', '--diff')
  has(said, 'Before it can be saved: a merge is half done in ')
  lacks(said, '--save=')
})

// What is prepared, in a third version, stays.
onWork('r8_another_that_commits_the_same_files_is_no_save', (at) => {
  at.write('a.txt', 'third\n', at.work)
  at.git('add', 'a.txt', { cwd: at.work })
  at.write('a.txt', 'mine\n', at.work)
  const equal = `[ -z "$GIT_OBJECT_DIRECTORY" ] && ${quiet(at, '"$real" add a.txt &&')} || rmdir "${at.root}/once"`
  const said = at.keep(at.told(), { code: 3, env: at.fake('*"update-index --add"*', equal) })
  has(said, 'its last commit is another now, so nothing was saved')
  same(last(at), 'theirs')
  same(at.git('show', ':a.txt', { cwd: at.work }), 'third\n')
})

// Asked from its folder, the real one would be a change as any other.
onWork('r10_no_commit_says_that_another_branch_is_the_main_line', (at) => {
  at.write('.agents/agentic.json', JSON.stringify({ proofs: { main_line: 'feat/total' } }), at.work)
  at.save({ cwd: at.work })
  at.write('a.txt', 'mine\n')
  let said = at.changes('main', '--diff', { root: at.work })
  said = at.keep(said.match(/--save=([0-9a-f]+)/)[1], { name: 'main', root: at.work, code: 1 })
  has(said, `its last commit says that it is the main line, and here it is feat/total. Ask from ${at.shop}`)
  same(at.commit(), at.first)
})

onWork('r8_git_ends_badly_after_the_commit', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  const said = at.keep(at.told(), { code: 3, env: at.fake('*" commit -q "*', '"$real" "$@"; echo "a late error" >&2; exit 1') })
  has(said, 'it was made, and Git did not end well')
  has(said, 'a late error')
  same([at.files(), at.status()], [['a.txt'], []])
})

// The other one makes its index after this one looked for it.
onWork('r9_two_that_save_at_once', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  const [tree, index] = [at.told(), join(at.own(), 'smff-index')]
  const said = at.keep(tree, { code: 1, env: at.fake('*"ls-files --others --exclude-standard"*', `printf 'of the other' >'${index}'`) })
  has(said, 'another save works in')
  same(text(index), 'of the other')
})

// That of another Git can be of one that still works.
onWork('r9_after_a_cut_only_the_lock_of_ours_goes', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  const [tree, lock] = [at.told(), join(at.own(), 'index.lock')]
  for (const [said, ours] of [['smff', true], ['DIRC', false]]) {
    within(said, () => {
      writeFileSync(join(at.own(), 'smff-index'), '')
      writeFileSync(lock, said)
      const [command] = found(at.changes('total'), /It made no commit, and no file changed. To go on:\n  (rm -f .*)/gm)
      at.sh(['sh', '-c', command], { cwd: at.root })
      same(existsSync(lock), !ours)
    })
  }
  has(at.keep(tree, { code: 1 }), 'another Git works in')
  rmSync(lock)
  at.keep(tree)
})

onWork('r9_after_a_cut_the_last_commit_is_of_another', async (at) => {
  await at.cut('pre-commit')
  at.sh(['sh', '-c', 'real=git\n' + theirs(at)], { env: { ...at.env, GIT_AUTHOR_NAME: 'T' } })
  const said = at.changes()
  has(said, 'It is not saved in the last commit here, and no file changed. To go on:\n  rm -f ')
  lacks(said, 'git --literal-pathspecs')
})

onWork('r9_the_command_after_a_cut_takes_each_name_as_it_is', async (at) => {
  at.write('[ab].txt', 'odd\n', at.work)
  at.write('b.txt', 'half\n', at.work)
  at.git('add', 'b.txt', { cwd: at.work })
  at.write('b.txt', 'other\n', at.work) // as in the last commit
  await at.cut('post-commit')
  same(at.files(), ['[ab].txt', 'a.txt'])
  at.recover(['A  .env', 'MM b.txt'])
})

// A Git in whose hook this is called has its own index and folder. Only the author and the committer count.
onWork('r8_what_git_is_told_by_who_asks', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  at.keep(at.told(), { env: { GIT_DIR: '/nowhere', GIT_INDEX_FILE: join(at.root, 'none'), GIT_AUTHOR_NAME: 'Ana' } })
  same(at.files(), ['a.txt'])
  same(at.git('log', '-1', '--format=%an, %cn', { cwd: at.work }).trim(), 'Ana, Eva')
  no(existsSync(join(at.root, 'none')))
})

onWork('r8_one_file_is_not_all_that_is_saved', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  at.write('b.txt', 'mine\n', at.work)
  lacks(at.changes('total', '--diff', '--file=a.txt'), '--save')
  has(at.changes('total', '--save=' + at.told(), '--file=a.txt', { text: 'x', code: 1 }), 'Usage')
})

// Also when the change itself writes it, in a folder that only the settings of the project name.
onWork('r8_what_the_commit_runs_is_said_before', (at) => {
  at.write('a.txt', 'mine\n', at.work)
  const runs = 'It runs the hooks{}, the signature and the filters that this project has now, as any commit.'
  let said = at.changes('total', '--diff')
  has(said, runs.replace('{}', ''))
  yes(said.indexOf('It runs the hooks') < said.indexOf('--save='))
  at.write('tools/git/pre-commit', '#!/bin/sh\n', at.work)
  at.write('tools/gitk', 'x\n', at.work)
  for (const place of ['tools/git', './tools/git/', join(at.work, 'tools/git')]) {
    within(place, () => {
      at.git('config', 'core.hooksPath', place)
      said = at.changes('total', '--diff')
      has(said, runs.replace('{}', ` of ${place}`))
      has(said, 'THIS CHANGE WRITES THOSE HOOKS, and to save it runs them: tools/git/pre-commit.\n')
    })
  }
  // Also one that a commit of before has, or whose folder is written with other capitals.
  at.save({ cwd: at.work })
  at.write('a.txt', 'more\n', at.work)
  const names = ['tools/git', ...(existsSync(join(at.shop, 'A.TXT')) ? ['Tools/GIT'] : [])]
  for (const place of each(names)) {
    within(place, () => {
      at.git('config', 'core.hooksPath', place)
      has(at.changes('total', '--diff'), 'runs them: tools/git/pre-commit.\n')
    })
  }
  at.git('config', 'core.hooksPath', 'tools/other')
  lacks(at.changes('total', '--diff'), 'THIS CHANGE WRITES')
})

// Where the disk takes `Main` as `main`, it is the same branch.
onWork('r10_the_main_line_with_other_capitals', (at) => {
  if (!existsSync(join(at.shop, 'A.TXT'))) {
    console.log(`SKIPPED: here Main is another branch`)
    return
  }
  at.git('switch', '-q', 'Main')
  at.write('a.txt', 'mine\n')
  at.write('progress/proofs/total.json', '{}\n')
  same(each(at.listed()).filter((name) => name.toLowerCase() === 'main'), ['main'])
  has(at.changes('Main', '--diff', { code: 1 }), 'there is no change Main')
  has(at.changes('main', '--diff'), 'The rest goes in a branch, where it can be looked at and saved: a.txt')
  at.keep(at.told({ name: 'main' }), { name: 'main' })
  same(at.files({ folder: at.shop }), ['progress/proofs/total.json'])
})

onWork('r10_a_branch_that_is_another_with_other_capitals', (at) => {
  if (existsSync(join(at.shop, 'A.TXT'))) {
    console.log(`SKIPPED: here Main is the same branch`)
    return
  }
  at.git('switch', '-q', '-c', 'Main')
  at.write('a.txt', 'mine\n')
  at.keep(at.told({ name: 'Main' }), { name: 'Main' })
  same(at.files({ folder: at.shop }), ['a.txt'])
})

onWork('r10_the_command_for_the_lists_after_git_rm', (at) => {
  at.write('specs/x.md', 'x\n')
  at.write('specs/y.md', 'y\n')
  at.save()
  for (const [more, names] of [[{ 'feature_list.json': '{}\n' }, ['feature_list.json', 'specs/x.md']], [{}, ['specs/y.md']]]) {
    at.git('rm', '-q', names.at(-1))
    for (const [name, said] of Object.entries(more)) {
      at.write(name, said)
    }
    const [command] = found(at.changes('main', '--diff'), /  (git --literal.*)/gm)
    at.sh(['sh', '-c', command.replaceAll("'<what>'", 'specs')])
    same([at.files({ folder: at.shop }), at.status(at.shop)], [names, []])
  }
})

// Its name in a command would take what was left out.
onWork('r10_a_folder_in_the_place_of_a_file_of_the_specs', (at) => {
  at.write('specs/x', 'x\n')
  at.write('specs/y.md', 'y\n')
  at.save()
  rmSync(join(at.shop, 'specs/x'))
  at.write('specs/x/hidden.key', 'KEY\n')
  at.write('specs/y.md', 'more\n')
  const said = at.changes('main', '--diff')
  has(said, 'A folder is in the place of specs/x: that is saved by hand.')
  const [command] = found(said, /  (git --literal.*)/gm)
  at.sh(['sh', '-c', command.replaceAll("'<what>'", 'specs')])
  same(at.files({ folder: at.shop }), ['specs/y.md'])
  same(at.status(at.shop), [' D specs/x', '?? specs/x/hidden.key'])
})

onWork('r10_only_a_setting_that_is_saved_says_which_is_the_main_line', (at) => {
  const place = '.agents/agentic.json'
  at.write(place, '{}\n')
  at.save()
  at.git('branch', 'develop')
  at.git('branch', '-q', '-m', 'develop', 'feat/later')
  at.write(place, JSON.stringify({ proofs: { main_line: 'feat/later' } }))
  let said = at.changes('main', '--diff')
  has(said, 'The rest goes in a branch')
  lacks(said, '--save=')
  has(at.changes(), 'of the folder is not that of its last commit, and only that one says here which is the main line')
  at.save()
  said = at.changes()
  has(said, '1 change waits to enter feat/later')
  lacks(said, 'is not that of its last commit')
  // A project can keep the file out of Git.
  at.git('rm', '-q', '--cached', place)
  at.git('commit', '-q', '-m', 'out')
  at.write('.git/info/exclude', '/.agents/\n')
  at.write(place, JSON.stringify({ proofs: { main_line: 'feat/later' } }))
  has(at.changes(), 'says it, in no commit: the main line is feat/later')
})
