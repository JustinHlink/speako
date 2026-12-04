'use strict';

globalThis.SpeakoSummaryComparison = {
  append(panel, comparison) {
    if (!comparison) return;
    const heading = document.createElement('h3');
    heading.textContent = 'Compare with your last completed attempt';
    const table = document.createElement('table');
    table.setAttribute('aria-label', 'Target vocabulary score comparison');
    const header = document.createElement('tr');
    const scores = document.createElement('tr');
    for (const [label, score] of [
      ['Previous attempt', comparison.previous],
      ['This attempt', comparison.current],
    ]) {
      const th = document.createElement('th');
      th.scope = 'col';
      th.textContent = label;
      const td = document.createElement('td');
      td.textContent = `${score.percent}% (${score.used} of ${score.total} target words)`;
      header.append(th);
      scores.append(td);
    }
    const labels = document.createElement('thead');
    const values = document.createElement('tbody');
    labels.append(header);
    values.append(scores);
    table.append(labels, values);
    panel.append(heading, table);
  },
};
