// The first view: every project in a row, and in one list what waits for a person.
import { offer, several, tip } from './act.js';
import { adding, empty, leaving } from './add.js';
import { bars, el, fold, icon, its, part, press, remark, rich, sum as add, ticking } from './draw.js';
import { small as mapped } from './map.js';
import { page } from './play.js';
import { opens, waits } from './read.js';
import { count, dayOf, length, say, since, timeOf } from './text.js';

// The stages, in the order that a feature goes through them. `ready` is a spec that is approved and has not begun.
export const STAGES = [['pending', 'idea'], ['spec', 'doc'], ['approval', 'person'], ['ready', 'flag'], ['building', 'build'],
  ['review', 'eye'], ['verification', 'shield'], ['main', 'branch'], ['blocked', 'stop']];
const LAST = ['approval', 'moved', 'ask', 'talk']; // of what waits, these stop no work
const WAITING = { approval: 'person', moved: 'warn', blocked: 'stop', verification: 'cross', ask: 'ask', talk: 'ask' };
const UNREADABLE = ['absent', 'broken'];
export const lagging = ({ reading, late }) => (reading ? say('late.first') : late ? say('late', { time: timeOf(late) }) : null);
const FILES = 12; // of each count, the ones that are named

const opened = new Set(); // folders of the rows that the person opened
const order = new Map(); // folder -> its place, which stays while the page is open: no row moves under the hand

const short = (commit) => (commit || '').slice(0, 7);
const unreadable = (project) => !project.overview || project.problems.some((one) => UNREADABLE.includes(one.code));

/** The one worked on last goes first, as it was when it was first seen. */
function sorted(projects) {
  const last = (project) => project.overview?.commit?.at || 0;
  for (const project of [...projects].sort((one, other) => last(other) - last(one))) {
    if (!order.has(project.root)) order.set(project.root, order.size);
  }
  return [...projects].sort((one, other) => order.get(one.root) - order.get(other.root));
}

/** How many features are in each stage, with those of `approval` that have one apart. */
export function placed(project) {
  const { stages, blocked } = project.overview;
  const ready = project.features.filter((one) => one.approval && !one.approval.stale &&
    (one.status === 'blocked' ? one.blocked_from : one.status) === 'spec_ready').length;
  return { ...stages, approval: stages.approval - ready, ready, blocked };
}

function sentence(projects) {
  const read = projects.filter((one) => !unreadable(one));
  const unread = projects.length - read.length - projects.filter((one) => one.reading).length;
  const sum = (work) => add(read, work);
  const active = sum(({ overview: { stages } }) => stages.building + stages.review + stages.verification);
  const blocked = sum((one) => one.features.filter((item) => item.status === 'blocked' && item.blocked_from === 'in_progress').length);
  const ready = sum((one) => placed(one).ready);
  const pending = sum((one) => waits(one).length);
  const at = (state) => read.filter((one) => one.framework?.state === state).length;
  const compared = at('current') + at('behind');
  return el('h1.say', rich([
    count('say.projects', projects.length), count('say.active', active), blocked ? count('say.blocked', blocked) : '', ready ? count('say.ready', ready) : '', '.',
    unread ? count('say.unread', unread) : '',
    read.some((one) => !one.framework) ? say('say.comparing')
      : compared ? say('say.framework', { current: at('current'), behind: at('behind') }) : '',
    pending ? count('say.waiting', pending) : say('say.waiting.none')].join('')));
}

/** What goes from where it was when another one comes or leaves. */
const named = (key) => ({ 'data-key': key, 'data-fly': key });

function waiting(projects, now) {
  const all = projects.flatMap((project) => waits(project).map((one) => ({ ...one, project })))
    .sort((one, other) => LAST.includes(one.kind) - LAST.includes(other.kind) || (one.since ?? Infinity) - (other.since ?? Infinity) || 0);
  const when = (one) => (one.since === null ? say('waiting.undated')
    : say(one.source === 'deduced' ? 'waiting.deduced' : 'waiting.since', { when: since(one.since, now) }));
  return el('section.waiting', { 'aria-labelledby': 'waiting' },
    el('h2', { id: 'waiting' }, all.length ? say('waiting.title') : say('waiting.none')),
    el('p', all.length ? say('waiting.why') : say('waiting.none.why')),
    all.length > 0 && el('ol', { 'data-ground': 'waiting' }, all.map((one) => el('li', named([one.project.root, one.kind, one.id || one.feature, one.branch, one.commit].join('\n')),
      icon(WAITING[one.kind], one.kind),
      el('div', el('b', opens(one.project, one, one.title || one.feature || one.branch || short(one.commit))),
        el('span', say(`waiting.${one.kind}`), ' · ', one.project.name, ' · ', when(one)))))));
}

/** A column of a row: its name is above it in a wide window, and beside it in a narrow one. */
const fact = (kind, name, ...said) => el('div', { class: `fact ${kind}` }, el('span.label', name), el('div', said));
const line = (mark, kind, text) => el('span.line', mark && icon(mark, kind), el('span', text));
const small = (...text) => el('small', text);

function verification({ last, running, interrupted, unknown, queued }, now, checked) {
  const said = [];
  const open = (list) => list.find((one) => !last || one.from > last.to);
  if (running.length) {
    said.push(el('span.line', icon('work', 'turning'), el('span', say('act.running'), ' ', ticking(running[0].from, now))));
    if (last) said.push(small(say(`verification.before.${last.result === 'fail' ? 'fail' : 'pass'}`)));
  } else if (open(interrupted)) {
    said.push(line('cross', 'bad', say('verification.interrupted')), small(since(open(interrupted).from, now)));
  } else if (open(unknown)) {
    said.push(line('unknown', null, say('verification.unknown')), small(since(open(unknown).from, now)));
  } else if (last) {
    const [good, part, old] = [last.result !== 'fail', last.result === 'zones', checked === false]; // whether the main line has newer commits without a result
    said.push(line(good ? 'check' : 'cross', good ? (old && !part ? null : 'good') : 'bad', say(`verification.${part ? 'zones' : last.result + (old ? '.old' : '')}`)),
      small(since(last.to, now)));
  } else {
    said.push(el('span.line.quiet', say('source.null')));
  }
  if (queued) said.push(small(count('verification.queued', queued)));
  return said;
}

function framework(state) {
  if (!state) return el('span.line.quiet', say('framework.comparing'));
  const marks = { current: ['check', 'good'], behind: ['down', null], origin: ['origin', null] };
  const [mark, kind] = marks[state.state] || [null, null];
  return [marks[state.state] ? line(mark, kind, say(`framework.${state.state}`))
    : el('span.line.quiet', say(`framework.${state.state}`)),
  state.behind > 0 && small(count(state.state === 'behind' ? 'framework.files' : 'framework.differ', state.behind)),
  state.changed > 0 && small(count('framework.changed', state.changed)),
  state.unknown > 0 && small(count('framework.unknown', state.unknown))];
}

const total = (days) => add(days, Number);

function dayNames(days, now) {
  return days.map((_, index) => {
    const date = new Date(now * 1000);
    date.setDate(date.getDate() - (days.length - 1 - index));
    return dayOf(date.getTime() / 1000);
  });
}

function rhythm({ git, overview: { commits: days } }, most, now) {
  if (!days) return el('span.line.quiet', say(git === false ? 'days.none' : 'detail.unread'));
  const names = dayNames(days, now);
  return [bars(days, most, count('days.name', total(days)), (index) => count('days.day', days[index], { day: names[index] })),
    small(count('days.commits', total(days)))];
}

function meta({ git, overview }, now) {
  if (git === false) return say('git.none');
  const edited = overview.uncommitted;
  return [el('span', overview.commit ? say('commit.last', { when: since(overview.commit.at, now) }) : say(overview.commits ? 'commit.none' : 'commit.unread')),
    el('span', edited === null ? say('uncommitted.unknown') : edited ? count('uncommitted', edited) : say('uncommitted.none'))];
}

/** That the stage of some features is not known. */
export function unplaced({ overview, features, moments }) {
  const unknown = overview?.stages.unknown;
  const lost = unknown > 0 && features.filter((one) => !moments[one.key]?.at(-1)?.stage)
    .map((one) => `"${(one.status === 'blocked' && one.blocked_from) || one.status}"`);
  return unknown > 0 && remark('unknown', count('stage.unknown', unknown, { status: [...new Set(lost)].join(', ') }));
}

function remarks(project) {
  const [first, ...rest] = project.problems;
  const late = lagging(project);
  return [late && remark('work', late), first && remark('warn', say(`problem.${first.code}`), rest.length > 0 && [' ', count('problem.more', rest.length)], '.'), unplaced(project)];
}

function files(key, state) {
  const paths = state.files?.[key] || [];
  return state[key] > 0 && fold(key, key === 'behind' && state.state !== key ? count('framework.differ', state[key]) : count(`detail.${key}`, state[key]),
    el('ul.files', paths.slice(0, FILES).map((path) => el('li', el('code', path))),
      state[key] > FILES && el('li', say('more', { n: state[key] - Math.min(FILES, paths.length) }))));
}

const placedAt = (id, branch, when) => say(branch ? 'detail.commit.where' : 'detail.commit.apart', { id: short(id), branch, when });

function verified({ last, running }, now) {
  const open = running.map((one) => el('p', placedAt(one.commit, one.branch, say('detail.verification.open', { when: since(one.from, now) }))));
  return last ? [open, el('p', placedAt(last.commit, last.branch, since(last.to, now)),
    last.from !== null && last.to !== null && say('detail.verification.took', { time: length(last.to - last.from) }))]
    : open.length ? open : el('p', say('detail.verification.none'));
}

/** The features with their stage, and the way to their texts; those of the main line, folded. */
function features(project) {
  const [main, rest] = [[], []];
  for (const item of project.features) {
    const last = (project.moments[item.key] || []).at(-1)?.stage;
    const stage = item.status === 'blocked' ? 'blocked' : last === 'approval' && item.approval && !item.approval.stale ? 'ready' : last;
    const [, mark] = STAGES.find(([name]) => name === stage) || [null, 'unknown'];
    (stage === 'main' ? main : rest).push(el('li', { 'data-key': item.key }, icon(mark), el('div', null,
      opens(project, { feature: item.key }, item.title || item.key), small(stage && [say(`stage.${stage}`), ' · '], item.key))));
  }
  return el('section.features', el('h3', say('detail.features')), el('ul', rest),
    main.length > 0 && fold(null, say('detail.features.main', { n: main.length }), el('ul', main)));
}

function detail(project, id, now) {
  const { overview, framework: state } = project;
  const read = !unreadable(project);
  const trees = read ? project.worktrees.filter((one) => one.uncommitted !== 0) : []; // null is one that was not read
  const days = overview?.commits;
  const known = project.problems.filter((one) => one.code !== 'absent'); // that one is said with the folder
  const skipped = total(Object.values(project.skipped || {}));
  return el('div.detail', { id }, page.talk?.(its(project.root)),
    read && [project.features.length > 0 && features(project),
      overview.commit && part(say('detail.commit'), el('p.strong', overview.commit.text),
        el('p', placedAt(overview.commit.id, overview.commit.on, since(overview.commit.at, now)))),
      part(say('event.verification'), verified(overview.verification, now), tip(project)),
      project.git && part(say('detail.uncommitted'), !trees.length ? el('p', say('uncommitted.none')) : el('dl.pairs', trees.map((tree) => el('div', null,
        el('dt', tree.branch || tree.name),
        el('dd', !tree.there ? say('detail.gone') : tree.uncommitted === null ? say('detail.unread') : tree.uncommitted))))),
      state && part(say('column.framework'), el('p', state.version ? say('detail.framework.version', state)
        : state.state === 'no record' ? say('framework.unrecorded.why') : state.why || say(`framework.${state.state}`)),
      ['behind', 'changed', 'unknown'].map((key) => files(key, state)), offer(project, true)),
      days && part(say('detail.days'), el('ol.days', dayNames(days, now).map((name, index) =>
        el('li', { class: days[index] ? null : 'quiet' }, el('span', name), el('b', days[index])))))],
    part(say('detail.folder'), el('p', el('code', project.root)),
      project.problems.some((one) => one.code === 'absent') && el('p', say('problem.absent.why')), leaving(project)),
    (known.length > 0 || skipped > 0) && part(say('detail.problems'),
      known.map((one) => el('p', say(`problem.${one.code}`), ': ', one.why,
        one.where && one.where !== project.root && [' ', el('code', one.where)])),
      skipped > 0 && el('p', count('detail.skipped', skipped))));
}

function row(project, index, most, now) {
  const open = opened.has(project.root);
  const read = !unreadable(project);
  const { overview } = project;
  const id = `detail-${index}`;
  const places = read && placed(project);
  return el('li', { class: read ? 'project' : 'project unread', 'data-key': project.root },
    el('div', { class: read ? 'who mapped' : 'who' },
      el('h3', press('open', { 'data-root': project.root, 'aria-expanded': open,
        'aria-controls': open ? id : null }, project.name, icon('open'))),
      read && [el('p.meta', meta(project, now)), overview.working > 0 && el('p.working', press('team', { 'data-root': project.root }, icon('work', 'turning'), count('working', overview.working))), mapped(project)]),
    read && (project.features.length ? el('dl.stages', STAGES.map(([stage, mark]) =>
      el('div', { class: places[stage] ? `stage ${stage}` : 'stage zero' },
        el('dt', icon(mark), say(`stage.${stage}`)), el('dd', places[stage]))))
      : el('p.stages.none', say('features.none'))),
    read && [fact('verified', say('column.verification'), verification(overview.verification, now, project.checks)),
      fact('framework', say('column.framework'), framework(project.framework), offer(project)),
      fact('rhythm', say('column.days'), rhythm(project, most, now))],
    remarks(project),
    open && detail(project, id, now));
}

const head = () => el('div.head', { 'aria-hidden': 'true' }, el('span.left', say('fact.project')),
  STAGES.map(([stage, mark]) => el('span', icon(mark), say(`stage.${stage}`))),
  ['column.verification', 'column.framework', 'column.days'].map((key) => el('span.left', say(key))));

export function projects(data, now) {
  const all = sorted(data.projects);
  const most = Math.max(1, ...all.flatMap((one) => one.overview?.commits || []));
  return [el('div.first', sentence(all), waiting(all, now),
    el('section.list', { 'aria-label': say('projects.title') }, empty(), several(all, adding()), el('div.table', head(),
      el('ul', all.map((project, index) => row(project, index, most, now))))))];
}

export const acts = {
  open({ root }) {
    if (!opened.delete(root)) opened.add(root);
  },
};
