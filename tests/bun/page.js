// A page that is not a browser, for the tests of what the files of .agents/panel/ draw. Import it before them.
if (!globalThis.navigator?.language) Object.defineProperty(globalThis, 'navigator', { value: { languages: ['en'] }, configurable: true, writable: true }); // bun says none
globalThis.Node = class { };
class Element extends Node {
  constructor(tag) { super(); Object.assign(this, { tag, given: {}, c: [], dataset: {}, style: { setProperty: (name, value) => { this.given[name] = String(value); } } }); }
  setAttribute(name, value) { this.given[name] = String(value); if (name.startsWith('data-')) this.dataset[name.slice(5)] = String(value); }
  getAttribute(name) { return this.given[name] ?? null; }
  append(...more) { this.c.push(...more); }
  querySelector() { return { focus() {} }; }
  showModal() { this.open = true; }
  close() { if (this.open) { this.open = false; for (const work of [...this.heard?.close || []]) work(); } } // what is not open says nothing
  addEventListener(name, work, how) {
    const all = (this.heard ??= {})[name] ??= [];
    const heard = how?.once ? (event) => { all.splice(all.indexOf(heard), 1); work(event); } : work;
    all.push(heard);
  }
}
class Text extends Node { constructor(said) { super(); this.said = String(said); } }
export const kept = {};
const tray = new Element('dialog');
globalThis.document = { documentElement: {}, createElement: (tag) => new Element(tag), createElementNS: (_, tag) => new Element(tag),
  createTextNode: (said) => new Text(said), getElementById: () => tray, querySelector: () => null };
globalThis.innerWidth = 1440;
globalThis.CSS = { escape: String };
globalThis.matchMedia = () => ({ matches: true, addEventListener() {} });
globalThis.localStorage = { getItem: (name) => kept[name] ?? null, setItem: (name, said) => { kept[name] = said; } };
/** What was drawn, as [tag, attributes, ...what is in it]. */
export const flat = (node) => (node instanceof Text ? node.said : [node.tag, node.given, ...node.c.map(flat)]);

/** Every element of a tree with this tag, or with this class. */
export function under(tree, { tag, name }) {
  if (typeof tree === 'string') return [];
  const here = tree[0] === tag || (name && (tree[1].class || '').split(/\s+/).includes(name));
  return [...(here ? [tree] : []), ...tree.slice(2).flatMap((one) => under(one, { tag, name }))];
}
export const said = (tree) => (typeof tree === 'string' ? tree : tree.slice(2).map(said).join(''));
