// panel.js — the parsimony-3d gallery page.
//
// A roomy, full-area page (mode: "page", so it owns the main content area):
// a scrollable rail of every saved 3D pack in the workspace on the left, and a
// large viewer surface on the right that embeds the selected pack full-area in
// the bundled parsimony three.js viewer. This replaces the per-study 640px
// embeds on the Analyses tab — the whole point is room to see the cell.
//
// Data comes from this plugin's own route, /api/plugins/parsimony-3d/packs
// (ctx.api('/packs')), whose discovery mirrors core's /api/saved-visualizations,
// so pack_url is exactly the URL the workbench serves each pack at. The viewer
// is the workbench's generic contributed-viewer route for the bundle package
// the /packs response names (viva_parsimony):
//   /contributed-viewer/<pkg>/index.html?file=<pack_url>
(function (global) {
  'use strict';

  function basePath() {
    if (global.DataSource && typeof global.DataSource.basePath === 'function') {
      return global.DataSource.basePath() || '';
    }
    return (global.__DASH_CONFIG__ && global.__DASH_CONFIG__.basePath) || '';
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function fmtCount(n) {
    if (n == null) return '';
    try { return Number(n).toLocaleString() + ' instances'; } catch (e) { return n + ' instances'; }
  }

  function viewerSrc(pkg, packUrl) {
    var base = basePath();
    return base + '/contributed-viewer/' + encodeURIComponent(pkg) +
      '/index.html?file=' + encodeURIComponent(base + packUrl);
  }

  function render(ctx, data) {
    var packs = (data && data.packs) || [];
    var pkg = (data && data.viewer_package) || 'viva_parsimony';
    var el = ctx.el;

    if (!packs.length) {
      el.innerHTML =
        '<div class="p3d-empty">' +
        '<h2>No 3D packed-cell scenes yet</h2>' +
        '<p>Saved packs appear here automatically. A parsimony packing composite ' +
        'writes <code>studies/&lt;study&gt;/viz/3d/&lt;name&gt;.pack.json</code> ' +
        '(plus a <code>.meta.json</code> sidecar and <code>meshes/</code>), and this ' +
        'gallery lists every one across the workspace.</p>' +
        '</div>';
      return;
    }

    var items = packs.map(function (p, i) {
      var sub = [];
      if (p.study) sub.push('study: ' + esc(p.study));
      if (p.n_placed) sub.push(fmtCount(p.n_placed));
      return '<li class="p3d-item" role="tab" tabindex="0" data-i="' + i + '">' +
        '<span class="p3d-name">' + esc(p.name || '3D model') + '</span>' +
        (sub.length ? '<span class="p3d-sub">' + sub.join(' · ') + '</span>' : '') +
        '</li>';
    }).join('');

    el.innerHTML =
      '<div class="p3d-root">' +
        '<aside class="p3d-rail">' +
          '<div class="p3d-rail-head">3D Cells<span class="p3d-badge">' + packs.length + '</span></div>' +
          '<ul class="p3d-list" role="tablist">' + items + '</ul>' +
        '</aside>' +
        '<section class="p3d-stage">' +
          '<div class="p3d-stage-head">' +
            '<strong class="p3d-stage-title"></strong>' +
            '<a class="p3d-open" target="_blank" rel="noopener" title="Open full-window in a new tab" hidden>Open ↗</a>' +
          '</div>' +
          '<div class="p3d-frame-wrap"><iframe class="p3d-frame" title="Parsimony 3D viewer"></iframe></div>' +
        '</section>' +
      '</div>';

    var list = el.querySelector('.p3d-list');
    var frame = el.querySelector('.p3d-frame');
    var title = el.querySelector('.p3d-stage-title');
    var openLink = el.querySelector('.p3d-open');

    function select(i) {
      var p = packs[i];
      if (!p) return;
      var src = viewerSrc(pkg, p.pack_url);
      frame.src = src;
      title.textContent = p.name || '3D model';
      openLink.href = src;
      openLink.hidden = false;
      Array.prototype.forEach.call(list.children, function (li) {
        li.classList.toggle('active', String(li.getAttribute('data-i')) === String(i));
      });
    }

    list.addEventListener('click', function (e) {
      var li = e.target.closest('.p3d-item');
      if (li) select(Number(li.getAttribute('data-i')));
    });
    list.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' && e.key !== ' ') return;
      var li = e.target.closest('.p3d-item');
      if (li) { e.preventDefault(); select(Number(li.getAttribute('data-i'))); }
    });

    select(0);  // show the first scene straight away
  }

  global.Parsimony3DPanel = function (ctx) {
    ctx.el.classList.add('p3d-host');
    ctx.el.innerHTML = '<div class="p3d-loading">Loading 3D scenes…</div>';
    ctx.api('/packs').then(function (data) {
      render(ctx, data);
    }).catch(function (err) {
      ctx.el.innerHTML = '<div class="p3d-empty"><h2>Could not load 3D scenes</h2><p>' +
        esc(err && err.message ? err.message : String(err)) + '</p></div>';
    });
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = { viewerSrc: viewerSrc };
  }
})(typeof window !== 'undefined' ? window : globalThis);
