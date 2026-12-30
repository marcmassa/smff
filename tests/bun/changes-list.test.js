// `changes`: all that waits and nothing else (R1), from here or from the server (R2), with names that cannot take a command over (R12).
import { chmodSync, existsSync, mkdirSync, renameSync, rmSync } from 'node:fs'
import { after, count, dirname, each, has, join, lacks, lines, no, on, same, set, words, yes } from './changes.js'

const REMOTE = 'refs/remotes/origin/'

/** A branch of the server, as `git fetch` leaves it. */
function server(at, name, commit) {
  at.git('update-ref', REMOTE + name, commit)
}

function squashed(at, branch) {
  at.git('merge', '-q', '--squash', branch)
  at.git('commit', '-q', '-m', 'squashed by the server')
}

on('r1_nothing_waits', (at) => {
  same(at.changes(), 'Nothing is seen that waits to enter main.\n')
})

on('r1_r2_a_branch_of_here_and_one_that_only_the_server_has_are_shown_with_the_same_facts', (at) => {
  const here = at.branch('feat/one', { 'one.txt': 'x\n' })
  server(at, 'two', at.branch('two', { 'two.txt': 'x\n' }))
  at.git('branch', '-q', '-D', 'two')
  const seen = at.listed()
  same(set(each(seen).filter(Boolean)), set(['feat/one', 'origin/two']))
  has(seen['feat/one'], `last commit: ${here.slice(0, 12)} of "T", `)
  has(seen['origin/two'], 'only in the server, as last fetched')
  const terms = ['feat/one', 'origin/two'].map((name) => lines(seen[name]).map((line) => line.split(':')[0]))
  same(terms[0], terms[1])
  for (const name of ['feat/one', 'origin/two']) {
    has(seen[name], 'changes: 1 file, +1 -0\n')
    has(seen[name], 'conflicts: none')
  }
})

on('r2_two_versions_of_a_branch', (at) => {
  const old = at.branch('feat/one', { 'one.txt': 'x\n' })
  server(at, 'feat/one', old)
  same(at.names(), ['feat/one'])
  at.git('switch', '-q', 'feat/one')
  at.write('more.txt', 'x\n')
  at.save()
  at.git('switch', '-q', 'main')
  same(at.names(), ['feat/one'], 'the one of here has all of the other')
  server(at, 'feat/one', at.branch('theirs', { 'theirs.txt': 'x\n' }, old))
  at.git('branch', '-q', '-D', 'theirs')
  const seen = at.listed()
  same(set(each(seen).filter(Boolean)), set(['feat/one', 'origin/feat/one']))
  has(seen['feat/one'], 'another version of it: origin/feat/one')
  has(seen['origin/feat/one'], 'another version of it: feat/one')
  yes(at.changes('one').startsWith('feat/one\n'), 'the end of a name is first that of here')
  yes(at.changes('origin/feat/one').startsWith('origin/feat/one\n'))
})

on('r1_files_that_nobody_saved_with_a_branch_without_one_and_in_the_main_line', (at) => {
  at.write('new.txt', 'x\n', at.tree('with', 'feat/with'))
  at.git('worktree', 'add', '-q', '--detach', join(at.root, 'without'))
  at.write('a.txt', 'x\n', join(at.root, 'without'))
  at.git('worktree', 'add', '-q', '--detach', join(at.root, 'clean'))
  at.write('specs/F-1-x/design.md', '# Only a new spec\n')
  const seen = at.listed()
  same(set(each(seen).filter(Boolean)), set(['feat/with', join(at.root, 'without'), 'main']))
  for (const name of ['feat/with', 'main']) {
    has(seen[name], 'changes: 1 file, +1 -0; 1 not saved in a commit')
  }
  has(seen[join(at.root, 'without')], ', without a branch')
  yes(at.changes('without').startsWith(join(at.root, 'without')))
})

on('r1_the_folder_of_verify_is_never_listed_and_one_that_says_that_it_is_one_is_named', (at) => {
  const kept = join(at.root, 'home/.cache/harness-verify/tree')
  const fake = join(at.root, 'fake')
  for (const folder of [kept, fake]) {
    at.git('worktree', 'add', '-q', '--detach', folder)
    at.write('left.txt', 'x\n', folder)
    at.write('.harness/verification-tree', '', folder)
  }
  const said = at.changes({ env: { HARNESS_VERIFY_DIR: dirname(kept) } })
  has(said, 'Nothing is seen that waits')
  lacks(said, kept)
  has(said, `${fake} is not looked at: it has the mark of a folder of \`verify\``)
})

on('r1_work_that_is_in_the_main_line_in_any_way_does_not_wait', (at) => {
  at.branch('merged', { 'merged.txt': 'x\n' })
  at.git('merge', '-q', '--no-ff', '--no-edit', 'merged')
  at.branch('squashed', { 'a.txt': 'one\ntwo\n3\nfour\n', 's.txt': 'x\n' })
  squashed(at, 'squashed')
  const copied = at.branch('copied', { 'c.txt': 'x\n' })
  at.write('other.txt', 'x\n')
  at.save()
  at.git('cherry-pick', copied)
  at.branch('empty', {})
  has(at.changes(), 'Nothing is seen that waits')
  has(at.changes('squashed'), 'squashed: nothing of it is seen that waits to enter main.')
})

on('r1_a_squashed_branch_does_not_come_back_when_the_main_line_goes_on', (at) => {
  at.branch('squashed', { 'a.txt': 'one\ntwo\n3\nfour\n' })
  squashed(at, 'squashed')
  at.write('a.txt', 'one\ntwo\nthe third\nfour\n')
  at.save()
  has(at.changes(), 'Nothing is seen that waits')
  at.branch('waits', { 'a.txt': 'one\ntwo\nanother\nfour\n' }, at.first)
  same(at.names(), set(['waits']), 'one in conflict that nobody received')
})

on('r1_r2_work_that_only_the_main_line_of_the_server_has_does_not_wait', (at) => {
  for (const name of ['merged', 'squashed']) {
    at.branch(name, { [name + '.txt']: 'x\n' })
  }
  at.git('switch', '-q', '-c', 'there')
  at.git('merge', '-q', '--no-ff', '--no-edit', 'merged')
  squashed(at, 'squashed')
  server(at, 'main', at.commit())
  at.git('switch', '-q', 'main')
  at.git('branch', '-q', '-D', 'there')
  const said = at.changes()
  has(said, 'Nothing is seen that waits')
  lacks(said, '\norigin/main')
  bring(at, said, 'is ahead of the one of here')
})

/** The printed command brings the main line of the server, as it is. */
function bring(at, said, how) {
  const rows = lines(said)
  const spot = rows.findIndex((line) => line.includes('main of the server'))
  same(count(said, 'main of the server'), 1)
  has(rows[spot], how)
  yes(rows[spot].endsWith('To bring it:'))
  const terms = words(rows[spot + 1])
  same(terms[0], 'git')
  at.git(...terms.slice(1))
  same(at.git('merge-base', 'main', REMOTE + 'main').trim(), at.commit(REMOTE + 'main'))
  lacks(at.changes(), 'of the server')
}

on('r2_the_main_line_of_the_server_apart_from_that_of_here_or_without_a_folder', (at) => {
  server(at, 'main', at.branch('there', { 'there.txt': 'x\n' }))
  at.git('branch', '-q', '-D', 'there')
  at.git('switch', '-q', '-c', 'elsewhere')
  bring(at, at.changes(), 'is ahead')
  at.git('switch', '-q', 'main')
  server(at, 'main', at.branch('there', { 'more.txt': 'x\n' }))
  at.git('branch', '-q', '-D', 'there')
  at.write('mine.txt', 'x\n')
  at.save()
  const said = at.changes()
  has(said, 'have each something that the other lacks. A merge joins them. Without a word, it writes over what Git ignores')
  lacks(said, 'To bring it')
})

on('r1_the_head_of_the_server_is_a_name_and_hides_nothing', (at) => {
  server(at, 'feat/x', at.branch('feat/x', { 'x.txt': 'x\n' }))
  at.git('branch', '-q', '-D', 'feat/x')
  at.git('symbolic-ref', REMOTE + 'HEAD', REMOTE + 'feat/x')
  same(at.names(), set(['origin/feat/x']))
  at.git('update-ref', '--no-deref', REMOTE + 'HEAD', at.branch('y', { 'y.txt': 'x\n' }))
  at.git('branch', '-q', '-D', 'y')
  same(at.names(), set(['origin/feat/x', 'origin/HEAD']))
})

on('r12_names_of_others_are_seen_and_quoted', (at) => {
  const ran = join(at.root, 'ran')
  const names = ['x;id', 'a$(touch${IFS}ran)', "it's", 'mark-\u202egnp']
  for (const name of each(names)) {
    at.branch(name, { 'n.txt': name })
  }
  at.git('update-ref', 'refs/heads/-rf', at.branch('dash', { 'n.txt': 'x\n' }))
  at.git('branch', '-q', '-D', 'dash')
  const said = at.changes()
  lacks(said, '\u202e')
  has(said, 'mark-<U+202E>gnp')
  for (const name of [...each(names), '-rf']) {
    const told = at.changes('--change=' + name)
    const [line] = lines(told).filter((line) => line.startsWith('To read what'))
    const order = after(line, ': ')
    const terms = at.sh(['bash', '-c', `printf "%s\\0" ${order}`]).out.split('\0').slice(0, -1)
    same(terms, ['./.agents/bootstrap.sh', 'changes', (name === '-rf') ? '--change=-rf' : name, '--diff'])
    has(at.changes(...terms.slice(2)), 'n.txt')
  }
  no(existsSync(ran))
  has(at.changes('-rf', { code: 1 }), 'Usage:')
})

on('r12_a_text_of_a_commit_and_a_name_of_a_file_are_seen', (at) => {
  at.git('switch', '-q', '-c', 'feat/x')
  at.write('a\u001b[31m\n  new  b.txt', 'red \u001b[31m\u200b\n')
  at.git('add', '-A')
  at.git('commit', '-q', '-m', 'say \u001b[2J')
  at.git('switch', '-q', 'main')
  for (const said of [at.changes(), at.changes('x'), at.changes('x', '--diff')]) {
    lacks(said, '\u001b')
    lacks(said, '\u200b')
  }
  has(at.changes('x'), 'new  a␛[31m␊  new  b.txt')
  has(at.changes('x', '--diff'), '+red ␛[31m<U+200B>')
})

on('r1_two_things_never_have_the_same_name', (at) => {
  at.branch('origin/x', { 'here.txt': 'x\n' })
  server(at, 'x', at.branch('other', { 'there.txt': 'x\n' }))
  at.git('branch', '-q', '-D', 'other')
  same(at.names(), set(['refs/heads/origin/x', REMOTE + 'x']))
  has(at.changes(REMOTE + 'x'), 'there.txt')
  at.branch('one/y', { 'y.txt': 'x\n' })
  at.branch('two/y', { 'y.txt': 'y\n' })
  const said = at.changes('y', { code: 1 })
  has(said, 'one/y')
  has(said, 'two/y')
  has(at.changes('z', { code: 1 }), 'there is no change z')
})

on('r1_what_cannot_be_looked_at_is_named_and_the_rest_is_shown', (at) => {
  at.branch('feat/x', { 'x.txt': 'x\n' })
  const [gone, stolen, broken] = [at.tree('gone', 'one'), at.tree('stolen', 'two'), at.tree('broken', 'three')]
  renameSync(gone, join(at.root, 'moved'))
  rmSync(join(stolen, '.git'))
  at.sh(['git', 'init', '-q', stolen])
  mkdirSync(join(broken, 'closed'))
  at.write('closed/x', 'x', broken)
  chmodSync(join(broken, 'closed'), 0)
  at.git('worktree', 'add', '-q', '--orphan', '-b', 'new', join(at.root, 'orphan'))
  const seen = at.listed()
  same(set(each(seen).filter(Boolean)), set(['feat/x', 'three']))
  has(seen.three, 'NOT LOOKED AT, its folder: git ls-files')
  has(seen[''], `${gone} is not looked at: it is not there`)
  has(seen[''], `${stolen} is not looked at: it is no more a folder of this repository`)
  has(seen[''], `${join(at.root, 'orphan')} is not looked at: its branch has no commit yet`)
})

on('r1_which_is_the_main_line', (at) => {
  at.branch('develop', { 'x.txt': 'x\n' })
  has(at.changes({ code: 1 }), 'more than one branch can be the main line: main, develop')
  at.write('.agents/agentic.json', '{"proofs": {"main_line": "develop"}}')
  has(at.changes().replaceAll('waits', 'wait'), 'wait to enter develop')
  at.write('.agents/agentic.json', '{"proofs": {"main_line": "none"}}')
  has(at.changes({ code: 1 }), 'there is no branch none')
  at.sh(['git', 'init', '-q', '-b', 'main', join(at.root, 'new')])
  has(at.changes({ root: join(at.root, 'new'), code: 1 }), 'no commit yet: make the first one')
})

on('r1_what_nobody_read_is_said_also_when_nothing_waits', (at) => {
  at.git('config', 'filter.large.clean', 'false')
  at.write('.gitattributes', '*.bin filter=large\n')
  at.git('-c', 'filter.large.clean=cat', 'add', '-A')
  at.write('big.bin', 'x\n')
  at.git('-c', 'filter.large.clean=cat', 'add', '-A')
  at.git('-c', 'filter.large.clean=cat', 'commit', '-q', '-m', 'big')
  at.git('update-index', '--add', '--cacheinfo', ('160000,' + at.first) + ',vendor')
  at.git('commit', '-q', '-m', 'a submodule')
  mkdirSync(join(at.shop, 'vendor'))
  const seen = at.listed()
  has(seen['main: nothing is seen that waits, but'], 'vendor: its files were not looked at')
  has(seen['main: nothing is seen that waits, but'], 'nobody read them')
  has(seen['main: nothing is seen that waits, but'], '  big.bin')
  at.write('big.bin', 'y\n')
  has(at.listed().main, 'NOT LOOKED AT:\n    big.bin: the filter large')
})

on('r1_a_copy_with_part_of_the_history_says_that_it_is_not_certain', (at) => {
  at.branch('feat/x', { 'x.txt': 'x\n' })
  at.write('more.txt', 'x\n')
  at.save()
  const part = join(at.root, 'part')
  at.git('clone', '-q', '--depth', '1', '--no-single-branch', `file://${at.shop}`, part)
  const said = at.changes({ root: part })
  has(said, 'This copy has only a part of the history: what is in the main line can be shown')
  has(said, 'conflicts with main: not known: this copy has only a part of the history')
})
