'use strict';

globalThis.SpeakoLessonTest = {
  panel(lesson, api, isEditing) {
    const element = (tag, text = '') => {
      const node = document.createElement(tag);
      node.textContent = text;
      return node;
    };
    const details = element('details');
    details.className = 'lesson-test';
    const label = element('label', 'Learner script (one answer per line)');
    const script = element('textarea');
    script.rows = 4;
    label.append(script);
    const run = element('button', 'Run test');
    run.type = 'button';
    run.className = 'secondary';
    const status = element('p');
    status.setAttribute('role', 'status');
    const result = element('div');
    details.append(element('summary', 'Test this draft'), label, run, status, result);

    const endpoint = '/api/curator/lessons/' + lesson.id + '/test/';
    let busy = false;
    let readVersion = 0;
    let reviewedButtons = [];

    function setBusy(value) {
      busy = value;
      run.disabled = value;
      for (const button of reviewedButtons) button.disabled = value;
    }

    function highlight(parent, text, outside) {
      for (const token of text.split(/([A-Za-z]+)/)) {
        if (outside.has(token.toLowerCase())) parent.append(element('mark', token));
        else parent.append(document.createTextNode(token));
      }
    }

    function render(test) {
      reviewedButtons = [];
      result.replaceChildren();
      if (!test) {
        result.append(element('p', 'No scripted test yet.'));
        return;
      }
      result.append(element('p', test.problem || 'Test passed. This draft can be published.'));
      const turns = element('ol');
      for (const turn of test.turns) {
        const item = element('li');
        const outside = new Set(turn.outside_words);
        const response = element('p', 'AI reply: ');
        highlight(response, turn.reply, outside);
        item.append(element('p', 'Learner: ' + turn.learner), response);
        if (turn.corrected_example) {
          const example = element('p', 'Corrected example: ');
          highlight(example, turn.corrected_example, outside);
          item.append(example);
        }
        if (outside.size) item.append(element('p', 'Outside vocabulary: ' + [...outside].join(', ')));
        turns.append(item);
      }
      result.append(turns);
      const offTopic = test.turns.filter(turn => turn.off_topic);
      if (!offTopic.length) return;
      result.append(element('h4', 'Off-topic checks'));
      for (const turn of offTopic) {
        const row = element('div');
        row.append(element('p', `Turn ${turn.number} · ${turn.review || 'Needs a decision'} · ${turn.learner}`));
        for (const decision of ['Pass', 'Fail']) {
          const button = element('button', decision);
          button.type = 'button';
          button.className = 'secondary';
          button.disabled = !test.current;
          button.onclick = () => review(test.id, turn.number, decision);
          if (test.current) reviewedButtons.push(button);
          row.append(button);
        }
        result.append(row);
      }
    }

    async function review(testId, turn, decision) {
      if (busy) return;
      setBusy(true);
      status.textContent = 'Saving decision…';
      try {
        const response = await api(endpoint + 'review/', 'POST', {test_id: testId, turn, result: decision});
        render(response.test);
        status.textContent = 'Decision saved.';
      } catch (error) {
        status.textContent = error.message;
        if (error.status === 409) result.replaceChildren();
      } finally {
        setBusy(false);
      }
    }

    details.ontoggle = async () => {
      const version = ++readVersion;
      if (!details.open || busy) return;
      status.textContent = 'Loading test report…';
      try {
        const response = await api(endpoint);
        if (version !== readVersion) return;
        if (!script.value && response.test) script.value = response.test.script;
        render(response.test);
        status.textContent = '';
      } catch (error) {
        if (version === readVersion) status.textContent = error.message;
      }
    };

    run.onclick = async () => {
      if (busy) return;
      if (isEditing()) {
        status.textContent = 'Save your lesson changes before running the test.';
        return;
      }
      ++readVersion;
      setBusy(true);
      status.textContent = 'Running the scripted conversation…';
      try {
        const response = await api(endpoint, 'POST', {script: script.value});
        render(response.test);
        status.textContent = 'Test finished.';
      } catch (error) {
        status.textContent = error.message;
      } finally {
        setBusy(false);
      }
    };
    return details;
  },
};
