/* Dark Flare Hunt map. Plain JS + Leaflet. Reads data/sites_results.json (built by `python -m dfh.build`). */
(function () {
  'use strict';
  var COLORS = {BURNING: '#d95f02', DARK_CANDIDATE: '#3f2f8f', PLUME_CANDIDATE: '#c2185b',
                NOT_ASSESSABLE: '#8a949c', NO_FLAG: '#dfe6ea'};
  var LABELS = {
    BURNING: ['Burning', 'Flare heat detected (VIIRS at night or a Sentinel-2 SWIR hot spot).'],
    DARK_CANDIDATE: ['Dark candidate', 'Known site with persistent heat earlier, then a sustained gap. Candidate for review. It may be legitimately shut in.'],
    PLUME_CANDIDATE: ['Plume candidate', 'Possible methane plume in a Sentinel-2 screen. Needs expert review.'],
    NOT_ASSESSABLE: ['Not assessable', 'Cloud, water or low surface reflectance prevents a reliable check.'],
    NO_FLAG: ['No flag', 'Assessable, nothing to flag (not one of the four review classes).']
  };
  var ORDER = ['BURNING', 'DARK_CANDIDATE', 'PLUME_CANDIDATE', 'NOT_ASSESSABLE', 'NO_FLAG'];
  var LIMITS = [
    'Clouds hide most days. Most Sentinel-2 scenes here are NOT_ASSESSABLE, and that is reported, not hidden.',
    'Swamp, mangrove, water and dark wet surfaces reflect little SWIR light, so checks there are unreliable.',
    'Sentinel-2 only sees large methane plumes (roughly a few tonnes per hour or more). Absence of a plume means nothing for smaller releases.',
    'A dark site may be legitimately shut in, under maintenance or decommissioned. A sustained gap is a reason to look, not a conclusion.',
    'VIIRS gaps can also be caused by cloud on every overpass. A month counts toward a gap only if most known flares in the region were seen that month.',
    'Thresholds are heuristic defaults, tuned to no ground truth. Results are not validated against operator data.',
    'Site list is a satellite-derived catalogue, not a licence or asset register. No operator or company is named or implied.'
  ];

  var el = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); };
  var data, validation, map, markers = {}, panelBody = el('panel-body'), panel = el('panel'), baseLayer = null;
  var opts = {classes: {}, group: 'all', conflict: false, size: 'fixed', base: 'osm'};
  var BASES = {
    osm: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 18, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}],
    sat: ['https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg', {maxZoom: 18, maxNativeZoom: 14, attribution: '<a href="https://s2maps.eu" target="_blank" rel="noopener">Sentinel-2 cloudless</a> by <a href="https://eox.at" target="_blank" rel="noopener">EOX IT Services GmbH</a> (Contains modified Copernicus Sentinel data 2024)'}],
    topo: ['https://tile.opentopomap.org/{z}/{x}/{y}.png', {maxZoom: 17, attribution: 'Map data &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, SRTM | Style &copy; <a href="https://opentopomap.org">OpenTopoMap</a> (CC-BY-SA)'}]
  };
  var pct = function (x) { return x == null ? 'n/a' : Math.round(1000 * x) / 10 + '%'; };
  var isConflict = function (s) { return s.site_class === 'DARK_CANDIDATE' && s.summary.s2_hot_scenes_in_viirs_gap > 0; };

  function badge(c) { return '<span class="badge" style="background:' + COLORS[c] + (c === 'NO_FLAG' ? ';color:#1c2630' : '') + '">' + esc(LABELS[c][0]) + '</span>'; }

  function overview() {
    var m = data.meta, counts = m.site_class_counts || {}, n = data.sites.length;
    var h = '<p class="proto"><b>Prototype.</b> Early-stage research tool. Results are not validated against operator data and every label is a candidate for review.</p><h2>Niger Delta flare sites, ' + esc(m.year) + '</h2>' +
      '<p class="muted small">' + n + ' known onshore sites checked against NASA FIRMS VIIRS night heat and Sentinel-2 daytime imagery. Click a marker.</p>' +
      '<ul class="legend">';
    ORDER.forEach(function (c) {
      h += '<li><span class="dot" style="background:' + COLORS[c] + '"></span><div><b>' + esc(LABELS[c][0]) + '</b><span class="small muted">' + esc(LABELS[c][1]) + '</span></div><span class="n">' + (counts[c] || 0) + '</span></li>';
    });
    h += '</ul><p class="small muted" style="margin-top:8px">Marker colour = the highest-priority class found at the site during ' + esc(m.year) + ' (plume, then dark, then burning, then not assessable).</p>';
    h += '<div class="limits"><h3>Limitations</h3><ul>' + LIMITS.map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul></div>';
    h += '<p class="foot">Sites: EOG VIIRS Nightfire MYC25Q4 (CC BY-NC 4.0), <a href="https://doi.org/10.5281/zenodo.23091822">doi:10.5281/zenodo.23091822</a>. Heat: NASA FIRMS VIIRS 375 m. Imagery: contains modified Copernicus Sentinel data via Microsoft Planetary Computer. Code and method: <a href="https://github.com/Gidoty/dark-flare-hunt">github.com/Gidoty/dark-flare-hunt</a>. Built ' + esc(m.built) + '.</p>';
    panelBody.innerHTML = h;
  }

  function chart(site) {
    var tl = site.viirs_timeline;
    if (!tl || !tl.length) return '<p class="small muted">VIIRS timeline not available in this build.</p>';
    var W = 360, H = 130, L = 26, B = 22, T = 8, R = 4, n = tl.length;
    var maxN = Math.max(8, Math.max.apply(null, tl.map(function (d) { return d.nights; })));
    var bw = (W - L - R) / n, y = function (v) { return T + (H - T - B) * (1 - v / maxN); };
    var flags = {}; (site.viirs_months_year || []).forEach(function (m) { flags[m.month] = m; });
    var s = '<svg class="chart" viewBox="0 0 ' + W + ' ' + H + '" role="img" aria-label="Monthly VIIRS night detections for site ' + esc(site.site_id) + '">';
    [0, Math.round(maxN / 2), maxN].forEach(function (v) {
      s += '<line x1="' + L + '" x2="' + (W - R) + '" y1="' + y(v) + '" y2="' + y(v) + '" stroke="#e3e8ec"/><text x="' + (L - 4) + '" y="' + (y(v) + 3) + '" text-anchor="end">' + v + '</text>';
    });
    tl.forEach(function (d, i) {
      var x = L + i * bw, f = flags[d.month], bh = (H - T - B) - (y(d.nights) - T);
      if (f && f.in_gap) s += '<rect x="' + x + '" y="' + T + '" width="' + bw + '" height="' + (H - T - B) + '" fill="#3f2f8f" opacity=".16"><title>' + d.month + ': sustained gap</title></rect>';
      else if (f && !f.region_assessable) s += '<rect x="' + x + '" y="' + T + '" width="' + bw + '" height="' + (H - T - B) + '" fill="#8a949c" opacity=".16"><title>' + d.month + ': most known flares unseen (regional cloud or data gap)</title></rect>';
      s += '<rect x="' + (x + 0.8) + '" y="' + y(d.nights) + '" width="' + Math.max(bw - 1.6, 1) + '" height="' + Math.max(bh, 0) + '" fill="#d95f02"><title>' + d.month + ': ' + d.nights + ' detection nights</title></rect>';
      if (d.month.slice(5) === '01') s += '<line x1="' + x + '" x2="' + x + '" y1="' + T + '" y2="' + (H - B + 4) + '" stroke="#9aa5ae"/><text x="' + (x + 3) + '" y="' + (H - 6) + '">' + d.month.slice(0, 4) + '</text>';
    });
    return s + '</svg><p class="small muted">Bars: nights per month with a VIIRS detection within the match radius. Violet band: sustained gap. Grey band: month not usable regionally.</p>';
  }

  function sitePanel(site) {
    var s = site.summary, v = s.viirs, h = '<button class="back" id="back">&larr; All sites</button>' +
      '<h2>Site ' + esc(site.site_id) + '</h2><p>' + badge(site.site_class) + '</p>' +
      '<p class="small muted">' + esc(LABELS[site.site_class][1]) + '</p>' +
      '<dl class="kv"><dt>Location</dt><dd>' + site.lat.toFixed(4) + ', ' + site.lon.toFixed(4) + '</dd>' +
      '<dt>Catalogue class</dt><dd>' + esc(site.upstream_class) + '</dd>' +
      '<dt>Selected as</dt><dd>' + (site.group === 'gap' ? 'earlier-persistent, quiet in 2025' : 'persistent flare in 2025') + '</dd></dl>';
    h += '<h3>Night heat (VIIRS)</h3>';
    if (v) {
      h += '<dl class="kv"><dt>Active months</dt><dd>' + v.active_months_year + ' of 12</dd><dt>Detection nights</dt><dd>' + v.nights_year + '</dd>' +
        '<dt>Sustained gap</dt><dd>' + (v.has_gap ? 'from ' + esc(v.gap_start) + ', ' + v.gap_months + ' months' + (v.gap_resolved ? ', heat resumed later' : ', heat not seen again') : 'none found') + '</dd></dl>';
    }
    h += chart(site);
    if (site.site_class === 'DARK_CANDIDATE' && s.s2_hot_scenes_in_viirs_gap > 0) h += '<p class="small" style="background:#fff4e5;border:1px solid #f3d3a4;border-radius:6px;padding:6px 8px"><b>Conflicting evidence:</b> ' + s.s2_hot_scenes_in_viirs_gap + ' Sentinel-2 scene(s) show a flame-like hot spot during the VIIRS gap. Review before drawing any conclusion.</p>';
    h += '<h3>Daytime check (Sentinel-2)</h3><dl class="kv"><dt>Scenes</dt><dd>' + s.s2_scenes + '</dd><dt>Assessable</dt><dd>' + s.s2_assessable + ' (' + (s.s2_scenes ? Math.round(100 * s.s2_assessable / s.s2_scenes) : 0) + '%)</dd>' +
      '<dt>SWIR hot spot</dt><dd>' + s.s2_hot_spot_scenes + (s.s2_hot_spot_scenes === 1 ? ' scene' : ' scenes') + '</dd><dt>Methane screen</dt><dd>' + s.s2_plume_candidate_scenes + ' plume candidates</dd></dl>';
    h += '<label class="chk"><input type="checkbox" id="onlyok" checked> Show assessable scenes only</label><div id="scene-list"></div>';
    h += '<p class="foot">Candidates for review only. A single scene is weak evidence.</p>';
    panelBody.innerHTML = h;
    el('back').onclick = function () { location.hash = '#/'; };
    var draw = function () {
      var only = el('onlyok').checked, rows = site.scenes.slice().sort(function (a, b) { return a.date < b.date ? 1 : -1; })
        .filter(function (r) { return !only || r.assessable; });
      if (!rows.length) { el('scene-list').innerHTML = '<p class="small muted">' + (only ? 'No assessable Sentinel-2 scenes in ' + esc(data.meta.year) + ' (cloud, water or low reflectance).' : 'No scenes.') + '</p>'; return; }
      var t = '<table class="scenes"><tr><th>Date</th><th>Class</th><th>Detail</th><th>Scene</th></tr>';
      rows.forEach(function (r) {
        var det = r.assessable ? ((r.hot ? 'SWIR hot spot' : 'no SWIR hot spot') + ' (z=' + (r.hot_z12 == null ? '-' : r.hot_z12) + '); ' + (r.plume_screen_run ? 'methane screen run: ' + Math.round(r.plume_refs_agree || 0) + ' reference scenes agree on a plume (' + ((((data.meta.s2 || {}).config || {}).s2 || {}).ref_agree || 2) + ' needed)' : 'methane screen not run (too few clean references or too noisy)')) : esc(r.reason || 'not assessable') + ', cloud ' + Math.round(100 * (r.cloud_fraction || 0)) + '%';
        t += '<tr><td>' + esc(r.date) + '</td><td><span class="chip" style="background:' + COLORS[r.class] + '"></span>' + esc(LABELS[r.class][0]) + '</td><td>' + det + '</td><td><a href="' + esc(r.source_link) + '" target="_blank" rel="noopener" title="' + esc(r.scene_id) + '">STAC</a></td></tr>';
      });
      el('scene-list').innerHTML = t + '</table>';
    };
    el('onlyok').onchange = draw; draw();
  }

  function select(id) {
    var site = data.sites.filter(function (s) { return s.site_id === id; })[0];
    sitePanel(site);
    panel.classList.remove('collapsed'); el('sheet-toggle').setAttribute('aria-expanded', 'true');
    Object.keys(markers).forEach(function (k) { markers[k].setStyle({weight: k === id ? 3 : 1.5, color: k === id ? '#111' : '#3b4650'}); });
    map.panTo([site.lat, site.lon]);
  }

  /* ---------- map options ---------- */
  function visible(site) {
    if (!opts.classes[site.site_class]) return false;
    if (opts.group !== 'all' && site.group !== opts.group) return false;
    if (opts.conflict && !isConflict(site)) return false;
    return true;
  }
  function radius(site) {
    if (opts.size !== 'nights') return 9;
    var v = site.summary.viirs, n = v ? v.nights_year : 0;
    return 6 + Math.min(14, Math.sqrt(n) * 1.1);
  }
  function applyOpts() {
    var shown = 0;
    data.sites.forEach(function (s) {
      var m = markers[s.site_id], on = visible(s);
      if (on) { if (!map.hasLayer(m)) m.addTo(map); m.setRadius(radius(s)); shown++; } else if (map.hasLayer(m)) map.removeLayer(m);
    });
    el('shown-count') && (el('shown-count').textContent = shown + ' of ' + data.sites.length + ' sites shown');
  }
  function setBase(k) {
    opts.base = k;
    if (baseLayer) { map.removeLayer(baseLayer); baseLayer = null; }
    if (BASES[k]) baseLayer = L.tileLayer(BASES[k][0], BASES[k][1]).addTo(map).bringToBack();
    el('map').style.background = k === 'none' ? '#e9eef2' : '';
  }
  function buildMenu() {
    var cf = el('class-filters'), counts = data.meta.site_class_counts || {};
    ORDER.forEach(function (c) { opts.classes[c] = true; });
    cf.innerHTML = ORDER.map(function (c) {
      return '<label class="chk"><input type="checkbox" data-class="' + c + '" checked><span class="chip" style="background:' + COLORS[c] + '"></span>' + esc(LABELS[c][0]) + ' <span class="muted small">(' + (counts[c] || 0) + ')</span></label>';
    }).join('') + '<p id="shown-count" class="small muted" style="margin:4px 0 0"></p>';
    cf.querySelectorAll('input').forEach(function (i) { i.onchange = function () { opts.classes[i.dataset['class']] = i.checked; applyOpts(); }; });
    document.querySelectorAll('input[name=base]').forEach(function (i) { i.onchange = function () { setBase(i.value); }; });
    document.querySelectorAll('input[name=grp]').forEach(function (i) { i.onchange = function () { opts.group = i.value; applyOpts(); }; });
    document.querySelectorAll('input[name=size]').forEach(function (i) { i.onchange = function () { opts.size = i.value; applyOpts(); }; });
    el('f-conflict').onchange = function () { opts.conflict = this.checked; applyOpts(); };
    el('reset-opts').onclick = function () {
      ORDER.forEach(function (c) { opts.classes[c] = true; });
      opts.group = 'all'; opts.conflict = false; opts.size = 'fixed';
      cf.querySelectorAll('input').forEach(function (i) { i.checked = true; });
      document.querySelector('input[name=grp][value=all]').checked = true;
      document.querySelector('input[name=size][value=fixed]').checked = true;
      document.querySelector('input[name=base][value=osm]').checked = true;
      el('f-conflict').checked = false; setBase('osm'); applyOpts();
    };
    el('site-ids').innerHTML = data.sites.map(function (s) { return '<option value="' + esc(s.site_id) + '">'; }).join('');
  }
  function openMenu(on) {
    el('menu').hidden = !on; el('scrim').hidden = !on;
    el('menu-btn').setAttribute('aria-expanded', String(on));
    if (on) el('menu-close').focus();
  }

  /* ---------- pages ---------- */
  var PAGES = {};
  function countCard(c, n, total) {
    return '<div class="card"><div class="big">' + n + '</div><div class="lbl">' + esc(LABELS[c][0]) + '</div><div class="bar" style="background:' + COLORS[c] + ';width:' + (total ? Math.max(4, 100 * n / total) : 0) + '%"></div></div>';
  }
  function sceneCounts() {
    var c = {}, total = 0, assessable = 0, hot = 0;
    data.sites.forEach(function (s) { s.scenes.forEach(function (r) { c[r.class] = (c[r.class] || 0) + 1; total++; if (r.assessable) assessable++; if (r.hot) hot++; }); });
    return {c: c, total: total, assessable: assessable, hot: hot};
  }
  PAGES.summary = function () {
    var m = data.meta, sc = sceneCounts(), counts = m.site_class_counts || {}, n = data.sites.length;
    var h = '<h1 id="page-title">Results and validation, ' + esc(m.year) + '</h1><p class="muted">All numbers on this page are computed from the data files in this repository. Labels are candidates for review.</p>';
    h += '<h2>Sites by class</h2><div class="cards">' + ORDER.map(function (c) { return countCard(c, counts[c] || 0, n); }).join('') + '</div>';
    h += '<p class="small muted">One class per site: plume, then dark, then burning, then no flag, then not assessable.</p>';
    h += '<h2>Sentinel-2 scenes</h2><div class="cards"><div class="card"><div class="big">' + sc.total + '</div><div class="lbl">site-scenes checked</div></div>' +
      '<div class="card"><div class="big">' + sc.assessable + '</div><div class="lbl">assessable before VIIRS merge (' + pct(sc.assessable / sc.total) + ')</div></div>' +
      '<div class="card"><div class="big">' + sc.hot + '</div><div class="lbl">with a SWIR hot spot</div></div></div>';
    h += '<div class="bars">' + ORDER.map(function (c) { var v = sc.c[c] || 0; return '<div class="r"><span><span class="chip" style="background:' + COLORS[c] + '"></span>' + esc(LABELS[c][0]) + '</span><span class="t"><i style="width:' + (100 * v / sc.total) + '%;background:' + COLORS[c] + '"></i></span><span class="num">' + v + '</span></div>'; }).join('') + '</div>';
    h += '<p class="small muted">Scene class after merging with the VIIRS monthly state. Most scenes inherit BURNING from VIIRS heat in the month; most others are cloud.</p>';
    var v = validation, a = v && v.all_sites;
    h += '<h2>Validation: Sentinel-2 hot spot vs VIIRS night heat</h2>';
    if (!a) h += '<p>validation.json is not available in this build.</p>';
    else {
      h += '<div class="cards"><div class="card"><div class="big">' + a.assessable_scenes + '</div><div class="lbl">assessable scenes compared</div></div>' +
        '<div class="card"><div class="big">' + pct(a.s2_hit_rate_when_viirs_heat) + '</div><div class="lbl">hot spot seen when VIIRS saw heat (95% CI ' + pct(a.s2_hit_rate_ci95[0]) + ' to ' + pct(a.s2_hit_rate_ci95[1]) + ')</div></div>' +
        '<div class="card"><div class="big">' + pct(a.s2_false_alarm_rate_when_no_viirs_heat) + '</div><div class="lbl">hot spot with no VIIRS heat (95% CI ' + pct(a.s2_false_alarm_ci95[0]) + ' to ' + pct(a.s2_false_alarm_ci95[1]) + ')</div></div>' +
        '<div class="card"><div class="big">' + pct(a.overall_agreement) + '</div><div class="lbl">overall agreement</div></div></div>';
      h += '<div class="tablewrap"><table class="tbl"><thead><tr><th>Group</th><th class="num">Scenes</th><th class="num">Both hot</th><th class="num">VIIRS only</th><th class="num">S2 only</th><th class="num">Neither</th><th class="num">Agreement</th></tr></thead><tbody>';
      [['All sites', a], ['Persistent in 2025', v.active_group], ['Earlier-persistent, quiet in 2025', v.gap_group]].forEach(function (r) {
        var g = r[1]; if (!g) return;
        h += '<tr><td>' + r[0] + '</td><td class="num">' + g.assessable_scenes + '</td><td class="num">' + g.viirs_heat_and_s2_hot + '</td><td class="num">' + g.viirs_heat_and_s2_not_hot + '</td><td class="num">' + g.no_viirs_heat_and_s2_hot + '</td><td class="num">' + g.no_viirs_heat_and_s2_not_hot + '</td><td class="num">' + pct(g.overall_agreement) + '</td></tr>';
      });
      h += '</tbody></table></div><div class="callout">The sample is small (' + a.assessable_scenes + ' scenes), the two instruments are not independent ground truth for each other, and no operator data was used. Treat these as a consistency check, not an accuracy claim.</div>';
    }
    return h;
  };
  PAGES.sites = function () {
    var h = '<h1 id="page-title">Sites</h1><p class="muted">Click a row to open the site on the map. Click a column heading to sort.</p>' +
      '<div class="toolbar"><input type="search" id="tbl-q" placeholder="Filter by id or class"><span class="small muted" id="tbl-n"></span><a class="btn" href="data/sites_results.csv" download>Download CSV</a></div>' +
      '<div class="tablewrap"><table class="tbl" id="tbl"><thead></thead><tbody></tbody></table></div>';
    setTimeout(buildTable, 0);
    return h;
  };
  var sortKey = 'site_id', sortDir = 1;
  var COLS = [
    ['site_id', 'Site', function (s) { return s.site_id; }],
    ['cls', 'Class', function (s) { return LABELS[s.site_class][0]; }],
    ['grp', 'Group', function (s) { return s.group === 'gap' ? 'quiet in 2025' : 'persistent'; }],
    ['months', 'VIIRS active months', function (s) { return s.summary.viirs ? s.summary.viirs.active_months_year : -1; }, true],
    ['nights', 'VIIRS nights', function (s) { return s.summary.viirs ? s.summary.viirs.nights_year : -1; }, true],
    ['gap', 'Gap months', function (s) { return s.summary.viirs && s.summary.viirs.has_gap ? s.summary.viirs.gap_months : 0; }, true],
    ['assess', 'S2 assessable', function (s) { return s.summary.s2_assessable; }, true],
    ['hot', 'S2 hot spots', function (s) { return s.summary.s2_hot_spot_scenes; }, true],
    ['plume', 'Plume cand.', function (s) { return s.summary.s2_plume_candidate_scenes; }, true]
  ];
  function buildTable() {
    var q = el('tbl-q'); if (!q) return;
    var head = el('tbl').tHead;
    head.innerHTML = '<tr>' + COLS.map(function (c) { return '<th class="' + (c[3] ? 'num' : '') + '" aria-sort="' + (c[0] === sortKey ? (sortDir > 0 ? 'ascending' : 'descending') : 'none') + '"><button data-k="' + c[0] + '">' + c[1] + (c[0] === sortKey ? (sortDir > 0 ? ' &#9650;' : ' &#9660;') : '') + '</button></th>'; }).join('') + '</tr>';
    head.querySelectorAll('button').forEach(function (b) { b.onclick = function () { sortDir = sortKey === b.dataset.k ? -sortDir : 1; sortKey = b.dataset.k; buildTable(); }; });
    var col = COLS.filter(function (c) { return c[0] === sortKey; })[0], term = q.value.toLowerCase();
    var rows = data.sites.filter(function (s) { return !term || (s.site_id + ' ' + LABELS[s.site_class][0]).toLowerCase().indexOf(term) >= 0; });
    rows.sort(function (a, b) { var x = col[2](a), y = col[2](b); return (x < y ? -1 : x > y ? 1 : 0) * sortDir; });
    el('tbl-n').textContent = rows.length + ' of ' + data.sites.length + ' sites';
    el('tbl').tBodies[0].innerHTML = rows.map(function (s) {
      return '<tr class="row" tabindex="0" data-id="' + esc(s.site_id) + '">' + COLS.map(function (c) {
        var v = c[2](s); if (c[0] === 'cls') v = '<span class="chip" style="background:' + COLORS[s.site_class] + '"></span>' + esc(v) + (isConflict(s) ? ' <span title="S2 hot spot during the VIIRS gap">(conflicting evidence)</span>' : ''); else if (c[3] && v < 0) v = 'n/a'; else v = esc(v);
        return '<td class="' + (c[3] ? 'num' : '') + '">' + v + '</td>';
      }).join('') + '</tr>';
    }).join('');
    el('tbl').tBodies[0].querySelectorAll('tr').forEach(function (tr) {
      var go = function () { location.hash = '#/site/' + tr.dataset.id; };
      tr.onclick = go; tr.onkeydown = function (e) { if (e.key === 'Enter') go(); };
    });
    q.oninput = buildTable;
  }
  PAGES.method = function () {
    var cfg = (data.meta.config || {}), vc = (data.meta.viirs && data.meta.viirs.config && data.meta.viirs.config.viirs) || {}, sc = (data.meta.s2 && data.meta.s2.config && data.meta.s2.config.s2) || {};
    return '<h1 id="page-title">How it works</h1><p class="muted">Known flare sites are checked against two free satellite sources. Each site and date gets a label that marks a candidate for review.</p>' +
      '<ol class="steps">' +
      '<li><b>Site list.</b> ' + data.sites.length + ' sites from the EOG VIIRS Nightfire annual catalogue (MYC25Q4). The catalogue has no onshore flag, so onshore is tested from the Sentinel-2 water fraction.</li>' +
      '<li><b>Night heat (NASA FIRMS VIIRS 375 m).</b> Detections within ' + (vc.match_radius_m || 750) + ' m of a site count as a detection night. A month is active with at least ' + (vc.active_min_nights || 2) + ' nights. A site is persistent when at least ' + (vc.persist_min_active || 5) + ' of the previous ' + (vc.persist_window_months || 6) + ' usable months were active.</li>' +
      '<li><b>Sustained gap.</b> After a persistent window, ' + (vc.gap_min_months || 3) + ' or more usable months with no activity start a gap. The gap continues until heat returns. A month is usable only if at least ' + Math.round(100 * (vc.region_min_share || .5)) + '% of ' + ((data.meta.viirs && data.meta.viirs.n_control_sites) || '') + ' control sites were seen that month, so regional cloud does not create false gaps.</li>' +
      '<li><b>Daytime check (Sentinel-2 L2A).</b> Shortwave infrared bands B11 and B12 are read around each site. A scene is assessable only if cloud and shadow are at most ' + Math.round(100 * (sc.max_cloud_fraction || .2)) + '%, water at most ' + Math.round(100 * (sc.max_water_fraction || .5)) + '%, and the surface is bright enough in SWIR.</li>' +
      '<li><b>Hot spot.</b> B12 z-score of at least ' + (sc.hot_z || 5) + ' against the local background, B12 rise of at least ' + (sc.hot_min_delta || .03) + ', and a flame-like B12/B11 ratio or B12 saturation.</li>' +
      '<li><b>Methane screen.</b> A simplified multi-band screen against same-tile reference scenes, in the spirit of Varon et al. (2021, Atmos. Meas. Tech. 14, 2771, doi:10.5194/amt-14-2771-2021). It is not their retrieval and gives no emission rate. A flag needs at least ' + (sc.plume_min_pixels || 12) + ' connected pixels and agreement from at least ' + (sc.ref_agree || 2) + ' references.</li>' +
      '<li><b>Label.</b> Hot spot gives BURNING. Plume screen gives PLUME_CANDIDATE. Otherwise the VIIRS month decides: active is BURNING, in a gap is DARK_CANDIDATE, unusable is NOT_ASSESSABLE. Assessable with nothing to flag is NO_FLAG.</li></ol>' +
      '<div class="callout">Rules were changed once after seeing real VIIRS output: unusable months are skipped in the persistence window, and a gap continues until heat returns. This is disclosed in the README.</div>' +
      '<h2>Classes</h2><ul class="legend">' + ORDER.map(function (c) { return '<li><span class="dot" style="background:' + COLORS[c] + '"></span><div><b>' + esc(LABELS[c][0]) + '</b><span class="small muted">' + esc(LABELS[c][1]) + '</span></div></li>'; }).join('') + '</ul>' +
      '<p><a class="btn" href="https://github.com/Gidoty/dark-flare-hunt#method" target="_blank" rel="noopener">Full method in the README &#8599;</a></p>';
  };
  PAGES.data = function () {
    var m = data.meta;
    var files = [
      ['data/sites_results.csv', 'Site and scene results (CSV)', 'One row per site and scene or month, with labels and evidence.'],
      ['data/sites_results.json', 'Site and scene results (JSON)', 'The file this map reads. Includes monthly VIIRS timelines.'],
      ['data/viirs_monthly.csv', 'VIIRS monthly detection nights (CSV)', 'Nights per site and month, with regional usability.'],
      ['data/s2_scenes.csv', 'Sentinel-2 scene metrics (CSV)', 'Per scene: cloud, water, B11/B12 statistics, links to the source item.'],
      ['data/validation.json', 'Validation summary (JSON)', 'Counts and Wilson intervals behind the Results page.']
    ];
    return '<h1 id="page-title">Data and downloads</h1><p class="muted">Built ' + esc(m.built) + '. Every value traces back to the sources below.</p>' +
      '<div class="dl">' + files.map(function (f) { return '<a class="card" href="' + f[0] + '" download><b>' + f[1] + '</b><div class="small muted">' + f[2] + '</div></a>'; }).join('') + '</div>' +
      '<h2>Sources and licences</h2><div class="tablewrap"><table class="tbl"><thead><tr><th>Source</th><th>Use</th><th>Licence</th></tr></thead><tbody>' +
      '<tr><td><a href="https://doi.org/10.5281/zenodo.23091822" target="_blank" rel="noopener">EOG VIIRS Nightfire MYC25Q4</a> (Zenodo)</td><td>Site list</td><td>CC BY-NC 4.0, non-commercial</td></tr>' +
      '<tr><td><a href="https://firms.modaps.eosdis.nasa.gov/" target="_blank" rel="noopener">NASA FIRMS</a> VIIRS 375 m</td><td>Night heat detections</td><td>NASA open data policy</td></tr>' +
      '<tr><td><a href="https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a" target="_blank" rel="noopener">Sentinel-2 L2A</a> via Planetary Computer</td><td>Daytime SWIR imagery</td><td>Copernicus open licence. Contains modified Copernicus Sentinel data.</td></tr>' +
      '<tr><td><a href="https://s2maps.eu" target="_blank" rel="noopener">Sentinel-2 cloudless 2024</a> (EOX)</td><td>Satellite basemap</td><td>Free for non-commercial use with attribution. Contains modified Copernicus Sentinel data 2024.</td></tr>' +
      '<tr><td>OpenStreetMap, OpenTopoMap</td><td>Basemaps</td><td>ODbL, CC-BY-SA. Attribution on the map.</td></tr>' +
      '<tr><td>Leaflet 1.9.4</td><td>Map library</td><td>BSD-2</td></tr></tbody></table></div>' +
      '<p class="small muted">Exact URLs and access dates are in <a href="https://github.com/Gidoty/dark-flare-hunt/blob/main/DATA_SOURCES.md" target="_blank" rel="noopener">DATA_SOURCES.md</a>. Because the site list is CC BY-NC, derived site results are for non-commercial use. The code is MIT.</p>';
  };
  PAGES.about = function () {
    return '<h1 id="page-title">About and limitations</h1><div class="callout"><b>This is a prototype.</b> It covers ' + data.sites.length + ' sites and one year, only ' + sceneCounts().assessable + ' of ' + sceneCounts().total + ' Sentinel-2 scenes were assessable, and nothing here is validated against operator data.</div>' +
      '<p>Dark Flare Hunt is an open prototype that checks known onshore gas flare sites in the Niger Delta against free satellite data. It labels sites as <em>candidates for review</em>. It makes no claim about any company or person, and no operator is named.</p>' +
      '<div class="callout"><b>A flag is a reason to look, not a finding.</b> A site can be dark because it is shut in, under maintenance or decommissioned.</div>' +
      '<h2>Limitations</h2><ul>' + LIMITS.map(function (t) { return '<li>' + esc(t) + '</li>'; }).join('') + '</ul>' +
      '<h2>Project</h2><p>Code, tests, method and data notes are in the public repository: <a href="https://github.com/Gidoty/dark-flare-hunt" target="_blank" rel="noopener">github.com/Gidoty/dark-flare-hunt</a>. Code is MIT licensed. Site list data is CC BY-NC 4.0.</p>' +
      '<p>Maintainer: Gideon Owhonda. Feedback and corrections are welcome through GitHub issues.</p>';
  };

  /* ---------- routing ---------- */
  var allPts = [], wasSite = false;
  function route() {
    var h = (location.hash || '#/').replace(/^#\/?/, ''), parts = h.split('/'), name = parts[0] || 'map';
    openMenu(false, true);
    document.querySelectorAll('.menu-list a[data-route]').forEach(function (a) { a.classList.toggle('on', a.dataset.route === (PAGES[name] ? name : 'map')); });
    var pg = el('page');
    if (PAGES[name]) {
      el('page-body').innerHTML = PAGES[name]() + '<p class="site-foot">Candidates for review only. Sites: EOG VIIRS Nightfire (CC BY-NC 4.0). Heat: NASA FIRMS. Imagery: contains modified Copernicus Sentinel data.</p>';
      pg.hidden = false; pg.scrollTop = 0; document.title = 'Dark Flare Hunt: ' + (el('page-title') ? el('page-title').textContent : name);
      return;
    }
    pg.hidden = true; document.title = 'Dark Flare Hunt: Niger Delta flare sites checked against open satellite data';
    if (name === 'site' && parts[1] && data.sites.some(function (s) { return s.site_id === parts[1]; })) {
      var site = data.sites.filter(function (s) { return s.site_id === parts[1]; })[0];
      if (!visible(site)) { opts.classes[site.site_class] = true; var cb = document.querySelector('[data-class=' + site.site_class + ']'); if (cb) cb.checked = true; opts.group = 'all'; opts.conflict = false; applyOpts(); }
      select(parts[1]); map.setView([site.lat, site.lon], Math.max(map.getZoom(), 12));
    } else { overview(); if (wasSite) map.fitBounds(allPts, {padding: [40, 40]}); }
    wasSite = (name === 'site');
  }

  function init(d) {
    data = d;
    if (/NOT RUN/i.test(d.meta.viirs_status || '')) {
      var b = el('banner'); b.hidden = false;
      b.textContent = 'Partial build: the VIIRS night-heat stage has not been run, so BURNING and DARK_CANDIDATE labels from VIIRS are not available. Sentinel-2 results are real.';
    }
    map = L.map('map', {zoomControl: true, minZoom: 6});
    setBase('osm');
    var pts = [];
    d.sites.forEach(function (s) {
      var m = L.circleMarker([s.lat, s.lon], {radius: 9, fillColor: COLORS[s.site_class], fillOpacity: .95, color: '#3b4650', weight: 1.5})
        .bindTooltip(s.site_id + ': ' + LABELS[s.site_class][0]);
      m.on('click', function () { location.hash = '#/site/' + s.site_id; });
      markers[s.site_id] = m; pts.push([s.lat, s.lon]); allPts.push([s.lat, s.lon]);
    });
    buildMenu(); applyOpts();
    map.fitBounds(pts, {padding: [40, 40]});
    el('sheet-toggle').onclick = function () {
      var c = panel.classList.toggle('collapsed'); el('sheet-toggle').setAttribute('aria-expanded', String(!c));
      setTimeout(function () { map.invalidateSize(); }, 250);
    };
    el('menu-btn').onclick = function () { openMenu(true); };
    el('menu-close').onclick = function () { openMenu(false); };
    el('scrim').onclick = function () { openMenu(false); };
    el('page-close').onclick = function () { location.hash = '#/'; };
    document.addEventListener('keydown', function (e) {
      if (e.key !== 'Escape') return;
      if (!el('menu').hidden) openMenu(false); else if (!el('page').hidden) location.hash = '#/';
    });
    el('search').addEventListener('change', function () {
      var v = this.value.trim(); if (data.sites.some(function (s) { return s.site_id === v; })) { location.hash = '#/site/' + v; this.value = ''; this.blur(); }
    });
    window.addEventListener('hashchange', route);
    // Fetch validation in the background; the map works without it.
    fetch('data/validation.json').then(function (r) { return r.ok ? r.json() : null; }).then(function (v) { validation = v; if (!el('page').hidden) route(); }).catch(function () {});
    route();
  }

  fetch('data/sites_results.json').then(function (r) {
    if (!r.ok) throw new Error('HTTP ' + r.status); return r.json();
  }).then(init).catch(function (e) {
    panelBody.innerHTML = '<h2>Data not available</h2><p>Could not load data/sites_results.json (' + esc(e.message) + '). Nothing is shown rather than anything made up.</p>';
  });
})();
