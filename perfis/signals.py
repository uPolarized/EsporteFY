import logging

import requests
from allauth.socialaccount.models import SocialAccount
from allauth.socialaccount.signals import social_account_added
from django.contrib.auth.models import User
from django.contrib.auth.signals import user_logged_in
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.utils import timezone

from app.redis_utils import publish_to_redis
from app.utils import get_client_ip
from esportefy.context_processors import build_ws_session_fingerprint

from .models import AccountLoginEvent, Perfil, UserPrivacySettings

logger = logging.getLogger(__name__)

MAX_FOTO_REMOTA_BYTES = 5 * 1024 * 1024


def _build_login_greeting_popup(username):
    now = timezone.localtime(timezone.now())
    hour = now.hour

    if hour < 12:
        return {
            'title': f'Bom dia, {username}',
            'message': 'Partiu marcar uma partida hoje?',
            'icon': 'bi-sun-fill',
            'cta_label': 'Abrir feed',
            'cta_url': '/feed/',
            'variant': 'morning',
        }

    if hour < 18:
        return {
            'title': f'Boa tarde, {username}',
            'message': 'Bora achar uma partida agora?',
            'icon': 'bi-brightness-high-fill',
            'cta_label': 'Abrir feed',
            'cta_url': '/feed/',
            'variant': 'afternoon',
        }

    return {
        'title': f'Boa noite, {username}',
        'message': 'Noite perfeita pra jogar mais uma.',
        'icon': 'bi-moon-stars-fill',
        'cta_label': 'Abrir feed',
        'cta_url': '/feed/',
        'variant': 'night',
    }


@receiver(user_logged_in)
def registrar_evento_login(sender, request, user, **kwargs):
    ip = get_client_ip(request)
    user_agent = (request.META.get('HTTP_USER_AGENT') or '')[:255] if request else ''

    login_method = AccountLoginEvent.LOGIN_METHOD_PASSWORD
    if user.socialaccount_set.exists():
        login_method = AccountLoginEvent.LOGIN_METHOD_SOCIAL

    AccountLoginEvent.objects.create(
        user=user,
        ip_address=ip,
        user_agent=user_agent,
        login_method=login_method,
    )

    if request is not None and hasattr(request, 'session'):
        request.session['login_greeting_popup'] = _build_login_greeting_popup(user.username)


@receiver(user_logged_in)
def garantir_privacidade_ao_logar(sender, request, user, **kwargs):
    UserPrivacySettings.objects.get_or_create(user=user)


@receiver(user_logged_in)
def iniciar_two_factor_login(sender, request, user, **kwargs):
    """Ativa desafio 2FA no login real quando two_factor_email_enabled=True."""
    if request is None or not hasattr(request, 'session'):
        return

    # client.force_login() nos testes utiliza HttpRequest() sintético sem path.
    if not getattr(request, 'path', ''):
        return

    privacy = getattr(user, 'privacy_settings', None)
    if not getattr(privacy, 'two_factor_email_enabled', False):
        return

    from app.views import issue_login_two_factor_code

    request.session['2fa_login_pending'] = True
    try:
        issue_login_two_factor_code(request, user)
    except Exception:
        logger.exception('Falha ao enviar código 2FA no login do usuário %s', user.pk)


@receiver(post_save, sender=User)
def garantir_privacidade_ao_criar_usuario(sender, instance, created, **kwargs):
    if created and not kwargs.get('raw'):
        UserPrivacySettings.objects.get_or_create(user=instance)


def _baixar_imagem_remota(url, max_bytes=MAX_FOTO_REMOTA_BYTES):
    """Baixa uma imagem com limite de tamanho. Retorna os bytes ou None."""
    if not url or not str(url).startswith('https://'):
        return None
    response = requests.get(url, timeout=8, stream=True)
    try:
        if response.status_code != 200:
            return None
        if not (response.headers.get('Content-Type') or '').lower().startswith('image/'):
            return None
        conteudo = response.raw.read(max_bytes + 1, decode_content=True)
        if len(conteudo) > max_bytes:
            return None
        return conteudo
    finally:
        response.close()


@receiver(social_account_added)
def puxar_foto_google(request, sociallogin, **kwargs):
    if 'google' not in sociallogin.account.provider:
        return

    user = sociallogin.user
    picture_url = sociallogin.account.extra_data.get('picture')
    if not picture_url:
        return

    try:
        conteudo = _baixar_imagem_remota(picture_url)
        if conteudo:
            perfil, _ = Perfil.objects.get_or_create(user=user)
            perfil.foto.save(f"google_avatar_{user.username}.jpg", ContentFile(conteudo), save=True)
    except Exception:
        logger.warning('Não foi possível baixar a foto do Google', exc_info=True)


@receiver(user_logged_in)
def verificar_foto_google_login(sender, request, user, **kwargs):
    if not hasattr(user, 'perfil'):
        return

    foto_nome = user.perfil.foto.name if user.perfil.foto else ""

    if foto_nome and "default" not in foto_nome:
        try:
            if user.perfil.foto.storage.exists(foto_nome):
                return
        except Exception:
            logger.debug('Falha ao checar existência da foto de perfil %s', foto_nome, exc_info=True)
            return

    try:
        contas_sociais = SocialAccount.objects.filter(user=user)
        google_account = next((acc for acc in contas_sociais if 'google' in acc.provider.lower()), None)

        if not google_account:
            return

        picture_url = google_account.extra_data.get('picture') or google_account.extra_data.get('avatar_url')

        conteudo = _baixar_imagem_remota(picture_url)
        if conteudo:
            user.perfil.foto.save(f"google_avatar_{user.username}.jpg", ContentFile(conteudo), save=True)
    except Exception:
        logger.warning('Erro ao atualizar foto Google no login', exc_info=True)


def restaurar_foto_google_por_caminho(foto_rel_path):
    """Restaura avatar do Google no disco ou retorna a URL HTTPS para redirect."""
    rel = (foto_rel_path or '').replace('\\', '/').lstrip('/')
    if not rel.startswith('fotos_perfil/') or 'default' in rel or '..' in rel:
        return False, None

    miss_key = f"google_foto_miss:{rel}"
    if cache.get(miss_key):
        return False, None

    picture_url = None
    try:
        perfil = Perfil.objects.select_related('user').filter(foto=rel).first()
        if not perfil:
            cache.set(miss_key, 1, 300)
            return False, None

        if perfil.foto.storage.exists(rel):
            return True, None

        contas_sociais = SocialAccount.objects.filter(user=perfil.user)
        google_account = next((acc for acc in contas_sociais if 'google' in acc.provider.lower()), None)
        if not google_account:
            cache.set(miss_key, 1, 300)
            return False, None

        raw_url = google_account.extra_data.get('picture') or google_account.extra_data.get('avatar_url')
        if not raw_url or not str(raw_url).startswith('https://'):
            cache.set(miss_key, 1, 300)
            return False, None
        picture_url = str(raw_url)

        conteudo = _baixar_imagem_remota(picture_url)
        if not conteudo:
            return False, picture_url

        saved = perfil.foto.storage.save(rel, ContentFile(conteudo))
        if saved and saved != rel:
            Perfil.objects.filter(pk=perfil.pk).update(foto=saved)
        return True, None
    except Exception:
        logger.warning('Falha ao restaurar foto Google (%s)', rel, exc_info=True)
        if picture_url:
            return False, picture_url
        cache.set(miss_key, 1, 60)
        return False, None


@receiver(user_logged_in)
def clear_other_sessions(sender, request, user, **kwargs):
    """Encerra outras sessões ativas do mesmo usuário usando fingerprint HMAC (sem expor session_key)."""
    current_key = None
    if request is not None and hasattr(request, 'session'):
        current_key = request.session.session_key
        if not current_key:
            try:
                request.session.save()
                current_key = request.session.session_key
            except Exception:
                logger.debug('Não foi possível persistir chave da sessão atual', exc_info=True)

    exclude_fingerprint = build_ws_session_fingerprint(current_key)

    for db_session in Session.objects.filter(expire_date__gte=timezone.now()):
        if current_key and db_session.session_key == current_key:
            continue

        try:
            data = db_session.get_decoded()
        except Exception:
            logger.debug('Sessão corrompida ignorada ao limpar sessões concorrentes', exc_info=True)
            continue

        if str(data.get('_auth_user_id')) == str(user.id):
            old_fingerprint = build_ws_session_fingerprint(db_session.session_key)
            if old_fingerprint:
                publish_to_redis(
                    f"notifications_session_{old_fingerprint}",
                    {
                        "type": "force_logout",
                        "mensagem": "Sua conta foi acessada em outro dispositivo.",
                        "exclude_session": exclude_fingerprint,
                    },
                )
            db_session.delete()
