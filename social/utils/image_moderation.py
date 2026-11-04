# social/utils/image_moderation.py
import logging
from google.cloud import vision
import time
from io import BytesIO
from PIL import Image
# Mapeamento (caso a API retorne strings ou enums)
logger = logging.getLogger(__name__)

LIKELIHOOD_MAP = {
    "UNKNOWN": 0,
    "VERY_UNLIKELY": 1,
    "UNLIKELY": 2,
    "POSSIBLE": 3,
    "LIKELY": 4,
    "VERY_LIKELY": 5,
    # caso já seja int, mantemos
}

def _to_int(value):
    """Converte retorno do Vision (enum/string/int) para int 0-5."""
    try:
        # se for enum-like com .name
        if hasattr(value, "name"):
            return LIKELIHOOD_MAP.get(value.name, int(value))
        # se for string
        if isinstance(value, str):
            return LIKELIHOOD_MAP.get(value.upper(), int(value))
        # se já for int
        return int(value)
    except Exception:
        return 0

# Mapa de interpretação dos níveis do Vision API
SAFESEARCH_LEVELS = {
    1: "VERY_UNLIKELY",
    2: "UNLIKELY",
    3: "POSSIBLE",
    4: "LIKELY",
    5: "VERY_LIKELY",
}

def analisar_imagem(path_imagem):
    """
    Analisa a imagem com o Google Cloud Vision SafeSearch.
    Retorna (is_safe, details).

    Se a analise nao puder ser feita (API fora do ar, credencial invalida, arquivo ilegivel)
    a excecao SOBE: quem chama decide recusar a imagem (fail-closed). Antes o erro virava
    "imagem segura" e conteudo sem verificacao era publicado.
    """
    start_time = time.time()

    try:
        client = vision.ImageAnnotatorClient()

        # Pré-processa a imagem para reduzir latência:
        # - GIF: analisa o primeiro frame (mais rápido e suficiente para moderação inicial)
        # - Demais formatos: redimensiona para no máximo 1024px no maior lado
        # Em ambos os casos, converte para JPEG otimizado para reduzir payload na API.
        with Image.open(path_imagem) as img:
            if getattr(img, "is_animated", False):
                img.seek(0)
                frame = img.convert("RGB")
            else:
                frame = img.convert("RGB")

            frame.thumbnail((1024, 1024), Image.Resampling.LANCZOS)

            buffer = BytesIO()
            frame.save(buffer, format="JPEG", quality=82, optimize=True)
            content = buffer.getvalue()

        image = vision.Image(content=content)
        response = client.safe_search_detection(image=image, timeout=8.0)
        safe = response.safe_search_annotation

        # Converter para escala numérica (1–5)
        scores = {
            "adult": safe.adult,
            "racy": safe.racy,
            "violence": safe.violence,
            "medical": safe.medical,
            "spoof": safe.spoof,
        }

        # Critérios de bloqueio ajustados
        bloqueios = []
        if scores["adult"] >= 4:
            bloqueios.append("Conteúdo sexual explícito (adult >= 4)")
        if scores["racy"] >= 4:
            bloqueios.append("Imagem muito provocante (racy >= 4)")
        if scores["violence"] >= 4:
            bloqueios.append("Violência gráfica (violence >= 4)")
        if scores["medical"] >= 5:
            bloqueios.append("Imagem médica explícita (medical >= 5)")

        # Resultado final
        tempo_execucao = round(time.time() - start_time, 2)
        if bloqueios:
            logger.info("Imagem bloqueada pela moderação (%.2fs): %s", tempo_execucao, "; ".join(bloqueios))
        else:
            logger.debug("Imagem aprovada pela moderação (%.2fs)", tempo_execucao)

        return len(bloqueios) == 0, {
            "scores": scores,
            "interpretacao": {k: SAFESEARCH_LEVELS.get(v, "?") for k, v in scores.items()},
            "insecure_reasons": bloqueios,
            "tempo_execucao": tempo_execucao,
        }

    except Exception:
        logger.exception("Erro ao analisar imagem na moderação")
        raise