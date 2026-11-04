from django.db.models.signals import post_migrate, post_save
from django.dispatch import receiver

from scripts.popular_banco.configurar_social_github import run as run_social_github
from scripts.popular_banco.configurar_social_google import run as run_social_google

from app.models import DataAccessRequest
from app.redis_utils import publish_to_redis


@receiver(post_save, sender=DataAccessRequest)
def notify_data_access_ready(sender, instance, created, **kwargs):
    if created:
        return

    if (
        instance.status == DataAccessRequest.STATUS_COMPLETED
        and instance.arquivo_exportacao
        and instance.user_id
    ):
        publish_to_redis(
            f"notifications_user_{instance.user_id}",
            {
                "type": "notification",
                "remetente": "EsporteFY",
                "mensagem": "Seu arquivo de dados pessoais está pronto para download.",
                "conversa_url": "/lgpd/?tab=meus-dados",
                "timestamp": "agora",
            },
        )


@receiver(post_migrate)
def garantir_site_padrao(sender, app_config, **kwargs):
    if not app_config or app_config.label != 'socialaccount':
        return

    run_social_google()
    run_social_github()
