// What is shown of a change is all that it has (R3), what is not known is said (R5), and looking leaves everything as it was (R13).
import { chmodSync, lstatSync, mkdirSync, readFileSync, rmSync, symlinkSync, utimesSync } from 'node:fs'
import { allOf, bytes, count, differs, dirname, each, fails, has, join, no, on, same, set, text, touch, yes } from './changes.js'

const KEPT = 'the filter kept reads and writes it, and it changed, or may have'
const DRIVER = 'a merge driver of the project decides a file, and looking runs no program'

on('r3_the_attributes_and_the_marks_of_git_hide_nothing', (at) => {
  at.write('.gitattributes', '* -diff\n')
  at.write('.git/info/attributes', '* -diff\n')
  at.write('.config/git/attributes', '* -diff\n', at.home)
  at.save('attributes')
  at.git('update-index', '--assume-unchanged', 'a.txt')
  at.git('update-index', '--skip-worktree', 'b.txt')
  at.write('a.txt', 'one\ntwo\n3\nfour\n')
  at.write('b.txt', 'hidden\n')
  same(at.git('status', '--porcelain'), '')
  const seen = at.read().files
  same(Object.fromEntries(Object.entries(seen).map(([name, one]) => [name, [one.more, one.less]])), { 'a.txt': [1, 1], 'b.txt': [1, 1] })
  has(seen['a.txt'].text, '-three\n+3\n')
})

on('r3_the_settings_that_leave_a_file_out_hide_nothing', (at) => {
  at.write('.git/info/sparse-checkout', '/a.txt\n')
  for (const name of ['core.sparseCheckout', 'core.ignoreStat']) {
    at.git('config', name, 'true')
  }
  at.write('b.txt', 'hidden\n')
  same(each(at.read().files), ['b.txt'])
})

on('r3_the_ends_of_line_of_the_project_are_not_a_change', (at) => {
  at.git('config', 'core.autocrlf', 'input')
  at.write('b.txt', 'other\r\n')
  at.write('a.txt', 'one\r\n')
  const seen = at.read().files
  same(Object.fromEntries(Object.entries(seen).map(([name, one]) => [name, [one.more, one.less]])), { 'a.txt': [0, 3] })
})

on('r3_a_file_that_git_left_out_of_the_folder_is_not_gone', (at) => {
  at.git('update-index', '--skip-worktree', 'b.txt')
  rmSync(join(at.shop, 'b.txt'))
  rmSync(join(at.shop, 'a.txt'))
  const seen = at.read()
  same([Object.fromEntries(Object.entries(seen.files).map(([name, one]) => [name, one.kind])), seen.unknown], [{ 'a.txt': 'D' }, {}])
  const blob = at.git('rev-parse', 'HEAD:a.txt').trim()
  at.git('update-index', '--cacheinfo', `100644,${blob},b.txt`)
  at.git('update-index', '--skip-worktree', 'b.txt')
  same(each(at.read().unknown), ['b.txt'], 'another one is prepared')
})

on('r3_a_replaced_commit_shows_what_it_really_has', (at) => {
  const made = at.branch('feat/x', { 'a.txt': 'one\nBAD\n' })
  at.git('replace', made, at.branch('other', { 'a.txt': 'one\ngood\n', 'b.txt': 'good\n' }))
  has(at.git('diff', 'main', made), '+good')
  const [one] = at.ask({ before: at.first, after: made }).files
  has(one.text, '+BAD')
  fails(() => at.ask({ before: at.first, after: made, text: 'b.txt' }), /Git shows no difference of b.txt/)
  at.git('switch', '-q', '--detach', made)
  at.write('a.txt', 'one\nBAD\n')
  at.git('update-index', '--skip-worktree', 'b.txt')
  rmSync(join(at.shop, 'b.txt'))
  same(at.read().files, {})
})

on('r3_the_same_size_in_the_same_second', (at) => {
  at.git('config', 'core.trustctime', 'false')
  const path = join(at.shop, 'a.txt'), index = join(at.shop, '.git/index'), second = 1_700_000_000
  utimesSync(path, second, second)
  at.git('update-index', '-q', '--refresh')
  at.write('a.txt', 'one\ntwo\nthree\nFOUR\n')
  utimesSync(path, second, second)
  utimesSync(index, second, second + 1)
  same(at.git('diff', '--stat'), '', 'Git trusts its index')
  same(each(at.read().files), ['a.txt'])
})

on('r3_what_is_not_text_has_its_size', (at) => {
  at.write('gone.png', bytes('\0'.repeat(7)))
  at.save()
  rmSync(join(at.shop, 'gone.png'))
  at.write('new.png', Buffer.concat([bytes('\x89PNG\0'), Buffer.alloc(995)]))
  at.write('b.txt', bytes('\0'))
  at.write('a.txt', ('one\n'.repeat(100000)) + '\0') // Git looks for it only at the beginning
  const seen = at.read().files
  has(seen['b.txt'].text, '+\0')
  same(count(seen['a.txt'].text, '+one\n'), 99999, 'it is not cut')
  same(Object.fromEntries(Object.entries(seen).map(([name, one]) => [name, [one.kind, one.more, one.size]])), { 'gone.png': ['D', null, 7], 'new.png': ['A', null, 1000], 'b.txt': ['M', null, 1], 'a.txt': ['M', 100000, null] })
})

on('r3_every_kind_of_file_and_of_change', (at) => {
  for (const name of ['gone.txt', 'link', 'folder', 'run.sh', 'kept/in.txt', 'out.txt']) {
    at.write(name, 'x\n')
  }
  at.save()
  for (const name of ['gone.txt', 'link', 'folder']) {
    rmSync(join(at.shop, name))
  }
  symlinkSync('/etc', join(at.shop, 'link'))
  at.write('folder/in.txt', 'y\n')
  chmodSync(join(at.shop, 'run.sh'), 0o755)
  rmSync(join(at.shop, 'kept'), { recursive: true })
  at.write('elsewhere/in.txt', 'x\n', at.root)
  symlinkSync(join(at.root, 'elsewhere'), join(at.shop, 'kept'))
  at.write('ñandú \u201cx\u201d\n.txt', 'y\n')
  at.write('.gitignore', 'out.txt\nleft.txt\n')
  at.write('left.txt', 'ignored\n')
  at.git('rm', '-q', '--cached', 'out.txt')
  same(Object.fromEntries(Object.entries(at.read().files).map(([name, one]) => [name, one.kind])), { 'gone.txt': 'D', link: 'T', folder: 'D', 'folder/in.txt': 'A', 'run.sh': 'M', 'kept/in.txt': 'D', kept: 'A', 'ñandú \u201cx\u201d\n.txt': 'A', '.gitignore': 'A', 'out.txt': 'D' })
})

on('r9_one_with_the_name_of_a_secret_stays_as_it_was', (at) => {
  at.write('kept.pem', 'old\n')
  at.save()
  for (const name of ['.env', 'web/.env.local', 'kept.pem', '.env.example', 'id_generator.py']) {
    at.write(name, 'x\n')
  }
  let seen = at.read()
  same([each(seen.changed), set(each(seen.files))], [['.env', 'kept.pem', 'web/.env.local'], set(['.env.example', 'id_generator.py'])])
  seen = at.read({ asked: ['.env'] })
  same([each(seen.changed), set(each(seen.files))], [['kept.pem', 'web/.env.local'], set(['.env', '.env.example', 'id_generator.py'])])
  rmSync(join(at.shop, 'kept.pem'))
  at.write('kept.pem/in.txt', 'x\n')
  seen = at.read({ asked: ['.env', 'web/.env.local'] })
  same(each(seen.changed), ['kept.pem', 'kept.pem/in.txt'], 'what the old one takes out is named')
})

on('r6_the_remarks_are_not_in_it_and_only_some_files_can_be_asked', (at) => {
  for (const name of ['progress/changes/x.jsonl', 'progress/changes.md', 'progress/proofs/x.json', 'a.txt']) {
    at.write(name, 'x\n')
  }
  same(set(each(at.read().files)), set(['progress/changes.md', 'progress/proofs/x.json', 'a.txt']))
  same(set(each(at.read({ only: ['progress/changes', 'progress/proofs'] }).files)), set(['progress/changes/x.jsonl', 'progress/proofs/x.json']))
})

function filtered(at) {
  at.write('.gitattributes', '*.big filter=kept\n')
  at.git('config', 'filter.kept.clean', 'tr a-z A-Z')
  at.git('config', 'filter.kept.smudge', 'tr A-Z a-z')
  at.git('config', 'filter.kept.required', 'true')
  for (const name of ['x.big', 'y.big']) {
    at.write(name, 'text\n')
  }
  at.save('big')
  same(at.git('show', 'HEAD:x.big'), 'TEXT\n')
}

on('r3_a_file_with_a_filter_that_nobody_touched_is_not_named', (at) => {
  filtered(at)
  at.write('a.txt', 'x\n')
  const seen = at.read()
  same([seen.unknown, each(seen.files), seen.filtered], [{}, ['a.txt'], ['x.big', 'y.big']])
  same(at.read(at.tree('wt', 'feat/x')).unknown, {}, 'just checked out')
  at.git('update-index', '--skip-worktree', 'x.big')
  rmSync(join(at.shop, 'x.big'))
  same(at.read().unknown, {}, 'left out of the folder by Git')
})

on('r3_a_file_with_a_filter_that_changed_or_may_have_is_named', (at) => {
  filtered(at)
  const path = join(at.shop, 'x.big')
  utimesSync(path, 1_700_000_000, 1_700_000_000)
  at.git('update-index', '-q', '--refresh')
  at.write('x.big', 'tExt\n')
  let seen = at.read()
  same([seen.unknown, seen.files, seen.filtered], [{ 'x.big': KEPT }, {}, ['x.big', 'y.big']])
  utimesSync(path, 1_700_000_000, 1_700_000_000)
  same(at.read().unknown, { 'x.big': KEPT }, 'with its time put back')
  rmSync(path)
  at.git('reset', '-q', '--hard')
  at.write('new.big', 'x\n')
  at.write('a.txt', 'x\n')
  seen = at.read()
  same([seen.unknown, each(seen.files)], [{ 'new.big': KEPT }, ['a.txt']], 'a new one')
  at.write('y.big', 'other\n')
  at.git('add', 'new.big', 'y.big')
  same(set(each(at.read().unknown)), set(['new.big', 'y.big']), 'prepared')
  rmSync(path)
  same(set(each(at.read().unknown)), set(['new.big', 'y.big', 'x.big']), 'gone')
  at.write('x.big/in.txt', 'x\n')
  seen = at.read()
  same([set(each(seen.unknown)), each(seen.files)], [set(['new.big', 'y.big', 'x.big', 'x.big/in.txt']), ['a.txt']])
})

on('r3_a_repository_inside_is_named_and_a_worktree_is_not', (at) => {
  at.tree('shop/copies/wt', 'feat/x')
  at.write('copies/wt/more.txt', 'x\n')
  for (const name of ['made', 'empty']) {
    at.git('init', '-q', join(at.shop, name))
  }
  at.write('made/x.txt', 'x\n')
  at.save({ cwd: join(at.shop, 'made') })
  const seen = at.read()
  same([seen.unknown, seen.files], [allOf(['made', 'empty'], 'it is another repository'), {}])
})

on('r3_a_submodule_whose_files_are_now_of_the_project_is_shown', (at) => {
  const part = join(at.root, 'part')
  at.git('init', '-q', part)
  at.write('in.txt', 'x\n', part)
  at.save({ cwd: part })
  at.git('-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', part, 'part')
  at.save()
  same([at.read().submodules, at.read().files], [['part'], {}])
  at.git('rm', '-q', '--cached', 'part')
  rmSync(join(at.shop, 'part/.git'))
  const seen = at.read()
  same([seen.submodules, Object.fromEntries(Object.entries(seen.files).map(([name, one]) => [name, one.kind]))], [[], { part: 'D', 'part/in.txt': 'A' }])
})

on('r3_a_project_that_is_reached_by_a_link_or_is_a_worktree', (at) => {
  symlinkSync(at.shop, join(at.root, 'linked'))
  at.write('a.txt', 'x\n')
  same([...each(at.read(join(at.root, 'linked'), { root: join(at.root, 'linked') }).files)], ['a.txt'])
  const folder = at.tree('odd "x"\\\nñ', 'feat/x')
  at.write('b.txt', 'x\n', folder)
  same(each(at.read(folder, { root: folder }).files), ['b.txt'])
  at.write('inner/x', 'x\n')
  fails(() => at.ask({ root: join(at.shop, 'inner') }), /the settings of .*inner cannot be read/)
  const other = join(at.root, 'other')
  at.git('init', '-q', other)
  fails(() => at.ask({ folder: other, head: at.first }), /is of another repository/)
})

on('r3_a_project_with_an_odd_name_objects_of_another_and_another_format', (at) => {
  let folder = join(at.root, 'odd "x"\\\nñ')
  at.git('clone', '-q', '--shared', at.shop, folder)
  at.write('a.txt', 'x\n', folder)
  same(each(at.read(folder, { root: folder }).files), ['a.txt'])
  folder = join(at.root, 'long')
  at.git('init', '-q', '-b', 'main', '--object-format=sha256', folder)
  at.write('a.txt', 'x\n', folder)
  at.save({ cwd: folder })
  at.write('.env', 'x\n', folder)
  at.write('a.txt', bytes('\0'), folder)
  const seen = at.read(folder, { root: folder })
  same([each(seen.files), each(seen.changed), seen.tree.length], [['a.txt'], ['.env'], 64])
})

on('r3_what_cannot_be_read_is_said_and_is_not_no_changes', (at) => {
  const refused = (why) => fails(() => at.read(), why)
  const closed = dirname(at.write('closed/in.txt', 'x\n'))
  chmodSync(closed, 0)
  refused(/git ls-files: .*closed/)
  chmodSync(closed, 0o700)
  at.save()
  chmodSync(closed, 0)
  refused('closed')
  chmodSync(closed, 0o700)
  for (const name of ['new.txt', '.gitattributes', '.gitignore']) {
    const path = at.write(name, 'x\n')
    chmodSync(path, 0)
    refused(name)
    rmSync(path)
  }
  at.write('.git/index', 'cut')
  refused('git ls-files: ')
})

on('r3_a_file_that_became_a_socket_is_said', (at) => {
  const path = join(at.shop, 'a.txt')
  rmSync(path)
  // Its whole path can be too long for a socket.
  const here = process.cwd()
  process.chdir(at.shop)
  const made = Bun.listen({ unix: 'a.txt', socket: { data() {} } })
  try {
    yes(lstatSync(path).isSocket())
    fails(() => at.read(), /git update-index: .*a\.txt/)
  } finally {
    made.stop(true)
    process.chdir(here)
  }
})

on('r5_the_files_in_conflict_and_a_union_that_has_none', (at) => {
  at.write('.gitattributes', '*.jsonl merge=union\n')
  at.write('said.jsonl', '1\n')
  at.save()
  const made = at.branch('feat/x', { 'said.jsonl': '1\n2\n', 'a.txt': 'ONE\ntwo\nthree\nfour\n' })
  at.write('said.jsonl', '1\n3\n')
  const [tree, names] = at.merged(at.save(), made)
  same([names, known(at, tree) ? at.git('show', tree + ':said.jsonl') : ''], [[], ''])
  at.write('a.txt', '1\ntwo\nthree\nfour\n')
  same(at.merged(at.save(), made)[1], ['a.txt'])
})

/** Whether the project has an object: what looking makes is not left there. */
function known(at, name) {
  return at.sh(['git', 'cat-file', '-e', name], { cwd: at.shop, ok: false }).code === 0
}

on('r5_the_attributes_of_this_computer_count_in_a_merge', (at) => {
  const made = at.branch('feat/x', { 'a.txt': 'ONE\ntwo\nthree\nfour\n' })
  at.write('a.txt', '1\ntwo\nthree\nfour\n')
  const here = at.save()
  same(at.merged(here, made)[1], ['a.txt'])
  at.write('mine', 'a.txt merge=union\n', at.root)
  mkdirSync(join(at.shop, '.git/info'), { recursive: true })
  symlinkSync(join(at.root, 'mine'), join(at.shop, '.git/info/attributes'))
  same(at.merged(here, made)[1], [])
  chmodSync(join(at.root, 'mine'), 0)
  has(at.merged(here, made), 'git merge-tree: ')
  rmSync(join(at.shop, '.git/info/attributes'))
  chmodSync(join(at.root, 'mine'), 0o600)
  at.git('config', 'core.attributesFile', join(at.root, 'mine'))
  same(at.merged(here, made)[1], [])
})

on('r5_a_driver_decides_only_when_both_sides_changed_its_file', (at) => {
  at.write('.git/info/attributes', 'a.txt merge=mine\n')
  at.git('config', 'merge.mine.driver', 'true')
  const made = at.branch('feat/x', { 'a.txt': 'ONE\ntwo\nthree\nfour\n' })
  same(at.merged(at.first, made), [at.commit(made + '^{tree}'), []])
  at.write('a.txt', 'one\ntwo\nthree\nFOUR\n')
  same(at.merged(at.save(), made), DRIVER)
})

on('r5_with_part_of_the_history_or_none_in_common_it_is_not_known', (at) => {
  const made = at.branch('feat/x', { 'c.txt': 'x\n' })
  at.git('switch', '-q', '--orphan', 'alone')
  const alone = at.save()
  at.git('switch', '-q', 'main')
  same(at.merged(at.first, alone), 'they have no commit in common')
  has(at.merged(at.first, '1'.repeat(40)), 'git merge-base: ')
  at.write('d.txt', 'x\n')
  at.save()
  at.git('clone', '-q', '--depth=1', '--no-single-branch', 'file://' + at.shop, join(at.root, 'part'))
  at.shop = join(at.root, 'part')
  same(at.merged(at.commit('main'), made), 'this copy has only a part of the history: git fetch --unshallow')
  at.write('a.txt', 'x\n')
  same(each(at.read().files), ['a.txt'])
})

on('r5_an_old_git_does_not_know', (at) => {
  chmodSync(at.write('bin/git', '#!/bin/sh\nfor one; do case $one in --attr-source=*) echo "unknown option: $one" >&2; exit 129;; esac; done\nPATH=${PATH#*:} exec git "$@"\n', at.root), 0o755)
  at.env.PATH = `${join(at.root, 'bin')}:${at.env.PATH}`
  same(at.merged(at.first, at.first), 'it needs a newer Git, with merge-tree --write-tree and --attr-source')
})

on('r13_the_git_folder_and_the_files_have_the_same_bytes_after_looking', (at) => {
  at.git('config', 'core.splitIndex', 'true')
  at.git('config', 'core.untrackedCache', 'true')
  const made = at.branch('feat/x', { 'a.txt': 'x\n' })
  at.git('gc', '-q')
  at.write('b.txt', 'prepared\n')
  at.git('add', 'b.txt')
  at.write('b.txt', 'and another\n')
  at.write('new.txt', 'secret of nobody\n')
  const was = at.bytes(at.shop)
  const seen = at.read({ onto: at.first, commit: made })
  same([set(each(seen.files)), seen.merged[1]], [set(['b.txt', 'new.txt']), []])
  const then = at.bytes(at.shop)
  same(Object.entries(then).map(([name, one]) => [name, one && one[0]]), Object.entries(was).map(([name, one]) => [name, one && one[0]]))
  // Git writes a new date on what it uses and would delete one day: an object, its pack, the shared part of an index.
  same(each(then).filter((name) => !Bun.deepEquals(then[name], was[name]) && !/^\.git\/(objects\/|sharedindex\.)/.test(name)), [])
  no(known(at, at.git('hash-object', 'new.txt').trim()))
  no(known(at, seen.tree))
  touch(join(at.shop, 'a.txt'))
  at.ask({ folder: at.shop, inside: ['status'] })
  same(readFileSync(join(at.shop, '.git/index')).toString('latin1'), was['.git/index'][0])
  at.git('status')
  differs(readFileSync(join(at.shop, '.git/index')).toString('latin1'), was['.git/index'][0], 'a usual command writes it')
})
