(() => {
  'use strict';
  const data = window.ADL_PICK_CHARTS;
  const markets = ['ADL', 'NFC', 'AFC', 'Gap'];
  const modes = ['current', 'both'];
  const byId = id => document.getElementById(id);
  const pick = byId('pick'), view = byId('view');
  const body = document.querySelector('#wr-charts tbody');
  const series = {};
  const number = (value, i) => (i === 3 && value > 0 ? '+' : '') + value.toLocaleString('en-US');
  const css = name => name.toLowerCase();
  const colors = ['#1c324c', '#155eae', '#b13237', '#00685f'];

  for (const mode of modes) {
    const gap = data.AFC[mode].map((v, i) => v - data.NFC[mode][i]);
    series[mode] = [data.ADL[mode], data.NFC[mode], data.AFC[mode], gap];
    for (const name of markets) {
      const th = document.createElement('th');
      th.scope = 'col';
      th.className = css(name);
      th.textContent = name;
      byId('markets').append(th);
    }
  }
  for (let i = 0; i < 96; i++) {
    const row = body.insertRow();
    const th = document.createElement('th');
    th.scope = 'row';
    th.textContent = i + 1;
    row.append(th);
    for (const mode of modes) series[mode].forEach((values, j) => {
      const cell = row.insertCell();
      cell.className = css(markets[j]);
      cell.textContent = number(values[i], j);
    });
    row.addEventListener('click', () => select(i));
  }

  const axes = {};
  const left = 42, right = 16;
  function draw(mode) {
    const svg = byId(mode).querySelector('svg');
    const w = svg.clientWidth, h = svg.clientHeight;
    const log = view.value === 'log', gap = view.value === 'gap';
    const ticks = gap ? [-10, 0, 20, 40, 60, 80] :
      log ? [5, 10, 25, 50, 100, 250, 500, 1000] : [0, 200, 400, 600, 800, 1000];
    const scale = log ? Math.log : n => n;
    const min = scale(ticks[0]), max = scale(ticks.at(-1));
    const x = i => left + i * (w - left - right) / 95;
    const y = v => 14 + (max - scale(v)) * (h - 46) / (max - min);
    const lines = gap ? [3] : [1, 2, 0];
    axes[mode] = {x, y, lines};
    const parts = ['<g fill="#52667c" font-size="11">'];
    for (const t of ticks) {
      parts.push(`<path d="M${left} ${y(t)}H${w-right}" stroke="${t === 0 ? '#9cabbc' : '#dee5ed'}"/>
        <text x="${left-8}" y="${y(t)+4}" text-anchor="end">${t.toLocaleString('en-US')}</text>`);
    }
    for (const t of [1, 16, 32, 48, 64, 80, 96]) {
      parts.push(`<text x="${x(t-1)}" y="${h-10}" text-anchor="middle">${t}</text>`);
    }
    parts.push('</g>');
    for (const j of lines) {
      const d = series[mode][j].map((v,i) => x(i) + ',' + y(v)).join(' ');
      parts.push(`<polyline points="${d}" fill="none" stroke="${colors[j]}" stroke-width="2.4"
        stroke-linejoin="round" stroke-dasharray="${j === 0 ? '5 4' : 'none'}"/>`);
    }
    svg.innerHTML = parts.join('') + '<g class="marker"></g>';
  }

  function select(i) {
    pick.value = i + 1;
    byId('number').textContent = i + 1;
    body.querySelector('.active')?.classList.remove('active');
    body.rows[i].classList.add('active');
    for (const mode of modes) {
      const panel = byId(mode), {x,y,lines} = axes[mode];
      panel.querySelector('.numbers').innerHTML = markets.map((name,j) =>
        `<div class="${css(name)}"><span>${['┅ ADL','━ NFC','━ AFC','AFC − NFC'][j]}</span>
        <b>${number(series[mode][j][i],j)}</b></div>`).join('');
      panel.querySelector('.marker').innerHTML =
        `<path d="M${x(i)} 10V${panel.querySelector('svg').clientHeight-30}" stroke="#8190a1" stroke-dasharray="3 3"/>` +
        lines.map(j => `<circle cx="${x(i)}" cy="${y(series[mode][j][i])}" r="4" stroke="white" stroke-width="1.4" fill="${colors[j]}"/>`).join('');
    }
  }
  function render() {
    if (byId('wr-charts').hidden) return;
    modes.forEach(draw);
    select(Number(pick.value)-1);
  }
  for (const svg of document.querySelectorAll('#wr-charts section svg')) {
    const choose = e => {
      const rect = svg.getBoundingClientRect();
      const index = Math.round(95 * (e.clientX - rect.left - left)/(rect.width - left - right));
      select(Math.max(0, Math.min(95, index)));
    };
    svg.addEventListener('click', choose);
    svg.addEventListener('pointermove', e => { if (e.pointerType === 'mouse') choose(e); });
  }
  pick.addEventListener('input', () => select(Number(pick.value)-1));
  view.addEventListener('change', render);
  byId('find').addEventListener('click', () => {
    const row = body.querySelector('.active');
    row.scrollIntoView({block:'center', inline:'nearest'});
    body.closest('.scroll').focus({preventScroll:true});
  });
  new ResizeObserver(render).observe(document.querySelector('.charts'));
  render();
})();
