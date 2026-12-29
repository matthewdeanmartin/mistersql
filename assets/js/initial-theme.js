(function (root, names) {
  var saved = null;
  try { saved = localStorage.getItem('mistersql-theme'); } catch (e) {}
  if (names.indexOf(saved) >= 0) root.dataset.theme = saved;
  else if (matchMedia('(prefers-color-scheme: dark)').matches) root.dataset.theme = 'night';
})(document.documentElement, JSON.parse(document.currentScript.dataset.themes));
