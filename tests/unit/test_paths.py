from app.common.config.models.paths import Paths
from app.common.paths import PathProvider


def test_file_path_preserves_dots_in_file_id(tmp_path):
    """Точки в названии месторождения не должны обрезать имя файла."""
    provider = PathProvider(Paths(file_dir=tmp_path))
    file_id = "Им. А.А. Зеленина_Тур_1_2026_12_18T06_30_43_864ecaa4"

    path = provider.file_path("admin", file_id, "zip")

    assert path == tmp_path / "admin" / "results" / f"{file_id}.zip"


def test_file_path_appends_extension(tmp_path):
    provider = PathProvider(Paths(file_dir=tmp_path))

    path = provider.file_path(
        "admin", "well_test_2026_12_15T10_09_50_78db4648"
    )

    assert path == (
        tmp_path
        / "admin"
        / "results"
        / "well_test_2026_12_15T10_09_50_78db4648.csv"
    )
