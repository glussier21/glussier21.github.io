// Mobile menu + project filter. No dependencies.
(function () {
  var btn = document.querySelector('.menu-toggle');
  var nav = document.getElementById('nav');
  if (btn && nav) {
    btn.addEventListener('click', function () {
      var open = nav.classList.toggle('open');
      btn.setAttribute('aria-expanded', open);
    });
  }

  var filters = document.querySelector('.filters');
  if (!filters) return;
  var cards = document.querySelectorAll('.card');
  filters.addEventListener('click', function (e) {
    var b = e.target.closest('button');
    if (!b) return;
    filters.querySelectorAll('button').forEach(function (x) { x.classList.toggle('on', x === b); });
    var f = b.dataset.filter;
    cards.forEach(function (c) {
      c.hidden = f !== 'all' && c.dataset.tags.split('|').indexOf(f) === -1;
    });
  });
})();
