from panda3d.core import (
    BitMask32,
    CollisionBox,
    CollisionNode,
    NodePath,
    Point3,
)


class Collider:
    def __init__(
        self,
        parent: NodePath,
        name: str,
        debug: bool = False,
        box_size: tuple[float, float, float, float, float, float] = (
            -1.0,
            -1.0,
            -1.0,
            1.0,
            1.0,
            1.0,
        ),
        into_mask: BitMask32 = BitMask32.bit(1),
    ):
        self.collision_node = CollisionNode(name)

        p1 = Point3(*box_size[:3])
        p2 = Point3(*box_size[3:])
        self.solid = CollisionBox(p1, p2)

        self.collision_node.addSolid(self.solid)
        self.collision_node.setIntoCollideMask(into_mask)
        self.collision_np = parent.attachNewNode(self.collision_node)

        self.default_offset = [0, 0, 0]
        self.default_scale = [1, 1, 1]

        if debug:
            self.collision_np.show()

    def setOffset(self, x: float, y: float, z: float, is_default: bool = False) -> None:
        if is_default:
            self.collision_np.setPos(x, y, z)
            self.default_offset = self.collision_np.getPos()
        else:
            self.collision_np.setPos(x + self.default_offset[0], y + self.default_offset[1], z + self.default_offset[2])

    def setScale(self, x: float, y: float | None = None, z: float | None = None, is_default: bool = False) -> None:
        if y is None or z is None:
            if not is_default:
                self.collision_np.setScale(x * self.default_scale[0], x * self.default_scale[1], x * self.default_scale[2])
            else:
                self.collision_np.setScale(x)
                self.default_offset = self.collision_np.getScale()
        else:
            if not is_default:
                self.collision_np.setScale(x * self.default_scale[0], y * self.default_scale[1], z * self.default_scale[2])
            else:
                self.collision_np.setScale(x, y, z)
                self.default_offset = self.collision_np.getScale()
    