(function () {
  var el = document.querySelector('.webmentions-live');
  if (!el) return;
  var target = el.dataset.target;
  var known = parseInt(el.dataset.known, 10) || 0;

  // jf2 rather than the older json shape: it is what the docs recommend and
  // what the build-time puller already parses, so both halves agree on
  // field names.
  var url =
    'https://webmention.io/api/mentions.jf2?per-page=100&target=' +
    encodeURIComponent(target);

  fetch(url)
    .then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    })
    .then(function (data) {
      var all = (data && data.children) || [];
      if (all.length <= known) {
        // The static render is already current. Saying "0 new" would be
        // noise on every page of the site.
        return;
      }
      var fresh = all.length - known;
      el.textContent =
        fresh + ' more ' + (fresh === 1 ? 'mention has' : 'mentions have') +
        ' arrived since this page was built.';
      el.hidden = false;
    })
    .catch(function () {
      // webmention.io down, offline, or blocked by an extension. The static
      // counts above are still correct, so failing silently is right —
      // an error message would be about our infrastructure, not their post.
    });
})();
