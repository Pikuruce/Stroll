
from pathlib import Path
from direct.showbase.ShowBase import ShowBase
from lib.src.components.sprite_animator import SpriteAnimator
import lib.utils.asset_path as path
from lib.src.composables.component_base import ComponentBase
from panda3d.core import (
    NodePath,
)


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

        # モデルのロード
        self.model = self.loadModel(name)
        self.model.reparentTo(self.node)

    def loadModel(self, name: str) -> NodePath:
        """
        3Dモデルをロードする
        """
        super().loadModel()
        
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

        texture = self.loader.loadTexture(texture_path)
        
        if texture is None:
            raise RuntimeError(
                f"Texture loading failed: {texture_path}"
            )

        model.setTexture(texture)

        self.animator = SpriteAnimator(
            model,
            name,
            json_data,
            is_3d=True
        )

        self.animator.play("front", "idle")

        return model

    def update(self, dt: float, run_logic: bool = True) -> None:
        super().update(dt, run_logic=run_logic)
        if self.animator is not None:
            self.animator.update(dt)
