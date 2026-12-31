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
  function schoolLabel(p) {
    const school = p.school || (data.season === savedSeason && savedSchools.get(p.id));
    if (!school) return '';
    return ` <small>${collegeLogo(school)}<span>${escape(school)}</span></small>`;
  }
  function collegeLogo(school) {
    const logo = window.ADL_COLLEGE_LOGOS?.[school];
    if (!logo) return '';
    const src = typeof logo === 'number' ? `https://a.espncdn.com/i/teamlogos/ncaa/500/${logo}.png` : logo;
    return `<img class="wr-college" width="18" height="18" loading="lazy" referrerpolicy="no-referrer"
      src="${escape(src)}" title="${escape(school)}" alt="">`;
  }
  el('players').addEventListener('error', event => {
    if (event.target.matches('.wr-college')) event.target.hidden = true;
  }, true);

  function playerLabel(p, filterable = false) {
    if (filterable && p.pos) {
      const pos = escape(p.pos);
      const active = el('position').value === p.pos;
      const team = p.nfl ? ` <span class="wr-details">${escape(p.nfl)}</span>` : '';
      return `<strong>${escape(p.name)}</strong>${team} <button type="button" class="wr-pos"
        data-pos="${pos}" aria-pressed="${active}" aria-label="Filter by ${pos}" aria-controls="wr-players"
        title="${active ? 'Show all positions' : 'Show only ' + pos}">${pos}</button>`;
    }
    const details = [p.nfl, p.pos].filter(Boolean).join(' ');
    return `<strong>${escape(p.name)}</strong>` + (details ? ` <span class="wr-details">${escape(details)}</span>` : '');
  }
  const ageProviders = {school: 'College bio', dlf: 'DLF', buzz: 'NFL Draft Buzz', wiki: 'Wikipedia'};
  function ageText(p, key = p.ageSource) {
    const tenths = p.ageTenths?.[key];
    return Number.isInteger(tenths) ? (tenths / 10).toFixed(1) : '—';
  }
  function ageNote(p) {
    if (!p.ageFlag) return '';
    const reports = Object.keys(p.ageSources).map(key =>
      ageProviders[key] + ' ' + ageText(p, key) + (key === p.ageSource ? ' (used)' : '')).join(' · ');
    const shared = p.ageLinked ? ' Wikipedia cites ' + ageProviders[p.ageLinked] + '.' : '';
    const label = p.ageFlag === 'age' ? 'Age disputed' : 'Dates differ';
    const reason = p.ageFlag === 'date' ? 'Reported birth dates differ. ' : '';
    return `<details class="wr-age-note"><summary title="${label}"><span>${label}</span></summary>
      <div><b>${label}</b> · ${escape(reason + reports + '.' + shared)}</div></details>`;
  }
  function prospectLabel(p) {
    const initials = p.name.split(' ').slice(0, 2).map(w => w[0]).join('');
    const portrait = p.espn ? `<img alt="" width="50" height="40" loading="lazy" decoding="async"
      referrerpolicy="no-referrer" src="https://a.espncdn.com/combiner/i?img=/i/headshots/college-football/players/full/${escape(p.espn)}.png&amp;w=112&amp;h=82">` : '';
    const height = p.height ? `${Math.floor(p.height / 12)}′${p.height % 12}″` : '—';
    const weight = p.weight ? `${p.weight} lb` : '—';
    return `<div class="wr-prospect"><span class="wr-portrait" aria-hidden="true"><span>${escape(initials)}</span>${portrait}</span>
      <div>${playerLabel(p, true)}<div class="wr-meta">${schoolLabel(p)}<div class="wr-bio">${height} · ${weight} · <span title="${escape(ageProviders[p.ageSource] || 'Age unavailable')}">Age ${ageText(p)}</span></div>${ageNote(p)}</div></div></div>`;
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
  const conferences = ['NFC', 'AFC'];
  let data, teams, players, picks, selections, next;
  let conf = 'NFC';
  const sides = ['I give', 'I get'];
  const mock = window.ADL_MOCK_DRAFT;
  let useMocks = false, ranking = 'rank', descending = false;
  if (mock) {
    el('mock-title').textContent = mock.year + ' consensus';
    for (const [id, source] of [['mock', mock], ['board', mock.board]]) {
      el(id + '-date').dateTime = source.date;
      el(id + '-date').textContent = new Date(source.date + 'T12:00:00').toLocaleDateString('en-US',
        {month: 'short', day: 'numeric', year: 'numeric'});
    }
    el('source').href = mock.source;
    el('mock-count').textContent = mock.mocks;
    el('excluded').textContent = mock.excluded;
    el('board-source').href = mock.board.source;
    el('board-count').textContent = mock.board.boards + ' boards + ' + mock.board.mocks + ' mocks';
  }
  function rankHeader(key, label) {
    return `<th scope="col" data-col="${key}"><button type="button" data-ranking="${key}">${label} <span>Rk</span></button></th>`;
  }
  el('player-columns').addEventListener('click', event => {
    const button = event.target.closest('[data-ranking]');
    if (!button) return;
    descending = ranking === button.dataset.ranking && !descending;
    ranking = button.dataset.ranking;
    drawBoard();
    el('player-list').scrollTop = 0;
  });
  const future = () => el('year').value === 'future';
  const { ADL } = window.ADL_PICK_CHARTS;

  function press(key, selected) {
    all('[data-' + key + ']').forEach(b => b.setAttribute('aria-pressed', b.dataset[key] === selected));
  }

  function club(code, trigger) {
    const t = teams.get(code);
    if (!t) return escape(code);
    return `<button type="button" class="wr-club" id="wr-logo-${trigger}" data-club="${escape(code)}" aria-haspopup="dialog"
      aria-expanded="false" aria-controls="wr-holdings" aria-label="${escape(t.name)} draft picks">
      <img src="${escape(t.logo)}" referrerpolicy="no-referrer" width="26" height="26" alt="">${escape(code)}</button>`;
  }

  let ticker, receivedAt;
  // Bylaws IX-B: 8 a.m. Eastern on the Tuesday after the NFL Draft (April 29–May 1).
  // Keep the league countdown independent of the board year and each MFL pick clock.
  const draftStart = Date.parse(el('start').dateTime);
  const openingTime = el('start').textContent;
  let countdownTick, serverOffset;
  function showCountdown() {
    clearTimeout(countdownTick);
    const clock = el('countdown');
    const now = serverOffset == null ? Date.now() : serverOffset + performance.now();
    const seconds = Math.ceil((draftStart - now) / 1000);
    if (clock.hidden !== (seconds <= 0)) {
      clock.hidden = seconds <= 0;
      el('start').textContent = clock.hidden ? 'Started ' + openingTime : openingTime;
    }
    if (clock.hidden) return;
    const pad = n => String(n).padStart(2, '0');
    const hours = Math.floor(seconds / 3600);
    clock.textContent = `${Math.floor(hours / 24)}d ${pad(hours % 24)}h ${pad(Math.floor(seconds / 60) % 60)}m ${pad(seconds % 60)}s`;
    countdownTick = setTimeout(showCountdown, 1000);
  }
  showCountdown();

  function showClock(projected, complete) {
    clearInterval(ticker);
    const [current, following] = picks.filter(p => !p.player);
    el('summary').hidden = complete || !current;
    el('count').textContent = complete ? 'Draft completed' : !picks.length ? 'Order unavailable' :
      projected ? 'Projected order' : !current ? 'Awaiting next pick' : '';
    if (el('summary').hidden) return;

    for (const [id, pick] of [['on-clock', current], ['upcoming', following]]) {
      el(id).innerHTML = pick ? club(pick.owner, id) + ' <small>' + escape(pick.slot) + '</small>' : '—';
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
    const orders = data[el('year').value] || {};
    picks = orders[conf] || [];
    // Each rookie can be selected once in each conference for this draft year.
    selections = Object.fromEntries(conferences.map(c => [c, new Map(
      (orders[c] || []).filter(p => p.player && p.player !== '0000').map(p => [p.player, p])
    )]));
    const complete = !projected && (data.clocks?.[conf]?.over ||
      (picks.length === 96 && picks.every(p => p.player)));
    next = projected || complete ? null : picks.find(p => !p.player);
    showClock(projected, complete);
    // Never reuse a mock for a different class or mix it with conference selections.
    const showMocks = mock?.year === Number(el('year').selectedOptions[0].text) &&
      (projected || (!players.size && conferences.every(c => !selections[c].size)));
    if (useMocks !== showMocks) {
      el('search').value = '';
      el('position').value = '';
    }
    useMocks = showMocks;
    el('consensus').hidden = !useMocks;
    el('availability').hidden = projected || useMocks;
    const columns = useMocks ? rankHeader('mockRank', 'Mock') + '<th>Avg. pick</th><th>Mocks</th>' :
      '<th>NFL pick</th>' + conferences.map(c =>
        `<th class="wr-conf-pick" data-conference="${c}" aria-current="${c === conf}">${c} pick</th>`).join('');
    el('player-columns').innerHTML = (useMocks ? rankHeader('rank', 'Board') : '<th>Rank</th>') + '<th>Player</th>' + columns;
    el('player-list').setAttribute('aria-label', useMocks ? 'Consensus big board and mock draft rankings' : 'Rookies by NFL draft capital');
    const pool = useMocks ? mock.players : projected ? [] : [...players.values()];
    setPositions('position', pool);
    capital = teamCapital(complete, Number(el('year').selectedOptions[0].text), picks);
    if (withTeam) syncTeams();
    el('next').hidden = !next;
    const position = el('draft-position');
    position.disabled = projected || !players.size;
    position.title = projected ? 'Positions are available once players are selected.' : '';
    if (position.disabled) position.value = '';
    options('team', 'All teams', [...teams.values()].filter(t => t.conf === conf).map(t => t.code).sort());
    el('note').textContent = settled(data) ? 'Saved board checks every 5 minutes. Refresh checks the published board.' : projected ?
      '* Projected team.' :
      'MFL draft results · ' + (complete ? 'Checks every 5 minutes.' : 'Checks every 30 seconds.');
    const key = el('year').value;
    const saved = data.loading || data.errors?.includes(key);
    el('status').textContent = (saved ? 'Saved · ' : 'Last updated: ') + stamp(data.updated?.[key]);
    drawOrder(!reset);
    drawBoard();
    drawWaits();
    drawPickTrades();
    if (reset) el('player-list').scrollTop = 0;
  }

  const waitColumns = {name:'Team', total:'Total', average:'Avg.', picks:'Picks'};
  let waitSort = 'average', waitDirection = 1, lastWaitTables;
  function waitTime(seconds, picks, average = false) {
    if (!picks) return '—';
    const [amount, unit] = seconds >= 3600 ? [(seconds / 3600).toFixed(1), 'hrs'] :
      seconds >= 60 || seconds === 0 ? [Math.floor(seconds / 60), 'min'] : [Math.floor(seconds), 'sec'];
    const label = `<span class="wr-duration">${amount} ${unit[0]}<span>${unit.slice(1)}</span></span>`;
    if (!average) return label;
    // Only the average gets a meter. Length and color share the same 0–4 hour scale.
    const hours = Math.min(seconds / 3600, 4);
    const end = hours <= 2 ? 'green' : 'red';
    const weight = Math.abs(hours - 2) * 50;
    return `<strong>${label}</strong><span class="wr-wait-bar" aria-hidden="true"><i
      style="width:${hours * 25}%;background:color-mix(in srgb,var(--wait-${end}) ${weight}%,var(--wait-yellow))"></i></span>`;
  }

  function drawWaits() {
    if (!data) return;
    // Projected orders have no measured waits. Always label the actual report year.
    const season = data.season;
    const report = data.waits?.[conf];
    const url = `https://www46.myfantasyleague.com/${season}/options?L=60206`;
    el('waits').hidden = false;
    el('wait-season').textContent = `${season} ${conf}`;
    el('mfl-report').href = url + '&O=17';
    el('wait-source').href = url + '&O=17&DISPLAY=' + (conf === 'NFC' ? 'CONFERENCE00' : 'CONFERENCE01');
    const body = el('wait-body');
    const counts = new Map();
    for (const p of data.results?.[conf] || []) {
      if (p.player) counts.set(p.owner, (counts.get(p.owner) || 0) + 1);
    }
    const rows = Object.entries(data.teams).filter(([, t]) => t.conf === conf)
      .map(([id, t]) => ({...t, id, picks:0, ...report?.[t.code]}));
    if (!counts.size || rows.some(t => t.picks !== (counts.get(t.code) || 0))) {
      lastWaitTables = null;
      const message = !counts.size ? 'Wait times will appear after the first pick.' : 'Waiting for the latest MFL report.';
      body.innerHTML = `<p>${message}</p>`;
      return;
    }
    rows.sort((a, b) => {
      const byName = a.code.localeCompare(b.code);
      if (waitSort === 'name') return byName * waitDirection;
      if (waitSort !== 'picks' && Boolean(a.picks) !== Boolean(b.picks)) return a.picks ? -1 : 1;
      return (a[waitSort] - b[waitSort]) * waitDirection || byName;
    });
    const heading = Object.entries(waitColumns).map(([key, label]) => {
      const direction = key === waitSort ? (waitDirection === 1 ? 'ascending' : 'descending') : 'none';
      return `<th scope="col" aria-sort="${direction}"><button type="button" data-sort="${key}">${label}</button></th>`;
    }).join('');
    const split = Math.ceil(rows.length / 2);
    const groups = [rows.slice(0, split), rows.slice(split)];
    const tables = groups.map((group, index) => {
      const lines = group.map(t => `<tr>
        <td><a href="${url}&amp;F=${escape(t.id)}&amp;O=01" target="_blank" rel="noopener noreferrer" aria-label="${escape(t.name)}">
          <img src="${escape(t.logo)}" alt="" referrerpolicy="no-referrer" width="26" height="26">
          <abbr title="${escape(t.name)}">${escape(t.code)}</abbr></a></td>
        <td>${waitTime(t.total, t.picks)}</td>
        <td>${waitTime(t.average, t.picks, true)}</td>
        <td>${t.picks}</td></tr>`).join('');
      return `<table aria-label="${season} ${conf} wait times, franchises ${index * split + 1}–${index * split + group.length}">
        <thead><tr>${heading}</tr></thead><tbody>${lines}</tbody></table>`;
    }).join('');
    if (tables === lastWaitTables) return;
    const buttons = 'button[data-sort]';
    const focused = [...body.querySelectorAll(buttons)].indexOf(document.activeElement);
    body.innerHTML = tables;
    lastWaitTables = tables;
    if (focused >= 0) body.querySelectorAll(buttons)[focused]?.focus({preventScroll:true});
  }
  el('wait-body').addEventListener('click', event => {
    const key = event.target.closest('[data-sort]')?.dataset.sort;
    if (!key) return;
    waitDirection = key === waitSort ? -waitDirection : 1;
    waitSort = key;
    drawWaits();
  });
  el('wait-toggle').onclick = () => {
    const body = el('wait-body');
    body.hidden = !body.hidden;
    el('wait-toggle').setAttribute('aria-expanded', String(!body.hidden));
  };

  function pickOrigin(origin, index) {
    if (origin === 'Own') return '';
    if (!origin?.startsWith('via ')) return escape(origin);
    const team = origin.slice(4);
    const label = 'Traded from ' + team;
    return `<span class="wr-trade">
      <svg role="img" aria-label="${escape(label)}" width="16" height="16" viewBox="0 0 20 20" fill="none"
        stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
        <path d="M2 6h16m-4-4 4 4-4 4M18 14H2m4-4-4 4 4 4"/>
      </svg>${club(team, 'origin-' + index)}</span>`;
  }

  const order = el('order');
  const orderBox = order.closest('.wr-scroll');
  const orderFilters = ['round', 'team', 'draft-position'];
  let liveTop = null;

  // Measure the actual rows: player names and selection times wrap on small screens.
  // Only move the board, never the whole page or a GM browsing other picks.
  function fitLivePicks(reset = false) {
    const current = order.querySelector('.wr-next');
    const clock = data?.clocks?.[conf];
    const started = picks?.some(p => p.player) || clock?.start <= data?.serverTime;
    if (!current || !started || orderFilters.some(id => el(id).value)) {
      liveTop = null;
      orderBox.style.maxHeight = '';
      if (reset) orderBox.scrollTop = 0;
      return;
    }
    const follow = reset || liveTop === null || Math.abs(orderBox.scrollTop - liveTop) <= 1;
    const rows = order.rows;
    const first = Math.max(0, Math.min(current.sectionRowIndex - 3, rows.length - 7));
    const last = Math.min(first + 6, rows.length - 1);
    const top = rows[first].getBoundingClientRect().top;
    const height = rows[last].getBoundingClientRect().bottom - top;
    const header = order.closest('table').tHead.getBoundingClientRect().height;
    const scrollbar = orderBox.offsetHeight - orderBox.clientHeight;
    orderBox.style.maxHeight = Math.ceil(header + height + scrollbar) + 'px';
    liveTop = top - order.getBoundingClientRect().top;
    if (follow) orderBox.scrollTop = liveTop;
  }
  new ResizeObserver(() => fitLivePicks()).observe(order);

  function drawOrder(refresh = false) {
    if (!refresh) closeMenu();
    const position = el('draft-position').value;
    order.innerHTML = picks.map((p, i) => {
      if ((el('team').value && p.owner !== el('team').value) || !p.slot.startsWith(el('round').value)) return '';
      const player = players.get(p.player);
      if (position && player?.pos !== position) return '';
      const selection = selectionLabel(p);
      const star = p.projected ? '<sup title="Projected team">*</sup>' : '';
      return `<tr class="${p === next ? 'wr-next' : ''}" data-owner="${escape(p.owner)}" style="--club:${teams.get(p.owner)?.color || '#667085'}">
        <td>${i+1}</td><td><b>${escape(p.slot)}</b></td><td>${club(p.owner, 'owner-' + i)}${star}</td>
        <td>${pickOrigin(p.origin, i)}</td><td><span>${selection}</span>${selectionTime(p)}</td></tr>`;
    }).join('') || empty('No picks for this selection.', 5);
    fitLivePicks(!refresh);
    // Keep the open team through a background feed update.
    if (anchor) {
      const replacement = document.getElementById(anchor.id);
      if (!replacement?.offsetWidth || replacement.dataset.club !== anchor.dataset.club) return closeMenu();
      anchor = replacement;
      anchor.setAttribute('aria-expanded', 'true');
      renderMenu(anchor.dataset.club);
      positionMenu();
    }
  }

  function nflPick(player) {
    if (!player.round || !player.pick) return 'UDFA';
    const slot = `${player.round}-${player.pick}`;
    const start = data.nflRoundStarts?.[player.round - 1];
    return start ? `${start + player.pick - 1} (${slot})` : slot;
  }

  function conferencePick(id, conference) {
    const pick = selections[conference].get(id);
    const label = pick ? `${escape(pick.slot)}<span> · </span>${escape(pick.owner)}` : '—';
    return `<td class="wr-conf-pick">${label}</td>`;
  }

  function drawBoard() {
    const query = el('search').value.trim().toLowerCase(), pos = el('position').value;
    if (useMocks) {
      const rows = [];
      const secondary = ranking === 'rank' ? 'mockRank' : 'rank';
      for (const th of all('#wr-player-columns [data-col]')) {
        const active = th.dataset.col === ranking;
        const nextOrder = active && !descending ? 'descending' : 'ascending';
        const name = th.dataset.col === 'rank' ? 'Board rank' : 'Mock rank';
        th.querySelector('button').setAttribute('aria-label', name + ', sort ' + nextOrder);
        if (active) th.setAttribute('aria-sort', descending ? 'descending' : 'ascending');
        else th.removeAttribute('aria-sort');
      }
      const sorted = [...mock.players].sort((a, b) => {
        // Unranked prospects stay last in both directions.
        if (a[ranking] == null || b[ranking] == null) {
          return Number(a[ranking] == null) - Number(b[ranking] == null) || a[secondary] - b[secondary];
        }
        return (descending ? -1 : 1) * (a[ranking] - b[ranking]);
      });
      for (const p of sorted) {
        if ((pos && p.pos !== pos) || ![p.name, p.boardName].some(n => n?.toLowerCase().includes(query))) continue;
        const details = p.mocks ? `PFN pick range · ${p.low}–${p.high} across ${p.mocks} mocks` : 'No qualifying PFN projection';
        const board = p.rank ? `Nutshell Sports · ${p.boardName || p.name} · ${p.mentions} mentions` : 'Outside the qualifying big board';
        rows.push(`<tr><td title="${escape(board)}">${p.rank ?? '—'}</td><td>${prospectLabel(p)}</td>
          <td title="${escape(details)}">${p.mockRank ?? '—'}</td>
          <td title="${escape(details)}">${p.avg?.toFixed(1) ?? '—'}</td><td title="${escape(details)}">${p.mocks ?? '—'}</td></tr>`);
      }
      el('available').textContent = rows.length + (rows.length === 1 ? ' prospect' : ' prospects');
      el('players').innerHTML = rows.join('') || empty('No matching prospects.', 5);
      return;
    }
    if (future()) {
      el('available').textContent = '';
      el('players').innerHTML = empty('Consensus rankings are not yet available for this draft.', 5);
      return;
    }
    if (!picks.length && el('only').checked) {
      el('players').innerHTML = empty('Waiting for the draft order to confirm availability.', 5);
      el('available').textContent = '';
      return;
    }
    // Only the active conference controls the count, availability filter and strikeout.
    const taken = selections[conf];
    const pool = [...players.values()].filter(p => !el('only').checked || !taken.has(p.id));
    el('available').textContent = [...players.keys()].filter(id => !taken.has(id)).length + ' available';
    el('players').innerHTML = pool.map((p, i) => {
      if ((pos && pos !== p.pos) || !p.name.toLowerCase().includes(query)) return '';
      const drafted = taken.has(p.id);
      return `<tr class="${drafted ? 'wr-taken' : ''}"><td>${i+1}</td><td>${playerLabel(p, true)}<div class="wr-meta">${schoolLabel(p)}</div></td>
        <td>${escape(nflPick(p))}</td>
        ${conferences.map(c => conferencePick(p.id, c)).join('')}</tr>`;
    }).join('') || empty(players.size ? 'No matching rookies.' : 'Waiting for MFL rookie data.', 5);
  }

  // The ADL Draft Pick Trade Chart uses these overall offsets for modern drafts.
  const roundOffsets = [0,16,32,53,74];
  const futurePoints = window.ADL_FUTURE_PICK_CHARTS.ADL;
  // The dashboard draft stays fixed while browsing historical boards.
  const baseYear = Number(document.querySelector('[data-gm-module-header]').dataset.season);
  el('base-year').textContent = baseYear;

  function selectionLabel(p) {
    if (!p.player) return '—';
    if (p.player === '0000') return 'Skipped';
    const player = players.get(p.player);
    return player ? playerLabel(player) : 'MFL #' + escape(p.player);
  }

  // Unknown slots use the average of all 16 discounted values for their round.
  const roundMeans = futurePoints.map(rounds => rounds.map(slots =>
    Math.round(slots.reduce((total, value) => total + value, 0) / slots.length)));

  // A future right follows its original team, even if it has changed hands repeatedly.
  function tradedPick(asset, year, picksOnly) {
    const {slot, round, from} = asset;
    const order = (asset.year === data.season ? data.results :
      asset.year === data.season + 1 ? data.future : null)?.[conf] || [];
    const index = slot ? order.findIndex(p => p.slot === slot) : order.findIndex(p =>
      p.slot.startsWith(round + '.') && Number(p.slot.slice(2)) <= 16 &&
      (p.origin === 'Own' ? p.owner : p.origin.slice(4)) === from);
    const pick = order[index];
    const offset = asset.year - year;
    const discounted = offset > 0;
    const points = !picksOnly ? null : discounted ? roundMeans[offset - 1]?.[round - 1] : ADL[index];
    const label = asset.year + ' ' + (pick?.slot || slot || 'Rd ' + round) +
      (from ? ' (' + from + ')' : '');
    const pickLabel = escape(label) + (pick?.projected ? '<sup title="Projected slot">*</sup>' : '');
    const status = pick?.player ? escape(pick.owner) + ' · ' + selectionLabel(pick) : 'Not yet selected';
    const value = points == null ? '—' : number(points) + ' pts' + (discounted ? ' · discounted avg.' : '');
    return {
      label: pickLabel,
      points,
      outcome: `<div><b>${pickLabel}</b><span>${status}</span><small>${value}</small></div>`
    };
  }

  let previousDeals, dealView;
  function drawPickTrades() {
    const year = Number(el('year').selectedOptions[0].text);
    const list = el('deal-list');
    el('deals').hidden = false;
    el('deal-season').textContent = year + ' ' + conf;
    // A future pick in this season's log is not a trade from next season.
    el('deal-head').hidden = list.hidden = year !== data.season;
    if (list.hidden) {
      el('deal-count').textContent = '';
      list.replaceChildren();
      previousDeals = dealView = undefined;
      return;
    }
    const log = data.trades?.[conf];
    const trades = (log || []).filter(t => t.sides.some(side =>
      side.receives.some(asset => asset.year === year))).sort((a, b) => b.time - a.time);
    el('deal-count').textContent = trades.length + (trades.length === 1 ? ' trade' : ' trades') +
      ' · ' + data.season + ' league year';
    const html = trades.map(t => {
      const outcomes = [];
      const lines = t.sides.map(side => {
        const picksOnly = side.receives.length > 0 && side.receives.every(asset => asset.year);
        let total = 0, missing = false;
        const assets = side.receives.map(asset => {
          if (!asset.year) return escape(asset.player || 'Other asset');
          const item = tradedPick(asset, year, picksOnly);
          outcomes.push(item.outcome);
          if (item.points == null) missing = true;
          else total += item.points;
          return `<b>${item.label}</b>`;
        });
        const value = picksOnly && !missing ? number(total) + ' pts' : '—';
        return `<div class="wr-deal-side"><strong>${teamBadge(teams.get(side.team))}</strong>
          <div><span>receives</span> ${assets.join(' · ') || 'no listed assets'}</div>
          <strong title="Chart value applies only to teams receiving picks alone">${value}</strong></div>`;
      }).join('');
      return `<article>${lines}<details data-time="${t.time}">
        <summary><time datetime="${new Date(t.time * 1000).toISOString()}">${stamp(t.time)}</time>
          <span>Picks Became:</span></summary>
        <div class="wr-outcomes">${outcomes.join('')}</div>
      </details></article>`;
    }).join('') || `<p>${log ? 'No trades involving ' + year + ' picks this league year.' :
      'Waiting for the MFL trade log.'}</p>`;
    const view = [year, conf].join('-');
    if (previousDeals === html && view === dealView) return;
    const same = view === dealView;
    const scroll = same ? list.scrollTop : 0;
    const opened = new Set([...list.querySelectorAll('details[open]')].map(d => d.dataset.time));
    const focused = list.contains(document.activeElement) && document.activeElement.closest('details')?.dataset.time;
    list.innerHTML = html;
    if (same) for (const detail of list.querySelectorAll('details')) {
      detail.open = opened.has(detail.dataset.time);
      if (focused === detail.dataset.time) detail.querySelector('summary').focus({preventScroll:true});
    }
    list.scrollTop = scroll;
    previousDeals = html;
    dealView = view;
  }

  function teamCapital(complete, year, order) {
    const clubs = [...teams.values()].filter(t => t.conf === conf);
    const holdings = new Map(clubs.map(t => [t.code, {team:t, years:[], total:0}]));
    for (let offset = 0; offset <= (complete ? 0 : 2); offset++) {
      const draftYear = year + offset;
      const rights = data.rights?.[draftYear];
      // MFL opens only two future years. The next unopened class is untraded.
      const unopened = !rights && draftYear === data.season + 3;
      const available = !offset || unopened || !!rights;
      for (const entry of holdings.values()) {
        entry.years.push({year:draftYear, available, rows:[], points:0});
      }
      function add(owner, row, points) {
        const entry = holdings.get(owner);
        if (!entry) return;
        const group = entry.years[offset];
        group.rows.push(row);
        group.points += points;
        entry.total += points;
      }
      if (!offset) {
        order.forEach((p, i) => {
          const spent = p.player && p.player !== '0000';
          const points = (complete ? spent : !p.player) ? ADL[i] : 0;
          add(p.owner, {slot:p.slot, overall:i + 1, origin:p.origin, pick:p, points}, points);
        });
      } else if (available) {
        const values = roundMeans[offset-1];
        const pool = unopened ? clubs.flatMap(t => values.map((_, i) =>
          ({owner:t.code, from:t.code, round:i+1}))) : [...rights];
        pool.sort((a,b) => a.round - b.round || a.from.localeCompare(b.from));
        for (const p of pool) {
          const points = values[p.round-1];
          add(p.owner, {slot:'Rd ' + p.round, round:p.round, origin:p.from === p.owner ? 'Own' : 'via ' + p.from, points}, points);
        }
      }
    }
    for (const entry of holdings.values()) {
      entry.rank = 1 + [...holdings.values()].filter(other => other.total > entry.total).length;
    }
    return holdings;
  }

  const menu = el('holdings');
  let capital, anchor, anchorRect, pinned = false, hideTimer;
  function menuRows(group, complete) {
    const body = group.rows.map(row => {
      const origin = row.origin === 'Own' ? '' : row.origin.replace(/^via /, '⇄ ');
      const used = !!row.pick?.player;
      const detail = used ? selectionLabel(row.pick) : escape(origin);
      const pick = escape(row.slot) + (row.overall ? ` <small>#${row.overall}</small>` : '');
      const value = used || !row.points ? '—' : number(row.points);
      return `<tr><td>${pick}</td><td>${detail}${used && origin ? ` <small>${escape(origin)}</small>` : ''}</td>
        ${complete ? '' : `<td>${value}</td>`}</tr>`;
    }).join('');
    return `<tbody data-year="${group.year}"><tr><th colspan="2">${group.year}
      <small> · ${group.rows.length} ${group.rows.length === 1 ? 'pick' : 'picks'}</small></th>
      ${complete ? '' : `<th>${group.available ? number(group.points) : '—'}</th>`}</tr>
      ${body || `<tr><td colspan="${complete ? 2 : 3}">${group.available ? 'No picks' : 'Ownership unavailable'}</td></tr>`}</tbody>`;
  }

  function renderMenu(code) {
    const {team, years, total, rank} = capital.get(code);
    const complete = years.length === 1;
    el('holdings-title').textContent = team.name;
    el('holdings-logo').src = team.logo;
    el('holdings-logo').hidden = false;
    const pointsHeader = complete ? '' : '<th>Chart Points</th>';
    el('holdings-table').innerHTML = `<thead><tr><th>Pick</th><th>Selection / Origin</th>${pointsHeader}</tr></thead>`
      + years.map(group => menuRows(group, complete)).join('');
    el('holdings-total').textContent = number(total) + ' pts';
    el('holdings-rank').textContent = conf + ' #' + rank + ' of ' + capital.size;
    const note = el('holdings-note');
    note.textContent = complete ? 'Points used on selections in this draft.' :
      years.some(g => !g.available) ? 'Missing years excluded.' : '';
    note.hidden = !note.textContent;
  }

  function positionMenu() {
    const r = anchor.getBoundingClientRect();
    anchorRect = r;
    const w = menu.offsetWidth, h = menu.offsetHeight, gap = 8;
    const left = r.right + w + 2*gap <= innerWidth ? r.right + gap :
      r.left >= w + 2*gap ? r.left - w - gap : (innerWidth - w)/2;
    menu.style.left = left + 'px';
    menu.style.top = Math.max(gap, Math.min(innerHeight - h - gap, r.top - 50)) + 'px';
  }

  function closeMenu() {
    clearTimeout(hideTimer);
    if (anchor) anchor.setAttribute('aria-expanded', 'false');
    anchor = null;
    pinned = false;
    menu.hidden = true;
  }

  function openMenu(button, pin = false) {
    clearTimeout(hideTimer);
    if (!capital?.has(button.dataset.club)) return;
    if (anchor !== button) {
      closeMenu();
      anchor = button;
      renderMenu(button.dataset.club);
      button.setAttribute('aria-expanded', 'true');
      menu.hidden = false;
      el('holdings-list').scrollTop = 0;
      positionMenu();
    }
    pinned = pin || pinned;
  }

  function leaveMenu() {
    clearTimeout(hideTimer);
    if (!pinned) hideTimer = setTimeout(closeMenu, 200);
  }
  const board = el('draft');
  board.addEventListener('pointerover', e => {
    const button = e.target.closest('[data-club]');
    if (button && !pinned && e.pointerType === 'mouse') openMenu(button);
  });
  board.addEventListener('pointerout', e => {
    const button = e.target.closest('[data-club]');
    if (button && !button.contains(e.relatedTarget)) leaveMenu();
  });
  menu.addEventListener('pointerenter', () => clearTimeout(hideTimer));
  menu.addEventListener('pointerleave', leaveMenu);
  board.addEventListener('click', e => {
    const button = e.target.closest('[data-club]');
    if (!button) return;
    if (anchor === button && pinned) return closeMenu();
    openMenu(button, true);
    if (e.detail === 0 && anchor) el('holdings-close').focus({preventScroll:true});
  });
  function dismissMenu() {
    const trigger = anchor;
    closeMenu();
    trigger?.focus({preventScroll:true});
  }
  el('holdings-close').onclick = dismissMenu;
  document.addEventListener('keydown', e => {
    if (anchor && e.key === 'Escape') dismissMenu();
  });
  for (const event of ['pointerdown', 'focusin']) {
    document.addEventListener(event, e => {
      if (anchor && !menu.contains(e.target) && !anchor.contains(e.target)) closeMenu();
    });
  }
  document.addEventListener('scroll', e => {
    if (!anchor || menu.contains(e.target)) return;
    const r = anchor.getBoundingClientRect();
    if (r.top !== anchorRect.top || r.left !== anchorRect.left) closeMenu();
  }, true);
  window.addEventListener('resize', closeMenu);

  function futureChoices() {
    const select = document.createElement('select');
    for (const years of [1, 2]) {
      roundOffsets.forEach((_, i) => select.add(new Option(
        `${baseYear + years} ${i + 1}.`, `${years}-${i + 1}`
      )));
    }
    return select;
  }

  // Team packages stay separate from manual entries and from the other conference.
  let withTeam = true;
  const teamSelects = [el('my-team'), el('partner')];
  const trades = new Map();
  const blankPackage = () => [{key:''}, {key:''}];
  const partners = () => trades.get(conf);
  let inventory = new Map();

  function syncTeams() {
    if (!data) {
      el('trade-conf').disabled = el('clear').disabled = true;
      drawTotals([[], []], new Set());
      return;
    }
    el('trade-conf').disabled = false;
    if (!trades.has(conf)) trades.set(conf, sides.map(() => ({code:'', rows:blankPackage()})));
    // The calculator follows the dashboard class even on a historical board.
    const live = baseYear === data.season;
    const order = (live ? data.results : data.future)?.[conf] || [];
    inventory = teamCapital(false, baseYear, live && data.clocks?.[conf]?.over ? [] : order);
    for (const entry of inventory.values()) {
      entry.assets = new Map();
      entry.years.forEach((group, offset) => {
        group.rows = group.rows.filter(row => !row.pick?.player);
        for (const row of group.rows) {
          const from = row.origin.startsWith('via ') ? row.origin.slice(4) : entry.team.code;
          const key = [group.year, row.slot, row.origin].join('|');
          const pick = offset ? `${group.year} ${row.slot}` : `${row.slot} · #${row.overall}`;
          const label = pick + (from !== entry.team.code ? ` (⇄ ${from})` : offset ? ` · ${from}` : '');
          entry.assets.set(key, {...row, key, label, offset, year:group.year});
        }
      });
    }
    el('trade-conf').value = conf;
    const codes = [...inventory.keys()].sort();
    teamSelects.forEach((select, i) => {
      const {code} = partners()[i];
      select.replaceChildren(new Option(i ? 'Partner' : 'My team', ''));
      for (const id of codes) {
        const option = new Option(id, id);
        option.disabled = partners()[1-i].code === id;
        select.add(option);
      }
      select.value = code;
    });
    drawTeamTrades();
  }

  function teamBadge(team) {
    return `<img src="${escape(team.logo)}" alt="" referrerpolicy="no-referrer">${escape(team.code)}`;
  }

  function drawCapitalGrid(entries) {
    const cells = (title, tag, render) => `<${tag}>${title}</${tag}>` + entries.map(entry =>
      `<${tag}>${entry ? render(entry) : '—'}</${tag}>`).join('');
    el('capital-grid').innerHTML = cells('Year', 'strong', entry => teamBadge(entry.team)) +
      [0,1,2].map(index => cells(baseYear + index, 'div', entry => {
        const group = entry.years[index], count = group.rows.length;
        return group.available ? `<small>${count} ${count === 1 ? 'pick' : 'picks'} ·</small> ${number(group.points)} pts` : '—';
      })).join('') + cells('Total', 'b', entry => number(entry.total) + ' pts') +
      cells(conf + ' rank', 'div', entry => '#' + entry.rank + ' of ' + inventory.size);
  }

  function drawTeamTrades() {
    const entries = partners().map(side => inventory.get(side.code));
    drawCapitalGrid(entries);
    const errors = new Set();
    const packages = ledgers.map(({panel, body}, i) => {
      const entry = entries[i], rows = partners()[i].rows;
      const selected = new Set(rows.map(r => r.key).filter(Boolean));
      const assets = entry?.assets || new Map();
      const values = [];
      panel.querySelector('h3 b').innerHTML = sides[i] + (entry ? ' · ' + teamBadge(entry.team) : '');
      panel.querySelector('.wr-add').disabled = selected.size >= assets.size;
      // Keep controls mounted on refresh so keyboard focus stays on the edited pick.
      while (body.rows.length > rows.length) body.deleteRow(-1);
      rows.forEach(({key, slot}, index) => {
        const row = body.rows[index] || body.insertRow();
        const label = sides[i] + ', pick ' + (index+1);
        if (!row.cells.length) {
          row.innerHTML = `<td><select class="wr-asset" aria-label="${label}"></select></td>
            <td></td><td><button class="wr-remove" aria-label="Remove ${label}">×</button></td>`;
        }
        const control = row.querySelector('.wr-asset');
        const asset = assets.get(key);
        const missing = !!key && !asset;
        const placeholder = !entry ? 'Choose team first' : assets.size ? 'Select pick' : 'No picks';
        control.disabled = !assets.size && !missing;
        control.setAttribute('aria-invalid', String(missing));
        control.replaceChildren(new Option(placeholder, ''));
        if (missing) {
          control.add(new Option('Pick unavailable', key));
          errors.add('A selected pick is no longer available. Remove it or choose another pick.');
        }
        let group;
        for (const pick of assets.values()) {
          if (!group || group.label !== String(pick.year)) {
            group = document.createElement('optgroup');
            group.label = String(pick.year);
            control.append(group);
          }
          const option = new Option(pick.label, pick.key);
          option.disabled = key !== pick.key && selected.has(pick.key);
          group.append(option);
        }
        control.value = key;
        row.querySelector('.wr-remove').disabled = !entry || (rows.length === 1 && !key);
        let estimate = row.querySelector('.wr-slot');
        if (asset?.offset) {
          if (!estimate) {
            estimate = document.createElement('select');
            estimate.className = 'wr-slot';
            estimate.setAttribute('aria-label', label + ', expected slot');
            estimate.add(new Option('Round average', ''));
            for (let n = 1; n <= 16; n++) estimate.add(new Option('Slot ' + n, n));
            control.after(estimate);
          }
          estimate.value = slot || '';
        } else estimate?.remove();
        const points = slot && asset?.offset ? futurePoints[asset.offset-1][asset.round-1][slot-1] : asset?.points;
        row.cells[1].textContent = points == null ? '—' : number(points);
        if (points != null) values.push(points);
      });
      return values;
    });
    el('clear').disabled = partners().every(side => side.rows.length === 2 && !side.rows.some(r => r.key));
    drawTotals(packages, errors);
  }

  teamSelects.forEach((select, i) => {
    select.onchange = () => {
      partners()[i] = {code:select.value, rows:blankPackage()};
      syncTeams();
    };
  });
  el('trade-conf').onchange = e => {
    root.querySelector('[data-conf="' + e.target.value + '"]').click();
  };
  function editAsset(side, control) {
    const item = partners()[side].rows[control.closest('tr').sectionRowIndex];
    if (control.matches('.wr-asset')) {
      item.key = control.value;
      item.slot = 0;
    } else item.slot = Number(control.value);
    const pick = inventory.get(partners()[side].code)?.assets.get(item.key);
    if (pick?.overall) highlightPick(pick.overall);
    else if (pick && item.slot) highlightPick(roundOffsets[pick.round-1] + item.slot);
    drawTeamTrades();
  }

  function highlightPick(overall) {
    const slider = document.getElementById('pick');
    slider.value = overall;
    slider.dispatchEvent(new Event('input'));
  }

  const ledgers = sides.map((name, i) => {
    const panel = document.createElement('section');
    panel.className = 'wr-panel wr-ledger';
    panel.id = i ? 'wr-get' : 'wr-give';
    panel.innerHTML = `
      <h3><b>${name}</b> <span></span></h3>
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
        if (withTeam) {
          partners()[i].rows.push({key:''});
          drawTeamTrades();
          body.lastElementChild.querySelector('select').focus();
          return;
        }
        const input = addRow(button.classList.contains('wr-add-future'));
        drawTrades();
        input.focus();
      };
    }
    body.addEventListener('input', e => { if (!withTeam) drawTrades(e.target); });
    body.addEventListener('change', e => { if (withTeam) editAsset(i, e.target); });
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
      if (withTeam) {
        const rows = partners()[i].rows;
        rows.splice(index, 1);
        if (!rows.length) rows.push({key:''});
        drawTeamTrades();
        (body.rows[index] || body.lastElementChild).querySelector('select').focus();
        return;
      }
      row.remove();
      if (!body.rows.length) addRow();
      drawTrades();
      (body.rows[index] || body.lastElementChild).querySelector('input').focus();
    });
    return {panel, body, addRow, total: panel.querySelector('.wr-total')};
  });

  // Reorder the actual panels so focus follows the layout. The give/get model never changes.
  function enablePanelOrder(grid) {
    const key = 'adl.war-room.panels';
    const panels = [...grid.children];
    const visible = () => [...grid.children].filter(panel => !panel.hidden);
    const grip = panel => panel.querySelector('.wr-grip');
    let drag, open, dragged = false;
    try {
      const order = JSON.parse(localStorage.getItem(key));
      if (Array.isArray(order) && order.length === panels.length && panels.every(p => order.includes(p.id))) {
        for (const id of order) grid.append(document.getElementById(id));
      }
    } catch { /* Reordering also works without browser storage. */ }

    function closePositions() {
      if (!open) return;
      open.querySelector('.wr-positions').hidden = true;
      grip(open).setAttribute('aria-expanded', 'false');
      open = null;
    }

    function move(panel, index) {
      closePositions();
      const list = visible(), target = list[index];
      if (!target || panel === target) return;
      if (index < list.indexOf(panel)) target.before(panel);
      else target.after(panel);
      grip(panel).focus({preventScroll:true});
      try {
        localStorage.setItem(key, JSON.stringify([...grid.children].map(p => p.id)));
      } catch { /* Keep the new order for this visit. */ }
    }

    for (const panel of panels) {
      const header = panel.querySelector('h3');
      const title = header.querySelector('b').textContent;
      const button = document.createElement('button');
      button.className = 'wr-grip';
      button.title = 'Drag to reorder or choose a position';
      button.setAttribute('aria-label', 'Move ' + title);
      button.setAttribute('aria-expanded', 'false');
      header.prepend(button);
      const menu = document.createElement('div');
      menu.className = 'wr-positions';
      menu.hidden = true;
      header.after(menu);
      button.onclick = e => {
        if (dragged && e.detail) return;
        if (open === panel) return closePositions();
        closePositions();
        open = panel;
        button.setAttribute('aria-expanded', 'true');
        const list = visible();
        menu.replaceChildren(...list.map((p, i) => {
          const option = document.createElement('button');
          option.textContent = ['First', 'Middle', 'Last'][i === list.length - 1 ? 2 : i];
          option.disabled = p === panel;
          option.onclick = () => move(panel, i);
          return option;
        }));
        menu.hidden = false;
      };
      button.onkeydown = e => {
        const step = {ArrowLeft:-1, ArrowUp:-1, ArrowRight:1, ArrowDown:1}[e.key];
        if (!step) return;
        e.preventDefault();
        move(panel, visible().indexOf(panel) + step);
      };
      header.onpointerdown = e => {
        if (!e.isPrimary || e.button !== 0 || e.target.closest('select')) return;
        dragged = false;
        const list = visible();
        const boxes = list.map(p => p.getBoundingClientRect());
        drag = {panel, list, boxes, id:e.pointerId, x:e.clientX, y:e.clientY,
          horizontal:boxes.every(box => box.top === boxes[0].top), index:list.indexOf(panel)};
        (e.target.closest('button') || header).setPointerCapture(e.pointerId);
      };
    }

    grid.addEventListener('pointermove', e => {
      if (!drag || drag.id !== e.pointerId) return;
      const {panel, list, boxes, horizontal} = drag;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (!dragged && Math.hypot(dx,dy) < 5) return;
      dragged = true;
      closePositions();
      const bounds = grid.getBoundingClientRect();
      const start = list.indexOf(panel), box = boxes[start];
      const x = Math.max(bounds.left-box.left, Math.min(bounds.right-box.right, dx));
      const y = horizontal ? 0 : Math.max(bounds.top-box.top, Math.min(bounds.bottom-box.bottom, dy));
      panel.classList.add('wr-moving');
      panel.style.transform = `translate(${x}px,${y}px)`;
      // Use the original slots throughout a drag, even as adjacent panels slide aside.
      const distances = boxes.map(b => Math.hypot(
        Math.max(b.left-e.clientX, e.clientX-b.right, 0),
        horizontal ? 0 : Math.max(b.top-e.clientY, e.clientY-b.bottom, 0)));
      drag.index = distances.indexOf(Math.min(...distances));
      const preview = list.slice();
      preview.splice(start, 1);
      preview.splice(drag.index, 0, panel);
      list.forEach((p, i) => {
        if (p === panel) return;
        if (horizontal) p.style.transform = `translateX(${boxes[preview.indexOf(p)].left - boxes[i].left}px)`;
        else p.classList.toggle('wr-target', i === drag.index);
      });
    });

    function finish(commit) {
      if (!drag) return;
      const {panel, list, index} = drag;
      drag = null;
      for (const p of list) {
        p.classList.remove('wr-moving', 'wr-target');
        p.style.removeProperty('transform');
      }
      if (commit && dragged) move(panel, index);
    }
    for (const name of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      grid.addEventListener(name, e => {
        if (drag?.id === e.pointerId) finish(name === 'pointerup');
      });
    }
    for (const name of ['pointerdown', 'focusin']) {
      document.addEventListener(name, e => {
        if (open && !e.target.closest('.wr-positions, .wr-grip')) closePositions();
      });
    }
    document.addEventListener('keydown', e => {
      if (e.key !== 'Escape') return;
      finish(false);
      if (open) grip(open).focus();
      closePositions();
    });
    window.addEventListener('resize', () => finish(false));
  }
  enablePanelOrder(el('ledgers'));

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
    const errors = new Set();
    const packages = ledgers.map(({body}, side) => {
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
        if (valid && (input === edited || select === edited)) highlightPick(overall);
      }
      return picks;
    });

    el('clear').disabled = !hasFuture && !inputs.some(input => input.value) &&
      ledgers.every(({body}) => body.rows.length === 2);
    drawTotals(packages, errors);
  }

  function drawTotals(packages, errors) {
    el('pick-error').textContent = [...errors].join(' ');
    const totals = packages.map(group => group.reduce((sum, points) => sum + points, 0));
    const [give, get] = totals;
    const net = get - give;
    // Both sides use the GM's outcome for color, but each shows its own relative value.
    const outcome = net > 0 ? 'wr-positive' : net < 0 ? 'wr-negative' : '';
    ledgers.forEach(({panel, total}, side) => {
      const count = packages[side].length;
      panel.querySelector('h3 span').textContent = count + (count === 1 ? ' pick' : ' picks');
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
  }

  function clearTrades() {
    for (const {body, addRow} of ledgers) {
      body.replaceChildren();
      addRow();
      addRow();
    }
    drawTrades();
  }
  el('clear').onclick = () => {
    if (!withTeam) return clearTrades();
    for (const side of partners()) side.rows = blankPackage();
    drawTeamTrades();
  };

  function setMode(mode) {
    withTeam = mode === 'team';
    press('mode', mode);
    el('ledgers').classList.toggle('wr-team-mode', withTeam);
    el('assets').hidden = el('team-instructions').hidden = !withTeam;
    el('instructions').hidden = withTeam;
    ledgers.forEach((ledger, i) => {
      const {panel, body} = ledger;
      if (withTeam) ledger.manual = [...body.rows];
      body.replaceChildren(...(withTeam ? [] : ledger.manual));
      panel.querySelector('h3 b').textContent = sides[i];
      panel.querySelector('.wr-add-future').hidden = withTeam;
      const add = panel.querySelector('.wr-add');
      add.disabled = withTeam;
      add.textContent = withTeam ? '+ Pick' : '+ Current pick';
      add.setAttribute('aria-label', (withTeam ? 'Add pick to ' : 'Add current pick to ') + sides[i]);
    });
    if (withTeam) syncTeams();
    else drawTrades();
  }
  clearTrades();
  setMode('team');

  root.addEventListener('click', e => {
    const button = e.target.closest('button');
    if (!button) return;
    const d = button.dataset;
    if (d.mode) {
      if ((d.mode === 'team') !== withTeam) setMode(d.mode);
      return;
    }
    if (button === el('refresh')) return refresh(true);
    if (!data && el('draft').contains(button)) return;
    if (d.pos && el('players').contains(button)) {
      const filter = el('position');
      filter.value = filter.value === d.pos ? '' : d.pos;
      filter.dispatchEvent(new Event('input', {bubbles: true}));
      // The old button was replaced when the results were redrawn.
      if (e.detail === 0) {
        const target = filter.value ? el('players').querySelector('.wr-pos') : filter;
        target?.focus({preventScroll: true});
      }
      return;
    }
    if (d.conf) {
      conf = d.conf;
      press('conf', conf);
      el('team').value = '';
      return draft(true);
    }
    if (button === el('next')) {
      for (const id of orderFilters) el(id).value = '';
      drawOrder();
    }
  });
  root.addEventListener('error', e => { if (e.target.tagName === 'IMG') e.target.hidden = true; }, true);
  el('year').onchange = () => draft(true);
  for (const id of orderFilters) el(id).onchange = () => drawOrder();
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
    if (data?.season === feed.season) {
      feed.nflRoundStarts ??= data.nflRoundStarts;
      feed.rights ??= data.rights;
      feed.waits ??= data.waits;
      feed.trades ??= data.trades;
    }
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

  // Pages always reads the filtered board exported by roster maintenance.
  const endpoint = 'snapshot.json?tool=war-room-feed';
  let timer, pending = false, booting = true;
  // The annual saved board cannot establish completion for a new league year.
  function settled(board) {
    return location.hostname === 'themathninja.github.io' && board &&
      Date.now() >= Date.UTC(Number(board.season), 0, 1) && Date.now() < Date.UTC(Number(board.season) + 1, 1, 1) &&
      conferences.every(c => board.results?.[c]?.length === 96 &&
        board.results[c].every(p => p.player && (p.player !== '0000' || p.time > 0)));
  }
  function scheduleRead() {
    clearTimeout(timer);
    if (pending || booting || document.hidden) return;
    timer = setTimeout(() => refresh(), settled(data) ? 300000 : 30000);
  }
  document.addEventListener('visibilitychange', () => {
    clearTimeout(timer);
    if (!document.hidden && !booting && !pending) refresh();
  });
  async function read(url) {
    const response = await fetch(url, {cache:'no-store', signal:AbortSignal.timeout(45000)});
    if (!response.ok) throw new Error('Draft feed unavailable');
    const feed = await response.json();
    if (!feed.season || !feed.teams) throw new Error('Missing draft data');
    return feed;
  }

  async function refresh(manual = false) {
    if (pending || (!manual && document.hidden)) return;
    clearTimeout(timer);
    if (!manual && settled(data)) {
      try {
        const saved = await read('snapshot.json');
        if (pending) return;
        if (!settled(saved)) return refresh(true);
        if (saved.season === data.season && ['results','future','trades','players','teams'].every(
          k => Number(saved.updated?.[k]) >= Number(data.updated?.[k] || 0))) receive({...saved, loading:true});
      } catch { /* Keep the dated board. A static outage must not wake the app. */ }
      scheduleRead();
      return;
    }
    pending = true;
    el('refresh').disabled = true;
    el('status').textContent = 'Checking published board…';
    try {
      const feed = await read(endpoint + (manual ? '&refresh=1' : ''));
      if (Number.isFinite(feed.serverTime)) {
        serverOffset = feed.serverTime * 1000 - performance.now();
        showCountdown();
      }
      if (data && (feed.season < data.season || (feed.season === data.season &&
          Object.keys(data.updated || {}).some(k => Number(feed.updated?.[k] || 0) < data.updated[k]))))
        throw new Error('Older published board');
      receive(feed);
    } catch {
      if (data) receive({...data, errors: ['results', 'players', 'future', 'trades']});
      else {
        el('warning').hidden = false;
        el('warning').textContent = 'Could not load the draft. Please refresh to try again.';
        el('status').textContent = 'Draft unavailable';
      }
    } finally {
      el('refresh').disabled = false;
      pending = false;
      scheduleRead();
    }
  }
  const bootstrap = read('snapshot.json').then(saved => {
    savedSeason = saved.season;
    for (const p of saved.players || []) if (p.school) savedSchools.set(p.id, p.school);
    if (!data) receive({...saved, loading:true});
    else if (data.season === saved.season) {
      data.nflRoundStarts ??= saved.nflRoundStarts;
      data.waits ??= saved.waits;
      data.trades ??= saved.trades;
      if (!data.rights && saved.rights) {
        data.rights = saved.rights;
        draft();
        return;
      }
      drawBoard();
      drawWaits();
      drawPickTrades();
    }
  }).catch(() => {}); // The live response works independently of the saved copy.
  // Wait only for the inexpensive static bootstrap on Pages.
  async function start() {
    if (location.hostname === 'themathninja.github.io') {
      await Promise.race([bootstrap, new Promise(resolve => setTimeout(resolve, 8000))]);
    }
    booting = false;
    if (settled(data)) {
      el('refresh').disabled = false;
      scheduleRead();
    } else refresh();
  }
  start();
})();
