(() => {
  'use strict';
  const { ADL } = window.ADL_PICK_CHARTS;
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
  const last = ADL.length - 1;
  const ticks = [0, 200, 400, 600, 800, 1000];
  const labels = [0, 15, 31, 47, 63, 79, 95];
  const xAt = (index, width) => left + index * (width - left - right) / last;

  const yAt = (value, h) => 14 + (1 - value / ticks.at(-1)) * (h - 46);

  function draw(i) {
    const w = svg.clientWidth, h = svg.clientHeight;
    const x = index => xAt(index, w);
    const y = value => yAt(value, h);
    preview.hidden = true;
    svg.classList.remove('tracing');
    svg.setAttribute('aria-label', `Points for picks 1 to ${ADL.length}, linear scale. Selected pick ${i + 1}.`);
    const parts = ['<g class="y-axis" fill="#52667c" font-size="11">'];
    for (const t of ticks) {
      parts.push(`<path d="M${left} ${y(t)}H${w-right}" stroke="${t === 0 ? '#9cabbc' : '#dee5ed'}"/>
        <text x="${left-14}" y="${y(t)+4}" text-anchor="end">${t.toLocaleString('en-US')}</text>`);
    }
    parts.push('</g><g class="x-axis" fill="#52667c" font-size="12">');
    for (const k of labels) {
      if (k === i) parts.push(`<rect x="${x(k)-14}" y="${h-25}" width="28" height="21" rx="5" fill="#192f49"/>`);
      parts.push(`<text x="${x(k)}" y="${h-10}" text-anchor="middle" ${k === i ? 'fill="white" font-weight="700"' : ''}>${k+1}</text>`);
    }
    parts.push('</g>');
    const d = ADL.map((v,k) => x(k) + ',' + y(v)).join(' ');
    parts.push(`<polyline points="${d}" fill="none" stroke="currentColor" stroke-width="3.4" stroke-linejoin="round"/>
      <g class="marker"><path d="M${x(i)} 5V${h-30}" stroke="#8190a1" stroke-dasharray="3 3"/>
      <circle cx="${x(i)}" cy="${y(ADL[i])}" r="5" stroke="white" stroke-width="1.2" fill="currentColor"/>`);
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
  function indexAt(e) {
    const rect = svg.getBoundingClientRect();
    const fraction = (e.clientX - rect.left - left)/(rect.width - left - right);
    return Math.round(last * Math.max(0, Math.min(1, fraction)));
  }
  function trace(e) {
    const i = indexAt(e);
    const w = svg.clientWidth, h = svg.clientHeight;
    const x = xAt(i, w);
    const marker = svg.querySelector('.marker');
    const circle = marker.querySelector('circle');
    const y = yAt(ADL[i], h);
    svg.classList.add('tracing');
    marker.querySelector('path').setAttribute('d', `M${x} 5V${h-30}`);
    circle.setAttribute('cx', x);
    circle.setAttribute('cy', y);
    preview.innerHTML = `<strong>Trade Chart Val</strong><span>Pick ${i+1}</span><div>${number(ADL[i])} points</div>`;
    preview.hidden = false;
    const width = preview.offsetWidth;
    const offset = x + width + 14 <= w ? x + 14 : x - width - 14;
    preview.style.left = Math.max(0, offset) + 'px';
    preview.style.top = Math.max(0, Math.min(h-preview.offsetHeight, y-preview.offsetHeight/2)) + 'px';
  }
  svg.addEventListener('click', e => {
    select(indexAt(e));
    if (e.pointerType !== 'touch') trace(e);
  });
  svg.addEventListener('pointermove', trace);
  svg.addEventListener('pointerdown', trace);
  svg.addEventListener('pointerleave', render);
  svg.addEventListener('pointercancel', render);
  pick.addEventListener('input', render);
  byId('find').addEventListener('click', () => {
    byId('wr-all-values').scrollIntoView({block:'center'});
    grid.querySelector('[aria-current]').focus();
  });
  new ResizeObserver(render).observe(svg);
  render();
})();
