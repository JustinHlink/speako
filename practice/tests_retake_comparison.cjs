const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

function element(tag) {
  return {
    tag, children: [], textContent: '',
    setAttribute() {},
    append(...items) { this.children.push(...items); },
  };
}

const context = vm.createContext({document: {createElement: element}});
vm.runInContext(fs.readFileSync(__dirname + '/static/practice/summary_comparison.js', 'utf8'), context);
const panel = element('div');
context.SpeakoSummaryComparison.append(panel, null);
assert.equal(panel.children.length, 0);
context.SpeakoSummaryComparison.append(panel, {
  previous: {percent: 33, used: 1, total: 3},
  current: {percent: 67, used: 2, total: 3},
});
const [heading, table] = panel.children;
assert.match(heading.textContent, /last completed attempt/);
const [head, body] = table.children;
assert.deepEqual(head.children[0].children.map(cell => cell.textContent), ['Previous attempt', 'This attempt']);
assert.deepEqual(body.children[0].children.map(cell => cell.textContent), [
  '33% (1 of 3 target words)', '67% (2 of 3 target words)',
]);
