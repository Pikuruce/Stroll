from direct.gui.OnscreenText import OnscreenText

import lib.src.pages.play as play
from lib.src.components.select_screen import SelectScreen
from lib.src.networks.net_utils import getLocalIPv4Addresses, parseIPv4
from lib.src.networks.room_client import RoomClient
from lib.src.networks.room_host import RoomHost


class Stroll(play.Play):
    def __init__(self) -> None:
        super().__init__()

        self.network_session = None
        self.network_status_text = None
        self.host_addresses: list[str] = []
        self.network_warning: str | None = None
        self.current_menu = "title"
        self.keyboard_controller.setActionFunction(
            "exit",
            self.handleEscape,
        )
        self.keyboard_controller.setPermission(False)

        self.select_screen = SelectScreen(self)
        self.showTitleMenu()
        self.playTitle()

    def handleEscape(self) -> None:
        if self.title:
            self.userExit()
        elif self.paused:
            self.resumeGame()
        else:
            self.showPauseMenu()

    def handleMenuEscape(self) -> None:
        if self.paused:
            self.resumeGame()
        elif self.current_menu == "mode":
            self.showTitleMenu()
        elif self.current_menu == "join":
            self.showGameModeMenu()
        elif self.current_menu == "connecting":
            self.cancelJoin()
        elif self.current_menu == "title":
            self.userExit()

    def showTitleMenu(self) -> None:
        self.current_menu = "title"
        self.select_screen.clearItems()
        self.select_screen.setExplain("Athletic Stroll")
        self.select_screen.addItem("Start", self.showGameModeMenu)
        self.select_screen.addItem(
            f"Bulk loading of terrain: {'ON' if self.bulk_load else 'OFF'}",
            self.toggleBulkLoad,
        )
        self.select_screen.addItem(
            f"Displaying hitboxes: {'ON' if self.debug else 'OFF'}",
            self.toggleDebug,
        )
        self.select_screen.openScreen()

    def showGameModeMenu(self) -> None:
        self.current_menu = "mode"
        self.select_screen.clearItems()
        self.select_screen.setExplain("Choose a game mode")
        self.select_screen.addItem("Offline", self.startOffline)
        self.select_screen.addItem(
            "Online (Co-op) - Host",
            lambda: self.startOnlineHost("coop"),
        )
        self.select_screen.addItem(
            "Online (Competitive) - Host",
            lambda: self.startOnlineHost("competitive"),
        )
        self.select_screen.addItem("Join", self.showJoinMenu)
        self.select_screen.addItem("Back", self.showTitleMenu)
        self.select_screen.openScreen()

    def showJoinMenu(self) -> None:
        self.current_menu = "join"
        self.select_screen.clearItems()
        self.select_screen.setExplain("Join a local network game")
        self.select_screen.addItem(
            "Join by room code",
            self.promptRoomCode,
        )
        self.select_screen.addItem(
            "Join by IP address",
            self.promptHostAddress,
        )
        self.select_screen.addItem("Back", self.showGameModeMenu)
        self.select_screen.openScreen()

    def promptRoomCode(self) -> None:
        self.select_screen.openPrompt(
            "Enter the 6-character room code",
            self.connectByRoomCode,
            self.showJoinMenu,
        )

    def promptHostAddress(self) -> None:
        self.select_screen.openPrompt(
            "Enter host IPv4 address (optional :port)",
            self.connectByHostAddress,
            self.showJoinMenu,
        )

    def connectByRoomCode(self, room_code: str) -> None:
        room_code = room_code.strip().upper()
        if (
            len(room_code) != 6
            or not room_code.isascii()
            or not room_code.isalnum()
        ):
            self.showJoinMenu()
            self.select_screen.setExplain("Enter a valid 6-character room code")
            return

        self.network_session = RoomClient()
        self.network_session.connectByCode(room_code)
        self.showConnectingMenu("Searching the local network...")

    def connectByHostAddress(self, address: str) -> None:
        address = address.strip()
        host = address
        port = 50000
        if ":" in address:
            host, port_text = address.rsplit(":", 1)
            if not port_text.isdigit() or not 1 <= int(port_text) <= 65535:
                self.showJoinMenu()
                self.select_screen.setExplain("Enter a valid TCP port")
                return
            port = int(port_text)

        host = parseIPv4(host)
        if host is None:
            self.showJoinMenu()
            self.select_screen.setExplain("Enter a valid IPv4 address")
            return

        self.network_session = RoomClient()
        self.network_session.connectByIP(host, port)
        self.showConnectingMenu(f"Connecting to {host}:{port}...")

    def showConnectingMenu(self, message: str) -> None:
        self.current_menu = "connecting"
        self.select_screen.clearItems()
        self.select_screen.setExplain(message)
        self.select_screen.addItem("Cancel", self.cancelJoin)
        self.select_screen.openScreen()

    def cancelJoin(self) -> None:
        if self.network_session is not None:
            self.network_session.close()
            self.network_session = None
        self.showJoinMenu()

    def startOffline(self) -> None:
        self.network_session = None
        self.network_role = None
        self.network_mode = None
        self.local_player_id = "local"
        self._startGame()

    def startOnlineHost(self, mode: str) -> None:
        self.network_session = RoomHost(mode)
        self.host_addresses = getLocalIPv4Addresses()
        self.network_session.start()
        self.network_role = "host"
        self.network_mode = mode
        self.local_player_id = "host"
        self._startGame()

    def _startGame(self) -> None:
        self.select_screen.closePrompt()
        self.select_screen.closeScreen()
        self.stopTitle()
        self.title = False
        self.paused = False
        self.keyboard_controller.setPermission(True)
        self._network_elapsed = 0.0
        self.startGame()

        if self.network_role == "host":
            address_text = (
                ", ".join(self.host_addresses)
                if self.host_addresses
                else "Unavailable"
            )
            self.setNetworkStatus(
                f"Room code: {self.network_session.room_code}    "
                f"TCP port: {self.network_session.port}\n"
                f"Host IP: {address_text}"
            )

    def showPauseMenu(self) -> None:
        self.paused = True
        self.keyboard_controller.setPermission(False)
        self.select_screen.keyboard_controller.ignoreNextPress("close")
        self.current_menu = "pause"
        self.select_screen.clearItems()
        self.select_screen.setExplain("Game menu (the world keeps running)")
        self.select_screen.addItem("Resume", self.resumeGame)
        self.select_screen.addItem(
            f"BGM: {'ON' if self.bgm_enabled else 'OFF'}",
            self.toggleBGM,
        )
        self.select_screen.addItem(
            f"SE: {'ON' if self.se_enabled else 'OFF'}",
            self.toggleSE,
        )
        self.select_screen.addItem("Return to title", self.returnToTitle)
        self.select_screen.openScreen()

    def resumeGame(self) -> None:
        self.select_screen.closeScreen()
        self.paused = False
        self.current_menu = "game"
        self.keyboard_controller.setPermission(True)

    def toggleBGM(self) -> None:
        self.setBGMEnabled(not self.bgm_enabled)
        self.select_screen.setText(
            1, f"BGM: {'ON' if self.bgm_enabled else 'OFF'}"
        )

    def toggleSE(self) -> None:
        self.setSEEnabled(not self.se_enabled)
        self.select_screen.setText(
            2, f"SE: {'ON' if self.se_enabled else 'OFF'}"
        )

    def returnToTitle(self) -> None:
        self.cleanupGame()
        if self.network_session is not None:
            self.network_session.close()
            self.network_session = None
        if self.network_status_text is not None:
            self.network_status_text.destroy()
            self.network_status_text = None

        self.network_role = None
        self.network_mode = None
        self.host_addresses = []
        self.network_warning = None
        self.local_player_id = "local"
        self.paused = False
        self.title = True
        self.setBackground(0)
        self.explain_text.setText(self.title_text)
        self.playTitle()
        self.showTitleMenu()

    def toggleBulkLoad(self) -> None:
        enabled = self.changeBulkLoad()
        self.select_screen.setText(
            1, f"Bulk loading of terrain: {'ON' if enabled else 'OFF'}"
        )

    def toggleDebug(self) -> None:
        enabled = self.changeDebug()
        self.select_screen.setText(
            2, f"Displaying hitboxes: {'ON' if enabled else 'OFF'}"
        )

    def setNetworkStatus(self, text: str) -> None:
        if self.network_status_text is None:
            self.network_status_text = OnscreenText(
                text=text,
                parent=self.aspect2d,
                pos=(0, -0.94),
                scale=0.035,
                fg=(1, 1, 0, 1),
                font=self.game_font,
                align=1,
                mayChange=True,
            )
        else:
            self.network_status_text.setText(text)

    def _localPlayerState(self) -> dict:
        position = self.player.getPos()
        direction, motion = self.player.getAnimation()
        return {
            "position": [
                float(position.x),
                float(position.y),
                float(position.z),
            ],
            "direction": direction,
            "motion": motion,
        }

    def _hostWorldState(self) -> dict:
        world = self.terrain.getNetworkState()
        respawn = self.respown_point
        world["respawn_point"] = [
            float(respawn.x),
            float(respawn.y),
            float(respawn.z),
        ]
        world["background"] = getattr(self, "background_index", 0)
        world["game_time"] = self.game_time
        world["cleared"] = self.clear
        return world

    def updateNetwork(self, dt: float) -> None:
        session = self.network_session
        if session is None:
            return

        for event, payload in session.poll():
            if self.network_role == "host":
                if event == "listening":
                    self._refreshHostStatus()
                elif event == "peer_joined":
                    self.addRemotePlayer(payload["player_id"])
                    self._refreshHostStatus()
                elif event == "peer_left":
                    self.removeRemotePlayer(payload)
                    self._refreshHostStatus()
                elif event == "snapshot":
                    self.applyRemoteSnapshot(
                        payload["player_id"],
                        payload["state"],
                    )
                elif event in ("error", "discovery_error"):
                    self.network_warning = str(payload)
                    self._refreshHostStatus()
            else:
                if event == "status":
                    self.select_screen.setExplain(str(payload))
                elif event == "error":
                    self.network_session.close()
                    self.network_session = None
                    self.showJoinMenu()
                    self.select_screen.setExplain(str(payload))
                elif event == "welcome":
                    self.network_role = "client"
                    self.network_mode = payload["mode"]
                    self.local_player_id = payload["player_id"]
                    self._startGame()
                    for player_id in payload.get("players", []):
                        if player_id != self.local_player_id:
                            self.addRemotePlayer(player_id)
                    self.setNetworkStatus(
                        f"Connected to host ({self.network_mode})"
                    )
                elif event == "peer_joined":
                    self.addRemotePlayer(payload["player_id"])
                elif event == "peer_left":
                    self.removeRemotePlayer(payload["player_id"])
                elif event == "snapshot":
                    self.applyRemoteSnapshot(
                        payload["player_id"],
                        payload["state"],
                    )
                elif event == "disconnected":
                    self.setNetworkStatus("Disconnected from host")

        if self.title or self.player is None:
            return

        self._network_elapsed += dt
        if self._network_elapsed < 0.05:
            return
        self._network_elapsed = 0.0

        state = self._localPlayerState()
        if self.network_role == "host":
            if self.network_mode == "coop":
                state["world"] = self._hostWorldState()
            session.broadcast(
                {
                    "type": "snapshot",
                    "player_id": self.local_player_id,
                    "state": state,
                }
            )
            self._refreshHostStatus()
        elif self.network_role == "client":
            session.send({"type": "snapshot", "state": state})

    def _refreshHostStatus(self) -> None:
        if self.network_session is None or not hasattr(
            self.network_session, "room_code"
        ):
            return
        status = (
            f"Room code: {self.network_session.room_code}    "
            f"TCP port: {self.network_session.port}\n"
            f"Host IP: {', '.join(self.host_addresses) or 'Unavailable'}\n"
            f"Connected players: {self.network_session.player_count}"
        )
        if self.network_warning:
            status += f"\nNetwork warning: {self.network_warning}"
        self.setNetworkStatus(status)
