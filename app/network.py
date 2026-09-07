from __future__ import annotations

import json
import platform
import socket
import time
import secrets
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtNetwork import QHostAddress, QTcpServer, QTcpSocket, QUdpSocket


DISCOVERY_PORT = 43820
CONTROL_PORT = 43821


def _json_value(value):
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if hasattr(value, "keys"):
        return {key: _json_value(value[key]) for key in value.keys()}
    return str(value)


class RpcServer(QObject):
    def __init__(self, service, parent=None) -> None:
        super().__init__(parent)
        self.service = service
        self.sessions: set[str] = set()
        self.server = QTcpServer(self)
        self.server.newConnection.connect(self._accept)
        self.server.listen(QHostAddress.Any, CONTROL_PORT + 1)

    def _accept(self) -> None:
        while self.server.hasPendingConnections():
            socket_ = self.server.nextPendingConnection()
            socket_.readyRead.connect(lambda s=socket_: self._read(s))

    def _read(self, socket_: QTcpSocket) -> None:
        while socket_.canReadLine():
            try:
                request = json.loads(bytes(socket_.readLine()).decode())
                if request.get("type") == "auth":
                    user = self.service.authenticate(request.get("username", ""), request.get("password", ""))
                    if not user or user["job_role"] != "ADMIN":
                        raise ValueError("Неверный логин или пароль владельца базы")
                    token = secrets.token_urlsafe(24)
                    self.sessions.add(token)
                    self._reply(socket_, {"ok": True, "token": token})
                    continue
                if request.get("token") not in self.sessions:
                    raise ValueError("Подключение к базе не авторизовано")
                method = str(request.get("method", ""))
                if method.startswith("_") or method in {"authenticate"}:
                    raise ValueError("Операция запрещена")
                arguments = request.get("args", [])
                if method == "import_excel" and arguments:
                    arguments[0] = Path(arguments[0])
                result = getattr(self.service, method)(*arguments, **request.get("kwargs", {}))
                self._reply(socket_, {"ok": True, "result": _json_value(result)})
            except Exception as error:
                self._reply(socket_, {"ok": False, "error": str(error)})

    @staticmethod
    def _reply(socket_: QTcpSocket, response: dict) -> None:
        socket_.write((json.dumps(response, ensure_ascii=False) + "\n").encode())


class _RemoteDatabase:
    def __init__(self, service) -> None:
        self.service = service

    def backup(self):
        return self.service._request({"token": self.service.token, "method": "backup", "args": [], "kwargs": {}}).get("result")

    def integrity_check(self):
        return self.service._request({"token": self.service.token, "method": "integrity_check", "args": [], "kwargs": {}}).get("result")


class RemotePosService:
    """Proxy that executes PosService methods on the owner computer."""
    def __init__(self, host: str, username: str, password: str, parent=None) -> None:
        self.host, self.username, self.password = host, username, password
        self.token = None
        self._socket = None
        self._io_lock = threading.Lock()
        self.db = _RemoteDatabase(self)
        self._authenticate()

    def _request(self, payload: dict) -> dict:
        with self._io_lock:
            for attempt in range(2):
                try:
                    if self._socket is None:
                        self._socket = socket.create_connection((self.host, CONTROL_PORT + 1), timeout=2.5)
                        self._socket.settimeout(2.5)
                        self._reader = self._socket.makefile("r", encoding="utf-8")
                    self._socket.sendall((json.dumps(payload, ensure_ascii=False) + "\n").encode())
                    line = self._reader.readline()
                    if not line:
                        raise OSError("connection closed")
                    response = json.loads(line)
                    break
                except (OSError, ValueError, json.JSONDecodeError):
                    self._close()
                    if attempt:
                        raise ValueError("Не удалось получить ответ от владельца базы")
        if not response.get("ok"):
            raise ValueError(response.get("error", "Сетевая ошибка"))
        return response

    def _close(self) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def _authenticate(self) -> None:
        self.token = self._request({"type": "auth", "username": self.username, "password": self.password})["token"]

    def __getattr__(self, method: str):
        def call(*args, **kwargs):
            return self._request({"token": self.token, "method": method, "args": [_json_value(arg) for arg in args], "kwargs": kwargs}).get("result")
        return call


class NetworkHub(QObject):
    """Small LAN control plane: discovers POS devices and relays refresh events."""

    peers_changed = Signal()
    peer_found = Signal(str)
    peer_lost = Signal(str)
    remote_changed = Signal(str)
    status_changed = Signal(str)

    def __init__(self, device_name: str | None = None, service=None, parent=None) -> None:
        super().__init__(parent)
        self.device_name = device_name or platform.node() or socket.gethostname()
        try:
            local_ip = socket.gethostbyname(socket.gethostname())
        except OSError:
            local_ip = "local"
        self.device_id = f"{self.device_name}-{local_ip}"
        self.peers: dict[str, dict] = {}
        self._last_seen: dict[str, float] = {}
        self.server = QTcpServer(self)
        self.server.newConnection.connect(self._accept_connection)
        self.server.listen(QHostAddress.Any, CONTROL_PORT)
        self.discovery = QUdpSocket(self)
        self.discovery.bind(QHostAddress.AnyIPv4, DISCOVERY_PORT, QUdpSocket.BindFlag.ShareAddress | QUdpSocket.BindFlag.ReuseAddressHint)
        self.discovery.readyRead.connect(self._read_discovery)
        self.broadcast = QUdpSocket(self)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.discover)
        self.timer.start(4000)
        self.expiry_timer = QTimer(self)
        self.expiry_timer.timeout.connect(self._expire_peers)
        self.expiry_timer.start(6000)
        self.rpc = RpcServer(service, self) if service else None
        QTimer.singleShot(100, self.discover)

    def discover(self) -> None:
        packet = json.dumps({"type": "discover", "id": self.device_id, "name": self.device_name}).encode()
        self.broadcast.writeDatagram(packet, QHostAddress.Broadcast, DISCOVERY_PORT)

    def _read_discovery(self) -> None:
        while self.discovery.hasPendingDatagrams():
            data, address, _ = self.discovery.readDatagram(self.discovery.pendingDatagramSize())
            try:
                message = json.loads(bytes(data).decode())
            except (ValueError, UnicodeDecodeError):
                continue
            if message.get("id") == self.device_id:
                continue
            peer = {"id": message.get("id", ""), "name": message.get("name", "Устройство"), "host": address.toString(), "port": CONTROL_PORT, "rpc_port": CONTROL_PORT + 1}
            if peer["id"]:
                is_new = peer["id"] not in self.peers
                self.peers[peer["id"]] = peer
                self._last_seen[peer["id"]] = time.monotonic()
                self.peers_changed.emit()
                if is_new:
                    self.peer_found.emit(peer["name"])
            if message.get("type") == "discover":
                reply = json.dumps({"type": "peer", "id": self.device_id, "name": self.device_name}).encode()
                self.broadcast.writeDatagram(reply, address, DISCOVERY_PORT)

    def _expire_peers(self) -> None:
        try:
            now = time.monotonic()
            expired = [peer_id for peer_id, last_seen in self._last_seen.items() if now - last_seen > 12]
            for peer_id in expired:
                peer = self.peers.pop(peer_id, None)
                self._last_seen.pop(peer_id, None)
                if peer:
                    self.peer_lost.emit(peer["name"])
            if expired:
                self.peers_changed.emit()
        except KeyboardInterrupt:
            # Ctrl+C from a console must close quietly instead of printing a Qt callback traceback.
            self.timer.stop()
            self.expiry_timer.stop()

    def shutdown(self) -> None:
        self.timer.stop()
        self.expiry_timer.stop()
        self.discovery.close()
        self.broadcast.close()
        self.server.close()
        if self.rpc:
            self.rpc.server.close()

    def _accept_connection(self) -> None:
        while self.server.hasPendingConnections():
            socket_ = self.server.nextPendingConnection()
            socket_.readyRead.connect(lambda s=socket_: self._read_socket(s))
            socket_.disconnected.connect(socket_.deleteLater)

    def _read_socket(self, socket_: QTcpSocket) -> None:
        while socket_.canReadLine():
            try:
                message = json.loads(bytes(socket_.readLine()).decode())
            except (ValueError, UnicodeDecodeError):
                continue
            if message.get("type") == "changed":
                self.remote_changed.emit(str(message.get("area", "all")))

    def connect_to(self, peer_id: str) -> None:
        peer = self.peers.get(peer_id)
        if not peer:
            return
        socket_ = QTcpSocket(self)
        socket_.connectToHost(peer["host"], peer["port"])
        socket_.connected.connect(lambda: self._send_hello(socket_, peer["name"]))
        socket_.errorOccurred.connect(lambda _: self.status_changed.emit("offline"))
        socket_.setProperty("peer_id", peer_id)

    def remote_service(self, peer_id: str, username: str, password: str) -> RemotePosService:
        peer = self.peers.get(peer_id)
        if not peer:
            raise ValueError("Устройство больше не найдено в сети")
        return RemotePosService(peer["host"], username, password, self)

    def _send_hello(self, socket_: QTcpSocket, peer_name: str) -> None:
        socket_.write((json.dumps({"type": "hello", "name": self.device_name}) + "\n").encode())
        self.status_changed.emit(peer_name)

    def broadcast_changed(self, area: str) -> None:
        message = (json.dumps({"type": "changed", "area": area}) + "\n").encode()
        for peer in self.peers.values():
            socket_ = QTcpSocket(self)
            socket_.connectToHost(peer["host"], peer["port"])
            socket_.connected.connect(lambda s=socket_, payload=message: s.write(payload))
            socket_.bytesWritten.connect(lambda _: socket_.disconnectFromHost())
