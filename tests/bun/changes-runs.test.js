// Looking at a change runs nothing that another wrote (R12). Each program is planted, seen to run with a usual command of Git, and
// then the folder, each difference and the merge are looked at.
import { chmodSync, copyFileSync, cpSync, existsSync, mkdirSync, rmSync } from 'node:fs'
import { before, differs, dirname, each, fails, has, join, no, repository, same, split, tests, text, within, yes } from './changes.js'

const on = tests(() => {
  const at = repository()
  at.ran = join(at.root, 'ran')
  return at
})

/** A program that leaves a mark when it runs. */
function program(at, body = 'exit 0') {
  const path = at.write('planted.sh', `#!/bin/sh\necho "$0 $*" >>"${at.ran}"\n${body}\n`, at.root)
  chmodSync(path, 0o755)
  return path
}

/** It is planted well: a usual command runs it. */
function runs(at, ...given) {
  const [usual, { cwd }] = split(given)
  at.git(...usual, { cwd, ok: false })
  yes(existsSync(at.ran), usual.join(' '))
  rmSync(at.ran)
}

function look(at, more = {}, folder = at.shop) {
  const seen = at.read(folder, { before: at.first, onto: at.commit('main'), commit: at.commit({ cwd: folder }), ...more })
  no(existsSync(at.ran), existsSync(at.ran) ? text(at.ran) : '')
  return seen
}

on('r12_a_monitor_of_files', (at) => {
  at.git('config', 'core.fsmonitor', program(at, 'exit 1'))
  runs(at, 'status')
  at.write('a.txt', 'another\n')
  has(look(at).files['a.txt'].text, '+another')
})

on('r12_a_hook_of_the_folder', (at) => {
  const hook = join(at.shop, '.git/hooks/post-index-change')
  mkdirSync(dirname(hook))
  copyFileSync(program(at), hook)
  at.sh(['git', 'read-tree', 'HEAD'], { cwd: at.shop })
  yes(existsSync(at.ran))
  rmSync(at.ran)
  look(at)
  at.git('config', 'core.hooksPath', dirname(hook))
  look(at)
})

on('r12_a_hook_of_the_settings_which_the_folder_of_hooks_does_not_stop', (at) => {
  at.git('config', 'hook.a.b=c.command', program(at))
  at.git('config', 'hook.a.b=c.event', 'post-index-change')
  runs(at, 'read-tree', 'HEAD')
  look(at)
})

on('r12_what_shows_a_file_otherwise', (at) => {
  at.write('.gitattributes', '* diff=shown\n')
  at.save('attributes')
  at.write('a.txt', 'another\n')
  for (const name of ['diff.shown.textconv', 'diff.shown.command', 'diff.external']) {
    within(name, () => {
      at.git('config', name, program(at))
      runs(at, 'diff')
      has(look(at).files['a.txt'].text, '+another')
      at.git('config', '--unset', name)
    })
  }
})

on('r12_a_merge_driver_also_of_a_change_that_is_in', (at) => {
  at.write('.gitattributes', '*.txt merge=ours-only\n')
  at.save('attributes')
  at.git('config', 'merge.ours-only.driver', program(at))
  const made = at.branch('feat/x', { 'a.txt': 'zero\none\ntwo\nthree\nfour\n' })
  at.write('a.txt', 'one\ntwo\nthree\nfour\nfive\n')
  at.save()
  runs(at, 'merge-tree', '--write-tree', 'main', 'feat/x')
  at.git('switch', '-q', 'feat/x')
  has(look(at)['not known'], 'merge driver')
  at.git('switch', '-q', 'main')
  at.git('merge', '-q', '--squash', 'feat/x', { ok: false })
  at.save('in, by a server that squashed it')
  rmSync(at.ran)
  runs(at, 'merge-tree', '--write-tree', 'main', 'feat/x')
  has(look(at, { commit: made })['not known'], 'merge driver')
  at.git('merge', '-q', '-m', 'in', 'feat/x', { ok: false })
  at.save('in')
  rmSync(at.ran)
  same(look(at, { commit: made }).merged, [at.commit('main^{tree}'), []])
})

on('r12_a_driver_with_the_name_of_one_of_git', (at) => {
  at.write('.gitattributes', '*.txt merge=union\n')
  at.save('attributes')
  at.git('config', 'merge.union.driver', program(at))
  const made = at.branch('feat/x', { 'a.txt': 'x\n' })
  at.write('a.txt', 'y\n')
  at.save()
  runs(at, 'merge-tree', '--write-tree', 'main', 'feat/x')
  has(look(at, { commit: made })['not known'], 'merge driver')
})

on('r12_a_filter_that_reads_or_that_stays_open', (at) => {
  at.write('.gitattributes', '*.big filter=kept\n')
  for (const [name, body] of [['filter.kept.clean', 'exit 0'], ['filter.kept.process', 'exit 1']]) {
    within(name, () => {
      at.git('config', name, program(at, body))
      at.git('config', 'filter.kept.required', 'true')
      at.write('x.big', 'text of ' + name)
      runs(at, 'add', '-A')
      same(each(look(at).unknown), ['x.big'])
      at.git('config', '--unset', name)
    })
  }
})

on('r12_a_filter_with_an_equals_sign_in_its_name', (at) => {
  at.write('.gitattributes', '*.big filter=a=b\n')
  at.write('x.big', 'text\n')
  at.git('config', 'filter.a=b.clean', program(at))
  runs(at, '-c', 'filter.a=b.clean=', 'add', '-A')
  same(each(look(at).unknown), ['x.big'])
})

// The attributes can be others a moment after they were asked.
on('r12_a_filter_is_also_off_for_a_file_that_would_be_read', (at) => {
  at.write('.gitattributes', '*.big filter=a=b\n*.huge filter=kept\n')
  for (const name of ['a=b.clean', 'kept.process']) {
    at.git('config', 'filter.' + name, program(at, 'exit 1'))
    at.git('config', `filter.${before(name, '.')}.required`, 'true')
  }
  for (const name of ['x.big', 'x.huge']) {
    at.write(name, 'text\n')
    runs(at, 'hash-object', name)
    const said = at.ask({ folder: at.shop, inside: ['hash-object', name] })
    same([said, existsSync(at.ran)], [at.git('hash-object', '--no-filters', name), false])
  }
})

on('r12_a_filter_of_the_settings_of_the_person', (at) => {
  at.write('.gitattributes', '*.big filter=kept\n')
  at.write('x.big', 'text\n')
  at.write('.gitconfig', `[filter "kept"]\n\tclean = ${program(at)}\n`, at.home)
  at.sh(['git', 'add', '-A'], { cwd: at.shop, env: { ...at.env, HOME: at.home, GIT_CONFIG_GLOBAL: join(at.home, '.gitconfig') } })
  yes(existsSync(at.ran))
  rmSync(at.ran)
  same(each(look(at).unknown), ['x.big'])
})

on('r12_the_settings_of_a_submodule_and_of_a_repository_inside', (at) => {
  const made = join(at.root, 'part')
  mkdirSync(made)
  at.git('init', '-q', '-b', 'main', { cwd: made })
  at.write('.gitattributes', '* filter=kept\n', made)
  at.write('inside.txt', 'text\n', made)
  at.save({ cwd: made })
  at.git('-c', 'protocol.file.allow=always', 'submodule', '--quiet', 'add', made, 'part')
  at.first = at.save('part')
  cpSync(made, join(at.shop, 'apart'), { recursive: true })
  for (const folder of [join(at.shop, 'part'), join(at.shop, 'apart')]) {
    at.git('config', 'filter.kept.clean', program(at), { cwd: folder })
    at.git('config', 'core.fsmonitor', program(at, 'exit 1'), { cwd: folder })
    at.write('inside.txt', 'texts\n', folder)
  }
  runs(at, 'status')
  const seen = look(at)
  same([seen.submodules, each(seen.unknown), seen.files], [['part'], ['apart'], {}])
})

on('r12_r13_an_object_that_is_missing_is_not_asked_of_the_server', (at) => {
  for (const [name, value] of [['remote.origin.url', 'ssh://nowhere/x'], ['remote.origin.promisor', 'true'], ['core.repositoryFormatVersion', '1'], ['extensions.partialClone', 'origin'], ['core.sshCommand', program(at, 'exit 1')]]) {
    at.git('config', name, value)
  }
  runs(at, 'cat-file', '-p', '1'.repeat(40))
  fails(() => at.ask({ before: at.first, after: '1'.repeat(40) }), /git diff-tree: /)
  fails(() => at.ask({ folder: at.shop, inside: ['cat-file', '-p', '1'.repeat(40)] }), /git cat-file: /)
  no(existsSync(at.ran))
  const blob = at.commit('HEAD:b.txt')
  rmSync(join(at.shop, '.git/objects', blob.slice(0, 2), blob.slice(2)))
  runs(at, 'cat-file', '-p', blob)
  at.write('a.txt', 'x\n')
  same(each(look(at).files), ['a.txt'])
  at.write('b.txt', 'x\n')
  fails(() => look(at), /git diff-tree: /)
  no(existsSync(at.ran))
})

// Needs `core.useReplaceRefs` off: in Git 2.39 a project that sets it wins over GIT_NO_REPLACE_OBJECTS.
on('r11_a_tree_is_the_one_of_its_commit_and_no_replacement', (at) => {
  at.write('a.txt', 'another\n')
  const [other, tree] = [at.save('other'), at.commit(at.first + '^{tree}')]
  const listed = at.git('ls-tree', '-r', tree)
  at.git('config', 'core.useReplaceRefs', 'true')
  at.git('replace', tree, at.commit(other + '^{tree}'))
  differs(at.git('ls-tree', '-r', tree), listed) // planted well
  same(at.ask({ folder: at.shop, inside: ['ls-tree', '-r', tree] }), listed)
})

on('r12_the_folder_that_is_looked_at_is_not_another_that_the_settings_name', (at) => {
  at.git('config', 'core.worktree', at.root)
  fails(() => at.ask({ folder: at.shop, head: at.first }), /core.worktree/)
})

on('r12_what_the_environment_says_of_git_is_not_heard', (at) => {
  at.write('a.txt', 'another\n')
  const env = { GIT_EXTERNAL_DIFF: program(at), GIT_DIR: '/nowhere', GIT_INDEX_FILE: '/nowhere', GIT_TRACE: at.ran }
  has(look(at, { env }).files['a.txt'].text, '+another')
})
