(() => {
  'use strict';
  const { NFC, AFC, ADL } = window.ADL_PICK_CHARTS;
  // Draw the solid curve first so the conference dashes stay visible where values coincide.
  const lines = [
    {name: 'All ADL', values: ADL, color: '#713bb3', dash: 'none', width: 3.4},
    {name: 'NFC', values: NFC, color: '#155eae', dash: '9 6', width: 2.2},
    {name: 'AFC', values: AFC, color: '#b13237', dash: '4 5', width: 2.2}
  ];
  const tabValues = {'tab-nfc': NFC, 'tab-afc': AFC, 'tab-adl': ADL};
  const panel = document.getElementById('wr-chart');
  const svg = panel.querySelector('svg');
  const byId = id => document.getElementById(id);
  const pick = byId('pick');
  const grid = byId('pick-grid');
  const tabs = Array.from(document.querySelectorAll('#wr-all-values [role=tab]'));
  const number = value => value.toLocaleString('en-US');
  const css = name => name.toLowerCase().replace(' ', '-');

  const perColumn = 16;
  const cells = NFC.map((_, i) => {
    if (i % perColumn === 0) {
      const column = document.createElement('div');
      column.innerHTML = '<div class="column-head" aria-hidden="true"><span>Pick</span><span>Value</span></div>';
      grid.append(column);
    }
    const cell = document.createElement('button');
    cell.type = 'button';
    cell.tabIndex = -1;
    cell.innerHTML = `<span>${i + 1}</span><b></b>`;
    cell.addEventListener('click', () => select(i));
    cell.addEventListener('keydown', event => {
      const step = {ArrowUp: -1, ArrowDown: 1, ArrowLeft: -perColumn, ArrowRight: perColumn}[event.key];
      if (!step) return;
      event.preventDefault();
      if (cells[i + step]) {
        select(i + step);
        cells[i + step].focus();
      }
    });
    grid.lastElementChild.append(cell);
    return cell;
  });

  function showMarket(index) {
    tabs.forEach((tab, j) => {
      tab.setAttribute('aria-selected', j === index);
      tab.tabIndex = j === index ? 0 : -1;
    });
    const tab = tabs[index];
    grid.setAttribute('aria-labelledby', tab.id);
    cells.forEach((cell, i) => {
      const value = number(tabValues[tab.id][i]);
      cell.lastElementChild.textContent = value;
      cell.setAttribute('aria-label', `Pick ${i + 1}, ${tab.textContent} ${value} points`);
    });
  }
  tabs.forEach((tab, i) => {
    tab.addEventListener('click', () => showMarket(i));
    tab.addEventListener('keydown', event => {
      const next = {ArrowLeft: (i + tabs.length - 1) % tabs.length, ArrowRight: (i + 1) % tabs.length,
        Home: 0, End: tabs.length - 1}[event.key];
      if (next === undefined) return;
      event.preventDefault();
      showMarket(next);
      tabs[next].focus();
    });
  });
  showMarket(tabs.findIndex(tab => tab.getAttribute('aria-selected') === 'true'));

  const preview = panel.querySelector('.preview');
  const left = 48, right = 16;
  const zoomIn = byId('zoom-in'), zoomOut = byId('zoom-out');
  const zoomLevels = [1, 2, 4, 8, 16];
  let zoom = 0, axes;

  // Use a single linear scale across the visible series, including when values tie.
  function ticksFor(values) {
    const low = Math.min(...values), high = Math.max(...values);
    const step = [1, 2, 5, 10, 20, 25, 50, 100, 200].find(n => high - low <= 5 * n);
    let min = Math.floor(low / step) * step;
    let max = Math.ceil(high / step) * step;
    if (max - min < 4 * step) {
      min = (Math.round((low + high) / (2 * step)) - 2) * step;
      max = min + 4 * step;
    }
    return Array.from({length: (max - min) / step + 1}, (_, k) => min + k * step);
  }

  function draw(i) {
    const w = svg.clientWidth, h = svg.clientHeight;
    // Keep the chosen window size even at the first and last picks.
    const count = NFC.length / zoomLevels[zoom];
    const first = Math.max(0, Math.min(i - Math.floor(count / 2), NFC.length - count));
    const last = first + count - 1;
    const visible = line => line.values.slice(first, last + 1);
    const ticks = zoom > 0 ? ticksFor(lines.flatMap(visible)) : [0, 200, 400, 600, 800, 1000];
    const min = ticks[0], max = ticks.at(-1);
    const x = index => left + (index - first) * (w - left - right) / (last - first);
    const y = value => 14 + (max - value) * (h - 46) / (max - min);
    axes = {x, first, last};
    preview.hidden = true;
    svg.setAttribute('aria-label', `All ADL, NFC and AFC points for picks ${first + 1} to ${last + 1}, linear scale. Selected pick ${i + 1}.`);
    const parts = ['<g class="y-axis" fill="#52667c" font-size="11">'];
    for (const t of ticks) {
      parts.push(`<path d="M${left} ${y(t)}H${w-right}" stroke="${t === 0 ? '#9cabbc' : '#dee5ed'}"/>
        <text x="${left-14}" y="${y(t)+4}" text-anchor="end">${t.toLocaleString('en-US')}</text>`);
    }
    parts.push('</g><g class="x-axis" fill="#52667c" font-size="12">');
    const intervals = count <= 12 ? 5 : 6;
    const labels = zoom === 0 ? [0, 15, 31, 47, 63, 79, 95] :
      Array.from({length: intervals + 1}, (_, k) => first + Math.round(k * (count - 1) / intervals));
    for (const k of labels) {
      if (k === i) parts.push(`<rect x="${x(k)-14}" y="${h-25}" width="28" height="21" rx="5" fill="#192f49"/>`);
      parts.push(`<text x="${x(k)}" y="${h-10}" text-anchor="middle" ${k === i ? 'fill="white" font-weight="700"' : ''}>${k+1}</text>`);
    }
    parts.push('</g>');
    for (const line of lines) {
      const d = visible(line).map((v,k) => x(first+k) + ',' + y(v)).join(' ');
      parts.push(`<polyline points="${d}" fill="none" stroke="${line.color}" stroke-width="${line.width}"
        stroke-linejoin="round" stroke-dasharray="${line.dash}"/>`);
    }
    parts.push(`<g class="marker"><path d="M${x(i)} 5V${h-30}" stroke="#8190a1" stroke-dasharray="3 3"/>`);
    // Concentric markers keep coincident market values visible at their true height.
    for (const [j, line] of lines.entries()) {
      const overlaps = lines.slice(j + 1).filter(other => Math.abs(y(line.values[i]) - y(other.values[i])) < 4).length;
      parts.push(`<circle cx="${x(i)}" cy="${y(line.values[i])}" r="${4 + overlaps*3}" stroke="white" stroke-width="1.2" fill="${line.color}"/>`);
    }
    svg.innerHTML = parts.join('') + '</g>';
  }

  function select(i) {
    pick.value = i + 1;
    byId('number').textContent = i + 1;
    const current = grid.querySelector('[aria-current]');
    if (current) {
      current.removeAttribute('aria-current');
      current.tabIndex = -1;
    }
    cells[i].setAttribute('aria-current', 'true');
    cells[i].tabIndex = 0;
    panel.querySelector('.numbers').innerHTML = lines.map(({name, values}) =>
      `<div class="${css(name)}"><span>${name}</span>
      <b>${number(values[i])}</b></div>`).join('');
    draw(i);
  }

  function render() {
    select(Number(pick.value)-1);
  }
  function setZoom(level) {
    zoom = level;
    zoomOut.disabled = zoom === 0;
    zoomIn.disabled = zoom === zoomLevels.length - 1;
    byId('zoom-level').textContent = zoomLevels[zoom] + '×';
    draw(Number(pick.value) - 1);
  }
  function indexAt(e) {
    const rect = svg.getBoundingClientRect();
    const fraction = (e.clientX - rect.left - left)/(rect.width - left - right);
    return axes.first + Math.round((axes.last - axes.first) * Math.max(0, Math.min(1, fraction)));
  }
  zoomIn.addEventListener('click', () => setZoom(zoom + 1));
  zoomOut.addEventListener('click', () => setZoom(zoom - 1));
  svg.addEventListener('click', e => select(indexAt(e)));
  // Hover is transient. Moving the domain on pointermove would chase the cursor.
  svg.addEventListener('pointermove', e => {
    if (e.pointerType !== 'mouse') return;
    const i = indexAt(e);
    preview.innerHTML = `Pick ${i+1}` + lines.map(({name, values}) =>
      `<div class="${css(name)}">${name} <b>${number(values[i])}</b></div>`).join('');
    preview.hidden = false;
    const x = axes.x(i);
    preview.style.left = (x + 14 + preview.offsetWidth <= svg.clientWidth ? x + 14 : x - 14 - preview.offsetWidth) + 'px';
  });
  svg.addEventListener('pointerleave', () => { preview.hidden = true; });
  pick.addEventListener('input', render);
  byId('find').addEventListener('click', () => {
    byId('wr-all-values').scrollIntoView({block:'center'});
    grid.querySelector('[aria-current]').focus();
  });
  new ResizeObserver(render).observe(svg);
  render();
})();
