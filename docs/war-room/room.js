(() => {
  'use strict';
  const { ADL } = window.ADL_PICK_CHARTS;
  const color = '#713bb3';
  const panel = document.getElementById('wr-chart');
  const svg = panel.querySelector('svg');
  const byId = id => document.getElementById(id);
  const pick = byId('pick');
  const grid = byId('pick-grid');
  const number = value => value.toLocaleString('en-US');

  const perColumn = 16;
  const cells = ADL.map((points, i) => {
    if (i % perColumn === 0) {
      const column = document.createElement('div');
      column.innerHTML = '<div class="column-head" aria-hidden="true"><span>Pick</span><span>Value</span></div>';
      grid.append(column);
    }
    const cell = document.createElement('button');
    cell.type = 'button';
    cell.tabIndex = -1;
    cell.innerHTML = `<span>${i + 1}</span><b>${number(points)}</b>`;
    cell.setAttribute('aria-label', `Pick ${i + 1}, All ADL ${number(points)} points`);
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
    const count = ADL.length / zoomLevels[zoom];
    const first = Math.max(0, Math.min(i - Math.floor(count / 2), ADL.length - count));
    const last = first + count - 1;
    const visible = ADL.slice(first, last + 1);
    const ticks = zoom > 0 ? ticksFor(visible) : [0, 200, 400, 600, 800, 1000];
    const min = ticks[0], max = ticks.at(-1);
    const x = index => left + (index - first) * (w - left - right) / (last - first);
    const y = value => 14 + (max - value) * (h - 46) / (max - min);
    axes = {x, first, last};
    preview.hidden = true;
    svg.setAttribute('aria-label', `All ADL points for picks ${first + 1} to ${last + 1}, linear scale. Selected pick ${i + 1}.`);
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
    const d = visible.map((v,k) => x(first+k) + ',' + y(v)).join(' ');
    parts.push(`<polyline points="${d}" fill="none" stroke="${color}" stroke-width="3.4" stroke-linejoin="round"/>
      <g class="marker"><path d="M${x(i)} 5V${h-30}" stroke="#8190a1" stroke-dasharray="3 3"/>
      <circle cx="${x(i)}" cy="${y(ADL[i])}" r="5" stroke="white" stroke-width="1.2" fill="${color}"/>`);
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
    panel.querySelector('.numbers b').textContent = number(ADL[i]);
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
    preview.innerHTML = `Pick ${i+1}<div class="all-adl">All ADL <b>${number(ADL[i])}</b></div>`;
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
