function abrirModalAmigos() {
  const modal = document.getElementById('modalAmigos');
  if (!modal) return;
  modal.classList.add('open');
  const closeBtn = modal.querySelector('.fechar');
  if (closeBtn) closeBtn.focus();
}

function fecharModalAmigos() {
  const modal = document.getElementById('modalAmigos');
  if (!modal) return;
  modal.classList.remove('open');
}

window.addEventListener('click', function (e) {
  const modal = document.getElementById('modalAmigos');
  if (modal && e.target === modal) {
    fecharModalAmigos();
  }
});

document.addEventListener('keydown', function (e) {
  if (e.key === 'Escape') {
    const modal = document.getElementById('modalAmigos');
    if (modal && modal.classList.contains('open')) {
      fecharModalAmigos();
    }
  }
});

function ajustarOffsetBannerNavbar() {
  const profilePage = document.querySelector('.profile-page');
  const navbar = document.querySelector('nav.navbar');
  const banner = document.querySelector('.profile-banner-wrap');
  if (!profilePage || !navbar || !banner) return;

  profilePage.style.setProperty('--profile-nav-offset', '0px');

  const navRect = navbar.getBoundingClientRect();
  const bannerRect = banner.getBoundingClientRect();
  const overlap = Math.ceil(navRect.bottom - bannerRect.top);

  if (overlap > 0) {
    profilePage.style.setProperty('--profile-nav-offset', `${overlap}px`);
  }
}

function atualizarStatusAmigos() {
  const cards = document.querySelectorAll('.friend-card-sidebar[data-friend-id]');
  if (!cards.length) return;
  const ids = Array.from(cards).map((c) => c.dataset.friendId).join(',');
  fetch(`/perfis/api/status/?ids=${encodeURIComponent(ids)}`)
    .then((r) => (r.ok ? r.json() : {}))
    .then((data) => {
      for (const [userId, isOnline] of Object.entries(data)) {
        const badge = document.getElementById(`status-badge-${userId}`);
        if (badge) {
          badge.innerHTML = isOnline
            ? '<span class="status-dot status-online" title="Online agora" aria-label="Online agora"></span>'
            : '<span class="status-dot status-offline" title="Offline" aria-label="Offline"></span>';
        }
      }
    })
    .catch((err) => console.error('Erro ao atualizar status de amigos:', err));
}

window.addEventListener('DOMContentLoaded', function () {
  ajustarOffsetBannerNavbar();
  window.addEventListener('resize', ajustarOffsetBannerNavbar);
  window.setTimeout(ajustarOffsetBannerNavbar, 60);

  setInterval(() => {
    if (document.visibilityState !== 'visible') return;
    atualizarStatusAmigos();
  }, 30000);
  atualizarStatusAmigos();
});
