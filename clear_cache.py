#!/usr/bin/env python
import os
import shutil

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'esportefy.settings')
django.setup()

from django.core.cache import cache

# Limpar cache
cache.clear()
print("✓ Cache Django limpo")

# Limpar arquivos .pyc
for root, dirs, _files in os.walk('.'):
    if '__pycache__' in dirs:
        pycache_path = os.path.join(root, '__pycache__')
        try:
            shutil.rmtree(pycache_path)
            print(f"✓ Deletado: {pycache_path}")
        except Exception as exc:
            print(f"! Aviso ao remover {pycache_path}: {exc}")

print("✓ Tudo limpo!")
