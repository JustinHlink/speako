'use strict';
(() => {
  const $ = id => document.getElementById(id);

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

  function row(lesson) {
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
      cell(rate(lesson.completion_rate)),
      cell(rate(lesson.drop_off_rate)),
      label,
    );
    return tr;
  }

  async function load() {
    showError();
    const threshold = Number($('threshold').value);
    if (!Number.isInteger(threshold) || threshold < 1 || threshold > 100) {
      showError('Enter a whole number from 1 to 100 for the difficulty threshold.');
      return;
    }
    const url = '/api/curator/analytics/?threshold=' + threshold + '&sort=' + encodeURIComponent($('sort').value);
    try {
      const response = await fetch(url);
      let data = {};
      try { data = await response.json(); } catch (_) { data = {}; }
      if (!response.ok) {
        let message = data.error?.message || 'Analytics could not be loaded. Try again.';
        if (response.status === 401) message = 'Your session ended. Sign in again from the learning map.';
        if (response.status === 403) message = 'You need a curator account for this.';
        showError(message);
        return;
      }
      const lessons = Array.isArray(data.lessons) ? data.lessons : [];
      $('analytics-rows').replaceChildren(...lessons.map(row));
      $('analytics-status').textContent = lessons.length
        ? 'Showing ' + lessons.length + ' published lessons. Threshold: ' + data.threshold + '%.'
        : 'No published lessons yet.';
    } catch (_) {
      showError('Analytics could not be loaded. Check your connection and try again.');
    }
  }

  $('threshold').onchange = load;
  $('sort').onchange = load;
  load();
})();