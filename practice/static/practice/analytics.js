'use strict';
(() => {
  const $ = id => document.getElementById(id);
  let latestRequest = 0;

  function showError(text = '') {
    $('analytics-error').textContent = text;
    $('analytics-error').hidden = !text;
  }

  function cell(text) {
    const td = document.createElement('td');
    td.textContent = text;
    return td;
  }

  function rate(value) {
    return value === null || value === undefined ? '—' : value + '%';
  }

  function row(lesson, threshold) {
    const tr = document.createElement('tr');
    const label = document.createElement('td');
    if (!lesson.learners_started) {
      label.textContent = 'No attempts yet';
    } else if (lesson.completion_rate === null) {
      label.textContent = 'Still in progress';
    } else if (lesson.difficult) {
      const badge = document.createElement('span');
      badge.className = 'difficult-badge';
      badge.textContent = 'Difficult';
      label.append(badge);
    }
    tr.append(
      cell(lesson.scenario),
      cell(String(lesson.learners_started)),
      cell(String(lesson.learners_completed)),
      cell(String(lesson.learners_dropped)),
      cell(lesson.difficult && lesson.completion_rate === threshold
        ? '<' + rate(threshold) : rate(lesson.completion_rate)),
      cell(rate(lesson.drop_off_rate)),
      label,
    );
    return tr;
  }

  async function load() {
    const requestId = ++latestRequest;
    showError();
    $('analytics-rows').replaceChildren();
    $('analytics-status').textContent = '';
    const threshold = Number($('threshold').value);
    if (!Number.isInteger(threshold) || threshold < 1 || threshold > 100) {
      showError('Enter a whole number from 1 to 100 for the difficulty threshold.');
      return;
    }
    $('analytics-status').textContent = 'Loading analytics…';
    const url = '/api/curator/analytics/?threshold=' + threshold + '&sort=' + encodeURIComponent($('sort').value);
    try {
      const response = await fetch(url);
      let data = {};
      try { data = await response.json(); } catch (_) { data = {}; }
      if (requestId !== latestRequest) return;
      if (!response.ok) {
        let message = data.error?.message || 'Analytics could not be loaded. Try again.';
        if (response.status === 401) message = 'Your session ended. Sign in again from the learning map.';
        if (response.status === 403) message = 'You need a curator account for this.';
        $('analytics-status').textContent = '';
        showError(message);
        return;
      }
      if (!Array.isArray(data.lessons)) throw new Error('Invalid analytics response.');
      const lessons = data.lessons;
      $('analytics-rows').replaceChildren(...lessons.map(lesson => row(lesson, data.threshold)));
      $('analytics-status').textContent = lessons.length
        ? 'Showing ' + lessons.length + ' published lessons. Threshold: ' + data.threshold + '%.'
        : 'No published lessons yet.';
    } catch (_) {
      if (requestId !== latestRequest) return;
      $('analytics-status').textContent = '';
      showError('Analytics could not be loaded. Check your connection and try again.');
    }
  }

  $('threshold').onchange = load;
  $('sort').onchange = load;
  load();
})();
