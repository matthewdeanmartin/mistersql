// The theme picker. head/theme.html has already applied any saved choice.
(function () {
  var picker = document.querySelector('.theme-picker');
  var select = picker.querySelector('select');
  var root = document.documentElement;
  select.value = root.dataset.theme;
  select.addEventListener('change', function () {
    root.dataset.theme = select.value;
    try {
      localStorage.setItem('mistersql-theme', select.value);
    } catch (e) {
      // Storage is blocked. The choice still holds for this page.
    }
  });
  picker.hidden = false;
})();
