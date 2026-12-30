// The documents of the panel (markdown.js and read.js): what is drawn of a text, and that a hostile one is only text.
import { beforeEach, expect, test } from 'bun:test';
import { flat, kept, said, under } from './page.js';

const { markdown } = await import('../../.agents/panel/markdown.js');
const { acts, button, connect, reading, waits } = await import('../../.agents/panel/read.js');
const project = { root: '/p', name: 'p', features: [], waiting: [{ kind: 'approval' }],
  reports: [{ id: 'a', at: 1, title: 'Done', ask: 'Go on?' }, { id: 'b', at: 2, title: 'Other' }] };
const data = { projects: [project] };
const tray = async (text) => {
  connect({ get: async () => ({ id: 'a', at: 1, title: 'Done', text }), draw() {}, last: () => data });
  acts.read({ id: 'a' });
  await Bun.sleep(0);
  return flat(reading(data, 60)[1]);
};
const drawn = async (text) => under(await tray(text), { name: 'md' })[0];
const bare = (tree) => (typeof tree === 'string' ? tree : [tree[0], ...tree.slice(2).map(bare)]);
const shape = async (text) => bare(await drawn(text)).slice(1);
beforeEach(() => { for (const name in kept) delete kept[name]; });

// The first, because the page remembers what was opened while it is open.
test('a question waits until it is marked, and what was opened is read', async () => {
  const now = () => [waits(project).map((one) => one.kind), flat(button(data)).at(-1).at(-1), { ...kept }];
  const read = { 'smff-read': '["a"]' };
  expect(now()).toEqual([['approval', 'ask'], '2', {}]);
  await tray('x');
  expect(now()).toEqual([['approval', 'ask'], '1', read]);
  acts.answer({ id: 'a' });
  expect(now()).toEqual([['approval'], '1', { ...read, 'smff-answered': '["a"]' }]);
  acts.answer({ id: 'a' });
  expect(now()).toEqual([['approval', 'ask'], '1', { ...read, 'smff-answered': '[]' }]);
});

test('headings, lists, tables, code and quotes', async () => {
  expect(await shape('## A `b`\ntext **c *d***\nmore\n\n---\n> q\n> 1. r\n\n```js\n<x>\n  y\n```\n    z')).toEqual([
    ['h2', 'A ', ['code', 'b']], ['p', 'text ', ['strong', 'c ', ['em', 'd']], ' more'], ['hr'],
    ['blockquote', ['p', 'q'], ['ol', ['li', ['p', 'r']]]], ['p', 'js'], ['pre', ['code', '<x>\n  y']], ['pre', ['code', 'z']]]);
  expect(await shape('- a\n  - b\n\n    c\n- d\n3. e')).toEqual([
    ['ul', ['li', ['p', 'a'], ['ul', ['li', ['p', 'b'], ['p', 'c']]]], ['li', ['p', 'd']]], ['ol', ['li', ['p', 'e']]]]);
  expect(await shape('|a|b|\n|-|:-:|\n|`x\\|y`|1|2|\n|z|')).toEqual([['div', ['table', ['thead', ['tr', ['th', 'a'], ['th', 'b']]],
    ['tbody', ['tr', ['td', ['code', 'x|y']], ['td', '1']], ['tr', ['td', 'z'], ['td']]]]]]);
  expect(said(await drawn('snake_case_name 2 * 3 \\*no\\* **open'))).toBe('snake_case_name 2 * 3 *no* **open');
  expect(under(await drawn('snake_case_name 2 * 3'), { tag: 'em' })).toEqual([]);
});

test('a check box says in words if it is done', async () => {
  const boxes = under(await drawn('- [x] **T1** a\n- [ ] b\n- c'), { name: 'box' });
  expect(boxes.map((box) => under(box, { tag: 'svg' }).length)).toEqual([1, 0]);
  expect(boxes[0][1]['aria-label']).not.toBe(boxes[1][1]['aria-label']);
});

test('the index goes to each heading, and the title is not said twice', async () => {
  const all = await tray('# Done\n## A\n### B\n## A\n[x](#b) [y](#none) [z](#a)');
  const [[document], [index]] = [under(all, { name: 'md' }), under(all, { name: 'index' })];
  const heads = ['h2', 'h3'].flatMap((tag) => under(document, { tag })).map((one) => one[1].id);
  expect(new Set(heads).size).toBe(3);
  expect(new Set(under(index, { tag: 'button' }).map((one) => one[1]['data-to']))).toEqual(new Set(heads));
  expect(under(document, { tag: 'h1' })).toEqual([]);
  expect(under(document, { name: 'link' }).map((one) => [one[0], one[1]['data-do'], one[1]['data-to']])).toEqual([['button', 'go', heads[2]], ['button', 'go', heads[0]]]);
  expect(said(document)).toEndWith('x y z');
});

test('only a web address is a link, and it tells nobody where it was', async () => {
  for (const address of ['javascript:alert(1)', 'JaVaScRiPt:alert(1)', 'java\\script:x', 'data:text/html,x', 'file:///etc/passwd', 'vbscript:x', '//evil.example',
    '/data', 'x.md', '<javascript:x>', ' javascript:x', 'mailto:a@b.c', 'http:x', 'blob:x', 'https:javascript', '\x01javascript:x']) {
    const document = await drawn(`[text](${address}) ![alt](${address})`);
    expect([under(document, { tag: 'a' }), under(document, { name: 'link' })], address).toEqual([[], []]);
    expect(said(document)).toContain('text');
  }
  const href = 'https://example.com/a_b_(c)';
  expect(under(await drawn(`[a **b**](${href} "title")`), { tag: 'a' })[0][1]).toEqual({ href, target: '_blank', rel: 'noreferrer', title: href });
});

test('HTML is text, and no image is asked for', async () => {
  const text = '<script>alert(1)</script> <img src=x onerror=alert(1)> &lt; <!-- x --> ![a picture](https://example.com/x.png)';
  const document = await drawn(`${text}\n\n# ${text}\n\n- ${text}\n\n|${text}|\n|-|\n`);
  const shown = said(document);
  expect(shown.split('<script>alert(1)</script> <img src=x onerror=alert(1)> &lt; <!-- x -->').length - 1).toBe(4);
  expect(shown.split('a picture').length - 1).toBe(4);
  expect(shown).not.toContain('x.png');
  const tags = (tree) => (typeof tree === 'string' ? [] : [tree[0], ...tree.slice(2).flatMap(tags)]);
  expect(tags(document).filter((tag) => !['div', 'p', 'h1', 'ul', 'li', 'table', 'thead', 'tbody', 'tr', 'th', 'em'].includes(tag))).toEqual([]);
});

test('a hostile text of 512 KB does not hang the page', () => {
  const N = 512 * 1024;
  const rep = (one) => one.repeat(Math.ceil(N / one.length)).slice(0, N);
  const cases = [...'*_`[(!>#|-\\ ~=:1\n'].map(rep).concat(['*a ', '**a ', '***a*** ', '*a _b **c ', '`a``', '[](', '[a](b', '![', '> > > a\n', '- a\n', '- a\n\n', '- ', '1. a\n   ',
    '# ', '```\n', '~~~a\n', 'a|b\n', '|-', 'http://', '<a ', 'a\n', '    a\n', '>- ', '- a\n\n\n\n\n'].map(rep), [`[a](${rep('(')}`, '[x]('.repeat(N / 5) + ')'.repeat(N / 5),
    `# ${rep('#')}x`, '[a '.repeat(N / 9 | 0) + '](#b) '.repeat(N / 9 | 0), `a${rep(' ')}b`, `${rep('- ')}x`, `- a\n${rep('\n')}x`, `${rep('a|')}\n${rep('-|')}`,
    `${'|a'.repeat(60)}|\n${'|-'.repeat(60)}|\n${rep('|\n')}`, `[a](x ${rep('"')}`, Array.from({ length: 1000 }, (_, at) => '`'.repeat(at + 1)).join('a'),
    Array.from({ length: 1000 }, (_, at) => `${' '.repeat(2 * at)}- a`).join('\n')]);
  for (const text of cases) {
    const began = performance.now();
    const { blocks } = markdown(text);
    expect(performance.now() - began, text.slice(0, 12)).toBeLessThan(3000);
    let [most, pieces] = [0, 0];
    for (const all = [[{ c: blocks }, 1]]; all.length; pieces++) {
      const [one, at] = all.pop();
      most = Math.max(most, at);
      for (const next of one.c || (one.rows || []).flat(2)) all.push([next, at + 1]);
    }
    expect(most, text.slice(0, 12)).toBeLessThan(50);
    expect(pieces, text.slice(0, 12)).toBeLessThan(600000);
  }
});

test('what goes over the limit is shown as it was written, and a word without end has no kerning', async () => {
  const shown = said(await drawn(Array.from({ length: 50000 }, (_, at) => `- item ${at}\n`).join('')));
  for (const part of ['item 0', '- item 49999']) expect(shown).toContain(part);
  expect(under(await tray('a '.repeat(5000)), { name: 'huge' })).toHaveLength(0);
  expect(under(await tray(`a\n\n- ${'x'.repeat(2001)}`), { name: 'huge' })).toHaveLength(1);
  expect(await Bun.file(`${import.meta.dir}/../../.agents/panel/read.css`).text()).toContain('.huge { font-kerning: none');
});
