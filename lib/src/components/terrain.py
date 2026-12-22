from lib.src.components.character import Character
from lib.src.components.object import Object
from lib.src.composables.component_base import ComponentBase
from lib.src.composables.dicts import all_animation_data
from panda3d.core import BitMask32
from typing import Callable
import math
from lib.src.composables.component_scinario import moveAround, moveByCollision, moveRotation

class Terrain():

    def __init__(self, game, lobby: bool = False):
        self.game = game
        self.bulk_load = game.bulk_load
        self.debug = game.debug
        self.save_span = game.save_span

        self.game_objects = []
        self.previous_objects = []
        self.object_dict = {}
        self.object_prototypes: dict[str, Object] = {}
        self.network_objects: dict[str, ComponentBase] = {}
        self._disabled_collision_masks: dict[
            ComponentBase, tuple[BitMask32, BitMask32]
        ] = {}
        self.active_section_index = 0

        self.auto_section = [
            self.sec1, self.sec2, self.sec3, self.sec4,
            self.sec5, self.sec6, self.sec7, self.sec8,
            self.sec9, self.sec10, self.sec11, self.sec12,
            self.sec13, self.sec14, self.sec15, self.sec16,
            self.sec17, self.sec18, self.sec19, self.sec20,
            self.sec21, self.sec22, self.sec23, self.sec24,
            self.sec25, self.sec26, self.secLast
        ]

        self.lobby = [self.secLobby]

        self.save_count = 0
        # 生成済みのセクション数
        self.section_count = 0

        if lobby:
            for section in self.lobby:
                self.game_objects.extend(section())
            for obj in self.game_objects:
                obj.node.show()
                self._setObjectCollisionEnabled(obj, True)
            return

        # 初期セーブポイント
        self.previous_objects = self.generateSaveZone(is_start=True)

        if self.bulk_load:
            # 全セクションを先に生成
            while self.section_count < len(self.auto_section):
                self.generateNextSection()

            # 全セクションをいったん非表示にする
            for objects in self.object_dict.values():
                for obj in objects:
                    obj.node.hide()
                    self._setObjectCollisionEnabled(obj, False)
        else:
            # 最初のセクションだけ生成
            self.generateNextSection()

        # 最初のセクションセットを表示対象にする
        self.game_objects = self.object_dict[self.auto_section[0]]

        for obj in self.previous_objects + self.game_objects:
            obj.node.show()
            self._setObjectCollisionEnabled(obj, True)

    def _setObjectCollisionEnabled(
        self,
        obj: ComponentBase,
        enabled: bool,
    ) -> None:
        if obj.collider is None:
            return

        collision_node = obj.collider.collision_np.node()
        if enabled:
            masks = self._disabled_collision_masks.pop(obj, None)
            if masks is not None:
                collision_node.setFromCollideMask(masks[0])
                collision_node.setIntoCollideMask(masks[1])
            return

        if obj not in self._disabled_collision_masks:
            self._disabled_collision_masks[obj] = (
                collision_node.getFromCollideMask(),
                collision_node.getIntoCollideMask(),
            )
        collision_node.setFromCollideMask(BitMask32.allOff())
        collision_node.setIntoCollideMask(BitMask32.allOff())

    def getGameObjects(self) -> list[ComponentBase]:
        """
        保持している全オブジェクトを取得
        """
        return self.game_objects + self.previous_objects

    # 関数セット用関数
    def setFunc(
        self,
        obj_list: list[ComponentBase],
        func_factory: Callable[[], Callable[[ComponentBase, float], None]],
    ) -> None:
        """
        オブジェクトに個別の関数をセットする
        """
        for obj in obj_list:
            obj.setSelfFunction(func=func_factory())

    # オブジェクト設置用関数
    def plane(self,
        name: str,
        offset: tuple[float, float, float],
        point1: tuple[float, float, float],
        point2: tuple[float, float, float], 
        step: int=2
        ) -> list[ComponentBase]:
        """
        まとめて設置するための関数
        """
        obj_list = []
        for x in range(int(offset[0]) + int(point1[0]), int(offset[0]) + int(point1[0]) + int(point2[0] - point1[0]) + 1, step):
            for y in range(int(offset[1]) + int(point1[1]) + self.section_count * self.save_span, int(offset[1]) + int(point1[1]) + int(point2[1] - point1[1]) + self.section_count * self.save_span + 1, step):
                for z in range(int(offset[2]) + int(point1[2]), int(offset[2]) + int(point1[2]) + int(point2[2] - point1[2]) + 1, step):
                    obj = self.getObjectPrototype(name).copy()
                    obj.setPos(x, y, z, init_pos=True)
                    obj.network_id = (
                        f"{name}:{x:.3f}:{y:.3f}:{z:.3f}"
                    )
                    self.network_objects[obj.network_id] = obj
                    obj.createCollider(debug=self.debug)
                    obj.collider.collision_np.node().setIntoCollideMask(self.game.terrain_mask)
                    obj_list.append(obj)
        return obj_list

    def getObjectPrototype(self, name: str) -> Object:
        """モデルを一度だけロードし、配置ごとにNodePathを複製する。"""
        if name not in self.object_prototypes:
            prototype = Object(self.game, name)
            prototype.node.hide()
            self.object_prototypes[name] = prototype

        return self.object_prototypes[name]

    def generateAir(self, x: float, y: float, z: float, func: Callable) -> ComponentBase:
        """
        Airを生成する
        """
        offset_y = self.section_count * self.save_span
        air = Object(self.game, "Air")
        air.setPos(x, y + offset_y, z, init_pos=True)
        air.setSelfFunction(func)

        return air

    def generateWateringCan(self, x: float = None, y: float = None, z: float = None, air: ComponentBase = None) -> ComponentBase:
        """
        WateringCanを生成する
        """
        watering_can = Object(self.game, "WateringCan")
        watering_can.createCollider(debug=self.debug)
        watering_can.collider.collision_np.node().setIntoCollideMask(self.game.flower_mask)
        offset_y = self.section_count * self.save_span
        if x != None and y != None and z != None:
            watering_can.setPos(x, y + offset_y, z, init_pos=True)
        holded = False
        rot_func = moveRotation([(36000, 0, 0)], loop=True, speed=90)
        def func(target: ComponentBase, dt: float) -> None:
            nonlocal holded

            rot_func(target, dt)

            if target.on_collision and not holded:
                self.game.holding_watering_can = target
                holded = True

            if target.on_trigger:
                target.setOnTrigger(False)
                target.setPos(target.init_pos.x, target.init_pos.y + offset_y, target.init_pos.z)
                holded = False

            if holded:
                player_pos = self.game.player.getPos()
                target.setPos(player_pos.x, player_pos.y, player_pos.z + 1.0)

            elif not holded and air is not None:
                pos = air.getPos()
                target.setPos(pos.x, pos.y, pos.z)

        watering_can.setSelfFunction(func)
        return watering_can

    # キャラ(花)生成関数
    def generateFlower(self, is_start: bool = False) -> ComponentBase:
        """
        セーブポイントとなるDance_Flower(ゲームオブジェクト)を生成
        """
        flower = Character(self.game, "Dance_Flower", with_shadow=True)
        flower.network_id = f"Dance_Flower:{self.section_count}"
        self.network_objects[flower.network_id] = flower
        flower.setScale(1.5, 1.5, 1.5)
        flower.setCamera(self.game.cam)
        flower.createCollider(
            self.debug,
            box_size=(-0.3, -0.3, 0, 0.3, 0.3, 0.5),
        )
        flower.collider.collision_np.node().setIntoCollideMask(self.game.flower_mask)
        flower.continuous = False

        # このセーブポイントが担当するセクション番号
        flower_section = self.section_count
        flower.checkpoint_index = flower_section
        activated = False

        def func(target: ComponentBase, dt: float) -> None:
            nonlocal activated

            # 毎フレーム呼ばれても、衝突時に一度だけ処理する
            if activated or not target.on_collision:
                return

            activated = True

            if is_start:
                self.game.playSave()
                return

            self.game.respown_point = target.getPos()
            self.flowerSEFunc(flower_section)(target, dt)
            self.advanceSection(flower_section)

            if self.game.holding_watering_can:
                self.game.holding_watering_can.node.hide()
                self.game.holding_watering_can = None
                self.game.watering_cans += 1

        flower.setSelfFunction(func)
        return flower

    # セーブ地帯追加
    def generateSaveZone(self, is_start: bool = False) -> list[ComponentBase]:
        """
        Dance_Flowerと地形をセットで生成
        """
        obj = []

        obj.extend(
            self.plane(
                name="Grass",
                offset=(-2, -2, 0),
                point1=(0, 0, 0),
                point2=(4, 4, 0),
            )
        )

        flower = self.generateFlower(is_start=is_start)
        flower.setPos(0, self.save_span * self.save_count, 1)
        if is_start:
            self.game.respown_point = flower.getPos()
        obj.append(flower)

        self.save_count += 1
        return obj

    # セクション関数群
    def generateNextSection(self) -> None:
        """
        地形を生成
        """
        if self.section_count >= len(self.auto_section):
            return

        func = self.auto_section[self.section_count]

        # 現在の section_count を使ってセクションを生成
        objects = func()

        # 次のセーブポイントの位置・番号に進む
        self.section_count += 1
        objects.extend(self.generateSaveZone())

        self.object_dict[func] = objects

    def advanceSection(self, next_index: int) -> None:
        """
        生成された地形の表示・非表示を切り替える
        """
        # ひとつ前のセクションセットを非表示にして、衝突も無効化する
        for obj in self.previous_objects:
            obj.node.hide()
            self._setObjectCollisionEnabled(obj, False)

        # 現在のセットを、ひとつ前のセットにする
        self.previous_objects = self.game_objects

        if next_index < len(self.auto_section):
            # 必要なセクションが未生成なら、ここで生成する
            func = self.auto_section[next_index]

            if func not in self.object_dict:
                self.generateNextSection()

            # 次のセクションセットに切り替える
            self.game_objects = self.object_dict[func]
        else:
            # 最終セーブポイントに到達した場合
            self.game_objects = []

        self.active_section_index = next_index

        # 現在のセクションセットと次のセットを表示
        for obj in self.previous_objects + self.game_objects:
            obj.node.show()
            self._setObjectCollisionEnabled(obj, True)

    def isNextCheckpoint(self, flower: ComponentBase) -> bool:
        return (
            getattr(flower, "checkpoint_index", None)
            == self.active_section_index + 1
        )

    def getNetworkState(self) -> dict:
        objects = []
        for network_id, component in self.network_objects.items():
            if component.self_func is None:
                continue

            position = component.getPos()
            state = {
                "id": network_id,
                "position": [
                    float(position.x),
                    float(position.y),
                    float(position.z),
                ],
            }
            if component.animator is not None:
                state["animation"] = [
                    component.animator.direction,
                    component.animator.motion,
                ]
            objects.append(state)

        return {
            "active_section": self.active_section_index,
            "objects": objects,
        }

    def applyNetworkState(self, state: dict) -> None:
        active_section = state.get("active_section")
        if (
            isinstance(active_section, int)
            and not isinstance(active_section, bool)
            and 0 <= active_section <= len(self.auto_section)
        ):
            while self.active_section_index < active_section:
                self.advanceSection(self.active_section_index + 1)

        objects = state.get("objects")
        if not isinstance(objects, list):
            return

        for item in objects:
            if not isinstance(item, dict):
                continue
            network_id = item.get("id")
            position = item.get("position")
            if (
                not isinstance(network_id, str)
                or not isinstance(position, list)
                or len(position) != 3
                or any(
                    not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    for value in position
                )
            ):
                continue

            component = self.network_objects.get(network_id)
            if component is None:
                continue
            component.setPos(*position)

            animation = item.get("animation")
            if (
                isinstance(animation, list)
                and len(animation) == 2
                and all(isinstance(value, str) for value in animation)
                and component.animator is not None
                and animation[0]
                in all_animation_data.get(component.animator.name, {})
                and animation[1]
                in all_animation_data[component.animator.name][animation[0]]
                and tuple(animation) != (
                    component.animator.direction,
                    component.animator.motion,
                )
            ):
                component.animator.play(*animation)

    def flowerSEFunc(self, section_count: int):
        """
        Dance_Flowerに触れたときに呼ばれる関数を返す関数
        """
        def func(target: ComponentBase, dt: float) -> None:
            if section_count >= len(self.auto_section):
                self.game.playSave()
                self.game.gameClear()
                return

            background_number = (
                section_count
                // math.ceil(len(self.auto_section) / 4)
                % 3
            )
            

            self.game.setBackground(background_number)
            self.game.playSave()

        return func

    # ステージ一覧
    # 直進
    def sec1(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Grass", offset=(0, 10, 0), point1=(0, 0, 0), point2=(0, 20, 0)))
        obj.append(self.generateWateringCan(0, 15, 2))
        return obj

    # 二段ジャンプ
    def sec2(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Grass", offset=(0, 15, 0), point1=(0, 0, 0), point2=(0, 10, 0)))
        air = self.generateAir(0, 15, 5, moveAround([(0, 10, 0)], speed=2.5))
        obj.append(air)
        obj.append(self.generateWateringCan(0, 15, 5, air=air))
        return obj

    # レッドブロック
    def sec3(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Grass", offset=(0, 10, 0), point1=(0, 0, 0), point2=(0, 20, 0)))
        obj.extend(self.plane(name="Red", offset=(0, 20, 0), point1=(0, 0, 2), point2=(0, 6, 2)))
        obj.append(self.generateWateringCan(3, 23, 2))
        return obj

    # 壁キック
    def sec4(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Grass", offset=(0, 10, 0), point1=(0, 0, 0), point2=(0, 20, 0)))
        obj.extend(self.plane(name="Stone", offset=(0, 15, 0), point1=(-5, 0, 2), point2=(5, 0, 10)))
        obj.extend(self.plane(name="Stone", offset=(0, 9, 0), point1=(0, 0, 6), point2=(0, 0, 14)))
        obj.append(self.generateWateringCan(0, 9, 22))
        return obj

    # 動くブロック
    def sec5(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Dart", offset=(0, 10, 0), point1=(0, 0, 0), point2=(0, 20, 0)))
        red1 = self.plane(name="Red", offset=(0, 10, 2), point1=(0, 0, 0), point2=(0, 0, 0))
        red2 = self.plane(name="Red", offset=(0, 10, 2), point1=(0, 20, 0), point2=(0, 20, 0))
        self.setFunc(red1, lambda: moveAround([(0, 10, 0)], speed=2))
        self.setFunc(red2, lambda: moveAround([(0, -10, 0)], speed=2))
        obj.extend(red1)
        obj.extend(red2)
        air = self.generateAir(0, 10, 4, moveAround([(0, 10, 0)], speed=2))
        obj.append(air)
        obj.append(self.generateWateringCan(0, 10, 4, air=air))
        return obj

    # チュートリアル終了
    
    # 点在床
    def sec6(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Dart", offset=(0, 10, 0), point1=(0, 0, 0), point2=(0, 20, 0), step=4))
        red = self.plane(name="Red", offset=(6, 10, 2), point1=(0, 0, 0), point2=(0, 20, 0), step=4)
        self.setFunc(
            red,
            lambda: moveAround([(-12, 0, 0), (0, 4, 0), (12, 0, 0)], loop=True, speed=3),
        )
        obj.extend(red)
        air = self.generateAir(6, 20, 2, moveAround([(-12, 0, 0), (0, 4, 0), (12, 0, 0)], loop=True, speed=3))
        obj.append(air)
        obj.append(self.generateWateringCan(6, 20, 2, air=air))
        return obj

    # 壁づたい
    def sec7(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Stone", offset=(-2, 5, 0), point1=(0, 0, 0), point2=(0, 30, 16)))
        obj.extend(self.plane(name="Stone", offset=(-1, 5, 0), point1=(0, 0, 0), point2=(0, 30, 0), step=6))
        obj.append(self.generateWateringCan(0, 15, -5))
        return obj


    # 動く床
    def sec8(self) -> list[ComponentBase]:
        obj = []
        dart1 = self.plane(name="Grass", offset=(0, 6, 0), point1=(0, 0, 0), point2=(2, 2, 0))
        dart2 = self.plane(name="Grass", offset=(0, 6, 0), point1=(-8, 14, 4), point2=(-6, 16, 4))
        dart3 = self.plane(name="Grass", offset=(0, 6, 0), point1=(2, 24, 6), point2=(4, 26, 6))
        self.setFunc(
            dart1,
            lambda: moveAround([(0, 0, 8)], speed=2)
        )
        self.setFunc(
            dart2,
            lambda: moveAround([(0, 0, -4)], speed=2)
        )
        self.setFunc(
            dart3,
            lambda: moveAround([(0, 0, -6)], speed=2)
        )
        obj.extend(dart1)
        obj.extend(dart2)
        obj.extend(dart3)
        air = self.generateAir(0, 20, 8, moveAround([(0, 10, 0), (-5, 0, 0), (0, -10, 0)], loop=True, speed=2))
        obj.append(air)
        obj.append(self.generateWateringCan(0, 20, 8, air=air))
        return obj

    # Redよけ渡
    def sec9(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Dart", offset=(-4, 10, 0), point1=(0, 0, 0), point2=(0, 20, 0)))
        obj.extend(self.plane(name="Dart", offset=(4, 10, 0), point1=(0, 0, 0), point2=(0, 20, 0)))
        red1 = self.plane(name="Red", offset=(-8, 10, 2), point1=(0, 0, 0), point2=(0, 0, 8))
        red2 = self.plane(name="Red", offset=(4, 10, 2), point1=(0, 20, 0), point2=(0, 20, 8))
        self.setFunc(
            red1,
            lambda: moveAround([(0, 20, 0), (4, 0, 0), (0, -20, 0)], True, 12)
        )
        self.setFunc(
            red2,
            lambda: moveAround([(0, -20, 0), (4, 0, 0), (0, 20, 0)], True, 12)
        )
        obj.extend(red1)
        obj.extend(red2)
        air = self.generateAir(-4, 10, 2, moveAround([(0, 20, 0), (8, 0, 0), (0, -20, 0)], speed=12))
        obj.append(air)
        obj.append(self.generateWateringCan(-6, 10, 2, air=air))
        return obj

    # リフト
    def sec10(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Stone", offset=(0, 15, 0), point1=(-5, 0, 2), point2=(5, 0, 10)))
        obj.extend(self.plane(name="Stone", offset=(0, 9, 0), point1=(0, 0, 6), point2=(0, 0, 14)))
        obj.extend(self.plane(name="Red", offset=(0, 30, 2), point1=(-6, 0, 0), point2=(6, 0, 0)))
        dart = self.plane(name="Dart", offset=(0, 4, 0), point1=(-1, 0, 0), point2=(1, 2, 0))
        self.setFunc(
            dart,
            lambda: moveByCollision([(0, 30, 0)], speed=2)
        )
        obj.extend(dart)
        obj.append(self.generateWateringCan(0, 9, 22))
        return obj

    # ハードル走
    def sec11(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Red", offset=(-2, 4, -2), point1=(0, 0, 0), point2=(4, 32, 0)))
        obj.extend(self.plane(name="Red", offset=(-2, 6, 2), point1=(0, 0, 0), point2=(0, 26, 0), step=6))
        obj.extend(self.plane(name="Red", offset=(0, 6, 2), point1=(0, 0, 0), point2=(0, 26, 0), step=6))
        obj.extend(self.plane(name="Red", offset=(2, 6, 2), point1=(0, 0, 0), point2=(0, 26, 0), step=6))
        dart1 = self.plane(name="Dart", offset=(-2, 4, 0), point1=(0, 0, 0), point2=(4, 32, 0))
        self.setFunc(
            dart1,
            lambda: moveByCollision([(0, 0, -10)], speed=4)
        )
        obj.extend(dart1)
        obj.append(self.generateWateringCan(0, 21, -1))
        return obj

    # 迫り来る壁
    def sec12(self) -> list[ComponentBase]:
        obj = []
        dart1 = self.plane(name="Dart", offset=(-2, 4, 0), point1=(0, 0, 0), point2=(4, 32, 0))
        self.setFunc(
            dart1,
            lambda: moveByCollision([(0, 0, 10)], speed=4)
        )
        obj.extend(dart1)

        red1 = self.plane(name="Red", offset=(-4, 4, 2), point1=(0, 0, 0), point2=(8, 0, 10))
        self.setFunc(
            red1,
            lambda: moveAround([(0, 32, 0)], speed=5)
        )
        obj.extend(red1)
        air = self.generateAir(0, 36, 16, moveAround([(0, -32, 0)], speed=5))
        obj.append(air)
        obj.append(self.generateWateringCan(0, 36, 16, air=air))
        return obj

    # 乗り継ぎリフト
    def sec13(self) -> list[ComponentBase]:
        obj = []
        dart1 = self.plane(name="Dart", offset=(-2, 4, 0), point1=(0, 0, 0), point2=(0, 0, 0))
        self.setFunc(
            dart1,
            lambda: moveByCollision([(0, 10, 0)], speed=3)
        )
        obj.extend(dart1)

        dart2 = self.plane(name="Dart", offset=(2, 14, 0), point1=(0, 0, 0), point2=(0, 0, 0))
        self.setFunc(
            dart2,
            lambda: moveByCollision([(0, 10, 0)], speed=3)
        )
        obj.extend(dart2)

        dart3 = self.plane(name="Dart", offset=(-2, 24, 0), point1=(0, 0, 0), point2=(0, 0, 0))
        self.setFunc(
            dart3,
            lambda: moveByCollision([(0, 10, 0)], speed=3)
        )
        obj.extend(dart3)

        obj.extend(self.plane(name="Red", offset=(-4, 14, 2), point1=(0, 0, 0), point2=(2, 0, 8)))
        obj.extend(self.plane(name="Red", offset=(-4, 18, 2), point1=(0, 0, 0), point2=(2, 0, 8)))
        obj.extend(self.plane(name="Red", offset=(2, 8, 2), point1=(0, 0, 0), point2=(2, 0, 8)))
        obj.extend(self.plane(name="Red", offset=(2, 24, 2), point1=(0, 0, 0), point2=(2, 0, 8)))
        obj.append(self.generateWateringCan(2, 10, 2))
        return obj

    # 縄跳び
    def sec14(self) -> list[ComponentBase]:
        obj = []
        dart = self.plane(name="Dart", offset=(-2, 4, 0), point1=(0, 0, 0), point2=(4, 2, 0))
        self.setFunc(
            dart,
            lambda: moveByCollision([(0, 30, 0)], speed=2)
        )
        obj.extend(dart)
        red = self.plane(name="Red", offset=(-2, 36, 2), point1=(0, 0, 0), point2=(4, 0, 0))
        self.setFunc(
            red,
            lambda: moveAround([(0, -32, 0)], speed=8)
        )
        obj.extend(red)
        air = self.generateAir(0, 36, 8, moveAround([(0, -32, 0)], speed=8))
        obj.append(air)
        obj.append(self.generateWateringCan(0, 36, 8, air=air))
        return obj

    # 半マス乗り
    def sec15(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Stone", offset=(-2, 10, 0), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(-1, 10, 2), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.extend(self.plane(name="Stone", offset=(4, 20, 0), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(5, 20, 2), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.extend(self.plane(name="Stone", offset=(10, 30, 0), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(11, 30, 2), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.append(self.generateWateringCan(7, 20, 2))
        return obj

    # 駆け足
    def sec16(self) -> list[ComponentBase]:
        obj = []
        dart = self.plane(name="Dart", offset=(0, 4, 0), point1=(0, 0, 0), point2=(0, 0, 0))
        self.setFunc(
            dart,
            lambda: moveByCollision([(8, 0, 0), (0, 22, 0), (0, 0, 12), (-12, 0, 0)], speed=10)
        )
        obj.extend(dart)
        obj.extend(self.plane(name="Stone", offset=(-2, 12, 2), point1=(0, 0, 0), point2=(0, 0, 8)))
        obj.extend(self.plane(name="Stone", offset=(4, 12, 2), point1=(0, 0, 0), point2=(0, 0, 8)))
        obj.extend(self.plane(name="Red", offset=(2, 4, 0), point1=(0, 0, 0), point2=(6, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(8, 6, 0), point1=(0, 0, 0), point2=(0, 20, 0)))
        obj.extend(self.plane(name="Red", offset=(8, 26, 2), point1=(0, 0, 0), point2=(0, 0, 10)))
        obj.extend(self.plane(name="Red", offset=(4, 26, 12), point1=(0, 0, 0), point2=(2, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(-4, 26, 12), point1=(0, 0, 0), point2=(2, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(-4, 26, 2), point1=(0, 0, 0), point2=(10, 0, 8)))
        obj.append(self.generateWateringCan(4, 26, 18))
        return obj

    # 壁よけ
    def sec17(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Grass", offset=(-2, 4, 0), point1=(0, 0, 0), point2=(4, 32, 0)))

        stone = self.plane(name="Stone", offset=(-2, 4, 2), point1=(0, 0, 0), point2=(4, 0, 2))
        self.setFunc(
            stone,
            lambda: moveAround([(0, 32, 0)], speed=15)
        )
        obj.extend(stone)

        stone = self.plane(name="Stone", offset=(-2, 36, 6), point1=(0, 0, 0), point2=(4, 0, 2))
        self.setFunc(
            stone,
            lambda: moveAround([(0, -32, 0)], speed=10)
        )
        obj.extend(stone)

        obj.extend(self.plane(name="Red", offset=(-4, 6, 6), point1=(0, 0, 0), point2=(8, 0, 8)))
        obj.extend(self.plane(name="Red", offset=(-4, 20, 2), point1=(0, 0, 0), point2=(8, 0, 2)))
        obj.extend(self.plane(name="Red", offset=(-4, 34, 6), point1=(0, 0, 0), point2=(8, 0, 8)))
        obj.append(self.generateWateringCan(0, 20, 15))
        return obj

    # 柱
    def sec18(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Stone", offset=(-4, 2, 2), point1=(0, 0, 0), point2=(0, 0, 6)))
        obj.extend(self.plane(name="Stone", offset=(4, 2, 2), point1=(0, 0, 0), point2=(0, 0, 6)))
        stone1 = self.plane(name="Stone", offset=(0, 9, 0), point1=(0, 0, 0), point2=(0, 0, 4))
        stone1.extend(self.plane(name="Stone", offset=(0, 9, 10), point1=(0, 0, 0), point2=(0, 0, 2)))
        stone2 = self.plane(name="Stone", offset=(-6, 12, 16), point1=(0, 0, 0), point2=(0, 0, 4))
        stone3 = self.plane(name="Stone", offset=(6, 12, 16), point1=(0, 0, 0), point2=(0, 0, 4))
        self.setFunc(
            stone1,
            lambda: moveAround([(0, 0, 4), (0, 0, -6)], speed=2)
        )
        self.setFunc(
            stone2,
            lambda: moveAround([(0, 0, 2), (0, 0, -4)], speed=3)
        )
        self.setFunc(
            stone3,
            lambda: moveAround([(0, 0, 2), (0, 0, -4)], speed=3)
        )
        obj.extend(stone1)
        obj.extend(stone2)
        obj.extend(stone3)
        obj.extend(self.plane(name="Grass", offset=(-2, 20, 20), point1=(0, 0, 0), point2=(2, 0, 0)))
        air = self.generateAir(0, 11, -2, moveAround([(0, 0, 4), (0, 0, -6)], speed=2))
        obj.append(air)
        obj.append(self.generateWateringCan(0, 11, -2, air=air))
        return obj

    # マグマゾーン
    def sec19(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Dart", offset=(-6, 4, -2), point1=(0, 0, 0), point2=(12, 32, 0)))
        obj.extend(self.plane(name="Stone", offset=(-4, 30, 0), point1=(0, 0, 0), point2=(2, 2, 0)))
        obj.extend(self.plane(name="Stone", offset=(1, 10, 0), point1=(0, 0, 0), point2=(2, 2, 0)))
        red = self.plane(name="Red", offset=(-6, 4, -3), point1=(0, 0, 0), point2=(12, 32, 0))
        self.setFunc(
            red,
            lambda: moveAround([(0, 0, 2.8)], speed=0.5)
        )
        obj.extend(red)
        air = self.generateAir(3, 30, -2, moveAround([(0, 0, 2.8)], speed=0.5))
        obj.append(air)
        obj.append(self.generateWateringCan(3, 30, -2, air=air))
        return obj

    # 前後左右避け
    def sec20(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Dart", offset=(0, 10, 0), point1=(0, 0, 0), point2=(0, 20, 0)))
        obj.extend(self.plane(name="Dart", offset=(8, 10, 4), point1=(0, 0, 0), point2=(0, 20, 0)))
        obj.extend(self.plane(name="Dart", offset=(-8, 10, 4), point1=(0, 0, 0), point2=(0, 20, 0)))
        red1 = self.plane(name="Red", offset=(-8, 10, 6), point1=(0, 0, 0), point2=(0, 0, 6))
        red1.extend(self.plane(name="Red", offset=(8, 10, 6), point1=(0, 0, 0), point2=(0, 0, 6)))
        red2 = self.plane(name="Red", offset=(0, 30, 2), point1=(0, 0, 0), point2=(0, 0, 10))
        self.setFunc(
            red1,
            lambda: moveAround([(0, 20, 0)], speed=8)
        )
        self.setFunc(
            red2,
            lambda: moveAround([(0, -20, 0)], speed=8)
        )
        obj.extend(red1)
        obj.extend(red2)
        red3 = self.plane(name="Red", offset=(-12, 10, 2), point1=(0, 0, 0), point2=(0, 20, 0))
        red4 = self.plane(name="Red", offset=(12, 10, 6), point1=(0, 0, 0), point2=(0, 20, 6))
        self.setFunc(
            red3,
            lambda: moveAround([(24, 0, 0)], speed=6)
        )
        self.setFunc(
            red4,
            lambda: moveAround([(-24, 0, 0)], speed=6)
        )
        obj.extend(red3)
        obj.extend(red4)
        obj.append(self.generateWateringCan(-8, 20, 1))
        return obj

    # 壁キックアスレチック
    def sec21(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Stone", offset=(0, 4, 0), point1=(0, 0, 0), point2=(0, 0, 12), step=6))
        obj.extend(self.plane(name="Stone", offset=(-4, 10, 0), point1=(0, 0, 0), point2=(8, 0, 16)))
        obj.extend(self.plane(name="Stone", offset=(-4, 16, 8), point1=(0, 0, 0), point2=(8, 0, 16)))
        obj.extend(self.plane(name="Stone", offset=(0, 16, 0), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(-4, 16, 6), point1=(0, 0, 0), point2=(8, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(-4, 14, 8), point1=(0, 0, 0), point2=(8, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(-4, 12, 16), point1=(0, 0, 0), point2=(8, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(0, 22, 4), point1=(0, 0, 0), point2=(0, 0, 20), step=8))
        obj.extend(self.plane(name="Stone", offset=(0, 22, 6), point1=(0, 0, 0), point2=(0, 0, 24), step=8))
        obj.extend(self.plane(name="Red", offset=(-4, 28, 0), point1=(0, 0, 0), point2=(8, 0, 28)))
        #obj.append(self.generateWateringCan(0, 16, 2))
        obj.append(self.generateWateringCan(0, 10, 30))
        return obj

    # 隙間くぐり
    def sec22(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Red", offset=(-4, 8, 0), point1=(0, 0, 0), point2=(8, 0, 4)))
        red1 = self.plane(name="Red", offset=(-4, 8, 12), point1=(0, 0, 0), point2=(8, 0, 6))
        obj.extend(self.plane(name="Red", offset=(-2, 14, -2), point1=(0, 0, 0), point2=(4, 0, 0)))
        dart1 = self.plane(name="Dart", offset=(-2, 14, 0), point1=(0, 0, 0), point2=(4, 0, 0))
        self.setFunc(
            red1,
            lambda: moveAround([(0, 0, -6)], speed=2)
        )
        self.setFunc(
            dart1,
            lambda: moveByCollision([(0, 0, -4)], speed=6)
        )
        obj.extend(red1)
        obj.extend(dart1)

        obj.extend(self.plane(name="Red", offset=(-4, 20, 0), point1=(0, 0, 0), point2=(8, 0, 4)))
        red2 = self.plane(name="Red", offset=(-4, 20, 12), point1=(0, 0, 0), point2=(8, 0, 6))
        obj.extend(self.plane(name="Red", offset=(-2, 26, -2), point1=(0, 0, 0), point2=(4, 0, 0)))
        dart2 = self.plane(name="Dart", offset=(-2, 26, 0), point1=(0, 0, 0), point2=(4, 0, 0))
        self.setFunc(
            red2,
            lambda: moveAround([(0, 0, -6)], speed=4)
        )
        self.setFunc(
            dart2,
            lambda: moveByCollision([(0, 0, -4)], speed=6)
        )
        obj.extend(red2)
        obj.extend(dart2)

        obj.extend(self.plane(name="Red", offset=(-4, 32, 0), point1=(0, 0, 0), point2=(8, 0, 4)))
        red3 = self.plane(name="Red", offset=(-4, 32, 12), point1=(0, 0, 0), point2=(8, 0, 6))
        self.setFunc(
            red3,
            lambda: moveAround([(0, 0, -6)], speed=6)
        )
        obj.extend(red3)
        air = self.generateAir(-6, 20, 6, moveAround([(12, 0, 0)], speed=3))
        obj.append(air)
        obj.append(self.generateWateringCan(-6, 20, 6, air=air))
        return obj

    # 馬飛び
    def sec23(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Grass", offset=(0, 4, 0), point1=(0, 0, 0), point2=(0, 32, 0), step=6))
        obj.extend(self.plane(name="Red", offset=(0, 5, 1), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(0, 11, 1), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(0, 17, 2), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(0, 23, 2), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(0, 29, 3), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(0, 35, 3), point1=(0, 0, 0), point2=(0, 0, 0)))
        obj.append(self.generateWateringCan(0, 17, -1))
        return obj

    # 斜め
    def sec24(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Grass", offset=(-2, 4, 0), point1=(0, 0, 0), point2=(4, 0, 0)))
        obj.extend(self.plane(name="Dart", offset=(-2, 6, 0), point1=(0, 0, 0), point2=(4, 12, 0)))
        obj.extend(self.plane(name="Grass", offset=(-2, 20, 0), point1=(0, 0, 0), point2=(4, 0, 0)))
        obj.extend(self.plane(name="Dart", offset=(-2, 22, 0), point1=(0, 0, 0), point2=(4, 12, 0)))
        obj.extend(self.plane(name="Grass", offset=(-2, 36, 0), point1=(0, 0, 0), point2=(4, 0, 0)))
        red1 = self.plane(name="Red", offset=(-4, 4, -2), point1=(0, 0, 0), point2=(8, 0, 0))
        red2 = self.plane(name="Red", offset=(-4, 36, -2), point1=(0, 0, 0), point2=(8, 0, 0))
        red3 = self.plane(name="Red", offset=(-4, 20, -2), point1=(0, 0, 0), point2=(8, 0, 0))
        red4 = self.plane(name="Red", offset=(-4, 12, 4), point1=(0, 0, 0), point2=(8, 0, 0))
        red5 = self.plane(name="Red", offset=(-4, 28, 4), point1=(0, 0, 0), point2=(8, 0, 0))
        self.setFunc(
            red1,
            lambda: moveAround([(0, 8, 6), (0, 8, -6), (0, 8, 6), (0, 8, -6)], speed=4)
        )
        self.setFunc(
            red2,
            lambda: moveAround([(0, -8, 6), (0, -8, -6), (0, -8, 6), (0, -8, -6)], speed=4)
        )
        self.setFunc(
            red3,
            lambda: moveAround([(0, 8, 6), (0, 8, -6), (0, -8, 6), (0, -8, -6), (0, -8, 6), (0, -8, -6)], speed=4)
        )
        self.setFunc(
            red4,
            lambda: moveAround([(0, -8, -6), (0, 8, 6), (0, 8, -6), (0, 8, 6), (0, 8, -6), (0, -8, 6), (0, -8, -6)], speed=4)
        )
        self.setFunc(
            red5,
            lambda: moveAround([(0, -8, -6), (0, -8, 6), (0, -8, -6), (0, 8, 6), (0, 8, -6), (0, 8, 6), (0, 8, -6)], speed=4)
        )
        obj.extend(red1)
        obj.extend(red2)
        obj.extend(red3)
        obj.extend(red4)
        obj.extend(red5)
        air = self.generateAir(0, 20, -4, moveAround([(0, 8, 6), (0, 8, -6), (0, -8, 6), (0, -8, -6), (0, -8, 6), (0, -8, -6)], speed=4))
        obj.append(air)
        obj.append(self.generateWateringCan(0, 20, -4, air=air))
        return obj

    # 不安定な足場にレーザー
    def sec25(self) -> list[ComponentBase]:
        obj = []
        dart = self.plane(name="Dart", offset=(-2, 4, 0), point1=(0, 0, 0), point2=(4, 32, 0))
        obj.extend(self.plane(name="Red", offset=(-2, 4, -2), point1=(0, 0, 0), point2=(4, 32, 0)))
        red1 = self.plane(name="Red", offset=(-4, 4, 3), point1=(0, 0, 0), point2=(0, 32, 0))
        red2 = self.plane(name="Red", offset=(-4, 4, 3), point1=(0, 0, 0), point2=(8, 0, 0))
        red3 = self.plane(name="Red", offset=(-2, 4, 2), point1=(0, 0, 0), point2=(0, 0, 6))
        red4 = self.plane(name="Red", offset=(0, 4, 2), point1=(0, 0, 0), point2=(0, 0, 6))
        red5 = self.plane(name="Red", offset=(2, 36, 2), point1=(0, 0, 0), point2=(0, 0, 6))
        self.setFunc(
            dart,
            lambda: moveByCollision([(0, 0, -10)], speed=4)
        )
        self.setFunc(
            red1,
            lambda: moveAround([(8, 0, 0)], speed=2)
        )
        self.setFunc(
            red2,
            lambda: moveAround([(0, 32, 0)], speed=3)
        )
        self.setFunc(
            red3,
            lambda: moveAround([(0, 32, 0)], speed=5)
        )
        self.setFunc(
            red4,
            lambda: moveAround([(0, 32, 0)], speed=7)
        )
        self.setFunc(
            red5,
            lambda: moveAround([(0, -32, 0)], speed=5)
        )
        obj.extend(dart)
        obj.extend(red1)
        obj.extend(red2)
        obj.extend(red3)
        obj.extend(red4)
        obj.extend(red5)
        air = self.generateAir(-2, 8, 2, moveAround([(2, 4, 6), (2, 4, -6), (-2, 4, 6), (-2, 4, -6), (2, 4, 6), (2, 4, -6)], speed=8))
        obj.append(air)
        obj.append(self.generateWateringCan(-2, 8, 2, air=air))
        return obj

    # 上下挟み
    def sec26(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Red", offset=(0, 4, -4), point1=(0, 0, 0), point2=(0, 32, 0)))
        obj.extend(self.plane(name="Red", offset=(0, 4, 10), point1=(0, 0, 0), point2=(0, 32, 0)))
        dart1 = self.plane(name="Dart", offset=(0, 4, 0), point1=(0, 0, 0), point2=(0, 0, 0))
        self.setFunc(
            dart1,
            lambda: moveByCollision([(0, 22, 0)], speed=3)
        )
        obj.extend(dart1)
        obj.extend(self.plane(name="Red", offset=(-2, 10, 2), point1=(0, 0, 0), point2=(4, 0, 0)))
        obj.extend(self.plane(name="Red", offset=(0, 26, -2), point1=(0, 0, 0), point2=(0, 0, 0)))
        red1 = self.plane(name="Red", offset=(-4, 18, 10), point1=(0, 0, 0), point2=(8, 0, 6))
        self.setFunc(
            red1,
            lambda: moveAround([(0, 0, -8)], speed=2)
        )
        obj.extend(red1)
        red2 = self.plane(name="Red", offset=(-4, 32, 10), point1=(0, 0, 0), point2=(8, 0, 6))
        self.setFunc(
            red2,
            lambda: moveAround([(0, 0, -8)], speed=2)
        )
        obj.extend(red2)
        red3 = self.plane(name="Red", offset=(-4, 32, -10), point1=(0, 0, 0), point2=(8, 0, 2))
        self.setFunc(
            red3,
            lambda: moveAround([(0, 0, 8)], speed=2)
        )
        obj.extend(red3)
        air = self.generateAir(0, 28, -2, moveAround([(0, 8, 0)], speed=4))
        obj.append(air)
        obj.append(self.generateWateringCan(0, 28, -2, air=air))
        return obj

    # おしまい
    def secLast(self) -> list[ComponentBase]:
        obj = []
        obj.extend(self.plane(name="Stone", offset=(-2, 4, 0), point1=(0, 0, 0), point2=(4, 8, 0)))
        obj.extend(self.plane(name="Dart", offset=(-2, 14, 0), point1=(0, 0, 0), point2=(4, 8, 0)))
        obj.extend(self.plane(name="Grass", offset=(-2, 24, 0), point1=(0, 0, 0), point2=(4, 12, 0)))
        obj.append(self.generateWateringCan(0, 4, 2))
        return obj

    # ロビー
    def secLobby(self) -> list[ComponentBase]:
        obj = []
        #床
        obj.extend(self.plane(offset=(0, -4, 0), name="Grass", point1=(0, 0, 0), point2=(16, 18, 0)))
        obj.extend(self.plane(offset=(20, -4, 0), name="Grass", point1=(0, 0, 0), point2=(6, 8, 0)))

        #壁
        obj.extend(self.plane(offset=(28, -4, 2), name="Dart", point1=(0, 0, 0), point2=(0, 8, 18)))
        obj.extend(self.plane(offset=(22, -4, 6), name="Dart", point1=(0, 0, 0), point2=(0, 8, 20)))
        #上の床
        obj.extend(self.plane(offset=(28, -4, 22), name="Grass", point1=(0, 0, 0), point2=(8, 24, 0)))
        #壁
        obj.extend(self.plane(offset=(28, 26, 0), name="Dart", point1=(0, 0, 0), point2=(8, 0, 24)))
        #床
        obj.extend(self.plane(offset=(28, 22, 0), name="Grass", point1=(0, 0, 0), point2=(8, 2, 0)))
        #点在床
        obj.extend(self.plane(offset=(38, 10, 0), name="Grass", point1=(2, 12, 0), point2=(2, 12, 0)))
        obj.extend(self.plane(offset=(38, 10, 0), name="Grass", point1=(4, 6, 0), point2=(4, 6, 0)))
        obj.extend(self.plane(offset=(38, 10, 0), name="Grass", point1=(0, 2, 0), point2=(0, 2, 0)))
        obj.extend(self.plane(offset=(38, 10, 0), name="Grass", point1=(6, -4, 0), point2=(6, -4, 0)))
        obj.extend(self.plane(offset=(38, 10, 0), name="Grass", point1=(10, -10, 0), point2=(10, -10, 0)))
        #床
        obj.extend(self.plane(offset=(38, -10, 0), name="Grass", point1=(0, 0, 0), point2=(8, 8, 0)))
        return obj

    def update(self, dt: float, run_logic: bool = True):
        """
        game.pyのupdate関数で呼ばれる関数
        """
        for obj in self.getGameObjects():
            obj.update(dt, run_logic=run_logic)

    def remove(self) -> None:
        components = set(self.network_objects.values())
        components.update(self.object_prototypes.values())
        for objects in self.object_dict.values():
            components.update(objects)
        components.update(self.previous_objects)
        components.update(self.game_objects)
        for component in components:
            component.remove()

        self.network_objects.clear()
        self.object_prototypes.clear()
        self.object_dict.clear()