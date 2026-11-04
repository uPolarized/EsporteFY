from django.contrib import admin
from django.urls import path, include, re_path
from django.http import Http404
from django.views.static import serve as serve_static
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.staticfiles.urls import staticfiles_urlpatterns
from app.views import EsporteFYConfirmEmailView
from app.views import CustomSocialConnectionsView

urlpatterns = [
    path('admin/', admin.site.urls),
    # Override de URL de confirmacao antes do allauth para redirecionar ao feed
    path('accounts/confirm-email/<str:key>/', EsporteFYConfirmEmailView.as_view(), name='account_confirm_email'),
    path('accounts/3rdparty/', CustomSocialConnectionsView.as_view(), name='socialaccount_connections'),
    path('accounts/', include('allauth.urls')),
    path('', include('app.urls')),
    path('perfis/', include('perfis.urls')),
    path('partidas/', include('partidas.urls')),
    path('social/', include('social.urls')),
    path('api/quadras/', include('quadras.urls', namespace='api_quadras')),
    
    # Você não incluiu as URLs de 'quadras' e 'conteudo'
    # Se você ainda as usa, adicione-as aqui:
    # path('quadras/', include('quadras.urls')),
    # path('conteudo/', include('conteudo.urls')),
]

# Endpoint usado pelo django-browser-reload; não é exposto em produção.
if settings.DEBUG:
    urlpatterns += [path('__reload__/', include('django_browser_reload.urls'))]

# Estaticos em DEBUG; uploads (midia) via Django quando SERVE_MEDIA.
if settings.DEBUG:
    # --- ESTA É A LINHA QUE FALTAVA ---
    # Ela serve o CSS, JS e imagens da sua pasta 'static'
    # (o runserver roda com --nostatic: assim os estaticos passam pelo GZipMiddleware)
    urlpatterns += staticfiles_urlpatterns()

if settings.SERVE_MEDIA:
        # Esta linha serve os uploads dos usuários (fotos de perfil, etc.)
        # As exportações de dados pessoais (LGPD) ficam de fora: só a view autenticada entrega.
        def _serve_media(request, path, document_root=None):
            if path.startswith('data_exports/'):
                raise Http404
            return serve_static(request, path, document_root=document_root)

        urlpatterns += [
            re_path(
                r'^%s(?P<path>.*)$' % settings.MEDIA_URL.lstrip('/'),
                _serve_media,
                {'document_root': settings.MEDIA_ROOT},
            ),
        ]
