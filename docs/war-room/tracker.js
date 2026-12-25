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
  const empty = (message, columns = 4) => `<tr><td colspan="${columns}" class="wr-empty">${message}</td></tr>`;
  const positionOrder = ['QB', 'RB', 'WR', 'TE', 'PK', 'PN', 'DT', 'DE', 'LB', 'CB', 'S'];
  // Older live feeds omit colleges. Only match fallback IDs within the same draft.
  let savedSeason;
  const savedSchools = new Map();
  function collegeLogo(p) {
    const school = p.school || (data.season === savedSeason && savedSchools.get(p.id));
    const logo = window.ADL_COLLEGE_LOGOS?.[school];
    if (!school || !logo) return '';
    const src = typeof logo === 'number' ? `https://a.espncdn.com/i/teamlogos/ncaa/500/${logo}.png` : logo;
    return `<img class="wr-college" width="22" height="22" loading="lazy" referrerpolicy="no-referrer"
      src="${escape(src)}" title="${escape(school)}" alt="${useMocks ? '' : escape(school)}">`;
  }
  el('players').addEventListener('error', event => {
    if (event.target.matches('.wr-college')) event.target.hidden = true;
  }, true);

  function playerLabel(p, logo = '') {
    const details = [p.nfl, p.pos].filter(Boolean).join(' ');
    return `<strong>${escape(p.name)}</strong>` + logo + (details ? ` <span class="wr-details">${escape(details)}</span>` : '');
  }
  const pickDate = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', weekday: 'short', month: 'short', day: 'numeric', year: 'numeric',
    hour: 'numeric', minute: '2-digit', second: '2-digit', hour12: true
  });

  function selectionTime(pick) {
    if (!pick.player || !(pick.time > 0)) return '';
    const date = new Date(pick.time * 1000);
    if (!Number.isFinite(date.getTime())) return '';
    const parts = Object.fromEntries(pickDate.formatToParts(date).map(p => [p.type, p.value]));
    const day = `${parts.weekday} ${parts.month} ${parts.day}`;
    const time = `${parts.hour}:${parts.minute}:${parts.second} ${parts.dayPeriod === 'AM' ? 'a.m.' : 'p.m.'}`;
    return `<time datetime="${date.toISOString()}"><span>${day}</span> <span>${time}</span> <span>ET ${parts.year}</span></time>`;
  }

  const options = (id, label, values) => {
    const select = el(id), old = select.value;
    select.replaceChildren(new Option(label, ''), ...values.map(v => new Option(v, v)));
    if (values.includes(old)) select.value = old;
  };
  let data, teams, players, picks, taken, next;
  let conf = 'NFC';
  const sides = ['I give', 'I get'];
  const mock = window.ADL_MOCK_DRAFT;
  let useMocks = false;
  if (mock) {
    el('mock-title').textContent = mock.year + ' consensus mock draft';
    el('mock-date').dateTime = mock.date;
    el('mock-date').textContent = new Date(mock.date + 'T12:00:00').toLocaleDateString('en-US',
      {month: 'short', day: 'numeric', year: 'numeric'});
    el('sources').innerHTML = Object.entries(mock.sources).map(([name, url]) =>
      `<a href="${escape(url)}" target="_blank" rel="noopener noreferrer">${escape(name)}</a>`).join(' · ');
  }
  const future = () => el('year').value === 'future';
  const { ADL } = window.ADL_PICK_CHARTS;

  function press(key, selected) {
    all('[data-' + key + ']').forEach(b => b.setAttribute('aria-pressed', b.dataset[key] === selected));
  }

  function club(code, title) {
    const t = teams.get(code);
    if (!t) return escape(code);
    return `<span class="wr-club" title="${escape(title ?? t.name)}"><img src="${escape(t.logo)}"
      referrerpolicy="no-referrer" width="26" height="26" alt="">${escape(code)}</span>`;
  }

  let ticker, receivedAt;
  function showClock(projected, complete) {
    clearInterval(ticker);
    const [current, following] = picks.filter(p => !p.player);
    el('summary').hidden = complete || !current;
    el('count').textContent = complete ? 'Draft completed' : !picks.length ? 'Order unavailable' :
      projected ? 'Projected order' : !current ? 'Awaiting next pick' : '';
    if (el('summary').hidden) return;

    for (const [id, pick] of [['on-clock', current], ['upcoming', following]]) {
      el(id).innerHTML = pick ? club(pick.owner) + ' <small>' + escape(pick.slot) + '</small>' : '—';
    }
    const clock = data.clocks?.[conf];
    const display = el('time');
    const note = el('clock-note');
    note.textContent = '';
    if (projected || data.loading || data.errors?.includes('results') || !clock?.start) {
      display.textContent = projected ? 'Not started' :
        data.loading || data.errors?.includes('results') ? 'Unavailable' : clock?.state || 'Unavailable';
      return;
    }

    // Recompute from server time so tab throttling and the user's clock cannot skew the timer.
    function tick() {
      const now = data.serverTime + (performance.now() - receivedAt) / 1000;
      if (!Number.isFinite(now) || !clock.limit) {
        display.textContent = 'Unavailable';
        return;
      }
      let elapsed = now - clock.start, paused = false;
      for (const [from, to] of clock.pauses || []) {
        elapsed -= Math.max(0, Math.min(now, to) - Math.max(clock.start, from));
        if (from <= now && now < to) paused = true;
      }
      const seconds = Math.max(0, Math.ceil(clock.limit - Math.max(0, elapsed)));
      display.textContent = now < clock.start ? 'Not started' :
        [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
          .map(n => String(n).padStart(2, '0')).join(':');
      note.textContent = !seconds ? 'Awaiting MFL' : paused ? 'Paused' : clock.estimated ? 'Estimated' : '';
    }
    tick();
    ticker = setInterval(tick, 1000);
  }

  function draft(reset = false) {
    const projected = future();
    const season = document.getElementById('season');
    if (season) season.textContent = el('year').selectedOptions[0].text;
    picks = data[el('year').value]?.[conf] || [];
    taken = new Map(picks.filter(p => p.player && p.player !== '0000').map(p => [p.player, p]));
    const complete = !projected && (data.clocks?.[conf]?.over ||
      (picks.length === 96 && picks.every(p => p.player)));
    next = projected || complete ? null : picks.find(p => !p.player);
    showClock(projected, complete);
    // Never reuse a mock for a different class or mix it with conference selections.
    const showMocks = mock?.year === Number(el('year').selectedOptions[0].text) &&
      !taken.size && (projected || !players.size);
    if (useMocks !== showMocks) {
      el('search').value = '';
      el('position').value = '';
    }
    useMocks = showMocks;
    el('consensus').hidden = !useMocks;
    el('availability').hidden = projected || useMocks;
    el('nfl-column').textContent = useMocks ? 'Avg. pick' : 'NFL pick';
    el('adl-column').textContent = useMocks ? 'Mocks' : 'ADL pick';
    el('player-list').setAttribute('aria-label', useMocks ? 'Consensus mock draft rankings' : 'Rookies by NFL draft capital');
    const pool = useMocks ? mock.players : projected ? [] : [...players.values()];
    setPositions('position', pool);
    el('future').hidden = !projected;
    el('next').hidden = !next;
    const position = el('draft-position');
    position.disabled = projected || !players.size;
    position.title = projected ? 'Positions are available once players are selected.' : '';
    if (position.disabled) position.value = '';
    options('team', 'All teams', [...teams.values()].filter(t => t.conf === conf).map(t => t.code).sort());
    el('note').textContent = projected ?
      '* Projected team. (t) Tied awards. Order from Playoff Picture and the Compensatory Picks Tracker.' :
      'MFL draft results · ' + (complete ? 'Checks every 5 minutes.' : 'Checks every 30 seconds.');
    const key = el('year').value;
    const saved = data.loading || data.errors?.includes(key);
    el('status').textContent = (saved ? 'Saved · ' : 'MFL · ') + stamp(data.updated?.[key]);
    drawOrder();
    if (projected) drawCapital();
    drawBoard();
    if (reset) all('.wr-scroll').forEach(box => box.scrollTop = 0);
  }

  function pickOrigin(origin) {
    if (origin === 'Own') return '';
    if (!origin?.startsWith('via ')) return escape(origin);
    const team = origin.slice(4);
    const label = 'Traded from ' + team;
    return `<span class="wr-trade" role="img" aria-label="${escape(label)}" title="${escape(label)}">
      <svg aria-hidden="true" width="16" height="16" viewBox="0 0 20 20" fill="none"
        stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M2 6h16m-4-4 4 4-4 4M18 14H2m4-4-4 4 4 4"/>
      </svg>${club(team, label)}</span>`;
  }

  function drawOrder() {
    const position = el('draft-position').value;
    el('order').innerHTML = picks.map((p, i) => {
      if ((el('team').value && p.owner !== el('team').value) || !p.slot.startsWith(el('round').value)) return '';
      const player = players.get(p.player);
      if (position && player?.pos !== position) return '';
      const selection = !p.player ? '—' : p.player === '0000' ? 'Skipped' :
        player ? playerLabel(player) :
        'MFL #' + escape(p.player);
      const star = p.projected ? '<sup title="Projected team">*</sup>' : '';
      return `<tr class="${p === next ? 'wr-next' : ''}" data-owner="${escape(p.owner)}" style="--club:${teams.get(p.owner)?.color || '#667085'}">
        <td>${i+1}</td><td><b>${escape(p.slot)}</b></td><td>${club(p.owner)}${star}</td>
        <td>${pickOrigin(p.origin)}</td><td><span>${selection}</span>${selectionTime(p)}</td></tr>`;
    }).join('') || empty('No picks for this selection.', 5);
  }

  function nflPick(player) {
    if (!player.round || !player.pick) return 'UDFA';
    const slot = `${player.round}-${player.pick}`;
    const start = data.nflRoundStarts?.[player.round - 1];
    return start ? `${start + player.pick - 1} (${slot})` : slot;
  }

  function drawBoard() {
    const query = el('search').value.trim().toLowerCase(), pos = el('position').value;
    if (useMocks) {
      const rows = [];
      mock.players.forEach((p, i) => {
        if ((pos && p.pos !== pos) || !p.name.toLowerCase().includes(query)) return;
        const picks = Object.values(p.picks);
        const mean = picks.reduce((sum, n) => sum + n, 0) / picks.length;
        const details = Object.entries(p.picks).map(([source, n]) => source + ' #' + n).join(' · ');
        rows.push(`<tr><td>${i+1}</td><td>${playerLabel(p, collegeLogo(p))}<small>${escape(p.school)}</small></td>
          <td title="${escape(details)}">${mean.toFixed(1)}</td><td title="${escape(details)}">${picks.length}</td></tr>`);
      });
      el('available').textContent = rows.length + (rows.length === 1 ? ' prospect' : ' prospects');
      el('players').innerHTML = rows.join('') || empty('No matching prospects.');
      return;
    }
    if (future()) {
      el('available').textContent = '';
      el('players').innerHTML = empty('Consensus rankings are not yet available for this draft.');
      return;
    }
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
      return `<tr class="${drafted ? 'wr-taken' : ''}"><td>${i+1}</td><td>${playerLabel(p, collegeLogo(p))}</td>
        <td>${escape(nflPick(p))}</td>
        <td>${drafted ? escape(drafted.slot + ' · ' + drafted.owner) : '—'}</td></tr>`;
    }).join('') || empty(players.size ? 'No matching rookies.' : 'Waiting for MFL rookie data.');
  }

  function drawCapital() {
    el('cap-label').textContent = 'All ADL';
    const totals = [...teams.values()].filter(t => t.conf === conf).map(t => {
      let points = 0;
      const owned = picks.filter((p, i) => {
        if (p.owner !== t.code) return false;
        points += ADL[i];
        return true;
      });
      return {team:t.code, count:owned.length, first:owned[0]?.slot || '—', points};
    });
    el('capital').innerHTML = !picks.length ? empty('No projections available.') :
      totals.sort((a, b) => b.points - a.points).map(t =>
        `<tr><td><button data-team="${escape(t.team)}">${club(t.team)}</button></td>
          <td>${t.count}</td><td>${escape(t.first)}</td><td><b>${number(t.points)}</b></td></tr>`).join('');
  }

  // The ADL Draft Pick Trade Chart uses these overall offsets for modern drafts.
  const roundOffsets = [0,16,32,53,74];
  const futurePoints = window.ADL_FUTURE_PICK_CHARTS.ADL;
  // The dashboard draft stays fixed while browsing historical boards.
  const baseYear = Number(document.querySelector('[data-gm-module-header]').dataset.season);
  el('base-year').textContent = baseYear;

  function futureChoices() {
    const select = document.createElement('select');
    for (const years of [1, 2]) {
      roundOffsets.forEach((_, i) => select.add(new Option(
        `${baseYear + years} ${i + 1}.`, `${years}-${i + 1}`
      )));
    }
    return select;
  }

  const ledgers = sides.map((name, i) => {
    const panel = document.createElement('section');
    panel.className = 'wr-panel wr-ledger';
    panel.id = i ? 'wr-get' : 'wr-give';
    panel.innerHTML = `
      <h3>${name} <span></span></h3>
      <table aria-label="${name}">
        <thead><tr><th>Pick</th><th>ADL points</th><th aria-label="Remove"></th></tr></thead>
        <tbody></tbody>
        <tfoot>
          <tr class="wr-add-row"><td colspan="3">
            <button class="wr-add" aria-label="Add current pick to ${name}">+ Current pick</button>
            <button class="wr-add wr-add-future" aria-label="Add future pick to ${name}">+ Future pick</button>
          </td></tr>
          <tr class="wr-total" aria-live="polite"><th scope="row">Total</th>
            <td><span></span></td><td></td></tr>
        </tfoot>
      </table>`;
    el('ledgers').append(panel);
    const body = panel.querySelector('tbody');
    function addRow(isFuture = false) {
      const before = isFuture ? null : body.querySelector('.wr-future-pick');
      const row = body.insertRow(before?.sectionRowIndex ?? -1);
      row.innerHTML = `<td><input type="text" inputmode="numeric" placeholder="1–96" autocomplete="off"></td>
        <td></td><td><button class="wr-remove">×</button></td>`;
      const input = row.querySelector('input');
      if (isFuture) {
        row.classList.add('wr-future-pick');
        input.placeholder = '–';
        input.before(futureChoices());
      }
      return input;
    }
    for (const button of panel.querySelectorAll('.wr-add')) {
      button.onclick = () => {
        const input = addRow(button.classList.contains('wr-add-future'));
        drawTrades();
        input.focus();
      };
    }
    body.addEventListener('input', e => drawTrades(e.target));
    body.addEventListener('keydown', e => {
      if (e.key !== 'Enter' || !e.target.matches('input')) return;
      e.preventDefault();
      if (!e.target.value || e.target.getAttribute('aria-invalid') === 'true') return;
      const nextRow = e.target.closest('tr').nextElementSibling;
      if (nextRow) nextRow.querySelector('input').focus();
      else panel.querySelector('.wr-add').click();
    });
    body.addEventListener('click', e => {
      if (!e.target.matches('.wr-remove')) return;
      const row = e.target.closest('tr');
      const index = row.sectionRowIndex;
      row.remove();
      if (!body.rows.length) addRow();
      drawTrades();
      (body.rows[index] || body.lastElementChild).querySelector('input').focus();
    });
    return {panel, body, addRow, total: panel.querySelector('.wr-total')};
  });

  function readPick(input) {
    const select = input.parentElement.querySelector('select');
    const [years, round] = select ? select.value.split('-').map(Number) : [0, 0];
    const limit = years ? 16 : 96;
    const n = Number(input.value);
    const valid = /^\d+$/.test(input.value) && n >= 1 && n <= limit;
    const overall = years ? roundOffsets[round - 1] + n : n;
    const key = years ? `${baseYear + years} ${round}.${String(n).padStart(2, '0')}` : '#' + n;
    return {select, years, round, slot: n, limit, overall, key: valid ? key : null};
  }

  function drawTrades(edited) {
    const inputs = Array.from(all('.wr-ledger input'));
    const entries = new Map(inputs.map(input => [input, readPick(input)]));
    const counts = new Map();
    for (const {key} of entries.values()) {
      if (key) counts.set(key, (counts.get(key) || 0) + 1);
    }
    const hasFuture = !!el('ledgers').querySelector('.wr-future-pick');
    el('discount').hidden = !hasFuture;
    const errors = new Set();
    const packages = ledgers.map(({panel, body}, side) => {
      const picks = [];
      for (const row of body.rows) {
        const input = row.querySelector('input');
        const remove = row.querySelector('button');
        const {select, years, round, slot, limit, overall, key} = entries.get(input);
        const label = `${sides[side]}, pick ${row.sectionRowIndex + 1}`;
        if (select) select.setAttribute('aria-label', label + ', year and round');
        input.setAttribute('aria-label', select ? label + ', expected pick in round' : label);
        remove.setAttribute('aria-label', 'Remove ' + label);
        remove.disabled = !select && !input.value && body.rows.length === 1;
        const error = !input.value ? '' : !key ?
          `Enter a whole number from 1 to ${limit}${years ? ' for the expected pick in the round' : ''}.` :
          counts.get(key) > 1 ? `Pick ${key} is entered more than once.` : '';
        if (error) errors.add(error);
        input.setAttribute('aria-invalid', String(!!error));
        input.setAttribute('aria-describedby', error ? 'wr-pick-error' : 'wr-instructions');
        const valid = input.value && !error;
        // Future values already include the chart’s discount for the selected year.
        const points = !valid ? null : years
          ? futurePoints[years - 1][round - 1][slot - 1]
          : ADL[overall - 1];
        row.cells[1].textContent = valid ? number(points) : '—';
        if (valid) picks.push(points);
        if (valid && (input === edited || select === edited)) {
          const slider = document.getElementById('pick');
          slider.value = overall;
          slider.dispatchEvent(new Event('input'));
        }
      }
      panel.querySelector('h3 span').textContent = picks.length + (picks.length === 1 ? ' pick' : ' picks');
      return picks;
    });

    el('pick-error').textContent = [...errors].join(' ');
    const totals = packages.map(group => group.reduce((sum, points) => sum + points, 0));
    const [give, get] = totals;
    const net = get - give;
    // Both sides use the GM's outcome for color, but each shows its own relative value.
    const outcome = net > 0 ? 'wr-positive' : net < 0 ? 'wr-negative' : '';
    ledgers.forEach(({total}, side) => {
      const cell = total.cells[1];
      cell.firstElementChild.textContent = errors.size ? '—' : number(totals[side]);
      cell.querySelector('small')?.remove();
      if (errors.size || !give || !get) return;
      const difference = side === 0 ? give - get : net;
      const sign = difference > 0 ? '+' : '';
      const percentage = (100 * difference / Math.max(give, get)).toFixed(1);
      const delta = document.createElement('small');
      delta.className = outcome;
      delta.textContent = `(${sign}${number(difference)} / ${sign}${percentage}%)`;
      cell.append(delta);
    });
    el('swap').disabled = !hasFuture && !inputs.some(input => input.value);
    el('clear').disabled = el('swap').disabled && ledgers.every(({body}) => body.rows.length === 2);
  }

  el('swap').onclick = () => {
    const [give, get] = ledgers.map(({body}) => body);
    const rows = [...give.rows];
    give.replaceChildren(...get.rows);
    get.replaceChildren(...rows);
    drawTrades();
  };
  function clearTrades() {
    for (const {body, addRow} of ledgers) {
      body.replaceChildren();
      addRow();
      addRow();
    }
    drawTrades();
  }
  el('clear').onclick = clearTrades;
  clearTrades();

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
      el('draft-position').value = '';
      drawOrder();
      el('order').closest('.wr-scroll').scrollTop = 0;
      const target = d.team ? el('draft') : root.querySelector('.wr-next');
      target?.scrollIntoView({block: d.team ? 'start' : 'center'});
      return;
    }
  });
  root.addEventListener('error', e => { if (e.target.tagName === 'IMG') e.target.hidden = true; }, true);
  el('year').onchange = () => draft(true);
  for (const id of ['round','team','draft-position']) el(id).onchange = () => {
    drawOrder();
    el('order').closest('.wr-scroll').scrollTop = 0;
  };
  for (const id of ['search','only','position']) el(id).oninput = () => {
    drawBoard();
    el('player-list').scrollTop = 0;
  };

  function setPositions(id, pool) {
    const available = new Set(pool.map(p => p.pos).filter(Boolean));
    const positions = positionOrder.filter(pos => available.has(pos));
    positions.push(...[...available].filter(pos => !positionOrder.includes(pos)).sort());
    options(id, 'All positions', positions);
  }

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
    receivedAt = performance.now();
    data = feed;
    teams = new Map(Object.values(data.teams || {}).map(t => [t.code,t]));
    const pool = (data.players || []).sort((a,b) => (a.round || 99)-(b.round || 99) ||
      (a.pick || 99)-(b.pick || 99) || a.name.localeCompare(b.name));
    players = new Map(pool.map(p => [p.id,p]));
    setPositions('draft-position', pool);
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
      const done = ['NFC','AFC'].every(c => data?.clocks?.[c]?.over ||
        (data?.results?.[c]?.length === 96 && data.results[c].every(p => p.player)));
      timer = setTimeout(() => refresh(), done && !data.errors?.length ? 300000 : 30000);
    }
  }
  read('snapshot.json').then(saved => {
    savedSeason = saved.season;
    for (const p of saved.players || []) if (p.school) savedSchools.set(p.id, p.school);
    if (!data) receive({...saved, loading:true});
    else if (data.season === saved.season) {
      data.nflRoundStarts ??= saved.nflRoundStarts;
      drawBoard();
    }
  }).catch(() => {}); // The live response works independently of the saved copy.
  refresh();
})();
