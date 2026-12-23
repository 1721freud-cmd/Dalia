from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from utils.core.junction import is_junction, link_or_extract, safe_remove_entry


@dataclass(frozen=True)
class DaliaFile:
    path: Path
    linked_name: str

    @classmethod
    def at(cls, path: Path) -> "DaliaFile":
        path = Path(path)
        return cls(path, path.name if path.is_dir() else path.stem)

    @property
    def available(self) -> bool:
        return self.path.exists()

    def put(self, mods_dir: Path) -> Optional[str]:
        if not self.path.exists():
            return None
        dest = Path(mods_dir) / self.linked_name
        if dest.exists() or is_junction(dest):
            safe_remove_entry(dest)
        link_or_extract(self.path, dest)
        return self.linked_name if dest.exists() or is_junction(dest) else None

    def plugin_fields(self) -> dict:
        return {"missing": not self.available}


ModSource = DaliaFile
