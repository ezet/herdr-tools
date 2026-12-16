const clean = text => (text || '').replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g,' ').trim();

export function elapsed(since, now) {
  if (!since || since > now) return '';
  const m = Math.floor((now - since) / 60000);
  if (!m) return '<1m';
  if (m < 60) return `${m}m`;
  if (m < 1440) return `${Math.floor(m / 60)}h${m % 60 ? ' ' + m % 60 + 'm' : ''}`;
  return `${Math.floor(m / 1440)}d`;
}

export function tokens(value) {
  if (value == null || value === '' || !Number.isFinite(+value) || +value < 0) return '';
  if (value < 1000) return String(+value);
  return value < 1e6 ? Math.round(value / 1000) + 'k' : Math.round(value / 1e5) / 10 + 'M';
}

export function describe(a, term, info, now) {
  const claude = a.app === 'claude-code';
  const model = clean(info.model).replace(/\s*\(1M context\)$/i, '').replace(/^Claude /i, '')
    .replace(/^gpt-([\d.]+)-(astra|sol)$/i, (_, version, family) => family[0].toUpperCase() + family.slice(1) + ' ' + version);
  const effort = info.effort === 'medium' ? 'med' : clean(info.effort);
  const program = claude ? (model ? '' : 'Claude') : a.program?.name || a.app;
  const title = clean(a.title).replace(/^(?:\[ [!.] \] |[✳✻✽✶✢✦✷✸✹✺◐◑◒◓⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏✋⏳]️?\s*)+/u, '') || a.pane_name || a.tab_name || program || a.address;
  const repo = info.repo && info.repo !== a.space_name ? info.repo : '';
  const meta = [a.pinned && a.space_name, repo, program, [model,effort].filter(Boolean).join(' '), tokens(info.used)].filter(Boolean).join('  ·  ');
  const interrupted = claude && ['idle','done'].includes(a.status) && clean(info.interrupted);
  const message = a.status === 'blocked' ? clean(term?.report?.msg).replace(/^answer:\s*/i,'') || 'Waiting for input' :
    interrupted ? `Interrupted: ${interrupted}` : '';
  const clock = elapsed(a.since, now);
  const detail = [title, [a.space_name, meta].filter(Boolean).join('  ·  '),
    info.max && info.used ? `${tokens(info.used)} / ${tokens(info.max)} context` : '',
    [a.status,clock].filter(Boolean).join(' '), message].filter(Boolean).join('\n');
  return {title,meta,message,clock,detail};
}

export function groups(list) {
  const spaces = new Map(), pins = [];
  for (const agent of list) {
    if (agent.pinned) { pins.push(agent); continue; }
    if (!spaces.has(agent.space)) spaces.set(agent.space, []);
    spaces.get(agent.space).push(agent);
  }
  return pins.length ? [pins, ...spaces.values()] : [...spaces.values()];
}
