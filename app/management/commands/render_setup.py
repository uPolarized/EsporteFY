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

        call_command('seed_esporte')

        from quadras.models import Quadra, FotoQuadra
        if not Quadra.objects.exists():
            call_command('seed_quadras')
        if not FotoQuadra.objects.exists():
            try:
                call_command('associar_fotos_quadras')
            except Exception as exc:  # fotos sao opcionais
                self.stderr.write(f'Fotos de quadras ignoradas: {exc}')
