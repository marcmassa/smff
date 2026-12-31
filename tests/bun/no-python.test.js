// FEAT-025, T51: SMFF has no Python of its own, in this checkout nor in what `export` writes, and nothing sends to what was deleted.
import { afterAll, expect, test } from 'bun:test'
import { lstatSync, mkdtempSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { build } from './built.js'
import { ROOT } from './git.js'

const DELETED = `
  activity affected approval approval_managed build_loop capabilities check_groups check_inputs check_pace check_plan check_resources
  check_run check_work classification continuous create create_files digest digest_extract digest_md digest_trace emit events evidence export
  git_candidate git_state github_api handoffs impl_log install_record integrate inventory optional order_clis order_files order_follow
  order_left order_new order_processes order_record order_run order_shown orders ownership panel panel_actions panel_add panel_create
  panel_decide panel_documents panel_features panel_files panel_framework panel_git panel_hooks panel_lines panel_list panel_look
  panel_measures panel_model panel_modules panel_open panel_orders panel_projects panel_read panel_run panel_swarm panel_update pending
  profile_report project-detect proof_code proof_places proof_runs proofs provider_review quality release removal render render_adapters
  render_core render_export render_init render_init_apply render_install render_record render_scaffold reports run_end safe_fs session_brief
  spec_check spec_paths spec_text stacks team_policy telemetry test_reports token_limit trace trusted_candidate trusted_verify update
  update_files update_journal update_modules update_render update_text verify work_brief workflow workflow_check workflow_cli
  workflow_commands workflow_io workflow_managed workflow_ops workflow_state workflow_store workflow_updates`.trim().split(/\s+/)
const NAMES = new RegExp(`python3|\\b(?:${DELETED.join('|')})\\.py\\b|adapters/_common|panel-rs|ported\\.txt|check_resources|test_\\w+\\.py`, 'g')

// What may still say it, and why. A line that is no longer needed fails too.
const HISTORY = /^(specs|progress|releases)\/|^(CHANGELOG\.md|feature_list\.json)$/ // what was done, as it was
const ALLOWED = {
  // The Python of a project, which its checks run.
  'docs/quality-checks.md': 'the checks of a project in Python', 'docs/sdd.md': 'tests of a project in Python, as examples',
  'rs/checks/src/phase_tasks.rs': 'what a project in Python can declare', 'rs/checks/src/quality_files.rs': 'the checks of the Python files of a project',
  'rs/desk/src/bridge.rs': 'programs that an order can start',
  // A project of the version of before: it is read, updated, and can come back.
  'docs/maintenance.md': 'what changes for it', 'docs/panel.md': 'its own commands need it', 'rs/held/src/words.rs': 'its orders and verifications, by their words',
  'rs/orders/tests/unit/words.rs': 'the same', 'rs/panel/src/decision.rs': 'how its states are asked', 'rs/panel/src/hooks.rs': 'who writes its log',
  'rs/panel/tests/unit/hooks.rs': 'the same', 'rs/panel/src/project_fields.rs': 'whether it verifies merges', 'rs/panel/src/tip.rs': 'the same',
  'rs/update/src/calls.rs': 'what calls it from its hooks and its CI', 'rs/update/src/notes.rs': 'how it is known', 'rs/update/src/rendered.rs': 'the templates that it had',
  'tests/bun/going.js': 'one of them', 'tests/bun/going.test.js': 'one of them',
  'tests/bun/rs-panel.js': 'one of them', 'tests/bun/update.test.js': 'one of them', 'tests/bun/update-answers.test.js': 'one of them', 'tests/bun/update-beside.test.js': 'one of them',
  // A process with this name does not say which CLI it runs.
  'rs/log/src/processes.rs': 'a runtime that CLIs share',
  // Tests that nobody calls it, and this one.
  'tests/bun/switch.js': 'a false one that has to stay unasked', 'tests/bun/no-python.test.js': 'the names',
}

const place = mkdtempSync(join(tmpdir(), 'no-python-'))
afterAll(() => rmSync(place, { recursive: true, force: true }))
const said = (root, names) => {
  const found = {}
  for (const name of names) {
    if (!lstatSync(join(root, name)).isFile()) continue
    const words = [...new Set(readFileSync(join(root, name), 'utf8').match(NAMES) ?? [])]
    if (words.length) found[name] = words.sort().join(' ')
  }
  return found
}
const others = (found) => Object.fromEntries(Object.entries(found).filter(([name]) => !(name in ALLOWED)))
const python = (names) => names.filter((name) => /\.(py|pyc|pyi)$/.test(name))

test('t51 this checkout has no Python, and names none that is gone', () => {
  const listed = Bun.spawnSync(['git', 'ls-files', '-co', '--exclude-standard', '-z'], { cwd: ROOT }).stdout.toString().split('\0')
  const names = [...new Set(listed)].filter((name) => name && !HISTORY.test(name) && lstatSync(join(ROOT, name), { throwIfNoEntry: false }))
  expect(names.length).toBeGreaterThan(400)
  expect(python(names)).toEqual([])
  const found = said(ROOT, names)
  expect(others(found)).toEqual({})
  expect(Object.keys(ALLOWED).filter((name) => !(name in found))).toEqual([])
})

test('t51 an exported project has no Python of SMFF, and names none', () => {
  const to = join(place, 'project'), ran = Bun.spawnSync([build(), 'export', '--root', ROOT, to])
  expect([ran.exitCode, ran.stderr.toString()]).toEqual([0, ''])
  const names = readdirSync(to, { recursive: true }).map(String)
  expect(names.length).toBeGreaterThan(100)
  expect(python(names)).toEqual([])
  expect(others(said(to, names))).toEqual({})
}, 280_000)
