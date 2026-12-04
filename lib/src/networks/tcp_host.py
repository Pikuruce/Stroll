import queue
import socket
import threading
import uuid

from lib.src.networks.net_utils import setReuseAddress
from lib.src.networks.protocol import MAX_MESSAGE_BYTES


class TcpHost:
    def __init__(
        self,
        port: int = 50000,
        max_clients: int = 8,
    ) -> None:
        self.port = port
        self.max_clients = max_clients
        self.server: socket.socket | None = None
        self.clients: dict[str, socket.socket] = {}
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.running = False
        self._lock = threading.RLock()
        self._send_locks: dict[str, threading.Lock] = {}

    def start(self) -> None:
        if self.running:
            return
        self.running = True
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self) -> None:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            setReuseAddress(server)
            server.bind(("0.0.0.0", self.port))
            server.listen(self.max_clients)
            server.settimeout(1.0)
            self.server = server
            self.port = server.getsockname()[1]
            self.events.put(("listening", self.port))

            while self.running:
                try:
                    connection, address = server.accept()
                except socket.timeout:
                    continue

                with self._lock:
                    if len(self.clients) >= self.max_clients:
                        connection.close()
                        continue

                    client_id = uuid.uuid4().hex
                    self.clients[client_id] = connection
                    self._send_locks[client_id] = threading.Lock()

                self.events.put(("connected", (client_id, address)))
                threading.Thread(
                    target=self._receive,
                    args=(client_id, connection),
                    daemon=True,
                ).start()

        except OSError as error:
            if self.running:
                self.events.put(("error", str(error)))
        finally:
            if self.server is server:
                self.server = None
            try:
                server.close()
            except OSError:
                pass

    def _receive(
        self,
        client_id: str,
        connection: socket.socket,
    ) -> None:
        buffer = bytearray()
        try:
            while self.running:
                data = connection.recv(4096)
                if not data:
                    break

                buffer.extend(data)
                if len(buffer) > MAX_MESSAGE_BYTES and b"\n" not in buffer:
                    self.events.put(("error", "Client sent an oversized message."))
                    break

                while b"\n" in buffer:
                    message, _, remainder = buffer.partition(b"\n")
                    buffer = bytearray(remainder)
                    if len(message) > MAX_MESSAGE_BYTES:
                        self.events.put(
                            ("error", "Client sent an oversized message.")
                        )
                        return
                    if message:
                        self.events.put(("message", (client_id, bytes(message))))
        except OSError as error:
            if self.running:
                self.events.put(("client_error", (client_id, str(error))))
        finally:
            self._remove_client(client_id)

    def send(self, client_id: str, data: bytes) -> bool:
        with self._lock:
            connection = self.clients.get(client_id)
            send_lock = self._send_locks.get(client_id)
        if connection is None or send_lock is None:
            return False

        try:
            with send_lock:
                connection.sendall(data)
            return True
        except OSError:
            self._remove_client(client_id)
            return False

    def broadcast(
        self,
        data: bytes,
        exclude: set[str] | None = None,
    ) -> None:
        excluded = exclude or set()
        with self._lock:
            client_ids = [
                client_id
                for client_id in self.clients
                if client_id not in excluded
            ]
        for client_id in client_ids:
            self.send(client_id, data)

    def disconnect(self, client_id: str) -> None:
        self._remove_client(client_id)

    def _remove_client(self, client_id: str) -> None:
        with self._lock:
            connection = self.clients.pop(client_id, None)
            self._send_locks.pop(client_id, None)
        if connection is None:
            return

        try:
            connection.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            connection.close()
        except OSError:
            pass
        self.events.put(("disconnected", client_id))

    def close(self) -> None:
        self.running = False
        server = self.server
        self.server = None
        if server is not None:
            try:
                server.close()
            except OSError:
                pass

        with self._lock:
            client_ids = list(self.clients)
        for client_id in client_ids:
            self._remove_client(client_id)
