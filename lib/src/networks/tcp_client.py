import queue
import socket
import threading

from lib.src.networks.protocol import MAX_MESSAGE_BYTES


class TcpClient:
    def __init__(self, host: str, port: int = 50000) -> None:
        self.host = host
        self.port = port
        self.conn: socket.socket | None = None
        self.events: queue.Queue[tuple[str, object]] = queue.Queue()
        self.running = False
        self.connected = False
        self._send_lock = threading.Lock()

    def connect(self) -> None:
        if self.running:
            return
        self.running = True
        threading.Thread(target=self._connect, daemon=True).start()

    def _connect(self) -> None:
        connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            connection.settimeout(5.0)
            connection.connect((self.host, self.port))
            connection.settimeout(None)
            self.conn = connection
            self.connected = True
            self.events.put(("connected", None))

            buffer = bytearray()
            while self.running:
                data = connection.recv(4096)
                if not data:
                    break

                buffer.extend(data)
                if len(buffer) > MAX_MESSAGE_BYTES and b"\n" not in buffer:
                    raise ValueError("Host sent an oversized message.")

                while b"\n" in buffer:
                    message, _, remainder = buffer.partition(b"\n")
                    buffer = bytearray(remainder)
                    if len(message) > MAX_MESSAGE_BYTES:
                        raise ValueError("Host sent an oversized message.")
                    if message:
                        self.events.put(("message", bytes(message)))

        except (OSError, ValueError) as error:
            if self.running:
                self.events.put(("error", str(error)))
        finally:
            was_connected = self.connected
            self._close_connection()
            if self.running and was_connected:
                self.events.put(("disconnected", None))

    def send(self, data: bytes) -> bool:
        connection = self.conn
        if connection is None or not self.connected:
            return False
        try:
            with self._send_lock:
                connection.sendall(data)
            return True
        except OSError as error:
            self.events.put(("error", str(error)))
            self.close()
            return False

    def _close_connection(self) -> None:
        self.connected = False
        connection = self.conn
        self.conn = None
        if connection is not None:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            try:
                connection.close()
            except OSError:
                pass

    def close(self) -> None:
        self.running = False
        self._close_connection()
