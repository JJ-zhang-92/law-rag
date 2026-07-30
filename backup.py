"""
backup.py — 备份 chromadb 到 OneDrive + 本地。
Usage: python backup.py
"""
import os
import sys
import zipfile
import shutil
from pathlib import Path
from datetime import datetime

CHROMA_DB = Path(__file__).parent / "chroma_db"
BACKUP_DIR = Path(os.environ.get("OneDrive", "")) / "law-rag-backups"
if not BACKUP_DIR.drive:
    BACKUP_DIR = Path.home() / "OneDrive" / "law-rag-backups"
LOCAL_BACKUP = Path(__file__).parent / "backups"
KEEP = 5


def get_collection_count():
    try:
        import chromadb
        client = chromadb.PersistentClient(path=str(CHROMA_DB))
        col = client.get_collection("law_regulations")
        return col.count()
    except Exception:
        return 0


def backup(target_dir):
    target_dir.mkdir(parents=True, exist_ok=True)

    count = get_collection_count()
    if count == 0:
        print("WARNING: chromadb is empty (0 vectors), backing up anyway.")

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    zip_name = f"chromadb-{ts}.zip"
    zip_path = target_dir / zip_name

    print(f"Backing up {count} vectors to {zip_path}...")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(CHROMA_DB):
            for f in files:
                fpath = Path(root) / f
                arcname = fpath.relative_to(CHROMA_DB.parent)
                zf.write(fpath, arcname)
    size_mb = zip_path.stat().st_size / 1024 / 1024
    print(f"  Done: {size_mb:.1f} MB")

    # Prune old backups
    existing = sorted(target_dir.glob("chromadb-*.zip"))
    for old in existing[:-KEEP]:
        old.unlink()
        print(f"  Pruned: {old.name}")

    return zip_path


def main():
    paths = []

    if BACKUP_DIR.drive and BACKUP_DIR.parent.exists():
        paths.append(backup(BACKUP_DIR))

    paths.append(backup(LOCAL_BACKUP))

    print()
    for p in paths:
        print(f"  Backup: {p}")


if __name__ == "__main__":
    main()
