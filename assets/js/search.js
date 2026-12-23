// Search over the per-year indexes, newest year first, loading each one once.
(function () {
  var PAGE = 50;
  var form = document.getElementById('search');
  var status = document.getElementById('search-status');
  var list = document.getElementById('search-results');
  var more = document.getElementById('search-more');
  var years = JSON.parse(document.getElementById('search-years').textContent);
  var loaded = {};
  var run = 0;
  var found = [];
  var shown = 0;
  var terms = [];

  function load(entry) {
    if (!loaded[entry.year]) {
      loaded[entry.year] = fetch(entry.url).then(function (response) {
        if (!response.ok) throw new Error('HTTP ' + response.status);
        return response.json();
      });
      loaded[entry.year].catch(function () { delete loaded[entry.year]; });
    }
    return loaded[entry.year];
  }

  function parse(query) {
    return (query.toLowerCase().match(/"[^"]+"|[^\s"]+/g) || []).map(function (term) {
      return term.replace(/"/g, '').trim();
    }).filter(Boolean);
  }

  // Text only, never HTML: posts are untrusted input here as everywhere else.
  function snippet(text) {
    var node = document.createElement('p');
    var lower = text.toLowerCase();
    var first = Math.max(0, Math.min.apply(null, terms.map(function (t) { return lower.indexOf(t); })) - 80);
    var end = Math.min(text.length, first + 280);
    var at = first;
    if (first > 0) node.append('… ');
    while (at < end) {
      var next = end, hit = '';
      terms.forEach(function (term) {
        var i = lower.indexOf(term, at);
        if (i >= 0 && i < next) { next = i; hit = term; }
      });
      node.append(text.slice(at, next));
      if (!hit) break;
      var mark = document.createElement('mark');
      mark.textContent = text.slice(next, next + hit.length);
      node.append(mark);
      at = next + hit.length;
    }
    if (end < text.length) node.append(' …');
    return node;
  }

  function showMore() {
    found.slice(shown, shown + PAGE).forEach(function (item) {
      var row = document.createElement('li');
      var link = document.createElement('a');
      link.href = item.u;
      link.textContent = new Date(item.d + 'T00:00:00Z').toLocaleDateString('en-US', {
        year: 'numeric', month: 'long', day: 'numeric', timeZone: 'UTC'
      });
      row.append(link);
      if (item.w) {
        var warning = document.createElement('p');
        warning.textContent = 'Content warning: ' + item.w;
        row.append(warning);
      } else {
        row.append(snippet(item.t));
      }
      list.append(row);
    });
    shown = Math.min(found.length, shown + PAGE);
    more.hidden = shown >= found.length;
  }

  async function search() {
    var mine = ++run;
    var failed = [];
    terms = parse(form.q.value);
    found = [];
    shown = 0;
    list.textContent = '';
    more.hidden = true;
    if (!terms.length) { status.textContent = ''; return; }
    var chosen = years.filter(function (entry) { return !form.year.value || entry.year === form.year.value; });
    status.textContent = 'Searching…';
    var requests = chosen.map(function (entry) {
      return load(entry).catch(function () { failed.push(entry.year); return []; });
    });
    for (var i = 0; i < requests.length; i++) {
      var items = await requests[i];
      if (mine !== run) return;
      found = found.concat(items.filter(function (item) {
        var text = item.t.toLowerCase();
        return terms.every(function (term) { return text.indexOf(term) >= 0; });
      }));
      if (shown < PAGE) showMore();
    }
    more.hidden = shown >= found.length;
    status.textContent = (found.length ? found.length + (found.length === 1 ? ' post' : ' posts') : 'No posts found') +
      (failed.length ? '. Could not load ' + failed.join(', ') + '; try again.' : '');
  }

  var params = new URLSearchParams(location.search);
  form.q.value = params.get('q') || '';
  form.year.value = params.get('year') || '';
  if (form.year.selectedIndex < 0) form.year.value = '';
  form.hidden = false;
  form.addEventListener('submit', function (event) {
    event.preventDefault();
    var query = new URLSearchParams({ q: form.q.value });
    if (form.year.value) query.set('year', form.year.value);
    history.replaceState(null, '', '?' + query);
    search();
  });
  more.addEventListener('click', showMore);
  if (form.q.value) search(); else form.q.focus();
})();
