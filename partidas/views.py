import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, transaction
from django.forms import modelformset_factory
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import CreateView, ListView

from app.redis_utils import publish_to_redis
from app.utils import redirect_back
from quadras.models import Quadra
from social.models import Atividade

from .forms import AvaliacaoJogadorForm, AvaliacaoQuadraForm, PartidaForm
from .models import AvaliacaoJogador, AvaliacaoQuadra, Esporte, Partida, PartidaRSVP
from .signals import _publish_feed_match_upsert

logger = logging.getLogger(__name__)


class CriarPartidaView(LoginRequiredMixin, CreateView):
    model = Partida
    form_class = PartidaForm
    template_name = 'partidas/criar_partida.html'
    success_url = reverse_lazy('feed')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['bairros_disponiveis'] = Quadra.BAIRRO_CHOICES
        return context

    @transaction.atomic
    def form_valid(self, form):
        form.instance.organizador = self.request.user
        response = super().form_valid(form)

        self.object.jogadores_confirmados.add(self.request.user)
        partida = self.object
        transaction.on_commit(lambda: _publish_feed_match_upsert(partida, 'partida_criada'))

        messages.success(self.request, "Sua partida foi criada e já está visível para a comunidade.")

        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'status': 'success',
                'redirect_url': str(self.get_success_url()),
                'partida_id': self.object.id,
                'message': 'Sua partida foi criada e já está visível para a comunidade.',
            })

        return response

    def form_invalid(self, form):
        if self.request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            error_messages = {
                field: [str(error) for error in errors]
                for field, errors in form.errors.items()
            }
            return JsonResponse({
                'status': 'error',
                'message': 'Não foi possível criar a partida.',
                'errors': error_messages,
            }, status=400)

        return super().form_invalid(form)


def atende_nivel_minimo(user_nivel, nivel_minimo):
    if nivel_minimo == 'Qualquer':
        return True
    levels = ['Iniciante', 'Intermediario', 'Avancado', 'Competitivo']
    if user_nivel not in levels:
        return False
    return levels.index(user_nivel) >= levels.index(nivel_minimo)


def _carregar_partida_travada(partida_id):
    """
    Carrega a partida bloqueando a linha até o fim da transação.
    Precisa ser chamada dentro de transaction.atomic.
    """
    partida = (
        Partida.objects.select_for_update(of=('self',))
        .select_related('organizador')
        .filter(id=partida_id)
        .first()
    )
    if partida is None:
        raise Http404('Partida não encontrada.')
    return partida


def _partida_ja_aconteceu(partida):
    return partida.data_hora < timezone.now()


_voltar_para = redirect_back


@login_required
@require_POST
@transaction.atomic
def registrar_interesse_partida(request, partida_id):
    partida = _carregar_partida_travada(partida_id)
    user = request.user

    if user == partida.organizador:
        messages.info(request, 'Você já organiza essa partida.')
        return redirect('feed')

    if _partida_ja_aconteceu(partida):
        messages.error(request, 'Essa partida já aconteceu.')
        return redirect('feed')

    if not atende_nivel_minimo(user.perfil.nivel_habilidade, partida.nivel_minimo):
        novo_status = PartidaRSVP.STATUS_AGUARDANDO
        msg_sucesso = f'Sua solicitação de participação na partida "{partida.titulo}" foi enviada para aprovação do organizador.'
    else:
        novo_status = PartidaRSVP.STATUS_CONFIRMADO
        msg_sucesso = f'Sua presença está confirmada na partida "{partida.titulo}"!'

    if user in partida.jogadores_confirmados.all():
        messages.warning(request, "Você já está confirmado nesta partida.")
        return redirect('feed')

    if partida.vagas_restantes <= 0:
        messages.error(request, "Esta partida está lotada.")
        return redirect('feed')

    rsvp, created = PartidaRSVP.objects.get_or_create(
        partida=partida,
        jogador=user,
        defaults={'status': novo_status},
    )

    if not created:
        if rsvp.status == novo_status:
            messages.info(request, f'Você já está registrado(a) com este status na partida "{partida.titulo}".')
            return redirect('feed')

        rsvp.status = novo_status
        rsvp.motivo_recusa = ''
        rsvp.observacao_recusa = ''
        rsvp.recusado_em = None
        if novo_status == PartidaRSVP.STATUS_CONFIRMADO:
            rsvp.confirmado_em = timezone.now()
        rsvp.save(update_fields=['status', 'motivo_recusa', 'observacao_recusa', 'recusado_em', 'confirmado_em', 'atualizado_em'])

    if novo_status == PartidaRSVP.STATUS_CONFIRMADO and not rsvp.confirmado_em:
        rsvp.confirmado_em = timezone.now()
        rsvp.save(update_fields=['confirmado_em', 'atualizado_em'])

    if novo_status == PartidaRSVP.STATUS_CONFIRMADO:
        partida.jogadores_confirmados.add(user)

    if novo_status == PartidaRSVP.STATUS_AGUARDANDO:
        try:
            remetente_nome = (
                user.perfil.nome_exibicao
                if hasattr(user, 'perfil') and getattr(user.perfil, 'nome_exibicao', None)
                else user.username
            )
            foto_url = user.perfil.foto.url if hasattr(user, 'perfil') and user.perfil.foto else '/static/images/default.jpg'
            mensagem = f'deseja participar da sua partida "{partida.titulo}" e aguarda sua aprovação.'

            payload_organizador = {
                'type': 'send_generic_notification',
                'titulo': 'Nova solicitação de participação',
                'remetente': remetente_nome,
                'mensagem': mensagem,
                'foto_url': foto_url,
                'notification_scope': 'user',
                'timestamp': 'agora',
                'timestamp_iso': timezone.now().isoformat(),
                'conversa_url': '/feed/',
            }
            payload_solicitante = {
                'type': 'send_generic_notification',
                'titulo': 'Solicitação enviada',
                'remetente': 'Sistema EsporteFY',
                'mensagem': f'sua solicitação para "{partida.titulo}" foi enviada com sucesso.',
                'foto_url': '',
                'notification_scope': 'system',
                'transient_popup_only': True,
                'timestamp': 'agora',
                'timestamp_iso': timezone.now().isoformat(),
                'conversa_url': '/feed/',
            }
            org_id = partida.organizador.id
            user_id = user.id
            transaction.on_commit(lambda: publish_to_redis(f'notifications_user_{org_id}', payload_organizador))
            transaction.on_commit(lambda: publish_to_redis(f'notifications_user_{user_id}', payload_solicitante))
        except Exception:
            logger.exception('Erro ao disparar notificação em tempo real do RSVP')

    messages.success(request, msg_sucesso)
    return redirect('feed')


@login_required
@require_POST
@transaction.atomic
def confirmar_presenca_partida(request, partida_id):
    partida = _carregar_partida_travada(partida_id)
    user = request.user

    if user == partida.organizador:
        messages.info(request, 'Você já organiza essa partida.')
        return redirect('feed')

    if _partida_ja_aconteceu(partida):
        messages.error(request, 'Essa partida já aconteceu.')
        return redirect('feed')

    if not atende_nivel_minimo(user.perfil.nivel_habilidade, partida.nivel_minimo):
        nivel_display = dict(Partida.NIVEL_MINIMO_CHOICES).get(partida.nivel_minimo, partida.nivel_minimo)
        messages.error(request, f"A partida requer um nível mínimo de habilidade: {nivel_display}.")
        return redirect('feed')

    if user in partida.jogadores_confirmados.all():
        PartidaRSVP.objects.update_or_create(
            partida=partida,
            jogador=user,
            defaults={
                'status': PartidaRSVP.STATUS_CONFIRMADO,
                'confirmado_em': timezone.now(),
                'motivo_recusa': '',
                'observacao_recusa': '',
                'recusado_em': None,
            },
        )
        messages.info(request, f'Você já está confirmado na partida "{partida.titulo}".')
        return redirect('feed')

    if partida.vagas_restantes <= 0:
        messages.error(request, 'Não foi possível confirmar: a partida está lotada.')
        return redirect('feed')

    PartidaRSVP.objects.update_or_create(
        partida=partida,
        jogador=user,
        defaults={
            'status': PartidaRSVP.STATUS_CONFIRMADO,
            'confirmado_em': timezone.now(),
            'motivo_recusa': '',
            'observacao_recusa': '',
            'recusado_em': None,
        },
    )

    partida.jogadores_confirmados.add(user)

    content_type = ContentType.objects.get_for_model(Partida)
    Atividade.objects.filter(
        ator=user,
        verbo__icontains='saiu',
        content_type=content_type,
        object_id=partida.id,
    ).delete()

    messages.success(request, f'Presença confirmada na partida "{partida.titulo}".')
    return redirect('feed')


@login_required
@require_POST
@transaction.atomic
def recusar_partida(request, partida_id):
    partida = get_object_or_404(
        Partida.objects.select_related('organizador').prefetch_related('jogadores_confirmados'),
        id=partida_id,
    )
    user = request.user

    if user == partida.organizador:
        messages.warning(request, 'Como organizador, você pode cancelar a partida em vez de recusar presença.')
        return redirect('feed')

    motivo = (request.POST.get('motivo_recusa') or '').strip() or 'Sem disponibilidade'
    observacao = (request.POST.get('observacao_recusa') or '').strip()

    PartidaRSVP.objects.update_or_create(
        partida=partida,
        jogador=user,
        defaults={
            'status': PartidaRSVP.STATUS_RECUSADO,
            'motivo_recusa': motivo[:255],
            'observacao_recusa': observacao,
            'recusado_em': timezone.now(),
        },
    )

    if user in partida.jogadores_confirmados.all():
        partida.jogadores_confirmados.remove(user)

    messages.info(request, f'Você marcou "Não vou" para a partida "{partida.titulo}".')
    return redirect('feed')


@login_required
@require_POST
@transaction.atomic
def participar_partida(request, partida_id):
    return registrar_interesse_partida(request, partida_id)


@login_required
@require_POST
@transaction.atomic
def aprovar_jogador_partida(request, partida_id, jogador_id):
    """Organizador aprova um jogador que está 'Aguardando Aprovação'."""
    partida = _carregar_partida_travada(partida_id)
    jogador = get_object_or_404(User, id=jogador_id)

    if request.user != partida.organizador:
        messages.error(request, 'Apenas o organizador pode aprovar jogadores.')
        return redirect('feed')

    if _partida_ja_aconteceu(partida):
        messages.error(request, 'Essa partida já aconteceu.')
        return redirect('feed')

    rsvp = get_object_or_404(PartidaRSVP, partida=partida, jogador=jogador)

    if rsvp.status == PartidaRSVP.STATUS_CONFIRMADO:
        messages.info(request, f'{jogador.username} já está confirmado.')
        return redirect('feed')

    if partida.vagas_restantes <= 0:
        messages.error(request, 'Não há vagas disponíveis.')
        return redirect('feed')

    rsvp.status = PartidaRSVP.STATUS_CONFIRMADO
    rsvp.confirmado_em = timezone.now()
    rsvp.motivo_recusa = ''
    rsvp.observacao_recusa = ''
    rsvp.recusado_em = None
    rsvp.save()

    partida.jogadores_confirmados.add(jogador)

    try:
        foto_url = request.user.perfil.foto.url if hasattr(request.user, 'perfil') and request.user.perfil.foto else ''
        payload = {
            'type': 'send_generic_notification',
            'remetente': 'Organizador',
            'mensagem': f'aprovou sua participação na partida "{partida.titulo}".',
            'foto_url': foto_url,
            'timestamp': 'agora',
            'conversa_url': '/feed/',
        }
        target_id = jogador.id
        transaction.on_commit(lambda: publish_to_redis(f'notifications_user_{target_id}', payload))
    except Exception:
        logger.debug('Falha ao agendar notificação de aprovação para jogador #%s', jogador.id, exc_info=True)

    messages.success(request, f'{jogador.username} foi aprovado(a) para a partida.')
    return _voltar_para(request)


@login_required
@require_POST
@transaction.atomic
def recusar_jogador_partida(request, partida_id, jogador_id):
    """Organizador recusa um jogador que está 'Aguardando Aprovação'."""
    partida = get_object_or_404(
        Partida.objects.select_related('organizador').prefetch_related('jogadores_confirmados'),
        id=partida_id,
    )
    jogador = get_object_or_404(User, id=jogador_id)

    if request.user != partida.organizador:
        messages.error(request, 'Apenas o organizador pode recusar jogadores.')
        return redirect('feed')

    rsvp = get_object_or_404(PartidaRSVP, partida=partida, jogador=jogador)

    rsvp.status = PartidaRSVP.STATUS_RECUSADO
    rsvp.motivo_recusa = 'Recusado pelo organizador'
    rsvp.recusado_em = timezone.now()
    rsvp.save()

    if jogador in partida.jogadores_confirmados.all():
        partida.jogadores_confirmados.remove(jogador)

    try:
        foto_url = request.user.perfil.foto.url if hasattr(request.user, 'perfil') and request.user.perfil.foto else ''
        payload = {
            'type': 'send_generic_notification',
            'remetente': 'Organizador',
            'mensagem': f'recusou sua solicitação na partida "{partida.titulo}".',
            'foto_url': foto_url,
            'timestamp': 'agora',
            'conversa_url': '/feed/',
        }
        target_id = jogador.id
        transaction.on_commit(lambda: publish_to_redis(f'notifications_user_{target_id}', payload))
    except Exception:
        logger.debug('Falha ao agendar notificação de recusa para jogador #%s', jogador.id, exc_info=True)

    messages.info(request, f'{jogador.username} foi recusado(a) na partida.')
    return _voltar_para(request)


@login_required
@require_POST
@transaction.atomic
def sair_da_partida(request, partida_id):
    partida = get_object_or_404(
        Partida.objects.select_related('organizador').prefetch_related('jogadores_confirmados'),
        id=partida_id,
    )
    user = request.user

    if user == partida.organizador:
        messages.error(
            request,
            'Você é o organizador e não pode sair da partida. Se necessário, cancele a partida.',
        )
        return redirect('feed')

    rsvp_deleted, _ = PartidaRSVP.objects.filter(partida=partida, jogador=user).delete()

    if user in partida.jogadores_confirmados.all():
        partida.jogadores_confirmados.remove(user)

        content_type = ContentType.objects.get_for_model(Partida)
        Atividade.objects.filter(
            ator=user,
            content_type=content_type,
            object_id=partida.id,
        ).filter(verbo__icontains='entrou').delete()

        messages.info(request, f'Você saiu da partida "{partida.titulo}".')
    elif rsvp_deleted:
        messages.info(request, f'Você saiu da partida "{partida.titulo}".')
    else:
        messages.warning(request, 'Você não estava nesta partida.')

    return redirect('feed')


@login_required
@require_POST
@transaction.atomic
def cancelar_partida(request, partida_id):
    partida = get_object_or_404(Partida, id=partida_id, organizador=request.user)

    content_type = ContentType.objects.get_for_model(partida)
    Atividade.objects.filter(
        content_type=content_type,
        object_id=partida.id,
    ).delete()

    partida.delete()

    messages.success(request, "Partida cancelada com sucesso.")
    return redirect("partidas:minhas_partidas")


class MinhasPartidasView(LoginRequiredMixin, ListView):
    model = Partida
    template_name = 'partidas/minhas_partidas.html'
    context_object_name = 'partidas'

    def get_queryset(self):
        return (
            self.request.user.partidas_confirmadas.all()
            .order_by('-data_hora')
            .select_related('quadra')
            .prefetch_related('jogadores_confirmados')
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        now = timezone.now()

        todas_as_partidas = context['partidas']

        avaliacoes = AvaliacaoQuadra.objects.filter(
            avaliador=self.request.user,
            partida__in=todas_as_partidas,
        ).values_list('partida_id', flat=True)
        partidas_avaliadas_ids = set(avaliacoes)

        partidas_futuras, partidas_passadas = [], []
        for p in todas_as_partidas:
            p.avaliada = p.id in partidas_avaliadas_ids
            if p.data_hora >= now:
                partidas_futuras.append(p)
            else:
                partidas_passadas.append(p)

        context['partidas_futuras'] = partidas_futuras
        context['partidas_passadas'] = partidas_passadas
        del context['partidas']

        return context


@login_required
@transaction.atomic
def avaliar_partida(request, partida_id):
    partida = get_object_or_404(
        Partida.objects.prefetch_related('jogadores_confirmados__perfil'),
        id=partida_id,
    )
    avaliador = request.user

    participantes = list(partida.jogadores_confirmados.all())
    if avaliador.id not in {jogador.id for jogador in participantes}:
        messages.error(request, "Só quem participou da partida pode avaliá-la.")
        return redirect('partidas:minhas_partidas')

    if not _partida_ja_aconteceu(partida):
        messages.warning(request, "Você poderá avaliar a partida depois que ela acontecer.")
        return redirect('partidas:minhas_partidas')

    if AvaliacaoQuadra.objects.filter(partida=partida, avaliador=avaliador).exists():
        messages.warning(request, "Você já avaliou esta partida.")
        return redirect('partidas:minhas_partidas')

    outros_jogadores = [j for j in participantes if j.id != avaliador.id]
    AvaliacaoJogadorFormSet = modelformset_factory(AvaliacaoJogador, form=AvaliacaoJogadorForm, extra=len(outros_jogadores))
    sem_avaliacoes = AvaliacaoJogador.objects.none()

    if request.method == 'POST':
        dados = request.POST.copy()
        dados['form-INITIAL_FORMS'] = '0'
        dados['form-TOTAL_FORMS'] = str(len(outros_jogadores))
        quadra_form = AvaliacaoQuadraForm(request.POST)
        jogador_formset = AvaliacaoJogadorFormSet(dados, queryset=sem_avaliacoes)

        if quadra_form.is_valid() and jogador_formset.is_valid():
            try:
                with transaction.atomic():
                    avaliacao_quadra = quadra_form.save(commit=False)
                    avaliacao_quadra.partida = partida
                    avaliacao_quadra.avaliador = avaliador
                    avaliacao_quadra.save()

                    for form, avaliado in zip(jogador_formset.forms, outros_jogadores):
                        if form.cleaned_data:
                            avaliacao_jogador = form.save(commit=False)
                            avaliacao_jogador.partida = partida
                            avaliacao_jogador.avaliador = avaliador
                            avaliacao_jogador.avaliado = avaliado
                            avaliacao_jogador.save()
            except IntegrityError:
                messages.warning(request, "Você já avaliou esta partida.")
                return redirect('partidas:minhas_partidas')

            content_type = ContentType.objects.get_for_model(partida)
            Atividade.objects.update_or_create(
                ator=request.user,
                verbo='avaliou',
                content_type=content_type,
                object_id=partida.id,
                defaults={},
            )

            messages.success(request, "Obrigado pela sua avaliação!")
            return redirect('partidas:minhas_partidas')
    else:
        quadra_form = AvaliacaoQuadraForm()
        jogador_formset = AvaliacaoJogadorFormSet(queryset=sem_avaliacoes)

    forms_e_jogadores = zip(jogador_formset.forms, outros_jogadores)

    context = {
        'partida': partida,
        'quadra_form': quadra_form,
        'jogador_formset': jogador_formset,
        'forms_e_jogadores': forms_e_jogadores,
    }
    return render(request, 'partidas/avaliar_partida.html', context)


@login_required
@require_GET
def partidas_statuses(request):
    ids = request.GET.get('ids', '')
    if not ids:
        return JsonResponse({}, status=200)

    try:
        ids_list = [int(x) for x in ids.split(',') if x.strip().isdigit()][:200]
    except ValueError:
        return JsonResponse({}, status=400)

    usuario = request.user
    avaliacoes = AvaliacaoQuadra.objects.filter(partida_id__in=ids_list, avaliador=usuario).values_list('partida_id', flat=True)
    avaliadas_set = set(avaliacoes)

    result = {}
    for pid in ids_list:
        result[str(pid)] = {'avaliada': pid in avaliadas_set}

    return JsonResponse(result)


@require_GET
def api_esportes(request):
    try:
        esportes = Esporte.objects.all().order_by('nome')
        data = [{'id': e.id, 'nome': e.nome, 'icone': getattr(e, 'icone', '')} for e in esportes]
        return JsonResponse({'esportes': data})
    except Exception:
        logger.exception('Erro ao listar esportes')
        return JsonResponse({'error': 'Não foi possível carregar os esportes.'}, status=500)
