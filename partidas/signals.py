import logging

from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models.signals import m2m_changed, post_save, pre_delete
from django.dispatch import receiver
from django.utils import timezone

from app.feed_utils import serialize_match_card_payload
from app.redis_utils import publish_to_redis
from social.models import Atividade

from .models import Partida

logger = logging.getLogger(__name__)


def _build_partida_realtime_payload(partida):
    partida_ref = (
        Partida.objects.select_related('organizador', 'quadra', 'esporte')
        .prefetch_related('jogadores_confirmados__perfil', 'quadra__fotos')
        .filter(id=partida.id)
        .first()
    ) or partida
    return serialize_match_card_payload(partida_ref, viewer=None)


def _publish_feed_match_upsert(partida, reason):
    def _send():
        payload = _build_partida_realtime_payload(partida)
        payload.update(
            {
                "type": "feed_match_upsert",
                "reason": reason,
            }
        )
        publish_to_redis("feed_all", payload)

    transaction.on_commit(_send)


def _publish_feed_match_remove(partida_id, reason):
    def _send():
        publish_to_redis(
            "feed_all",
            {
                "type": "feed_match_remove",
                "id": partida_id,
                "reason": reason,
            },
        )

    transaction.on_commit(_send)


@receiver(post_save, sender=Partida)
def criar_atividade_nova_partida(sender, instance, created, **kwargs):
    if not created:
        return

    Atividade.objects.create(
        ator=instance.organizador,
        verbo="criou",
        content_type=ContentType.objects.get_for_model(instance),
        object_id=instance.id,
    )
    _publish_feed_match_upsert(instance, "partida_criada")


@receiver(m2m_changed, sender=Partida.jogadores_confirmados.through)
def atividade_jogador_movimento(sender, instance, action, pk_set, **kwargs):
    if kwargs.get('reverse'):
        return

    ct = ContentType.objects.get_for_model(instance)

    if action == "post_add":
        non_organizer_added = False
        for user_pk in pk_set:
            jogador = User.objects.select_related('perfil').get(pk=user_pk)

            if jogador == instance.organizador:
                continue

            non_organizer_added = True

            Atividade.objects.filter(
                ator=jogador,
                content_type=ct,
                object_id=instance.id,
                verbo="entrou",
            ).delete()

            Atividade.objects.create(
                ator=jogador,
                verbo="entrou",
                content_type=ct,
                object_id=instance.id,
            )

            if instance.organizador_id != jogador.id:
                foto_url = jogador.perfil.foto.url if hasattr(jogador, 'perfil') and jogador.perfil.foto else "/media/fotos_perfil/default.jpg"
                org_channel = f"notifications_user_{instance.organizador_id}"
                org_payload = {
                    "type": "notification",
                    "remetente": jogador.username,
                    "foto_url": foto_url,
                    "mensagem": f'confirmou presença na sua partida "{instance.titulo}".',
                    "conversa_url": "/feed/",
                    "timestamp": "agora",
                    "timestamp_iso": timezone.now().isoformat(),
                }
                transaction.on_commit(lambda ch=org_channel, pl=org_payload: publish_to_redis(ch, pl))

            my_foto_url = instance.organizador.perfil.foto.url if hasattr(instance.organizador, 'perfil') and instance.organizador.perfil.foto else "/media/fotos_perfil/default.jpg"
            player_channel = f"notifications_user_{jogador.id}"
            player_payload = {
                "type": "notification",
                "remetente": instance.organizador.username,
                "foto_url": my_foto_url,
                "mensagem": f'Você entrou na partida "{instance.titulo}".',
                "conversa_url": "/feed/",
                "timestamp": "agora",
                "timestamp_iso": timezone.now().isoformat(),
            }
            transaction.on_commit(lambda ch=player_channel, pl=player_payload: publish_to_redis(ch, pl))

        if non_organizer_added:
            _publish_feed_match_upsert(instance, "jogador_entrou")

    elif action == "post_remove":
        for user_pk in pk_set:
            jogador = User.objects.select_related('perfil').get(pk=user_pk)

            Atividade.objects.filter(
                ator=jogador,
                content_type=ct,
                object_id=instance.id,
                verbo="saiu",
            ).delete()

            Atividade.objects.create(
                ator=jogador,
                verbo="saiu",
                content_type=ct,
                object_id=instance.id,
            )

            if instance.organizador_id != jogador.id:
                foto_url = jogador.perfil.foto.url if hasattr(jogador, 'perfil') and jogador.perfil.foto else "/media/fotos_perfil/default.jpg"
                org_channel = f"notifications_user_{instance.organizador_id}"
                org_payload = {
                    "type": "notification",
                    "remetente": jogador.username,
                    "foto_url": foto_url,
                    "mensagem": f'saiu da sua partida "{instance.titulo}".',
                    "conversa_url": "/feed/",
                    "timestamp": "agora",
                    "timestamp_iso": timezone.now().isoformat(),
                }
                transaction.on_commit(lambda ch=org_channel, pl=org_payload: publish_to_redis(ch, pl))

            my_foto_url = instance.organizador.perfil.foto.url if hasattr(instance.organizador, 'perfil') and instance.organizador.perfil.foto else "/media/fotos_perfil/default.jpg"
            player_channel = f"notifications_user_{jogador.id}"
            player_payload = {
                "type": "notification",
                "remetente": instance.organizador.username,
                "foto_url": my_foto_url,
                "mensagem": f'Você saiu da partida "{instance.titulo}".',
                "conversa_url": "/feed/",
                "timestamp": "agora",
                "timestamp_iso": timezone.now().isoformat(),
            }
            transaction.on_commit(lambda ch=player_channel, pl=player_payload: publish_to_redis(ch, pl))

        if pk_set:
            _publish_feed_match_upsert(instance, "jogador_saiu")


@receiver(pre_delete, sender=Partida)
def remover_atividades_relacionadas(sender, instance, **kwargs):
    ct = ContentType.objects.get_for_model(instance)

    try:
        foto_url = instance.organizador.perfil.foto.url if hasattr(instance.organizador, 'perfil') and instance.organizador.perfil.foto else "/media/fotos_perfil/default.jpg"
        for jogador in instance.jogadores_confirmados.all():
            if jogador.id != instance.organizador_id:
                channel = f"notifications_user_{jogador.id}"
                payload = {
                    "type": "notification",
                    "remetente": instance.organizador.username,
                    "foto_url": foto_url,
                    "mensagem": f'A partida "{instance.titulo}" foi cancelada pelo organizador.',
                    "conversa_url": "/feed/",
                    "timestamp": "agora",
                    "timestamp_iso": timezone.now().isoformat(),
                }
                transaction.on_commit(lambda ch=channel, pl=payload: publish_to_redis(ch, pl))
    except Exception:
        logger.debug("Falha ao preparar notificações de cancelamento da partida #%s", instance.id, exc_info=True)

    Atividade.objects.filter(
        content_type=ct,
        object_id=instance.id,
    ).delete()
    _publish_feed_match_remove(instance.id, "partida_cancelada")
