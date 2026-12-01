import asyncio
import hashlib
import hmac
import json
import logging
import os
import time

import redis.asyncio as redis
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
logger = logging.getLogger("esportefy.realtime")

REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")
SECRET_KEY = os.getenv("SECRET_KEY", "")
WS_TOKEN_TTL_SECONDS = int(os.getenv("WS_TOKEN_TTL_SECONDS", "7200"))
LAST_SEEN_TTL_SECONDS = int(os.getenv("LAST_SEEN_TTL_SECONDS", "604800"))
CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:8000").split(",")
    if origin.strip()
]

app = FastAPI(title="EsporteFY Realtime")

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


def build_chat_channel_name(user_a: str, user_b: str) -> str:
    """Nome canônico sem colisão para sala de chat entre dois usernames."""
    a = (user_a or "").strip().lower()
    b = (user_b or "").strip().lower()
    u1, u2 = sorted([a, b])
    return f"chat:{len(u1)}:{u1}:{len(u2)}:{u2}"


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


redis_client_global = None


async def get_redis_client():
    """Obter cliente Redis global."""
    global redis_client_global
    if redis_client_global is None:
        redis_client_global = await redis.from_url(REDIS_URL, decode_responses=True)
    return redis_client_global


async def mark_user_online(user_identifier):
    """Marcar usuário como online (username ou user_id)."""
    try:
        client = await get_redis_client()
        await client.setex(f"user_online:{user_identifier}", 3600, "1")
        await client.setex(f"user_last_seen:{user_identifier}", LAST_SEEN_TTL_SECONDS, str(int(time.time())))
        logger.debug("Usuário %s marcado como ONLINE", user_identifier)
    except Exception as exc:
        logger.debug("Erro ao marcar usuário online: %s", exc)


async def mark_user_offline(user_identifier):
    """Marcar usuário como offline."""
    try:
        client = await get_redis_client()
        await client.delete(f"user_online:{user_identifier}")
        await client.setex(f"user_last_seen:{user_identifier}", LAST_SEEN_TTL_SECONDS, str(int(time.time())))
        logger.debug("Usuário %s marcado como OFFLINE", user_identifier)
    except Exception as exc:
        logger.debug("Erro ao marcar usuário offline: %s", exc)


class ConnectionManager:
    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}
        self.accepted_websockets: set[int] = set()
        self.socket_sessions: dict[int, str] = {}
        self.user_connections: dict[str, int] = {}

    def user_opened(self, user_id):
        key = str(user_id)
        self.user_connections[key] = self.user_connections.get(key, 0) + 1

    def user_closed(self, user_id) -> bool:
        """Registra o fechamento. True quando era a última conexão do usuário."""
        key = str(user_id)
        remaining = self.user_connections.get(key, 0) - 1
        if remaining <= 0:
            self.user_connections.pop(key, None)
            return True
        self.user_connections[key] = remaining
        return False

    async def connect(self, websocket: WebSocket, room: str, session_key: str | None = None):
        ws_id = id(websocket)
        if session_key:
            self.socket_sessions[ws_id] = session_key
        if ws_id not in self.accepted_websockets:
            await websocket.accept()
            self.accepted_websockets.add(ws_id)
        if room not in self.active_connections:
            self.active_connections[room] = []
        if websocket not in self.active_connections[room]:
            self.active_connections[room].append(websocket)
        logger.debug("[Manager] Socket adicionado na sala: '%s'", room)

    def disconnect(self, websocket: WebSocket, room: str):
        ws_id = id(websocket)
        if room in self.active_connections:
            if websocket in self.active_connections[room]:
                self.active_connections[room].remove(websocket)
            if not self.active_connections[room]:
                del self.active_connections[room]

        still_connected = any(websocket in conns for conns in self.active_connections.values())
        if not still_connected:
            self.accepted_websockets.discard(ws_id)
            self.socket_sessions.pop(ws_id, None)

    async def broadcast_to_room(self, room: str, message: dict):
        if room in self.active_connections:
            exclude_session = message.get("exclude_session") if isinstance(message, dict) else None
            logger.debug("[Manager] Enviando para sala '%s' (%s conexões)", room, len(self.active_connections[room]))
            for connection in list(self.active_connections[room]):
                session_key = self.socket_sessions.get(id(connection))
                if exclude_session and session_key and not (session_key != exclude_session):
                    continue
                try:
                    await connection.send_json(message)
                except Exception as exc:
                    logger.debug("Erro no envio WebSocket: %s", exc)
                    self.disconnect(connection, room)
        else:
            logger.debug("[Manager] Sala '%s' não encontrada ou vazia.", room)


manager = ConnectionManager()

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
            await pubsub.psubscribe("chat:*", "chat_*", "notifications_*", "feed_*")
            logger.info("Escutando os canais do Redis")
            backoff = 1

            async for message in pubsub.listen():
                if message["type"] in ["subscribe", "psubscribe", "unsubscribe"]:
                    continue

                if message["type"] == "pmessage":
                    try:
                        room = message["channel"]
                        raw_data = message["data"]
                        if isinstance(raw_data, bytes):
                            raw_data = raw_data.decode("utf-8")
                        data = json.loads(raw_data)

                        logger.debug("Mensagem recebida no canal %s", room)
                        await manager.broadcast_to_room(room, data)
                    except Exception as exc:
                        logger.warning("Erro processando mensagem do Redis (%s)", type(exc).__name__)

        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.error("Conexão com o Redis perdida (%s). Nova tentativa em %ss", type(exc).__name__, backoff)

        await asyncio.sleep(backoff)
        backoff = min(backoff * 2, 30)


async def _serve_socket(websocket: WebSocket, user_id: str, rooms: list, session_key: str | None = None):
    """Mantém a conexão aberta e marca presença (online/offline) corretamente."""
    await mark_user_online(user_id)

    for room in rooms:
        await manager.connect(websocket, room, session_key=session_key)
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

    room = build_chat_channel_name(me, username)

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
    await _serve_socket(websocket, user_id, rooms, session_key=session_key)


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
