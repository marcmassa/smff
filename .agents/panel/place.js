// What is where at a moment, for the line and for the agents. Without a page: only numbers and names. Times are seconds.

export const KINDS = { feature: 'feature', amendment: 'edit', fix: 'fix', other: 'dots' }; // the icon of each kind of work
export const GOING = ['building', 'review', 'verification'];
const RECENT = 14 * 86400; // an open branch without a commit in this time is not under way

/** The stage of a path of `moments` (panel_model.py) at a moment: {stage, source}, null before the first record and after a stage whose end
 * is not recorded: nothing says that the feature was still there. */
export function where(path, at) {
  let found = { stage: null, source: null };
  path.forEach((one, index) => {
    if (one.from === null || one.from > at) return;
    const lost = one.to === null && index + 1 < path.length && at > one.from;
    found = { stage: lost ? null : one.stage, source: lost ? null : one.source };
  });
  return found;
}

/** A place from 0 to 1, for the style. */
export const percent = (x) => `${(x * 100).toFixed(2)}%`;

/** The text of a merge without what every merge says. */
export const plain = (text) => text.replace(/^Merge pull request #\d+ from [^/\s]+\//i, '').replace(/^Merge(?: branch)?:?\s*/i, '').replaceAll("'", '').replace(/^(commit [0-9a-f]{7})[0-9a-f]+/, '$1') || text;

/** What a project moves along the line: its features, and its other changes, by their merges and their open branches. */
export function pieces(project, timeline, now) {
  const { root, moments, verifications: { open, queued, merging } } = project;
  const found = project.features.map((item) => ({ id: `${root}\n${item.key}`, kind: 'feature', project, item, name: item.key,
    title: item.title || item.name || item.key, path: moments[item.key] || [], stops: [], approved: null }));
  const known = new Map(found.map((one) => [one.item.key, one]));
  const seen = new Set();
  const add = (kind, keys, title, branch, first, path) => {
    let id = `${root}\n${branch}\n${first}`; // the same for a branch and for its merge
    while (seen.has(id)) id += '+';
    seen.add(id);
    found.push({ id, kind, project, item: known.get(keys[0])?.item || null, name: keys.join(', '), title, path });
  };
  const step = (stage, from, to = null, source = 'git') => ({ stage, from, to, source: from === null ? null : source });
  for (const one of timeline) {
    if (one.event === 'merge' && one.kind !== 'feature') {
      const first = one.first !== undefined && one.first < one.at ? one.first : null;
      add(one.kind, one.features, plain(one.text), one.branch || one.commit, one.first, [...(first === null ? [] : [step('building', first, one.at, one.source)]), step('main', one.at, null, one.source)]);
    }
    const piece = known.get(one.features[0]);
    if (piece && one.event === 'feature transitioned') piece.stops.push([one.at, one.to === 'blocked']);
    if (piece && one.event === 'approval recorded') piece.approved ??= one.at;
  }
  const checked = new Set([...open.filter((one) => one.alive), ...queued].map((one) => one.branch).concat(merging));
  for (const { name, feature, commits, first, at } of project.branches) {
    const closed = known.get(feature)?.item.status === 'done';
    if (!commits || first === null || now - at > RECENT || name === project.main || (feature && !closed)) continue;
    add(closed ? 'amendment' : /^(hot)?fix\//i.test(name) ? 'fix' : 'other', closed ? [feature] : [], name, name, first,
      [step(checked.has(name) ? 'verification' : 'building', first)]);
  }
  return found;
}

/** Where a piece is at a moment, or now when `at` is null: {stage, source, blocked, since}. The stage is null without a record.
 * Null for a change that had not begun. */
export function placed(piece, at) {
  const live = at === null;
  const last = piece.path.at(-1);
  const said = live ? { stage: last?.stage || null, source: last?.source || null } : where(piece.path, at);
  if (!piece.stops) return said.stage && { ...said, blocked: false, since: last.from };
  const { item, stops, approved } = piece;
  const blocked = live ? item.status === 'blocked' : Boolean(stops.findLast(([when]) => when <= at)?.[1]);
  const ready = said.stage === 'approval' && (live ? Boolean(item.approval && !item.approval.stale) : approved !== null && approved <= at);
  const since = piece.path.findLast((one) => one.stage === said.stage)?.from ?? null;
  return { stage: ready ? 'ready' : said.stage, source: said.source, blocked, since };
}

/** A scale from 0 to 1 over what happened: a wait longer than `gap` takes the room of `gap`. */
export function axis(times, gap) {
  const points = [...new Set(times)].sort((one, other) => one - other);
  const sums = [0];
  for (let index = 1; index < points.length; index += 1) sums.push(sums[index - 1] + Math.min(points[index] - points[index - 1], gap));
  const whole = sums.at(-1) || 1;
  const between = (from, to, value) => {
    const index = from.findLastIndex((one) => one <= value);
    if (index < 0 || index === from.length - 1) return to.at(index < 0 ? 0 : -1);
    return to[index] + ((to[index + 1] - to[index]) * (value - from[index])) / (from[index + 1] - from[index]);
  };
  return { points, first: points[0], end: points.at(-1), x: (at) => (points.length > 1 ? between(points, sums, at) / whole : 1), t: (x) => between(sums, points, x * whole) };
}

/* The agents */

const LEAVING = 1; // seconds that one takes to go away

/** The parts of a day that each one was at work: a sub-agent once, a session in each of its turns. */
export const spans = (one) => (one.kind === 'agent' ? [[one.from, one.to, one.ended]] : one.turns || []);

/** The state of one at a moment, and how it ended: `working`, `finished` for `linger` seconds, `leaving`, or null. */
export function stateAt(one, at, linger) {
  const last = spans(one).findLast(([from]) => from <= at);
  if (!last) return null;
  const [from, to, ended] = last;
  if (to === null || at < to) return { state: 'working', from, to, ended: null };
  return at < to + linger + LEAVING ? { state: at < to + linger ? 'finished' : 'leaving', from, to, ended } : null;
}

/** The lane of each bar [from, to], which come by their start: the first that is free. */
export function lanes(bars) {
  const ends = [];
  return bars.map(([from, to]) => {
    let lane = ends.findIndex((end) => end <= from);
    if (lane < 0) lane = ends.length;
    ends[lane] = Math.max(to, from + 1);
    return lane;
  });
}

/** The most that were at work at once, and when that was first: {top, at}. */
export function most(bars) {
  const steps = bars.flatMap(([from, to]) => [[from, 1], [Math.max(to, from + 1), -1]]).sort((one, other) => one[0] - other[0] || one[1] - other[1]);
  const found = { top: 0, at: null };
  let now = 0;
  for (const [at, step] of steps) {
    now += step;
    if (now > found.top) [found.top, found.at] = [now, at];
  }
  return found;
}

const RINGS = [{ seats: 8, far: 124 }, { seats: 14, far: 178 }, { seats: 20, far: 232 }];
export const SEATS = RINGS.reduce((sum, one) => sum + one.seats, 0);
const ORDER = [0, 6, 2, 7, 1, 5, 4, 3]; // of the first ring: below the session, where its name is, the last

/** Who sits where around a session: each one keeps its seat, and a new one takes the first that is free. */
export function seated(before, ids) {
  const seats = before.map((id) => (ids.includes(id) ? id : null));
  for (const id of ids) {
    const free = seats.indexOf(null);
    if (!seats.includes(id)) seats[free < 0 ? seats.length : free] = id;
  }
  while (seats.length && seats.at(-1) === null) seats.pop();
  return seats;
}

export function seat(number) {
  let [ring, place] = [0, number];
  while (place >= RINGS[ring].seats) place -= RINGS[ring++].seats;
  const { seats, far } = RINGS[ring];
  const angle = (((ring ? (place * 3) % seats : ORDER[place]) + (ring ? 0.25 : 0.5)) / seats) * 2 * Math.PI - Math.PI / 2;
  return { ring, x: Math.round(Math.cos(angle) * far), y: Math.round(Math.sin(angle) * far) };
}
