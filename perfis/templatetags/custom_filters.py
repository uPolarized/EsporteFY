from django import template
from django.conf import settings
import os
import time

register = template.Library()

_ASSET_VERSION = {'checked_at': 0.0, 'value': '0'}
_ASSET_DIRS = ('css', 'js')


def _latest_static_mtime():
    base = settings.STATICFILES_DIRS[0] if settings.STATICFILES_DIRS else settings.STATIC_ROOT
    latest = 0
    for sub in _ASSET_DIRS:
        for root, _dirs, files in os.walk(os.path.join(str(base), sub)):
            for name in files:
                try:
                    latest = max(latest, int(os.stat(os.path.join(root, name)).st_mtime))
                except OSError:
                    continue
    return latest


@register.simple_tag
def asset_version():
    """
    Versao dos arquivos CSS/JS = data da ultima alteracao deles.

    O valor so muda quando um arquivo muda, entao o navegador (principalmente no celular)
    reaproveita o cache entre as paginas. Em desenvolvimento a checagem se repete a cada
    poucos segundos; em producao, a cada 5 minutos.
    """
    now = time.time()
    ttl = 3 if settings.DEBUG else 300
    if now - _ASSET_VERSION['checked_at'] > ttl:
        _ASSET_VERSION['value'] = str(_latest_static_mtime())
        _ASSET_VERSION['checked_at'] = now
    return _ASSET_VERSION['value']

@register.filter
def filename(value):
    """Retorna apenas o nome do arquivo de um caminho completo"""
    if value:
        return os.path.basename(str(value))
    return ''


@register.filter
def media_bust(url):
    """Adiciona query param de versão para evitar cache agressivo em mídias (ex.: GIF animado).

    A versão muda a cada 5 minutos (e não a cada segundo, que obrigava o navegador a
    baixar todas as fotos de novo em cada página).
    """
    if not url:
        return ''
    sep = '&' if '?' in str(url) else '?'
    return f"{url}{sep}v={int(time.time() // 300)}"