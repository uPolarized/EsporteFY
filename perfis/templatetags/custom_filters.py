import os
import time

from django import template
from django.conf import settings

register = template.Library()

_ASSET_VERSION = {'checked_at': 0.0, 'value': '0'}
_ASSET_DIRS = ('css', 'js')


def _latest_static_mtime():
    bases = list(getattr(settings, 'STATICFILES_DIRS', None) or [settings.STATIC_ROOT])
    app_static = settings.BASE_DIR / 'app' / 'static'
    if app_static not in bases:
        bases.append(app_static)

    latest = 0
    for base in bases:
        for sub in _ASSET_DIRS:
            target_dir = os.path.join(str(base), sub)
            if not os.path.isdir(target_dir):
                continue
            for root, _dirs, files in os.walk(target_dir):
                for name in files:
                    try:
                        latest = max(latest, int(os.stat(os.path.join(root, name)).st_mtime))
                    except OSError:
                        continue
    return latest


@register.simple_tag
def asset_version():
    """
    Versão dos arquivos CSS/JS = data da última alteração deles.
    """
    now = time.time()
    ttl = 3 if settings.DEBUG else 300
    if now - _ASSET_VERSION['checked_at'] > ttl:
        _ASSET_VERSION['value'] = str(_latest_static_mtime())
        _ASSET_VERSION['checked_at'] = now
    return _ASSET_VERSION['value']


@register.filter
def filename(value):
    """Retorna apenas o nome do arquivo de um caminho completo."""
    if value:
        return os.path.basename(str(value))
    return ''


@register.filter
def media_bust(url):
    """Adiciona query param de versão em blocos de 5 minutos para mídias."""
    if not url:
        return ''
    sep = '&' if '?' in str(url) else '?'
    return f"{url}{sep}v={int(time.time() // 300)}"
