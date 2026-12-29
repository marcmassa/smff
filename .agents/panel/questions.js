// The open questions of a spec, from the pieces of markdown.js that the page draws: what a person sees there is what the form asks.
import { plain } from './markdown.js';

const bare = (text) => text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
const TITLE = /(?:^| )(?:open questions?|preguntas abiertas)(?: |$)/;
const ASKS = /^(?:questions?|preguntas?)$/;
const OFFERS = /^(?:(?:proposed|suggested|recommended)(?: (?:default|answer))?|proposal|default|recommendation|(?:(?:valor|respuesta) )?(?:propuest[ao]|por defecto)|recomendación)$/;
const UNDECIDED = /^(?:pending|tbd|to be decided|n a|pendiente|por decidir)?$/;
const NOTHING = /^[^\p{L}\p{N}]*(?:none|no|nothing|ninguna|no hay|nada)?[^\p{L}\p{N}]*$/iu;
const NAMED = /^([A-Z]{1,2}\d+\b|\d+(?=\s*[.:)—–-]\s))[\s.:)—–-]*(.+)$/su;
const named = (text) => NAMED.exec(text)?.slice(1) || [null, text];

/** All the text of a block. */
const words = ({ t, c, rows, lang = '' }) => (rows ? rows.map((row) => row.map(plain).join(' · ')).join(' ')
  : ['ul', 'ol', 'li', 'quote'].includes(t) ? c.map(words).join(' ') : `${lang} ${plain(c)}`).trim();

/** [{ id, question, proposed }], each with its own `id`. What the section says in another way is one without a text: it is never left out. */
export function questions(...texts) {
  const found = [];
  let depth = 0; // of the title of the section, while it lasts: a line that is only that goes below all the headings
  let more = false;
  const add = (id, question, proposed = null) => {
    const same = question && found.find((one) => one.id === id && one.question === question && (!proposed || !one.proposed || one.proposed === proposed));
    if (same) same.proposed ||= proposed; // the design proposes an answer to what the requirements ask
    else found.push({ id: id || 'Q', question, proposed });
  };

  const look = (block) => {
    const { t, n = 7, c, rows, start } = block;
    const text = words(block);
    const title = ['h', 'p'].includes(t) && TITLE.exec(bare(text));
    if (title && (t === 'h' || title[0] === bare(text))) {
      if (!depth || n <= depth) depth = n;
    } else if (t === 'h' && n <= depth) depth = 0;
    else if (!depth || NOTHING.test(text)) return;
    else if (rows) {
      const names = rows[0].map((one) => bare(plain(one)));
      const [asks, offers] = [names.findIndex((one) => ASKS.test(one)), names.filter((one) => OFFERS.test(one))];
      for (const cells of rows.slice(1).map((row) => row.map((one) => plain(one).trim()))) {
        const offer = offers.length === 1 && cells[asks] && cells[names.indexOf(offers[0])];
        if (!cells.every((one) => NOTHING.test(one))) add(asks && cells[0], cells[asks] || cells.filter(Boolean).join(' · '), offer && !UNDECIDED.test(bare(offer)) ? offer : null);
      }
    } else if (t === 'ul' || t === 'ol') {
      c.forEach((item, at) => {
        const [id, question] = named(words(item));
        if (!NOTHING.test(question)) add(id || start >= 0 && String(item.value ?? start + at), question);
      });
    } else if (t === 'h' && /[?¿]/.test(text)) add(...named(text));
    else more = true;
  };
  texts.forEach((blocks) => {
    depth = 0;
    blocks.forEach(look);
  });
  if (more) add(null, null);

  const used = new Set();
  for (const one of found) {
    const { id } = one;
    for (let next = 2; used.has(one.id); next++) one.id = `${id} (${next})`;
    used.add(one.id);
  }
  return found;
}
