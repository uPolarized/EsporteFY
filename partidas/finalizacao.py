import logging

from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone

from app.redis_utils import publish_to_redis
from social.models import Atividade

from .models import Partida

logger = logging.getLogger(__name__)


def _build_notification_payload(partida, remetente, foto_url):
    return {
        "type": "notification",
        "remetente": remetente,
        "foto_url": foto_url,
        "mensagem": f"a partida '{partida.titulo}' foi finalizada.",
        "conversa_url": "/feed/",
        "timestamp": "agora",
    }


def processar_partidas_finalizadas():
    """
    Remove do feed atividades de partidas que já passaram do horário e
    envia notificação para quem participou da partida (idempotente sob concorrência).
    """
    ct_partida = ContentType.objects.get_for_model(Partida)

    with transaction.atomic():
        atividade_qs = Atividade.objects.filter(
            content_type=ct_partida,
            verbo__in=["criou", "entrou", "saiu"],
            object_id__isnull=False,
        )

        partida_ids = list(atividade_qs.values_list("object_id", flat=True).distinct())
        if not partida_ids:
            return {"partidas_finalizadas": 0, "atividades_removidas": 0, "notificacoes_enviadas": 0}

        partidas_finalizadas = list(
            Partida.objects.select_for_update(of=("self",))
            .filter(id__in=partida_ids, data_hora__lt=timezone.now())
            .select_related("organizador", "organizador__perfil")
            .prefetch_related("jogadores_confirmados")
        )

        if not partidas_finalizadas:
            return {"partidas_finalizadas": 0, "atividades_removidas": 0, "notificacoes_enviadas": 0}

        partidas_processadas = 0
        notificacoes_enviadas = 0
        atividades_removidas = 0

        for partida in partidas_finalizadas:
            deleted_count, _ = Atividade.objects.filter(
                content_type=ct_partida,
                object_id=partida.id,
                verbo__in=["criou", "entrou", "saiu"],
            ).delete()
            atividades_removidas += deleted_count

            if deleted_count <= 0:
                continue

            partidas_processadas += 1

            foto_url = "/media/fotos_perfil/default.jpg"
            if hasattr(partida.organizador, "perfil") and getattr(partida.organizador.perfil, "foto", None):
                try:
                    foto_url = partida.organizador.perfil.foto.url
                except (ValueError, OSError):
                    logger.debug(
                        "Foto de perfil indisponível para organizador #%s",
                        partida.organizador_id,
                        exc_info=True,
                    )

            payload = _build_notification_payload(partida, partida.organizador.username, foto_url)
            participantes = list(partida.jogadores_confirmados.all())
            for participante in participantes:
                channel = f"notifications_user_{participante.id}"
                transaction.on_commit(
                    lambda ch=channel, pl=dict(payload): publish_to_redis(ch, pl)
                )
                notificacoes_enviadas += 1

        return {
            "partidas_finalizadas": partidas_processadas,
            "atividades_removidas": atividades_removidas,
            "notificacoes_enviadas": notificacoes_enviadas,
        }
