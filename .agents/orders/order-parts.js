// What a confirmation says of an order, and how it ended, for the sheet of ../act.js.
import { others } from '../act-known.js';
import { by, p, pill, pre, unseen, warn } from '../act-parts.js';
import { el, fold, icon, remark } from '../draw.js';
import { count, say } from '../text.js';

export const nameOf = (cli) => say(`cli.${cli}`);

/** The order that began, by the first line that its command printed. */
export function begun({ output }) {
  try {
    return JSON.parse(output).id;
  } catch {
    return null;
  }
}

/** What a permission lets an agent do, and what it does not; `fresh`: in an order of a new feature. */
function allowed(cli, may, fresh) {
  const what = cli === 'codex' ? 'trust' : may === 'write' && (fresh ? 'new' : 'loads');
  return [remark(may === 'write' ? 'edit' : 'eye', say(`may.${cli}.${may}`)), remark('shield', say(`not.${cli}.${may}`)), what && remark(fresh ? 'shield' : 'warn', say(`not.${cli}.${what}`))];
}

function confirming({ action, seen, given, text, hidden }) {
  if (action === 'order-stop') return null;
  const fresh = action === 'order-new';
  return [allowed(seen.cli, given.may || 'write', fresh || seen.fresh), fresh && remark('person', say('sure.new')),
    warn('sure.cost', { cli: nameOf(seen.cli) }),
    fresh && !hidden ? [pre(given.text), fold('whole', say('sure.text.new'), pre(text))] : [p('sure.text'), pre(text)], unseen(hidden), by('sure.shell')];
}

/** Puts the actions of the orders in the sheet. `show` opens the page of one. */
export function sheets(show) {
  const row = { apart: true, confirming, sure: ({ action, seen, given }) => el('p.strong', icon('task'), el('span', action === 'order-stop' ? say('act.sure.order-stop')
    : [say(`act.sure.${action}`, { cli: nameOf(seen.cli), place: seen.place }), ' ', count('sure.time', Number(given.minutes))])),
  how: () => say('act.how.order'), settled: ({ state }) => state === 'lost' && p('order.lost'),
  next: (one) => begun(one) && pill('orders-see', { 'data-root': one.project, 'data-id': begun(one) }, say('order.see')), then: (one, given) => show(one.project, begun(one), one.action, given) };
  Object.assign(others, { order: row, 'order-new': row, 'order-more': row, 'order-stop': { ...row, how: () => say('act.how.order-stop') } });
}
