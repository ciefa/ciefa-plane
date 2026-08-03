from pathlib import Path


def insert_after(path: str, marker: str, addition: str) -> None:
    target = Path(path)
    contents = target.read_text()

    if addition in contents:
        return
    if contents.count(marker) != 1:
        raise RuntimeError(f"Expected exactly one insertion marker in {path}")

    target.write_text(contents.replace(marker, marker + addition, 1))


insert_after(
    "/code/plane/settings/common.py",
    '    "plane.authentication",\n',
    '    "plane.planning",\n',
)
insert_after(
    "/code/plane/urls.py",
    "urlpatterns = [\n",
    '    path("api/", include("plane.planning.app_urls")),\n'
    '    path("api/v1/", include("plane.planning.api_urls")),\n',
)
