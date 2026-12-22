
from pathlib import Path
from direct.showbase.ShowBase import ShowBase
from lib.src.components.object_animator import ObjectAnimator
import lib.utils.asset_path as path
from lib.src.composables.component_base import ComponentBase
from panda3d.core import (
    NodePath,
    BitMask32
)
from lib.src.composables.dicts import object_config

class Object(ComponentBase):
    def __init__(
        self,
        base: ShowBase,
        name: str,
    ) -> None:
        """
        3Dオブジェクトを生成する

        Args:
            base: ShowBase
            name: オブジェクト名
        """
        super().__init__(base, name)

        self.object_config = object_config.get(name, {})

        # モデルのロード
        self.model = self.loadModel(name)
        self.model.reparentTo(self.node)

    def createCollider(
        self,
        debug: bool = False,
        box_size: tuple = (-1, -1, -1, 1, 1, 1),
        into_mask=BitMask32.bit(1),
    ) -> None:
        """
        コライダーを生成する
        """
        super().createCollider(
            debug=debug,
            box_size=box_size,
            into_mask=into_mask,
        )

        scale = self.object_config.get("object", {}).get("collision_scale", (1, 1, 1))
        offset = self.object_config.get("object", {}).get("collision_offset", (0, 0, 0))
        model_scale = self.object_config.get("object", {}).get("model_scale", (1, 1, 1))

        self.collider.setScale(scale[0], scale[1], scale[2], is_default=True)
        self.collider.setOffset(offset[0], offset[1], offset[2], is_default=True)
        self.setModelScale(model_scale[0], model_scale[1], model_scale[2], is_default=True)


    def loadModel(self, name: str) -> NodePath:
        """
        3Dモデルをロードする
        """
        super().loadModel()

        # Air の場合はファイルを読み込まず、空の NodePath を生成して返す
        if name == "Air":
            return NodePath("Air")
        
        model_path, texture_path, json_data = path.object_path(name)

        file_path = Path(model_path.toOsSpecific())

        if not file_path.is_file():
            raise FileNotFoundError(
                f"Model file not found: {file_path}"
            )
        
        model = self.loader.loadModel(
            model_path,
            noCache=True,
        )

        if model is None or model.isEmpty():
            raise RuntimeError(
                f"Model loading failed: {model_path}"
            )

        if texture_path is not None:
            texture = self.loader.loadTexture(texture_path)
        
            if texture is None:
                raise RuntimeError(
                    f"Texture loading failed: {texture_path}"
                )

            model.setTexture(texture)

        if json_data:
            self.animator = ObjectAnimator(
                model,
                name,
                json_data,
            )

            self.animator.play("animation", "default")
        else:
            self.animator = None

        return model

    def update(self, dt: float, run_logic: bool = True) -> None:
        super().update(dt, run_logic=run_logic)
        if self.animator is not None:
            self.animator.update(dt)
