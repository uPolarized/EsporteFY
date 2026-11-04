from django.db.models.signals import m2m_changed, post_save
from django.dispatch import receiver
from django.contrib.auth.models import User
from django.contrib.auth.signals import user_logged_in
from django.contrib.sessions.models import Session
from django.utils import timezone
from .models import AccountLoginEvent, Perfil, UserPrivacySettings
from social.models import Atividade
from app.redis_utils import publish_to_redis
import logging
import requests
from django.core.files.base import ContentFile
from allauth.socialaccount.signals import social_account_added
from allauth.socialaccount.models import SocialAccount
from app.utils import get_client_ip

logger = logging.getLogger(__name__)

# Foto do Google: limite de tamanho (a resposta nao era limitada).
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
    # IP validado: um X-Forwarded-For invalido quebrava o login com erro de banco.
    ip = get_client_ip(request)
    user_agent = (request.META.get('HTTP_USER_AGENT') or '')[:255]

    login_method = AccountLoginEvent.LOGIN_METHOD_PASSWORD
    if user.socialaccount_set.exists():
        # Heurística: para ambiente allauth/social, registra como social se usuário possui conta social vinculada.
        login_method = AccountLoginEvent.LOGIN_METHOD_SOCIAL

    AccountLoginEvent.objects.create(
        user=user,
        ip_address=ip,
        user_agent=user_agent,
        login_method=login_method,
    )

    request.session['login_greeting_popup'] = _build_login_greeting_popup(user.username)


@receiver(user_logged_in)
def garantir_privacidade_ao_logar(sender, request, user, **kwargs):
    UserPrivacySettings.objects.get_or_create(user=user)


@receiver(post_save, sender=User)
def garantir_privacidade_ao_criar_usuario(sender, instance, created, **kwargs):
    if created:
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
    # Verifica se o login foi feito pelo Google (verifica se "google" está no nome)
    if 'google' not in sociallogin.account.provider:
        return

    user = sociallogin.user
    # A URL da foto de perfil fica na chave 'picture' do json do Google
    picture_url = sociallogin.account.extra_data.get('picture')
    if not picture_url:
        return

    try:
        conteudo = _baixar_imagem_remota(picture_url)
        if conteudo:
            # Busca o perfil do usuário (ou cria se por acaso não existir ainda)
            perfil, _ = Perfil.objects.get_or_create(user=user)
            perfil.foto.save(f"google_avatar_{user.username}.jpg", ContentFile(conteudo), save=True)
    except Exception:
        # Se der erro no download, mantém a foto padrão
        logger.warning('Não foi possível baixar a foto do Google', exc_info=True)


@receiver(user_logged_in)
def verificar_foto_google_login(sender, request, user, **kwargs):
    """
    Para usuários JÁ CADASTRADOS (legado): verifica no login se a foto ainda é a padrão.
    Se for, e o usuário tiver Google vinculado, tenta puxar a foto.
    """
    # Garante que tem perfil
    if not hasattr(user, 'perfil'):
        return

    # Verifica o nome atual da foto no banco
    foto_nome = user.perfil.foto.name if user.perfil.foto else ""

    # Se a foto já foi personalizada (não tem "default" no nome) E o arquivo ainda existe, não faz nada.
    # Em hospedagem com disco efêmero (Render) o arquivo some a cada deploy, mas o nome fica no banco.
    if foto_nome and "default" not in foto_nome:
        try:
            if user.perfil.foto.storage.exists(foto_nome):
                return
        except Exception:
            return

    try:
        # Busca se existe alguma conta social vinculada que contenha "google" no nome (case insensitive)
        contas_sociais = SocialAccount.objects.filter(user=user)
        google_account = next((acc for acc in contas_sociais if 'google' in acc.provider.lower()), None)

        if not google_account:
            return

        # Tenta pegar a URL da foto (prioriza 'picture', fallback para 'avatar_url')
        picture_url = google_account.extra_data.get('picture') or google_account.extra_data.get('avatar_url')

        conteudo = _baixar_imagem_remota(picture_url)
        if conteudo:
            user.perfil.foto.save(f"google_avatar_{user.username}.jpg", ContentFile(conteudo), save=True)
    except Exception:
        logger.warning('Erro ao atualizar foto Google no login', exc_info=True)


@receiver(user_logged_in)
def clear_other_sessions(sender, request, user, **kwargs):
    """
    Prevents multiple concurrent sessions for the same user.
    When a user logs in, any other active sessions for that user will be deleted.
    """
    current_key = request.session.session_key
    
    # Iterate all active sessions
    for db_session in Session.objects.filter(expire_date__gte=timezone.now()):
        if current_key and db_session.session_key == current_key:
            continue
        
        try:
            data = db_session.get_decoded()
        except Exception:
            continue
            
        if str(data.get('_auth_user_id')) == str(user.id):
            # Force immediate logout on old browser tabs/sessions via websocket channel.
            publish_to_redis(
                f"notifications_session_{db_session.session_key}",
                {
                    "type": "force_logout",
                    "mensagem": "Sua conta foi acessada em outro dispositivo.",
                },
            )
            db_session.delete()
