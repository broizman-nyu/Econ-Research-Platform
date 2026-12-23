"""Resource location for a checkout or installed distribution."""
from pathlib import Path

_package = Path(__file__).resolve().parent
RESOURCE_ROOT = _package / "resources"
if not RESOURCE_ROOT.is_dir():
    RESOURCE_ROOT = _package.parents[1]


def workspace(database: Path) -> Path:
    """Keep wheel installs writable and independent of the environment lifecycle."""
    if RESOURCE_ROOT == _package.parents[1]:
        return RESOURCE_ROOT
    from .io_safety import atomic_write_bytes

    destination = database.resolve().with_name(database.name + ".workspace")
    for folder in ("data/samples", "metadata"):
        for resource in (RESOURCE_ROOT / folder).glob("*.json"):
            target = destination / folder / resource.name
            # Preserve existing local samples. The catalog is managed by the package.
            if folder == "data/samples" and target.exists():
                continue
            content = resource.read_bytes()
            if not target.exists() or target.read_bytes() != content:
                target.parent.mkdir(parents=True, exist_ok=True)
                atomic_write_bytes(target, content)
    return destination
