from typing import Any
from lib.src.composables.animator_base import AnimatorBase

from panda3d.core import NodePath

class ObjectAnimator(AnimatorBase):
    def __init__(
        self,
        node: NodePath,
        name: str,
        json_data: dict[str, Any],
    ):
        super().__init__(node, name, json_data)
    
        self.setFrame(
            self.direction,
            self.motion,
            self.frame_index,
        )
