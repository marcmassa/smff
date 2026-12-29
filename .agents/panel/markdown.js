// Markdown as plain data, which read.js draws: { t, c } or a string. The text is of a project: each rule looks at a line or a
// mark once, so the time grows with the length alone; the depth has a limit, and what is over MOST pieces stays as it is.

const [DEPTH, INNER, COLUMNS, ADDRESS, MOST] = [12, 8, 60, 2000, 40000]; // the first two, of depth

const HEAD = /^ {0,3}(#{1,6})(?: +(.*))?$/;
const FENCE = /^ {0,3}(?:(`{3,})[^`]*$|(~{3,}))/;
const QUOTE = /^ {0,3}>/;
const ITEM = /^( *)([-*+]|\d{1,9}[.)])(?:( +)(.*))?$/;
const WORD = /[\p{L}\p{N}_]/u;
const WEB = /^https?:\/\/[^/]/i; // the only addresses that the page opens

const indent = (line) => line.length - line.trimStart().length;
const isRule = (line) => indent(line) < 4 && /^(?:-{3,}|\*{3,}|_{3,})$/.test(line.replaceAll(' ', ''));
/** What begins another block in the middle of a paragraph. */
const begins = (line) => HEAD.test(line) || QUOTE.test(line) || FENCE.test(line) || isRule(line) || /^ *(?:[-*+]|1[.)]) +\S/.test(line);

/** The cells of a row. A bar after \ is a character, also in code. */
function cells(line) {
  const found = [''];
  const text = line.trim();
  for (let at = text[0] === '|' ? 1 : 0; at < text.length; at++) {
    if (text[at] === '\\') found[found.length - 1] += text[++at] === '|' ? '|' : `\\${text[at] || ''}`;
    else if (text[at] !== '|') found[found.length - 1] += text[at];
    else if (at < text.length - 1) found.push('');
  }
  return found.map((one) => one.trim());
}

/** The head of a table, when `line` is what goes below it. */
function headOf(head, line) {
  if (!line || !head.includes('|') || !/^[ |:-]+$/.test(line)) return null;
  const [found, marks] = [cells(head), cells(line)];
  return marks.length <= COLUMNS && marks.length === found.length && marks.every((one) => /^:?-+:?$/.test(one)) && found;
}

/** The text of some pieces, without their marks. */
export const plain = (pieces) => pieces.map((one) => (typeof one === 'string' ? one : plain(one.c))).join('');

const run = (text, at) => {
  let end = at + 1;
  while (text[end] === text[at]) end++;
  return end - at;
};

/** The pieces of a line. One pass makes a flat list, where a mark that closes finds its opening one; another, the tree. */
function inline(text, state) {
  const [closes, runs] = [new Map(), new Map()]; // a parenthesis -> its end; a number of ` -> the last run of that length
  const flat = [];
  const stack = []; // the marks that wait to be closed: { kind, piece }
  const waiting = { '*': [], '**': [], _: [], __: [], '[': [] }; // kind -> its places in `stack`
  let [from, at] = [0, 0];
  for (const parens = []; at < text.length; at++) {
    if (text[at] === '\\') at++;
    else if (text[at] === '(') parens.push(at);
    else if (text[at] === ')' && parens.length) closes.set(parens.pop(), at);
  }
  for (const { 0: one, index } of text.matchAll(/`+/g)) runs.set(one.length, index);

  /** Adds what goes up to here as text, then pieces that take `size` characters. */
  const put = (size, ...pieces) => {
    if (at > from) flat.push(text.slice(from, at));
    flat.push(...pieces);
    from = at += size;
  };
  const open = (kind, mark = kind) => {
    const piece = { mark };
    waiting[kind].push(stack.length);
    stack.push({ kind, piece });
    return piece;
  };
  const last = (kind) => waiting[kind].at(-1) ?? -1;
  /** Closes the last one of a kind; those opened after it were only characters. */
  const close = (kind, opens) => {
    const place = last(kind);
    stack[place].piece.opens = opens;
    while (stack.length > place) waiting[stack.pop().kind].pop();
    return { closes: true };
  };

  at = 0;
  while (at < text.length) {
    const one = text[at];
    if (one === '\\' && /[^\w\s]/.test(text[at + 1] || '')) {
      put(1);
      at++;
    } else if (one === '`') {
      const size = run(text, at);
      let end = at + size;
      if (runs.get(size) >= end) {
        while (text[end] !== '`' || run(text, end) !== size) end += text[end] === '`' ? run(text, end) : 1;
        put(end + size - at, { t: 'code', c: [text.slice(at + size, end).trim()] });
      } else {
        at = end;
      }
    } else if (one === '[' || (one === '!' && text[at + 1] === '[')) {
      const mark = one === '[' ? '[' : '![';
      put(mark.length, open('[', mark));
    } else if (one === ']' && last('[') >= 0) {
      const end = text[at + 1] === '(' ? closes.get(at + 1) : 0;
      const [address] = end - at <= ADDRESS ? /^\S+(?=$|\s+["'(])/.exec(text.slice(at + 2, end).trim()) || [] : [];
      const image = stack[last('[')].piece.mark === '![';
      const piece = close('[', address && (image ? { t: 'img' } : WEB.test(address) ? { t: 'a', href: address } : address[0] === '#' && { t: 'go', to: address.slice(1).toLowerCase() }));
      if (address) {
        state.left.push(...(piece.opens && !image ? [] : [address]), ...[text.slice(at + 2, end).trim().slice(address.length).trim()].filter(Boolean));
        put(end + 1 - at, piece);
      }
      else at++;
    } else if (one === '*' || one === '_') {
      const size = run(text, at);
      const [before, after] = [text[at - 1] || ' ', text[at + size] || ' '];
      const [left, right] = [!WORD.test(before), !WORD.test(after)]; // the edges of a word: only there does a single mark count
      const pieces = [];
      let rest = size > 3 ? 0 : size;
      while (rest && before.trim()) {
        const strong = rest > 1 && (one === '*' || right) ? last(one + one) : -1;
        const soft = right && rest !== 2 ? last(one) : -1;
        if (strong < 0 && soft < 0) break;
        pieces.push(strong > soft ? close(one + one, { t: 'b' }) : close(one, { t: 'i' }));
        rest -= strong > soft ? 2 : 1;
      }
      if (rest > 1 && after.trim() && (one === '*' || left)) {
        pieces.push(open(one + one));
        rest -= 2;
      }
      if (rest) pieces.push(rest === 1 && after.trim() && left ? open(one) : one.repeat(rest));
      if (pieces.length) put(size, ...pieces);
      else at += size;
    } else {
      at++;
    }
  }
  put(0);
  state.made += flat.length;

  const path = [[]];
  for (const piece of flat) {
    const here = path.at(-1);
    if (piece.closes) {
      path.pop();
    } else if (piece.opens !== undefined) {
      const made = piece.opens && path.length <= INNER ? { ...piece.opens, c: [] } : null; // without it, its text alone
      if (made) here.push(made);
      else if (piece.opens?.href) state.left.push(piece.opens.href);
      path.push(made ? made.c : here);
    } else {
      here.push(piece.mark || piece);
    }
  }
  return path[0];
}

/** The list that begins at a line, and the line where it ends. */
function list(lines, first, depth, state) {
  const number = parseInt(ITEM.exec(lines[first])[2], 10); // NaN without one
  const made = number >= 0 ? { t: 'ol', start: number, c: [] } : { t: 'ul', c: [] };
  let next = number; // that the browser would give
  let [at, edge] = [first, Infinity]; // `edge` is where the text of the last item begins: from there on, a line is inside it
  while (at < lines.length && state.made < MOST) {
    const [, before, mark, gap = ' ', text = ''] = ITEM.exec(lines[at]) || [];
    if (!mark || before.length >= edge || parseInt(mark, 10) >= 0 !== number >= 0 || isRule(lines[at])) break;
    const box = /^\[([ xX])\] +(?=\S)/.exec(text);
    const inner = [box ? text.slice(box[0].length) : text];
    edge = before.length + mark.length + (gap.length > 4 ? 1 : gap.length);
    for (let blank = 0; ++at < lines.length;) {
      const line = lines[at];
      if (!line.trim()) {
        blank++;
      } else if (indent(line) >= edge) {
        for (; blank; blank--) inner.push('');
        inner.push(line.slice(edge));
      } else if (!blank && !begins(line) && !ITEM.test(line)) {
        inner.push(line.trim());
      } else {
        break;
      }
    }
    state.made++;
    const written = parseInt(mark, 10);
    made.c.push({ t: 'li', c: blocks(inner, depth + 1, state), ...(box && { done: box[1] !== ' ' }), ...(number >= 0 && written !== next && { value: written }) });
    next = written + 1;
  }
  return [made, at];
}

function blocks(lines, depth, state) {
  const found = [];
  let at = 0;
  const take = (goes) => {
    const from = at;
    while (at < lines.length && goes(lines[at])) at++;
    return lines.slice(from, at);
  };
  while (take((line) => !line.trim()) && at < lines.length) {
    const line = lines[at];
    const [head, fence, top] = [HEAD.exec(line), FENCE.exec(line), headOf(line, lines[at + 1])];
    let made;
    if (depth > DEPTH || state.made >= MOST) {
      made = { t: 'pre', c: [take(() => true).join('\n')] };
    } else if (fence) {
      at++;
      const info = line.trim().replace(/^[`~]+/, '').trim();
      const ends = (said) => said.startsWith(fence[1] || fence[2]) && run(said, 0) === said.length;
      made = { t: 'pre', lang: info, c: [take((one) => !ends(one.trim())).join('\n')] };
      at++;
    } else if (head) {
      at++;
      made = { t: 'h', n: head[1].length, id: `part-${state.made}`, c: inline((head[2] || '').trim(), state) };
      const name = plain(made.c);
      const place = name.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, '').trim().replace(/\s/g, '-');
      if (!state.places.has(place)) state.places.set(place, made.id);
      if (!depth) state.heads.push({ ...made, name });
    } else if (isRule(line)) {
      at++;
      made = { t: 'hr', c: [] };
    } else if (QUOTE.test(line)) {
      const inner = take((one) => one.trim() && (QUOTE.test(one) || !begins(one)));
      made = { t: 'quote', c: blocks(inner.map((one) => one.replace(/^ {0,3}> ?/, '')), depth + 1, state) };
    } else if (top) {
      const row = (said) => {
        state.made += top.length;
        state.left.push(...said.slice(top.length).filter(Boolean));
        return top.map((_, index) => inline(said[index] || '', state));
      };
      made = { t: 'table', rows: [row(top)] };
      for (at += 2; at < lines.length && lines[at].includes('|') && state.made < MOST; at++) made.rows.push(row(cells(lines[at])));
    } else if (ITEM.test(line)) {
      [made, at] = list(lines, at, depth, state);
    } else if (indent(line) > 3) {
      made = { t: 'pre', c: [take((one) => indent(one) > 3 || !one.trim()).map((one) => one.slice(4)).join('\n').trimEnd()] };
    } else {
      at++;
      made = { t: 'p', c: inline([line, ...take((one) => one.trim() && !begins(one) && !headOf(one, lines[at + 1]))].map((one) => one.trim()).join(' '), state) };
    }
    state.made++;
    found.push(made);
  }
  return found;
}

/** { blocks, heads: [{ n, id, name }], places: Map of the address of a heading to its id, left: what is in the text and in no block } of a text. */
export function markdown(text) {
  const state = { made: 0, heads: [], places: new Map(), left: [] };
  return { blocks: blocks(text.split('\n'), 0, state), ...state };
}
