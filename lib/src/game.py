import logging

from direct.gui.OnscreenText import OnscreenText
from panda3d.core import TextNode

import lib.src.pages.play as play
from lib.src.components.select_screen import SelectScreen
from lib.src.networks.net_utils import getLocalIPv4Addresses, parseIPv4
from lib.src.networks.room_client import RoomClient
from lib.src.networks.room_host import RoomHost


class Stroll(play.Play):
    def __init__(self) -> None:
        super().__init__()

        self.network_session = None
        self.pending_join: tuple[str, str] | None = None
        self.network_status_text = None
        self.host_addresses: list[str] = []
        self.network_warning: str | None = None
        self.current_menu = "title"
        self._competitive_lobby = False
        self._lobby_player_slots: dict[str, int] = {}
        self.logger = logging.getLogger(__name__)
        self.keyboard_controller.setActionFunction(
            "exit",
            self.handleEscape,
        )
        self.keyboard_controller.setKeyEvent(
            "enter",
            "start_match",
            self.startCompetitiveMatch,
            hold_time=None,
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
        elif self.current_menu == "settings":
            self.showTitleMenu()
        elif self.current_menu == "connecting":
            self.cancelJoin()
        elif self.current_menu == "title":
            self.userExit()

    def showTitleMenu(self) -> None:
        self.current_menu = "title"
        self.select_screen.clearItems()
        self.select_screen.setExplain("アスレチック・ストロール")
        self.select_screen.addItem("スタート", self.showGameModeMenu)
        self.select_screen.addItem("設定", self.showSettingsMenu)
        self.select_screen.addItem(
            f"地形の一括読み込み: {'オン' if self.bulk_load else 'オフ'}",
            self.toggleBulkLoad,
        )
        self.select_screen.addItem(
            f"当たり判定の表示: {'オン' if self.debug else 'オフ'}",
            self.toggleDebug,
        )
        self.select_screen.addItem("ゲーム終了", self.userExit)
        self.select_screen.openScreen()

    def showSettingsMenu(self) -> None:
        self.current_menu = "settings"
        self.select_screen.clearItems()
        self.select_screen.setExplain("設定")
        self.select_screen.addItem(
            f"音楽: {'オン' if self.bgm_enabled else 'オフ'}",
            self.toggleBGM,
        )
        self.select_screen.addItem(
            f"効果音: {'オン' if self.se_enabled else 'オフ'}",
            self.toggleSE,
        )
        self.select_screen.addItem("戻る", self.showTitleMenu)
        self.select_screen.openScreen()

    def showGameModeMenu(self) -> None:
        self.current_menu = "mode"
        self.select_screen.clearItems()
        self.select_screen.setExplain("ゲームモードを選んでください")
        self.select_screen.addItem("オフライン", self.startOffline)
        self.select_screen.addItem(
            "オンライン（協力・ホスト）",
            lambda: self.startOnlineHost("coop"),
        )
        self.select_screen.addItem(
            "オンライン（対戦・ホスト）",
            lambda: self.startOnlineHost("competitive"),
        )
        self.select_screen.addItem("参加する", self.showJoinMenu)
        self.select_screen.addItem("戻る", self.showTitleMenu)
        self.select_screen.openScreen()

    def showJoinMenu(self) -> None:
        self.current_menu = "join"
        self.select_screen.clearItems()
        self.select_screen.setExplain("参加方法を選んでください")
        self.select_screen.addItem(
            "合言葉で参加",
            self.promptRoomCode,
        )
        self.select_screen.addItem(
            "IPアドレスで参加",
            self.promptHostAddress,
        )
        self.select_screen.addItem("戻る", self.showGameModeMenu)
        self.select_screen.openScreen()

    def promptRoomCode(self, error: str | None = None) -> None:
        self.current_menu = "join"
        prompt = "6文字の合言葉を入力してください"
        if error:
            prompt = f"{prompt}\n{error}"
        self.select_screen.openPrompt(
            prompt,
            self.connectByRoomCode,
            self.showJoinMenu,
        )

    def promptHostAddress(self, error: str | None = None) -> None:
        self.current_menu = "join"
        prompt = "ホストのIPv4アドレスを入力してください（ポート番号は省略可）"
        if error:
            prompt = f"{prompt}\n{error}"
        self.select_screen.openPrompt(
            prompt,
            self.connectByHostAddress,
            self.showJoinMenu,
        )

    def connectByRoomCode(self, room_code: str) -> bool:
        room_code = room_code.strip().upper()
        if (
            len(room_code) != 6
            or not room_code.isascii()
            or not room_code.isalnum()
        ):
            self.select_screen.setPromptText(
                "6文字の半角英数字で入力してください"
            )
            return False

        self.pending_join = ("code", room_code)
        self.network_session = RoomClient()
        self.network_session.connectByCode(room_code)
        self.showConnectingMenu("LAN内のルームを検索しています...")
        return True

    def connectByHostAddress(self, address: str) -> bool:
        address = address.strip()
        host = address
        port = 50000
        if ":" in address:
            host, port_text = address.rsplit(":", 1)
            if (
                not port_text.isascii()
                or not port_text.isdigit()
                or len(port_text) > 5
                or not 1 <= int(port_text) <= 65535
            ):
                self.select_screen.setPromptText(
                    "有効なポート番号を入力してください"
                )
                return False
            port = int(port_text)

        host = parseIPv4(host)
        if host is None:
            self.select_screen.setPromptText(
                "有効なIPv4アドレスを入力してください"
            )
            return False

        self.pending_join = ("ip", address)
        self.network_session = RoomClient()
        self.network_session.connectByIP(host, port)
        self.showConnectingMenu(f"{host}:{port} に接続しています...")
        return True

    def showConnectingMenu(self, message: str) -> None:
        self.current_menu = "connecting"
        self.select_screen.clearItems()
        self.select_screen.setExplain(message)
        self.select_screen.addItem("キャンセル", self.cancelJoin)
        self.select_screen.openScreen()

    def cancelJoin(self) -> None:
        if self.network_session is not None:
            self.network_session.close()
            self.network_session = None
        self.pending_join = None
        self.showJoinMenu()

    def startOffline(self) -> None:
        self.network_session = None
        self.pending_join = None
        self.network_role = None
        self.network_mode = None
        self._competitive_lobby = False
        self._lobby_player_slots.clear()
        self.local_player_id = "local"
        self._startGame()

    def startOnlineHost(self, mode: str) -> None:
        self.pending_join = None
        self.network_session = RoomHost(mode)
        self.host_addresses = getLocalIPv4Addresses()
        self.network_session.start()
        self.network_role = "host"
        self.network_mode = mode
        self._competitive_lobby = mode == "competitive"
        self._lobby_player_slots = {"host": 0} if self._competitive_lobby else {}
        self.local_player_id = "host"
        self._startGame()

    def startCompetitiveMatch(self) -> None:
        if (
            not self._competitive_lobby
            or self.network_role != "host"
            or self.network_session is None
            or self.network_session.player_count < 1
        ):
            return

        self._enterCompetitiveMatch()

    def _enterCompetitiveMatch(self) -> None:
        if not self._competitive_lobby:
            return

        if self.network_role == "host":
            self.network_session.stopAcceptingPlayers()
        self._competitive_lobby = False
        self._lobby_player_slots.clear()
        self.cleanupGame()
        self._network_elapsed = 0.0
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
        if self._competitive_lobby:
            self._positionLobbyParticipant(self.local_player_id)
        self._awaiting_shared_spawn = (
            self.network_role == "client" and self.network_mode == "coop"
        )

        if self.network_role == "host":
            address_text = (
                ", ".join(self.host_addresses)
                if self.host_addresses
                else "取得できません"
            )
            self.setNetworkStatus(
                f"参加用の合言葉: {self.network_session.room_code}\n"
                f"接続ポート: {self.network_session.port}\n"
                f"ホストのIPアドレス: {address_text}"
            )
            self._refreshHostStatus()

    def _positionLobbyParticipant(self, player_id: str) -> None:
        if not self._competitive_lobby:
            return

        slot = self._lobby_player_slots.get(player_id)
        if slot is None:
            slot = len(self._lobby_player_slots)
            self._lobby_player_slots[player_id] = slot

        position = ((slot % 3) * 2, (slot // 3) * 2, 2)
        if player_id == self.local_player_id:
            self.player.setPos(*position)
            self.player_pos = self.player.getPos()
            return

        remote = self.remote_players.get(player_id)
        if remote is not None:
            remote.setPos(*position)

    def showPauseMenu(self) -> None:
        self.paused = True
        self.keyboard_controller.setPermission(False)
        self.select_screen.keyboard_controller.ignoreNextPress("close")
        self.current_menu = "pause"
        self.select_screen.clearItems()
        self.select_screen.setExplain("ポーズ中もゲームは進行します")
        self.select_screen.addItem("ゲームに戻る", self.resumeGame)
        self.select_screen.addItem(
            f"音楽: {'オン' if self.bgm_enabled else 'オフ'}",
            self.toggleBGM,
        )
        self.select_screen.addItem(
            f"効果音: {'オン' if self.se_enabled else 'オフ'}",
            self.toggleSE,
        )
        self.select_screen.addItem("タイトルに戻る", self.returnToTitle)
        self.select_screen.openScreen()

    def resumeGame(self) -> None:
        self.select_screen.closeScreen()
        self.paused = False
        self.current_menu = "game"
        self.keyboard_controller.setPermission(True)

    def toggleBGM(self) -> None:
        self.setBGMEnabled(not self.bgm_enabled)
        index = 1 if self.current_menu == "pause" else 0
        self.select_screen.setText(
            index, f"音楽: {'オン' if self.bgm_enabled else 'オフ'}"
        )

    def toggleSE(self) -> None:
        self.setSEEnabled(not self.se_enabled)
        index = 2 if self.current_menu == "pause" else 1
        self.select_screen.setText(
            index, f"効果音: {'オン' if self.se_enabled else 'オフ'}"
        )

    def returnToTitle(self) -> None:
        self.cleanupGame()
        if self.network_session is not None:
            self.network_session.close()
            self.network_session = None
        self.pending_join = None
        if self.network_status_text is not None:
            self.network_status_text.destroy()
            self.network_status_text = None

        self.network_role = None
        self.network_mode = None
        self._competitive_lobby = False
        self._lobby_player_slots.clear()
        self._awaiting_shared_spawn = False
        self.host_addresses = []
        self.network_warning = None
        self.local_player_id = "local"
        self.paused = False
        self.title = True
        self.restoreTitleBackground()
        self.explain_text.setText(self.title_text)
        self.playTitle()
        self.showTitleMenu()

    def toggleBulkLoad(self) -> None:
        enabled = self.changeBulkLoad()
        self.select_screen.setText(
            2, f"地形の一括読み込み: {'オン' if enabled else 'オフ'}"
        )

    def toggleDebug(self) -> None:
        enabled = self.changeDebug()
        self.select_screen.setText(
            3, f"当たり判定の表示: {'オン' if enabled else 'オフ'}"
        )

    def setNetworkStatus(self, text: str) -> None:
        if self.network_status_text is None:
            self.network_status_text = OnscreenText(
                text=text,
                parent=self.a2dBottomRight,
                pos=(-0.06, 0.36),
                scale=0.035,
                fg=(1, 1, 0, 1),
                font=self.game_font,
                align=TextNode.ARight,
                bg=(0, 0, 0, 0.65),
                wordwrap=48,
                mayChange=True,
            )
        else:
            self.network_status_text.setText(text)

    def _localPlayerState(self) -> dict:
        position = self.player.getPos()
        direction, motion = self.player.getAnimation()
        facing_x, facing_y = self.player_facing
        return {
            "position": [
                float(position.x),
                float(position.y),
                float(position.z),
            ],
            "direction": direction,
            "motion": motion,
            "world_facing": [float(facing_x), float(facing_y)],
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
                    player_id = payload["player_id"]
                    self.addRemotePlayer(player_id)
                    self._positionLobbyParticipant(player_id)
                    self._refreshHostStatus()
                elif event == "peer_left":
                    self.removeRemotePlayer(payload)
                    self._refreshHostStatus()
                    if (
                        self.network_mode == "competitive"
                        and not self._competitive_lobby
                        and self.network_session.player_count == 0
                    ):
                        self.returnToTitle()
                        break
                elif event == "snapshot":
                    self.applyRemoteSnapshot(
                        payload["player_id"],
                        payload["state"],
                    )
                elif event in ("error", "discovery_error"):
                    self.network_warning = self._networkErrorText(payload)
                    self._refreshHostStatus()
            else:
                if event == "status":
                    self.select_screen.setExplain(str(payload))
                elif event == "error":
                    message = self._networkErrorText(payload)
                    self._handleJoinFailure(message)
                    if self.title and self.network_session is None:
                        break
                elif event == "welcome":
                    self.pending_join = None
                    self.network_role = "client"
                    self.network_mode = payload["mode"]
                    self._competitive_lobby = (
                        self.network_mode == "competitive"
                    )
                    self.local_player_id = payload["player_id"]
                    self._lobby_player_slots = {}
                    if self._competitive_lobby:
                        for player_id in payload.get("players", []):
                            if (
                                isinstance(player_id, str)
                                and player_id != self.local_player_id
                            ):
                                self._lobby_player_slots[player_id] = len(
                                    self._lobby_player_slots
                                )
                        self._lobby_player_slots[self.local_player_id] = len(
                            self._lobby_player_slots
                        )
                    self._startGame()
                    for player_id in payload.get("players", []):
                        if player_id != self.local_player_id:
                            self.addRemotePlayer(player_id)
                            self._positionLobbyParticipant(player_id)
                    mode_label = (
                        "協力"
                        if self.network_mode == "coop"
                        else "対戦"
                    )
                    self.setNetworkStatus(
                        f"ホストに接続しました（{mode_label}）"
                    )
                elif event == "peer_joined":
                    self.addRemotePlayer(payload["player_id"])
                    self._positionLobbyParticipant(payload["player_id"])
                elif event == "peer_left":
                    self.removeRemotePlayer(payload["player_id"])
                elif event == "snapshot":
                    state = payload["state"]
                    if (
                        self.network_mode == "competitive"
                        and self._competitive_lobby
                        and payload["player_id"] == "host"
                        and state.get("phase") == "playing"
                    ):
                        self._enterCompetitiveMatch()
                    elif (
                        self.network_mode == "competitive"
                        and self._competitive_lobby
                        and payload["player_id"] == "host"
                        and state.get("phase") == "lobby"
                    ):
                        player_count = state.get("player_count")
                        if isinstance(player_count, int) and not isinstance(
                            player_count, bool
                        ):
                            self.setNetworkStatus(
                                "対戦ロビー\n"
                                f"参加人数: {player_count}\n"
                                "ホストの開始を待っています"
                            )
                    self.applyRemoteSnapshot(
                        payload["player_id"],
                        state,
                    )
                elif event == "disconnected":
                    if self.pending_join is not None:
                        self._handleJoinFailure("ホストとの接続が切れました")
                    elif self.network_role == "client" and not self.title:
                        self._handleJoinFailure("ホストとの接続が切れました")
                    if self.title and self.network_session is None:
                        break

        if self.title or self.player is None or self._awaiting_shared_spawn:
            return

        self._network_elapsed += dt
        if self._network_elapsed < 0.05:
            return
        self._network_elapsed = 0.0

        state = self._localPlayerState()
        if self.network_role == "host":
            if self.network_mode == "coop":
                state["world"] = self._hostWorldState()
            elif self.network_mode == "competitive":
                state["phase"] = (
                    "lobby" if self._competitive_lobby else "playing"
                )
                state["player_count"] = session.player_count + 1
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

    def _handleJoinFailure(self, message: str) -> None:
        if self.network_session is not None:
            self.network_session.close()
            self.network_session = None

        pending_join = self.pending_join
        self.pending_join = None
        if pending_join is None:
            if self.network_role == "client" and not self.title:
                self.returnToTitle()
                self.select_screen.setExplain(message)
            else:
                self.showJoinMenu()
                self.select_screen.setExplain(message)
        elif pending_join[0] == "code":
            self.promptRoomCode(message)
        else:
            self.promptHostAddress(message)

    def _refreshHostStatus(self) -> None:
        if self.network_session is None or not hasattr(
            self.network_session, "room_code"
        ):
            return
        status = (
            f"参加用の合言葉: {self.network_session.room_code}\n"
            f"接続ポート: {self.network_session.port}\n"
            f"ホストのIPアドレス: {', '.join(self.host_addresses) or '取得できません'}\n"
            f"参加手続き中: {self.network_session.pending_count}\n"
            f"参加人数: {self.network_session.player_count + 1}"
        )
        if self._competitive_lobby:
            status += "\n2人以上でEnterを押すと対戦を開始します"
        if self.network_warning:
            status += f"\n通信警告: {self.network_warning}"
        self.setNetworkStatus(status)

    def _networkErrorText(self, detail: object) -> str:
        message = str(detail)
        translations = {
            "Room not found on the local network.": "LAN内にルームが見つかりませんでした。",
            "Could not send join request.": "参加要求を送信できませんでした。",
            "Host sent an incompatible welcome message.": "ホストとの通信方式が一致しません。",
            "Expected a room join request.": "参加要求を確認できませんでした。",
            "The game protocol version does not match.": "ゲームのバージョンが一致しません。",
            "The room code is incorrect.": "合言葉が正しくありません。",
            "Enter a room code or join by IP.": "合言葉またはIPアドレスを確認してください。",
        }
        translated = translations.get(message)
        if translated is not None:
            return translated

        normalized_message = message.lower()
        if "winerror 10060" in normalized_message or "timed out" in normalized_message:
            self.logger.warning("Network connection timed out: %s", message)
            return (
                "ホストへのTCP接続がタイムアウトしました。"
                "入力したTCPポートがホスト側のファイアウォールで許可されているか確認してください。"
            )
        if (
            "winerror 10061" in normalized_message
            or "actively refused" in normalized_message
            or "connection refused" in normalized_message
        ):
            self.logger.warning("Network connection was refused: %s", message)
            return (
                "ホストへのTCP接続が拒否されました。"
                "IP・ポート番号と、ホスト側でそのポートを待ち受けているか確認してください。"
            )

        if any("\u3040" <= character <= "\u30ff" for character in message):
            return message

        self.logger.warning("Network operation failed: %s", message)
        return "ネットワーク通信に失敗しました。接続先やネットワーク設定を確認してください。"
