import logging
import os
from datetime import timedelta

from allauth.account.views import PasswordSetView
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.db import IntegrityError, models, transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.views.generic import DetailView, ListView, UpdateView

from app.redis_utils import get_user_last_seen, is_user_online, list_online_user_ids, publish_to_redis
from app.utils import redirect_back
from partidas.models import Partida
from quadras.models import Quadra
from social.models import Atividade
from social.security import throttle_request

from .forms import FiltroUsuarioForm, PerfilForm, SetPasswordCaptchaForm, sanitize_banner_position
from .models import AccountLoginEvent, Perfil, SolicitacaoAmizade, UserPrivacySettings

logger = logging.getLogger(__name__)


def _exclude_friendship_activities(queryset):
    return queryset.exclude(
        Q(verbo__icontains='agora são amigos')
        | Q(verbo__icontains='agora sao amigos')
    )


def _format_last_seen_label(dt):
    if not dt:
        return 'Sem registro recente'

    now = timezone.now()
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())

    local_dt = timezone.localtime(dt)
    delta = now - dt
    total_seconds = int(delta.total_seconds())

    if total_seconds < 60:
        return 'Agora mesmo'

    if total_seconds < 3600:
        minutes = max(1, total_seconds // 60)
        unit = 'minuto' if minutes == 1 else 'minutos'
        return f'Há {minutes} {unit}'

    if total_seconds < 86400:
        hours = max(1, total_seconds // 3600)
        unit = 'hora' if hours == 1 else 'horas'
        return f'Há {hours} {unit}'

    if local_dt.date() == timezone.localdate():
        return f'Hoje às {local_dt:%H:%M}'

    if local_dt.date() == timezone.localdate() - timedelta(days=1):
        return f'Ontem às {local_dt:%H:%M}'

    if total_seconds < 7 * 86400:
        weekdays = ['segunda', 'terça', 'quarta', 'quinta', 'sexta', 'sábado', 'domingo']
        weekday = weekdays[local_dt.weekday()]
        return f'{weekday} às {local_dt:%H:%M}'

    return local_dt.strftime('%d/%m/%Y às %H:%M')


class ListaUsuariosView(LoginRequiredMixin, ListView):
    model = User
    template_name = 'perfis/lista_usuarios.html'
    context_object_name = 'usuarios'
    paginate_by = 10

    def _visible_users_queryset(self):
        amigos_ids = list(self.request.user.perfil.amigos.values_list('id', flat=True))
        return (
            User.objects.filter(is_active=True)
            .exclude(id=self.request.user.id)
            .filter(
                Q(privacy_settings__isnull=True)
                | Q(privacy_settings__show_profile_public=True)
                | Q(id__in=amigos_ids)
            )
            .select_related('perfil', 'privacy_settings')
        )

    def get_queryset(self):
        queryset = self._visible_users_queryset()
        form = FiltroUsuarioForm(self.request.GET)

        if form.is_valid():
            nome = form.cleaned_data.get('nome_usuario')
            esporte = form.cleaned_data.get('esporte')
            nivel = form.cleaned_data.get('nivel')
            bairro = form.cleaned_data.get('bairro')

            if nome:
                queryset = queryset.filter(username__icontains=nome)
            if esporte:
                queryset = queryset.filter(perfil__esportes_preferidos=esporte)
            if nivel:
                queryset = queryset.filter(perfil__nivel_habilidade=nivel)
            if bairro:
                queryset = queryset.filter(perfil__bairro_base=bairro)

        return queryset.order_by('username')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context['filtro_form'] = FiltroUsuarioForm(self.request.GET or None)
        context['tem_filtros_ativos'] = any(
            self.request.GET.get(k, '').strip()
            for k in ('nome_usuario', 'esporte', 'nivel', 'bairro')
        )

        amigos = list(user.perfil.amigos.filter(is_active=True))
        solicitacoes_enviadas_qs = SolicitacaoAmizade.objects.filter(
            solicitante=user, aceito=False
        ).select_related('receptor')
        solicitacoes_recebidas_qs = SolicitacaoAmizade.objects.filter(
            receptor=user, aceito=False
        ).select_related('solicitante')

        context['amigos_lista'] = amigos
        context['enviadas_lista'] = [s.receptor for s in solicitacoes_enviadas_qs]
        context['recebidas_lista'] = [s.solicitante for s in solicitacoes_recebidas_qs]

        context['sidebar_total_jogadores'] = self._visible_users_queryset().count()
        context['sidebar_total_amigos'] = len(amigos)
        context['sidebar_solicitacoes_pendentes'] = len(context['recebidas_lista'])

        bairros_map = dict(Quadra.BAIRRO_CHOICES)
        bairros_populares = (
            Perfil.objects.filter(user__is_active=True)
            .exclude(bairro_base__isnull=True)
            .exclude(bairro_base='')
            .values('bairro_base')
            .annotate(total=Count('id'))
            .order_by('-total')[:5]
        )
        context['sidebar_bairros_populares'] = [
            {
                'bairro_base': item['bairro_base'],
                'bairro_nome': bairros_map.get(item['bairro_base'], item['bairro_base']),
                'total': item['total'],
            }
            for item in bairros_populares
        ]

        return context


@login_required
@require_POST
def enviar_solicitacao_amizade(request, receptor_id):
    allowed, _ = throttle_request(request, scope='friend_request', limit=20, window_seconds=3600)
    if not allowed:
        messages.error(request, 'Muitas solicitações de amizade em pouco tempo. Tente novamente mais tarde.')
        return redirect('perfis:lista_usuarios')

    receptor = get_object_or_404(User.objects.select_related('privacy_settings'), id=receptor_id, is_active=True)
    solicitante = request.user

    if receptor.id == solicitante.id:
        messages.warning(request, 'Você não pode enviar solicitação para si mesmo.')
        return redirect('perfis:lista_usuarios')

    privacy = getattr(receptor, 'privacy_settings', None)
    if privacy and not privacy.allow_friend_requests:
        messages.info(request, f'{receptor.username} desativou novas solicitações de amizade no momento.')
        return redirect('perfis:lista_usuarios')

    criou_solicitacao = False
    try:
        with transaction.atomic():
            pair_ids = sorted([solicitante.id, receptor.id])
            list(User.objects.select_for_update().filter(id__in=pair_ids).order_by('id'))

            if solicitante.perfil.amigos.filter(id=receptor.id).exists():
                messages.info(request, f'Você já é amigo(a) de {receptor.username}.')
                return redirect('perfis:lista_usuarios')

            # Remove registros históricos já aceitos caso a amizade tenha sido desfeita anteriormente.
            SolicitacaoAmizade.objects.filter(
                Q(solicitante=solicitante, receptor=receptor, aceito=True)
                | Q(solicitante=receptor, receptor=solicitante, aceito=True)
            ).delete()

            if SolicitacaoAmizade.objects.filter(
                solicitante=receptor, receptor=solicitante, aceito=False
            ).exists():
                messages.warning(
                    request,
                    f'{receptor.username} já enviou uma solicitação de amizade pendente para você.',
                )
                return redirect('perfis:lista_usuarios')

            if SolicitacaoAmizade.objects.filter(
                solicitante=solicitante, receptor=receptor, aceito=False
            ).exists():
                messages.warning(request, f'Já existe uma solicitação pendente para {receptor.username}.')
                return redirect('perfis:lista_usuarios')

            SolicitacaoAmizade.objects.create(solicitante=solicitante, receptor=receptor)
            criou_solicitacao = True
    except IntegrityError:
        messages.warning(request, f'Já existe uma solicitação ou amizade com {receptor.username}.')
        return redirect('perfis:lista_usuarios')

    if criou_solicitacao:
        publish_to_redis(
            f"notifications_user_{receptor.id}",
            {
                "type": "send_generic_notification",
                "mensagem": f"{solicitante.username} enviou uma solicitação de amizade.",
            },
        )
        messages.success(request, f'Pedido de amizade enviado para {receptor.username}.')

    return redirect('perfis:lista_usuarios')


@login_required
@require_POST
def aceitar_solicitacao(request, solicitacao_id):
    allowed, _ = throttle_request(request, scope='friend_request_accept', limit=40, window_seconds=60)
    if not allowed:
        messages.error(request, 'Muitas ações em pouco tempo. Tente novamente em instantes.')
        return redirect('perfis:meu_perfil')

    with transaction.atomic():
        solicitacao = (
            SolicitacaoAmizade.objects.select_for_update(of=('self',))
            .filter(id=solicitacao_id, receptor=request.user, aceito=False)
            .select_related('solicitante', 'receptor')
            .first()
        )
        if not solicitacao:
            messages.info(request, 'Solicitação indisponível ou já processada.')
            return redirect('perfis:meu_perfil')

        solicitacao.receptor.perfil.amigos.add(solicitacao.solicitante)
        solicitacao.solicitante.perfil.amigos.add(solicitacao.receptor)
        solicitante = solicitacao.solicitante
        SolicitacaoAmizade.objects.filter(
            Q(solicitante=solicitante, receptor=request.user)
            | Q(solicitante=request.user, receptor=solicitante)
        ).delete()

    publish_to_redis(
        f"notifications_user_{solicitante.id}",
        {
            "type": "notification",
            "remetente": request.user.username,
            "mensagem": "aceitou sua solicitação de amizade.",
            "conversa_url": f"/perfis/usuario/{request.user.username}/",
            "timestamp": "agora",
        },
    )

    messages.success(request, f"Você e {solicitante.username} agora são amigos!")
    return redirect('perfis:meu_perfil')


@login_required
@require_POST
def recusar_solicitacao(request, solicitacao_id):
    allowed, _ = throttle_request(request, scope='friend_request_reject', limit=40, window_seconds=60)
    if not allowed:
        messages.error(request, 'Muitas ações em pouco tempo. Tente novamente em instantes.')
        return redirect('perfis:meu_perfil')

    solicitacao = (
        SolicitacaoAmizade.objects.filter(id=solicitacao_id, receptor=request.user, aceito=False)
        .select_related('solicitante')
        .first()
    )
    if not solicitacao:
        messages.info(request, 'Solicitação indisponível ou já processada.')
        return redirect('perfis:meu_perfil')

    solicitante = solicitacao.solicitante
    solicitacao.delete()

    messages.info(request, f"Pedido de amizade de {solicitante.username} recusado.")
    return redirect('perfis:meu_perfil')


@login_required
@require_POST
def remover_amigo(request, user_id):
    allowed, _ = throttle_request(request, scope='friend_remove', limit=30, window_seconds=60)
    if not allowed:
        messages.error(request, 'Muitas ações em pouco tempo. Tente novamente em instantes.')
        return redirect('perfis:meu_perfil')

    amigo_a_remover = get_object_or_404(User, id=user_id)
    usuario_logado = request.user

    if amigo_a_remover.id == usuario_logado.id:
        messages.warning(request, 'Ação inválida.')
        return redirect('perfis:meu_perfil')

    if not usuario_logado.perfil.amigos.filter(id=amigo_a_remover.id).exists():
        messages.info(request, 'Este usuário já não está na sua lista de amigos.')
        return redirect('perfis:ver_perfil', username=amigo_a_remover.username)

    usuario_logado.perfil.amigos.remove(amigo_a_remover)
    amigo_a_remover.perfil.amigos.remove(usuario_logado)

    messages.info(request, f"Você não é mais amigo(a) de {amigo_a_remover.username}.")
    return redirect('perfis:ver_perfil', username=amigo_a_remover.username)


@login_required
@require_POST
def toggle_online_status(request):
    privacy, _ = UserPrivacySettings.objects.get_or_create(user=request.user)
    privacy.show_online_status = not privacy.show_online_status
    privacy.save(update_fields=['show_online_status', 'updated_at'])

    status_label = 'visível' if privacy.show_online_status else 'oculto'
    messages.success(request, f'Seu status online agora está {status_label}.')

    return redirect_back(request)


def _amigos_com_info(perfil_dono, user_solicitacao):
    """
    Dados exibidos na lista de amigos (usado em 'meu perfil' e em 'ver perfil').
    Mantém o número exato de consultas em bloco (JOIN de perfil + privacy_settings).
    """
    amigos = list(
        perfil_dono.amigos.select_related('perfil', 'privacy_settings').prefetch_related('perfil__amigos')
    )
    if not amigos:
        return []

    amigos_ids = [amigo.pk for amigo in amigos]
    amigos_do_dono = set(amigos)
    agora = timezone.now()

    through = Partida.jogadores_confirmados.through
    partidas_do_dono = set(
        through.objects.filter(user_id=perfil_dono.user_id).values_list('partida_id', flat=True)
    )
    partidas_comuns_por_amigo = {}
    if partidas_do_dono:
        for user_id, _partida_id in through.objects.filter(
            user_id__in=amigos_ids, partida_id__in=partidas_do_dono
        ).values_list('user_id', 'partida_id'):
            partidas_comuns_por_amigo[user_id] = partidas_comuns_por_amigo.get(user_id, 0) + 1

    solicitacoes = {}
    for solicitacao in SolicitacaoAmizade.objects.filter(
        models.Q(solicitante=user_solicitacao, receptor_id__in=amigos_ids)
        | models.Q(solicitante_id__in=amigos_ids, receptor=user_solicitacao)
    ).order_by('timestamp'):
        outro_id = solicitacao.receptor_id if solicitacao.solicitante_id == user_solicitacao.pk else solicitacao.solicitante_id
        solicitacoes.setdefault(outro_id, solicitacao)

    resultado = []
    for amigo in amigos:
        try:
            solicitacao = solicitacoes.get(amigo.pk)
            perfil_amigo = amigo.perfil
            show_online = getattr(getattr(amigo, 'privacy_settings', None), 'show_online_status', True)
            resultado.append({
                'amigo': amigo,
                'dias': (agora - solicitacao.timestamp).days if solicitacao else 0,
                'amigos_comuns': len(set(perfil_amigo.amigos.all()) & amigos_do_dono),
                'partidas_comuns': partidas_comuns_por_amigo.get(amigo.pk, 0),
                'is_online': is_user_online(amigo.id) if show_online else False,
                'nivel': perfil_amigo.nivel_habilidade or 'Não informado',
                'esporte': perfil_amigo.esportes_preferidos or 'Não informado',
            })
        except Exception:
            logger.exception('Erro ao montar dados do amigo %s', amigo.pk)
            resultado.append({
                'amigo': amigo,
                'dias': 0,
                'amigos_comuns': 0,
                'partidas_comuns': 0,
                'is_online': False,
                'nivel': 'Sem info',
                'esporte': 'Sem info',
            })

    return resultado


class MeuPerfilView(LoginRequiredMixin, DetailView):
    model = Perfil
    template_name = 'perfis/meu_perfil.html'
    context_object_name = 'object'

    def get_object(self):
        return self.request.user.perfil

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        perfil_logado = self.object
        user_logado = perfil_logado.user
        agora = timezone.now()

        context['solicitacoes_pendentes'] = SolicitacaoAmizade.objects.filter(
            receptor=self.request.user, aceito=False
        )
        context['total_amigos'] = perfil_logado.amigos.count()
        context['total_partidas'] = Partida.objects.filter(
            jogadores_confirmados=user_logado
        ).count()
        context['partidas_finalizadas'] = Partida.objects.filter(
            jogadores_confirmados=user_logado,
            data_hora__lt=agora,
        ).count()

        amigos_com_info = _amigos_com_info(perfil_logado, user_logado)

        context['amigos_recentes'] = amigos_com_info[:8]
        context['amigos_com_info'] = amigos_com_info
        context['giphy_api_key'] = getattr(settings, 'GIPHY_API_KEY', 'dc6zaTOxFJmzC')

        return context


class VerPerfilView(LoginRequiredMixin, DetailView):
    model = User
    template_name = 'perfis/ver_perfil.html'
    context_object_name = 'object'
    slug_field = 'username'
    slug_url_kwarg = 'username'

    def get(self, request, *args, **kwargs):
        alvo = self.get_object()
        if alvo.id != request.user.id:
            privacidade = getattr(alvo, 'privacy_settings', None)
            ja_sao_amigos = request.user.perfil.amigos.filter(id=alvo.id).exists()
            if privacidade and not privacidade.show_profile_public and not ja_sao_amigos:
                messages.info(request, 'Este perfil é privado. Só os amigos podem vê-lo.')
                return redirect('perfis:lista_usuarios')
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user_logado = self.request.user
        perfil_visitado_user = self.object
        perfil_visitado_perfil = perfil_visitado_user.perfil
        agora = timezone.now()

        context['ja_sao_amigos'] = user_logado.perfil.amigos.filter(
            id=perfil_visitado_user.id
        ).exists()
        context['pedido_enviado'] = SolicitacaoAmizade.objects.filter(
            solicitante=user_logado, receptor=perfil_visitado_user, aceito=False
        ).exists()
        context['pedido_recebido'] = SolicitacaoAmizade.objects.filter(
            solicitante=perfil_visitado_user, receptor=user_logado, aceito=False
        ).exists()
        context['total_amigos'] = perfil_visitado_perfil.amigos.count()
        context['total_partidas'] = Partida.objects.filter(
            jogadores_confirmados=perfil_visitado_user
        ).count()
        context['partidas_finalizadas'] = Partida.objects.filter(
            jogadores_confirmados=perfil_visitado_user,
            data_hora__lt=agora,
        ).count()

        amigos_com_info = _amigos_com_info(perfil_visitado_perfil, user_logado)

        context['amigos_recentes'] = amigos_com_info[:8]
        context['amigos_com_info'] = amigos_com_info
        context['giphy_api_key'] = getattr(settings, 'GIPHY_API_KEY', 'dc6zaTOxFJmzC')

        return context


class EditarPerfilView(LoginRequiredMixin, UpdateView):
    model = Perfil
    form_class = PerfilForm
    template_name = 'perfis/editar_perfil.html'
    success_url = reverse_lazy('perfis:meu_perfil')

    def get_object(self):
        return self.request.user.perfil

    def form_valid(self, form):
        from social.utils.image_moderation import analisar_imagem

        perfil_atual = self.get_object()

        old_foto_name = perfil_atual.foto.name if perfil_atual.foto else None
        old_banner_name = perfil_atual.banner.name if perfil_atual.banner else None

        removeu_foto = self.request.POST.get('foto-clear') == 'true'
        removeu_banner = self.request.POST.get('banner-clear') == 'true'

        tem_nova_foto = bool(form.cleaned_data.get('foto') and hasattr(form.cleaned_data['foto'], 'file'))
        tem_novo_banner = bool(form.cleaned_data.get('banner') and hasattr(form.cleaned_data['banner'], 'file'))

        response = super().form_valid(form)
        perfil = self.object

        if removeu_foto:
            perfil.foto = 'fotos_perfil/default.jpg'
            perfil.save(update_fields=['foto'])
            messages.success(self.request, "Foto removida. Avatar padrão restaurado.")
            return response

        if removeu_banner:
            if old_banner_name:
                old_path = os.path.join(settings.MEDIA_ROOT, old_banner_name)
                if os.path.exists(old_path):
                    os.remove(old_path)
            perfil.banner = None
            perfil.save(update_fields=['banner'])
            messages.success(self.request, "Banner removido.")
            return response

        if tem_nova_foto:
            foto_path = perfil.foto.path
            try:
                foto_segura, _ = analisar_imagem(foto_path)
            except Exception:
                logger.exception('Falha ao moderar a foto de perfil')
                foto_segura = None
            if not foto_segura:
                if os.path.exists(foto_path):
                    os.remove(foto_path)
                perfil.foto = old_foto_name or 'fotos_perfil/default.jpg'
                perfil.save(update_fields=['foto'])
                if foto_segura is None:
                    messages.error(self.request, "Não foi possível verificar sua foto agora. Tente novamente em instantes.")
                else:
                    messages.error(self.request, "Sua foto foi recusada por conter conteúdo inapropriado.")
                return redirect(reverse('perfis:editar_perfil'))

        if tem_novo_banner:
            banner_path = perfil.banner.path
            try:
                banner_seguro, _ = analisar_imagem(banner_path)
            except Exception:
                logger.exception('Falha ao moderar o banner do perfil')
                banner_seguro = None
            if not banner_seguro:
                if os.path.exists(banner_path):
                    os.remove(banner_path)
                perfil.banner = old_banner_name
                perfil.save(update_fields=['banner'])
                if banner_seguro is None:
                    messages.error(self.request, "Não foi possível verificar seu banner agora. Tente novamente em instantes.")
                else:
                    messages.error(self.request, "Seu banner foi recusado por conter conteúdo inapropriado.")
                return redirect(reverse('perfis:editar_perfil'))

        raw_banner_position = self.request.POST.get('banner_position')
        if raw_banner_position is not None:
            safe_position = sanitize_banner_position(raw_banner_position)
            if perfil.banner_position != safe_position:
                perfil.banner_position = safe_position
                perfil.save(update_fields=['banner_position'])

        messages.success(self.request, "Perfil atualizado com sucesso!")
        return response


class CustomPasswordSetView(PasswordSetView):
    form_class = SetPasswordCaptchaForm

    def form_valid(self, form):
        if not form.cleaned_data.get('captcha'):
            messages.error(self.request, "Verificação reCAPTCHA falhou. Tente novamente.")
            return self.form_invalid(form)
        return super().form_valid(form)


@login_required
def api_check_status(request):
    allowed, _ = throttle_request(request, scope='api_check_status', limit=60, window_seconds=60)
    if not allowed:
        return JsonResponse({'error': 'Muitas requisições. Tente novamente em instantes.'}, status=429)

    ids_param = request.GET.get('ids', '')
    ids = [i for i in ids_param.split(',') if i.isdigit()][:100]

    allowed_ids = {str(uid) for uid in request.user.perfil.amigos.values_list('id', flat=True)}
    allowed_ids.add(str(request.user.id))

    filtered_ids = [uid for uid in ids if uid in allowed_ids]
    ocultos = {
        str(uid)
        for uid in UserPrivacySettings.objects.filter(
            user_id__in=filtered_ids, show_online_status=False
        ).values_list('user_id', flat=True)
    } - {str(request.user.id)}
    status_data = {
        user_id: (False if user_id in ocultos else is_user_online(user_id))
        for user_id in filtered_ids
    }
    return JsonResponse(status_data)


@login_required
def api_atividades(request):
    allowed, _ = throttle_request(request, scope='api_atividades', limit=30, window_seconds=60)
    if not allowed:
        return JsonResponse({'error': 'Muitas requisições. Tente novamente em instantes.'}, status=429)

    user_id = request.GET.get('user_id')

    try:
        page = max(1, int(request.GET.get('page', 1)))
    except (TypeError, ValueError):
        return JsonResponse({'error': 'page inválida'}, status=400)

    try:
        page_size = min(20, max(1, int(request.GET.get('page_size', 8))))
    except (TypeError, ValueError):
        return JsonResponse({'error': 'page_size inválido'}, status=400)

    if not user_id or not user_id.isdigit():
        return JsonResponse({'error': 'user_id inválido'}, status=400)

    user = get_object_or_404(User, id=user_id)
    if (
        user.id != request.user.id
        and not request.user.perfil.amigos.filter(id=user.id).exists()
        and not request.user.is_staff
    ):
        return JsonResponse({'error': 'Acesso negado'}, status=403)

    atividades = _exclude_friendship_activities(
        Atividade.objects.filter(ator=user).select_related('content_type')
    ).order_by('-timestamp')
    total = atividades.count()

    start = (page - 1) * page_size
    end = start + page_size
    page_items = list(atividades[start:end])

    gfk_map = {}
    for a in page_items:
        if a.content_type_id and a.object_id:
            gfk_map.setdefault(a.content_type_id, set()).add(a.object_id)

    content_cache = {}
    for ct_id, obj_ids in gfk_map.items():
        try:
            ct = ContentType.objects.get_for_id(ct_id)
            model_class = ct.model_class()
            if model_class is None:
                continue
            if model_class == Partida:
                qs = (
                    model_class.objects.filter(id__in=obj_ids)
                    .select_related('quadra')
                    .prefetch_related('quadra__fotos')
                )
            else:
                qs = model_class.objects.filter(id__in=obj_ids)
            for obj in qs:
                content_cache[(ct_id, obj.id)] = obj
        except Exception:
            logger.debug('Falha ao pré-carregar objeto GFK (ct_id=%s)', ct_id, exc_info=True)

    items = []
    for a in page_items:
        obj = content_cache.get((a.content_type_id, a.object_id))
        a.alvo = obj
        quadra = getattr(obj, 'quadra', None)

        quadra_foto_url = None
        if quadra:
            foto = quadra.foto_principal()
            if foto and getattr(foto, 'imagem', None):
                quadra_foto_url = foto.imagem.url

        titulo_obj = getattr(obj, 'titulo', '') if obj else ''

        items.append({
            'id': a.id,
            'verbo': a.verbo,
            'descricao': a.get_descricao_formatada(),
            'timestamp': a.timestamp.strftime('%d/%m/%Y %H:%M'),
            'titulo': titulo_obj,
            'quadra_nome': getattr(quadra, 'nome', None),
            'quadra_bairro': getattr(quadra, 'get_bairro_display', lambda: None)() if quadra else None,
            'quadra_foto_url': quadra_foto_url,
        })

    return JsonResponse({
        'page': page,
        'page_size': page_size,
        'total': total,
        'activities': items,
    })


@login_required
def api_solicitacoes_amizade(request):
    """Retorna notificações de amizade pendentes recebidas do usuário logado."""
    allowed, _ = throttle_request(request, scope='api_solicitacoes_amizade', limit=60, window_seconds=60)
    if not allowed:
        return JsonResponse({'error': 'Muitas requisições. Tente novamente em instantes.'}, status=429)

    user = request.user
    recebidas = (
        SolicitacaoAmizade.objects.filter(receptor=user, aceito=False)
        .select_related('solicitante', 'solicitante__perfil')
        .order_by('-timestamp')
    )

    recebidas_data = [
        {
            'id': s.id,
            'usuario_id': s.solicitante.id,
            'username': s.solicitante.username,
            'foto_url': s.solicitante.perfil.foto.url if s.solicitante.perfil.foto else '/media/fotos_perfil/default.jpg',
            'tipo': 'recebida',
            'timestamp': s.timestamp.isoformat(),
        }
        for s in recebidas
    ]

    return JsonResponse({
        'recebidas': recebidas_data,
        'total': len(recebidas_data),
    })


@login_required
def api_perfil(request, user_id):
    allowed, _ = throttle_request(request, scope='api_perfil_modal', limit=60, window_seconds=60)
    if not allowed:
        return JsonResponse({'error': 'Muitas requisições. Tente novamente em instantes.'}, status=429)

    alvo = get_object_or_404(User.objects.select_related('perfil', 'privacy_settings'), id=user_id)
    viewer = request.user

    ja_sao_amigos = viewer.perfil.amigos.filter(id=alvo.id).exists()
    has_request = SolicitacaoAmizade.objects.filter(
        solicitante=viewer, receptor=alvo, aceito=False
    ).exists()

    privacy = getattr(alvo, 'privacy_settings', None)
    show_online_status = getattr(privacy, 'show_online_status', True)
    allow_friend_requests = getattr(privacy, 'allow_friend_requests', True)

    is_online = bool(is_user_online(alvo.id)) if show_online_status else False
    last_seen_dt = get_user_last_seen(alvo.id) or alvo.last_login

    perfil_restrito = (
        alvo.id != viewer.id
        and not ja_sao_amigos
        and not getattr(privacy, 'show_profile_public', True)
    )

    response = {
        'user': {
            'id': alvo.id,
            'username': alvo.username,
        },
        'perfil_privado': perfil_restrito,
        'foto': alvo.perfil.foto.url if alvo.perfil.foto else '',
        'banner': alvo.perfil.banner.url if getattr(alvo.perfil, 'banner', None) else '',
        'mini_bio': alvo.perfil.mini_bio if getattr(alvo.perfil, 'mini_bio', None) else '',
        'esporte': alvo.perfil.get_esportes_preferidos_display() if getattr(alvo.perfil, 'esportes_preferidos', None) else 'Não informado',
        'nivel': alvo.perfil.get_nivel_habilidade_display() if getattr(alvo.perfil, 'nivel_habilidade', None) else 'Não informado',
        'cidade': getattr(alvo.perfil, 'cidade', '') or '',
        'bairro': alvo.perfil.get_bairro_base_display() if getattr(alvo.perfil, 'bairro_base', None) else '',
        'member_since': alvo.date_joined.strftime('%m/%Y') if getattr(alvo, 'date_joined', None) else '—',
        'partidas_count': Partida.objects.filter(jogadores_confirmados=alvo).count(),
        'amigos_count': alvo.perfil.amigos.count(),
        'rating': getattr(alvo.perfil, 'rating', None),
        'is_friend': ja_sao_amigos,
        'has_request': has_request,
        'allow_friend_requests': allow_friend_requests,
        'show_online_status': show_online_status,
        'is_online': is_online,
        'last_seen_at': last_seen_dt.isoformat() if last_seen_dt else None,
        'last_seen_label': _format_last_seen_label(last_seen_dt),
    }

    if perfil_restrito:
        response.update({
            'banner': '',
            'mini_bio': '',
            'esporte': 'Não informado',
            'nivel': 'Não informado',
            'cidade': '',
            'bairro': '',
            'partidas_count': 0,
            'amigos_count': 0,
            'rating': None,
            'is_online': False,
            'last_seen_at': None,
            'last_seen_label': '',
        })

    return JsonResponse(response)


def _serialize_online_player(user_obj, friend_ids, is_online):
    last_seen_dt = get_user_last_seen(user_obj.id) or user_obj.last_login
    return {
        'id': user_obj.id,
        'username': user_obj.username,
        'avatar_url': user_obj.perfil.foto.url if user_obj.perfil.foto else '',
        'esporte': getattr(user_obj.perfil, 'esportes_preferidos', '') or 'Não informado',
        'nivel': getattr(user_obj.perfil, 'nivel_habilidade', '') or 'Não informado',
        'is_friend': user_obj.id in friend_ids,
        'is_online': is_online,
        'last_seen_label': _format_last_seen_label(last_seen_dt),
    }


@login_required
def api_online_players(request):
    allowed, _ = throttle_request(request, scope='api_online_players', limit=60, window_seconds=60)
    if not allowed:
        return JsonResponse({'error': 'Muitas requisições. Tente novamente em instantes.'}, status=429)

    q = (request.GET.get('q') or '').strip()
    try:
        limit = int(request.GET.get('limit', 14))
    except (TypeError, ValueError):
        limit = 14
    limit = max(1, min(limit, 40))

    friend_ids = set(request.user.perfil.amigos.values_list('id', flat=True))
    online_ids = list_online_user_ids(max_items=500)
    online_id_set = set(online_ids)
    self_online = bool(is_user_online(request.user.id) or is_user_online(request.user.username))

    visibility_filter = (
        (
            Q(privacy_settings__isnull=True)
            | Q(privacy_settings__show_profile_public=True)
            | Q(id__in=friend_ids)
        )
        & (
            Q(privacy_settings__isnull=True)
            | Q(privacy_settings__show_online_status=True)
        )
    )

    base_users = (
        User.objects.filter(is_active=True)
        .exclude(id=request.user.id)
        .filter(visibility_filter)
        .select_related('perfil', 'privacy_settings')
    )
    if q:
        base_users = base_users.filter(username__icontains=q)

    online_by_id = {u.id: u for u in base_users.filter(id__in=online_ids)}

    if not online_by_id:
        recent_login_threshold = timezone.now() - timedelta(hours=24)
        recent_login_ids = list(
            AccountLoginEvent.objects.filter(created_at__gte=recent_login_threshold)
            .order_by('-created_at')
            .values_list('user_id', flat=True)
            .distinct()[:500]
        )

        recent_qs = base_users.filter(id__in=recent_login_ids)
        if not recent_qs.exists():
            recent_threshold = timezone.now() - timedelta(minutes=30)
            recent_qs = base_users.filter(last_login__gte=recent_threshold)

        ordered_recent = list(recent_qs.order_by('-last_login')[:limit])
        payload_recent = [
            _serialize_online_player(user_obj, friend_ids, is_online=False)
            for user_obj in ordered_recent
        ]
        online_total_count = 1 if self_online else 0
        return JsonResponse({
            'count': len(payload_recent),
            'online_count': 0,
            'online_total_count': online_total_count,
            'self_online': self_online,
            'players': payload_recent,
        })

    ordered_users = [online_by_id[uid] for uid in online_ids if uid in online_by_id]
    ordered_users.sort(key=lambda u: (u.id not in friend_ids, u.username.lower()))

    payload_players = [
        _serialize_online_player(user_obj, friend_ids, is_online=(user_obj.id in online_id_set))
        for user_obj in ordered_users[:limit]
    ]

    online_count = sum(1 for item in payload_players if item['is_online'])
    online_total_count = online_count + (1 if self_online else 0)
    return JsonResponse({
        'count': len(payload_players),
        'online_count': online_count,
        'online_total_count': online_total_count,
        'self_online': self_online,
        'players': payload_players,
    })
