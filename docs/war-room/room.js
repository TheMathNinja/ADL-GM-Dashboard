(() => {
  'use strict';
  const { NFC, AFC, ADL } = window.ADL_PICK_CHARTS;
  const markets = ['NFC', 'AFC', 'Combo', 'Gap'];
  const series = [NFC, AFC, ADL, AFC.map((v, i) => v - NFC[i])];
  const dashes = ['none', '12 6', '4 5', 'none'];
  const colors = ['#155eae', '#b13237', '#1c324c', '#00685f'];
  const panel = document.getElementById('wr-chart');
  const svg = panel.querySelector('svg');
  const byId = id => document.getElementById(id);
  const pick = byId('pick'), view = byId('view');
  const body = document.querySelector('#wr-charts tbody');
  const number = (value, i) => (i === 3 && value > 0 ? '+' : '') + value.toLocaleString('en-US');
  const css = name => name.toLowerCase();

  for (let i = 0; i < 96; i++) {
    const row = body.insertRow();
    const th = document.createElement('th');
    th.scope = 'row';
    th.textContent = i + 1;
    row.append(th);
    series.forEach((values, j) => {
      const cell = row.insertCell();
      cell.className = css(markets[j]);
      cell.textContent = number(values[i], j);
    });
    row.addEventListener('click', () => select(i));
  }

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
    const gap = view.value === 'gap';
    const lines = gap ? [3] : [0, 1, 2];
    // Keep the chosen window size even at the first and last picks.
    const count = NFC.length / zoomLevels[zoom];
    const first = Math.max(0, Math.min(i - Math.floor(count / 2), NFC.length - count));
    const last = first + count - 1;
    const visible = j => series[j].slice(first, last + 1);
    const ticks = zoom > 0 ? ticksFor(lines.flatMap(visible)) :
      gap ? [-10, 0, 10, 20, 30, 40, 50, 60] : [0, 200, 400, 600, 800, 1000];
    const min = ticks[0], max = ticks.at(-1);
    const x = index => left + (index - first) * (w - left - right) / (last - first);
    const y = value => 14 + (max - value) * (h - 46) / (max - min);
    axes = {x, first, last, lines};
    preview.hidden = true;
    const title = gap ? 'AFC minus NFC' : 'NFC, AFC and combined ADL';
    svg.setAttribute('aria-label', `${title} points for picks ${first + 1} to ${last + 1}, linear scale. Selected pick ${i + 1}.`);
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
    for (const j of lines) {
      const d = visible(j).map((v,k) => x(first+k) + ',' + y(v)).join(' ');
      parts.push(`<polyline points="${d}" fill="none" stroke="${colors[j]}" stroke-width="2.4"
        stroke-linejoin="round" stroke-dasharray="${dashes[j]}"/>`);
    }
    parts.push(`<g class="marker"><path d="M${x(i)} 5V${h-30}" stroke="#8190a1" stroke-dasharray="3 3"/>`);
    // Concentric markers keep coincident market values visible at their true height.
    for (const j of lines) {
      const overlaps = lines.filter(k => k > j && Math.abs(y(series[j][i]) - y(series[k][i])) < 4).length;
      parts.push(`<circle cx="${x(i)}" cy="${y(series[j][i])}" r="${4 + overlaps*3}" stroke="white" stroke-width="1.2" fill="${colors[j]}"/>`);
    }
    svg.innerHTML = parts.join('') + '</g>';
  }

  function select(i) {
    pick.value = i + 1;
    byId('number').textContent = i + 1;
    body.querySelector('.active')?.classList.remove('active');
    body.rows[i].classList.add('active');
    panel.querySelector('.numbers').innerHTML = markets.slice(0, 3).map((name,j) =>
      `<div class="${css(name)}"><span>${name}</span>
      <b>${number(series[j][i],j)}</b></div>`).join('');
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
    preview.innerHTML = `Pick ${i+1}` + axes.lines.map(j =>
      `<div class="${css(markets[j])}">${j === 3 ? 'AFC − NFC' : markets[j]} <b>${number(series[j][i],j)}</b></div>`).join('');
    preview.hidden = false;
    const x = axes.x(i);
    preview.style.left = (x + 14 + preview.offsetWidth <= svg.clientWidth ? x + 14 : x - 14 - preview.offsetWidth) + 'px';
  });
  svg.addEventListener('pointerleave', () => { preview.hidden = true; });
  pick.addEventListener('input', render);
  view.addEventListener('change', render);
  byId('find').addEventListener('click', () => {
    byId('wr-all-values').open = true;
    const row = body.querySelector('.active');
    row.scrollIntoView({block:'center', inline:'nearest'});
    body.closest('.scroll').focus({preventScroll:true});
  });
  new ResizeObserver(render).observe(svg);
  render();
})();
