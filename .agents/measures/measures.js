// The view Measures: the twelve measures of one project, several or all, each with its value, its chart, the record that it comes
// from and the same as a table. One without a record is said apart, with what would give it.
import { buckets, lying, nameOf, standing } from '../chart.js';
import { chip, el, icon, rich, sum, table as draw } from '../draw.js';
import { KINDS } from '../place.js';
import { clockwork, page, plug, waiting } from '../play.js';
import { count, dateOf, has, length, momentOf, say } from '../text.js';
import { TEXT } from './text-measures.js';

// The parts of the view, with their measures in the order in which they matter.
const PARTS = { flow: ['lead', 'verification', 'merges', 'approval', 'rounds'], tests: ['test_time', 'unstable', 'faults', 'requirements', 'escaped'],
  pace: ['rhythm', 'agents'] };
const BETTER = { lead: 'less', approval: 'less', rounds: 'less', verification: 'more', test_time: 'less', unstable: 'less', requirements: 'more', escaped: 'less', faults: 'more' };
const FEW = 6; // bars that lie, with a name each; the table has them all
const RESULTS = { pass: ['check', 'good'], fail: ['cross', 'bad'] };

const tables = new Set(); // measures that the person sees as a table
let read = { mark: null, projects: [] };
const time = clockwork('measures', () => ({}));
export const acts = { 'measures-choose': time.acts['measures-choose'], 'measures-table': ({ id }) => { if (!tables.delete(id)) tables.add(id); } };

export async function numbers(data) {
  const mark = data.projects.map((one) => [one.root, one.marks?.measures].join('\n')).join('\n');
  if (mark === read.mark) return;
  const said = await page.get('/measures');
  if (said) read = { mark, projects: said.projects };
}

/* Several projects as one */

function middle(rows) {
  const times = rows.map((one) => one.seconds).filter((one) => one !== null).sort((one, other) => one - other);
  const half = times.length >> 1;
  return times.length ? (times.length % 2 ? times[half] : (times[half - 1] + times[half]) / 2) : null;
}

/** Adds up the rows with the same `key`. */
function together(rows, key) {
  const found = new Map();
  for (const one of rows) {
    const there = found.get(one[key]);
    if (!there) found.set(one[key], { ...one });
    else for (const [name, value] of Object.entries(one)) if (name !== key && typeof value === 'number') there[name] += value;
  }
  return [...found.values()];
}

/**
 * Each measure of some projects `{ name, log, measures }`: { id: { value, rows, record, since, without } }. Numbers are added up and
 * times are the middle of all, never of the middles. Two folders of one repository, with the same `log`, count once. `without` has the
 * projects that have no record of it, and `value` is null when none has.
 */
export function combine(projects) {
  const all = projects.filter((one, index) => !one.log || projects.findIndex(({ log }) => log === one.log) === index);
  return Object.fromEntries((all[0]?.measures || []).map(({ id, record }, place) => {
    const found = all.map((of) => ({ of, ...of.measures[place] }));
    // No seeded fault says nothing of the tests.
    const known = found.filter((one) => one.value !== null && !(id === 'faults' && !one.value.all));
    const without = found.filter((one) => !known.includes(one)).map(({ of }) => of.name);
    if (!known.length) return [id, { id, record, value: null, rows: [], since: null, without }];
    const [{ value: first }] = known;
    let rows = known.flatMap(({ of, rows: some }) => some.map((one) => ({ ...one, of })));
    if (rows.every((one) => one.at !== undefined)) rows.sort((one, other) => one.at - other.at);
    if (id === 'rhythm') rows = together(rows, 'hour');
    if (id === 'agents') rows = [...together(rows.filter((one) => one.day), 'day').sort((one, other) => (one.day < other.day ? -1 : 1)), ...together(rows.filter((one) => one.type), 'type')];
    if (id === 'test_time') rows = [...rows.filter((one) => one.at).sort((one, other) => one.at - other.at), ...rows.filter((one) => one.test).sort((one, other) => other.seconds - one.seconds).slice(0, 10)];
    const value = Object.fromEntries(Object.keys(first).map((name) => [name, sum(known, (one) => one.value[name])]));
    if (known.length > 1 && ['lead', 'approval', 'verification'].includes(id)) value.seconds = middle(rows);
    if (id === 'agents') value.most = Math.max(...known.map((one) => one.value.most));
    const since = known.map((one) => one.since).filter((one) => one !== null);
    return [id, { id, record, value: known.length > 1 ? value : first, rows, since: since.length ? Math.min(...since) : null, without }];
  }));
}

/* What each one says: `big`, `more` below it, its charts, and its tables, [heads, rows] */

let [several, now] = [false, 0]; // whether there is more than one project, and the time of the drawing

/** A length, in days when it has some. */
const long = (seconds) => (seconds === null ? '—' : seconds < 172800 ? length(seconds) : say('days.long', { n: seconds / 86400 }));
const share = (n, all) => say('share', { n: Math.floor((n / all) * 100) }); // never 100 while one is missing
const some = (key, n) => n > 0 && say(key, { n });
const of = (n, all) => say('of', { n, all });
const short = (row) => row.commit?.slice(0, 7);
const titleOf = (row) => (row.features || [row.feature]).map((key) => row.of.features?.find((one) => one.key === key)?.title || key).join(', ') || short(row) || '—';
const typeOf = ({ type }) => (type === 'unknown' ? say('agent') : type);
const resultOf = ({ result }) => (RESULTS[result] ? say(`verification.${result}`) : say('source.null'));

const legend = (...all) => el('ul.legend', all.map(([kind, word, mark]) => el('li', mark ? icon(mark, kind) : el('i', { class: `key ${kind}` }), word)));
const named = (title, ...said) => el('div', el('h4', title), said);
/** Its first bars, each `[parts, what it says, notes, more]`, with the title of its feature when `more` has no other name. */
const bars = (id, rows, each, given, name = say(`m.${id}`)) => [lying(id, name, rows.slice(0, FEW).map((row) => {
  const [parts, said, notes = [], more] = each(row);
  return { name: more?.name ?? titleOf(row), parts, said, note: [...notes, several && row.of?.name].filter(Boolean).join(' · '), ...more };
}), given), rows.length > FEW && el('p.quiet', say('chart.few', { n: FEW, all: rows.length }))];
/** How many there were in each day, week, month or year, by kind. */
const past = (id, rows, parts) => standing(id, say(`m.${id}`), buckets(rows, now).map((one) => {
  const [some, name] = [parts(one.all), nameOf(one)];
  return { label: dateOf(one.from), parts: some, tip: [name, ...some.filter(([, n]) => n || some.length === 1).map(([, n, word]) => `${word}: ${n}`)].join('\n') };
}));

const moment = ({ at }) => (at === null ? '—' : momentOf(at));
const CELLS = { project: (row) => row.of.name, feature: (row) => (row.features?.length === 0 ? '—' : titleOf(row)), end: moment, merged: moment, approved: moment, length: (row) => long(row.seconds),
  failing: (row) => row.test, commit: short, kind: (row) => say(`kind.${row.kind}`), result: resultOf, hour: ({ hour }) => hours(hour), day: (row) => dateOf(row.at), type: typeOf, missed: (row) => row.all - row.caught,
  tested: (row) => row.tested ?? say('m.requirements.unknown'), missing: (row) => (row.tested === null ? null : row.missing.map((one) => `R${one}`).join(', ')) };
const hours = (n) => say('hours', { from: n, to: n + 1 });
const grid = (rows, ...names) => rows.length > 0 && [several && rows[0].of ? ['project', ...names] : names, rows];
const waits = ({ value, rows }, id, all, when) => ({ big: long(value.seconds), more: [say(`m.${id}.more`, { n: all })],
  charts: [bars(id, rows.toReversed(), (row) => [[['feature', row.seconds]], long(row.seconds), [dateOf(row.at)]], { middle: value.seconds }), el('p.quiet', say('chart.middle'))],
  tables: [grid(rows, 'feature', when, 'length')] });

const SAYS = {
  lead(one) {
    const said = waits(one, 'lead', one.value.merges, 'merged');
    return { ...said, more: [...said.more, some('m.lead.unknown', one.value.unknown)] };
  },
  approval: (one) => waits(one, 'approval', one.value.approvals, 'approved'),
  rounds: ({ value, rows }) => ({ big: say('m.rounds.big', { n: value.rounds / value.features }), more: [say('m.rounds.more', { n: value.repeated })],
    charts: [legend(['feature', say('col.rounds')], ['other', say('col.repeated')]), bars('rounds', rows.toReversed(), (row) => [[['feature', row.rounds], ['other', row.repeated]], `${row.rounds} + ${row.repeated}`, [],
      { tip: `${titleOf(row)}\n${say('col.rounds')}: ${row.rounds}\n${say('col.repeated')}: ${row.repeated}` }])],
    tables: [grid(rows, 'feature', 'rounds', 'repeated')] }),
  verification: ({ value, rows }) => ({ big: value.branches ? of(value.first, value.branches) : long(value.seconds),
    more: [value.branches > 0 && say('m.verification.first'), say('m.verification.more', { ...value, time: long(value.seconds) }), some('m.verification.unknown', value.unknown)],
    charts: [bars('verification', rows.toReversed(), (row) => [[[row.result === 'fail' ? 'bad' : 'feature', row.seconds || 0]], long(row.seconds), [row.at !== null && momentOf(row.at)],
      { name: resultOf(row), mark: RESULTS[row.result] || ['unknown'], tip: [resultOf(row), row.branch, short(row), long(row.seconds)].filter(Boolean).join('\n') }])],
    tables: [grid(rows, 'result', 'branch', 'commit', 'end', 'length')] }),
  merges: ({ value, rows }) => ({ big: String(rows.length), more: [some('m.merges.deduced', value.deduced)],
    charts: [legend(...Object.keys(KINDS).map((kind) => [kind, [say(`kind.${kind}`), ' ', el('b', rows.filter((row) => row.kind === kind).length)]])),
      past('merges', rows, (all) => Object.keys(KINDS).map((kind) => [kind, all.filter((row) => row.kind === kind).length, say(`kind.${kind}`)]))],
    tables: [grid(rows, 'kind', 'feature', 'merged', 'commit')] }),
  rhythm: ({ value, rows }) => ({ big: hours(rows.reduce((one, other) => (other.commits > one.commits ? other : one)).hour), more: [say('m.rhythm.more', { n: value.commits })],
    charts: [standing('rhythm', say('m.rhythm'), rows.map((row) => ({ label: `${row.hour} h`, parts: [['feature', row.commits]], tip: `${hours(row.hour)}\n${count('days.commits', row.commits)}` })))],
    tables: [grid(rows.map(({ hour, commits }) => ({ hour, commits })), 'hour', 'commits')] }),
  agents({ value, rows }) {
    const days = rows.filter((one) => one.day).map(({ day, agents }) => ({ agents, at: new Date(`${day}T12:00`) / 1000 }));
    const types = rows.filter((one) => one.type).map(({ of: _, ...one }) => one).sort((one, other) => other.seconds - one.seconds);
    return { big: say('m.agents.big', { n: value.agents }), more: [say(several ? 'm.agents.most' : 'm.agents.once', { n: value.most }), some('m.agents.unended', value.unended)],
      charts: [named(say('m.agents.days'), past('agents', days, (all) => [['feature', sum(all, (one) => one.agents), say('col.agents')]])),
        named(say('m.agents.types'), bars('types', types, (row) => [[['feature', row.seconds]], long(row.seconds), [say('days.agents', { n: row.agents })], { name: typeOf(row) }], {}, say('m.agents.types')))],
      tables: [grid(days, 'day', 'agents'), grid(types, 'type', 'agents', 'length')] };
  },
  test_time({ value, rows, failing }) {
    const [runs, slow] = [rows.filter((one) => one.at), rows.filter((one) => one.test)];
    const lasts = [...Map.groupBy(runs, (run) => `${run.of.name}\n${run.suite}`).values()].map((all) => ({ ...all.at(-1), before: all.at(-2)?.seconds })).sort((one, other) => other.seconds - one.seconds);
    const time_ = (row) => [['feature', row.seconds]];
    return { big: long(value.seconds), more: [say('m.test_time.more', { n: value.suites }), say('m.test_time.failed', { n: sum(lasts, (one) => one.failed || 0) })],
      charts: [failing.length > 0 && named(say('col.failing'), el('ul.marks', failing.slice(0, FEW).map((one) => el('li', icon('cross', 'bad'), el('span', one.test, el('small', one.suite)))),
        failing.length > FEW && el('li', say('more', { n: failing.length - FEW })))),
      named(say('m.test_time.suites'), bars('suites', lasts, (run) => [time_(run), long(run.seconds), [run.tests !== null && say('tests', { n: run.tests }), some('m.test_time.failed', run.failed), run.before !== undefined && say('m.test_time.before', { time: long(run.before) })],
        { name: run.suite, mark: run.failed > 0 ? RESULTS.fail : run.failed === null ? ['unknown'] : RESULTS.pass }], {}, say('m.test_time.suites'))),
      slow.length > 0 && named(say('m.test_time.slowest'), bars('slowest', slow, (one) => [time_(one), long(one.seconds), [one.suite], { name: one.test }], {}, say('m.test_time.slowest')))],
      tables: [grid(runs.toReversed(), 'suite', 'end', 'length', 'tests', 'failed', 'skipped'), grid(slow, 'test', 'suite', 'length'), grid(failing, 'failing', 'suite')] };
  },
  unstable: ({ value, rows }) => ({ big: String(value.tests), more: [say('m.unstable.more', { n: value.compared })],
    charts: [rows.length > 0 && [legend(['bad', say('col.failed'), 'cross'], ['feature', say('col.passed')]), bars('unstable', rows, (row) => [[['bad', row.failed], ['feature', row.passed]], of(row.failed, row.failed + row.passed), [row.suite],
      { name: row.test, tip: `${row.test}\n${say('col.failed')}: ${row.failed}\n${say('col.passed')}: ${row.passed}` }])]],
    tables: [grid(rows, 'test', 'suite', 'failed', 'passed')] }),
  requirements({ value, rows }) {
    const all = rows.filter((row) => row.tested !== null).sort((one, other) => one.tested / one.all - other.tested / other.all);
    const known = sum(all, (row) => row.all);
    return { big: known ? share(value.tested, known) : '—', more: [known > 0 && say('m.requirements.more', { n: value.tested, all: known }), some('m.requirements.unread', value.unread)],
      charts: [all.length > 0 && bars('requirements', all, (row) => [[['feature', row.tested / row.all]], of(row.tested, row.all), [row.missing.length > 0 && say('m.requirements.missing', { names: row.missing.slice(0, 6).map((one) => `R${one}`).join(', ') + (row.missing.length > 6 ? '…' : '') })]], { most: 1 })],
      tables: [grid(rows, 'feature', 'all', 'tested', 'missing')] };
  },
  escaped: ({ value, rows }) => ({ big: String(value.fixes), more: [say('m.escaped.more', { n: value.features })],
    charts: [rows.length > 0 && past('escaped', rows, (all) => [['fix', all.length, say('kind.fix')]])], tables: [grid(rows, 'merged', 'commit', 'feature')] }),
  faults: ({ value, rows }) => ({ big: share(value.caught, value.all), more: [say('m.faults.more', { n: value.caught, all: value.all })],
    charts: [bars('faults', rows.toReversed(), (row) => [[['feature', row.all ? row.caught / row.all : 0]], row.all ? of(row.caught, row.all) : '—', [], { name: momentOf(row.at) }], { most: 1 })],
    tables: [grid(rows, 'end', 'caught', 'missed')] }),
};

const table = ([names, rows], label) => el('div.wide', { tabindex: 0, role: 'group', 'aria-label': label }, draw(names.map((one) => say(has(`col.${one}`) ? `col.${one}` : `fact.${one}`)),
  rows.map((row) => names.map((one) => String((CELLS[one] ? CELLS[one](row) : row[one]) ?? '') || '—'))));

function card(one) {
  const { id, record, since, without } = one;
  const name = say(`m.${id}`);
  const { big, more = [], charts, tables: all } = SAYS[id](one);
  const [seen, there] = [tables.has(id), all.filter(Boolean)];
  return el('section', { class: `measure ${id}`, 'data-key': id, 'aria-labelledby': `m-${id}` },
    el('header', el('h3', { id: `m-${id}` }, name), there.length > 0 && chip('measures-table', seen, { 'data-id': id, 'aria-label': `${say('see.table')}: ${name}` }, say('see.table'))),
    el('div.told', el('p.big', big), more.filter(Boolean).map((said) => el('p', said)),
      el('p.why', say(`m.${id}.why`), BETTER[id] && [' ', el('b', say(`better.${BETTER[id]}`))])),
    el('div.drawn', { 'data-key': seen ? 'table' : 'chart' }, seen ? there.map((some) => table(some, name)) : charts),
    el('p.from', say(`record.${record}`), since !== null && [' ', say('record.since', { date: dateOf(since) })], '.', without.length > 0 && [' ', say('record.without', { names: without.join(', ') })]));
}

const missing = (id) => el('li', { 'data-key': id }, icon('unknown'), el('div', el('b', say(`m.${id}`)), el('p', say(`m.${id}.none`))));

function sentence({ lead, verification, escaped }) {
  const said = [lead?.value && say('measures.lead', { time: long(lead.value.seconds) }), verification?.value?.branches > 0 && say('measures.first', { n: verification.value.first, all: verification.value.branches }),
    escaped?.value && say('measures.escaped', { n: escaped.value.fixes })].filter(Boolean);
  return el('h1.say', rich(said.join(' ') || say('measures.none')));
}

export function measures(data, moment_) {
  const all = data.projects.filter((one) => one.overview);
  const told = new Map(read.projects.map((one) => [one.root, one]));
  const some = all.filter(time.has).filter((one) => told.get(one.root)?.measures).map((one) => ({ name: one.name, features: one.features, ...told.get(one.root) }));
  [several, now] = [some.length > 1, moment_];
  const found = combine(some);
  if (found.test_time) found.test_time.failing = some.flatMap((of) => of.failing.map((one) => ({ ...one, of })));
  return [el('div.time.measures', el('div.top-line', read.mark === null ? el('h1.say', waiting()) : sentence(found), time.chips(all)),
    some.length > 0 && Object.entries(PARTS).map(([part, ids]) => {
      const [known, unknown] = [ids.filter((id) => found[id].value), ids.filter((id) => !found[id].value)];
      return el('section.part', { 'data-key': part }, el('h2', say(`part.${part}`)), known.length > 0 && el('div.sums', known.map((id) => card(found[id]))),
        unknown.length > 0 && el('div.without', { 'data-key': 'without' }, el('h3', icon('unknown'), say('without')), el('ul', unknown.map(missing))));
    }))];
}

plug('measures', { draw: measures, ask: numbers, acts }, TEXT);
