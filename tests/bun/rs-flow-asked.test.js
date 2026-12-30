// FEAT-024, T37 and T38; FEAT-025, T8. What an order may never decide, what was read before it is approved, and each command without its program.
import { beforeAll, expect } from 'bun:test'
import { chmodSync, existsSync, unlinkSync } from 'node:fs'
import { beside, MANIFEST, ready, runner, SOURCE, world } from './gates.js'

let program
beforeAll(() => { program = ready() }, 280_000)
const LIST = 'feature_list.json', SPEC = 'specs/F-1-one', PROOF = 'progress/proofs/one.json', EVENT = 'on_review_start'
const OFF = { approval: false, checks: false, merged: false, review: false }
const ID = ['--feature-id', 'F-1'], HUMAN = [...ID, '--reviewer=Éva', '--evidence-ref', 'réf'], HOOK = [...ID, '--event', EVENT]
const BLOCK = [...ID, '--target', 'blocked', '--reason=x']
const COMMANDS = {
  'spec-digest': ['--spec-dir', SPEC], 'workflow-check': [], 'workflow-validate': BLOCK, 'workflow-transition': BLOCK, 'workflow-approve': HUMAN,
  'workflow-review': [...HUMAN, '--decision', 'approved'], 'workflow-recover': [...HOOK, '--authorized-by=A', '--evidence-ref=x'], 'workflow-run-hook': HOOK,
}
const DECISIONS = [
  ['workflow-approve', HUMAN, 'approve a spec: the person does it, in the panel or in their own terminal'],
  ['workflow-review', [...HUMAN, '--decision=approved', '--d=waived', '--rea=small'], 'waive a review: the owner does it outside the order, in their own terminal or conversation'],
]
const said = (why) => `[FAIL] workflow: an order cannot ${why}`

function project() {
  const at = world()
  delete at.env.HARNESS_CHECK_SESSION
  at.setup([], { proofs: OFF })
  at.write(LIST, { features: [{ id: 'F-1', name: 'one', status: 'spec_ready' }] })
  for (const [name, text] of Object.entries({ requirements: 'requirements\n', design: 'design\n', tasks: '- [x] T1 one\n' })) at.write(`${SPEC}/${name}.md`, text)
  return at
}

beside('an_order_never_decides_and_is_told_before_anything_is_read', async () => {
  await using at = project()
  unlinkSync(at.path(SOURCE))
  await at.run(['mkfifo', SOURCE]) // who reads the program that is asked for would wait for ever
  at.write(MANIFEST, { team_policy: 'not-read' })
  const before = at.read(LIST)
  for (const order of ['0', '1', ' ', '$(printf "\\377")']) {
    for (const [command, words, why] of DECISIONS) {
      const ran = await at.run(['sh', '-c', `SMFF_ORDER="${order}"; export SMFF_ORDER; exec "$@"`, 'sh', program, command, '--root', '.', ...words], { code: 1 })
      expect([order, ran.out, ran.err]).toEqual([order, '', `${said(why)}\n`])
    }
  }
  expect([at.read(LIST), at.has('progress')]).toEqual([before, false])
})

beside('a_check_or_a_hook_that_an_order_starts_decides_nothing_either', async () => {
  await using at = project()
  const quoted = (word) => `'${word.replaceAll("'", "'\\''")}'`
  const lines = ['set -eu', 'test "$SMFF_ORDER" = ticket']
  for (const [command, words, why] of DECISIONS) {
    lines.push(`status=0; ${[program, command, '--root', '.', ...words].map(quoted).join(' ')} >out 2>err || status=$?`)
    lines.push(`test "$status" = 1 && test ! -s out && test "$(cat err)" = ${quoted(said(why))} || exit 9`)
  }
  at.write('hooks/fixture.sh', `#!/bin/false\n${lines.join('\n')}\necho ok >> reached\n`, 0o755)
  at.write('hooks/run-hooks.sh', runner(), 0o755)
  at.setup([{ id: 'inner', command: ['bash', 'hooks/fixture.sh'], required: true }], { proofs: OFF, hooks: [{ event: EVENT, script: 'hooks/fixture.sh', description: 'é | Ω', on_failure: 'error' }] })
  const before = at.json(LIST), order = { SMFF_ORDER: 'ticket' }
  expect((await at.smff('workflow-run-hook', ...HOOK, order)).err).toBe('')
  await at.smff('project-checks', '--fresh', order)
  expect(at.read('reached')).toBe('ok\nok\n')
  expect([at.json(LIST), at.has(PROOF)]).toEqual([before, false])
})

beside('only_the_text_that_was_read_is_approved', async () => {
  await using at = project()
  const { out: digest, err } = await at.smff('spec-digest', `--spec-d=${SPEC}`)
  expect(err).toBe('')
  const before = at.read(LIST), design = at.read(`${SPEC}/design.md`), words = [...HUMAN, `--spec-digest=${digest.trim()}`]
  at.write(`${SPEC}/design.md`, `${design}changed\n`)
  const no = await at.smff('workflow-approve', ...words, { code: 1 })
  expect([no.out, no.err, at.read(LIST)]).toEqual(['', expect.stringContaining('not the text that was read'), before])
  at.write(`${SPEC}/design.md`, design)
  const yes = await at.smff('workflow-approve', ...words), answer = JSON.parse(yes.out)
  expect([yes.err, answer.spec_digest]).toEqual(['', digest.trim()])
  expect(yes.out).toBe(`{${Object.keys(answer).sort().map((key) => `${JSON.stringify(key)}: ${JSON.stringify(answer[key])}`).join(', ')}}\n`)
  expect(at.json(LIST).features[0].spec_approval).toMatchObject({ reviewer: 'Éva', evidence_ref: 'réf', spec_digest: digest.trim() })
})

beside('without_its_program_no_command_of_the_states_answers_and_each_says_the_remedy', async () => {
  await using at = project()
  const before = at.read(LIST), source = at.read(SOURCE)
  const faults = {
    'is missing': () => unlinkSync(at.path(SOURCE)),
    'needs the program': () => at.write(SOURCE, `${'b'.repeat(64)}\n`),
    'was cut and not finished': () => { at.write(SOURCE, source); at.write('.harness/backups/one/journal.json', { state: 'started' }) },
  }
  for (const [why, make] of Object.entries(faults)) {
    make()
    for (const [command, words] of Object.entries(COMMANDS)) {
      const ran = await at.smff(command, ...words, { code: 2 })
      expect([command, ran.out, ran.err]).toEqual([command, '', expect.stringContaining(why)])
      expect(ran.err).toContain(why.startsWith('was cut') ? 'update-restore' : './rs/build.sh')
      expect([at.read(LIST), at.has('progress/work/.workflow.lock')]).toEqual([before, false])
    }
  }
})

// `team` was retired. While its policy is active, or its records are there, nothing changes, and the person is told what to do.
beside('a_project_with_a_team_policy_is_refused_and_told_what_to_do', async () => {
  await using at = project()
  const before = at.read(LIST), manifest = at.read(MANIFEST), block = ['workflow-transition', '--feature-id=F-1', '--target=blocked', '--reason=x']
  at.write(MANIFEST, { ...JSON.parse(manifest), team_policy: 'policy.json' })
  for (const words of [block, ['workflow-check'], ['workflow-approve', ...HUMAN]]) {
    const { err } = await at.smff(...words, { code: 1 })
    for (const word of ['`team` was retired', 'take `team_policy` out of .agents/agentic.json', 'progress/work/']) expect(err).toContain(word)
  }
  at.write(MANIFEST, manifest)
  at.write('progress/work/one.json', '{"status": "spec_ready"}')
  for (const words of [block, ['workflow-check']]) expect((await at.smff(...words, { code: 1 })).err).toContain('move them out of the project')
  expect(at.read(LIST)).toBe(before)
  expect((await at.smff('workflow-handoff', '--feature-id=F-1', { code: 1 })).err).toContain('was retired')
  unlinkSync(at.path('progress/work/one.json'))
  // Its name in the list of modules stops nothing.
  at.write(MANIFEST, { ...JSON.parse(manifest), modules: ['team'] })
  expect((await at.smff(...block)).err).toContain('Take it out of "modules"')
})
