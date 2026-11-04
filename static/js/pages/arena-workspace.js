(() => {
  const desktop = matchMedia('(min-width: 992px)');
  const sections = document.querySelectorAll('[data-workspace-disclosure]');
  const adapt = () => sections.forEach(section => { section.open = desktop.matches; });
  adapt();
  desktop.addEventListener('change', adapt);
})();
