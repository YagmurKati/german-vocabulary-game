/* WortFlip shared theme v1 — use the existing preference key. */
(function () {
  'use strict';
  var key = 'wortspiel-ui-theme';
  var root = document.documentElement;
  var media = window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)');
  var german = (root.lang || '').toLowerCase().startsWith('de');
  var sessionChoice = null;
  var storageUnavailable = false;
  function saved() {
    try {
      if (!storageUnavailable) {
        var value = localStorage.getItem(key);
        return value === 'light' || value === 'dark' ? value : null;
      }
    } catch (e) { storageUnavailable = true; }
    return sessionChoice;
  }
  function apply(theme) {
    var dark = theme === 'dark';
    root.setAttribute('data-theme', theme);
    var meta = document.querySelector('meta[name="theme-color"]');
    var colors = document.querySelector('meta[name="color-scheme"]');
    if (meta) meta.setAttribute('content', dark ? '#121b34' : '#1a2854');
    if (colors) colors.setAttribute('content', theme);
    var toggle = document.getElementById('theme-toggle');
    var label = document.getElementById('theme-label');
    var icon = document.getElementById('theme-icon');
    var text = german
      ? (dark ? 'Heller Modus' : 'Dunkler Modus')
      : (dark ? 'Light mode' : 'Dark mode');
    if (toggle) {
      toggle.setAttribute('aria-pressed', String(dark));
      toggle.setAttribute('aria-label', german
        ? (dark ? 'Zum hellen Modus wechseln' : 'Zum dunklen Modus wechseln')
        : (dark ? 'Switch to light mode' : 'Switch to dark mode'));
      toggle.title = text;
    }
    if (label) label.textContent = text;
    if (icon) icon.textContent = dark ? '☀' : '☾';
  }
  function sync() {
    apply(saved() || (media && media.matches ? 'dark' : 'light'));
  }
  // Apply before the stylesheet and body render, to avoid a theme flash.
  sync();
  function bind() {
    var toggle = document.getElementById('theme-toggle');
    if (toggle) toggle.addEventListener('click', function () {
      var next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
      sessionChoice = next;
      try { localStorage.setItem(key, next); }
      catch (e) { storageUnavailable = true; }
      apply(next);
    });
    sync();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bind, {once:true});
  else bind();
  // Sync open tabs and the embedded 30-minute player.
  window.addEventListener('storage', function (e) { if (e.key === key || e.key === null) sync(); });
  window.addEventListener('pageshow', sync);
  window.addEventListener('focus', sync);
  if (media) {
    if (media.addEventListener) media.addEventListener('change', sync);
    else if (media.addListener) media.addListener(sync);
  }
})();
