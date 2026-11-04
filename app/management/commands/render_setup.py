"""Preparacao idempotente para hospedagem (Render): Site, esportes, quadras e fotos."""
import os

from django.contrib.sites.models import Site
from django.core.management import call_command
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Ajusta o Site e popula dados iniciais (idempotente)."

    def handle(self, *args, **options):
        host = os.environ.get('RENDER_EXTERNAL_HOSTNAME') or os.environ.get('DOMAIN')
        if host:
            Site.objects.update_or_create(pk=1, defaults={'domain': host, 'name': 'EsporteFY'})
            self.stdout.write(f'Site configurado: {host}')

        # Mantem as chaves OAuth em sincronia com o ambiente (get_or_create nao atualiza).
        from allauth.socialaccount.models import SocialApp
        site = Site.objects.get(pk=1)
        for provider, nome in (('google', 'Google'), ('github', 'GitHub')):
            cid = os.environ.get(f'{provider.upper()}_CLIENT_ID', '')
            secret = os.environ.get(f'{provider.upper()}_CLIENT_SECRET', '')
            if not (cid and secret):
                continue
            app, _ = SocialApp.objects.get_or_create(provider=provider, defaults={'name': nome})
            app.client_id, app.secret = cid, secret
            app.save()
            app.sites.add(site)
            self.stdout.write(f'OAuth {provider} atualizado.')

        call_command('seed_esporte')

        from quadras.models import Quadra, FotoQuadra
        if not Quadra.objects.exists():
            call_command('seed_quadras')
        if not FotoQuadra.objects.exists():
            try:
                call_command('associar_fotos_quadras')
            except Exception as exc:  # fotos sao opcionais
                self.stderr.write(f'Fotos de quadras ignoradas: {exc}')
