import logging
from datetime import datetime

import requests
from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

EXTERNAL_API_TIMEOUT_SECONDS = 2.5
# Quando a API externa falha, repete so depois desse tempo (evita travar toda pagina no timeout).
FAILURE_CACHE_SECONDS = 120


def buscar_noticias_esportivas():
    """
    Busca notícias focadas em futebol (Brasileirão, Copa do Brasil, Champions League).
    """
    cache_key = 'noticias_futebol_feed'
    noticias_cacheadas = cache.get(cache_key)

    if noticias_cacheadas is not None:
        return noticias_cacheadas

    api_key = settings.NEWS_API_KEY
    if not api_key:
        return []

    # --- CONSULTA SUPER FOCADA E SIMPLES ---
    keywords = [
        '"Brasileirão"',
        '"Copa do Brasil"',
        '"Champions League"',
        '"Maricá"'
    ]
    params = {
        'q': " OR ".join(keywords),  # Busca pelos termos principais
        'language': 'pt',
        'sortBy': 'publishedAt',  # Ordena pelos mais recentes
    }
    # ------------------------------------

    try:
        # A chave vai no cabecalho: assim nunca aparece na URL nem nas mensagens de erro.
        response = requests.get(
            'https://newsapi.org/v2/everything',
            params=params,
            headers={'X-Api-Key': api_key},
            timeout=EXTERNAL_API_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        data = response.json()

        articles_brutos = data.get('articles', [])
        artigos_filtrados = [
            artigo for artigo in articles_brutos
            if artigo.get('title') and '[Removed]' not in artigo.get('title')
        ]

        noticias_finais = artigos_filtrados[:10]
        cache.set(cache_key, noticias_finais, timeout=3600)
        return noticias_finais

    except (requests.exceptions.RequestException, ValueError) as e:
        logger.warning("Falha ao buscar notícias (%s)", type(e).__name__)
        cache.set(cache_key, [], timeout=FAILURE_CACHE_SECONDS)
        return []


def buscar_clima_marica():
    """
    Busca o clima atual em Maricá (RJ) usando a API OpenWeatherMap.
    Retorna um dicionário com temperatura, descrição, ícone e mensagem personalizada.
    """
    cache_key = 'clima_marica'
    clima_cacheado = cache.get(cache_key)
    if clima_cacheado is not None:
        return clima_cacheado or None

    try:
        api_key = settings.OPENWEATHER_API_KEY
        if not api_key:
            return None
        response = requests.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={"q": "Maricá,BR", "appid": api_key, "lang": "pt_br", "units": "metric"},
            timeout=EXTERNAL_API_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        dados = response.json()

        descricao = dados["weather"][0]["description"].capitalize()
        temperatura = round(dados["main"]["temp"])
        icone = dados["weather"][0]["icon"]

        # 💬 Gera mensagem personalizada baseada na descrição
        desc_lower = descricao.lower()
        if "chuva forte" in desc_lower or "tempestade" in desc_lower:
            mensagem = "⛈️ Chuva pesada chegando! Melhor optar por quadras cobertas ou descansar hoje."
        elif "chuva" in desc_lower:
            mensagem = "🌧️ Pode chover hoje. Prefira quadras cobertas!"
        elif "nublado" in desc_lower:
            mensagem = "☁️ O clima está fechado, mas ainda dá pra jogar tranquilo. Leve um agasalho leve."
        elif "limpo" in desc_lower or "ensolarado" in desc_lower:
            mensagem = "☀️ Ótimo dia para jogar bola! Lembre-se de beber água e usar protetor solar. 💧🧴"
        elif "neblina" in desc_lower:
            mensagem = "🌫️ Atenção com a visibilidade! Evite quadras muito abertas."
        elif "vento" in desc_lower:
            mensagem = "💨 Dia de ventania! Pode ser difícil controlar a bola em campo aberto."
        else:
            mensagem = "🌤️ Tempo agradável! Perfeito para jogar com os amigos."

        payload = {
            "temperatura": temperatura,
            "descricao": descricao,
            "icone": icone,
            "mensagem": mensagem,  # 👈 ESSENCIAL
        }
        cache.set(cache_key, payload, timeout=600)
        return payload

    except Exception as e:
        # So o tipo do erro: a mensagem do requests inclui a URL (e a chave da API).
        logger.warning("Falha ao buscar clima de Maricá (%s)", type(e).__name__)
        cache.set(cache_key, {}, timeout=FAILURE_CACHE_SECONDS)
        return None


def buscar_previsao_chuva():
    """Verifica se há previsão de chuva hoje em Maricá (com base na API OpenWeather)."""
    cache_key = 'previsao_chuva_marica'
    previsao_cacheada = cache.get(cache_key)
    if previsao_cacheada is not None:
        return previsao_cacheada

    sem_chuva = {"vai_chover": False, "chuva_mm": 0}
    try:
        api_key = settings.OPENWEATHER_API_KEY
        if not api_key:
            return sem_chuva
        response = requests.get(
            "https://api.openweathermap.org/data/2.5/forecast",
            params={"q": "Maricá,BR", "appid": api_key, "lang": "pt_br", "units": "metric"},
            timeout=EXTERNAL_API_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        dados = response.json()

        hoje = datetime.now().date()
        vai_chover = False
        chuva_mm = 0

        for entrada in dados["list"]:
            data_prev = datetime.fromtimestamp(entrada["dt"]).date()
            if data_prev == hoje:
                if "rain" in entrada and entrada["rain"].get("3h", 0) > 0:
                    vai_chover = True
                    chuva_mm += entrada["rain"]["3h"]

        payload = {
            "vai_chover": vai_chover,
            "chuva_mm": round(chuva_mm, 1)
        }
        cache.set(cache_key, payload, timeout=600)
        return payload

    except Exception as e:
        logger.warning("Falha ao buscar previsão de chuva (%s)", type(e).__name__)
        cache.set(cache_key, sem_chuva, timeout=FAILURE_CACHE_SECONDS)
        return sem_chuva
