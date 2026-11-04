from collections import Counter
from datetime import timedelta

from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_time
from django.utils.timesince import timesince

from partidas.models import Esporte, Partida, PartidaRSVP
from quadras.models import Quadra


SECTION_LABELS = {
    'today': 'Hoje',
    'yesterday': 'Ontem',
    'week': 'Esta semana',
    'older': 'Mais antigas',
}

PRIORITY_BY_KIND = {
    'cancelled': 95,
    'created': 90,
    'joined': 78,
    'review': 74,
    'left': 68,
    'generic': 50,
}


def _safe_avatar_url(user):
    if not user or not hasattr(user, 'perfil') or not user.perfil.foto:
        return ''
    try:
        return user.perfil.foto.url
    except ValueError:
        return ''


def _section_key_for(timestamp):
    local_ts = timezone.localtime(timestamp)
    today = timezone.localdate()
    event_day = local_ts.date()

    if event_day == today:
        return 'today'
    if event_day == today - timedelta(days=1):
        return 'yesterday'
    if event_day >= today - timedelta(days=7):
        return 'week'
    return 'older'


def _time_label(timestamp):
    return f"há {timesince(timestamp, timezone.now()).split(',')[0]}"


def _partida_meta(partida):
    meta = []

    if getattr(partida, 'esporte', None):
        meta.append(f"Esporte: {partida.esporte.nome}")

    if getattr(partida, 'quadra', None):
        meta.append(f"{partida.quadra.nome} • {partida.quadra.get_bairro_display()}")

    if getattr(partida, 'data_hora', None):
        meta.append(timezone.localtime(partida.data_hora).strftime('%d/%m • %H:%M'))

    if hasattr(partida, 'jogadores_necessarios'):
        meta.append(f"{partida.vagas_preenchidas}/{partida.jogadores_necessarios} jogadores")

    return meta[:4]


def _safe_player_avatar_url(player):
    if not player or not hasattr(player, 'perfil') or not player.perfil.foto:
        return ''
    try:
        return player.perfil.foto.url
    except ValueError:
        return ''


def serialize_match_card_payload(partida, viewer=None):
    quadra = getattr(partida, 'quadra', None)
    esporte = getattr(partida, 'esporte', None)

    vagas_preenchidas = partida.vagas_preenchidas
    jogadores_necessarios = getattr(partida, 'jogadores_necessarios', 0) or 0
    vagas_restantes = max(jogadores_necessarios - vagas_preenchidas, 0)
    progress_percent = int(round((vagas_preenchidas / jogadores_necessarios) * 100)) if jogadores_necessarios else 0

    data_local = timezone.localtime(partida.data_hora) if getattr(partida, 'data_hora', None) else None

    cover_url = ''
    if quadra is not None and hasattr(quadra, 'foto_principal'):
        foto = quadra.foto_principal()
        if foto is not None and getattr(foto, 'imagem', None):
            try:
                cover_url = foto.imagem.url
            except ValueError:
                cover_url = ''

    jogadores_confirmados = list(partida.jogadores_confirmados.all())
    players_preview = []
    for jogador in jogadores_confirmados[:3]:
        players_preview.append(
            {
                'id': jogador.id,
                'username': jogador.username,
                'avatar_url': _safe_player_avatar_url(jogador),
                'initial': (jogador.username[:1].upper() if jogador.username else '?'),
            }
        )

    user_rsvp_status = getattr(partida, 'user_rsvp_status', None)
    pending_rsvps = getattr(partida, 'pending_rsvps', None)
    pending_count = len(pending_rsvps) if pending_rsvps is not None else 0

    is_mine = bool(viewer and partida.organizador_id == viewer.id)

    action_state = 'generic'
    if is_mine:
        action_state = 'organizador'
    elif user_rsvp_status == 'confirmado':
        action_state = 'confirmado'
    elif user_rsvp_status == 'aguardando':
        action_state = 'aguardando'
    elif user_rsvp_status == 'interesse':
        action_state = 'interesse'
    elif vagas_restantes > 0:
        action_state = 'aberta'
    else:
        action_state = 'lotada'

    return {
        'id': partida.id,
        'titulo': partida.titulo,
        'detail_modal_id': f'detalhesPartidaModal{partida.id}',
        'organizador_id': partida.organizador_id,
        'organizador_username': partida.organizador.username if getattr(partida, 'organizador', None) else '',
        'is_mine': is_mine,
        'user_rsvp_status': user_rsvp_status,
        'action_state': action_state,
        'pending_count': pending_count,
        'esporte_nome': esporte.nome if esporte else '',
        'quadra_nome': quadra.nome if quadra else '',
        'quadra_bairro': quadra.get_bairro_display() if quadra else '',
        'data_hora_iso': data_local.isoformat() if data_local else '',
        'data_hora_label': data_local.strftime('%d/%m as %H:%M') if data_local else '',
        'cover_url': cover_url,
        'vagas_preenchidas': vagas_preenchidas,
        'jogadores_necessarios': jogadores_necessarios,
        'vagas_restantes': vagas_restantes,
        'progress_percent': max(0, min(100, progress_percent)),
        'players_preview': players_preview,
        'players_count': vagas_preenchidas,
        'urls': {
            'interesse': reverse('partidas:registrar_interesse_partida', kwargs={'partida_id': partida.id}),
            'confirmar': reverse('partidas:confirmar_presenca_partida', kwargs={'partida_id': partida.id}),
            'recusar': reverse('partidas:recusar_partida', kwargs={'partida_id': partida.id}),
            'sair': reverse('partidas:sair_da_partida', kwargs={'partida_id': partida.id}),
            'cancelar': reverse('partidas:cancelar_partida', kwargs={'partida_id': partida.id}),
        },
    }


def build_activity_payload(activity, viewer=None, available_partida_ids=None):
    actor = activity.ator
    target = getattr(activity, 'alvo', None)
    actor_name = actor.username if actor else 'Usuario'
    target_name = getattr(target, 'username', str(target) if target else '')
    verb = (activity.verbo or '').lower()

    payload = {
        'id': activity.id,
        'actor_id': actor.id if actor else None,
        'actor_name': actor_name,
        'actor_initial': actor_name[:1].upper() if actor_name else '?',
        'actor_avatar_url': _safe_avatar_url(actor),
        'timestamp_label': _time_label(activity.timestamp),
        'timestamp_short': timezone.localtime(activity.timestamp).strftime('%H:%M'),
        'timestamp_iso': timezone.localtime(activity.timestamp).isoformat(),
        'section_key': _section_key_for(activity.timestamp),
        'kind': 'generic',
        'category': 'geral',
        'badge_label': 'Atividade',
        'icon': 'bi-lightning-charge-fill',
        'headline': f'{actor_name} movimentou o feed',
        'description': activity.verbo,
        'meta': [],
        'stats': [],
        'cta_type': 'url',
        'cta_label': 'Ver perfil',
        'cta_url': reverse('perfis:meu_perfil') if viewer and actor == viewer else reverse('perfis:ver_perfil', kwargs={'username': actor_name}),
        'cta_target': '',
        'priority': PRIORITY_BY_KIND['generic'],
        'is_past': False,
    }

    if 'agora sao amigos' in verb or 'agora são amigos' in verb:
        return None

    if isinstance(target, Partida):
        has_modal = available_partida_ids is None or target.id in available_partida_ids
        is_partida_past = target.data_hora < timezone.now()
        
        payload['category'] = 'partidas'
        payload['is_past'] = is_partida_past
        payload['meta'] = _partida_meta(target)
        payload['stats'] = [
            {'label': 'Esporte', 'value': target.esporte.nome if getattr(target, 'esporte', None) else 'Partida'},
            {'label': 'Vagas', 'value': f'{target.vagas_preenchidas}/{target.jogadores_necessarios}'},
        ]
        
        # Partida já aconteceu: desabilita CTA modal
        if is_partida_past:
            payload['cta_type'] = 'none'
            payload['cta_label'] = 'Partida finalizada'
            payload['meta'].insert(0, '⏱️ Esta partida já foi realizada')
        else:
            payload['cta_type'] = 'modal' if has_modal else 'none'
            payload['cta_label'] = 'Ver partida'
        
        payload['cta_target'] = f'detalhesPartidaModal{target.id}' if (has_modal and not is_partida_past) else ''
        payload['cta_url'] = '' if has_modal else payload['cta_url']

        if 'criou' in verb:
            payload.update({
                'kind': 'created',
                'badge_label': 'Nova Partida',
                'icon': 'bi-dribbble',
                'headline': target.titulo,
                'description': f'{actor_name} abriu uma nova partida para a comunidade.',
                'priority': PRIORITY_BY_KIND['created'],
            })
        elif 'entrou' in verb:
            payload.update({
                'kind': 'joined',
                'badge_label': 'Entrada',
                'icon': 'bi-person-check-fill',
                'headline': target.titulo,
                'description': f'{actor_name} confirmou presença nesta partida.',
                'priority': PRIORITY_BY_KIND['joined'],
            })
        elif 'saiu' in verb:
            payload.update({
                'kind': 'left',
                'badge_label': 'Saída',
                'icon': 'bi-door-open-fill',
                'headline': target.titulo,
                'description': f'{actor_name} saiu desta partida e liberou uma vaga.',
                'priority': PRIORITY_BY_KIND['left'],
            })
        elif 'cancelou' in verb:
            payload.update({
                'kind': 'cancelled',
                'badge_label': 'Cancelamento',
                'icon': 'bi-x-octagon-fill',
                'headline': target.titulo,
                'description': f'{actor_name} cancelou a partida antes do horário marcado.',
                'priority': PRIORITY_BY_KIND['cancelled'],
            })
        elif 'avaliou' in verb:
            payload.update({
                'kind': 'review',
                'category': 'avaliacoes',
                'badge_label': 'Avaliação',
                'icon': 'bi-star-fill',
                'headline': target.titulo,
                'description': f'{actor_name} avaliou essa experiência de jogo.',
                'priority': PRIORITY_BY_KIND['review'],
            })
            if not has_modal:
                payload.update({
                    'cta_type': 'url',
                    'cta_label': 'Ver minhas partidas',
                    'cta_url': reverse('partidas:minhas_partidas'),
                })

        return payload

    return payload


def build_activity_sections(activities, viewer=None, available_partida_ids=None):
    grouped = {key: [] for key in SECTION_LABELS}
    counts = Counter({'all': 0, 'partidas': 0, 'avaliacoes': 0})
    flat_items = []

    for activity in activities:
        payload = build_activity_payload(activity, viewer=viewer, available_partida_ids=available_partida_ids)
        if payload is None:
            continue
        grouped[payload['section_key']].append(payload)
        flat_items.append(payload)
        counts['all'] += 1
        if payload['category'] in ('partidas', 'avaliacoes'):
            counts[payload['category']] += 1

    sections = []
    for key, label in SECTION_LABELS.items():
        items = grouped[key]
        if items:
            sections.append({'key': key, 'label': label, 'items': items})

    # Destaques removidos temporariamente
    featured_items = []

    return sections, counts, featured_items


# ------------------------------------------------------------------
# Filtros do feed (FeedView, FeedDashboardMetricsView e FeedMatchesRegionView
# repetiam este codigo tres vezes)
# ------------------------------------------------------------------
def _parse_or_none(parser, value):
    # parse_date/parse_time levantam ValueError para datas bem formadas mas inexistentes
    # (ex.: 2026-02-31); antes isso virava erro 500 na pagina do feed.
    if not value:
        return None
    try:
        return parser(value)
    except ValueError:
        return None


def parse_feed_filters(params):
    """Le os filtros da query string. 'esporte' precisa ser numerico (ou 'todos')."""
    esporte = (params.get('esporte') or 'todos').strip() or 'todos'
    if esporte != 'todos' and not (esporte.isascii() and esporte.isdigit()):
        esporte = 'todos'
    return {
        'bairro': params.get('bairro', 'todos'),
        'esporte': esporte,
        'data_filtro': params.get('date_filter', 'all'),
        'custom_date': params.get('custom_date', '').strip(),
        'custom_time': params.get('custom_time', '').strip(),
    }


def filtrar_partidas_do_feed(queryset, filtros):
    bairro = filtros['bairro']
    if bairro and bairro != 'todos':
        queryset = queryset.filter(quadra__bairro=bairro)

    if filtros['esporte'] != 'todos':
        queryset = queryset.filter(esporte__id=filtros['esporte'])

    hoje_local = timezone.localdate()
    data_filtro = filtros['data_filtro']
    if data_filtro == 'today':
        queryset = queryset.filter(data_hora__date=hoje_local)
    elif data_filtro == 'tomorrow':
        queryset = queryset.filter(data_hora__date=hoje_local + timedelta(days=1))
    elif data_filtro == 'custom':
        custom_date = _parse_or_none(parse_date, filtros['custom_date'])
        custom_time = _parse_or_none(parse_time, filtros['custom_time'])
        if custom_date:
            queryset = queryset.filter(data_hora__date=custom_date)
        if custom_time:
            queryset = queryset.filter(data_hora__time__gte=custom_time)

    return queryset


def nome_filtro_data(filtros):
    data_filtro = filtros['data_filtro']
    custom_date = filtros['custom_date']
    custom_time = filtros['custom_time']
    if data_filtro == 'today':
        return 'Hoje'
    if data_filtro == 'tomorrow':
        return 'Amanhã'
    if data_filtro == 'custom' and custom_date and custom_time:
        return f'{custom_date} · {custom_time}'
    if data_filtro == 'custom' and custom_date:
        return custom_date
    if data_filtro == 'custom' and custom_time:
        return f'Após {custom_time}'
    return 'Qualquer data'


def nome_do_esporte(esporte):
    if esporte == 'todos':
        return 'Todos'
    return Esporte.objects.filter(id=esporte).values_list('nome', flat=True).first() or 'Todos'


def nome_do_bairro(bairro):
    return dict(Quadra.BAIRRO_CHOICES).get(bairro, 'Todos')


def contar_quadras(filtros):
    bairro = filtros['bairro']
    if bairro and bairro != 'todos':
        return Quadra.objects.filter(bairro=bairro).count()
    return Quadra.objects.count()


def anotar_partidas_para_usuario(partidas, user):
    """Preenche user_rsvp_status e pending_rsvps em cada partida (para o usuario logado)."""
    rsvp_by_partida = {
        partida_id: status
        for partida_id, status in PartidaRSVP.objects.filter(
            partida__in=partidas,
            jogador=user,
        ).values_list('partida_id', 'status')
    }

    confirmadas_ids = set(
        Partida.jogadores_confirmados.through.objects.filter(
            user_id=user.id,
            partida_id__in=[p.id for p in partidas],
        ).values_list('partida_id', flat=True)
    )

    pending_by_partida = {}
    pending_qs = PartidaRSVP.objects.filter(
        partida__in=partidas,
        partida__organizador=user,
        status=PartidaRSVP.STATUS_AGUARDANDO,
    ).select_related('jogador', 'jogador__perfil').order_by('criado_em')
    for rsvp in pending_qs:
        pending_by_partida.setdefault(rsvp.partida_id, []).append(rsvp)

    for partida in partidas:
        fallback_status = PartidaRSVP.STATUS_CONFIRMADO if partida.id in confirmadas_ids else None
        partida.user_rsvp_status = rsvp_by_partida.get(partida.id, fallback_status)
        partida.pending_rsvps = pending_by_partida.get(partida.id, [])
