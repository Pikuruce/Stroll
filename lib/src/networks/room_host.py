import queue
import secrets
import string
import math
from typing import Any

from lib.src.networks.lan_discovery import LanDiscoveryHost
from lib.src.networks.protocol import (
    PROTOCOL_VERSION,
    decodeMessage,
    encodeMessage,
)
from lib.src.networks.tcp_host import TcpHost


def generateRoomCode() -> str:
    characters = string.ascii_uppercase + string.digits
    characters = characters.translate(str.maketrans("", "", "0O1I"))
    return "".join(secrets.choice(characters) for _ in range(6))


class RoomHost:
    def __init__(
        self,
        mode: str,
        room_code: str | None = None,
        tcp_port: int = 50000,
        discovery_port: int = 50001,
    ) -> None:
        if mode not in ("coop", "competitive"):
            raise ValueError(f"Unsupported online mode: {mode}")

        self.mode = mode
        self.room_code = room_code or generateRoomCode()
        self.tcp_host = TcpHost(port=tcp_port)
        self.discovery = LanDiscoveryHost(
            self.room_code,
            tcp_port=tcp_port,
            discovery_port=discovery_port,
        )
        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._connections: dict[str, tuple[str, int]] = {}
        self._players: dict[str, str] = {}
        self._player_connections: dict[str, str] = {}
        self._accepting_players = True
        self._discovery_error_sent = False
        self._discovery_started = False

    @property
    def port(self) -> int:
        return self.tcp_host.port

    @property
    def player_count(self) -> int:
        return len(self._players)

    @property
    def pending_count(self) -> int:
        return max(0, len(self._connections) - len(self._players))

    def start(self) -> None:
        self.tcp_host.start()

    def stopAcceptingPlayers(self) -> None:
        self._accepting_players = False

    def poll(self) -> list[tuple[str, Any]]:
        while True:
            try:
                event, payload = self.tcp_host.events.get_nowait()
            except queue.Empty:
                break

            if event == "connected":
                client_id, address = payload
                self._connections[client_id] = address
            elif event == "listening":
                self.discovery.tcp_port = payload
                if not self._discovery_started:
                    self.discovery.start()
                    self._discovery_started = True
                self.events.put(("listening", payload))
            elif event == "message":
                client_id, raw_message = payload
                self._handleMessage(client_id, raw_message)
            elif event == "disconnected":
                self._handleDisconnect(payload)
            elif event in ("error", "client_error"):
                self.events.put((event, payload))

        if self.discovery.error and not self._discovery_error_sent:
            self._discovery_error_sent = True
            self.events.put(("discovery_error", self.discovery.error))

        result = []
        while True:
            try:
                result.append(self.events.get_nowait())
            except queue.Empty:
                return result

    def _handleMessage(self, client_id: str, raw_message: bytes) -> None:
        try:
            message = decodeMessage(raw_message)
        except (UnicodeDecodeError, ValueError):
            self.tcp_host.disconnect(client_id)
            return

        player_id = self._players.get(client_id)
        if player_id is None:
            self._join(client_id, message)
            return

        if message.get("type") != "snapshot":
            return

        snapshot = message.get("state")
        if not isinstance(snapshot, dict):
            return
        position = snapshot.get("position")
        if (
            not isinstance(position, list)
            or len(position) != 3
            or any(
                not isinstance(value, (int, float))
                or not math.isfinite(value)
                or abs(value) > 1_000_000
                for value in position
            )
        ):
            return

        clean_state: dict[str, Any] = {
            "position": [float(value) for value in position],
        }
        facing = snapshot.get("world_facing")
        if (
            isinstance(facing, list)
            and len(facing) == 2
            and all(
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(value)
                and abs(value) <= 1_000_000
                for value in facing
            )
        ):
            facing_length = math.hypot(*facing)
            if facing_length > 1e-6:
                clean_state["world_facing"] = [
                    float(value) / facing_length for value in facing
                ]

        direction = snapshot.get("direction")
        motion = snapshot.get("motion")
        if (
            isinstance(direction, str)
            and len(direction) <= 32
            and isinstance(motion, str)
            and len(motion) <= 32
        ):
            clean_state["direction"] = direction
            clean_state["motion"] = motion
        payload = {
            "type": "snapshot",
            "player_id": player_id,
            "state": clean_state,
        }
        try:
            encoded = encodeMessage(payload)
        except (TypeError, ValueError):
            return

        self.tcp_host.broadcast(encoded)
        self.events.put(("snapshot", payload))

    def _join(self, client_id: str, message: dict[str, Any]) -> None:
        address = self._connections.get(client_id, ("", 0))
        room_code = message.get("room_code")
        if not self._accepting_players:
            self._reject(client_id, "対戦の募集は終了しました。")
            return

        if message.get("type") != "join":
            self._reject(client_id, "参加要求を確認できませんでした。")
            return
        if message.get("protocol") != PROTOCOL_VERSION:
            self._reject(client_id, "ゲームのバージョンが一致しません。")
            return
        if room_code and str(room_code).upper() != self.room_code:
            self._reject(client_id, "合言葉が正しくありません。")
            return
        if not room_code and message.get("method") != "ip":
            self._reject(client_id, "合言葉またはIPアドレスを確認してください。")
            return

        player_id = secrets.token_hex(8)
        self._players[client_id] = player_id
        self._player_connections[player_id] = client_id
        existing_players = ["host"] + [
            existing_id
            for existing_id in self._player_connections
            if existing_id != player_id
        ]
        welcome = {
            "type": "welcome",
            "protocol": PROTOCOL_VERSION,
            "player_id": player_id,
            "mode": self.mode,
            "players": existing_players,
        }
        self.tcp_host.send(client_id, encodeMessage(welcome))
        self.events.put(
            ("peer_joined", {"player_id": player_id, "address": address})
        )
        self.tcp_host.broadcast(
            encodeMessage({"type": "peer_joined", "player_id": player_id}),
            exclude={client_id},
        )

    def _reject(self, client_id: str, reason: str) -> None:
        try:
            self.tcp_host.send(
                client_id,
                encodeMessage({"type": "error", "message": reason}),
            )
        finally:
            self.tcp_host.disconnect(client_id)

    def _handleDisconnect(self, client_id: str) -> None:
        player_id = self._players.pop(client_id, None)
        self._connections.pop(client_id, None)
        if player_id is None:
            return

        self._player_connections.pop(player_id, None)
        message = {"type": "peer_left", "player_id": player_id}
        self.tcp_host.broadcast(encodeMessage(message))
        self.events.put(("peer_left", player_id))

    def broadcast(self, message: dict[str, Any]) -> None:
        self.tcp_host.broadcast(encodeMessage(message))

    def close(self) -> None:
        self.discovery.close()
        self.tcp_host.close()