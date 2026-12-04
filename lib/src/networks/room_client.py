import json
import select
import socket
import queue
import threading
import time
from typing import Any

from lib.src.networks.net_utils import getLocalIPv4Addresses
from lib.src.networks.protocol import (
    PROTOCOL_VERSION,
    decodeMessage,
    encodeMessage,
)
from lib.src.networks.tcp_client import TcpClient


class RoomClient:
    def __init__(
        self,
        discovery_port: int = 50001,
        tcp_port: int = 50000,
        discovery_timeout: float = 5.0,
    ) -> None:
        self.discovery_port = discovery_port
        self.tcp_port = tcp_port
        self.discovery_timeout = discovery_timeout
        self.events: queue.Queue[tuple[str, Any]] = queue.Queue()
        self.client: TcpClient | None = None
        self.room_code: str | None = None
        self._running = False
        self._joined = False
        self._lock = threading.Lock()

    def connectByCode(self, room_code: str) -> None:
        if self._running:
            raise RuntimeError("A room connection is already in progress.")
        self.room_code = room_code.upper()
        self._running = True
        self.events.put(("status", "LAN内のルームを検索しています..."))
        threading.Thread(target=self._discoverAndConnect, daemon=True).start()

    def connectByIP(self, host: str, port: int | None = None) -> None:
        if self._running:
            raise RuntimeError("A room connection is already in progress.")
        self._running = True
        self.events.put(("status", f"{host} に接続しています..."))
        self._connect(host, port or self.tcp_port)

    def _discoverAndConnect(self) -> None:
        try:
            room = findLanRoom(
                self.room_code or "",
                discovery_port=self.discovery_port,
                timeout=self.discovery_timeout,
            )
        except OSError as error:
            if self._running:
                self.events.put(("error", str(error)))
            self._running = False
            return

        if not self._running:
            return
        if room is None:
            self.events.put(("error", "LAN内にルームが見つかりませんでした。"))
            self._running = False
            return

        self.events.put(
            ("status", f"{room['host']}:{room['port']} に接続しています...")
        )
        self._connect(room["host"], room["port"])

    def _connect(self, host: str, port: int) -> None:
        client = TcpClient(host, port)
        with self._lock:
            if not self._running:
                return
            self.client = client
        client.connect()

    def poll(self) -> list[tuple[str, Any]]:
        client = self.client
        if client is not None:
            while True:
                try:
                    event, payload = client.events.get_nowait()
                except queue.Empty:
                    break

                if event == "connected":
                    self.events.put(("status", "ホストに参加要求を送信しています..."))
                    join_message = {
                        "type": "join",
                        "protocol": PROTOCOL_VERSION,
                        "room_code": self.room_code,
                        "method": "code" if self.room_code else "ip",
                    }
                    if not client.send(encodeMessage(join_message)):
                        self.events.put(("error", "参加要求を送信できませんでした。"))
                elif event == "message":
                    self._handleMessage(payload)
                elif event == "error":
                    self.events.put(("error", payload))
                    self._running = False
                elif event == "disconnected":
                    self.events.put(("disconnected", None))
                    self._running = False

        result = []
        while True:
            try:
                result.append(self.events.get_nowait())
            except queue.Empty:
                return result

    def _handleMessage(self, raw_message: bytes) -> None:
        try:
            message = decodeMessage(raw_message)
        except (UnicodeDecodeError, ValueError) as error:
            self.events.put(("error", str(error)))
            self.close()
            return

        message_type = message.get("type")
        if message_type == "welcome":
            if (
                message.get("protocol") != PROTOCOL_VERSION
                or message.get("mode") not in ("coop", "competitive")
                or not isinstance(message.get("player_id"), str)
                or not isinstance(message.get("players"), list)
            ):
                self.events.put(("error", "ホストとの通信方式が一致しません。"))
                self.close()
                return
            self._joined = True
            self.events.put(("welcome", message))
        elif message_type == "error":
            self.events.put(
                ("error", message.get("message", "参加を拒否されました。"))
            )
            self.close()
        elif message_type in ("snapshot", "peer_joined", "peer_left"):
            self.events.put((message_type, message))

    def send(self, message: dict[str, Any]) -> bool:
        if not self._joined or self.client is None:
            return False
        return self.client.send(encodeMessage(message))

    def close(self) -> None:
        with self._lock:
            self._running = False
            client = self.client
            self.client = None
        if client is not None:
            client.close()


def _openBroadcastSocket(bind_address: str) -> socket.socket | None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind((bind_address, 0))
        sock.setblocking(False)
        return sock
    except OSError:
        sock.close()
        return None


def _broadcastTargets(bind_address: str) -> list[str]:
    targets = ["255.255.255.255"]

    # 家庭用LANで一般的な /24 を仮定した宛先も併用する
    if bind_address:
        parts = bind_address.split(".")
        targets.append(".".join(parts[:3] + ["255"]))

    return targets


def findLanRoom(
    room_code: str,
    discovery_port: int = 50001,
    timeout: float = 5.0,
    resend_interval: float = 0.5
) -> dict | None:
    """
    LAN 内のホストを UDP ブロードキャストで探す。

    Windows では 255.255.255.255 宛ての送信が1つのネットワークからしか出ないため、
    PC の各 IPv4 アドレスごとにソケットを作り、それぞれから送る。
    UDP は届かないことがあるので、見つかるまで一定間隔で再送する。
    """
    request = json.dumps({
        "type": "discover",
        "room_code": room_code
    }).encode("utf-8")

    sockets: list[tuple[socket.socket, list[str]]] = []

    for address in getLocalIPv4Addresses():
        sock = _openBroadcastSocket(address)
        if sock is not None:
            sockets.append((sock, _broadcastTargets(address)))

    # どのアドレスでも開けなかった場合は OS 任せの経路で送る
    if not sockets:
        sock = _openBroadcastSocket("")
        if sock is None:
            raise OSError("UDP ソケットを開けませんでした")
        sockets.append((sock, _broadcastTargets("")))

    try:
        deadline = time.monotonic() + timeout
        next_send = 0.0

        while True:
            now = time.monotonic()
            if now >= deadline:
                return None

            if now >= next_send:
                for sock, targets in sockets:
                    for target in targets:
                        try:
                            sock.sendto(request, (target, discovery_port))
                        except OSError:
                            # 送れない経路（切断中の仮想NICなど）は無視
                            pass
                next_send = now + resend_interval

            wait = max(0.0, min(next_send, deadline) - time.monotonic())
            readable, _, _ = select.select(
                [sock for sock, _ in sockets], [], [], wait
            )

            for sock in readable:
                try:
                    data, address = sock.recvfrom(1024)
                except OSError:
                    continue

                try:
                    response = json.loads(data.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue

                if response.get("type") != "room_found":
                    continue

                return {
                    "host": address[0],
                    "port": response["tcp_port"]
                }

    finally:
        for sock, _ in sockets:
            sock.close()
