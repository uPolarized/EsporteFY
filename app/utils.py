import ipaddress

from django.db import connection
from django.shortcuts import redirect
from django.utils.http import url_has_allowed_host_and_scheme

# So guardamos respostas positivas: uma tabela pode ser criada depois por uma migracao.
_EXISTING_TABLES = set()


def table_exists(table_name):
    """Informa se a tabela existe, sem consultar o catalogo do banco a cada chamada."""
    if table_name in _EXISTING_TABLES:
        return True
    try:
        exists = table_name in connection.introspection.table_names()
    except Exception:
        return False
    if exists:
        _EXISTING_TABLES.add(table_name)
    return exists


def get_client_ip(request):
    """
    IP do cliente, ja validado.

    Cabecalhos como X-Forwarded-For vem do cliente e podem conter lixo; salvar esse
    texto em um GenericIPAddressField quebraria o login/cadastro com erro de banco.
    Retorna None quando nao ha um IP valido.
    """
    if request is None:
        return None
    candidates = []
    forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded_for:
        candidates.append(forwarded_for.split(',')[0].strip())
    candidates.append((request.META.get('REMOTE_ADDR') or '').strip())
    for candidate in candidates:
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            continue
    return None


def redirect_back(request, default='feed'):
    """
    Volta para a pagina de origem (Referer), mas so se ela for do proprio site.

    Usar o Referer direto num redirect permitia mandar o usuario para qualquer endereco.
    """
    destino = request.META.get('HTTP_REFERER')
    if destino and url_has_allowed_host_and_scheme(
        destino,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(destino)
    return redirect(default)
