// `changes` as a module (R14): it is small, it needs only `program`, and in a project the launcher runs it with the program that it asks for.
import { statSync } from 'node:fs'
import { ROOT, has, join, on, same, split, text, yes } from './changes.js'
import { stored } from './switch.js'

const BOOT = '.agents/bootstrap.sh'

function boot(at, project, ...given) {
  const [args, { code = 0 }] = split(given)
  const done = at.sh(['bash', join(project, BOOT), ...args], { cwd: at.root, ok: false, env: { ...at.env, HOME: at.home, TMPDIR: at.tmp, SMFF_PROGRAMS: join(at.root, 'store') } })
  same(done.code, code, done.out + done.err)
  return code ? done.err : done.out
}

function exported(at, modules) {
  const project = join(at.root, modules.replaceAll(',', '-'))
  at.sh([at.smff, 'export', '--root', ROOT, project, '--modules', modules], { cwd: ROOT })
  at.git('init', '-q', '-b', 'main', { cwd: project })
  at.save({ cwd: project })
  return project
}

const store = (at, project) => stored(join(at.root, 'store'), at.smff, text(join(project, '.agents/program/source')).split(/\s/)[0])

on('r14_it_is_small_and_needs_only_the_program', (at) => {
  const entry = JSON.parse(text(join(ROOT, '.agents/schemas/modules.json'))).modules.changes
  same([entry.needs, entry.paths, entry.settings], [['program'], ['docs/changes.md'], []])
  yes(statSync(join(ROOT, 'docs/changes.md')).size <= 8000)
})

on('r14_a_project_runs_it_with_the_program_of_its_version_or_says_what_is_missing', (at) => {
  const project = exported(at, 'program,changes')
  has(boot(at, project, 'changes', { code: 2 }), 'No program was run: this version is not built here')
  store(at, project)
  has(boot(at, project, 'changes'), 'Nothing is seen that waits to enter main')
  at.write('new file.txt', 'x\n', project)
  const said = boot(at, project, 'changes', 'main', '--diff', '--file=new file.txt')
  has(said, '+x\n')
  has(boot(at, project, 'changes', '--none', { code: 1 }), 'Usage:')
})

on('r14_without_the_module_it_is_said_which_one_is_missing', (at) => {
  const project = exported(at, 'program')
  same(JSON.parse(text(join(project, '.agents/agentic.json'))).modules, ['program'])
  store(at, project)
  has(boot(at, project, 'changes', { code: 2 }), "changes needs the module 'changes', which is not installed")
})
