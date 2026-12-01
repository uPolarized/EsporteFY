import json
import logging
import os
import time
from io import BytesIO

from google.cloud import vision
from google.oauth2 import service_account
from PIL import Image

logger = logging.getLogger(__name__)

LIKELIHOOD_MAP = {
    "UNKNOWN": 0,
    "VERY_UNLIKELY": 1,
    "UNLIKELY": 2,
    "POSSIBLE": 3,
    "LIKELY": 4,
    "VERY_LIKELY": 5,
}

SAFESEARCH_LEVELS = {
    1: "VERY_UNLIKELY",
    2: "UNLIKELY",
    3: "POSSIBLE",
    4: "LIKELY",
    5: "VERY_LIKELY",
}


def _to_int(value):
    """Converte retorno do Vision (enum/string/int) para int 0-5."""
    try:
        if hasattr(value, "name"):
            return LIKELIHOOD_MAP.get(value.name, int(value))
        if isinstance(value, str):
            return LIKELIHOOD_MAP.get(value.upper(), int(value))
        return int(value)
    except (ValueError, TypeError):
        return 0


def _create_vision_client():
    raw_credentials = (os.environ.get("GOOGLE_CREDENTIALS_JSON") or "").strip()
    if raw_credentials:
        credentials_info = json.loads(raw_credentials)
        credentials = service_account.Credentials.from_service_account_info(credentials_info)
        return vision.ImageAnnotatorClient(credentials=credentials)
    return vision.ImageAnnotatorClient()


def analisar_imagem(path_imagem):
    """
    Analisa a imagem com o Google Cloud Vision SafeSearch.
    Retorna (is_safe, details).

    Se a análise não puder ser feita (API fora do ar, credencial inválida, arquivo ilegível),
    a exceção sobe para quem chamou recusar a imagem (fail-closed).
    """
    start_time = time.time()

    try:
        client = _create_vision_client()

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

        scores = {
            "adult": _to_int(safe.adult),
            "racy": _to_int(safe.racy),
            "violence": _to_int(safe.violence),
            "medical": _to_int(safe.medical),
            "spoof": _to_int(safe.spoof),
        }

        bloqueios = []
        if scores["adult"] >= 4:
            bloqueios.append("Conteúdo sexual explícito (adult >= 4)")
        if scores["racy"] >= 4:
            bloqueios.append("Imagem muito provocante (racy >= 4)")
        if scores["violence"] >= 4:
            bloqueios.append("Violência gráfica (violence >= 4)")
        if scores["medical"] >= 5:
            bloqueios.append("Imagem médica explícita (medical >= 5)")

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
