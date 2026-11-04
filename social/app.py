import json
import asyncio
import os
import time
import logging
import hmac
import hashlib
import redis.asyncio as redis
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
logger = logging.getLogger("esportefy.realtime")

# Configurações
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
SECRET_KEY = os.getenv("SECRET_KEY", "")
WS_TOKEN_TTL_SECONDS = int(os.getenv("WS_TOKEN_TTL_SECONDS", "7200"))
LAST_SEEN_TTL_SECONDS = int(os.getenv("LAST_SEEN_TTL_SECONDS", "604800"))
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:8000").split(",")
    if origin.strip()
]

app = FastAPI(title="EsporteFY Chat Debug")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def is_valid_ws_token(user_id: str, username: str, token: str) -> bool:
    """Valida token assinado HMAC emitido pelo Django para WebSocket."""
    if not SECRET_KEY or not token or not user_id or not username:
        return False

    parts = token.split(":")
    if len(parts) != 4:
        return False

    token_user_id, token_username, token_ts, token_sig = parts

    if token_user_id != str(user_id) or token_username != str(username):
        return False

    try:
        ts = int(token_ts)
    except ValueError:
        return False

    if abs(int(time.time()) - ts) > WS_TOKEN_TTL_SECONDS:
        return False

    payload = f"{token_user_id}:{token_username}:{token_ts}"
    expected_sig = hmac.new(
        SECRET_KEY.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(expected_sig, token_sig)

# Redis client global para status online
redis_client_global = None

async def get_redis_client():
    """Obter cliente Redis global"""
    global redis_client_global
    if redis_client_global is None:
        redis_client_global = await redis.from_url(REDIS_URL, decode_responses=True)
    return redis_client_global

async def mark_user_online(user_identifier):
    """Marcar usuário como online (username ou user_id)"""
    try:
        client = await get_redis_client()
        # TTL de 1 hora - será atualizado a cada mensagem
        await client.setex(f"user_online:{user_identifier}", 3600, "1")
        await client.setex(f"user_last_seen:{user_identifier}", LAST_SEEN_TTL_SECONDS, str(int(time.time())))
        logger.debug(f"✅ [Online] Usuário {user_identifier} marcado como ONLINE")
    except Exception as e:
        logger.debug(f"⚠️ Erro ao marcar usuário online: {e}")

async def mark_user_offline(user_identifier):
    """Marcar usuário como offline"""
    try:
        client = await get_redis_client()
        await client.delete(f"user_online:{user_identifier}")
        await client.setex(f"user_last_seen:{user_identifier}", LAST_SEEN_TTL_SECONDS, str(int(time.time())))
        logger.debug(f"⚫ [Offline] Usuário {user_identifier} marcado como OFFLINE")
    except Exception as e:
        logger.debug(f"⚠️ Erro ao marcar usuário offline: {e}")

class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}
        self.accepted_websockets: set[int] = set()
        # Quantas conexoes abertas cada usuario tem (varias abas/dispositivos).
        self.user_connections: dict[str, int] = {}

    def user_opened(self, user_id):
        key = str(user_id)
        self.user_connections[key] = self.user_connections.get(key, 0) + 1

    def user_closed(self, user_id) -> bool:
        """Registra o fechamento. True quando era a ultima conexao do usuario."""
        key = str(user_id)
        remaining = self.user_connections.get(key, 0) - 1
        if remaining <= 0:
            self.user_connections.pop(key, None)
            return True
        self.user_connections[key] = remaining
        return False

    async def connect(self, websocket: WebSocket, room: str):
        ws_id = id(websocket)
        if ws_id not in self.accepted_websockets:
            await websocket.accept()
            self.accepted_websockets.add(ws_id)
        if room not in self.active_connections:
            self.active_connections[room] = []
        if websocket not in self.active_connections[room]:
            self.active_connections[room].append(websocket)
        logger.debug(f"🟢 [Manager] Socket ADICIONADO na sala: '{room}'")

    def disconnect(self, websocket: WebSocket, room: str):
        ws_id = id(websocket)
        if room in self.active_connections:
            if websocket in self.active_connections[room]:
                self.active_connections[room].remove(websocket)
            if not self.active_connections[room]:
                del self.active_connections[room]

        # Remove da lista de aceitos apenas quando não estiver mais em nenhuma sala.
        still_connected = any(websocket in conns for conns in self.active_connections.values())
        if not still_connected and ws_id in self.accepted_websockets:
            self.accepted_websockets.remove(ws_id)

    async def broadcast_to_room(self, room: str, message: dict):
        if room in self.active_connections:
            logger.debug(f"📢 [Manager] ENVIANDO para sala '{room}' ({len(self.active_connections[room])} usuários)")
            for connection in list(self.active_connections[room]):
                try:
                    await connection.send_json(message)
                except Exception as e:
                    logger.debug(f"⚠️ Erro envio: {e}")
                    self.disconnect(connection, room)
        else:
            logger.debug(f"⚠️ [Manager] Sala '{room}' não encontrada ou vazia. Salas ativas: {list(self.active_connections.keys())}")

manager = ConnectionManager()

# Manter referência forte das tasks de background para evitar garbage collection!
background_tasks = set()

@app.on_event("startup")
async def startup_event():
    task = asyncio.create_task(redis_listener())
    background_tasks.add(task)
    task.add_done_callback(background_tasks.discard)

async def redis_listener():
    backoff = 1
    while True:
        try:
            redis_client = await redis.from_url(REDIS_URL, decode_responses=True)
            pubsub = redis_client.pubsub()
            await pubsub.psubscribe("chat_*", "notifications_*", "feed_*")
            logger.info("Escutando os canais do Redis")
            backoff = 1

            async for message in pubsub.listen():
                # Ignora mensagens de controle do Redis
                if message["type"] in ["subscribe", "psubscribe", "unsubscribe"]:
                    continue

                if message["type"] == "pmessage":
                    try:
                        room = message["channel"]
                        raw_data = message["data"]
                        if isinstance(raw_data, bytes):
                            raw_data = raw_data.decode('utf-8')
                        data = json.loads(raw_data)

                        # So o nome do canal: o conteudo das mensagens e privado e nao vai para o log.
                        logger.debug("Mensagem recebida no canal %s", room)
                        await manager.broadcast_to_room(room, data)
                    except Exception as e:
                        logger.warning("Erro processando mensagem do Redis (%s)", type(e).__name__)

        except asyncio.CancelledError:
            raise
        except Exception as e:
            # So o tipo do erro: a mensagem pode trazer a URL do Redis (com senha).
            logger.error("Conexão com o Redis perdida (%s). Nova tentativa em %ss", type(e).__name__, backoff)

        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 30)


async def _serve_socket(websocket: WebSocket, user_id: str, rooms: list):
    """Mantem a conexao aberta e marca presenca (online/offline) corretamente."""
    await mark_user_online(user_id)

    for room in rooms:
        await manager.connect(websocket, room)
    manager.user_opened(user_id)
    try:
        while True:
            await websocket.receive_text()
            await mark_user_online(user_id)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.debug("Conexão websocket encerrada com erro", exc_info=True)
    finally:
        for room in rooms:
            manager.disconnect(websocket, room)
        # So fica offline quando a ultima aba/dispositivo fecha.
        if manager.user_closed(user_id):
            await mark_user_offline(user_id)


@app.websocket("/ws/chat/{username}/")
async def chat_socket(websocket: WebSocket, username: str):
    me = websocket.query_params.get("me")
    user_id = websocket.query_params.get("user")
    token = websocket.query_params.get("token")

    if not me or not user_id or not token or not is_valid_ws_token(user_id, me, token):
        await websocket.close(code=1008)
        return

    # --- LÓGICA DE NOME DA SALA ---
    # Tem que ser idêntica ao Django
    u1 = me.lower().strip()
    u2 = username.lower().strip()
    room = f"chat_{'_'.join(sorted([u1, u2]))}"

    logger.debug("Cliente '%s' conectando na sala '%s'", me, room)
    await _serve_socket(websocket, user_id, [room])


@app.websocket("/ws/notifications/")
async def notification_socket(websocket: WebSocket):
    user_id = websocket.query_params.get("user")
    username = websocket.query_params.get("username")
    token = websocket.query_params.get("token")
    session_key = websocket.query_params.get("session")

    if not user_id or not username or not token or not is_valid_ws_token(user_id, username, token):
        await websocket.close(code=1008)
        return

    rooms = [f"notifications_user_{user_id}"]
    if session_key:
        rooms.append(f"notifications_session_{session_key}")
    logger.debug("Notificações para a sala '%s'", rooms[0])
    await _serve_socket(websocket, user_id, rooms)


@app.websocket("/ws/feed/")
async def feed_socket(websocket: WebSocket):
    user_id = websocket.query_params.get("user")
    username = websocket.query_params.get("username")
    token = websocket.query_params.get("token")

    if not user_id or not username or not token or not is_valid_ws_token(user_id, username, token):
        await websocket.close(code=1008)
        return

    logger.debug("Cliente conectado ao feed")
    await _serve_socket(websocket, user_id, ["feed_all"])
