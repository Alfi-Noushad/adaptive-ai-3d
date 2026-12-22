from pathlib import Path

from PIL import Image


def generate_textured_mesh(
    output_dir: str | Path,
    *,
    missing_texture: bool = False,
    incomplete_uv: bool = False,
    add_orphan_image: bool = False,
) -> Path:
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    image_name = "missing.png" if missing_texture else "texture.png"
    (directory / "sample.mtl").write_text(
        f"newmtl sample\nKd 1.0 1.0 1.0\nmap_Kd {image_name}\n",
        encoding="utf-8",
    )
    face = "f 1/1 3/3 4" if incomplete_uv else "f 1/1 3/3 4/4"
    (directory / "sample.obj").write_text(
        "\n".join([
            "mtllib sample.mtl",
            "v 0 0 0",
            "v 1 0 0",
            "v 1 1 0",
            "v 0 1 0",
            "vt 0 0",
            "vt 1 0",
            "vt 1 1",
            "vt 0 1",
            "usemtl sample",
            "f 1/1 2/2 3/3",
            face,
            "",
        ]),
        encoding="utf-8",
    )
    if not missing_texture:
        Image.new("RGB", (64, 32), color=(170, 110, 75)).save(directory / image_name)
    if add_orphan_image:
        Image.new("RGB", (32, 32), color=(0, 0, 0)).save(directory / "orphan.png")
    return directory / "sample.obj"


if __name__ == "__main__":
    from mesh.utils.storage import STORAGE_ROOT

    generated = generate_textured_mesh(STORAGE_ROOT / "textured_test_mesh")
    print(f"Generated textured test mesh: {generated}")
