import os

from django.conf import settings
from django.contrib import admin
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from django.core.exceptions import SuspiciousFileOperation
from django.http import Http404, HttpResponseRedirect
from django.urls import include, path, re_path
from django.utils._os import safe_join
from django.views.static import serve as serve_static

from app.views import CustomSocialConnectionsView, EsporteFYConfirmEmailView
from perfis.signals import restaurar_foto_google_por_caminho

_BLOCKED_MEDIA_EXTENSIONS = (
    '.html',
    '.htm',
    '.xhtml',
    '.js',
    '.svg',
    '.xml',
)


def _serve_media(request, path, document_root=None):
    normalized = (path or '').replace('\\', '/').lstrip('/')
    if normalized.startswith('data_exports/') or '/data_exports/' in f'/{normalized}':
        raise Http404

    basename = os.path.basename(normalized).rstrip('. ').lower()
    if basename.endswith(_BLOCKED_MEDIA_EXTENSIONS):
        raise Http404

    root = document_root or settings.MEDIA_ROOT
    if normalized.startswith('fotos_perfil/') and root:
        try:
            full_path = safe_join(str(root), normalized)
        except SuspiciousFileOperation:
            raise Http404
        if not os.path.exists(full_path):
            restored, fallback_url = restaurar_foto_google_por_caminho(normalized)
            if not restored and fallback_url and str(fallback_url).startswith('https://'):
                return HttpResponseRedirect(fallback_url)

    response = serve_static(request, path, document_root=root)
    response['X-Content-Type-Options'] = 'nosniff'
    return response


urlpatterns = [
    path('admin/', admin.site.urls),
    path('accounts/confirm-email/<str:key>/', EsporteFYConfirmEmailView.as_view(), name='account_confirm_email'),
    path('accounts/3rdparty/', CustomSocialConnectionsView.as_view(), name='socialaccount_connections'),
    path('accounts/', include('allauth.urls')),
    path('', include('app.urls')),
    path('perfis/', include('perfis.urls')),
    path('partidas/', include('partidas.urls')),
    path('social/', include('social.urls')),
    path('api/quadras/', include('quadras.urls', namespace='api_quadras')),
]

if settings.DEBUG:
    urlpatterns += [path('__reload__/', include('django_browser_reload.urls'))]
    urlpatterns += staticfiles_urlpatterns()

if settings.SERVE_MEDIA:
    urlpatterns += [
        re_path(
            r'^%s(?P<path>.*)$' % settings.MEDIA_URL.lstrip('/'),
            _serve_media,
        ),
    ]
