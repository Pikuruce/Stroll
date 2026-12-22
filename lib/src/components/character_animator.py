from typing import Any
from lib.src.composables.animator_base import AnimatorBase

from panda3d.core import NodePath, TextureStage

class CharacterAnimator(AnimatorBase):
    def __init__(
        self,
        node: NodePath,
        name: str,
        json_data: dict[str, Any],
    ):
        super().__init__(node, name, json_data)

        stage = TextureStage.getDefault()
        # 1コマ分のUV範囲に縮小
        ratio_x = self.json_data["frames"][self.name + "0.png"]["sourceSize"]["w"] / self.sprite_width
        ratio_y = self.json_data["frames"][self.name + "0.png"]["sourceSize"]["h"] / self.sprite_height
        self.node.setTexScale(stage, ratio_x, ratio_y)


        self.setFrame(
            self.direction,
            self.motion,
            self.frame_index,
        )
