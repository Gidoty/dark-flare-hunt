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
  var data, map, markers = {}, panelBody = el('panel-body'), panel = el('panel');

  function badge(c) { return '<span class="badge" style="background:' + COLORS[c] + (c === 'NO_FLAG' ? ';color:#1c2630' : '') + '">' + esc(LABELS[c][0]) + '</span>'; }

  function overview() {
    var m = data.meta, counts = m.site_class_counts || {}, n = data.sites.length;
    var h = '<h2>Niger Delta flare sites, ' + esc(m.year) + '</h2>' +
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
    el('back').onclick = function () { overview(); map.closePopup(); };
    var draw = function () {
      var only = el('onlyok').checked, rows = site.scenes.slice().sort(function (a, b) { return a.date < b.date ? 1 : -1; })
        .filter(function (r) { return !only || r.assessable; });
      if (!rows.length) { el('scene-list').innerHTML = '<p class="small muted">' + (only ? 'No assessable Sentinel-2 scenes in ' + esc(data.meta.year) + ' (cloud, water or low reflectance).' : 'No scenes.') + '</p>'; return; }
      var t = '<table class="scenes"><tr><th>Date</th><th>Class</th><th>Detail</th><th>Scene</th></tr>';
      rows.forEach(function (r) {
        var det = r.assessable ? ((r.hot ? 'SWIR hot spot' : 'no SWIR hot spot') + ' (z=' + (r.hot_z12 == null ? '-' : r.hot_z12) + '); ' + (r.plume_screen_run ? 'methane screen: ' + r.plume_refs_agree + ' of ' + r.plume_refs_used + ' references agree' : 'methane screen not run (too few clean references or too noisy)')) : esc(r.reason || 'not assessable') + ', cloud ' + Math.round(100 * (r.cloud_fraction || 0)) + '%';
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

  function init(d) {
    data = d;
    if (/NOT RUN/i.test(d.meta.viirs_status || '')) {
      var b = el('banner'); b.hidden = false;
      b.textContent = 'Partial build: the VIIRS night-heat stage has not been run, so BURNING and DARK_CANDIDATE labels from VIIRS are not available. Sentinel-2 results are real.';
    }
    map = L.map('map', {zoomControl: true, minZoom: 6});
    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 18, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'}).addTo(map);
    var pts = [];
    d.sites.forEach(function (s) {
      var m = L.circleMarker([s.lat, s.lon], {radius: 9, fillColor: COLORS[s.site_class], fillOpacity: .95, color: '#3b4650', weight: 1.5})
        .addTo(map).bindTooltip(s.site_id + ': ' + LABELS[s.site_class][0]);
      m.on('click', function () { select(s.site_id); });
      markers[s.site_id] = m; pts.push([s.lat, s.lon]);
    });
    map.fitBounds(pts, {padding: [40, 40]});
    overview();
    el('sheet-toggle').onclick = function () {
      var c = panel.classList.toggle('collapsed'); el('sheet-toggle').setAttribute('aria-expanded', String(!c));
      setTimeout(function () { map.invalidateSize(); }, 250);
    };
  }

  fetch('data/sites_results.json').then(function (r) {
    if (!r.ok) throw new Error('HTTP ' + r.status); return r.json();
  }).then(init).catch(function (e) {
    panelBody.innerHTML = '<h2>Data not available</h2><p>Could not load data/sites_results.json (' + esc(e.message) + '). Nothing is shown rather than anything made up.</p>';
  });
})();
