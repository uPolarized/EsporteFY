document.addEventListener('DOMContentLoaded', () => {
  const form = document.getElementById('edit-profile-form');
  const bio = document.getElementById('profile-preview-bio');
  const sport = document.getElementById('profile-preview-sport');
  const avatar = document.getElementById('avatar-preview-live');
  if (!form || !bio || !avatar) return;
  const updateText = () => {
    bio.textContent = form.querySelector('[name="mini_bio"]')?.value.trim() || 'Sem biografia.';
    const field = form.querySelector('[name="esportes_preferidos"]');
    if (sport) {
      sport.textContent = field?.value && field.selectedOptions?.length ? field.selectedOptions[0].textContent : '';
      sport.hidden = !sport.textContent;
    }
  };
  const updateAvatar = () => {
    const hasImage = Boolean(avatar.getAttribute('src'));
    avatar.hidden = !hasImage;
    const initialEl = document.querySelector('.profile-preview__initial');
    if (initialEl) initialEl.hidden = hasImage;
    const button = form.querySelector('.remove-photo-btn');
    if (button) button.style.display = hasImage ? 'inline-flex' : 'none';
  };
  form.querySelectorAll('[data-profile-upload]').forEach(button => {
    button.addEventListener('click', () => document.getElementById(button.dataset.profileUpload)?.click());
  });
  form.addEventListener('input', updateText);
  form.addEventListener('change', updateText);
  new MutationObserver(updateAvatar).observe(avatar, { attributes:true, attributeFilter:['src'] });
  updateText();
  updateAvatar();
});
