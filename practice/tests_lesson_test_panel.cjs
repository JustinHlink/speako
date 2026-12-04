const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function element(tag) {
  return {
    tag, children: [], textContent: '', value: '',
    setAttribute() {},
    append(...nodes) { this.children.push(...nodes); },
    replaceChildren() { this.children = []; },
  };
}

const context = vm.createContext({
  document: {createElement: element, createTextNode: text => ({textContent: text})},
});
vm.runInContext(fs.readFileSync(__dirname + '/static/practice/lesson_test.js', 'utf8'), context);

(async () => {
  const calls = [];
  let editing = true;
  const test = {id: 7, current: true, script: 'Football?', turns: [
    {number: 1, learner: 'Football?', reply: 'Football? Here is water.',
     outside_words: ['football'], off_topic: true, review: ''},
  ], problem: 'Test found words outside the lesson lists.'};
  const panel = context.SpeakoLessonTest.panel({id: 3}, async (url, method, data) => {
    calls.push({url, method, data});
    if (!method) return {test: null};
    if (url.endsWith('/review/')) {
      return {test: {...test, turns: [{...test.turns[0], review: data.result}]}};
    }
    return {test};
  }, () => editing);
  panel.open = true;
  await panel.ontoggle();
  const [, label, run, status, report] = panel.children;
  label.children[0].value = 'Football?';
  await run.onclick();
  assert.match(status.textContent, /Save your lesson changes/);
  assert.equal(calls.length, 1);
  editing = false;
  await run.onclick();
  assert.equal(calls.at(-1).data.script, 'Football?');
  const all = node => [node, ...node.children.flatMap(child => child.children ? all(child) : [child])];
  assert.ok(all(report).some(node => node.tag === 'mark' && node.textContent === 'Football'));
  const pass = all(report).find(node => node.tag === 'button' && node.textContent === 'Pass');
  await pass.onclick();
  assert.equal(calls.at(-1).url, '/api/curator/lessons/3/test/review/');
  assert.equal(calls.at(-1).data.test_id, 7);
  assert.equal(calls.at(-1).data.turn, 1);
  assert.ok(all(report).some(node => node.textContent === 'Turn 1 · Pass · Football?'));
})().catch(error => { console.error(error); process.exit(1); });
