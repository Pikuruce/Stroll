import lib.utils.asset_path as path

object_config: dict = path.object_config_data()

def create_all_animation_data() -> dict:
    return {
        name: {k: v for k, v in props.items() if k != "object"}
        for name, props in object_config.items()
    } | path.motion_data()


all_animation_data: dict = create_all_animation_data()