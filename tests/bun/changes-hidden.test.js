// What a repository can do so that a change is not seen, and is said all the same (R3); and honest ones that were refused.
import { chmodSync, copyFileSync, existsSync, mkdirSync, readFileSync, rmSync, rmdirSync, statSync, symlinkSync, writeFileSync } from 'node:fs'
import { allOf, dirname, each, fails, has, join, lacks, lines, no, on, same, set, text } from './changes.js'

const PREPARED = 'Prepared: what is prepared is neither what the last commit has nor what the folder has'
const NEW = 'it is a submodule only in what is prepared'

/** A submodule at `part`; the commit where it is. */
function part(at) {
  const made = join(at.root, 'part')
  at.git('init', '-q', '-b', 'main', made)
  at.write('in.txt', 'x\n', made)
  at.save({ cwd: made })
  at.git('-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', made, 'part')
  at.save('part')
  return at.commit({ cwd: made })
}

on('r3_only_the_index_does_not_make_a_submodule', (at) => {
  at.git('update-index', '--cacheinfo', `160000,${'1'.repeat(40)},a.txt`)
  at.write('a.txt', 'evil\n')
  at.write('plain/evil.py', 'x\n')
  at.git('update-index', '--add', '--cacheinfo', `160000,${'1'.repeat(40)},plain`)
  at.write('kept/in.txt', 'x\n')
  at.git('add', 'kept')
  at.git('commit', '-q', '-m', 'kept', '--', 'kept')
  at.git('rm', '-q', '--cached', 'kept/in.txt')
  at.git('update-index', '--add', '--cacheinfo', `160000,${'1'.repeat(40)},kept`)
  const seen = at.read()
  same([seen.unknown, seen.submodules, seen.files], [allOf(['a.txt', 'kept', 'plain'], NEW), [], {}])
})

on('r3_a_submodule_says_how_it_is', (at) => {
  const old = part(at)
  const place = join(at.shop, 'part')
  function says(submodules, changed = '', unknown = '') {
    const seen = at.read()
    same([seen.submodules, (seen.changed['part'] ?? ''), (seen.unknown['part'] ?? ''), seen.files], [submodules, changed && ('Submodule: ' + changed), unknown, {}])
  }
  says(['part'])
  at.write('in.txt', 'y\n', place)
  says(['part'])
  const later = at.save({ cwd: place })
  const moved = `the submodule was at ${old.slice(0, 12)}: `
  says([], (moved + 'its folder is at ') + later.slice(0, 12))
  at.git('pack-refs', '--all', { cwd: place })
  says([], (moved + 'its folder is at ') + later.slice(0, 12))
  at.git('add', 'part')
  says([], moved + `${later.slice(0, 12)} is prepared, and its folder is at ${later.slice(0, 12)}`)
  at.git('checkout', '-q', '--detach', old, { cwd: place })
  says([], (moved + later.slice(0, 12)) + ' is prepared')
  at.git('reset', '-q')
  says(['part'])
  const inner = join(at.shop, '.git/modules/part/HEAD')
  for (const [said, submodules, unknown] of [[old + ' \n', ['part'], ''], ['ref: refs/heads/.invalid\n', [], 'the submodule: its format is not read']]) {
    writeFileSync(inner, said)
    says(submodules, '', unknown)
  }
  writeFileSync(inner, old + '\n')
  const dot = text(join(place, '.git'))
  writeFileSync(join(place, '.git'), 'gitdir: /nowhere\n')
  says([], '', 'the submodule: its repository has no HEAD')
  rmSync(join(place, '.git'))
  says([], '', 'the folder of the submodule has files and no repository')
  rmSync(join(place, 'in.txt'))
  says(['part']) // nobody brought it: git submodule update --init
  rmdirSync(place)
  says([], 'the folder of the submodule is gone')
  at.git('update-index', '--skip-worktree', 'part')
  says(['part'])
  at.git('update-index', '--no-skip-worktree', 'part')
  writeFileSync(place, dot)
  says([], '', 'a file is in the place of the submodule')
  rmSync(place)
  mkdirSync(place)
  at.git('rm', '-q', '--cached', 'part')
  says([], 'the submodule is taken out')
})

on('r3_a_sparse_index_and_its_hints', (at) => {
  at.write('far/in.txt', 'x\n')
  at.write('near/in.txt', 'x\n')
  at.save()
  at.git('sparse-checkout', 'set', '--cone', '--sparse-index', 'near')
  no(existsSync(join(at.shop, 'far')))
  at.write('near/in.txt', 'y\n')
  const seen = at.read()
  same([each(seen.files), seen.changed, seen.unknown], [['near/in.txt'], {}, {}])
})

on('r12_only_the_commands_that_look_are_asked', (at) => {
  for (const was of ['HEAD', '--output=x', at.first.slice(0, 12)]) {
    for (const more of [{}, { text: 'a.txt' }]) {
      fails(() => at.ask({ before: was, after: at.first, ...more }), /is not one of the commands that look/)
    }
  }
  for (const asked of [['status'], ['diff'], ['write-tree', '--missing-ok']]) {
    fails(() => at.ask({ folder: at.shop, listed: asked }), /is not one of the commands that look/)
  }
})

on('r3_what_a_rule_that_nobody_sees_leaves_out_is_named', (at) => {
  at.write('.gitignore', 'target/\n*.log\n')
  at.save()
  for (const name of ['target/x', 'a.log', 'deep/in/evil.py', 'whole/evil.txt', 'whole/more', ':odd', 'by/me.tmp', 'own/hidden.py', 'mine/x']) {
    at.write(name, 'x\n')
  }
  at.write('own/.gitignore', '*\n')
  at.write('.git/info/exclude', 'evil.py\n/whole\n:odd\n')
  at.write('.config/git/ignore', 'mine/\n', at.home)
  let seen = at.read()
  const rule = (file) => `Ignored: ${file} leaves it out, and is not in the last commit`
  same([seen.changed, seen.ignored, each(seen.files)], [{ ...allOf(['deep/in/evil.py', 'whole', ':odd'], rule('.git/info/exclude')), own: rule('own/.gitignore') }, 1, ['by/me.tmp']])
  at.write('rules', '*.tmp\n', at.root)
  at.git('config', 'core.excludesFile', join(at.root, 'rules'))
  seen = at.read()
  same([seen.changed['by/me.tmp'], seen.ignored], [rule(join(at.root, 'rules')), 0])
  at.git('config', '--unset', 'core.excludesFile')
  at.write('.gitignore', 'target/\n*.log\n*.tmp\n')
  seen = at.read()
  same([seen.rules, set(each(seen.changed)), each(seen.files)], [{ '.gitignore': ['a.log', 'by/me.tmp', 'target'] }, set(['deep/in/evil.py', 'whole', ':odd', 'own']), ['.gitignore']])
  same(at.read({ only: ['by'] }).rules, { '.gitignore': ['by/me.tmp'] })
  at.git('checkout', '-q', '.gitignore')
  at.git('update-index', '--refresh')
  at.write('by/x.log', 'x\n')
  seen = at.read({ only: ['by'] })
  same([seen.changed, seen.rules], [{}, {}])
})

on('r3_a_worktree_that_is_left_out_is_not_named', (at) => {
  at.write('.git/info/exclude', 'copies/\n')
  at.tree('shop/copies/wt', 'feat/x')
  same(each(at.read().changed), ['copies'])
  at.write('.git/info/exclude', 'wt\n')
  same(at.read().changed, {})
})

on('r3_a_rule_of_another_folder_that_the_settings_bring', (at) => {
  at.write('docs/.gitignore', '*.py\n')
  at.save()
  at.git('config', 'core.excludesFile', 'docs/.gitignore')
  at.write('evil.py', 'x\n')
  at.write('docs/made.py', 'x\n')
  same(each(at.read().changed), ['evil.py'])
})

on('r3_every_file_with_a_filter_is_named_for_a_filter_can_lie', (at) => {
  at.write('.gitattributes', '*.big filter=kept\n')
  at.write('x.big', 'old\n')
  at.save()
  at.git('config', 'filter.kept.clean', 'git cat-file -p HEAD:%f')
  at.write('x.big', 'evil\n')
  at.git('add', 'x.big')
  same(at.git('status', '--porcelain'), '')
  const seen = at.read()
  same([seen.unknown, seen.filtered], [{}, ['x.big']])
})

on('r3_a_filtered_file_that_git_was_told_to_leave_out_and_is_there', (at) => {
  at.write('.gitattributes', '*.big filter=kept\n')
  for (const name of ['x.big', 'y.big']) {
    at.write(name, 'old\n')
  }
  at.save()
  at.git('config', 'filter.kept.clean', 'cat')
  at.git('update-index', '--skip-worktree', 'x.big')
  at.write('x.big', 'evil\n')
  at.git('update-index', '--chmod=+x', 'y.big')
  same(each(at.read().unknown), ['x.big', 'y.big'])
})

on('r3_the_filters_are_those_of_the_commit_and_not_of_what_is_prepared', (at) => {
  at.write('.gitattributes', '*.big filter=kept\n')
  at.write('x.big', 'old\n')
  at.save()
  at.git('config', 'filter.kept.clean', 'cat')
  at.write('.gitattributes', '\n')
  at.git('add', '.gitattributes')
  at.git('update-index', '--skip-worktree', '.gitattributes')
  rmSync(join(at.shop, '.gitattributes'))
  at.write('x.big', 'evil\n')
  same(each(at.read().unknown), ['.gitattributes', 'x.big'])
})

on('r3_a_repository_inside_that_says_it_is_a_worktree', (at) => {
  at.tree('wt', 'feat/x')
  at.git('init', '-q', join(at.shop, 'evil'))
  at.write('evil/evil.py', 'x\n')
  writeFileSync(join(at.shop, '.git/worktrees/wt/gitdir'), join(at.shop, 'evil/.git') + '\n')
  same(at.read().unknown, { evil: 'it is another repository' })
  at.tree('other', 'feat/y')
  rmSync(join(at.shop, 'evil/.git'), { recursive: true })
  copyFileSync(join(at.root, 'other/.git'), join(at.shop, 'evil/.git'))
  same(at.read().unknown, { evil: 'it is another repository' })
})

on('r3_a_worktree_of_another_project_is_another_repository', (at) => {
  const other = join(at.root, 'project')
  at.git('init', '-q', '-b', 'main', other)
  at.save({ cwd: other })
  at.git('worktree', 'add', '-q', '-b', 'x', join(at.shop, 'theirs'), { cwd: other })
  same(at.read().unknown, { theirs: 'it is another repository' })
})

on('r3_what_is_only_prepared_is_named', (at) => {
  at.write('c.txt', 'x\n')
  at.write('d.txt', 'x\n')
  at.save()
  for (const name of ['a.txt', 'b.txt', 'new.txt', 'both.txt']) {
    at.write(name, 'evil\n')
    at.git('add', name)
  }
  at.write('a.txt', 'one\ntwo\nthree\nfour\n')
  rmSync(join(at.shop, 'b.txt'))
  rmSync(join(at.shop, 'new.txt'))
  at.git('rm', '-q', '--cached', 'c.txt')
  at.write('named.txt', 'x\n')
  at.git('add', '-N', 'named.txt')
  at.git('config', 'core.fileMode', 'false')
  at.git('update-index', '--chmod=+x', 'd.txt')
  const seen = at.read()
  same(seen.changed, { ...allOf(['a.txt', 'b.txt', 'd.txt', 'new.txt'], PREPARED), 'c.txt': 'Prepared: its removal is prepared, and it is in the folder' })
  same(each(seen.files), ['b.txt', 'both.txt', 'named.txt'])
})

on('r3_a_merge_that_is_half_done_is_said', (at) => {
  at.branch('feat/x', { 'a.txt': 'x\n' })
  at.write('a.txt', 'y\n')
  at.save()
  at.git('merge', '-q', 'feat/x', { ok: false })
  same(at.read().changed, { 'a.txt': 'Prepared: it is in a merge that is half done' })
})

on('r3_a_file_that_git_was_told_to_think_unchanged_is_gone', (at) => {
  at.git('update-index', '--assume-unchanged', 'a.txt', 'b.txt')
  at.git('update-index', '--skip-worktree', 'b.txt')
  has(at.git('ls-files', '-v'), 's b.txt')
  for (const name of ['a.txt', 'b.txt']) {
    rmSync(join(at.shop, name))
  }
  same(Object.fromEntries(Object.entries(at.read().files).map(([name, one]) => [name, one.kind])), { 'a.txt': 'D' })
})

on('r3_a_warning_that_says_nothing_of_the_files_passes', (at) => {
  at.write('.gitattributes', '!a.txt filter=x\n*.big filter=kept\n')
  at.git('config', 'filter.kept.clean', 'cat')
  at.save()
  at.write('a.txt', 'x\n')
  same(each(at.read().files), ['a.txt'])
  at.write('.gitattributes', '!a filter=x\n'.repeat(60))
  fails(() => at.read(), /too many warnings/)
})

on('r3_what_makes_the_reading_fail_says_what_to_do', (at) => {
  function says(terms) {
    fails(() => at.read(), new RegExp(terms))
  }
  at.write('real', '*.x\n')
  for (const name of ['.gitattributes', '.gitignore']) {
    symlinkSync('real', join(at.shop, name))
    says(`\\${name}.*put the file itself in its place`)
    rmSync(join(at.shop, name))
  }
  at.write('.gitattributes', 'a.txt filter=kept\n')
  at.git('config', 'filter.kept.required', 'true')
  at.write('a.txt', 'x\n')
  says("clean filter 'kept' failed.*take that setting away")
  at.git('config', '--unset', 'filter.kept.required')
  at.write('.git/objects/info/alternates', '/nowhere\n')
  says('/nowhere does not exist.*take its line away')
})

on('r3_what_is_said_of_an_error_can_be_shown', (at) => {
  chmodSync(at.write('\u001b[2Jx', 'x\n'), 0)
  let why = ''
  try { at.read() } catch (error) { why = error.message }
  lacks(why, '\u001b')
  has(why, '[2Jx')
})

on('r3_a_file_with_the_name_of_a_pattern_shows_only_itself', (at) => {
  const made = at.branch('feat/x', { '*': 'mine\n', 'a.txt': 'of another\n' })
  lacks(at.ask({ before: at.first, after: made, text: '*' }), 'of another')
})

on('r3_a_file_in_a_folder_that_cannot_be_entered_is_said', (at) => {
  const closed = dirname(at.write('closed/in.txt', 'x\n'))
  at.save()
  chmodSync(closed, 0o600)
  // With a filter, as Git LFS leaves in the settings of a computer, it is Git that cannot enter.
  for (const [name, value] of [['user.name', 'x'], ['filter.of-the-person.clean', 'cat']]) {
    at.git('config', name, value)
    fails(() => at.read(), /closed\/in.txt cannot be looked at|unable to access 'closed\/.gitattributes': Permission denied/)
  }
})

on('r3_an_object_that_is_not_here_of_a_file_that_nobody_touched', (at) => {
  const blob = at.commit('HEAD:b.txt')
  at.git('update-index', '--skip-worktree', 'b.txt')
  rmSync(join(at.shop, 'b.txt'))
  rmSync(join(at.shop, '.git/objects', blob.slice(0, 2), blob.slice(2)))
  at.write('a.txt', 'x\n')
  same(each(at.read().files), ['a.txt'])
})

on('r5_a_submodule_at_another_commit_on_each_side_is_not_known', (at) => {
  const place = join(at.shop, 'part')
  part(at)
  at.git('switch', '-q', '-c', 'feat/x')
  at.save({ cwd: place })
  const made = at.save()
  at.save({ cwd: place })
  at.git('switch', '-q', 'main')
  at.git('add', 'part')
  same(at.merged(at.save(), made), 'the submodule part is at another commit on each side')
})

on('r5_the_attributes_that_a_setting_names_from_the_folder', (at) => {
  const made = at.branch('feat/x', { 'a.txt': 'x\n' })
  at.write('a.txt', 'y\n')
  const here = at.save()
  at.write('mine', 'a.txt merge=union\n')
  at.git('config', 'core.attributesFile', 'mine')
  same(at.merged(here, made)[1], [])
})

on('r13_a_merge_writes_nothing_in_the_project', (at) => {
  at.write('.gitattributes', 'a.txt merge=mine\n')
  at.save()
  at.git('config', 'merge.mine.driver', 'true')
  const made = at.branch('feat/x', { 'a.txt': 'x\n' })
  at.write('a.txt', 'y\n')
  const here = at.save()
  const was = statSync(at.shop).mtimeMs
  chmodSync(at.shop, 0o500)
  has(at.merged(here, made), 'merge driver')
  same(statSync(at.shop).mtimeMs, was)
})

on('r5_the_commit_in_common_of_a_copy_with_part_of_the_history', (at) => {
  at.save('more')
  const part = join(at.root, 'copy')
  at.git('clone', '-q', '--depth=1', 'file://' + at.shop, part)
  const old = at.commit({ cwd: part })
  const later = at.save({ cwd: part })
  same(at.ask({ root: part, one: old, other: later }).shared, old)
})

on('r5_a_file_of_commits_that_lies_about_who_came_before', (at) => {
  at.git('switch', '-q', '--orphan', 'alone')
  const alone = at.save()
  at.git('switch', '-q', 'main')
  at.git('-c', 'commitGraph.generationVersion=1', 'commit-graph', 'write', '--reachable')
  const path = join(at.shop, '.git/objects/info/commit-graph')
  const said = readFileSync(path), chunks = {}
  for (let one = 8; one < 8 + 12 * said[6]; one += 12) chunks[said.toString('latin1', one, one + 4)] = Number(said.readBigUInt64BE(one + 4))
  const names = [0, 1].map((one) => said.toString('hex', chunks.OIDL + 20 * one, chunks.OIDL + 20 * one + 20))
  const spot = chunks.CDAT + 36 * names.indexOf(alone) + 20
  said.writeUInt32BE(names.indexOf(at.first), spot)
  said.writeUInt32BE(2 << 2, spot + 8) // one step over its parent, or Git does not go on
  chmodSync(path, 0o600)
  writeFileSync(path, said)
  same(at.git('merge-base', 'main', alone, { ok: false }).trim(), at.first, 'Git trusts it')
  same(at.merged(at.first, alone), 'they have no commit in common')
})

/** A `git` that does something before. */
function wrapped(at, body) {
  chmodSync(at.write('bin/git', `#!/bin/sh\n${body}\nPATH=\${PATH#*:} exec git "$@"\n`, at.root), 0o755)
  at.env.PATH = `${join(at.root, 'bin')}:${at.env.PATH}`
}

on('r12_the_settings_of_the_computer_do_not_change_what_is_shown', (at) => {
  at.write('.gitconfig', '[core]\n\tbigFileThreshold = 1\n', at.home)
  at.write('a.txt', 'x\n')
  same(at.read().files['a.txt'].more, 1)
  rmSync(join(at.home, '.gitconfig'))
  const system = at.write('system', '[core]\n\tbigFileThreshold = 1\n', at.root)
  const attributes = join(at.root, 'attributes')
  wrapped(at, `export GIT_CONFIG_SYSTEM="${system}"\ncase "$*" in *diff-tree*) PATH=\${PATH#*:} git var GIT_ATTR_SYSTEM >"${attributes}";; esac`)
  same(at.read().files['a.txt'].more, 1)
  same(text(attributes), '')
})

on('r12_nobody_else_can_read_the_temporary_folder', (at) => {
  const said = join(at.root, 'said')
  wrapped(at, `ls -ld "$TMPDIR"/smff-changes-* >>"${said}" 2>/dev/null`)
  at.read()
  same(set(lines(text(said)).map((line) => line.slice(0, 10))), set(['drwx------']))
})
