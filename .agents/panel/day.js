// The day of the agents: its lanes, the last 14 days, the same as a table, and which agents leave no record.
import { el, icon, press, svg, table as grid } from './draw.js';
import { lanes, percent } from './place.js';
import { dateOf, length, momentOf, say, timeOf } from './text.js';

/** A moment as the day of this machine, `2026-12-21`. */
export const dayName = (seconds) => new Date(seconds * 1000).toLocaleDateString('sv');
/** The name of an agent CLI, or of the program that wrote the log: `claude-code` is Claude Code. */
export const cliOf = (name) => name.replace(/(?:^|-)(\w)/g, (_, one) => ` ${one.toUpperCase()}`).trim().replace('Cli', 'CLI');

/** A bar for each sub-agent and each turn of a session, in the first lane that is free. Those of the moment are lit. */
export function drawing({ bars, first, end, now, x }, moment, picked) {
  const lane = lanes(bars.map((one) => [one.from, one.to ?? now]));
  const rows = Math.max(...lane) + 1;
  const high = Math.max(4, Math.min(12, 112 / rows));
  const tall = Math.max(112, rows * high);
  const hours = Math.max(1, Math.ceil((end - first) / 21600)) * 3600;
  const ticks = Array.from({ length: 8 }, (_, index) => Math.ceil(first / 3600) * 3600 + index * hours).filter((hour) => hour < end && x(hour) > 0.03 && x(hour) < 0.94);
  return svg('svg', { 'aria-hidden': 'true', height: tall + 24 }, bars.map(({ one, from, to }, index) => svg('rect', { class: `${one.kind === 'session' ? 'session' : 'sub'}${from <= moment && (to === null || moment < to) ? ' on' : ''}${one.id === picked ? ' picked' : ''}`,
    x: percent(x(from)), y: tall - (lane[index] + 1) * high, rx: 1.5, height: high - (high > 5 ? 2 : 1), width: percent(Math.max(0.0025, x(to ?? now) - x(from))) })), ticks.map((hour, index) => svg('text', { x: percent(x(hour)), y: tall + 18, class: index % 2 ? 'few' : null }, timeOf(hour))));
}

/** A button for each of the last 14 days, as tall as its agents. */
export function fortnight({ counts, now, held }) {
  const top = Math.max(1, ...counts);
  return el('ol.fortnight', { 'aria-label': say('days') }, counts.map((n, index) => {
    const date = new Date(now * 1000);
    date.setHours(12, 0, 0, 0);
    const noon = date.setDate(date.getDate() - 13 + index) / 1000;
    const words = `${dateOf(noon)}: ${n === null ? say('source.null') : say('days.agents', { n })}`;
    return el('li', { 'data-key': dayName(noon) }, press('agents-day', { 'data-day': dayName(noon), disabled: !n && index < 13, 'aria-pressed': dayName(noon) === held.day, 'aria-label': words, title: words },
      n === null ? el('b', '–') : el('i', { class: n ? 'bar full' : 'bar', look: { '--x': n / top } }), el('span', index === 13 ? say('days.today') : dateOf(noon))));
  }));
}

/** All of the day in words. It is made again only when somebody begins or ends. */
export function table({ bars, held, chosen }, nameOf) {
  const key = ['table', held.day, chosen, bars.length, bars.filter((one) => one.to === null).length].join('\n');
  if (document.getElementById('day')?.dataset.key === key) return el('div', { 'data-key': key, 'data-kept': 'yes' });
  const rows = bars.map(({ one, from, to, ended }) => [nameOf(one), one.project.name, cliOf(one.cli), momentOf(from), to === null ? '—' : length(to - from), one.kind === 'session' ? '—' : one.feature || say('source.null'), to === null ? say('ended.null') : say(`ended.${ended}`)]);
  return el('div', { id: 'day', class: 'wide', tabindex: 0, 'data-key': key }, grid(['who', 'project', 'cli', 'start', 'length', 'feature', 'end'].map((one) => say(`fact.${one}`)), rows));
}

/** Which CLI of each project leaves no record, why, and what to do. Two with the same to do are said together. */
export function unseen(projects) {
  const all = projects.map((one) => [one, (one.clis || []).filter((cli) => cli.recorded !== true)]).filter(([, clis]) => clis.length);
  return all.length > 0 && el('section.unseen', el('h2', say('unseen')), el('ul', all.map(([one, clis]) => {
    const said = Map.groupBy(clis, (cli) => (cli.reason === 'silent' && cli.cli === 'codex' ? say('unseen.trust') : say(`unseen.${cli.reason}`, { ...cli, missing: cli.missing.join(', ') })));
    return el('li', { 'data-key': one.root }, icon('warn'), el('div', el('b', one.name), [...said].map(([text, some]) => el('p', some.map(({ cli }) => cliOf(cli)).join(', '), ': ', text))));
  })));
}
