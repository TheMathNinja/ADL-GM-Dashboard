(() => {
  const root = document.getElementById('war-room');
  const el = id => document.getElementById('wr-' + id);
  const all = selector => root.querySelectorAll(selector);
  const escape = value => String(value ?? '').replaceAll('&', '&amp;').replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;').replaceAll('"', '&quot;');
  const number = n => n.toLocaleString('en-US');
  const stamp = seconds => seconds ? new Date(seconds * 1000).toLocaleString('en-US', {
    timeZone: 'America/New_York', month:'short', day:'numeric', hour:'numeric', minute:'2-digit'
  }) + ' ET' : 'unavailable';
  const empty = message => `<tr><td colspan="6" class="wr-empty">${message}</td></tr>`;
  const options = (id, label, values) => {
    const select = el(id), old = select.value;
    select.replaceChildren(new Option(label, ''), ...values.map(v => new Option(v, v)));
    if (values.includes(old)) select.value = old;
  };
  let data, teams, players, picks, taken, next;
  let conf = 'NFC', chart = 'Combined', side = 0;
  const sides = ['I give', 'I get'];
  const packages = [new Set(), new Set()];
  const future = () => el('year').value === 'future';
  const curves = mode => {
    const {NFC, AFC, ADL} = window.ADL_PICK_CHARTS;
    return {NFC: NFC[mode], AFC: AFC[mode], Combined: ADL[mode]};
  };
  const capital = curves('current');
  const valuation = () => curves(el('basis').value);

  function press(key, selected) {
    all('[data-' + key + ']').forEach(b => b.setAttribute('aria-pressed', b.dataset[key] === selected));
  }

  function club(code) {
    const t = teams.get(code);
    if (!t) return escape(code);
    return `<span class="wr-club" title="${escape(t.name)}"><img src="${escape(t.logo)}"
      referrerpolicy="no-referrer" width="26" height="26" alt="">${escape(code)}</span>`;
  }

  function draft(reset = false) {
    const projected = future();
    const season = document.getElementById('season');
    if (season) season.textContent = el('year').selectedOptions[0].text;
    picks = data[el('year').value]?.[conf] || [];
    taken = new Map(picks.filter(p => p.player && p.player !== '0000').map(p => [p.player, p]));
    next = projected ? null : picks.find(p => !p.player);
    const count = picks.filter(p => p.player).length;
    const complete = count === 96;
    const status = !picks.length ? 'Order unavailable' : projected ? 'Projected order' :
      complete ? 'Draft complete' : next ? `Next up · ${next.slot} ${next.owner}` : 'Awaiting next pick';
    el('summary').textContent = status;
    el('count').textContent = projected ? picks.length + ' picks' : count + ' / 96';
    el('count').title = projected ? 'Projected draft order' : 'Completed slots, including skips';
    el('board').hidden = projected;
    el('future').hidden = !projected;
    el('next').hidden = !next;
    options('team', 'All teams', [...teams.values()].filter(t => t.conf === conf).map(t => t.code).sort());
    el('note').textContent = projected ?
      '* Projected team. (t) Tied awards. Order from Playoff Picture and the Compensatory Picks Tracker.' :
      'MFL draft results · ' + (complete ? 'Checks every 5 minutes.' : 'Checks every 30 seconds.');
    const key = el('year').value;
    const saved = data.loading || data.errors?.includes(key);
    el('status').textContent = (saved ? 'Saved · ' : 'MFL · ') + stamp(data.updated?.[key]);
    drawOrder();
    if (projected) drawCapital();
    else drawBoard();
    if (reset) all('.wr-scroll').forEach(box => box.scrollTop = 0);
  }

  function pickOrigin(origin) {
    if (origin === 'Own') return '';
    if (!origin?.startsWith('via ')) return escape(origin);
    const team = escape(origin.slice(4));
    return `<span class="wr-trade" role="img" aria-label="Traded from ${team}" title="Traded from ${team}">
      <svg aria-hidden="true" width="16" height="16" viewBox="0 0 20 20" fill="none"
        stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M2 6h16m-4-4 4 4-4 4M18 14H2m4-4-4 4 4 4"/>
      </svg>${team}</span>`;
  }

  function drawOrder() {
    el('order').innerHTML = picks.map((p, i) => {
      if ((el('team').value && p.owner !== el('team').value) || !p.slot.startsWith(el('round').value)) return '';
      const player = players.get(p.player);
      const selection = !p.player ? '—' : p.player === '0000' ? 'Skipped' :
        player ? escape([player.name, player.nfl, player.pos].filter(Boolean).join(' ')) :
        'MFL #' + escape(p.player);
      const star = p.projected ? '<sup title="Projected team">*</sup>' : '';
      return `<tr class="${p === next ? 'wr-next' : ''}" style="--club:${teams.get(p.owner)?.color || '#667085'}">
        <td>${i+1}</td><td><b>${escape(p.slot)}</b></td><td>${club(p.owner)}${star}</td>
        <td>${pickOrigin(p.origin)}</td><td title="${p.time ? stamp(p.time) : ''}">${selection}</td></tr>`;
    }).join('') || empty('No picks for this selection.');
  }

  function nflPick(player) {
    if (!player.round || !player.pick) return 'UDFA';
    const slot = `${player.round}-${player.pick}`;
    const start = data.nflRoundStarts?.[player.round - 1];
    return start ? `${start + player.pick - 1} (${slot})` : slot;
  }

  function drawBoard() {
    const query = el('search').value.trim().toLowerCase(), pos = el('position').value;
    if (!picks.length && el('only').checked) {
      el('players').innerHTML = empty('Waiting for the draft order to confirm availability.');
      el('available').textContent = '';
      return;
    }
    const pool = [...players.values()].filter(p => !el('only').checked || !taken.has(p.id));
    el('available').textContent = [...players.keys()].filter(id => !taken.has(id)).length + ' available';
    el('players').innerHTML = pool.map((p, i) => {
      if ((pos && pos !== p.pos) || !p.name.toLowerCase().includes(query)) return '';
      const drafted = taken.get(p.id);
      return `<tr class="${drafted ? 'wr-taken' : ''}"><td>${i+1}</td><td><b>${escape(p.name)}</b></td>
        <td><span class="wr-pos">${escape(p.pos)}</span></td><td>${escape(p.nfl)}</td><td>${escape(nflPick(p))}</td>
        <td>${drafted ? escape(drafted.slot + ' · ' + drafted.owner) : '—'}</td></tr>`;
    }).join('') || empty(players.size ? 'No matching rookies.' : 'Waiting for MFL rookie data.');
  }

  function drawCapital() {
    el('cap-label').textContent = conf + ' chart';
    const totals = [...teams.values()].filter(t => t.conf === conf).map(t => {
      let points = 0;
      const owned = picks.filter((p, i) => {
        if (p.owner !== t.code) return false;
        points += capital[conf][i];
        return true;
      });
      return {team:t.code, count:owned.length, first:owned[0]?.slot || '—', points};
    });
    el('capital').innerHTML = !picks.length ? empty('No projections available.') :
      totals.sort((a, b) => b.points - a.points).map(t =>
        `<tr><td><button data-team="${escape(t.team)}">${club(t.team)}</button></td>
          <td>${t.count}</td><td>${escape(t.first)}</td><td><b>${number(t.points)}</b></td></tr>`).join('');
  }

  function drawCalculator() {
    root.querySelector('.wr-packages').innerHTML = packages.map((group,i) =>
      `<div><button data-side="${i}" aria-pressed="${side===i}">${sides[i]}<span>${group.size} ${group.size === 1 ? 'pick' : 'picks'}</span></button>
        <div>${[...group].sort((a,b) => a-b).map(n =>
          `<button data-remove="${n}" aria-label="Remove pick ${n} from ${sides[i]}">#${n} ×</button>`).join('') ||
          '<small>No picks selected</small>'}</div></div>`).join('');
    el('comparison').innerHTML = Object.entries(valuation()).map(([name, curve]) => {
      const [give,get] = packages.map(group => [...group].reduce((sum,n) => sum + curve[n-1], 0));
      const net = get-give, ready = give && get, sign = net > 0 ? '+' : '';
      const balance = !ready ? '—' : !net ? 'Even' :
        (100*Math.abs(net)/Math.max(give,get)).toFixed(1) + '% ' + (net>0 ? 'more in' : 'more out');
      return `<tr><td><b>${name}</b></td><td>${number(give)}</td><td>${number(get)}</td>
        <td>${ready ? sign + number(net) : '—'}</td>
        <td class="${ready && net ? (net > 0 ? 'wr-positive' : 'wr-negative') : ''}">${balance}</td></tr>`;
    }).join('');
    el('swap').disabled = el('clear').disabled = !packages.some(g => g.size);
  }

  function drawTrades() {
    press('chart', chart);
    el('trades').dataset.curve = chart;
    drawCalculator();
    for (const panel of all('#wr-charts .charts section')) {
      panel.classList.toggle('in-use', panel.id === el('basis').value);
    }
    el('values').innerHTML = valuation()[chart].map((value,i) => {
      const owner = packages.findIndex(group => group.has(i+1));
      const selected = owner >= 0;
      return `<button data-pick="${i+1}" aria-pressed="${selected}" data-owner="${selected ? owner : ''}">
        <span>#${i+1}${selected ? ' · '+sides[owner] : ''}</span><b>${number(value)}</b></button>`;
    }).join('');
  }

  root.addEventListener('click', e => {
    const button = e.target.closest('button');
    if (!button) return;
    const d = button.dataset;
    if (button === el('refresh')) return refresh(true);
    if (!data && el('draft').contains(button)) return;
    if (d.conf) {
      conf = d.conf;
      press('conf', conf);
      el('team').value = '';
      return draft(true);
    }
    if (d.team || button === el('next')) {
      el('team').value = d.team || '';
      el('round').value = '';
      drawOrder();
      el('order').closest('.wr-scroll').scrollTop = 0;
      const target = d.team ? el('draft') : root.querySelector('.wr-next');
      target?.scrollIntoView({block: d.team ? 'start' : 'center'});
      return;
    }
    if (!button.closest('#wr-trades') || el('charts').contains(button)) return;
    if (d.chart) chart = d.chart;
    if (d.side != null) side = Number(d.side);
    if (button === el('swap')) { packages.reverse(); side = 1-side; }
    if (button === el('clear')) { packages.forEach(g => g.clear()); side = 0; }
    if (d.pick || d.remove) {
      const n = Number(d.pick || d.remove);
      const group = packages.find(g => g.has(n));
      if (group) group.delete(n);
      else packages[side].add(n);
    }
    drawTrades();
    if (d.pick) {
      root.querySelector(`[data-pick="${d.pick}"]`).focus({preventScroll:true});
      const slider = document.getElementById('pick');
      slider.value = d.pick;
      slider.dispatchEvent(new Event('input'));
    }
    if (d.side) root.querySelector(`[data-side="${d.side}"]`).focus();
  });
  root.addEventListener('error', e => { if (e.target.tagName === 'IMG') e.target.hidden = true; }, true);
  el('year').onchange = () => draft(true);
  for (const id of ['round','team']) el(id).onchange = drawOrder;
  for (const id of ['search','only','position']) el(id).oninput = drawBoard;
  el('basis').onchange = drawTrades;
  drawTrades();

  function receive(feed) {
    if (!data || feed.season !== data.season) {
      // Keep the same draft selected as it moves from projections to live results.
      const year = el('year');
      const target = year.selectedOptions[0]?.text ?? document.querySelector('[data-gm-module-header]').dataset.season;
      year.replaceChildren(new Option(String(feed.season), 'results'),
        new Option(String(feed.season + 1), 'future'));
      year.value = Number(target) === feed.season + 1 ? 'future' : 'results';
    }
    // Live MFL results may arrive separately from the season's NFL draft order.
    if (data?.season === feed.season) feed.nflRoundStarts ??= data.nflRoundStarts;
    data = feed;
    teams = new Map(Object.values(data.teams || {}).map(t => [t.code,t]));
    const pool = (data.players || []).sort((a,b) => (a.round || 99)-(b.round || 99) ||
      (a.pick || 99)-(b.pick || 99) || a.name.localeCompare(b.name));
    players = new Map(pool.map(p => [p.id,p]));
    options('position','All positions',[...new Set(pool.map(p => p.pos))].sort());
    el('warning').hidden = !data.errors?.length;
    el('warning').textContent = data.errors?.length ? 'Refresh unavailable for ' + data.errors.join(', ') +
      '. Showing saved data where available.' : '';
    draft();
  }

  // Same-origin in the Shiny preview. Pages reads the public, filtered MFL feed.
  const endpoint = location.hostname === 'themathninja.github.io'
    ? 'https://themathninja-adl-ext-calculator.share.connect.posit.cloud/?tool=war-room-feed'
    : new URL('../?tool=war-room-feed', document.baseURI).href;
  let timer, pending = false;
  async function read(url) {
    const response = await fetch(url, {cache:'no-store', signal:AbortSignal.timeout(45000)});
    if (!response.ok) throw new Error('Draft feed unavailable');
    const feed = await response.json();
    if (!feed.season || !feed.teams) throw new Error('Missing draft data');
    return feed;
  }

  async function refresh(manual = false) {
    if (pending) return;
    clearTimeout(timer);
    pending = true;
    el('refresh').disabled = true;
    el('status').textContent = 'Checking MFL…';
    try {
      receive(await read(endpoint + (manual ? '&refresh=1' : '')));
    } catch {
      if (data) receive({...data, errors: ['results', 'players', 'future']});
      else {
        el('warning').hidden = false;
        el('warning').textContent = 'Could not load the draft. Please refresh to try again.';
        el('status').textContent = 'Draft unavailable';
      }
    } finally {
      el('refresh').disabled = false;
      pending = false;
      const done = ['NFC','AFC'].every(c => data?.results?.[c]?.length === 96 &&
        data.results[c].every(p => p.player));
      timer = setTimeout(() => refresh(), done && !data.errors?.length ? 300000 : 30000);
    }
  }
  read('snapshot.json').then(saved => {
    if (!data) receive({...saved, loading:true});
    else if (data.season === saved.season && !data.nflRoundStarts) {
      data.nflRoundStarts = saved.nflRoundStarts;
      drawBoard();
    }
  }).catch(() => {}); // The live response works independently of the saved copy.
  refresh();
})();
