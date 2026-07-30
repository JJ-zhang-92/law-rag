"""
restore.py — 从备份恢复 chromadb。
Usage:
  python restore.py                   恢复最新备份
  python restore.py --list            列出所有备份
  python restore.py <zip-path>        恢复指定备份
"""
import os
import sys
import zipfile
import shutil
from pathlib import Path

CHROMA_DB = Path(__file__).parent / "chroma_db"
SEARCH_DIRS = [
    Path(os.environ.get("OneDrive", "")) / "law-rag-backups",
    Path.home() / "OneDrive" / "law-rag-backups",
    Path(__file__).parent / "backups",
]


def find_backups():
    backups = []
    for d in SEARCH_DIRS:
        if d.exists():
            backups.extend(sorted(d.glob("chromadb-*.zip"), reverse=True))
    return backups


def list_backups():
    backups = find_backups()
    if not backups:
        print("No backups found in:")
        for d in SEARCH_DIRS:
            print(f"  {d}")
        return

    print(f"Found {len(backups)} backups:\n")
    for i, b in enumerate(backups):
        size_mb = b.stat().st_size / 1024 / 1024
        tag = " (latest)" if i == 0 else ""
        print(f"  [{i}] {b.name}  {size_mb:.1f} MB{tag}")
        print(f"      {b}")


def restore(zip_path):
    zip_path = Path(zip_path)
    if not zip_path.exists():
        print(f"ERROR: {zip_path} not found")
        sys.exit(1)

    print(f"Restoring from: {zip_path.name}")

    if CHROMA_DB.exists():
        bak = CHROMA_DB.with_name(f"chroma_db.bak.{zip_path.stem}")
        if bak.exists():
            shutil.rmtree(bak)
        shutil.move(str(CHROMA_DB), str(bak))
        print(f"  Old chroma_db moved to: {bak.name}")

    CHROMA_DB.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(CHROMA_DB.parent)

    # Verify
    try:
        import chromadb
        client = chromadb.PersistentClient(path=str(CHROMA_DB))
        col = client.get_collection("law_regulations")
        count = col.count()
        print(f"  Verified: {count} vectors")
        if count == 0:
            print("  WARNING: collection exists but is empty")
    except Exception as e:
        print(f"  WARNING: cannot verify collection: {e}")

    print(f"\nRestored to: {CHROMA_DB}")


def main():
    if len(sys.argv) > 1:
        if sys.argv[1] == "--list":
            list_backups()
        else:
            restore(sys.argv[1])
    else:
        backups = find_backups()
        if not backups:
            print("No backups found.")
            list_backups()
            sys.exit(1)
        restore(backups[0])


if __name__ == "__main__":
    main()
