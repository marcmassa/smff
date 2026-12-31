// What was said in a talk: its lines, joined into what a person follows, and how each one is drawn. All of it is text.
import { pill, plain, pre } from '../act-parts.js';
import { dotted, el, icon, remark } from '../draw.js';
import { drawing } from '../read.js';
import { count, has, say, timeOf } from '../text.js';

const LOOKS = { Bash: ['task', 'command'], Read: ['eye', 'file_path'], Grep: ['eye', 'pattern'], Glob: ['eye', 'pattern'], Edit: ['edit', 'file_path'], Write: ['edit', 'file_path'],
  WebFetch: ['origin', 'url'], WebSearch: ['origin', 'query'], Agent: ['team', 'description'], AskUserQuestion: ['ask'],
  Shell: ['task', 'command'], Patch: ['edit', 'file_path'] };
const ALIKE = { Shell: 'Bash', Patch: 'Edit' }; // those of Codex, with the words of Claude Code
/** The words of `talk.<of>` for a tool. */
export function wordsOf(of, tool) {
  const key = `talk.${of}.${ALIKE[tool] || tool}`;
  return say(has(key) ? key : `talk.${of}`, { tool: plain(tool) });
}
const SHORT = 16;
const DRAWN = 150;

/** What was said in a talk: `all` in its order, `uses` of tools and questions `asked` by their id, `part` that is being said, and the number of the `last` line. */
export const story = () => ({ all: [], uses: new Map(), asked: new Map(), part: '', last: 0, most: DRAWN });

/** What is drawn again is only what has another `turn`: that of the line of the talk that it is inside of. */
const touch = (one) => { one.top.turn += 1; };
const same = (one, other) => ['command', 'file_path', 'url', 'query'].every((name) => one?.[name] === other?.[name]);

/** Joins a line to what there is: what a tool gave, its change and its question go with the tool, and what a sub-agent does, inside it. */
export function join(it, line) {
  const { kind, n, by, id } = line;
  if (line.tool === 'Task') line.tool = 'Agent';
  it.last = n;
  if (line.part) {
    it.part += line.text;
    return;
  }
  const home = it.uses.get(by);
  const put = (what = line) => {
    const one = { ...what, turn: 0, inside: [] };
    one.top = home ? home.top : one;
    (home ? home.inside : it.all).push(one);
    touch(one);
    return one;
  };
  const use = it.uses.get(id);
  if (kind === 'tool') it.uses.set(id, put());
  else if (kind === 'result' && use) {
    use.result = line;
    it.newest = use;
    touch(use);
  } else if (kind === 'file' && it.newest && !it.newest.patch) {
    Object.assign(it.newest, { patch: line.patch, how: line.how });
    touch(it.newest);
  } else if (kind === 'question') {
    const input = line.asked?.input || line.input;
    const open = [...it.uses.values()].filter((one) => one.tool === line.what && !one.result && !one.question);
    const one = open.find((each) => same(each.input, input)) || put({ ...line, kind: 'tool', tool: line.what || '', input });
    one.question = line;
    it.asked.set(id, one);
    touch(one);
  } else if (kind === 'answer') {
    const one = it.asked.get(id);
    if (one) {
      one.answer = line;
      touch(one);
    }
  } else if (line.over) {
    for (const one of it.uses.values()) if (!one.result) { one.result = { lost: true }; touch(one); }
    put({ ...line, kind: 'over' });
    it.part = '';
  } else {
    if (kind === 'agent' && !by) it.part = '';
    put();
  }
}

const cut = (text) => (text ? text.replace(/\n$/, '').split('\n') : []);
/** The lines of a change that has only what goes and what comes, `[mark, number, text]`: what both have goes once. */
export function lines({ line = null, gone, new: come }) {
  const [before, after] = [cut(gone), cut(come)];
  let [from, end] = [0, 0];
  while (from < before.length && before[from] === after[from]) from += 1;
  while (end < Math.min(before.length, after.length) - from && before.at(-1 - end) === after.at(-1 - end)) end += 1;
  const at = (index) => (line === null ? null : line + index);
  const some = (mark, all, first) => all.map((text, index) => [mark, at(first + index), text]);
  return [...some(' ', after.slice(0, from), 0), ...some('-', before.slice(from, before.length - end), from), ...some('+', after.slice(from, after.length - end), from),
    ...some(' ', after.slice(after.length - end), after.length - end)];
}
const patched = (patch) => patch.flatMap(({ oldStart, newStart, lines: all }, index) => {
  let [before, after] = [oldStart, newStart];
  return [...index ? [['…', null, '']] : [], ...all.map((one) => [one[0], one[0] === '-' ? before++ : (one[0] === '+' || before++, after++), one.slice(1)])];
});
const HUNK = /^@@ -(\d+)(?:,\d+)? \+(\d+)/;
/** The same, of a file that a patch of Codex has. A line that is not understood is shown as it came: none is left out before a yes. */
function parted({ kind, diff: said }) {
  if (kind?.type !== 'update') return lines({ line: 1, [kind?.type === 'delete' ? 'gone' : 'new']: said });
  let before, after;
  return cut(said).map((one) => {
    const found = HUNK.exec(one);
    if (found) {
      [before, after] = [Number(found[1]), Number(found[2])];
      return ['…', null, one];
    }
    if (!after || !'+- '.includes(one[0])) return [' ', null, one];
    return [one[0], one[0] === '-' ? before++ : (one[0] === '+' || before++, after++), one.slice(1)];
  });
}
export const patches = (files, folder) => files.map((one) => el('div.given', el('p', el('b', say(has(`talk.file.${one.kind?.type}`) ? `talk.file.${one.kind.type}` : 'talk.did.Edit')), ' ', el('code', plain(near(one.path, folder))),
  one.kind?.move_path && [' → ', el('code', plain(near(one.kind.move_path, folder)))]), diff(parted(one))));
export const diff = (all) => el('pre.change', { tabindex: 0 }, el('code', all.map(([mark, n, text]) => el('span', { class: { '+': 'come', '-': 'gone' }[mark] },
  el('i', { 'aria-hidden': 'true' }, n === null ? '' : String(n)), `${mark} ${text}\n`))));
const tally = (all) => el('small', ['+', '-'].map((mark) => `${mark}${all.filter(([one]) => one === mark).length}`).join(' '));

export const near = (path, folder) => (path.startsWith(`${folder}/`) ? path.slice(folder.length + 1) : path);
export const given = (input, not = []) => Object.entries(input || {}).filter(([name]) => !not.includes(name)).map(([name, value]) =>
  el('div.given', el('small', plain(name)), pre(typeof value === 'string' ? value : JSON.stringify(value, null, 2), 'said')));

function written(one, key) {
  const body = drawing(one.text || '', ' ');
  body.querySelector('.index')?.remove();
  for (const each of body.querySelectorAll('[id], [data-to]')) { // two texts can have the same names
    if (each.id) each.id = `${key}-${each.id}`;
    else each.dataset.to = `${key}-${each.dataset.to}`;
  }
  return body;
}

const verb = (tool) => wordsOf('did', tool);

function deed(one, folder) {
  const { tool, input = {}, result, patch, answer, inside } = one;
  const [mark, field] = LOOKS[tool] || ['work'];
  const about = field ? String(input[field] ?? '') : tool === 'AskUserQuestion' ? (input.questions || []).map((each) => each.question).join(' ') : '';
  const files = tool === 'Patch' && Array.isArray(input.changes) ? input.changes : [];
  const what = files.length > 1 ? count('talk.several-files', files.length) : field?.endsWith('path') ? near(about, folder) : about;
  const [first, ...rest] = what.split('\n');
  const all = files.length ? files.flatMap(parted) : patch?.length ? patched(patch) : tool === 'Write' ? lines({ line: 1, new: input.content }) : tool === 'Edit' ? lines({ gone: input.old_string, new: input.new_string }) : [];
  const refused = answer?.yes === false || result?.ran === false;
  const bad = result?.error || refused;
  const state = !result && !bad ? ['work', 'turning', 'talk.runs'] : result?.lost ? ['stop', null, 'talk.cut'] : bad ? ['cross', 'bad', refused ? 'talk.refused' : 'talk.failed'] : ['check', 'good', 'talk.ended'];
  const why = answer?.yes === false && (answer.text || '').replace(/^The person said no: (without a reason$)?/, '');
  const steps = inside.filter((each) => each.kind === 'tool');
  const last = steps.at(-1);
  const said = el('span.what', el('b', verb(tool)), ' ', what && el(field ? 'code' : 'span', first, rest.length > 0 && ' …'),
    el('small', dotted(answer?.yes && say('talk.allowed'), bad && say(state[2]), result?.code > 0 && say('talk.code', { n: result.code }), result?.lost && say('talk.cut'), steps.length > 0 && count('talk.steps', steps.length)), why && `: ${why}`,
      last && !result && [' · ', verb(last.tool), ' ', near(String(last.input?.[LOOKS[last.tool]?.[1]] ?? ''), folder).split('\n')[0]]));
  const more = [(rest.length > 0 || first.length > 90) && field && pre(what, 'said'), files.length ? patches(files, folder) : all.length > 0 && diff(all), !LOOKS[tool] && given(input), tool === 'Agent' && input.prompt && pre(input.prompt, 'said'),
    inside.map((each) => entry(each, folder)), result?.text && !(all.length && !result.error) && pre(result.text, 'said'), (result?.cut || one.cut) && el('p.by', say('talk.long'))].flat().filter(Boolean);
  const top = [icon(mark), said, all.length > 0 && tally(all), el('span.mark', icon(...state), el('span.heard', say(state[2])))];
  return more.length ? el('details', { open: all.length > 0 && all.length <= SHORT }, el('summary', top), el('div.within', more)) : el('div.flat', top);
}

function over({ at, files, moved = [], unknown = [], marked }) {
  return [el('p.turned', el('span', dotted(say('talk.turn'), timeOf(Date.parse(at) / 1000)))),
    moved.map((one) => remark('warn', el('b', plain(one.id)), ': ', dotted(one.from !== one.to && plain([one.from, one.to].map((each) => each ?? say('talk.absent')).join(' → ')), one.approved && say('talk.approved')))),
    moved.length > 0 && el('p.by', say('talk.moved')),
    marked?.length > 0 && remark('check', count('talk.marks', marked.length), ' ', [...new Set(marked.map(({ spec }) => spec))].map((spec) => plain(`${spec}: ${marked.filter((one) => one.spec === spec).map(({ task }) => task).join(', ')}`)).join(' · ')),
    files?.length > 0 && el('details.files-of', el('summary', icon('open'), count('talk.files', files.length)), el('ul.files', files.map((one) => el('li', el('code', plain(one)))))),
    unknown.map((one) => remark('unknown', plain(one)))];
}

// What the server says in English, by the number of its text here.
const NOTES = [/^the talk was closed/, /^nobody wrote/, /^the panel ended/, /did not end when/];
function note(one) {
  const index = NOTES.findIndex((each) => each.test(one.text));
  const text = index < 0 ? plain(one.text || say('talk.failed')) : say(`talk.note.${index}`);
  const said = one.said && pre(typeof one.said === 'string' ? one.said : JSON.stringify(one.said, null, 2), 'said');
  return said ? el('details', el('summary', icon(one.error ? 'warn' : 'open'), el('span.what', text)), said) : remark(one.error ? 'warn' : 'dots', text);
}

function entry(one, folder) {
  const { kind, n, turn } = one;
  const key = `said-${n}`;
  const old = document.getElementById(key);
  if (old?.dataset.turn === String(turn)) return el('li', { 'data-key': key, 'data-kept': 'yes' });
  const look = one.error ? `${kind} wrong` : one.thinks ? 'thinks' : kind;
  const body = kind === 'tool' ? deed(one, folder) : kind === 'over' ? over(one) : kind === 'person' ? [one.given && el('details', el('summary', icon('open'), say('talk.given')), pre(one.given, 'said')), el('p.bubble', el('span.heard', say('talk.you'), ': '), one.text)]
    : kind !== 'agent' ? note(one) : one.thinks ? el('details', el('summary', icon('dots'), say('talk.thinks')), el('p.by', one.text)) : written(one, key);
  return el('li', { id: key, class: `one ${look}`, 'data-key': key, 'data-turn': turn }, body);
}

export function told(it, folder) {
  const left = it.all.length - it.most;
  const live = it.part && written({ text: it.part }, 'live');
  if (live) live.dataset.key = 'live';
  return [left > 0 && pill('talk-more', {}, count('talk.before', left)),
    el('ol.told', it.all.slice(-it.most).filter((one) => !one.question || one.answer || one.result).map((one) => entry(one, folder)), live && el('li.one.agent.live', { 'data-key': 'part' }, live))];
}
