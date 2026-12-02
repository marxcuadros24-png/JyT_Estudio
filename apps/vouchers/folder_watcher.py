from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from apps.vouchers.base import VoucherDocument

SUPPORTED_MIME_TYPES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}

_CHUNK_SIZE = 65_536


def compute_file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while chunk := fh.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class LocalVoucherCandidate:
    path: Path
    nombre: str
    mime_type: str
    tamano_bytes: int
    sha256: str

    def to_document(self) -> VoucherDocument:
        return VoucherDocument(
            nombre=self.nombre,
            contenido=self.path.read_bytes(),
            mime_type=self.mime_type,
            sha256=self.sha256,
        )


class FolderWatcher:
    def __init__(self, inbox_dir: Path, archive_dir: Path) -> None:
        self._inbox_dir = inbox_dir
        self._archive_dir = archive_dir

    def scan(self) -> list[LocalVoucherCandidate]:
        if not self._inbox_dir.is_dir():
            return []
        candidates: list[LocalVoucherCandidate] = []
        for entry in sorted(self._inbox_dir.iterdir()):
            if not entry.is_file() or entry.name.startswith("."):
                continue
            mime_type = SUPPORTED_MIME_TYPES.get(entry.suffix.lower())
            if mime_type is None:
                continue
            candidates.append(
                LocalVoucherCandidate(
                    path=entry,
                    nombre=entry.name,
                    mime_type=mime_type,
                    tamano_bytes=entry.stat().st_size,
                    sha256=compute_file_sha256(entry),
                )
            )
        return candidates

    def backup_original(
        self,
        candidate: LocalVoucherCandidate,
        *,
        company_ruc: str,
        ref_date: date | None = None,
    ) -> Path:
        today = ref_date or date.today()
        target_dir = self._archive_dir / company_ruc / f"{today.year:04d}" / f"{today.month:02d}"
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / f"{candidate.sha256[:12]}_{candidate.nombre}"
        if not target_path.exists():
            shutil.copy2(candidate.path, target_path)
        return target_path
