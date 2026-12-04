"""
Testes das correcoes de backend (seguranca, corridas, duplicacoes).

Os testes nao tocam no Redis real: a publicacao em tempo real e desligada em setUp,
para nao enviar eventos de teste para quem estiver com o app aberto.
"""
import io
import os
import re
import shutil
import tempfile
from datetime import timedelta
from unittest import mock

import requests
from allauth.account.models import EmailAddress
from allauth.socialaccount.models import SocialAccount
from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.module_loading import import_string
from PIL import Image

from app.feed_utils import parse_feed_filters, serialize_match_card_payload
from app.models import DataAccessRequest, DataDeletionRequest, Feedback, UserConsentLog
from app.utils import get_client_ip, redirect_back, table_exists
from app.views import (
    CustomSocialConnectionsView,
    _anonymize_user_account,
    _build_user_data_export_payload,
)
from conteudo import api_client
from partidas.models import AvaliacaoJogador, AvaliacaoQuadra, Esporte, Partida, PartidaRSVP
from perfis.forms import SetPasswordCaptchaForm
from perfis.models import Perfil, SolicitacaoAmizade, UserPrivacySettings
from perfis.signals import verificar_foto_google_login
from perfis.templatetags.custom_filters import asset_version
from perfis.views import _amigos_com_info
from quadras.models import FotoQuadra, Quadra
from social.models import Atividade, Comment, Post
from social.security import throttle_request


def _png_bytes():
    buffer = io.BytesIO()
    Image.new('RGB', (4, 4), (200, 30, 30)).save(buffer, format='PNG')
    return buffer.getvalue()


class BackendTestCase(TestCase):
    """Base: sem Redis real e com usuarios que ja aceitaram os termos (o middleware exige)."""

    def setUp(self):
        super().setUp()
        cache.clear()
        for alvo in (
            mock.patch('app.redis_utils.get_redis_client', return_value=None),
            mock.patch('social.views.get_redis_client', return_value=None),
            mock.patch('social.signals.r', None),
            mock.patch('app.views.buscar_noticias_esportivas', return_value=[]),
            mock.patch('app.views.buscar_clima_marica', return_value=None),
            mock.patch('app.views.buscar_previsao_chuva', return_value={}),
        ):
            alvo.start()
            self.addCleanup(alvo.stop)

    def criar_usuario(self, username):
        user = User.objects.create_user(username=username, password='senha-de-teste-123', email=f'{username}@teste.local')
        EmailAddress.objects.create(user=user, email=user.email, primary=True, verified=True)
        for tipo in (UserConsentLog.TYPE_TERMS, UserConsentLog.TYPE_PRIVACY):
            UserConsentLog.objects.create(user=user, consent_type=tipo, accepted=True)
        return user

    def entrar(self, user):
        self.client.force_login(user)

    def criar_partida(self, organizador, vagas=2, quando=None, **extra):
        esporte, _ = Esporte.objects.get_or_create(nome='Futebol')
        quadra = extra.pop('quadra', None) or Quadra.objects.create(nome='Quadra Teste', bairro='centro')
        partida = Partida.objects.create(
            organizador=organizador,
            titulo='Racha de teste',
            esporte=esporte,
            quadra=quadra,
            data_hora=quando or timezone.now() + timedelta(days=1),
            jogadores_necessarios=vagas,
            **extra,
        )
        partida.jogadores_confirmados.add(organizador)
        return partida


# ----------------------------------------------------------------------
# helpers compartilhados
# ----------------------------------------------------------------------
class UtilsTests(BackendTestCase):
    def test_get_client_ip_ignora_x_forwarded_for_invalido(self):
        request = RequestFactory().get('/', HTTP_X_FORWARDED_FOR='nao-e-um-ip', REMOTE_ADDR='10.0.0.7')
        self.assertEqual(get_client_ip(request), '10.0.0.7')

    def test_get_client_ip_usa_primeiro_ip_valido_do_cabecalho(self):
        request = RequestFactory().get('/', HTTP_X_FORWARDED_FOR='203.0.113.9, 10.0.0.1', REMOTE_ADDR='10.0.0.7')
        self.assertEqual(get_client_ip(request), '203.0.113.9')

    def test_get_client_ip_sem_nenhum_ip_valido(self):
        request = RequestFactory().get('/', HTTP_X_FORWARDED_FOR='lixo', REMOTE_ADDR='')
        self.assertIsNone(get_client_ip(request))

    def test_redirect_back_recusa_referer_de_outro_site(self):
        request = RequestFactory().get('/', HTTP_REFERER='https://site-malicioso.example/x', HTTP_HOST='testserver')
        response = redirect_back(request, default='feed')
        self.assertEqual(response.url, reverse('feed'))

    def test_redirect_back_aceita_referer_do_proprio_site(self):
        request = RequestFactory().get('/', HTTP_REFERER='http://testserver/perfis/meu/', HTTP_HOST='testserver')
        response = redirect_back(request, default='feed')
        self.assertEqual(response.url, 'http://testserver/perfis/meu/')

    def test_table_exists(self):
        self.assertTrue(table_exists(Partida._meta.db_table))
        self.assertFalse(table_exists('tabela_que_nao_existe'))


class ThrottleTests(BackendTestCase):
    def _request(self):
        request = RequestFactory().get('/', REMOTE_ADDR='10.0.0.9')
        request.user = mock.Mock(is_authenticated=False)
        return request

    def test_bloqueia_depois_do_limite(self):
        request = self._request()
        resultados = [throttle_request(request, 'teste', limit=3, window_seconds=60)[0] for _ in range(5)]
        self.assertEqual(resultados, [True, True, True, False, False])

    def test_chave_que_expira_no_meio_nao_levanta_erro(self):
        request = self._request()
        throttle_request(request, 'corrida', limit=3, window_seconds=60)
        with mock.patch('social.security.cache.incr', side_effect=ValueError):
            permitido, restantes = throttle_request(request, 'corrida', limit=3, window_seconds=60)
        self.assertTrue(permitido)
        self.assertEqual(restantes, 2)


# ----------------------------------------------------------------------
# feed
# ----------------------------------------------------------------------
class FeedTests(BackendTestCase):
    def test_parse_feed_filters_descarta_esporte_nao_numerico(self):
        self.assertEqual(parse_feed_filters({'esporte': 'abc'})['esporte'], 'todos')
        self.assertEqual(parse_feed_filters({'esporte': '12'})['esporte'], '12')
        self.assertEqual(parse_feed_filters({'esporte': '²'})['esporte'], 'todos')

    def test_feed_aguenta_filtros_invalidos(self):
        user = self.criar_usuario('ana')
        self.entrar(user)
        for query in ('esporte=abc', 'date_filter=custom&custom_date=2026-02-31', 'date_filter=custom&custom_time=99:99'):
            with self.subTest(query=query):
                response = self.client.get(f"{reverse('feed')}?{query}")
                self.assertEqual(response.status_code, 200)

    def test_endpoints_json_do_feed_aguentam_filtros_invalidos(self):
        user = self.criar_usuario('ana')
        self.entrar(user)
        for nome in ('feed_matches_region', 'feed_dashboard_metrics'):
            with self.subTest(view=nome):
                response = self.client.get(f"{reverse(nome)}?esporte=abc&date_filter=custom&custom_date=2026-02-31")
                self.assertEqual(response.status_code, 200)

    def test_feed_filtra_por_esporte_e_reflete_no_contexto(self):
        user = self.criar_usuario('ana')
        partida = self.criar_partida(user)
        self.entrar(user)
        response = self.client.get(f"{reverse('feed')}?esporte={partida.esporte_id}")
        self.assertEqual([p.id for p in response.context['partidas']], [partida.id])
        self.assertEqual(response.context['esporte_atual_nome'], 'Futebol')
        outro = Esporte.objects.create(nome='Vôlei')
        response = self.client.get(f"{reverse('feed')}?esporte={outro.id}")
        self.assertEqual(response.context['partidas'], [])

    def test_payload_do_card_ao_vivo_inclui_foto_da_quadra(self):
        # foto_principal e um metodo: o payload usava o metodo em vez da foto e a capa nunca aparecia.
        org = self.criar_usuario('ana')
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        with override_settings(MEDIA_ROOT=media_root):
            quadra = Quadra.objects.create(nome='Com foto', bairro='centro')
            FotoQuadra.objects.create(quadra=quadra, imagem=SimpleUploadedFile('q.png', _png_bytes(), content_type='image/png'))
            partida = self.criar_partida(org, quadra=quadra)
            partida = Partida.objects.select_related('quadra', 'esporte', 'organizador').prefetch_related(
                'jogadores_confirmados', 'quadra__fotos').get(pk=partida.pk)
            payload = serialize_match_card_payload(partida)
        self.assertTrue(payload['cover_url'].endswith('.png'), payload['cover_url'])

    def test_foto_principal_usa_o_prefetch(self):
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        with override_settings(MEDIA_ROOT=media_root):
            quadra = Quadra.objects.create(nome='Com foto', bairro='centro')
            self.assertIsNone(quadra.foto_principal())
            FotoQuadra.objects.create(quadra=quadra, imagem=SimpleUploadedFile('a.png', _png_bytes(), content_type='image/png'))
            quadra = Quadra.objects.prefetch_related('fotos').get(pk=quadra.pk)
            with self.assertNumQueries(0):
                self.assertIsNotNone(quadra.foto_principal())


# ----------------------------------------------------------------------
# partidas
# ----------------------------------------------------------------------
class PartidaTests(BackendTestCase):
    def test_nao_deixa_passar_do_limite_de_vagas(self):
        org = self.criar_usuario('org')
        a, b = self.criar_usuario('a'), self.criar_usuario('b')
        partida = self.criar_partida(org, vagas=2)  # organizador ja ocupa 1 vaga

        self.entrar(a)
        self.client.post(reverse('partidas:registrar_interesse_partida', args=[partida.id]))
        self.entrar(b)
        self.client.post(reverse('partidas:registrar_interesse_partida', args=[partida.id]))

        self.assertEqual(partida.jogadores_confirmados.count(), 2)
        self.assertFalse(partida.jogadores_confirmados.filter(pk=b.pk).exists())

    def test_nao_entra_em_partida_que_ja_passou(self):
        org = self.criar_usuario('org')
        a = self.criar_usuario('a')
        partida = self.criar_partida(org, vagas=5, quando=timezone.now() - timedelta(hours=1))
        self.entrar(a)
        for nome in ('registrar_interesse_partida', 'confirmar_presenca_partida'):
            self.client.post(reverse(f'partidas:{nome}', args=[partida.id]))
        self.assertFalse(partida.jogadores_confirmados.filter(pk=a.pk).exists())

    def test_aprovar_jogador_nao_volta_para_site_externo(self):
        org = self.criar_usuario('org')
        a = self.criar_usuario('a')
        partida = self.criar_partida(org, vagas=5)
        PartidaRSVP.objects.create(partida=partida, jogador=a, status=PartidaRSVP.STATUS_AGUARDANDO)
        self.entrar(org)
        response = self.client.post(
            reverse('partidas:aprovar_jogador_partida', args=[partida.id, a.id]),
            HTTP_REFERER='https://site-malicioso.example/',
        )
        self.assertEqual(response.status_code, 302)
        self.assertNotIn('site-malicioso', response.url)

    def test_signal_nao_quebra_ao_adicionar_pelo_lado_do_usuario(self):
        org = self.criar_usuario('org')
        a = self.criar_usuario('a')
        partida = self.criar_partida(org, vagas=5)
        a.partidas_confirmadas.add(partida)  # reverse=True: instance e o User
        self.assertTrue(partida.jogadores_confirmados.filter(pk=a.pk).exists())

    def test_cancelar_partida_so_pelo_organizador(self):
        org = self.criar_usuario('org')
        a = self.criar_usuario('a')
        partida = self.criar_partida(org)
        self.entrar(a)
        response = self.client.post(reverse('partidas:cancelar_partida', args=[partida.id]))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Partida.objects.filter(pk=partida.pk).exists())
        self.entrar(org)
        self.client.post(reverse('partidas:cancelar_partida', args=[partida.id]))
        self.assertFalse(Partida.objects.filter(pk=partida.pk).exists())

    def test_sair_da_partida_remove_rsvp_e_permite_reentrar(self):
        org = self.criar_usuario('org')
        jogador = self.criar_usuario('jogador')
        partida = self.criar_partida(org, vagas=5)

        self.entrar(jogador)
        self.client.post(reverse('partidas:registrar_interesse_partida', args=[partida.id]))
        self.assertTrue(partida.jogadores_confirmados.filter(pk=jogador.pk).exists())
        self.assertTrue(PartidaRSVP.objects.filter(partida=partida, jogador=jogador).exists())

        self.client.post(reverse('partidas:sair_da_partida', args=[partida.id]))
        self.assertFalse(partida.jogadores_confirmados.filter(pk=jogador.pk).exists())
        self.assertFalse(PartidaRSVP.objects.filter(partida=partida, jogador=jogador).exists())

        self.client.post(reverse('partidas:registrar_interesse_partida', args=[partida.id]))
        self.assertTrue(partida.jogadores_confirmados.filter(pk=jogador.pk).exists())
        self.assertTrue(
            PartidaRSVP.objects.filter(
                partida=partida,
                jogador=jogador,
                status=PartidaRSVP.STATUS_CONFIRMADO,
            ).exists()
        )


class AvaliacaoTests(BackendTestCase):
    def setUp(self):
        super().setUp()
        self.org = self.criar_usuario('org')
        self.a = self.criar_usuario('a')
        self.b = self.criar_usuario('b')
        self.partida = self.criar_partida(self.org, vagas=5, quando=timezone.now() - timedelta(hours=3))
        self.partida.jogadores_confirmados.add(self.a, self.b)
        self.url = reverse('partidas:avaliar_partida', args=[self.partida.id])

    def _post(self, **extra):
        dados = {
            'nota_quadra': '5', 'comentario': 'boa',
            'form-TOTAL_FORMS': '2', 'form-INITIAL_FORMS': '0',
            'form-MIN_NUM_FORMS': '0', 'form-MAX_NUM_FORMS': '1000',
            'form-0-nota_fair_play': '4', 'form-1-nota_fair_play': '3',
        }
        dados.update(extra)
        return self.client.post(self.url, dados)

    def test_quem_nao_jogou_nao_avalia(self):
        estranho = self.criar_usuario('estranho')
        self.entrar(estranho)
        self._post()
        self.assertEqual(AvaliacaoQuadra.objects.count(), 0)

    def test_nao_avalia_partida_que_ainda_nao_aconteceu(self):
        futura = self.criar_partida(self.org, vagas=5)
        futura.jogadores_confirmados.add(self.a)
        self.entrar(self.a)
        self.client.post(reverse('partidas:avaliar_partida', args=[futura.id]), {'nota_quadra': '5'})
        self.assertEqual(AvaliacaoQuadra.objects.count(), 0)

    def test_participante_avalia_quadra_e_jogadores(self):
        self.entrar(self.a)
        response = self._post()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(AvaliacaoQuadra.objects.filter(avaliador=self.a).count(), 1)
        self.assertEqual(AvaliacaoJogador.objects.filter(avaliador=self.a).count(), 2)

    def test_post_adulterado_nao_altera_avaliacao_de_outra_pessoa(self):
        alheia = AvaliacaoJogador.objects.create(partida=self.partida, avaliador=self.b, avaliado=self.org, nota_fair_play=5)
        self.entrar(self.a)
        # tenta "reeditar" a avaliacao existente mandando INITIAL_FORMS e o id dela
        self._post(**{'form-INITIAL_FORMS': '1', 'form-0-id': str(alheia.pk), 'form-0-nota_fair_play': '1'})
        alheia.refresh_from_db()
        self.assertEqual(alheia.nota_fair_play, 5)
        self.assertEqual(alheia.avaliador, self.b)

    def test_total_de_forms_maior_que_o_de_jogadores_nao_derruba(self):
        self.entrar(self.a)
        response = self._post(**{'form-TOTAL_FORMS': '50'})
        self.assertEqual(response.status_code, 302)

    def test_segunda_avaliacao_e_recusada(self):
        self.entrar(self.a)
        self._post()
        self._post()
        self.assertEqual(AvaliacaoQuadra.objects.filter(avaliador=self.a).count(), 1)

    def test_avaliar_partida_get_renderiza_nomes_do_formset(self):
        self.entrar(self.a)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        html = response.content.decode('utf-8')
        self.assertIn('name="form-TOTAL_FORMS"', html)
        self.assertIn('name="form-0-nota_fair_play"', html)
        self.assertIn('name="form-1-nota_fair_play"', html)
        self.assertNotIn(f'name="jogador_{self.org.id}"', html)


# ----------------------------------------------------------------------
# perfis
# ----------------------------------------------------------------------
class PerfilTests(BackendTestCase):
    def test_modal_de_perfil_privado_so_mostra_o_basico(self):
        dono = self.criar_usuario('dono')
        visitante = self.criar_usuario('visitante')
        dono.perfil.mini_bio = 'minha bio secreta'
        dono.perfil.cidade = 'Maricá'
        dono.perfil.save()
        UserPrivacySettings.objects.filter(user=dono).update(show_profile_public=False)

        self.entrar(visitante)
        dados = self.client.get(reverse('perfis:api_perfil', args=[dono.id])).json()
        self.assertTrue(dados['perfil_privado'])
        self.assertEqual(dados['mini_bio'], '')
        self.assertEqual(dados['cidade'], '')
        self.assertEqual(dados['user']['username'], 'dono')

    def test_amigo_ve_o_perfil_privado_completo(self):
        dono = self.criar_usuario('dono')
        amigo = self.criar_usuario('amigo')
        dono.perfil.mini_bio = 'minha bio'
        dono.perfil.save()
        dono.perfil.amigos.add(amigo)
        amigo.perfil.amigos.add(dono)
        UserPrivacySettings.objects.filter(user=dono).update(show_profile_public=False)

        self.entrar(amigo)
        dados = self.client.get(reverse('perfis:api_perfil', args=[dono.id])).json()
        self.assertFalse(dados['perfil_privado'])
        self.assertEqual(dados['mini_bio'], 'minha bio')

    def test_pagina_de_perfil_privado_redireciona_quem_nao_e_amigo(self):
        dono = self.criar_usuario('dono')
        visitante = self.criar_usuario('visitante')
        UserPrivacySettings.objects.filter(user=dono).update(show_profile_public=False)
        self.entrar(visitante)
        response = self.client.get(reverse('perfis:ver_perfil', args=['dono']))
        self.assertRedirects(response, reverse('perfis:lista_usuarios'), fetch_redirect_response=False)

    def test_perfil_publico_continua_abrindo(self):
        self.criar_usuario('dono')
        visitante = self.criar_usuario('visitante')
        self.entrar(visitante)
        self.assertEqual(self.client.get(reverse('perfis:ver_perfil', args=['dono'])).status_code, 200)

    def test_meu_perfil_lista_amigos_com_nivel_e_esporte_reais(self):
        eu = self.criar_usuario('eu')
        amigo = self.criar_usuario('amigo')
        amigo.perfil.nivel_habilidade = 'Avancado'
        amigo.perfil.esportes_preferidos = 'Futebol'
        amigo.perfil.save()
        eu.perfil.amigos.add(amigo)
        self.entrar(eu)
        with mock.patch('perfis.views.is_user_online', return_value=False):
            response = self.client.get(reverse('perfis:meu_perfil'))
        info = response.context['amigos_com_info'][0]
        self.assertEqual(info['nivel'], 'Avancado')
        self.assertEqual(info['esporte'], 'Futebol')

    def test_status_online_oculto_aparece_como_offline_para_amigos(self):
        eu = self.criar_usuario('eu')
        amigo = self.criar_usuario('amigo')
        eu.perfil.amigos.add(amigo)
        UserPrivacySettings.objects.filter(user=amigo).update(show_online_status=False)
        self.entrar(eu)
        with mock.patch('perfis.views.is_user_online', return_value=True):
            dados = self.client.get(reverse('perfis:api_check_status'), {'ids': str(amigo.id)}).json()
        self.assertEqual(dados, {str(amigo.id): False})

    def test_lista_de_usuarios_tem_ordem_estavel(self):
        eu = self.criar_usuario('eu')
        for nome in ('zeca', 'bia', 'ana'):
            self.criar_usuario(nome)
        self.entrar(eu)
        response = self.client.get(reverse('perfis:lista_usuarios'))
        self.assertEqual([u.username for u in response.context['usuarios']], ['ana', 'bia', 'zeca'])

    def test_lista_de_usuarios_oculta_inativos_e_perfis_privados_para_nao_amigos(self):
        eu = self.criar_usuario('eu')
        publico = self.criar_usuario('publico')
        inativo = self.criar_usuario('deleted_999')
        inativo.is_active = False
        inativo.save(update_fields=['is_active'])

        privado_estranho = self.criar_usuario('privado_estranho')
        UserPrivacySettings.objects.update_or_create(
            user=privado_estranho,
            defaults={'show_profile_public': False},
        )

        privado_amigo = self.criar_usuario('privado_amigo')
        UserPrivacySettings.objects.update_or_create(
            user=privado_amigo,
            defaults={'show_profile_public': False},
        )
        eu.perfil.amigos.add(privado_amigo)
        privado_amigo.perfil.amigos.add(eu)

        self.entrar(eu)
        response = self.client.get(reverse('perfis:lista_usuarios'))
        self.assertEqual(response.status_code, 200)
        nomes = [u.username for u in response.context['usuarios']]
        self.assertIn(publico.username, nomes)
        self.assertIn(privado_amigo.username, nomes)
        self.assertNotIn(inativo.username, nomes)
        self.assertNotIn(privado_estranho.username, nomes)

    def test_set_password_captcha_form_usa_campos_reais_do_allauth(self):
        user = self.criar_usuario('social_only')
        user.set_unusable_password()
        user.save(update_fields=['password'])

        form = SetPasswordCaptchaForm(user=user)
        nomes_layout = [p.name for p in form.helper.layout.get_field_names()]
        self.assertIn('password1', nomes_layout)
        self.assertIn('password2', nomes_layout)
        self.assertNotIn('new_password1', nomes_layout)
        self.assertNotIn('new_password2', nomes_layout)
        self.assertNotIn('oldpassword', nomes_layout)
        for campo in nomes_layout:
            self.assertIn(campo, form.fields)

    def test_login_com_x_forwarded_for_invalido_nao_quebra(self):
        user = self.criar_usuario('ana')
        response = self.client.post(
            reverse('account_login'),
            {'login': 'ana', 'password': 'senha-de-teste-123'},
            HTTP_X_FORWARDED_FOR='lixo-que-nao-e-ip',
        )
        self.assertIn(response.status_code, (200, 302))
        # o IP invalido do cabecalho e ignorado: cai no REMOTE_ADDR (ou None), nunca no lixo
        for evento in user.login_events.all():
            self.assertEqual(evento.ip_address, '127.0.0.1')


# ----------------------------------------------------------------------
# social
# ----------------------------------------------------------------------
class ChatTests(BackendTestCase):
    def test_imagem_do_chat_passa_pela_validacao_de_tipo(self):
        a, b = self.criar_usuario('a'), self.criar_usuario('b')
        a.perfil.amigos.add(b)
        self.entrar(a)
        falsa = SimpleUploadedFile('x.html', b'<script>alert(1)</script>', content_type='text/html')
        with override_settings(SOCIAL_ALLOWED_IMAGE_MIME_TYPES=('image/png',)):
            response = self.client.post(reverse('social:enviar_mensagem', args=['b']), {'conteudo': 'oi', 'imagem': falsa})
        self.assertEqual(response.status_code, 400)

    def test_mensagem_de_texto_continua_funcionando(self):
        a, b = self.criar_usuario('a'), self.criar_usuario('b')
        a.perfil.amigos.add(b)
        self.entrar(a)
        response = self.client.post(reverse('social:enviar_mensagem', args=['b']), {'conteudo': 'oi'})
        self.assertEqual(response.status_code, 200)

    def test_mensagem_longa_demais_e_recusada(self):
        a, b = self.criar_usuario('a'), self.criar_usuario('b')
        a.perfil.amigos.add(b)
        self.entrar(a)
        response = self.client.post(reverse('social:enviar_mensagem', args=['b']), {'conteudo': 'x' * 6000})
        self.assertEqual(response.status_code, 400)


class ModeracaoTests(BackendTestCase):
    def test_erro_na_analise_recusa_a_imagem_do_post(self):
        a = self.criar_usuario('a')
        self.entrar(a)
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        with override_settings(MEDIA_ROOT=media_root), \
                mock.patch('social.views.analisar_imagem', side_effect=RuntimeError('vision fora do ar')):
            imagem = SimpleUploadedFile('p.png', _png_bytes(), content_type='image/png')
            response = self.client.post(reverse('social:criar_post'), {'conteudo': 'oi', 'imagem': imagem})
        self.assertEqual(response.status_code, 503)

    def test_analisar_imagem_nao_engole_erros(self):
        from social.utils import image_moderation
        with mock.patch.object(image_moderation.vision, 'ImageAnnotatorClient', side_effect=RuntimeError('sem credencial')):
            with self.assertRaises(RuntimeError):
                image_moderation.analisar_imagem('/caminho/inexistente.png')


# ----------------------------------------------------------------------
# app (2FA, suporte, LGPD)
# ----------------------------------------------------------------------
class DoisFatoresTests(BackendTestCase):
    def _view(self, user):
        request = RequestFactory().get('/')
        request.user = user
        request.session = self.client.session
        view = CustomSocialConnectionsView()
        view.request = request
        return view, request

    def test_codigo_e_bloqueado_depois_de_cinco_erros(self):
        user = self.criar_usuario('ana')
        view, _request = self._view(user)
        with mock.patch('app.views.send_mail'):
            view._issue_two_factor_code(target_enabled=True)
        for _ in range(5):
            ok, _msg = view._verify_two_factor_code('000000')
            self.assertFalse(ok)
        ok, msg = view._verify_two_factor_code('000000')
        self.assertFalse(ok)
        self.assertIn('Muitas tentativas', msg)
        # depois do bloqueio nao existe mais codigo pendente
        self.assertIn('Nenhum código pendente', view._verify_two_factor_code('123456')[1])

    def test_codigo_correto_funciona(self):
        user = self.criar_usuario('ana')
        view, _request = self._view(user)
        enviados = []
        with mock.patch('app.views.send_mail', side_effect=lambda **kw: enviados.append(kw['message'])):
            view._issue_two_factor_code(target_enabled=True)
        codigo = [parte for parte in enviados[0].split() if parte.isdigit() and len(parte) == 6][0]
        ok, ativado = view._verify_two_factor_code(codigo)
        self.assertTrue(ok)
        self.assertTrue(ativado)


class SuporteTests(BackendTestCase):
    def test_limite_de_envios_de_feedback(self):
        dados = {'categoria': 'bug', 'assunto': 'Erro', 'mensagem': 'Algo quebrou', 'email_contato': 'x@y.com'}
        for _ in range(5):
            self.client.post(reverse('feedback'), dados)
        resposta = self.client.post(reverse('feedback'), dados)
        self.assertRedirects(resposta, reverse('feedback'), fetch_redirect_response=False)
        self.assertEqual(Feedback.objects.count(), 5)


class LgpdTests(BackendTestCase):
    def _gerar_exportacao(self, user):
        self.entrar(user)
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        override = override_settings(MEDIA_ROOT=media_root)
        override.enable()
        self.addCleanup(override.disable)
        resposta = self.client.post(
            reverse('lgpd_request_data_access'), {'motivo': 'teste'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
        )
        self.assertEqual(resposta.status_code, 200, resposta.content)
        return DataAccessRequest.objects.get(user=user)

    def test_exportacao_so_e_baixada_pelo_dono(self):
        dono = self.criar_usuario('dono')
        estranho = self.criar_usuario('estranho')
        pedido = self._gerar_exportacao(dono)
        url = reverse('lgpd_download_data_export', args=[pedido.id])

        resposta = self.client.get(url)
        self.assertEqual(resposta.status_code, 200)
        self.assertIn('attachment', resposta['Content-Disposition'])
        corpo = b''.join(resposta.streaming_content)
        self.assertIn(b'dono@teste.local', corpo)

        self.entrar(estranho)
        self.assertEqual(self.client.get(url).status_code, 404)

        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)  # pede login

    def test_nome_do_arquivo_nao_e_adivinhavel(self):
        dono = self.criar_usuario('dono')
        pedido = self._gerar_exportacao(dono)
        nome = pedido.arquivo_exportacao.name
        self.assertNotIn(str(dono.pk) + '_', nome.split('/')[-1])
        self.assertGreaterEqual(len(nome.split('/')[-1]), 32)

    def test_exportacao_inclui_posts_comentarios_e_partidas_jogadas(self):
        dono = self.criar_usuario('dono')
        outro = self.criar_usuario('outro')
        post = Post(autor=dono, visibilidade=Post.VIS_PUBLICO)
        post.definir_conteudo('meu post')
        post.save()
        comentario = Comment(post=post, autor=dono)
        comentario.definir_conteudo('meu comentario')
        comentario.save()
        partida = self.criar_partida(outro, vagas=5)
        partida.jogadores_confirmados.add(dono)

        payload = _build_user_data_export_payload(dono)
        self.assertEqual([p['content'] for p in payload['posts']], ['meu post'])
        self.assertEqual([c['content'] for c in payload['comments']], ['meu comentario'])
        self.assertEqual([(m['id'], m['role']) for m in payload['matches']], [(partida.id, 'player')])

    def test_anonimizacao_remove_dados_pessoais(self):
        user = self.criar_usuario('ana')
        amigo = self.criar_usuario('bia')
        user.perfil.mini_bio = 'minha bio'
        user.perfil.cidade = 'Maricá'
        user.perfil.save()
        user.perfil.amigos.add(amigo)
        amigo.perfil.amigos.add(user)
        SocialAccount.objects.create(user=user, provider='google', uid='123', extra_data={'email': 'ana@x.com'})
        SolicitacaoAmizade.objects.create(solicitante=amigo, receptor=user)

        _anonymize_user_account(user)

        user.refresh_from_db()
        self.assertTrue(user.username.startswith('deleted_'))
        self.assertFalse(user.is_active)
        self.assertEqual(EmailAddress.objects.filter(user=user).count(), 0)
        self.assertEqual(SocialAccount.objects.filter(user=user).count(), 0)
        self.assertEqual(SolicitacaoAmizade.objects.count(), 0)
        self.assertEqual(user.perfil.mini_bio, '')
        self.assertIsNone(user.perfil.cidade)
        self.assertFalse(amigo.perfil.amigos.filter(pk=user.pk).exists())

    def test_confirmacao_de_exclusao_exige_post_e_nao_exclui_no_get(self):
        user = self.criar_usuario('ana')
        pedido = DataDeletionRequest.objects.create(
            user=user,
            motivo='encerrar conta',
            confirm_token='token-confirmacao-exclusao-123',
            data_expiracao=timezone.now() + timedelta(hours=24),
        )
        url = reverse('lgpd_confirm_account_deletion', kwargs={'token': pedido.confirm_token})

        resposta_get = self.client.get(url)
        self.assertEqual(resposta_get.status_code, 200)
        user.refresh_from_db()
        pedido.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(user.username, 'ana')
        self.assertEqual(pedido.status, DataDeletionRequest.STATUS_PENDING)

        resposta_post = self.client.post(url)
        self.assertIn(resposta_post.status_code, (200, 302))
        user.refresh_from_db()
        pedido.refresh_from_db()
        self.assertFalse(user.is_active)
        self.assertTrue(user.username.startswith('deleted_'))
        self.assertEqual(pedido.status, DataDeletionRequest.STATUS_COMPLETED)


# ----------------------------------------------------------------------
# comandos de manutencao
# ----------------------------------------------------------------------
class ComandosTests(BackendTestCase):
    def test_cleanup_duplicates_nao_apaga_verbos_diferentes(self):
        org = self.criar_usuario('org')
        partida = self.criar_partida(org)
        ct = ContentType.objects.get_for_model(Partida)
        Atividade.objects.filter(content_type=ct, object_id=partida.id).delete()
        Atividade.objects.create(ator=org, verbo='criou', content_type=ct, object_id=partida.id)
        Atividade.objects.create(ator=org, verbo='avaliou', content_type=ct, object_id=partida.id)
        Atividade.objects.create(ator=org, verbo='avaliou', content_type=ct, object_id=partida.id)  # duplicada de verdade

        call_command('cleanup_duplicates', stdout=io.StringIO())

        verbos = sorted(Atividade.objects.filter(content_type=ct, object_id=partida.id).values_list('verbo', flat=True))
        self.assertEqual(verbos, ['avaliou', 'criou'])


# ----------------------------------------------------------------------
# conteudo (APIs externas)
# ----------------------------------------------------------------------
class ApiClientTests(BackendTestCase):
    def test_erro_nao_vaza_a_chave_da_api_no_log(self):
        chave = 'CHAVE-SECRETA-DE-TESTE-123'
        erro = requests.exceptions.ConnectionError(f'falha em https://api.exemplo.com/?apiKey={chave}')
        with override_settings(NEWS_API_KEY=chave, OPENWEATHER_API_KEY=chave), \
                mock.patch('conteudo.api_client.requests.get', side_effect=erro), \
                self.assertLogs('conteudo.api_client', level='WARNING') as logs:
            self.assertEqual(api_client.buscar_noticias_esportivas(), [])
            self.assertIsNone(api_client.buscar_clima_marica())
        self.assertNotIn(chave, '\n'.join(logs.output))

    def test_falha_e_guardada_e_nao_repete_a_chamada(self):
        with override_settings(NEWS_API_KEY='x'), \
                mock.patch('conteudo.api_client.requests.get', side_effect=requests.exceptions.Timeout()) as chamada:
            api_client.buscar_noticias_esportivas()
            api_client.buscar_noticias_esportivas()
        self.assertEqual(chamada.call_count, 1)

    def test_chave_vai_no_cabecalho_e_nao_na_url(self):
        resposta = mock.Mock()
        resposta.json.return_value = {'articles': [{'title': 'Gol'}]}
        with override_settings(NEWS_API_KEY='abc123'), \
                mock.patch('conteudo.api_client.requests.get', return_value=resposta) as chamada:
            api_client.buscar_noticias_esportivas()
        args, kwargs = chamada.call_args
        self.assertNotIn('abc123', args[0])
        self.assertEqual(kwargs['headers'], {'X-Api-Key': 'abc123'})


class ConfiguracaoTests(BackendTestCase):
    def test_account_forms_apontam_para_classes_que_existem(self):
        for chave, caminho in settings.ACCOUNT_FORMS.items():
            with self.subTest(form=chave):
                self.assertTrue(callable(import_string(caminho)))


class DesempenhoTests(BackendTestCase):
    def test_versao_dos_estaticos_e_estavel_entre_chamadas(self):
        primeira, segunda = asset_version(), asset_version()
        self.assertEqual(primeira, segunda)
        self.assertTrue(primeira.isdigit())

    def test_paginas_nao_usam_mais_timestamp_a_cada_segundo(self):
        user = self.criar_usuario('ana')
        self.entrar(user)
        html = self.client.get(reverse('feed')).content.decode()
        self.assertIn(f'?v={asset_version()}', html)

    def test_lista_de_amigos_calcula_comuns_e_usa_poucas_consultas(self):
        eu = self.criar_usuario('eu')
        outros = [self.criar_usuario(f'amigo{i}') for i in range(6)]
        for amigo in outros:
            eu.perfil.amigos.add(amigo)
            amigo.perfil.amigos.add(eu)
        # amigo0 e amigo1 tambem sao amigos entre si; as duas jogaram a mesma partida que eu
        outros[0].perfil.amigos.add(outros[1])
        outros[1].perfil.amigos.add(outros[0])
        partida = self.criar_partida(eu, vagas=10)
        partida.jogadores_confirmados.add(outros[0], outros[1])

        with mock.patch('perfis.views.is_user_online', return_value=False):
            with self.assertNumQueries(6):
                dados = _amigos_com_info(Perfil.objects.get(user=eu), eu)

        por_nome = {d['amigo'].username: d for d in dados}
        self.assertEqual(len(dados), 6)
        self.assertEqual(por_nome['amigo0']['amigos_comuns'], 1)
        self.assertEqual(por_nome['amigo0']['partidas_comuns'], 1)
        self.assertEqual(por_nome['amigo2']['partidas_comuns'], 0)


class AbasDoFeedTests(BackendTestCase):
    IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1'
    DESKTOP = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130'

    def _html(self, query='', agente=None):
        user = self.criar_usuario('ana')
        self.entrar(user)
        resposta = self.client.get(f"{reverse('feed')}{query}", HTTP_USER_AGENT=agente or self.IPHONE)
        self.assertEqual(resposta.status_code, 200)
        return resposta.content.decode()

    def _ativas(self, html):
        ativas = []
        for aba in ('partidas', 'atividades', 'noticias'):
            tag = re.search(r'<div[^>]*id="tab-%s"[^>]*>' % aba, html)
            self.assertIsNotNone(tag, f'aba {aba} ausente do HTML')
            if 'mobile-active-tab' in tag.group(0):
                ativas.append(aba)
        return ativas

    def test_celular_recebe_as_tres_abas_no_mesmo_html(self):
        html = self._html('?aba=atividades')
        self.assertEqual(self._ativas(html), ['atividades'])
        self.assertIn('data-active-tab="atividades"', html)
        self.assertIn('data-feed-tab="noticias"', html)  # barra inferior com as abas locais

    def test_aba_padrao_e_partidas(self):
        self.assertEqual(self._ativas(self._html()), ['partidas'])

    def test_aba_invalida_cai_em_partidas(self):
        html = self._html('?aba=qualquer-coisa')
        self.assertEqual(self._ativas(html), ['partidas'])
        self.assertIn('data-active-tab="partidas"', html)

    def test_desktop_continua_com_as_tres_colunas(self):
        html = self._html('', agente=self.DESKTOP)
        self.assertEqual(len(self._ativas(html)), 1)
        for aba in ('partidas', 'atividades', 'noticias'):
            self.assertIn(f'id="tab-{aba}"', html)


class FotoGoogleTests(BackendTestCase):
    def test_login_rebaixa_foto_google_quando_arquivo_sumiu(self):
        user = self.criar_usuario('gia')
        SocialAccount.objects.create(user=user, provider='google', uid='9',
                                     extra_data={'picture': 'https://lh3.googleusercontent.com/x'})
        Perfil.objects.filter(user=user).update(foto='fotos_perfil/google_avatar_gia.jpg')
        user = User.objects.get(pk=user.pk)

        with mock.patch('perfis.signals._baixar_imagem_remota', return_value=_png_bytes()) as baixar:
            with override_settings(MEDIA_ROOT=tempfile.mkdtemp()):
                verificar_foto_google_login(None, None, user)
        self.assertTrue(baixar.called)

    def test_serve_media_restaura_foto_google_quando_arquivo_sumiu(self):
        user = self.criar_usuario('gia_render')
        SocialAccount.objects.create(user=user, provider='google', uid='10',
                                     extra_data={'picture': 'https://lh3.googleusercontent.com/x'})
        Perfil.objects.filter(user=user).update(foto='fotos_perfil/google_avatar_render.jpg')

        temp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp_media, True)
        restored_path = os.path.join(temp_media, 'fotos_perfil', 'google_avatar_render.jpg')
        self.assertFalse(os.path.exists(restored_path))

        with mock.patch('perfis.signals._baixar_imagem_remota', return_value=_png_bytes()) as baixar:
            with override_settings(MEDIA_ROOT=temp_media):
                resp = self.client.get('/media/fotos_perfil/google_avatar_render.jpg')

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(baixar.called)
        self.assertTrue(os.path.exists(restored_path))
        if hasattr(resp, 'close'):
            resp.close()

    def test_serve_media_redireciona_google_quando_download_falha(self):
        user = self.criar_usuario('gia_redirect')
        SocialAccount.objects.create(user=user, provider='google', uid='11',
                                     extra_data={'picture': 'https://lh3.googleusercontent.com/x'})
        Perfil.objects.filter(user=user).update(foto='fotos_perfil/google_avatar_redirect.jpg')

        temp_media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temp_media, True)

        with mock.patch('perfis.signals._baixar_imagem_remota', return_value=None) as baixar:
            with override_settings(MEDIA_ROOT=temp_media):
                resp = self.client.get('/media/fotos_perfil/google_avatar_redirect.jpg')

        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp['Location'], 'https://lh3.googleusercontent.com/x')
        self.assertTrue(baixar.called)
