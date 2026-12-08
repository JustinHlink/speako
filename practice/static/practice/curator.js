'use strict';
// curator page for US-19. uses /api/curator/lessons/ (K01-K04)
(() => {
  const $ = id => document.getElementById(id);
  const FIELDS = ['scenario', 'grammar_goal', 'target_words', 'opening_line', 'turn_limit'];
  let lessons = [];
  let editingId = null;

  const csrf = () => document.cookie.split('; ').find(v => v.startsWith('csrftoken='))?.split('=')[1] || '';
  function showError(text = '') { $('curator-error').textContent = text; $('curator-error').hidden = !text; }
  function setStatus(text = '') { $('curator-status').textContent = text; }

  async function api(url, method = 'GET', data) {
    const options = {method, headers: {}};
    if (method !== 'GET') {
      options.headers = {'Content-Type': 'application/json', 'X-CSRFToken': csrf()};
      if (data) options.body = JSON.stringify(data);
    }
    const response = await fetch(url, options);
    let result = {};
    try { result = await response.json(); } catch (_) { result = {}; }
    if (!response.ok) {
      let message = result.error?.message || 'Something went wrong. Try again.';
      if (response.status === 401) message = 'Your session ended. Sign in again from the learning map.';
      if (response.status === 403) message = 'You need a curator account for this.';
      const err = new Error(message);
      err.status = response.status;
      err.fields = result.error?.fields || {};
      throw err;
    }
    return result;
  }

  function clearFields() {
    for (const f of FIELDS) {
      $(f).className = String($(f).className || '').replace(/\s*field-error/g, '');
      $('error-' + f).textContent = '';
    }
  }
  function markFields(fields) {
    for (const f of FIELDS) {
      if (!fields[f]) continue;
      $(f).className = (String($(f).className || '') + ' field-error').trim();
      $('error-' + f).textContent = fields[f];
    }
  }

  function resetForm() {
    editingId = null;
    for (const f of FIELDS) $(f).value = '';
    $('save-lesson').textContent = 'Save draft';
    $('cancel-edit').hidden = true;
  }

  function startEdit(lesson) {
    editingId = lesson.id;
    $('scenario').value = lesson.scenario;
    $('grammar_goal').value = lesson.grammar_goal;
    $('target_words').value = lesson.target_words.join(', ');
    $('opening_line').value = lesson.opening_line || '';
    $('turn_limit').value = String(lesson.turn_limit);
    $('save-lesson').textContent = 'Save changes';
    $('cancel-edit').hidden = false;
    clearFields();
    setStatus('Editing "' + lesson.scenario + '". It stays a draft until you publish it.');
  }

  async function publish(lesson, button) {
    showError();
    // publishing would use the saved version, not what's in the form
    if (editingId === lesson.id) {
      showError('Save or cancel your edit first, then publish.');
      return;
    }
    if (!confirm('Publish "' + lesson.scenario + '"? Learners will see it on the map and it can\'t be changed after that.')) return;
    button.disabled = true;
    try {
      await api('/api/curator/lessons/' + lesson.id + '/publish/', 'POST');
      setStatus('Published "' + lesson.scenario + '". It\'s on the learning map now.');
    } catch (err) {
      // the form isn't showing this lesson, so put the field messages in the error box itself
      const problems = Object.values(err.fields || {});
      showError(problems.length ? 'Can\'t publish "' + lesson.scenario + '". ' + problems.join(' ') + ' Edit the draft and try again.' : err.message);
      button.disabled = false;
    }
    await load();
  }

  function correctionPanel(lesson) {
    const details = document.createElement('details');
    const label = document.createElement('summary');
    label.textContent = 'Reviewer corrections';
    const content = document.createElement('div');
    content.setAttribute('role', 'status');
    details.append(label, content);
    let loadVersion = 0;
    details.ontoggle = async () => {
      const version = ++loadVersion;
      if (!details.open) return;
      content.textContent = 'Loading reviewer corrections…';
      try {
        const {corrections} = await api('/api/curator/lessons/' + lesson.id + '/');
        if (version !== loadVersion) return;
        content.replaceChildren();
        if (!corrections.length) content.textContent = 'No replies have been marked incorrect.';
        for (const correction of corrections) {
          const item = document.createElement('div');
          for (const [name, value] of [
            ['Original reply', correction.original],
            ['Reason', correction.reason || 'Unavailable for this older review.'],
            ['Corrected reply', correction.corrected_reply || 'Unavailable for this older review.'],
          ]) {
            const line = document.createElement('p');
            line.textContent = name + ': ' + value;
            item.append(line);
          }
          content.append(item);
        }
      } catch (err) {
        if (version === loadVersion) content.textContent = err.message + ' Close and reopen this section to retry.';
      }
    };
    return details;
  }

  function row(lesson) {
    const box = document.createElement('div');
    box.className = 'curator-row';
    const title = document.createElement('h3');
    title.append(document.createTextNode(lesson.scenario));
    const badge = document.createElement('span');
    const draft = lesson.status === 'Draft';
    badge.className = 'lesson-badge ' + (draft ? 'draft' : 'published');
    badge.textContent = lesson.status;
    title.append(badge);
    const goal = document.createElement('p');
    goal.textContent = 'Goal: ' + lesson.grammar_goal;
    const meta = document.createElement('p');
    meta.textContent = lesson.turn_limit + ' turns · words: ' + lesson.target_words.join(', ');
    const opening = document.createElement('p');
    opening.textContent = 'Opening line: ' + (lesson.opening || lesson.opening_line || 'default');
    box.append(title, goal, meta, opening);
    if (draft) {
      const actions = document.createElement('div');
      actions.className = 'curator-actions';
      const edit = document.createElement('button');
      edit.type = 'button'; edit.className = 'secondary'; edit.textContent = 'Edit';
      edit.onclick = () => startEdit(lesson);
      const pub = document.createElement('button');
      pub.type = 'button'; pub.className = 'primary'; pub.textContent = 'Publish';
      pub.onclick = () => publish(lesson, pub);
      actions.append(edit, pub);
      box.append(actions);
      if (globalThis.SpeakoLessonTest) {
        box.append(SpeakoLessonTest.panel(lesson, api, () => editingId === lesson.id));
      }
    } else {
      box.append(correctionPanel(lesson));
    }
    return box;
  }

  async function load() {
    try {
      const data = await api('/api/curator/lessons/');
      lessons = Array.isArray(data.lessons) ? data.lessons : [];
      if (!lessons.length) {
        const empty = document.createElement('p');
        empty.textContent = 'No lessons yet.';
        $('lesson-list').replaceChildren(empty);
        return;
      }
      $('lesson-list').replaceChildren(...lessons.map(row));
    } catch (err) {
      showError('Lessons could not be loaded. ' + err.message);
    }
  }

  $('lesson-form').onsubmit = async event => {
    event.preventDefault();
    showError();
    clearFields();
    const data = {
      scenario: $('scenario').value,
      grammar_goal: $('grammar_goal').value,
      target_words: $('target_words').value,
      opening_line: $('opening_line').value,
      turn_limit: Number($('turn_limit').value),
    };
    const editing = editingId;
    $('save-lesson').disabled = true;
    try {
      if (editing) await api('/api/curator/lessons/' + editing + '/', 'PATCH', data);
      else await api('/api/curator/lessons/', 'POST', data);
      resetForm();
      setStatus(editing ? 'Changes saved. It is still a draft.' : "Draft saved. Learners can't see it until you publish it.");
      await load();
    } catch (err) {
      markFields(err.fields || {});
      showError(err.message);
      if (err.status === 409) {
        // got published somewhere else, so stop editing and show the fresh list
        resetForm();
        await load();
      }
    } finally {
      $('save-lesson').disabled = false;
    }
  };

  $('cancel-edit').onclick = () => { resetForm(); clearFields(); setStatus(); };
  $('curator-sign-out').onclick = async () => {
    try { await api('/api/auth/logout/', 'POST'); } catch (_) { /* going back anyway */ }
    location.href = '/map/';
  };

  load();
})();
