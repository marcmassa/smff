"""What draws a document of the page, for test_panel_trial.py. The tests of it are in tests/bun/panel-markdown.test.js."""
OWN = r'''
const { markdown } = await import('./markdown.js');
const { acts, button, connect, reading, waits } = await import('./read.js');
const project = { root: '/p', name: 'p', features: [], waiting: [{ kind: 'approval' }],
  reports: [{ id: 'a', at: 1, title: 'Done', ask: 'Go on?' }, { id: 'b', at: 2, title: 'Other' }] };
const data = { projects: [project] };
/** What the tray shows of a text. */
async function draw(text) {
  connect({ get: async () => ({ id: 'a', at: 1, title: 'Done', text }), draw() {}, last: () => data });
  acts.read({ id: 'a' });
  await new Promise((done) => setTimeout(done, 0));
  return flat(reading(data, 60)[1]);
}
'''
