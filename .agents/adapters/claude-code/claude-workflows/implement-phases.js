export const meta = {
  name: 'implement-phases',
  description: 'Build approved features one phase per fresh sub-agent; next-phase validates each phase before the next',
  whenToUse: 'A feature is in_progress with an approved spec. Args: {features: ["FEAT-007", {id: "FEAT-008", workdir: "/abs/worktree"}], max_parallel: 2}',
  phases: [
    { title: 'Step', detail: 'next-phase: run the phase checks and say what comes next', model: 'haiku' },
    { title: 'Build', detail: 'one fresh sub-agent per phase, or per fix of a phase' },
  ],
}

const input = typeof args === 'string' || Array.isArray(args) ? { features: [].concat(args) } : (args || {})
const features = (input.features || []).map(f => (typeof f === 'string' ? { id: f } : f))
if (!features.length) {
  throw new Error('pass args such as {features: ["FEAT-007", {id: "FEAT-008", workdir: "/abs/worktree", light: [4]}]}')
}
const LIGHT_MODEL = input.light_model || 'sonnet'
const MAX_ROUNDS = input.max_rounds || 40
const MAX_PARALLEL = Math.max(1, input.max_parallel || 2)
const STEP_ATTEMPTS = Math.max(1, input.step_attempts || 4)
const WHERE = input.root ? 'in ' + input.root : 'in the repository root you start in'
const shared = features.filter(f => !f.workdir)
if (features.length > 1 && shared.length > 1) {
  log('warning: ' + shared.map(f => f.id).join(', ') + ' share one checkout; give each a git worktree as workdir')
}

const STEP = {
  type: 'object',
  properties: {
    state: { type: 'string', enum: ['build', 'fix', 'done', 'error'] },
    phase: { type: 'integer' },
    phases: { type: 'integer' },
    title: { type: 'string' },
    agent: { type: 'string' },
    light: { type: 'boolean' },
    open_tasks: { type: 'array', items: { type: 'string' } },
    findings: { type: 'array', items: { type: 'string' } },
    error: { type: 'string' },
  },
  required: ['state'],
}

function quote(value) {
  return "'" + String(value).replace(/'/g, "'\"'\"'") + "'"
}

function command(f, extra) {
  return './.agents/bootstrap.sh next-phase --feature-id ' + quote(f.id) +
    (f.workdir ? ' --workdir ' + quote(f.workdir) : '') + extra
}

function step(f) {
  return agent(
    'Run this command ' + WHERE + ', exactly once, and return the fields of the JSON it prints, unchanged. ' +
      'Change nothing, run nothing else and do not interpret the result:\n\n    ' + command(f, ' --json --no-brief') +
      '\n\nIt runs the phase checks, which can be slow on a cold build: run it in the foreground with the ' +
      'longest timeout your shell allows. If it has not exited when that timeout ends, return state "error" ' +
      'with error "timeout" (work it compiled is kept, so the next attempt goes further). ' +
      'Never start a second copy. ' +
      'If it exits non-zero or prints no JSON, return state "error" with what it printed.',
    { label: f.id + ' · next', phase: 'Step', schema: STEP, model: 'haiku', effort: 'low' })
}

async function build(f, s, retry) {
  const prompt = 'You are a fresh worker on ' + f.id + '. Run this command ' + WHERE +
    ' and take its output as your whole brief:\n\n    ' + command(f, '') +
    '\n\nIt should say "next: ' + s.state + '" for phase ' + s.phase + '/' + s.phases + ' (' + s.title + '); ' +
    'if it says anything else, stop and report what it says. Do what the brief asks and nothing more: ' +
    'one phase, or one fix. End with the short report the brief asks for.'
  const options = { label: f.id + ' · ' + s.state + ' ' + s.phase + '/' + s.phases, phase: 'Build' }
  if (s.state === 'build' && (s.light || (f.light || []).includes(s.phase))) options.model = LIGHT_MODEL
  if (s.state === 'fix' && !retry) options.model = LIGHT_MODEL
  const role = f.agent === undefined ? s.agent : f.agent
  if (role) {
    try {
      return await agent(prompt, Object.assign({ agentType: role }, options))
    } catch (error) {
      log(f.id + ': no sub-agent type ' + role + ' (' + error + '); using the default worker')
    }
  }
  return agent(prompt, options)
}

async function run(f) {
  const steps = []
  let last = ''
  let repeats = 0
  for (let round = 1; round <= MAX_ROUNDS; round++) {
    let s = await step(f)
    for (let attempt = 2; s && s.state === 'error' && /timeout/i.test(s.error || '') && attempt <= STEP_ATTEMPTS; attempt++) {
      log(f.id + ': the phase checks outlasted the step (attempt ' + (attempt - 1) + '); running them again')
      s = await step(f)
    }
    if (!s || s.state === 'error') {
      return { feature: f.id, outcome: 'error', detail: s ? s.error : 'the step agent stopped', steps }
    }
    if (s.state === 'done') return { feature: f.id, outcome: 'done', steps }
    const key = [s.state, s.phase, (s.open_tasks || []).join(','), (s.findings || []).join('\n')].join('|')
    repeats = key === last ? repeats + 1 : 0
    last = key
    if (repeats >= 2) return { feature: f.id, outcome: 'stuck', at: s, steps }
    log(f.id + ': ' + s.state + ' phase ' + s.phase + '/' + s.phases + ' — ' + s.title)
    const report = await build(f, s, repeats > 0)
    steps.push({ step: s.state, phase: s.phase, title: s.title, report: report })
  }
  return { feature: f.id, outcome: 'out of rounds (' + MAX_ROUNDS + ')', steps }
}

const queue = features.slice()
const results = []
if (features.length > MAX_PARALLEL) {
  log('building ' + MAX_PARALLEL + ' features at a time (max_parallel); the rest wait their turn')
}
await parallel(Array.from({ length: Math.min(MAX_PARALLEL, features.length) }, () => async () => {
  while (queue.length) {
    const f = queue.shift()
    results.push(await run(f))
  }
}))
return results
