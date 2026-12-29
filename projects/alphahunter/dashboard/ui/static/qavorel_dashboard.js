/* ============================================================
   Qavorel Dashboard — interaction + rendering
   Local action mode posts only to /api/actions with a session token.
   ============================================================ */

/* ---------- Icons (inline SVG, 24x24 stroke) ---------- */
const ICONS = {
  home:'<path d="M3 11l9-8 9 8M5 10v10h14V10"/>',
  search:'<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
  flask:'<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 1.8 3h10.4A2 2 0 0 0 19 18l-5-9V3"/><path d="M7.5 14h9"/>',
  bolt:'<path d="M13 2L4 14h7l-1 8 9-12h-7l1-8z"/>',
  box:'<path d="M3 7l9-4 9 4v10l-9 4-9-4V7z"/><path d="M3 7l9 4 9-4M12 11v10"/>',
  lock:'<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  'lock-lg':'<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
  briefcase:'<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2M3 12h18"/>',
  calendar:'<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 9h18M8 3v4M16 3v4"/>',
  pulse:'<path d="M3 12h4l2-6 4 12 2-6h6"/>',
  server:'<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.5h.01M7 16.5h.01"/>',
  doc:'<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  list:'<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
  eye:'<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/>',
  check:'<path d="M20 6L9 17l-5-5"/>',
  warn:'<path d="M12 9v4M12 17h.01M10.3 3.9L2.4 18a2 2 0 0 0 1.7 3h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/>',
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 8h.01M11 12h1v4h1"/>',
  arrow:'<path d="M5 12h14M13 6l6 6-6 6"/>',
  refresh:'<path d="M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5"/>',
  chart:'<path d="M4 19V5M4 19h16M8 16v-5M12 16V8M16 16v-7"/>',
};
function icon(name, cls){
  const p = ICONS[name] || '';
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" class="${cls||''}" style="width:100%;height:100%">${p}</svg>`;
}
function paintIcons(root){
  (root||document).querySelectorAll('[data-ico]').forEach(el=>{
    if(el.dataset.painted) return;
    el.innerHTML = icon(el.dataset.ico);
    el.dataset.painted = '1';
  });
}

/* ---------- Dashboard data injection ---------- */
function loadDashboardData(){
  const node = document.getElementById('qavorel-dashboard-data');
  if(!node) throw new Error('Missing qavorel-dashboard-data script block.');
  try {
    return JSON.parse(node.textContent || '{}');
  } catch (err) {
    throw new Error('Invalid qavorel-dashboard-data JSON: ' + err.message);
  }
}
const DATA = loadDashboardData();
const ACTIONS_ENABLED = !!DATA.dashboard_actions_enabled;
let ACTION_TOKEN = '';
const ACTION_ENDPOINT = DATA.dashboard_action_endpoint || '/api/actions';
async function ensureActionToken(){
  if(ACTION_TOKEN) return ACTION_TOKEN;
  if(!ACTIONS_ENABLED) return '';
  const res = await fetch('/api/actions/session');
  const payload = await res.json();
  ACTION_TOKEN = payload.token || '';
  return ACTION_TOKEN;
}
function actionAuthHeaders(extra){
  return Object.assign({'Authorization': 'Bearer ' + ACTION_TOKEN, 'X-Dashboard-Token': ACTION_TOKEN}, extra || {});
}
let latestSandboxPreviewId = '';
let latestSellPreviewId = '';
let researchGridApi = null;
let researchGridRows = [];
let portfolioGridApi = null;
let portfolioGridRows = [];
let etradeFlowIds = {};

/* ---------- Helpers ---------- */
const el = (tag, cls, html) => { const e = document.createElement(tag); if(cls) e.className = cls; if(html!=null) e.innerHTML = html; return e; };
function badge(text, color){ return `<span class="badge ${color}"><span class="bd"></span>${text}</span>`; }
function freshBadge(v){ return v==='fresh' ? badge('Fresh','green') : v==='stale' ? badge('Stale','amber') : badge(v,'gray'); }
function uiLabel(value){
  const text = value == null || value === '' ? 'Analysis' : String(value);
  const normalized = text.trim().toLowerCase().replace(/[_-]+/g, ' ');
  const deprecatedLabel = ['research', 'only'].join(' ');
  if(normalized === deprecatedLabel) return 'Analysis';
  return text.replace(new RegExp('\\b' + deprecatedLabel.replace(' ', '\\s+') + '\\b', 'ig'), 'Analysis');
}
function readinessBadge(r){
  if(['sandbox eligible','sandbox review possible','research setup ready'].includes(String(r || '').toLowerCase())) return badge('Research Setup Ready','green');
  if(String(r || '').toLowerCase() === ['research', 'only'].join(' ')) return badge('Analysis','blue');
  if(r==='Excluded') return badge('Excluded','red');
  return badge(uiLabel(r),'gray');
}
function ico(name){ return `<span class="ico" style="width:18px;height:18px;display:inline-block;vertical-align:-3px">${icon(name)}</span>`; }
function statusBadge(s){
  const m = {completed:['Completed','green'],completed_with_warnings:['Completed · warnings','amber'],blocked:['Blocked','red'],
    active:['Active','green'],warning:['Warning','amber'],error:['Error','red'],locked:['Locked','lock'],
    pass:['Pass','green'],incomplete:['Incomplete','amber'],pending:['Pending','gray'],ok:['OK','green']};
  const x = m[s] || [s,'gray']; return badge(x[0], x[1]);
}
function freshnessScoreValue(value){
  const v = String(value || '').toLowerCase();
  if(['fresh','checked','passed','active','complete'].includes(v)) return 3;
  if(['delayed','warning','pending','mixed'].includes(v)) return 2;
  if(['stale','blocked','failed','error'].includes(v)) return 1;
  return 0;
}
function researchRow(c){
  const quote = c.quote_freshness || c.quote || 'unknown';
  const news = c.news_freshness || c.news || 'unknown';
  const ohlcv = c.ohlcv_freshness || c.ohlcv || 'unknown';
  const companyName = c.company_name || c.company || (c.ticker ? 'Company unavailable' : '--');
  return {
    ticker: c.ticker || '--',
    companySector: `${companyName}\n${c.sector || 'Unknown Sector'}`,
    companyName,
    sector: c.sector || 'Unknown Sector',
    trendView: c.trend_view || c.trendView || 'Unknown',
    researchAction: uiLabel(c.research_action || c.tradeAction),
    executionReadiness: uiLabel(c.execution_readiness || c.readiness),
    priceEntry: priceEntryText(c),
    rrDisplay: c.rr_display || 'R/R unavailable',
    rrBasis: c.rr_basis || 'R/R unavailable',
    marketSector: `${c.market_regime || 'Unknown'} / ${c.sector_regime || 'Unknown'}`,
    newsLabel: c.news_label || newsLabelFromStatus(news),
    source: c.source_display || c.source || 'Artifact',
    sourcePools: c.source_pools || [],
    quote,
    news,
    ohlcv,
    freshnessLabel: freshnessCompact(quote, news, ohlcv),
    repeat: c.is_repeat || c.repeat === 'repeat' ? 'Repeat' : 'New',
    isCacheFallback: !!c.is_cache_fallback,
    isLiveSource: !!c.is_live_source,
    nextStep: c.next_step || 'Manual review',
    blockers: c.blockers || [],
    warnings: c.warnings || [],
    rawEvidence: c.raw_evidence || [],
    rawEvidenceRefs: c.raw_evidence_refs || [],
    duplicateCount: c.duplicate_count || 0,
    sentiment: `${c.market_regime || 'Unknown'} / ${c.sector_regime || 'Unknown'}`,
    freshnessScore: freshnessScoreValue(quote) + freshnessScoreValue(news) + freshnessScoreValue(ohlcv),
    filterTags: researchFilterTags(c, quote, news, ohlcv)
  };
}
function priceEntryText(c){
  const price = c.current_price || c.currentPrice || '';
  const low = c.entry_low || '';
  const high = c.entry_high || '';
  if(low && high) return `${price || '--'} / ${low}-${high}`;
  return `${price || '--'} / No entry plan`;
}
function newsLabelFromStatus(status){
  const s = String(status || '').toLowerCase();
  if(s === 'fresh' || s === 'passed' || s === 'checked') return 'Clear';
  if(s === 'stale') return 'Stale';
  if(s === 'blocked') return 'Blocked';
  if(s === 'unknown' || !s) return 'Unavailable';
  return uiLabel(status);
}
function freshnessCompact(q, n, o){
  return `Q ${freshnessToken(q)} / N ${freshnessToken(n)} / O ${freshnessToken(o)}`;
}
function freshnessToken(v){
  const s = String(v || '').toLowerCase();
  if(['fresh','passed','checked','active','complete','ok'].includes(s)) return 'OK';
  if(['stale','delayed','warning'].includes(s)) return 'stale';
  if(['blocked','failed','error'].includes(s)) return '!';
  return '?';
}
function researchFilterTags(c, quote, news, ohlcv){
  const tags = ['all'];
  const action = String(c.research_action || '').toLowerCase();
  const readiness = String(c.execution_readiness || '').toLowerCase();
  const market = `${c.market_regime || ''} ${c.sector_regime || ''}`.toLowerCase();
  if(action.includes('entry')) tags.push('entry-ready');
  if(action.includes('watchlist') || action.includes('pullback') || action.includes('breakout') || action.includes('trigger')) tags.push('watchlist');
  if(readiness.includes('sandbox review possible')) tags.push('sandbox-review');
  if(readiness.includes('sandbox blocked')) tags.push('sandbox-blocked');
  if([quote, news, ohlcv].some(x => ['unknown','missing','unavailable',''].includes(String(x || '').toLowerCase()))) tags.push('needs-data');
  if(['stale','blocked','failed','error','unknown'].includes(String(news || '').toLowerCase())) tags.push('news-warning');
  if(market.includes('headwind') || market.includes('risk-off') || market.includes('mixed')) tags.push('market-headwind');
  if(c.is_repeat) tags.push('repeated'); else tags.push('new-today');
  if(c.is_cache_fallback) tags.push('cache-fallback');
  return tags;
}
function escapeHtml(value){
  return String(value == null ? '' : value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}
function money(value){
  if(typeof value === 'number' && Number.isFinite(value)) return '$' + value.toLocaleString(undefined,{minimumFractionDigits:2, maximumFractionDigits:2});
  return value || '--';
}
function signedPct(value){
  if(typeof value === 'number' && Number.isFinite(value)) return (value >= 0 ? '+' : '') + value.toFixed(2) + '%';
  return value || '--';
}
function freshnessClass(value){
  const v = String(value || '').toLowerCase();
  if(['fresh','passed','checked','active','complete','ok'].includes(v)) return 'green';
  if(['stale','warning','delayed','locked'].includes(v)) return 'amber';
  if(['missing','failed','error','unavailable'].includes(v)) return 'red';
  return 'gray';
}
function freshnessBadgeFull(value){
  const text = uiLabel(value || 'missing');
  return badge(text, freshnessClass(value));
}
function actionButton(actionType, label, primary=false){
  const disabled = ACTIONS_ENABLED ? '' : ' disabled title="Action server disabled."';
  return `<button class="btn ${primary?'btn-primary':''} btn-sm" data-action-type="${escapeHtml(actionType)}"${disabled}><span class="ico" data-ico="refresh"></span> ${escapeHtml(label)}</button>`;
}
function screenButton(screen, label){
  return `<button class="btn btn-sm" data-screen-link="${escapeHtml(screen)}"><span class="ico" data-ico="doc"></span> ${escapeHtml(label)}</button>`;
}
function pctClass(value){
  if(typeof value === 'number') return value >= 0 ? 'pos' : 'neg';
  const text = String(value || '');
  return text.trim().startsWith('-') ? 'neg' : text.trim().startsWith('+') ? 'pos' : '';
}
function homeMarketRows(rows, emptyLabel){
  return (rows || []).slice(0,5).map(row=>`
    <div class="market-row">
      <div class="rank">${escapeHtml(row.rank || '--')}</div>
      <div class="mr-main"><strong>${escapeHtml(row.ticker || row.symbol || '--')}</strong><span>${escapeHtml(row.company_name || row.company || emptyLabel || '')}</span></div>
      <div class="mr-price tnum">${escapeHtml(money(row.price))}</div>
      <div class="mr-change ${pctClass(row.change_pct)} tnum">${escapeHtml(signedPct(row.change_pct))}</div>
      <div class="mr-reason">${escapeHtml(row.catalyst_summary || 'Reason unavailable - news refresh needed.')}</div>
      <div>${freshnessBadgeFull(row.freshness_status)}</div>
    </div>
  `).join('');
}
function homeNewsRows(rows, sector=false){
  return (rows || []).slice(0,5).map(row=>`
    <div class="news-row">
      ${sector ? `<div class="news-sector">${escapeHtml(row.sector || 'Sector')} <span>${escapeHtml(row.sector_etf || '')}</span></div>` : ''}
      <div class="news-headline">${escapeHtml(row.headline || 'News unavailable - refresh or manual review required.')}</div>
      <div class="news-meta">${escapeHtml(row.source || row.provider || 'unavailable')} · ${freshnessBadgeFull(row.freshness_status)} ${row.url ? `<a href="${escapeHtml(row.url)}" target="_blank" rel="noopener">Open</a>` : ''}</div>
    </div>
  `).join('');
}
function homeActionRows(rows){
  return (rows || []).map(row=>`
    <div class="action-row">
      <div class="severity ${escapeHtml(row.severity || 'warning')}"></div>
      <div class="action-copy">
        <strong>${escapeHtml(row.title || 'Action needed')}</strong>
        <span>${escapeHtml(row.why || '')}</span>
        <small>Updated: ${escapeHtml(row.updated || row.age || '--')}</small>
      </div>
      <div class="action-controls">
        ${actionButton(row.action_type || 'refresh_home_data', row.action_label || 'Fix', true)}
        ${screenButton(row.open_screen || 'reports', row.open_label || 'Open')}
      </div>
    </div>
  `).join('');
}
function executionTicketRows(rows){
  return (rows || []).map(t=>`
    <div class="execution-ticket">
      <div class="ticket-head"><strong>${escapeHtml(t.ticker || '--')}</strong>${t.company ? `<span>${escapeHtml(t.company)}</span>` : ''}</div>
      <div class="ticket-why">Why eligible: ${escapeHtml(t.why || 'Fresh quote, valid setup, entry active, news passed, no excluded holding.')}</div>
      <div class="ticket-grid">
        <span><em>Price</em>${escapeHtml(t.price || '--')}</span>
        <span><em>Entry</em>${escapeHtml(t.entry || '--')}</span>
        <span><em>R/R</em>${escapeHtml(t.rr || '--')}</span>
        <span><em>Qty</em>${escapeHtml(String(t.quantity || '--'))}</span>
        <span><em>Limit</em>${escapeHtml(t.limit || '--')}</span>
        <span><em>Source</em>${escapeHtml(t.source || '--')}</span>
      </div>
    </div>
  `).join('');
}
function executionRecommendedActions(actions){
  return (actions || []).map(a=>{
    if(a.href) return `<a class="btn btn-sm" href="${escapeHtml(a.href)}"><span class="ico" data-ico="doc"></span> ${escapeHtml(a.label)}</a>`;
    if(a.screen) return screenButton(a.screen, a.label);
    return actionButton(a.action_type || 'sandbox_preview', a.label || 'Run', a.action_type === 'sandbox_preview');
  }).join('');
}
function providerStatusBadge(status){
  const text = String(status || 'Unknown');
  const lower = text.toLowerCase();
  if(lower.includes('connected') || lower.includes('active') || lower.includes('passed')) return badge(text, 'green');
  if(lower.includes('login') || lower.includes('renew') || lower.includes('account') || lower.includes('warning')) return badge(text, 'amber');
  if(lower.includes('failed') || lower.includes('invalid') || lower.includes('expired') || lower.includes('missing')) return badge(text, 'red');
  return badge(text, 'gray');
}
function etradeConnectionCards(){
  const broker = DATA.brokerConnections || {};
  const cards = (broker.environments || []).map(conn=>{
    const env = escapeHtml(conn.environment || 'sandbox');
    const primaryDisabled = conn.repair_state === 'healthy' ? ' disabled' : '';
    const needsLogin = String(conn.repair_state || '').includes('login_required') || String(conn.status || '').toLowerCase().includes('login');
    const hasPendingFlow = !!conn.oauth_flow_waiting && !!conn.oauth_flow_id;
    const flowDisplay = (needsLogin || hasPendingFlow) ? 'grid' : 'none';
    const completeDisabled = hasPendingFlow ? '' : ' disabled title="Start OAuth login first, then paste the verifier / PIN shown by E*TRADE."';
    const completeFlowId = hasPendingFlow ? ` data-flow-id="${escapeHtml(conn.oauth_flow_id || '')}"` : '';
    const flowHint = hasPendingFlow
      ? `OAuth login is waiting for the verifier / PIN. Expires: ${escapeHtml(conn.oauth_flow_expires_at || 'soon')}.`
      : 'Step 1: click Start OAuth Login. Step 2: copy the verifier / PIN from E*TRADE and paste it here.';
    return `<div class="broker-card" data-etrade-card="${env}">
      <div class="broker-card-head">
        <div><h4>${escapeHtml(conn.display_name || 'E*TRADE')}</h4><span>${escapeHtml(conn.environment || '')}</span></div>
        ${providerStatusBadge(conn.status)}
      </div>
      <div class="kv broker-kv">
        <span class="k">Token</span><span class="v">${escapeHtml(conn.token_status || 'unknown')}</span>
        <span class="k">Account</span><span class="v">${escapeHtml(conn.account_status || 'unknown')}</span>
        <span class="k">Last test</span><span class="v">${escapeHtml(conn.last_smoke_test || 'never')}</span>
        <span class="k">Next expiry</span><span class="v">${escapeHtml(conn.next_expiry || 'unknown')}</span>
        <span class="k">Live trading</span><span class="v">Locked</span>
        ${conn.environment === 'production' ? '<span class="k">Production place</span><span class="v">Disabled</span>' : ''}
      </div>
      ${(conn.warnings || []).length ? `<div class="mini-list broker-warnings"><strong>Notes</strong><ul>${(conn.warnings || []).slice(0,3).map(w=>`<li>${escapeHtml(w)}</li>`).join('')}</ul></div>` : ''}
      <div class="broker-actions">
        <button class="btn btn-primary btn-sm" data-action-type="etrade_fix_connection" data-env="${env}"${primaryDisabled}><span class="ico" data-ico="refresh"></span> Fix E*TRADE Connection</button>
        <button class="btn btn-sm" data-action-type="etrade_start_manual_oauth_login" data-env="${env}"><span class="ico" data-ico="arrow"></span> Start OAuth Login</button>
        <button class="btn btn-sm" data-action-type="etrade_test_quote" data-env="${env}"><span class="ico" data-ico="check"></span> Test Quote</button>
        <button class="btn btn-sm" data-action-type="etrade_list_accounts" data-env="${env}"><span class="ico" data-ico="list"></span> List Accounts</button>
        <button class="btn btn-sm" data-action-type="etrade_renew_token" data-env="${env}"><span class="ico" data-ico="refresh"></span> Advanced: Renew Session</button>
      </div>
      <div class="oauth-flow-panel" data-oauth-flow="${env}" style="display:${flowDisplay};">
        <strong>OAuth verifier / PIN</strong>
        <span>${flowHint}</span>
        <label>Verifier / PIN from E*TRADE</label>
        <input class="input mono etrade-verifier-input" data-env="${env}" autocomplete="one-time-code" inputmode="text" placeholder="Paste verifier / PIN">
        <div class="broker-actions">
          <button class="btn btn-primary btn-sm etrade-complete-btn" data-action-type="etrade_submit_oauth_verifier" data-env="${env}"${completeFlowId}${completeDisabled}><span class="ico" data-ico="check"></span> Complete Connection</button>
          <button class="btn btn-sm" data-action-type="etrade_start_manual_oauth_login" data-env="${env}"><span class="ico" data-ico="arrow"></span> Open E*TRADE Login Again</button>
          <button class="btn btn-sm" data-action-type="etrade_cancel_oauth_flow" data-env="${env}"><span class="ico" data-ico="warn"></span> Cancel Flow</button>
        </div>
        <div class="match-msg no oauth-msg" data-oauth-msg="${env}">${hasPendingFlow ? 'Waiting for verifier / PIN.' : 'Start OAuth login before submitting a verifier / PIN.'}</div>
      </div>
      <div class="account-selection-panel" data-account-selection="${env}" style="display:none;"></div>
    </div>`;
  }).join('');
  return cards || '<div class="empty-mini"><strong>No E*TRADE connection state found.</strong><span>Run Provider Health refresh to load broker connection state.</span></div>';
}

/* ============================================================
   SCREEN RENDERERS — each returns an HTML string
   ============================================================ */
const SCREENS = {};

/* ---- HOME ---- */
SCREENS.home = () => {
  const d = DATA.home;
  const status = d.statusBar || {};
  const spy = d.spyLive || {};
  const sandboxPL = d.sandboxPLCard || {};
  const livePL = d.livePLCard || {};
  const regime = d.marketRegime || {};
  const orders = d.ordersToday || {};
  const provider = d.providerSummary || {};
  const plClass = sandboxPL.state === 'negative' ? 'neg' : sandboxPL.state === 'positive' ? 'pos' : '';
  return `
  <div class="home-statusbar">
    <span>${escapeHtml(status.spy || 'SPY unavailable')}</span>
    <span>${escapeHtml(status.market_regime || 'Market Unknown')}</span>
    <span>Sandbox Enabled</span>
    <span class="lock-text">Live Locked</span>
    <span>Production Place Disabled</span>
    <span>${ACTIONS_ENABLED ? 'Actions Enabled' : 'Actions Disabled'}</span>
    <span>Refreshed ${escapeHtml(status.last_refreshed || '--')}</span>
  </div>
  <div class="home-hero">
    <div>
      <div class="home-eyebrow">Market Command Center</div>
      <h2>Home</h2>
      <p>${escapeHtml(d.operatingSummary || 'Qavorel is ready for review. Live trading remains locked and production place is disabled.')}</p>
    </div>
    <div class="home-actions">
      ${actionButton('refresh_home_data', 'Refresh Data', true)}
      <label class="auto-refresh"><span>Auto refresh</span><select class="input" disabled><option>Off</option><option>1 min</option><option>5 min</option><option>15 min</option></select></label>
    </div>
  </div>

  <div class="grid home-strip">
    <div class="stat"><div class="label">${escapeHtml((DATA.portfolio && DATA.portfolio.source === 'finnhub_paper') ? 'Paper Open P/L' : 'Sandbox Open P/L')}</div><div class="value tnum ${plClass}">${escapeHtml(sandboxPL.pl || d.sandboxPL || '$0.00')}</div><div class="meta ${plClass}">${escapeHtml(sandboxPL.returnPct || d.sandboxPLPct || '0.00%')} · ${escapeHtml(String(sandboxPL.positions ?? d.open_positions ?? 0))} positions · ${freshnessBadgeFull(sandboxPL.freshness)}</div></div>
    <div class="stat"><div class="label">Live P/L</div><div class="value sm">${escapeHtml(livePL.status || 'N/A - Live Locked')}</div><div class="meta">Live Orders: ${escapeHtml(String(livePL.liveOrders ?? 0))} · Positions: ${escapeHtml(String(livePL.livePositions || 'N/A'))}</div></div>
    <div class="stat"><div class="label">SPY Live</div><div class="value tnum">${escapeHtml(money(spy.price))}</div><div class="meta ${pctClass(spy.change_pct)}">${escapeHtml(signedPct(spy.change_pct))} · ${escapeHtml(spy.provider || 'unavailable')} · ${freshnessBadgeFull(spy.freshness_status)}</div></div>
    <div class="stat"><div class="label">Orders Today</div><div class="value tnum">${escapeHtml(String(orders.sandbox_today_total ?? d.ordersPlacedToday ?? 0))}</div><div class="meta">Today sandbox total · latest run ${escapeHtml(String(orders.latest_run_placed ?? 0))} placed · live 0</div></div>
  </div>

  <div class="grid g-2" style="margin-top:16px;">
    <div class="card">
      <div class="card-head"><h3>SPY + Index Snapshot</h3><div class="right">${freshnessBadgeFull(spy.freshness_status)}</div></div>
      <div class="card-body">
        <div class="spy-card">
          <div><strong>SPY</strong><span class="tnum">${escapeHtml(money(spy.price))}</span><em class="${pctClass(spy.change_pct)}">${escapeHtml(signedPct(spy.change_pct))}</em></div>
          <div class="muted">High ${escapeHtml(money(spy.high))} · Low ${escapeHtml(money(spy.low))} · Volume ${escapeHtml(String(spy.volume || '--'))} · Provider ${escapeHtml(spy.provider || 'unavailable')}</div>
        </div>
        <div class="index-row">${(d.indexSnapshot||[]).map(x=>`<span><strong>${escapeHtml(x.symbol||'--')}</strong> <em class="${pctClass(x.change_pct)}">${escapeHtml(signedPct(x.change_pct))}</em></span>`).join('')}</div>
      </div>
    </div>
    <div class="card">
      <div class="card-head"><h3>Market Regime</h3><div class="right">${freshnessBadgeFull(regime.freshness)}</div></div>
      <div class="card-body">
        <div class="regime-label">${escapeHtml(regime.label || d.market || 'Unknown')}</div>
        <div class="kv compact-kv">
          <span class="k">Score</span><span class="v">${escapeHtml(String(regime.score || '--'))}</span>
          <span class="k">VIX</span><span class="v">${escapeHtml(String(regime.vix || '--'))}</span>
          <span class="k">Strongest</span><span class="v">${escapeHtml(regime.strongest_sector || 'Unknown')}</span>
          <span class="k">Weakest</span><span class="v">${escapeHtml(regime.weakest_sector || 'Unknown')}</span>
          <span class="k">Impact</span><span class="v">${escapeHtml(regime.sandbox_impact || 'Review execution-fill gates')}</span>
        </div>
      </div>
    </div>
  </div>

  <div class="grid g-2" style="margin-top:16px;">
    <div class="card"><div class="card-head"><h3>Top 5 Market Movers</h3><div class="right">${actionButton('refresh_market_movers','Refresh Movers')}</div></div><div class="card-body tight"><div class="market-list">${homeMarketRows(d.marketMovers,'Mover')}</div></div></div>
    <div class="card"><div class="card-head"><h3>Top 5 Market Losers</h3><div class="right">${actionButton('refresh_market_losers','Refresh Losers')}</div></div><div class="card-body tight"><div class="market-list">${homeMarketRows(d.marketLosers,'Loser')}</div></div></div>
  </div>

  <div class="grid g-2" style="margin-top:16px;">
    <div class="card"><div class="card-head"><h3>Market News</h3><div class="right">${actionButton('refresh_market_news','Refresh News')}</div></div><div class="card-body news-list">${homeNewsRows(d.marketNews)}</div></div>
    <div class="card"><div class="card-head"><h3>S&amp;P 500 News</h3><div class="right">${actionButton('refresh_sp500_news','Refresh S&P News')}</div></div><div class="card-body news-list">${homeNewsRows(d.sp500News)}</div></div>
  </div>

  <div class="card" style="margin-top:16px;">
    <div class="card-head"><h3>Sector-Specific News</h3><div class="right">${actionButton('refresh_sector_news','Refresh Sector News')}</div></div>
    <div class="card-body news-list sector-news">${homeNewsRows(d.sectorNews, true)}</div>
  </div>

  <div class="card" style="margin-top:16px;">
    <div class="card-head"><h3>Action Needed</h3><span class="badge amber" style="margin-left:auto"><span class="bd"></span>${(d.actionNeededRows||[]).length}</span></div>
    <div class="card-body action-list">${homeActionRows(d.actionNeededRows || [])}</div>
  </div>

  <div class="grid g-2" style="margin-top:16px;">
    <div class="card">
      <div class="card-head"><h3>Safe Next Actions</h3></div>
      <div class="card-body safe-actions">${(d.safeNextActions||[]).map(a=>`<div class="safe-action"><div><strong>${escapeHtml(a.label)}</strong><span>${escapeHtml(a.description||'')}</span></div>${actionButton(a.action_type, a.label, a.action_type==='refresh_home_data')}</div>`).join('')}</div>
    </div>
    <div class="card">
      <div class="card-head"><h3>Recent Activity</h3><div class="right">${statusBadge(provider.status || 'warning')}</div></div>
      <div class="card-body"><details open><summary>Latest dashboard activity</summary><ul class="note-list">${(d.recentActivity||[]).map(a=>`<li><span class="dotmark"></span><div>${escapeHtml(a.action||'Action')} · ${escapeHtml(a.status||'unknown')}<br><small>${escapeHtml(a.time||'--')}</small></div></li>`).join('')}</ul></details></div>
    </div>
  </div>`;
};

/* ---- ANALYZE ---- */
SCREENS.analyze = () => {
  const d = DATA.analyze;
  const ticker = d.ticker || 'CRDO';
  const reportHref = d.reportHref && d.reportHref !== '#' ? d.reportHref : '#';
  const tearHref = d.tearsheetHref || '';
  return `
  <div class="page-head"><h2>Ticker Analysis</h2><p>Run a single-ticker research pass and review the combined tear sheet.</p></div>
  <div class="grid g-2" style="grid-template-columns: 360px 1fr; align-items:start;">
    <div class="card">
      <div class="card-head"><h3>Analysis Request</h3></div>
      <div class="card-body">
        <div class="field"><label>Ticker</label><input class="input mono" value="${ticker}"></div>
        <div class="grid g-2" style="gap:12px;">
          <div class="field"><label>Period</label><select class="input"><option>6M</option><option selected>1Y</option><option>2Y</option><option>5Y</option></select></div>
          <div class="field"><label>Interval</label><select class="input"><option>1d</option><option selected>1wk</option><option>1mo</option></select></div>
        </div>
        <div style="margin:6px 0 14px;">
          ${toggle('Chart pack',true)}${toggle('News',true)}${toggle('Sentiment',true)}${toggle('Send email',false)}
        </div>
        <button class="btn btn-primary" style="width:100%;margin-bottom:8px;" data-action-type="analyze_ticker"><span class="ico" data-ico="bolt"></span> Run Ticker Analysis</button>
        <div style="display:flex;gap:8px;">
          <a class="btn" style="flex:1" href="${reportHref}" ${reportHref==='#'?'aria-disabled="true"':''}><span class="ico" data-ico="doc"></span> Open Report</a>
          <button class="btn" style="flex:1" data-screen-link="sandbox"><span class="ico" data-ico="arrow"></span> Promote</button>
        </div>
        ${ACTIONS_ENABLED ? '' : '<div class="banner blue" style="margin:14px 0 0;font-size:12px;"><span class="b-ico" data-ico="info"></span><div>Action server disabled — no analysis is executed and no broker is contacted.</div></div>'}
      </div>
    </div>

    <div>
      <div class="grid g-3">
        <div class="stat"><div class="label">Trend View</div><div class="value sm">${d.trendView}</div></div>
        <div class="stat"><div class="label">Execution Readiness</div><div class="value sm">${badge(uiLabel(d.executionReadiness || 'Analysis'),'blue')}</div></div>
        <div class="stat"><div class="label">Report Quality</div><div class="value sm">${statusBadge('warning')}</div></div>
      </div>
      <div class="card" style="margin-top:16px;">
        <div class="card-head"><h3>${ticker} — Summary</h3><span class="right">${badge(uiLabel(d.executionReadiness || 'Analysis'),'blue')}</span></div>
        <div class="card-body">
          <div class="kv">
            <span class="k">Current Price</span><span class="v tnum">${d.currentPrice || '--'}</span>
            <span class="k">Setup Status</span><span class="v">${d.setupStatus || 'Unknown'}</span>
            <span class="k">Trade Action</span><span class="v">${uiLabel(d.tradeAction)}</span>
            <span class="k">News</span><span class="v">${d.news}</span>
            <span class="k">Market</span><span class="v">${d.market}</span>
            <span class="k">Sector</span><span class="v">${d.sector}</span>
          </div>
        </div>
      </div>
      <div class="card" style="margin-top:16px;">
        <div class="card-head"><h3>Combined Tear Sheet</h3><span class="right muted" style="font-size:12px;">price · volume · indicators · news</span></div>
        <div class="card-body">${tearHref ? `<a href="${tearHref}" title="Open tear sheet image"><img src="${tearHref}" alt="Qavorel ${ticker} combined tear sheet" style="display:block;width:100%;max-height:620px;object-fit:contain;border:1px solid var(--border);border-radius:8px;background:#fff;"></a>` : `<div class="placeholder"><span class="ico ph-ico" data-ico="chart"></span>Tear-sheet unavailable<small>Run ticker analysis with chart pack enabled.</small></div>`}</div>
      </div>
    </div>
  </div>`;
};

/* ---- RESEARCH ---- */
SCREENS.research = () => {
  const summary = DATA.research.summaryCards || {};
  const count = summary.researchIdeas ?? (DATA.research.candidates || []).length;
  const runDisabled = ACTIONS_ENABLED ? '' : 'disabled';
  const runLabel = ACTIONS_ENABLED ? 'Run Research' : 'Action server disabled';
  return `
  <div class="page-head"><h2>Research Candidates</h2><p>Screened ideas with freshness, source and sentiment signals.</p></div>
  <div class="summary-grid research-summary">
    ${summaryCard('Research Ideas', count)}
    ${summaryCard('Entry Ready', summary.entryReady || 0, 'green')}
    ${summaryCard('Watchlist Only', summary.watchlistOnly || 0, 'blue')}
    ${summaryCard('Research Setup Ready', summary.sandboxReviewPossible || 0, 'green')}
    ${summaryCard('Sandbox Blocked', summary.sandboxBlocked || 0, 'red')}
    ${summaryCard('Fresh Quote', summary.freshQuote || `0 / ${count}`)}
    ${summaryCard('Fresh News', summary.freshNews || `0 / ${count}`)}
    ${summaryCard('Fresh OHLCV', summary.freshOHLCV || `0 / ${count}`)}
    ${summaryCard('Cache/Fallback', summary.cacheFallback || 0, 'amber')}
    ${summaryCard('Repeated', summary.repeated || 0, 'gray')}
    ${summaryCard('Duplicates Merged', summary.duplicatesMerged || 0, 'gray')}
  </div>
  <div class="card research-card"><div class="card-head"><h3>Candidates</h3><span class="right"><button class="btn btn-primary" data-action-type="run_research" ${runDisabled}><span class="ico" data-ico="bolt"></span> ${runLabel}</button><span class="muted" style="font-size:12px;">${count} ideas</span></span></div>
    <div class="card-body">
      <div class="research-actions">
        <a class="btn btn-sm" href="${DATA.research.latestDigestHref || '#'}"><span class="ico" data-ico="doc"></span> Open Latest Digest</a>
        <a class="btn btn-sm" href="${DATA.research.selectionAuditHref || '#'}"><span class="ico" data-ico="doc"></span> Open Selection Audit</a>
        <button class="btn btn-sm" data-screen-link="execution"><span class="ico" data-ico="bolt"></span> Open Execution Fill</button>
        <button class="btn btn-sm" id="researchExportCsv"><span class="ico" data-ico="doc"></span> Export CSV</button>
      </div>
      <div class="grid-toolbar">
        <input class="input" id="researchQuickFilter" placeholder="Filter candidates..." autocomplete="off">
        <button class="btn btn-sm" id="researchAdvancedFilters"><span class="ico" data-ico="server"></span> Advanced Filters</button>
        <button class="btn btn-sm" id="researchClearFilters"><span class="ico" data-ico="refresh"></span> Clear Filters</button>
        <span class="muted" style="font-size:12px;">AG Grid Community · click a row for evidence</span>
      </div>
      <div id="researchGrid" class="ag-theme-quartz qavorel-ag research-grid"></div>
      <div id="researchGridFallback" class="grid-fallback tbl-wrap"></div>
      <div id="researchEvidenceDrawer" class="evidence-drawer" style="display:none;"></div>
    </div>
  </div>`;
};

function summaryCard(label, value, tone){
  return `<div class="stat compact ${tone ? 'summary-' + tone : ''}"><div class="label">${label}</div><div class="value sm tnum">${value}</div></div>`;
}

/* ---- EXECUTION FILL ---- */
SCREENS.execution = () => {
  const d = DATA.executionFill;
  const rej = (d.rejections || []).map(r=>`<tr><td>${escapeHtml(r.display || uiLabel(r.reason))}</td><td class="num tnum">${escapeHtml(String(r.count))}</td></tr>`).join('');
  const releaseTone = String(d.placementRelease || '').includes('blocked') ? 'red' : 'green';
  return `
  <div class="page-head"><h2>Execution Fill</h2><p>Find → Validate → Build Tickets → Release / Block</p></div>
  <div class="banner ${releaseTone === 'red' ? 'amber' : 'green'}"><span class="b-ico" data-ico="${releaseTone === 'red' ? 'warn' : 'check'}"></span>
    <div><strong>Status:</strong> ${escapeHtml(d.statusLine || 'Sandbox Place · Partial batch blocked · Safe: no production/live orders')}</div></div>

  <div class="execution-summary">
    <div class="summary-copy">
      <h3>Summary</h3>
      <p><strong>Reason:</strong> ${escapeHtml(d.reason || 'Review execution fill status.')}</p>
      <p><strong>What happened:</strong> ${escapeHtml(d.whatHappened || '')}</p>
    </div>
    <div class="summary-metrics">
      ${summaryCard('Requested', escapeHtml(String(d.requested || 0)), 'blue')}
      ${summaryCard('Eligible built', escapeHtml(String(d.eligibleTickets || 0)), d.eligibleTickets ? 'green' : 'amber')}
      ${summaryCard('Released', escapeHtml(String(d.ticketsReleased || 0)), d.ticketsReleased ? 'green' : 'amber')}
      ${summaryCard('Placed', escapeHtml(String(d.brokerOrdersPlaced || 0)), d.brokerOrdersPlaced ? 'green' : 'gray')}
    </div>
  </div>

  <div class="grid g-3" style="margin-top:16px;">
    <div class="stat"><div class="label">Candidate Sources</div><div class="value tnum">${escapeHtml(String(d.producerCount || 0))}</div><div class="meta">${escapeHtml(d.producerStatus || '--')}</div></div>
    <div class="stat"><div class="label">Unique Candidates Attempted</div><div class="value tnum">${escapeHtml(String(d.candidatesAttempted || 0))}</div><div class="meta">Cap: ${escapeHtml(String(d.maxCandidates || '--'))}</div></div>
    <div class="stat"><div class="label">Search Terminal</div><div class="value sm">${escapeHtml(d.searchTerminalDisplay || uiLabel(d.searchTerminal || 'unknown'))}</div><div class="meta">${escapeHtml(d.placementReleaseDisplay || uiLabel(d.placementRelease || 'unknown'))}</div></div>
  </div>

  <div class="grid g-2" style="margin-top:16px; grid-template-columns: 1.15fr .85fr;">
    <div class="card"><div class="card-head"><h3>Eligible Tickets</h3><span class="right">${badge((d.eligibleTickets||0)+' built','green')}</span></div>
      <div class="card-body execution-tickets">${executionTicketRows(d.eligibleTicketDetails || []) || '<div class="empty"><h4>No eligible tickets</h4><p>Open rejections to see why candidates failed.</p></div>'}</div>
    </div>
    <div class="card"><div class="card-head"><h3>Why Others Failed</h3><div class="right"><a class="btn btn-sm" href="${escapeHtml(d.rejectionsHref || '#')}"><span class="ico" data-ico="doc"></span> Open Rejections</a></div></div>
      <div class="card-body tight"><div class="tbl-wrap"><table class="tbl">
        <thead><tr><th>Reason</th><th class="num">Count</th></tr></thead><tbody>${rej}</tbody></table></div></div>
    </div>
  </div>

  <div class="card" style="margin-top:16px;">
    <div class="card-head"><h3>Recommended Next Steps</h3></div>
    <div class="card-body"><div class="recommended-actions">${executionRecommendedActions(d.recommendedActions || [])}</div></div>
  </div>`;
};

/* ---- SANDBOX ---- */
function workflowStepper(steps, activeIndex){
  return `<div class="workflow-stepper">${steps.map((step, idx)=>`
    <div class="workflow-step ${idx < activeIndex ? 'done' : idx === activeIndex ? 'active' : ''}">
      <span>${idx + 1}</span><strong>${escapeHtml(step)}</strong>
    </div>
  `).join('')}</div>`;
}
function sandboxChecklist(items){
  return `<div class="checklist">${(items || []).map(item=>`
    <div class="check-row ${item.passed ? 'ok' : 'blocked'}">
      <span class="check-mark">${item.passed ? '✓' : '×'}</span>
      <div><strong>${escapeHtml(item.label || '')}</strong>${item.detail ? `<small>${escapeHtml(item.detail)}</small>` : ''}</div>
    </div>
  `).join('')}</div>`;
}
function sandboxBuyPreviewPanel(s){
  const p = s.buyPreview || {};
  if(!p.hasPreview){
    return `<div class="preview-panel empty">
      <strong>No preview run yet.</strong>
      <span>Run Sandbox Preview to validate current candidates through Execution Fill. No broker orders are placed during preview.</span>
    </div>`;
  }
  const tickets = (p.tickets || []).map(t=>`
    <div class="ticket-card">
      <div class="ticket-head"><div><strong>${escapeHtml(t.ticker || '--')}</strong><span>${escapeHtml(t.company || '')}</span></div>${badge(`${escapeHtml(t.quantity || '--')} sh`, 'blue')}</div>
      <div class="ticket-grid">
        <span>Limit</span><strong>${escapeHtml(t.limit || '--')}</strong>
        <span>Current</span><strong>${escapeHtml(t.price || '--')}</strong>
        <span>Entry</span><strong>${escapeHtml(t.entry || '--')}</strong>
        <span>Target 1 / 2</span><strong>${escapeHtml(t.target1 || '--')} / ${escapeHtml(t.target2 || '--')}</strong>
        <span>Invalidation</span><strong>${escapeHtml(t.invalidation || '--')}</strong>
        <span>R/R</span><strong>${escapeHtml(t.rr || '--')}</strong>
        <span>Source</span><strong>${escapeHtml(t.source || '--')}</strong>
        <span>Freshness</span><strong>Quote ${escapeHtml(t.quoteFreshness || '--')} · News ${escapeHtml(t.newsGate || '--')} · Sentiment ${escapeHtml(t.sentimentGate || '--')}</strong>
      </div>
      <p><strong>Why eligible:</strong> ${escapeHtml(t.why || 'Fresh quote passed, plan complete, entry active, news clear, sentiment passed, no excluded holding.')}</p>
    </div>
  `).join('');
  const rejections = (p.topRejections || []).map(r=>`<li><span>${escapeHtml(r.display || r.reason || 'Rejected')}</span><strong>${escapeHtml(r.count || 0)}</strong></li>`).join('');
  return `<div class="preview-panel">
    <div class="preview-summary">
      <div><span>Requested</span><strong>${escapeHtml(p.requested ?? '--')}</strong></div>
      <div><span>Eligible</span><strong>${escapeHtml(p.eligible ?? '--')}</strong></div>
      <div><span>Rejected</span><strong>${escapeHtml(p.rejected ?? '--')}</strong></div>
      <div><span>Place allowed</span><strong>${p.placeAllowed ? 'Yes' : 'No'}</strong></div>
    </div>
    <div class="preview-reason"><strong>Reason:</strong> ${escapeHtml(p.reason || 'Review preview status.')} <span>Preview expires: ${escapeHtml(p.previewExpires || '--')}</span></div>
    ${tickets ? `<div class="ticket-list">${tickets}</div>` : `<div class="empty-mini"><strong>No sandbox-eligible tickets found.</strong><span>Top reasons are listed below.</span></div>`}
    ${rejections ? `<div class="mini-list"><strong>Top rejection reasons</strong><ul>${rejections}</ul></div>` : ''}
    <div class="row-actions report-actions">
      <a class="btn btn-sm" href="${escapeHtml(p.executionFillHref || '#')}"><span class="ico" data-ico="doc"></span> Open Execution Fill</a>
      <a class="btn btn-sm" href="${escapeHtml(p.rejectionsHref || '#')}"><span class="ico" data-ico="doc"></span> Open Rejections</a>
      <button class="btn btn-sm" data-action-type="refresh_home_data"><span class="ico" data-ico="refresh"></span> Refresh Data</button>
    </div>
  </div>`;
}
function sandboxSellRows(s){
  return (s.sellPositions || s.positions || []).map(p=>`
    <tr>
      <td><input type="checkbox" class="sell-position-check" data-ticker="${escapeHtml(p.ticker || '')}" data-qty="${escapeHtml(p.qty || 0)}"></td>
      <td class="tick">${escapeHtml(p.ticker || '--')}<div class="muted tiny">${escapeHtml(p.company || '')}</div></td>
      <td class="num tnum">${escapeHtml(p.qty ?? '--')}</td>
      <td class="num tnum">${escapeHtml(p.entry || p.cost || '--')}</td>
      <td class="num tnum">${escapeHtml(p.last || '--')}</td>
      <td class="num tnum ${String(p.pl || '').includes('-') ? 'score-neg' : 'score-pos'}">${escapeHtml(p.pl || '$0.00')}</td>
      <td class="num tnum ${String(p.returnPct || p.ret || '').startsWith('-') ? 'score-neg' : 'score-pos'}">${escapeHtml(p.returnPct || p.ret || '0.00%')}</td>
    </tr>
  `).join('') || `<tr><td colspan="7" class="muted">No sandbox positions found. Refresh Portfolio after sandbox orders are placed.</td></tr>`;
}
function sandboxSellPreviewPanel(s){
  const p = s.sellPreview || {};
  if(!p.hasPreview){
    return `<div class="preview-panel empty"><strong>No sell preview run yet.</strong><span>Select positions and run Sell Preview to validate quantities and estimated proceeds. No sell order is placed during preview.</span></div>`;
  }
  return `<div class="preview-panel">
    <div class="preview-summary">
      <div><span>Selected</span><strong>${escapeHtml((p.selectedTickers || []).join(', ') || '--')}</strong></div>
      <div><span>Est. proceeds</span><strong>${escapeHtml(p.estimatedProceeds || '--')}</strong></div>
      <div><span>Est. P/L</span><strong>${escapeHtml(p.estimatedPL || '--')}</strong></div>
      <div><span>Expires</span><strong>${escapeHtml(p.previewExpires || '--')}</strong></div>
    </div>
    ${(p.warnings || []).length ? `<div class="blocked-note"><strong>Warnings:</strong><ul>${p.warnings.map(w=>`<li>${escapeHtml(w)}</li>`).join('')}</ul></div>` : ''}
  </div>`;
}
function sandboxSafetyPanel(s){
  const activity = (s.recentActivity || []).map(row=>`
    <div class="activity-row">
      <div class="activity-main">
        <strong>${escapeHtml(row.action || '--')}</strong>
        <span>${escapeHtml(row.time || '--')}</span>
      </div>
      <div class="activity-meta">
        ${badge(row.status || 'unknown', String(row.status || '').toLowerCase().includes('completed') ? 'green' : 'amber')}
        <span class="tnum">${escapeHtml(row.placed ?? '--')} placed</span>
      </div>
      <div class="activity-tickers">${escapeHtml(row.tickers || '--')}</div>
      <a class="btn btn-sm activity-link" href="${escapeHtml(row.href || '#')}"><span class="ico" data-ico="doc"></span> Open</a>
    </div>
  `).join('') || `<div class="empty-mini"><strong>No recent activity yet.</strong><span>Sandbox previews and orders will appear here after they run.</span></div>`;
  return `<div class="sandbox-side">
    <div class="card">
      <div class="card-head"><h3>Recent Sandbox Activity</h3></div>
      <div class="card-body">${activity}</div>
    </div>
  </div>`;
}
SCREENS.sandbox = () => {
  const s = DATA.sandbox || {};
  const cfg = s.buyConfig || {};
  return `
  <div class="page-head"><h2>Sandbox Trading</h2></div>
  <div class="grid g-2 sandbox-layout">
    <div>
      <!-- BUY -->
      <div class="card">
        <div class="card-head"><h3>Sandbox Buy</h3><span class="right">${badge('preview required','blue')}</span></div>
        <div class="card-body">
          <div class="sandbox-config-grid">
            <div class="field"><label>Target sandbox orders</label><input id="sbTargetOrders" class="input tnum" type="number" min="1" max="25" value="${escapeHtml(cfg.targetOrders || 10)}"></div>
            <div class="field"><label>Shares per ticker</label><input id="sbQuantity" class="input tnum" value="auto"><small>${escapeHtml(cfg.quantityResolved || 'Auto - risk-based sizing from configured limits')}</small></div>
            <div class="field"><label>Candidate source</label><select id="sbCandidateSource" class="input"><option>Fresh execution fill</option><option>Latest eligible tickets</option><option>Research candidates through execution fill</option><option>Ticker analysis seed</option><option>Earnings post-event candidates</option><option>Manual ticker seed</option></select></div>
            <div class="field"><label>Selection mode</label><select id="sbSelectionMode" class="input"><option value="live-first">live-first</option><option value="cache-first">cache-first</option><option value="latest-only">latest-only</option></select></div>
            <div class="field"><label>Max candidates</label><input id="sbMaxCandidates" class="input tnum" type="number" min="25" max="1000" step="25" value="${escapeHtml(cfg.maxCandidates || 500)}"></div>
            <div class="field"><label>Provider mode</label><select id="sbProviderMode" class="input"><option value="live">live</option><option value="cache-first">cache-first</option><option value="local-outputs-only">local-outputs-only</option></select></div>
          </div>
          <div class="toggle-grid">
            <label class="toggle-row"><span class="t-label">Exclude existing holdings</span><span class="switch"><input id="sbExcludeExisting" type="checkbox" ${cfg.excludeExistingHoldings !== false ? 'checked' : ''}><span class="track"></span></span></label>
            <label class="toggle-row"><span class="t-label">Require fresh news</span><span class="switch"><input id="sbRequireNews" type="checkbox" ${cfg.requireFreshNews !== false ? 'checked' : ''}><span class="track"></span></span></label>
            <label class="toggle-row"><span class="t-label">Require market/sector sentiment</span><span class="switch"><input id="sbRequireSentiment" type="checkbox" ${cfg.requireSentiment !== false ? 'checked' : ''}><span class="track"></span></span></label>
            <label class="toggle-row"><span class="t-label">Allow partial batch</span><span class="switch"><input id="sbAllowPartial" type="checkbox" ${cfg.allowPartialBatch !== false ? 'checked' : ''}><span class="track"></span></span></label>
          </div>
          <div class="sandbox-button-row">
            <button class="btn btn-dark" style="flex:1" id="sbPreviewBtn"><span class="ico" data-ico="eye"></span> Run Sandbox Preview</button>
            <button class="btn btn-primary disabled" style="flex:1" id="sbPlaceBtn" disabled title="Place-from-preview is unavailable until the dashboard bridge is supported"><span class="ico" data-ico="box"></span> Place Sandbox Batch</button>
          </div>
          <div class="match-msg no" id="sbBuyState" style="margin-top:8px;">Place is disabled until preview passes, target/partial policy is satisfied, and the confirmation phrase is typed.</div>
        </div>
      </div>
      <div class="card" style="margin-top:16px;"><div class="card-head"><h3>Buy Preview Results</h3></div><div class="card-body">${sandboxBuyPreviewPanel(s)}</div></div>
      <!-- SELL -->
      <div class="card" style="margin-top:16px;">
        <div class="card-head"><h3>Sandbox Sell</h3><span class="right">${badge('preview required','blue')}</span></div>
        <div class="card-body">
          <div class="tbl-wrap"><table class="tbl sell-table"><thead><tr><th></th><th>Ticker</th><th class="num">Qty</th><th class="num">Entry</th><th class="num">Last</th><th class="num">P/L</th><th class="num">Return</th></tr></thead><tbody>${sandboxSellRows(s)}</tbody></table></div>
          <div class="sandbox-config-grid sell-config">
            <div class="field"><label>Sell quantity</label><select id="sellQuantityMode" class="input"><option value="all">all</option><option value="fixed">fixed shares</option><option value="percent">percent</option></select></div>
            <div class="field"><label>Fixed shares</label><input id="sellFixedShares" class="input tnum" type="number" min="1" value="1"></div>
            <div class="field"><label>Percent</label><input id="sellPercent" class="input tnum" type="number" min="1" max="100" value="100"></div>
            <div class="field"><label>Limit source</label><select id="sellLimitSource" class="input"><option value="current-price">Current price</option><option value="bid">Bid</option><option value="last">Last</option><option value="manual">Manual limit</option></select></div>
            <div class="field"><label>Manual limit</label><input id="sellManualLimit" class="input tnum" type="number" min="0" step="0.01"></div>
          </div>
          <div class="toggle-grid">${toggle('Send email',true)}${toggle('Cancel after place',false)}</div>
          <div class="sandbox-button-row">
            <button class="btn btn-dark" style="flex:1" id="sellPreviewBtn"><span class="ico" data-ico="eye"></span> Run Sell Preview</button>
            <button class="btn btn-danger disabled" style="flex:1" id="sellPlaceBtn" disabled title="Run preview first"><span class="ico" data-ico="box"></span> Place Sandbox Sell</button>
          </div>
          <div class="match-msg no" id="sellState" style="margin-top:8px;">Sell place is disabled until a preview is run and confirmed.</div>
        </div>
      </div>
      ${s.sellPreview?.hasPreview ? `<div class="card" style="margin-top:16px;"><div class="card-head"><h3>Sell Preview Results</h3></div><div class="card-body">${sandboxSellPreviewPanel(s)}</div></div>` : ''}
    </div>
    ${sandboxSafetyPanel(s)}
  </div>`;
};

/* ---- LIVE ---- */
SCREENS.live = () => {
  const d = DATA.live;
  const ready = d.readiness.map(r=>`<div class="safety-row"><span class="k">${r.item}</span>${statusBadge(r.status)}</div>`).join('');
  return `
  <div class="page-head"><h2>Live Trading</h2><p>Visible for readiness review. All live placement is locked in this build.</p></div>
  <div class="banner lock"><span class="b-ico" data-ico="lock"></span>
    <div><strong>Live trading is locked in this build.</strong> Production place endpoint is disabled and live profiles cannot place orders. Dry-runs and readiness checks are available.</div></div>

  <div class="grid g-4">
    <div class="stat"><div class="label">live-canary-1</div><div class="value sm">${statusBadge('locked')}</div></div>
    <div class="stat"><div class="label">live-5</div><div class="value sm">${statusBadge('locked')}</div></div>
    <div class="stat"><div class="label">Production place endpoint</div><div class="value sm">${badge('Disabled','gray')}</div></div>
    <div class="stat stat-accent" style="border-left-color:var(--green)"><div class="label">Kill switch</div><div class="value sm">${badge('Enabled','green')}</div></div>
  </div>

  <div class="grid g-2" style="margin-top:16px; grid-template-columns: 1fr 1fr; align-items:start;">
    <div class="card"><div class="card-head"><h3>Actions</h3></div>
      <div class="card-body">
        <div style="display:flex;flex-direction:column;gap:9px;">
          <button class="btn" data-action-type="live_canary_dry_run"><span class="ico" data-ico="bolt"></span> Run Live Canary Dry Run</button>
          <button class="btn" data-action-type="run_profile_doctor"><span class="ico" data-ico="check"></span> Run Live Readiness Check</button>
          <button class="btn" id="liveProdPreviewBtn"><span class="ico" data-ico="eye"></span> Run Production Preview</button>
          <button class="btn" data-screen-link="reports"><span class="ico" data-ico="doc"></span> Open Reports</button>
          <div style="height:1px;background:var(--border);margin:6px 0;"></div>
          <button class="btn disabled locked" data-locked><span class="ico" data-ico="lock"></span> Place Live Canary</button>
          <button class="btn disabled locked" data-locked><span class="ico" data-ico="lock"></span> Place Live Batch</button>
        </div>
        <div class="banner lock" style="margin:14px 0 0;font-size:12px;"><span class="b-ico" data-ico="lock"></span><div>Manual confirmation workflow required before any live placement (not available in this build).</div></div>
      </div>
    </div>
    <div class="card"><div class="card-head"><h3>Readiness Checklist</h3></div>
      <div class="card-body">${ready}</div>
    </div>
  </div>`;
};

/* ---- PORTFOLIO ---- */
SCREENS.portfolio = () => {
  const p = DATA.portfolio;
  const positions = Array.isArray(p.positions) ? p.positions : [];
  return `
  <div class="page-head"><h2>Portfolio</h2><p>${escapeHtml(p.heading || 'Sandbox holdings and performance.')}</p></div>
  <div class="grid g-4">
    <div class="stat"><div class="label">Cost Basis</div><div class="value sm tnum">${p.costBasis}</div></div>
    <div class="stat"><div class="label">Current Value</div><div class="value sm tnum">${p.currentValue}</div></div>
    <div class="stat stat-accent" style="border-left-color:var(--green)"><div class="label">P / L</div><div class="value tnum">${p.pl}</div><div class="meta pos">${p.returnPct}</div></div>
    <div class="stat"><div class="label">Winners / Losers</div><div class="value tnum">${p.winners} / ${p.losers}</div></div>
  </div>

  <div style="display:flex;gap:9px;margin:16px 0;">
    <button class="btn" data-action-type="refresh_portfolio"><span class="ico" data-ico="refresh"></span> Refresh Portfolio</button>
    <button class="btn" data-mock="Learning report generation is not wired from this screen yet. Existing reports are available in Report Center."><span class="ico" data-ico="doc"></span> Generate Learning Report</button>
    <button class="btn" data-screen-link="sandbox"><span class="ico" data-ico="arrow"></span> Open Sell Workflow</button>
  </div>
  <div class="banner blue" style="font-size:12px;"><span class="b-ico" data-ico="info"></span><div>Selling happens in the gated Sandbox Trading workflow — no direct place from this screen.</div></div>

  <div class="card" id="portfolioPositionsPanel"><div class="card-head"><h3>Positions</h3><div class="right"><span class="muted" id="portfolioPositionsCount">${positions.length} positions</span></div></div>
    <div class="card-body">
      <div class="grid-toolbar">
        <input class="input" id="portfolioQuickFilter" placeholder="Filter positions..." autocomplete="off">
        <button class="btn btn-sm" id="portfolioAdvancedFilters"><span class="ico" data-ico="server"></span> Advanced Filters</button>
        <button class="btn btn-sm" id="portfolioClearFilters"><span class="ico" data-ico="refresh"></span> Clear Filters</button>
        <span class="muted" style="font-size:12px;">AG Grid Community · sortable positions</span>
      </div>
      <div id="portfolioGrid" class="ag-theme-quartz qavorel-ag research-grid"></div>
      <div id="portfolioGridFallback" class="grid-fallback tbl-wrap"></div>
    </div>
  </div>
  ${p.sandboxAvailable && p.source === 'finnhub_paper' ? `<div class="card" id="sandboxPortfolioPanel"><div class="card-head"><h3>Sandbox positions</h3><div class="right"><span class="muted">${(p.sandboxPositions || []).length} positions</span></div></div><div class="card-body"><p class="muted">Sandbox holdings remain available beside Finnhub paper positions.</p><div class="tbl-wrap"><table><thead><tr><th>Ticker</th><th>Qty</th><th>P/L</th></tr></thead><tbody>${(p.sandboxPositions || []).map(row => `<tr><td class="tick">${escapeHtml(row.ticker || '--')}</td><td>${escapeHtml(String(row.qty ?? '--'))}</td><td>${escapeHtml(row.pl || '$0.00')}</td></tr>`).join('') || '<tr><td colspan="3" class="muted">No sandbox positions found.</td></tr>'}</tbody></table></div></div></div>` : ''}`;
};

function portfolioDisplayMoney(value){
  if(value == null || value === '') return '--';
  const text = String(value);
  return text.trim().startsWith('$') ? text : '$' + text;
}
function portfolioNumeric(value){
  if(typeof value === 'number' && Number.isFinite(value)) return value;
  const cleaned = String(value == null ? '' : value).replace(/[^0-9.-]/g, '');
  const parsed = Number.parseFloat(cleaned);
  return Number.isFinite(parsed) ? parsed : 0;
}
function portfolioSentimentBadge(value){
  const text = value || 'Unknown';
  const normalized = String(text).toLowerCase();
  if(normalized.includes('support')) return badge(escapeHtml(text), 'green');
  if(normalized.includes('mixed') || normalized.includes('neutral')) return badge(escapeHtml(text), 'amber');
  if(normalized.includes('headwind') || normalized.includes('weak')) return badge(escapeHtml(text), 'red');
  return badge(escapeHtml(text), 'gray');
}
function portfolioStatusBadge(value){
  const text = value || 'Flat';
  const normalized = String(text).toLowerCase();
  if(normalized === 'winner') return badge('Winner', 'green');
  if(normalized === 'loser') return badge('Loser', 'red');
  return badge('Flat', 'gray');
}
function portfolioPositionRow(row){
  const ticker = String(row.ticker || '--');
  const p = DATA.portfolio || {};
  const pl = portfolioNumeric(row.pl);
  const ret = portfolioNumeric(row.ret);
  const sentiment = String(row.sentiment || 'Unknown');
  return {
    raw: row,
    ticker,
    company: row.company_name || row.company || '',
    qty: portfolioNumeric(row.qty),
    cost: portfolioNumeric(row.cost),
    last: portfolioNumeric(row.last),
    value: portfolioNumeric(row.value),
    pl,
    ret,
    qtyDisplay: row.qty ?? '--',
    costDisplay: portfolioDisplayMoney(row.cost),
    lastDisplay: portfolioDisplayMoney(row.last),
    valueDisplay: portfolioDisplayMoney(row.value),
    plDisplay: portfolioDisplayMoney(row.pl),
    retDisplay: row.ret || '--',
    sentiment,
    status: pl > 0 ? 'Winner' : pl < 0 ? 'Loser' : 'Flat',
    searchText: [ticker, row.company_name, row.company, row.qty, row.cost, row.last, row.value, row.pl, row.ret, sentiment, p.marketRegime]
      .join(' ')
      .toLowerCase(),
  };
}
function portfolioPositionRows(){
  const p = DATA.portfolio || {};
  return (Array.isArray(p.positions) ? p.positions : []).map(portfolioPositionRow);
}
function updatePortfolioPositionsCount(){
  const countNode = document.getElementById('portfolioPositionsCount');
  if(countNode){
    const total = portfolioGridRows.length;
    const visible = portfolioGridApi && typeof portfolioGridApi.getDisplayedRowCount === 'function'
      ? portfolioGridApi.getDisplayedRowCount()
      : total;
    countNode.textContent = visible === total ? `${total} positions` : `${visible} of ${total} positions`;
  }
}
function buildPortfolioFallbackTable(rows){
  const body = rows.length ? rows.map(row => `
    <tr>
      <td class="tick">${escapeHtml(row.ticker)}</td>
      <td class="num tnum">${escapeHtml(row.qtyDisplay)}</td>
      <td class="num tnum">${escapeHtml(row.costDisplay)}</td>
      <td class="num tnum">${escapeHtml(row.lastDisplay)}</td>
      <td class="num tnum">${escapeHtml(row.valueDisplay)}</td>
      <td class="num tnum ${pctClass(row.pl)}">${escapeHtml(row.plDisplay)}</td>
      <td class="num tnum ${pctClass(row.ret)}">${escapeHtml(row.retDisplay)}</td>
      <td>${portfolioSentimentBadge(row.sentiment)}</td>
      <td>${portfolioStatusBadge(row.status)}</td>
    </tr>
  `).join('') : `<tr><td colspan="9" class="muted">No positions match the current filters.</td></tr>`;
  return `<table class="tbl">
    <thead><tr><th>Ticker</th><th class="num">Qty</th><th class="num">Cost</th><th class="num">Last</th><th class="num">Value</th><th class="num">P/L</th><th class="num">Return</th><th>Sentiment</th><th>Status</th></tr></thead>
    <tbody>${body}</tbody>
  </table>`;
}
function filteredPortfolioRows(){
  const quick = String(document.getElementById('portfolioQuickFilter')?.value || '').trim().toLowerCase();
  return quick ? portfolioGridRows.filter(row => row.searchText.includes(quick)) : portfolioGridRows;
}
function renderPortfolioGrid({advancedFilters=false} = {}){
  const gridEl = document.getElementById('portfolioGrid');
  if(!gridEl) return;
  const fallback = document.getElementById('portfolioGridFallback');
  const rows = portfolioGridRows;
  if(portfolioGridApi && typeof portfolioGridApi.destroy === 'function'){
    portfolioGridApi.destroy();
    portfolioGridApi = null;
  }
  gridEl.innerHTML = '';
  gridEl.style.display = 'block';
  if(fallback) fallback.style.display = 'none';
  if(!window.agGrid || typeof window.agGrid.createGrid !== 'function'){
    gridEl.style.display = 'none';
    if(fallback){
      fallback.style.display = 'block';
      fallback.innerHTML = buildPortfolioFallbackTable(filteredPortfolioRows());
    }
    updatePortfolioPositionsCount();
    return;
  }
  const gridOptions = {
    rowData: rows,
    columnDefs: [
      {field:'ticker', headerName:'Ticker', pinned:'left', width:132, minWidth:132, filter:'agTextColumnFilter', cellRenderer:p => `<span class="tick">${escapeHtml(p.value || '--')}</span>`},
      {field:'qty', headerName:'Qty', type:'numericColumn', width:110, filter:'agNumberColumnFilter', valueFormatter:p => p.data.qtyDisplay},
      {field:'cost', headerName:'Cost', type:'numericColumn', width:130, filter:'agNumberColumnFilter', valueFormatter:p => p.data.costDisplay},
      {field:'last', headerName:'Last', type:'numericColumn', width:130, filter:'agNumberColumnFilter', valueFormatter:p => p.data.lastDisplay},
      {field:'value', headerName:'Value', type:'numericColumn', width:140, filter:'agNumberColumnFilter', valueFormatter:p => p.data.valueDisplay},
      {field:'pl', headerName:'P/L', type:'numericColumn', width:130, filter:'agNumberColumnFilter', valueFormatter:p => p.data.plDisplay, cellClass:p => pctClass(p.value)},
      {field:'ret', headerName:'Return', type:'numericColumn', width:130, filter:'agNumberColumnFilter', valueFormatter:p => p.data.retDisplay, cellClass:p => pctClass(p.value)},
      {field:'sentiment', headerName:'Sentiment', filter:'agTextColumnFilter', minWidth:160, cellRenderer:p => portfolioSentimentBadge(p.value)},
      {field:'status', headerName:'Status', filter:'agTextColumnFilter', minWidth:130, cellRenderer:p => portfolioStatusBadge(p.value)}
    ],
    defaultColDef: {
      sortable: true,
      resizable: true,
      filter: true,
      floatingFilter: advancedFilters,
      minWidth: 110,
      flex: 1
    },
    rowHeight: 58,
    headerHeight: 42,
    floatingFiltersHeight: 38,
    animateRows: false,
    suppressCellFocus: true,
    domLayout: 'normal',
    onFilterChanged: updatePortfolioPositionsCount,
    onModelUpdated: updatePortfolioPositionsCount
  };
  portfolioGridApi = window.agGrid.createGrid(gridEl, gridOptions);
  const quick = document.getElementById('portfolioQuickFilter');
  if(quick && quick.value){ portfolioGridApi.setGridOption('quickFilterText', quick.value); }
  updatePortfolioPositionsCount();
}
function mountPortfolioGrid(){
  portfolioGridRows = portfolioPositionRows();
  renderPortfolioGrid({advancedFilters:false});
  const quick = document.getElementById('portfolioQuickFilter');
  const clear = document.getElementById('portfolioClearFilters');
  const advanced = document.getElementById('portfolioAdvancedFilters');
  const fallback = document.getElementById('portfolioGridFallback');
  if(quick){
    quick.addEventListener('input', ()=>{
      if(portfolioGridApi){
        portfolioGridApi.setGridOption('quickFilterText', quick.value);
        requestAnimationFrame(updatePortfolioPositionsCount);
      }
      if(!portfolioGridApi && fallback){
        fallback.innerHTML = buildPortfolioFallbackTable(filteredPortfolioRows());
        updatePortfolioPositionsCount();
      }
    });
  }
  if(advanced){
    advanced.addEventListener('click', ()=>{
      advanced.classList.toggle('active');
      renderPortfolioGrid({advancedFilters: advanced.classList.contains('active')});
    });
  }
  if(clear){
    clear.addEventListener('click', ()=>{
      if(quick) quick.value = '';
      if(portfolioGridApi && typeof portfolioGridApi.setFilterModel === 'function') portfolioGridApi.setFilterModel(null);
      renderPortfolioGrid({advancedFilters: advanced?.classList.contains('active')});
    });
  }
}

/* ---- EARNINGS ---- */
function earningsControlValue(e, key, fallback){
  return (e.controlDefaults && e.controlDefaults[key] !== undefined) ? e.controlDefaults[key] : fallback;
}
function earningsSummaryCards(e){
  const cards = e.summaryCards || [
    {key:'events', label:'Events Found', value:e.event_count ?? e.events ?? 0, meta:'Calendar events for selected date'},
    {key:'candidates', label:'Candidates Considered', value:e.candidate_count ?? e.candidates ?? 0, meta:'Deduped tickers scanned'},
    {key:'liquidity', label:'Liquidity Passed', value:e.liquidity_passed_count ?? e.liquidityPassed ?? 0, meta:'Quote and liquidity checks'},
    {key:'setup', label:'Setup Plans Generated', value:e.setup_plan_count ?? e.setupPlans ?? 0, meta:'Complete entry / target / stop / R/R'},
    {key:'analysis', label:'Analysis Only', value:e.analysis_only_count ?? 0, meta:'Event-risk or incomplete setup'},
    {key:'post', label:'Post-Event Watch', value:e.post_event_watch_count ?? 0, meta:'Reaction candidates'},
    {key:'preview', label:'Sandbox Preview Possible', value:e.sandbox_preview_possible_count ?? e.sandboxEligible ?? 0, meta:'Preview only via Execution Fill'},
    {key:'blocked', label:'Blocked', value:e.blocked_count ?? 0, meta:'Grouped skipped names'},
    {key:'live', label:'Live Orders', value:e.live_orders_count ?? e.liveOrders ?? 0, meta:'Live trading locked'},
  ];
  return cards.map(card=>`
    <button class="stat compact earnings-stat" data-earnings-filter="${escapeHtml(card.filter || card.key || 'all')}">
      <div class="label">${escapeHtml(card.label)}</div>
      <div class="value tnum">${escapeHtml(card.value ?? 0)}</div>
      <div class="meta">${escapeHtml(card.meta || '')}</div>
    </button>
  `).join('');
}
function earningsMarketContext(e){
  const market = e.market_context || {};
  const sector = e.sector_context || {};
  const represented = (sector.represented_sectors || []).join(', ') || 'Unknown';
  return `
    <div class="earnings-context">
      <div><span>Market Regime</span><strong>${escapeHtml(market.market_regime || 'Unknown')}</strong></div>
      <div><span>SPY Change</span><strong>${escapeHtml(signedPct(market.spy_change))}</strong></div>
      <div><span>VIX</span><strong>${escapeHtml(market.vix_status || '--')}</strong></div>
      <div><span>Strongest Sector</span><strong>${escapeHtml(sector.strongest_sector || 'Unknown')}</strong></div>
      <div><span>Weakest Sector</span><strong>${escapeHtml(sector.weakest_sector || 'Unknown')}</strong></div>
      <div><span>Earnings Sectors</span><strong>${escapeHtml(represented)}</strong></div>
    </div>
  `;
}
function earningsCandidateRows(rows, type){
  if(!rows || !rows.length){
    return `<tr><td colspan="${type==='post'?10:11}" class="muted">${escapeHtml(earningsEmptyRowMessage(type))}</td></tr>`;
  }
  return rows.map((r, idx)=>{
    const detail = `<button class="link-btn tick" data-earnings-detail="${type}:${idx}">${escapeHtml(r.ticker || '--')}</button><div class="muted tiny">${escapeHtml(r.company_name || '')}</div>`;
    const buttons = earningsCandidateButtons(r);
    if(type === 'post'){
      return `<tr><td>${detail}</td><td>${escapeHtml(r.event_reaction_label || 'Reaction unavailable')}</td><td class="num tnum">${escapeHtml(signedPct(r.price_change_pct))}</td><td class="num tnum">${escapeHtml(signedPct(r.gap_pct))}</td><td>${escapeHtml(r.detail?.reaction?.volume_reaction || '--')}</td><td>${escapeHtml(r.news_label || '--')}</td><td>${escapeHtml(r.setup_status || '--')}</td><td>${escapeHtml(r.final_action || '--')}</td><td>${escapeHtml(r.next_step || '--')}</td><td class="action-cell">${buttons}</td></tr>`;
    }
    return `<tr><td>${detail}</td><td>${escapeHtml(r.report_session || '--')}<div class="muted tiny">${escapeHtml(r.event_phase || '--')}</div></td><td class="num tnum">${escapeHtml(money(r.current_price))}<div class="muted tiny">${escapeHtml(signedPct(r.price_change_pct))}</div></td><td>${badge(escapeHtml(r.liquidity_status || 'Unknown'), String(r.liquidity_status || '').toLowerCase().includes('pass')?'green':'amber')}</td><td>${escapeHtml(r.setup_status || '--')}</td><td>${escapeHtml(r.detail?.setup?.entry || '--')}<div class="muted tiny">T1 ${escapeHtml(r.detail?.setup?.target_1 || '--')} · Stop ${escapeHtml(r.detail?.setup?.stop || '--')}</div></td><td class="num tnum">${escapeHtml(r.detail?.setup?.reward_risk || '--')}</td><td>${escapeHtml(r.news_label || '--')}</td><td>${escapeHtml(r.market_regime || 'Unknown')}<div class="muted tiny">${escapeHtml(r.sector_regime || 'Unknown')}</div></td><td>${escapeHtml(r.final_action || '--')}<div class="muted tiny">${escapeHtml(r.next_step || '--')}</div></td><td class="action-cell">${buttons}</td></tr>`;
  }).join('');
}
function earningsCandidateButtons(r){
  const ticker = encodeURIComponent(r.ticker || '');
  const tickerHref = `../analysis/ticker/${ticker}/latest_ticker_analysis.html`;
  const previewDisabled = r.sandbox_preview_possible ? '' : ' disabled title="Disabled until event risk clears and setup plan is complete."';
  return `<div class="row-actions earnings-row-actions" aria-label="Earnings row actions">
    <button class="btn btn-sm action-icon-btn" data-action-type="analyze_ticker" data-ticker="${escapeHtml(r.ticker || '')}" title="Run ticker analysis" aria-label="Run ticker analysis for ${escapeHtml(r.ticker || 'ticker')}"><span class="ico" data-ico="bolt"></span></button>
    <a class="btn btn-sm action-icon-btn" href="${tickerHref}" title="Open latest report" aria-label="Open latest report for ${escapeHtml(r.ticker || 'ticker')}"><span class="ico" data-ico="doc"></span></a>
    <button class="btn btn-sm action-icon-btn" data-action-type="post_event_earnings_recheck" title="Post-event recheck" aria-label="Post-event recheck"><span class="ico" data-ico="refresh"></span></button>
    <button class="btn btn-sm action-icon-btn" data-action-type="sandbox_preview"${previewDisabled} aria-label="Run sandbox preview"><span class="ico" data-ico="eye"></span></button>
  </div>`;
}
function earningsEmptyRowMessage(type){
  if(type === 'post'){
    return 'No post-earnings reaction candidates for the selected results date yet. Pick a past/today earnings date or run Post-Event Recheck after the report is released.';
  }
  if(type === 'setup'){
    return 'No setup candidates for the selected results date. Complete setup geometry, fresh quote/news, and event-risk clearance are required.';
  }
  return 'No analysis-only candidates in this result set.';
}
function earningsBlockedGroups(groups){
  return (groups || []).map(group=>`
    <div class="blocked-group">
      <div><strong>${escapeHtml(group.reason || 'Blocked')}</strong><span>${escapeHtml(group.count || 0)} names</span></div>
      <p>${escapeHtml((group.examples || []).join(', ') || 'No examples recorded.')}</p>
    </div>
  `).join('') || '<div class="muted">No blocked candidate detail.</div>';
}
function earningsActionNeeded(rows){
  return (rows || []).map(row=>`
    <div class="action-row compact-action">
      <div class="severity warning"></div>
      <div class="action-copy"><strong>${escapeHtml(row.title || 'Action needed')}</strong><span>${escapeHtml(row.why || '')}</span></div>
      <div class="action-controls">${actionButton(row.action_type || 'analyze_earnings_date', row.action_label || 'Analyze', true)}</div>
    </div>
  `).join('');
}
function earningsCompactEmpty(e){
  if((e.setup_candidates || []).length) return '';
  const analysis = (e.analysis_only_candidates || [])[0];
  const ticker = analysis?.ticker || '--';
  const why = [
    `${e.liquidity_passed_count ?? e.liquidityPassed ?? 0} candidate(s) passed liquidity`,
    `${e.setup_plan_count ?? e.setupPlans ?? 0} setup plans generated`,
    e.no_hold_through ? 'no-hold-through rule active' : 'no-hold-through override active',
    analysis ? `news: ${analysis.news_label || 'needs check'} for ${ticker}` : 'no analysis-only rows available'
  ];
  return `<div class="earnings-empty">
    <strong>No eligible setup candidates for this date.</strong>
    <span>Why: ${escapeHtml(why.join(' · '))}</span>
    <div class="row-actions">
      <button class="btn btn-sm" data-action-type="post_event_earnings_recheck"><span class="ico" data-ico="refresh"></span> Post-Event Recheck</button>
      <button class="btn btn-sm" data-earnings-filter="analysis"><span class="ico" data-ico="eye"></span> Open Analysis Only</button>
      ${ticker !== '--' ? `<button class="btn btn-sm" data-action-type="analyze_ticker" data-ticker="${escapeHtml(ticker)}"><span class="ico" data-ico="bolt"></span> Run Ticker Analysis for ${escapeHtml(ticker)}</button>` : ''}
    </div>
  </div>`;
}
function earningsResultContext(e, selectedDate, selectedSession, selectedSource, riskMode){
  const generated = e.generated_at || DATA.generated_at || '--';
  return `<div class="result-context">
    <strong>Showing earnings results for ${escapeHtml(selectedDate || '--')}</strong>
    <span>Session: ${escapeHtml(selectedSession || 'all')} · Source: ${escapeHtml(selectedSource || 'nasdaq')} · Risk: ${escapeHtml(riskMode || 'conservative')} · Generated: ${escapeHtml(generated)}</span>
  </div>`;
}
SCREENS.earnings = () => {
  const e = DATA.earnings || {};
  const defaults = e.controlDefaults || {};
  const selectedDate = earningsControlValue(e, 'date', e.selected_date || e.targetDate || 'tomorrow');
  const selectedSession = earningsControlValue(e, 'session', e.selected_session || 'all');
  const selectedSource = earningsControlValue(e, 'source', e.selected_source || 'nasdaq');
  const riskMode = earningsControlValue(e, 'risk_mode', e.risk_mode || 'conservative');
  const minPrice = earningsControlValue(e, 'min_price', 5);
  const minDollarVolume = earningsControlValue(e, 'min_dollar_volume', 10000000);
  const noHold = defaults.no_hold_through_event !== false && e.no_hold_through !== false;
  const includeUnknown = defaults.include_unknown_time !== false;
  return `
  <div class="page-head"><h2>Earnings Analysis</h2><p>Pick a date, analyze earnings tickers, and separate setup candidates from event-risk and blocked names.</p></div>

  <div class="card earnings-controls"><div class="card-body">
    <div class="earnings-control-grid">
      <label>Date <input id="earningsDate" type="date" value="${escapeHtml(/^\d{4}-\d{2}-\d{2}$/.test(String(selectedDate)) ? selectedDate : '')}" data-relative-date="${escapeHtml(selectedDate)}"></label>
      <label>Session <select id="earningsSession"><option value="all">All</option><option value="premarket">Premarket</option><option value="afterhours">Afterhours</option><option value="unknown">Unknown</option></select></label>
      <label>Risk mode <select id="earningsRisk"><option value="conservative">Conservative</option><option value="normal">Normal</option><option value="aggressive">Aggressive</option></select></label>
      <label>Source <select id="earningsSource"><option value="nasdaq">Nasdaq</option><option value="fmp">FMP</option><option value="local-cache">Local cache</option><option value="auto">Auto</option></select></label>
      <label>Minimum price <input id="earningsMinPrice" type="number" min="0.5" max="5000" step="0.5" value="${escapeHtml(minPrice)}"></label>
      <label>Minimum dollar volume <input id="earningsMinDollarVolume" type="number" min="0" step="1000000" value="${escapeHtml(minDollarVolume)}"></label>
    </div>
    <div class="earnings-chip-row">
      <button class="chip-btn" data-earnings-quick="today">Today</button>
      <button class="chip-btn" data-earnings-quick="tomorrow">Tomorrow</button>
      <button class="chip-btn" data-earnings-quick="next-trading-day">Next Trading Day</button>
      <button class="chip-btn" data-earnings-quick="next-7-days">Next 7 Days</button>
      <label class="toggle-inline"><input id="earningsIncludeUnknown" type="checkbox" ${includeUnknown ? 'checked' : ''}> Include unknown time</label>
      <label class="toggle-inline"><input id="earningsNoHold" type="checkbox" ${noHold ? 'checked' : ''}> No-hold-through</label>
    </div>
    <div class="earnings-actions">
      <button class="btn btn-primary" data-action-type="analyze_earnings_date"${ACTIONS_ENABLED ? '' : ' disabled title="Action server disabled."'}><span class="ico" data-ico="refresh"></span> Analyze Earnings</button>
      <button class="btn" data-action-type="post_event_earnings_recheck"${ACTIONS_ENABLED ? '' : ' disabled title="Action server disabled."'}><span class="ico" data-ico="refresh"></span> Post-Event Recheck</button>
      <button class="btn" data-action-type="post_event_earnings_recheck"${ACTIONS_ENABLED ? '' : ' disabled title="Action server disabled."'}><span class="ico" data-ico="refresh"></span> Refresh News</button>
      <a class="btn" href="../data/earnings_calendar/latest_earnings_candidates.html"><span class="ico" data-ico="doc"></span> Open Latest Earnings Report</a>
    </div>
    <div class="safety-strip">${badge(`No Hold Through Earnings: ${noHold ? 'ON' : 'OFF'}`, noHold ? 'amber' : 'blue')}<span>Qavorel does not hold through unconfirmed earnings events by default. Pre-event names stay analysis-only unless explicitly overridden and revalidated.</span></div>
  </div></div>

  ${earningsMarketContext(e)}
  ${earningsResultContext(e, selectedDate, selectedSession, selectedSource, riskMode)}
  <div class="grid earnings-summary-grid">${earningsSummaryCards(e)}</div>
  ${(e.warnings || []).length ? `<div class="banner amber" style="margin-top:16px;"><span class="b-ico" data-ico="warn"></span><div>${escapeHtml(e.warnings[0])}</div></div>` : ''}
  ${earningsCompactEmpty(e)}

  <div class="grid g-2 earnings-main-grid">
    <div class="card"><div class="card-head"><h3>Action Needed</h3></div><div class="card-body tight">${earningsActionNeeded(e.action_needed)}</div></div>
    <div class="card"><div class="card-head"><h3>Source Confidence</h3></div><div class="card-body">
      <div class="kv compact-kv">
        <span class="k">Calendar</span><span class="v">${escapeHtml(e.selected_source || selectedSource)}</span>
        <span class="k">Freshness</span><span class="v">${escapeHtml(e.freshness || 'unknown')}</span>
        <span class="k">Safety</span><span class="v">No broker place from Earnings page · live orders 0</span>
      </div>
    </div></div>
  </div>

  <div class="earnings-tabs">
    <section class="card" data-earnings-section="setup"><div class="card-head"><h3>Setup Candidates</h3><span class="sub">Results date: ${escapeHtml(selectedDate)}</span></div>
      <div class="card-body tight"><div class="tbl-wrap"><table class="tbl earnings-table"><thead><tr><th>Ticker / Company</th><th>Report / Phase</th><th>Price / Move</th><th>Liquidity</th><th>Setup Action</th><th>Entry / Target / Stop</th><th>R/R</th><th>News</th><th>Market / Sector</th><th>Final Action</th><th>Next Step</th></tr></thead><tbody>${earningsCandidateRows(e.setup_candidates || [], 'setup')}</tbody></table></div></div>
    </section>
    <section class="card" data-earnings-section="analysis"><div class="card-head"><h3>Analysis Only - Event Risk</h3><span class="sub">Results date: ${escapeHtml(selectedDate)}</span></div>
      <div class="card-body tight"><div class="tbl-wrap"><table class="tbl earnings-table"><thead><tr><th>Ticker / Company</th><th>Report / Phase</th><th>Price / Move</th><th>Liquidity</th><th>Setup Status</th><th>Entry / Target / Stop</th><th>R/R</th><th>News</th><th>Market / Sector</th><th>Reason / Action</th><th>Action</th></tr></thead><tbody>${earningsCandidateRows(e.analysis_only_candidates || [], 'analysis')}</tbody></table></div></div>
    </section>
    <section class="card" data-earnings-section="post"><div class="card-head"><h3>Post-Earnings Reaction Watch</h3><span class="sub">Results date: ${escapeHtml(selectedDate)}</span></div>
      <div class="card-body tight"><div class="tbl-wrap"><table class="tbl earnings-table"><thead><tr><th>Ticker / Company</th><th>Event Result</th><th>Price Reaction</th><th>Gap</th><th>Volume</th><th>News Reaction</th><th>Setup Rebuild</th><th>Final Action</th><th>Next Step</th><th>Action</th></tr></thead><tbody>${earningsCandidateRows(e.post_event_watch_candidates || [], 'post')}</tbody></table></div></div>
    </section>
    <section class="card" data-earnings-section="blocked"><div class="card-head"><h3>Blocked / Skipped</h3></div><div class="card-body blocked-grid">${earningsBlockedGroups(e.blocked_groups || [])}</div></section>
  </div>

  <aside id="earningsDrawer" class="candidate-drawer earnings-drawer" style="display:none"></aside>

  <div class="row-actions report-actions" style="margin-top:16px;">
    <a class="btn btn-sm" href="../data/earnings_calendar/latest_earnings_setup_diagnostics.html"><span class="ico" data-ico="doc"></span> Open Setup Diagnostics</a>
    <a class="btn btn-sm" href="../data/earnings_calendar/latest_earnings_email_quality.html"><span class="ico" data-ico="doc"></span> Open Source Confidence</a>
    <button class="btn btn-sm" data-screen-link="execution"><span class="ico" data-ico="arrow"></span> Open Execution Fill</button>
  </div>`;
};

function openEarningsDrawer(group, idx){
  const e = DATA.earnings || {};
  const source = group === 'setup' ? e.setup_candidates : group === 'post' ? e.post_event_watch_candidates : e.analysis_only_candidates;
  const row = (source || [])[Number(idx)];
  if(!row) return;
  const detail = row.detail || {};
  const drawer = document.getElementById('earningsDrawer');
  if(!drawer) return;
  drawer.style.display = 'block';
  drawer.innerHTML = `
    <div class="drawer-head"><div><h3>${escapeHtml(row.ticker || '--')} Earnings Detail</h3><p>${escapeHtml(row.company_name || '')}</p></div><button class="icon-btn" id="closeEarningsDrawer" aria-label="Close">×</button></div>
    <div class="drawer-grid">
      ${drawerSection('Event Details', Object.entries(detail.event || {}))}
      ${drawerSection('Quote / Liquidity', Object.entries(detail.quote || {}))}
      ${drawerSection('News / Catalyst', Object.entries(detail.news || {}))}
      ${drawerSection('Post-Event Reaction', Object.entries(detail.reaction || {}))}
      ${drawerSection('Setup Plan', Object.entries(detail.setup || {}))}
      ${drawerSection('Market / Sector Sentiment', Object.entries(detail.sentiment || {}))}
      ${drawerSection('Final Action', [['Action', row.final_action], ['Reason', row.reason], ['Next check', row.next_step]])}
      ${drawerSection('Safety', Object.entries(detail.safety || {}))}
    </div>
    <details class="raw-evidence"><summary>Raw Evidence</summary><pre>${escapeHtml(JSON.stringify(row, null, 2))}</pre></details>`;
  drawer.querySelector('#closeEarningsDrawer')?.addEventListener('click', ()=>{ drawer.style.display = 'none'; });
  drawer.scrollIntoView({behavior:'smooth', block:'nearest'});
}

/* ---- SENTIMENT ---- */
SCREENS.sentiment = () => {
  const s = DATA.sentiment;
  const scores = s.sectorScores.map(x=>{
    const cls = x.trend==='up'?'score-pos':x.trend==='down'?'score-neg':'score-flat';
    return `<tr><td>${x.sector}</td><td class="num ${cls} tnum">${x.score}</td><td>${x.trend==='up'?badge('Up','green'):x.trend==='down'?badge('Down','red'):badge('Flat','gray')}</td></tr>`;
  }).join('');
  return `
  <div class="page-head"><h2>Sentiment</h2><p>Market regime, breadth and sector scores feeding candidate context.</p></div>
  <div class="grid g-4">
    <div class="stat stat-accent"><div class="label">Market Regime</div><div class="value sm">${s.marketRegime}</div></div>
    <div class="stat"><div class="label">Market Score</div><div class="value tnum score-pos">${s.marketScore}</div></div>
    <div class="stat"><div class="label">VIX</div><div class="value sm">${s.vix}</div></div>
    <div class="stat"><div class="label">Sector Breadth</div><div class="value sm">${s.sectorBreadth}</div></div>
  </div>

  <div class="grid g-2" style="margin-top:16px; grid-template-columns: 1fr 1fr;">
    <div class="card"><div class="card-head"><h3>Strong Sectors</h3></div><div class="card-body"><div class="chips">${s.strongSectors.map(x=>`<span class="chip green">${x}</span>`).join('')}</div></div></div>
    <div class="card"><div class="card-head"><h3>Weak Sectors</h3></div><div class="card-body"><div class="chips">${s.weakSectors.map(x=>`<span class="chip red">${x}</span>`).join('')}</div></div></div>
  </div>

  <div class="grid g-2" style="margin-top:16px; grid-template-columns: 1fr 1.2fr; align-items:start;">
    <div class="card"><div class="card-head"><h3>Sector Score Table</h3></div>
      <div class="card-body tight"><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Sector</th><th class="num">Score</th><th>Trend</th></tr></thead><tbody>${scores}</tbody></table></div></div>
    </div>
    <div class="card"><div class="card-head"><h3>Candidate Impact</h3></div>
      <div class="card-body"><p style="margin:0 0 12px;">${s.candidateImpact}</p>
      <div class="placeholder" style="min-height:150px;"><span class="ico ph-ico" data-ico="pulse"></span>Sentiment heatmap<small>Apache ECharts render here in a later phase</small></div></div>
    </div>
  </div>`;
};

/* ---- PROVIDERS ---- */
SCREENS.providers = () => {
  const rows = DATA.providers.map(p=>`<tr><td style="font-weight:600">${p.name}</td><td>${statusBadge(p.status)}</td><td class="muted">${p.note}</td></tr>`).join('');
  return `
  <div class="page-head"><h2>Provider Health</h2><p>Data and broker connectivity. No secrets are displayed.</p></div>
  <div class="card broker-connections" id="brokerConnections"><div class="card-head"><h3>Broker Connections</h3><span class="right muted" style="font-size:12px;">OAuth repair is server-side</span></div>
    <div class="card-body"><div class="broker-grid">${etradeConnectionCards()}</div></div>
  </div>
  <div class="banner amber" style="margin-top:16px;"><span class="b-ico" data-ico="warn"></span><div><strong>Provider checks may need review.</strong> Market/news/cache warnings are shown below. Live trading is locked.</div></div>
  <div class="card"><div class="card-head"><h3>Providers</h3><span class="right muted" style="font-size:12px;">credentials hidden</span></div>
    <div class="card-body tight"><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Provider</th><th>Status</th><th>Detail</th></tr></thead><tbody>${rows}</tbody></table></div></div>
  </div>`;
};

/* ---- REPORTS ---- */
SCREENS.reports = () => {
  const rows = DATA.reports.map(r=>`<tr><td style="font-weight:600">${r.name}</td><td>${badge(r.type,'gray')}</td><td class="muted">${r.updated}</td><td>${r.quality==='ok'?badge('OK','green'):badge('Warning','amber')}</td><td><a class="btn btn-sm" href="${r.href}"><span class="ico" data-ico="doc"></span> Open</a></td></tr>`).join('');
  return `
  <div class="page-head"><h2>Report Center</h2><p>Latest generated reports. Links are relative — no absolute paths exposed.</p></div>
  <div class="card"><div class="card-head"><h3>Reports</h3><span class="right muted" style="font-size:12px;">${DATA.reports.length} reports</span></div>
    <div class="card-body tight"><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Report</th><th>Type</th><th>Updated</th><th>Quality</th><th></th></tr></thead><tbody>${rows}</tbody></table></div></div>
  </div>`;
};

/* ---- ACTION LOG ---- */
SCREENS.actionlog = () => {
  const rows = DATA.actionLog.map(a=>`<tr><td class="mono muted tnum">${a.time}</td><td style="font-weight:600">${a.action}</td><td>${statusBadge(a.status)}</td><td class="muted">${a.profile}</td><td>${a.brokerPreview==='—'?'<span class="muted">—</span>':badge(a.brokerPreview,'blue')}</td><td>${a.brokerPlace==='—'?'<span class="muted">—</span>':badge(a.brokerPlace,'red')}</td><td>${badge(a.productionEndpoint,'gray')}</td><td class="num tnum">${a.liveOrders}</td><td class="muted">${a.output}</td></tr>`).join('');
  return `
  <div class="page-head"><h2>Action Log</h2><p>Audit of dashboard actions, with broker and production-endpoint accounting.</p></div>
  <div class="card"><div class="card-head"><h3>Recent Actions</h3></div>
    <div class="card-body tight"><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Time</th><th>Action</th><th>Status</th><th>Profile</th><th>Broker Preview</th><th>Broker Place</th><th>Prod Endpoint</th><th class="num">Live Orders</th><th>Output</th></tr></thead><tbody>${rows}</tbody></table></div></div>
  </div>`;
};

/* ---------- Small builders ---------- */
function toggle(label, on){ return `<label class="toggle-row"><span class="t-label">${label}</span><span class="switch"><input type="checkbox" ${on?'checked':''}><span class="track"></span></span></label>`; }
function futureNote(text){ return `<div class="future-note"><strong>Later phase:</strong> ${text}${ACTIONS_ENABLED ? '' : ' Dashboard is monitor-only until restarted with --dashboard-actions-enabled.'}</div>`; }

function buildResearchFallbackTable(rows){
  const body = rows.map(r=>`
    <tr>
      <td class="tick">${r.ticker}</td>
      <td>${escapeHtml(r.companyName)}<br><span class="muted">${escapeHtml(r.sector)}</span></td>
      <td>${escapeHtml(r.trendView)}</td>
      <td>${escapeHtml(r.researchAction)}</td>
      <td>${escapeHtml(r.executionReadiness)}</td>
      <td>${escapeHtml(r.priceEntry)}</td>
      <td>${escapeHtml(r.rrDisplay)}</td>
      <td>${escapeHtml(r.marketSector)}</td>
      <td>${escapeHtml(r.newsLabel)}</td>
      <td>${escapeHtml(r.freshnessLabel)}</td>
      <td>${escapeHtml(r.source)}</td>
      <td>${escapeHtml(r.nextStep)}</td>
    </tr>`).join('');
  return `<table class="tbl">
    <thead><tr><th>Ticker</th><th>Company / Sector</th><th>Trend View</th><th>Research Action</th><th>Execution Readiness</th><th>Price / Entry</th><th>R/R</th><th>Market / Sector</th><th>News</th><th>Freshness</th><th>Why Selected</th><th>Next Step</th></tr></thead>
    <tbody>${body}</tbody>
  </table>`;
}

function filteredResearchRows(){
  return researchGridRows;
}

function renderResearchGrid({advancedFilters=false} = {}){
  const gridEl = document.getElementById('researchGrid');
  if(!gridEl) return;
  const fallback = document.getElementById('researchGridFallback');
  const rows = filteredResearchRows();
  gridEl.innerHTML = '';
  if(!window.agGrid || typeof window.agGrid.createGrid !== 'function'){
    gridEl.style.display = 'none';
    fallback.style.display = 'block';
    fallback.innerHTML = buildResearchFallbackTable(rows);
    return;
  }
  const freshnessComparator = (a, b) => freshnessScoreValue(a) - freshnessScoreValue(b);
  const gridOptions = {
    rowData: rows,
    columnDefs: [
      {field:'ticker', headerName:'Ticker', pinned:'left', width:156, minWidth:156, filter:'agTextColumnFilter', cellRenderer:p => tickerCell(p.data)},
      {field:'companySector', headerName:'Company / Sector', filter:'agTextColumnFilter', minWidth:210, cellRenderer:p => twoLineCell(p.data.companyName, p.data.sector)},
      {field:'trendView', headerName:'Trend View', filter:'agTextColumnFilter', width:150},
      {field:'researchAction', headerName:'Research Action', filter:'agTextColumnFilter', minWidth:170, cellRenderer:p => actionBadge(p.value)},
      {field:'executionReadiness', headerName:'Execution Readiness', filter:'agTextColumnFilter', minWidth:190, cellRenderer:p => readinessDecisionBadge(p.value)},
      {field:'priceEntry', headerName:'Price / Entry', filter:'agTextColumnFilter', minWidth:170},
      {field:'rrDisplay', headerName:'R/R', filter:'agTextColumnFilter', width:160, minWidth:150, tooltipField:'rrBasis'},
      {field:'marketSector', headerName:'Market / Sector', filter:'agTextColumnFilter', minWidth:180, cellRenderer:p => sentimentCell(p.value)},
      {field:'newsLabel', headerName:'News', filter:'agTextColumnFilter', width:130, cellRenderer:p => newsBadge(p.value)},
      {field:'freshnessLabel', headerName:'Freshness', filter:'agTextColumnFilter', comparator:freshnessComparator, minWidth:160, tooltipValueGetter:p => `Quote: ${p.data.quote}; News: ${p.data.news}; OHLCV: ${p.data.ohlcv}`},
      {field:'source', headerName:'Why Selected', filter:'agTextColumnFilter', minWidth:185},
      {field:'nextStep', headerName:'Next Step', filter:'agTextColumnFilter', minWidth:170}
    ],
    defaultColDef: {
      sortable: true,
      resizable: true,
      filter: true,
      floatingFilter: advancedFilters,
      minWidth: 120,
      flex: 1
    },
    rowHeight: 58,
    headerHeight: 42,
    floatingFiltersHeight: 38,
    animateRows: false,
    suppressCellFocus: true,
    domLayout: 'normal',
    tooltipShowDelay: 250,
    onRowClicked: event => renderResearchEvidenceDrawer(event.data)
  };
  researchGridApi = window.agGrid.createGrid(gridEl, gridOptions);
  const quick = document.getElementById('researchQuickFilter');
  if(quick && quick.value){ researchGridApi.setGridOption('quickFilterText', quick.value); }
}

function mountResearchGrid(){
  researchGridRows = (DATA.research.candidates || []).map(researchRow);
  renderResearchGrid({advancedFilters:false});
  const quick = document.getElementById('researchQuickFilter');
  const clear = document.getElementById('researchClearFilters');
  const advanced = document.getElementById('researchAdvancedFilters');
  const fallback = document.getElementById('researchGridFallback');
  if(quick){
    quick.addEventListener('input', ()=>{
      if(researchGridApi) researchGridApi.setGridOption('quickFilterText', quick.value);
      if(!researchGridApi && fallback){
        const rows = filteredResearchRows();
        const needle = quick.value.trim().toLowerCase();
        const filtered = needle ? rows.filter(row => Object.values(row).some(value => String(value).toLowerCase().includes(needle))) : rows;
        fallback.innerHTML = buildResearchFallbackTable(filtered);
      }
    });
  }
  if(advanced){
    advanced.addEventListener('click', ()=>{
      advanced.classList.toggle('active');
      renderResearchGrid({advancedFilters: advanced.classList.contains('active')});
    });
  }
  if(clear){
    clear.addEventListener('click', ()=>{
      if(quick) quick.value='';
      renderResearchGrid({advancedFilters: advanced?.classList.contains('active')});
    });
  }
  const exportBtn = document.getElementById('researchExportCsv');
  if(exportBtn){ exportBtn.addEventListener('click', exportResearchCsv); }
}

function tickerCell(row){
  const badges = [];
  badges.push(row.repeat === 'Repeat' ? '<span class="mini-badge gray">Repeat</span>' : '<span class="mini-badge blue">New</span>');
  if(row.isLiveSource) badges.push('<span class="mini-badge green">Live</span>');
  if(row.isCacheFallback) badges.push('<span class="mini-badge amber">Cache</span>');
  if(row.duplicateCount) badges.push(`<span class="mini-badge gray">+${row.duplicateCount}</span>`);
  return `<div class="tick-cell"><strong>${escapeHtml(row.ticker)}</strong><div class="mini-badges">${badges.join('')}</div></div>`;
}
function twoLineCell(top, bottom){ return `<div class="two-line"><strong>${escapeHtml(top || '--')}</strong><span>${escapeHtml(bottom || 'Unknown Sector')}</span></div>`; }
function actionBadge(value){
  const v = String(value || 'Needs Data');
  const lower = v.toLowerCase();
  const color = lower.includes('entry') ? 'green' : lower.includes('wait') || lower.includes('watch') ? 'blue' : lower.includes('avoid') || lower.includes('blocked') ? 'red' : lower.includes('needs') ? 'amber' : 'gray';
  return badge(escapeHtml(v), color);
}
function readinessDecisionBadge(value){
  const v = String(value || 'Research Only');
  const lower = v.toLowerCase();
  const color = lower.includes('possible') ? 'green' : lower.includes('blocked') ? 'red' : lower.includes('watchlist') ? 'blue' : 'gray';
  return badge(escapeHtml(v), color);
}
function newsBadge(value){
  const v = String(value || 'Unavailable');
  const lower = v.toLowerCase();
  const color = lower.includes('clear') || lower.includes('positive') ? 'green' : lower.includes('stale') || lower.includes('mixed') ? 'amber' : lower.includes('blocked') ? 'red' : 'gray';
  return badge(escapeHtml(v), color);
}
function sentimentCell(value){
  const v = String(value || 'Unknown');
  const lower = v.toLowerCase();
  const color = lower.includes('supportive') || lower.includes('constructive') ? 'green' : lower.includes('headwind') || lower.includes('risk-off') ? 'amber' : 'gray';
  return badge(escapeHtml(v), color);
}

function renderResearchEvidenceDrawer(row){
  const drawer = document.getElementById('researchEvidenceDrawer');
  if(!drawer || !row) return;
  const rawLink = DATA.research.rawEvidenceHref || '#';
  drawer.style.display = 'block';
  drawer.innerHTML = `
    <div class="drawer-head">
      <div><h3>${escapeHtml(row.ticker)} Evidence</h3><p>Why this idea appears, what is missing, and what must change before execution.</p></div>
      <button class="btn btn-sm" id="closeResearchDrawer">Close</button>
    </div>
    <div class="drawer-grid">
      ${drawerSection('Decision Summary', [
        ['Research action', row.researchAction],
        ['Execution readiness', row.executionReadiness],
        ['Next step', row.nextStep],
        ['R/R', `${row.rrDisplay} (${row.rrBasis})`]
      ])}
      ${drawerSection('Why Selected', [
        ['Source', row.source],
        ['Source pools', (row.sourcePools || []).join(', ') || 'Not recorded'],
        ['Repeat status', row.repeat],
        ['Cache fallback', row.isCacheFallback ? 'Yes' : 'No']
      ])}
      ${drawerSection('Freshness Evidence', [
        ['Quote', row.quote],
        ['News', row.news],
        ['OHLCV', row.ohlcv],
        ['Freshness', row.freshnessLabel]
      ])}
      ${drawerSection('Execution Readiness', [
        ['Blockers', (row.blockers || []).join('; ') || 'None recorded'],
        ['Warnings', (row.warnings || []).join('; ') || 'None recorded']
      ])}
      ${drawerSection('Quote / Entry Details', [
        ['Price / Entry', row.priceEntry],
        ['Trend', row.trendView],
        ['Company / Sector', `${row.companyName} / ${row.sector}`]
      ])}
      ${drawerSection('News / Sentiment Details', [
        ['News', row.newsLabel],
        ['Market / Sector', row.marketSector]
      ])}
    </div>
    <div class="drawer-actions">
      <a class="btn btn-sm" href="../analysis/ticker/${encodeURIComponent(row.ticker)}/latest_ticker_analysis.html"><span class="ico" data-ico="doc"></span> Open Ticker Analysis</a>
      <button class="btn btn-sm" data-screen-link="sandbox"><span class="ico" data-ico="eye"></span> Promote to Sandbox Preview</button>
      <a class="btn btn-sm" href="${rawLink}"><span class="ico" data-ico="doc"></span> Raw Evidence JSON</a>
    </div>
    <details class="raw-evidence"><summary>Advanced raw evidence</summary><pre>${escapeHtml(JSON.stringify(row.rawEvidence || [], null, 2))}</pre></details>
  `;
  paintIcons(drawer);
  drawer.querySelector('#closeResearchDrawer')?.addEventListener('click', ()=>{ drawer.style.display = 'none'; });
  drawer.querySelectorAll('[data-screen-link]').forEach(b=>b.addEventListener('click',()=>route(b.dataset.screenLink)));
  drawer.scrollIntoView({behavior:'smooth', block:'nearest'});
}
function drawerSection(title, rows){
  return `<div class="drawer-section"><h4>${title}</h4><div class="kv compact-kv">${rows.map(([k,v]) => `<span class="k">${escapeHtml(k)}</span><span class="v">${escapeHtml(v || '--')}</span>`).join('')}</div></div>`;
}

function exportResearchCsv(){
  const rows = filteredResearchRows();
  const headers = ['Ticker','Company','Sector','Trend View','Research Action','Execution Readiness','Price / Entry','R/R','Market / Sector','News','Freshness','Why Selected','Next Step'];
  const body = rows.map(row => [row.ticker,row.companyName,row.sector,row.trendView,row.researchAction,row.executionReadiness,row.priceEntry,row.rrDisplay,row.marketSector,row.newsLabel,row.freshnessLabel,row.source,row.nextStep]);
  const csv = [headers, ...body].map(cols => cols.map(value => `"${String(value ?? '').replace(/"/g, '""')}"`).join(',')).join('\n');
  const blob = new Blob([csv], {type:'text/csv;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'qavorel_research_candidates.csv';
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

/* ============================================================
   Routing
   ============================================================ */
const TITLES = {
  home:['Home','Market command center'], analyze:['Analyze','Ticker analysis'], research:['Research','Screened candidates'],
  execution:['Execution Fill','Search → build → release'], sandbox:['Sandbox Trading','Preview-gated workflows'],
    live:['Live Trading','Locked in this build'], portfolio:['Portfolio','Sandbox holdings'], earnings:['Earnings','Analysis'],
  sentiment:['Sentiment','Market regime & sectors'], providers:['Provider Health','Connectivity'], reports:['Reports','Report center'],
  actionlog:['Action Log','Dashboard audit']
};
function route(name){
  if(name === 'sandbox-trading') name = 'sandbox';
  if(name === 'provider-health' || name === 'broker-connections') name = 'providers';
  if(!SCREENS[name]) name = 'home';
  const ws = document.getElementById('workspace');
  const actionBanner = ACTIONS_ENABLED
    ? ''
    : `<div class="banner blue" style="margin-bottom:16px;"><span class="b-ico" data-ico="info"></span><div><strong>Action server disabled.</strong> Restart dashboard with <code>--dashboard-actions-enabled</code> to run approved workflows.</div></div>`;
  ws.innerHTML = `${actionBanner}<section class="screen active" data-screen-label="${name}">${SCREENS[name]()}</section>`;
  paintIcons(ws);
  document.querySelectorAll('.nav-item').forEach(n=>n.classList.toggle('active', n.dataset.screen===name));
  const t = TITLES[name] || [name,''];
  document.getElementById('topTitle').textContent = t[0];
  document.getElementById('topCrumb').textContent = t[1];
  wireScreen(name);
  window.scrollTo(0,0);
  try{ history.replaceState(null,'','#'+name); }catch(e){}
}

/* ============================================================
   Screen-specific wiring (safety gating)
   ============================================================ */
function wireScreen(name){
  const screen = document.querySelector('.screen.active') || document;
  // generic mock buttons
  screen.querySelectorAll('[data-mock]').forEach(b=>b.addEventListener('click',()=>toast(b.dataset.mock)));
  screen.addEventListener('click', e=>{
    const b = e.target.closest('[data-action-type]');
    if(!b || !screen.contains(b) || b.disabled || b.hasAttribute('disabled')) return;
    e.preventDefault();
    postDashboardAction(b.dataset.actionType, buildActionPayload(b.dataset.actionType, b), b);
  });
  screen.querySelectorAll('[data-screen-link]').forEach(b=>b.addEventListener('click',()=>route(b.dataset.screenLink)));
  screen.querySelectorAll('[data-locked]').forEach(b=>b.addEventListener('click',()=>openModal('liveLocked')));

  if(name==='research'){
    mountResearchGrid();
  }

  if(name==='portfolio'){
    mountPortfolioGrid();
  }

  if(name==='earnings'){
    wireEarningsWorkbench();
  }

  if(name==='sandbox'){
    // BUY: preview unlocks the confirmation modal path
    const previewBtn = document.getElementById('sbPreviewBtn');
    const placeBtn = document.getElementById('sbPlaceBtn');
    const state = document.getElementById('sbBuyState');
    let buyPreviewed = false;
    const placeBridgeAvailable = !!(((DATA.sandbox || {}).buyPlace || {}).placeBridgeAvailable);
    previewBtn.addEventListener('click',async ()=>{ buyPreviewed = false; placeBtn.classList.add('disabled'); placeBtn.disabled=true; state.textContent=ACTIONS_ENABLED?'Sandbox preview queued.':'Action server disabled. Preview is not run from the dashboard.'; state.className='match-msg no'; const result = await postDashboardAction('sandbox_preview', buildActionPayload('sandbox_preview'), previewBtn); if(result && result.status === 'completed' && result.preview_manifest_id){ buyPreviewed = true; latestSandboxPreviewId = result.preview_manifest_id; if(placeBridgeAvailable){ placeBtn.classList.remove('disabled'); placeBtn.disabled=false; state.textContent='Preview completed. Confirmation phrase is required before sandbox place.'; state.className='match-msg ok'; } else { placeBtn.classList.add('disabled'); placeBtn.disabled=true; state.textContent='Preview completed. Place-from-preview stays disabled until the dashboard bridge is supported.'; state.className='match-msg no'; } } });
    placeBtn.addEventListener('click',()=>{ if(!buyPreviewed || !placeBridgeAvailable) return; openModal('sandboxPlace'); });

    // SELL
    const sellPrev = document.getElementById('sellPreviewBtn');
    const sellPlace = document.getElementById('sellPlaceBtn');
    const sellState = document.getElementById('sellState');
    let sellPreviewed = false;
    const sellBridgeAvailable = !!(((DATA.sandbox || {}).sellPlace || {}).placeBridgeAvailable);
    sellPrev.addEventListener('click',async ()=>{ sellPreviewed=false; sellPlace.classList.add('disabled'); sellPlace.disabled=true; sellState.textContent=ACTIONS_ENABLED?'Sell preview queued.':'Action server disabled. Sell preview is not run from the dashboard.'; const result = await postDashboardAction('sandbox_sell_preview', buildActionPayload('sandbox_sell_preview'), sellPrev); if(result && result.status === 'completed' && result.preview_manifest_id){ sellPreviewed=true; latestSellPreviewId=result.preview_manifest_id; if(sellBridgeAvailable){ sellPlace.classList.remove('disabled'); sellPlace.disabled=false; sellState.textContent='Sell preview completed. Confirmation phrase is required before sandbox sell place.'; sellState.className='match-msg ok'; } else { sellPlace.classList.add('disabled'); sellPlace.disabled=true; sellState.textContent='Sell preview completed. Place-from-preview stays disabled until the dashboard bridge is supported.'; sellState.className='match-msg no'; } } });
    sellPlace.addEventListener('click',()=>{ if(!sellPreviewed || !sellBridgeAvailable) return; openModal('sandboxSell'); });
  }

  if(name==='providers'){
    wireBrokerConnections();
  }

  if(name==='live'){
    document.getElementById('liveProdPreviewBtn')?.addEventListener('click', ()=>openModal('prodPreview'));
  }
}

function wireBrokerConnections(){
  document.querySelectorAll('.etrade-verifier-input').forEach(input=>{
    input.addEventListener('keydown', e=>{
      if(e.key === 'Enter'){
        const env = input.dataset.env || 'sandbox';
        const btn = document.querySelector(`.etrade-complete-btn[data-env="${env}"]`);
        if(btn) btn.click();
      }
    });
  });
}

function showOauthFlow(env, data){
  const flow = document.querySelector(`[data-oauth-flow="${env}"]`);
  const msg = document.querySelector(`[data-oauth-msg="${env}"]`);
  const input = document.querySelector(`.etrade-verifier-input[data-env="${env}"]`);
  const complete = document.querySelector(`.etrade-complete-btn[data-env="${env}"]`);
  if(data.flow_id) etradeFlowIds[env] = data.flow_id;
  if(flow) flow.style.display = 'grid';
  if(msg){
    msg.textContent = data.message || 'Waiting for verifier code.';
    msg.className = 'match-msg ok oauth-msg';
  }
  if(input){
    input.value = '';
    setTimeout(()=>input.focus(), 50);
  }
  if(complete && data.flow_id){
    complete.dataset.flowId = data.flow_id;
    complete.disabled = false;
    complete.classList.remove('disabled');
    complete.removeAttribute('title');
  }
}

function showAccountSelection(env, accounts){
  const panel = document.querySelector(`[data-account-selection="${env}"]`);
  if(!panel) return;
  const rows = (accounts || []).map(account=>`
    <div class="account-choice">
      <div>
        <strong>${escapeHtml(account.nickname || 'E*TRADE Account')}</strong>
        <span>${escapeHtml(account.account_type || 'unknown')} · ${escapeHtml(account.environment || env)} · ${escapeHtml(account.masked_account_id || 'masked')}</span>
      </div>
      <button class="btn btn-sm" data-action-type="etrade_select_account" data-env="${escapeHtml(env)}" data-account-ref-id="${escapeHtml(account.account_ref_id || '')}"><span class="ico" data-ico="check"></span> Select Account</button>
    </div>
  `).join('');
  panel.innerHTML = `<strong>Account selection required</strong>${rows || '<span>No selectable accounts returned. Try List Accounts again.</span>'}`;
  panel.style.display = 'grid';
  paintIcons(panel);
}

function handleEtradeActionResult(result, actionType){
  const data = result?.data || {};
  const env = data.environment || result?.environment || 'sandbox';
  if(data.oauth_redirect_path){
    window.open(data.oauth_redirect_path, '_blank', 'noopener');
    showOauthFlow(env, data);
  }
  if(data.repair_state === 'waiting_for_verifier' || data.status === 'login_url_ready'){
    showOauthFlow(env, data);
  }
  if(data.account_selection_required || (data.accounts || []).length){
    showAccountSelection(env, data.accounts || []);
  }
  const msg = document.querySelector(`[data-oauth-msg="${env}"]`);
  if(msg && data.message && !data.oauth_redirect_path){
    msg.textContent = data.message;
    msg.className = 'match-msg ' + (String(result.status).includes('failed') ? 'no' : 'ok') + ' oauth-msg';
  }
  if(['etrade_submit_oauth_verifier','etrade_select_account','etrade_test_quote','etrade_renew_token'].includes(actionType) && result.status === 'completed' && !data.account_selection_required){
    setTimeout(()=>{ location.href = location.pathname + '?v=' + Date.now() + '#providers'; }, 700);
  }
}

function wireEarningsWorkbench(){
  const e = DATA.earnings || {};
  const defaults = e.controlDefaults || {};
  const setSelect = (id, value) => {
    const node = document.getElementById(id);
    if(node && value) node.value = String(value);
  };
  setSelect('earningsSession', defaults.session || e.selected_session || 'all');
  setSelect('earningsRisk', defaults.risk_mode || e.risk_mode || 'conservative');
  setSelect('earningsSource', defaults.source || e.selected_source || 'nasdaq');
  document.querySelectorAll('[data-earnings-quick]').forEach(btn=>btn.addEventListener('click', ()=>{
    const input = document.getElementById('earningsDate');
    if(!input) return;
    const quick = btn.dataset.earningsQuick;
    const today = new Date();
    const addDays = (days) => {
      const d = new Date(today);
      d.setDate(today.getDate() + days);
      return d.toISOString().slice(0,10);
    };
    let value = quick === 'today' ? addDays(0) : quick === 'tomorrow' ? addDays(1) : quick === 'next-trading-day' ? addDays(today.getDay() === 5 ? 3 : today.getDay() === 6 ? 2 : 1) : addDays(7);
    input.value = value;
    input.dataset.relativeDate = '';
  }));
  document.querySelectorAll('[data-earnings-filter]').forEach(btn=>btn.addEventListener('click', ()=>{
    const target = btn.dataset.earningsFilter;
    const section = document.querySelector(`[data-earnings-section="${target}"]`);
    if(section) section.scrollIntoView({behavior:'smooth', block:'start'});
  }));
  document.querySelectorAll('[data-earnings-detail]').forEach(btn=>btn.addEventListener('click', ()=>{
    const [group, idx] = String(btn.dataset.earningsDetail || '').split(':');
    openEarningsDrawer(group, idx);
  }));
}

/* ============================================================
   Modals
   ============================================================ */
function expectedConfirmationPhrase(name){
  const sandbox = DATA.sandbox || {};
  if(name === 'sandboxPlace') return String((sandbox.buyPlace || {}).confirmationPhrase || 'PLACE SANDBOX ORDERS');
  if(name === 'sandboxSell') return String((sandbox.sellPlace || {}).confirmationPhrase || 'SELL SANDBOX TICKERS');
  if(name === 'prodPreview') return 'PREVIEW PRODUCTION 1 ORDER';
  return '';
}
const MODAL_CONFIG = {
  sandboxPlace:{input:'confirmSandboxPlace', msg:'msgSandboxPlace', go:'doSandboxPlace', phraseEl:'sandboxPlacePhrase', toast:'Action server disabled. No sandbox order was placed.'},
  sandboxSell:{input:'confirmSandboxSell', msg:'msgSandboxSell', go:'doSandboxSell', phraseEl:'sandboxSellPhrase', toast:'Action server disabled. No sandbox sell was placed.'},
  prodPreview:{input:'confirmProdPreview', msg:'msgProdPreview', go:'doProdPreview', toast:'Action server disabled. No production preview was run.'},
  liveLocked:{}
};
function openModal(name){
  const overlay = document.getElementById('modalOverlay');
  overlay.querySelectorAll('[data-modal]').forEach(m=>m.style.display = m.dataset.modal===name ? 'block' : 'none');
  overlay.classList.add('open');
  const cfg = MODAL_CONFIG[name];
  if(cfg && cfg.input){
    const phrase = expectedConfirmationPhrase(name);
    cfg.phrase = phrase;
    const phraseEl = cfg.phraseEl ? document.getElementById(cfg.phraseEl) : overlay.querySelector(`[data-modal="${name}"] .confirm-phrase`);
    if(phraseEl) phraseEl.textContent = phrase;
    const input = document.getElementById(cfg.input);
    input.value=''; const go = document.getElementById(cfg.go); go.classList.add('disabled'); go.disabled=true;
    const msg = document.getElementById(cfg.msg); msg.textContent='Confirmation required.'; msg.className='match-msg no';
    setTimeout(()=>input.focus(),50);
  }
}
function closeModal(){ document.getElementById('modalOverlay').classList.remove('open'); }

function initModals(){
  const overlay = document.getElementById('modalOverlay');
  overlay.addEventListener('click', e=>{ if(e.target===overlay) closeModal(); });
  overlay.querySelectorAll('[data-close]').forEach(b=>b.addEventListener('click', closeModal));
  document.addEventListener('keydown', e=>{ if(e.key==='Escape') closeModal(); });

  Object.entries(MODAL_CONFIG).forEach(([name,cfg])=>{
    if(!cfg.input) return;
    const input = document.getElementById(cfg.input);
    const go = document.getElementById(cfg.go);
    const msg = document.getElementById(cfg.msg);
    input.addEventListener('input',()=>{
      const ok = input.value.trim() === (cfg.phrase || expectedConfirmationPhrase(name));
      go.classList.toggle('disabled', !ok); go.disabled = !ok;
      msg.textContent = ok ? (ACTIONS_ENABLED ? 'Confirmation matches. Server preflight still verifies preview manifest.' : 'Confirmation matches, but action server is disabled.') : 'Confirmation required.';
      msg.className = 'match-msg ' + (ok?'ok':'no');
    });
    go.addEventListener('click',()=>{ if(go.disabled) return; closeModal(); runConfirmedModalAction(name, input.value.trim()); });
  });
}

function buildActionPayload(actionType, trigger){
  if(actionType === 'analyze_ticker'){
    const ticker = trigger?.dataset?.ticker || document.querySelector('.screen.active input.mono')?.value || 'CRDO';
    return {ticker, period:'1y', interval:'1d', chart_pack:true, send_email:false};
  }
  if(actionType === 'sandbox_preview'){
    const quantityValue = document.getElementById('sbQuantity')?.value || 'auto';
    const quantity = String(quantityValue).trim().toLowerCase() === 'auto' ? 'auto' : Number(quantityValue || 0) || 'auto';
    return {
      target_orders: Number(document.getElementById('sbTargetOrders')?.value || 10),
      quantity,
      candidate_source: document.getElementById('sbCandidateSource')?.value || 'Fresh execution fill',
      provider_mode: document.getElementById('sbProviderMode')?.value || 'live',
      selection_mode: document.getElementById('sbSelectionMode')?.value || 'live-first',
      fill_max_total_candidates: Number(document.getElementById('sbMaxCandidates')?.value || 500),
      exclude_existing_holdings: document.getElementById('sbExcludeExisting')?.checked !== false,
      require_news: document.getElementById('sbRequireNews')?.checked !== false,
      require_sentiment: document.getElementById('sbRequireSentiment')?.checked !== false,
      allow_partial_execution_batch: !!document.getElementById('sbAllowPartial')?.checked
    };
  }
  if(actionType === 'sandbox_sell_preview'){
    const checked = Array.from(document.querySelectorAll('.screen.active .sell-position-check:checked')).slice(0, 10);
    const labels = checked.map(x=>x.dataset.ticker).filter(Boolean);
    return {
      tickers: labels,
      quantity_mode: document.getElementById('sellQuantityMode')?.value || 'all',
      fixed_shares: Number(document.getElementById('sellFixedShares')?.value || 1),
      percent: Number(document.getElementById('sellPercent')?.value || 100),
      sell_source:'local-ledger',
      limit_source: document.getElementById('sellLimitSource')?.value || 'current-price',
      manual_limit_price: Number(document.getElementById('sellManualLimit')?.value || 0) || undefined
    };
  }
  if(actionType === 'analyze_earnings_date' || actionType === 'post_event_earnings_recheck'){
    const dateInput = document.getElementById('earningsDate');
    const relative = dateInput?.dataset.relativeDate || '';
    const dateValue = dateInput?.value || (['today','tomorrow'].includes(relative) ? relative : (DATA.earnings?.selected_date || 'tomorrow'));
    return {
      earnings_date: dateValue,
      earnings_session: document.getElementById('earningsSession')?.value || 'all',
      earnings_calendar_source: document.getElementById('earningsSource')?.value || 'nasdaq',
      earnings_risk_mode: document.getElementById('earningsRisk')?.value || 'conservative',
      earnings_min_price: Number(document.getElementById('earningsMinPrice')?.value || 5),
      earnings_min_dollar_volume: Number(document.getElementById('earningsMinDollarVolume')?.value || 10000000),
      earnings_no_hold_through_event: !!document.getElementById('earningsNoHold')?.checked,
      earnings_include_unknown_time: !!document.getElementById('earningsIncludeUnknown')?.checked,
      provider_mode: 'live',
      selection_mode: 'live-first'
    };
  }
  if(['refresh_home_data','refresh_market_data','refresh_market_news','refresh_sp500_news','refresh_sector_news','refresh_market_movers','refresh_market_losers','refresh_spy_quote','refresh_sandbox_pl','refresh_sentiment'].includes(actionType)){
    return {provider_mode:'live', selection_mode:'live-first'};
  }
  if(actionType.startsWith('etrade_')){
    const env = trigger?.dataset?.env || 'sandbox';
    const payload = {environment: env};
    if(actionType === 'etrade_submit_oauth_verifier'){
      payload.flow_id = trigger?.dataset?.flowId || etradeFlowIds[env] || '';
      payload.verifier_code = document.querySelector(`.etrade-verifier-input[data-env="${env}"]`)?.value || '';
    }
    if(actionType === 'etrade_select_account'){
      payload.account_ref_id = trigger?.dataset?.accountRefId || '';
    }
    if(actionType === 'etrade_test_quote'){
      payload.symbol = 'SPY';
    }
    return payload;
  }
  return {selection_mode:'live-first'};
}

async function postDashboardAction(actionType, payload, button){
  if(!ACTIONS_ENABLED){
    toast('Action server disabled. Restart dashboard with --dashboard-actions-enabled.');
    return null;
  }
  try{
    if(button){ button.disabled = true; button.classList.add('disabled'); }
    await ensureActionToken();
    const res = await fetch(ACTION_ENDPOINT, {
      method: 'POST',
      headers: {'Content-Type':'application/json'},
      body: JSON.stringify({token: ACTION_TOKEN, action_type: actionType, payload: payload || {}})
    });
    const queued = await res.json();
    if(!res.ok){
      const message = (queued.errors||['Dashboard action blocked.']).join(' ');
      toast(message);
      if(res.status === 403 && /token/i.test(message)){
        const hash = location.hash || '#analyze';
        location.href = location.pathname + '?v=' + Date.now() + hash;
      }
      return queued;
    }
    if(actionType.startsWith('etrade_') && queued.status){
      handleEtradeActionResult(queued, actionType);
      toast(queued.message || `${actionType} completed.`);
      return queued;
    }
    toast(`${actionType} queued.`);
    const finalStatus = await pollActionStatus(queued.action_id);
    if(finalStatus && ['completed','completed_with_warnings'].includes(finalStatus.status) && ['analyze_ticker','run_research','run_earnings','analyze_earnings_date','post_event_earnings_recheck','refresh_portfolio','run_sentiment','refresh_home_data','refresh_market_data','refresh_market_news','refresh_sp500_news','refresh_sector_news','refresh_market_movers','refresh_market_losers','refresh_spy_quote','refresh_sandbox_pl','refresh_sentiment','run_profile_doctor','run_reliability_check','refresh_dashboard'].includes(actionType)){
      const hash = ['run_earnings','analyze_earnings_date','post_event_earnings_recheck'].includes(actionType)
        ? '#earnings'
        : (location.hash || (actionType.startsWith('refresh_') ? '#home' : '#analyze'));
      location.href = location.pathname + '?v=' + Date.now() + hash;
    }
    return finalStatus;
  }catch(err){
    toast('Dashboard action failed: ' + err.message);
    return {status:'failed', errors:[err.message]};
  }finally{
    if(button){ button.disabled = false; button.classList.remove('disabled'); }
  }
}

async function pollActionStatus(actionId){
  for(let i=0;i<180;i++){
    await new Promise(r=>setTimeout(r, 1000));
    await ensureActionToken();
    const res = await fetch(`/api/actions/${encodeURIComponent(actionId)}/status`, {headers: actionAuthHeaders()});
    const status = await res.json();
    if(['completed','completed_with_warnings','failed','blocked','cancelled'].includes(status.status)){
      toast(`${status.action_type || 'Action'} ${status.status}.`);
      return status;
    }
  }
  toast('Dashboard action still running. Check Action Log.');
  return {status:'running'};
}

function runConfirmedModalAction(name, phrase){
  if(name === 'sandboxPlace'){
    postDashboardAction('sandbox_place_from_preview', {dashboard_preview_id: latestSandboxPreviewId, target_orders:10, quantity:10, confirmation_phrase: phrase});
    return;
  }
  if(name === 'sandboxSell'){
    postDashboardAction('sandbox_sell_place_from_preview', {dashboard_preview_id: latestSellPreviewId, confirmation_phrase: phrase});
    return;
  }
  if(name === 'prodPreview'){
    postDashboardAction('production_preview', {confirmation_phrase: phrase, selection_mode:'live-first'});
    return;
  }
  toast('No dashboard action mapped.');
}

/* ============================================================
   Toast + clock
   ============================================================ */
let toastTimer;
function toast(msg){
  const t = document.getElementById('toast');
  document.getElementById('toastMsg').textContent = msg;
  t.classList.add('show'); clearTimeout(toastTimer);
  toastTimer = setTimeout(()=>t.classList.remove('show'), 2600);
}
function tickClock(){
  const c = document.getElementById('clock');
  const now = new Date();
  c.textContent = now.toLocaleTimeString('en-US',{hour:'2-digit',minute:'2-digit',second:'2-digit'}) + ' ET';
}

/* ============================================================
   Init
   ============================================================ */
function init(){
  paintIcons();
  document.querySelectorAll('.nav-item').forEach(n=>n.addEventListener('click',()=>route(n.dataset.screen)));
  initModals();
  tickClock(); setInterval(tickClock,1000);
  const start = (location.hash||'').replace('#','') || 'home';
  route(start);
}
document.addEventListener('DOMContentLoaded', init);

/* Expose for tooling / quality checker (const decls don't auto-attach to window) */
window.SCREENS = SCREENS;
window.DATA = DATA;
window.route = route;
window.openModal = openModal;
window.closeModal = closeModal;
