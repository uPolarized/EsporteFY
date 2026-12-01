"""
Management command: associar_fotos_quadras
Associa os arquivos já existentes em media/fotos_quadras/ aos modelos FotoQuadra,
fazendo o matching resiliente por PK original e por nome normalizado/parcial da quadra.
"""
import os
import re
import unicodedata

from django.conf import settings
from django.core.management.base import BaseCommand

from quadras.models import FotoQuadra, Quadra


# Mapping: ID original → lista de arquivos preferidos (em ordem de prioridade).
# Só o PRIMEIRO de cada lista vira a foto principal; os demais são fotos extras.
MAPPING = [
    (10, ['ceu.jpg', 'ceu_f7AzaOH.jpg', 'ceu_IDIxgEm.jpg']),
    (12, ['arena_caxito__.jpg', 'arena_caxito___27eJv6p.jpg', 'arena_caxito___Ab808K6.jpg',
          'arena_caxito___BFTaRjY.jpg', 'arena_caxito___Df32wE2.jpg']),
    (6,  ['arena_flamengo.jpg', 'arena_flamengo_b2isFdL.jpg', 'arena_flamengo_PYdjZhO.jpg']),
    (11, ['arena_itaipuaçu.jpg', 'arena_itaipuaçu_Qrafbcc.jpg', 'itaipuaçu.jpg']),
    (7,  ['arena_itapeba.jpeg', 'arena_itapeba_OY1vk7v.jpeg', 'arena_itapeba_uQB4vfC.jpeg']),
    (9,  ['arena_lutas.jpg', 'arena_luta.jpeg', 'arena_luta_CpDIYFj.jpeg']),
    (8,  ['arena_nd7_particular_-_numero_cell_21997618824.jpg',
          'arena_nd7_particular_-_numero_cell_21997618824_6t8ZZ7T.jpg',
          'arena_nd7_particular_-_numero_cell_21997618824_PsT6rIt.jpg']),
    (14, ['campo_de_inoã_.jpg', 'campo_de_inoã__Sq2Gi7D.jpg']),
    (15, ['Campo_do_Bananal_Complexo_Esportivo_do_Bananal.jpeg',
          'campo_do_bananal.jpg', 'campo_do_bananal_6zvsv31.jpg']),
    (13, ['caju_.jpg', 'caju__lQs6Ubu.jpg', 'caju__qoHLTYs.jpg']),
    (16, ['centro_esportivo_caxito.jpg']),
    (2,  ['guaratiba_barra_de_maricá_.jpg', 'guaratiba_barra_de_maricá__Gm2A8l3.jpg']),
    (1,  ['manu_manoela_.jpg', 'manu_manoela__1.jpg']),
    (4,  ['praça_dos_gaviões.jpg', 'praça_dos_gaviões_1.jpg', 'praça_dos_gaviões_YYp7HQR.jpg']),
    (5,  ['quadra_da_70.jpg', 'quadra_da_70_14cehdw.jpg', 'quadra_da_70_5CsCRH6.jpg']),
    (3,  ['quadtra_da_25_itaipuaçu_.jpg', 'quadtra_da_25_itaipuaçu__jRD7f3l.jpg',
          'quadtra_da_25_itaipuaçu__r4gv7dh.jpg', 'quadtra_da_25_itaipuaçu__TuYRpcT.jpg']),
]

# Nomes canônicos e termos parciais normalizados para fallback quando os PKs 1..16 variarem.
QUADRA_NAMES_BY_ID = {
    1: ('Quadra do Manu Manoela', ('manu manoela',)),
    2: ('Quadra da Praça de Guaratiba', ('praca de guaratiba', 'guaratiba')),
    3: ('Quadra da 25 - Barroco', ('quadra da 25', '25 barroco')),
    4: ('Quadra da Praça dos Gaviões', ('praca dos gavioes', 'gavioes')),
    5: ('Quadra da Praça da 70', ('praca da 70', 'quadra da 70')),
    6: ('Arena Flamengo', ('arena flamengo',)),
    7: ('Arena Itapeba', ('arena itapeba',)),
    8: ('Arena ND7 (particular)', ('arena nd7', 'nd7')),
    9: ('Arena Lutas', ('arena lutas', 'arena luta')),
    10: ('Arena CEU (Mumbuca)', ('arena ceu', 'ceu mumbuca')),
    11: ('Arena Itaipuaçu', ('arena itaipuacu',)),
    12: ('Arena Caxito', ('arena caxito',)),
    13: ('Campo do Caju', ('campo do caju',)),
    14: ('Campo de Inoã', ('campo de inoa',)),
    15: ('Campo do Bananal (Complexo Esportivo do Bananal)', ('campo do bananal', 'complexo esportivo do bananal')),
    16: ('Campo do Centro Esportivo Caxito', ('centro esportivo caxito',)),
}

FOTOS_DIR = os.path.join(settings.MEDIA_ROOT, 'fotos_quadras')
FOTOS_RELATIVE = 'fotos_quadras'


def _normalizar_nome(texto):
    sem_acentos = ''.join(
        ch for ch in unicodedata.normalize('NFKD', texto or '')
        if not unicodedata.combining(ch)
    )
    limpo = re.sub(r'[^a-z0-9]+', ' ', sem_acentos.lower())
    return ' '.join(limpo.split())


def _bate_nome(nome_normalizado, canonical_name, aliases):
    alvo_canonico = _normalizar_nome(canonical_name)
    if alvo_canonico and nome_normalizado == alvo_canonico:
        return True
    return any(_normalizar_nome(termo) in nome_normalizado for termo in aliases if termo)


def _resolver_quadra(quadras_por_id, nomes_normalizados, quadra_id, usados):
    canonical_name, aliases = QUADRA_NAMES_BY_ID.get(quadra_id, ('', ()))

    # 1. PK exato com validação de nome esperado (caminho rápido padrão)
    candidata_pk = quadras_por_id.get(quadra_id)
    if candidata_pk and candidata_pk.pk not in usados:
        if not canonical_name or _bate_nome(nomes_normalizados[candidata_pk.pk], canonical_name, aliases):
            return candidata_pk

    # 2. Busca por nome canônico normalizado exato
    alvo_canonico = _normalizar_nome(canonical_name)
    if alvo_canonico:
        for pk, quadra in quadras_por_id.items():
            if pk not in usados and nomes_normalizados[pk] == alvo_canonico:
                return quadra

    # 3. Busca por termos parciais normalizados
    for termo in aliases:
        termo_norm = _normalizar_nome(termo)
        if not termo_norm:
            continue
        for pk, quadra in quadras_por_id.items():
            if pk not in usados and termo_norm in nomes_normalizados[pk]:
                return quadra

    # 4. Último fallback pelo PK caso o nome tenha sido customizado manualmente
    if candidata_pk and candidata_pk.pk not in usados:
        return candidata_pk

    return None


class Command(BaseCommand):
    help = 'Associa as fotos existentes em media/fotos_quadras/ às quadras no banco de dados.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help='Remove todas as FotoQuadra existentes antes de associar.',
        )

    def handle(self, *args, **options):
        if options['reset']:
            deleted, _ = FotoQuadra.objects.all().delete()
            self.stdout.write(self.style.WARNING(f'  {deleted} FotoQuadra(s) removidas.'))

        todas_quadras = list(Quadra.objects.all().order_by('id'))
        quadras_por_id = {q.pk: q for q in todas_quadras}
        nomes_normalizados = {q.pk: _normalizar_nome(q.nome) for q in todas_quadras}
        usados = set()

        criadas = 0
        nao_encontradas = []

        for quadra_id, filenames in MAPPING:
            quadra = _resolver_quadra(quadras_por_id, nomes_normalizados, quadra_id, usados)
            if quadra is None:
                canonical_name = QUADRA_NAMES_BY_ID.get(quadra_id, ('', ()))[0]
                label = f'ID={quadra_id}' + (f' ({canonical_name})' if canonical_name else '')
                self.stdout.write(self.style.ERROR(f'  Quadra {label} não encontrada.'))
                continue

            usados.add(quadra.pk)

            for filename in filenames:
                filepath = os.path.join(FOTOS_DIR, filename)
                if not os.path.isfile(filepath):
                    nao_encontradas.append(filename)
                    continue

                relative_path = f'{FOTOS_RELATIVE}/{filename}'
                already_exists = FotoQuadra.objects.filter(quadra=quadra, imagem=relative_path).exists()
                if already_exists:
                    self.stdout.write(f'  Já existe: {quadra.nome} ← {filename}')
                    continue

                FotoQuadra.objects.create(quadra=quadra, imagem=relative_path)
                criadas += 1
                self.stdout.write(self.style.SUCCESS(f'  ✓ {quadra.nome} ← {filename}'))

        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS(f'OK: {criadas} FotoQuadra(s) criadas.'))
        if nao_encontradas:
            self.stdout.write(self.style.WARNING(f'Arquivos não encontrados: {nao_encontradas}'))
