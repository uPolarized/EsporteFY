document.addEventListener('DOMContentLoaded', () => {
  if (new URLSearchParams(location.search).get('focus') !== 'bairro') return;
  const field = document.querySelector('select[name="bairro_base"]');
  if (!field) return;
  field.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'center' });
  field.focus({ preventScroll: true });
});
