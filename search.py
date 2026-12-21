"""
Search law database via ChromaDB + Ollama embeddings.
Usage: python search.py "查询关键词" [--top-k 5] [--full]
"""
import argparse
from pathlib import Path

import httpx
import chromadb

from article_numbers import ARTICLE_HEADER, article_key

DB_DIR = Path(__file__).parent / "chroma_db"
OLLAMA_URL = "http://localhost:11434"
EMBED_MODEL = "nomic-embed-text"


def search(query, top_k=5):
    with httpx.Client(timeout=10) as client:
        resp = client.post(
            f"{OLLAMA_URL}/api/embeddings",
            json={"model": EMBED_MODEL, "prompt": query}
        )
        resp.raise_for_status()
        query_embedding = resp.json()["embedding"]

    client = chromadb.PersistentClient(path=str(DB_DIR))
    collection = client.get_collection("law_regulations")

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k
    )
    return results


def stub_status(law):
    """
    查询某部法律在本地库是否为"仅目录占位"（无正文）。
    Returns: dict(is_stub, law_full, chunk_count) 或 None(库中无此法)。
    供 ensure_law 判断：命中占位 → 触发按需现场爬取补全。
    """
    import chromadb as _chromadb
    col = _chromadb.PersistentClient(path=str(DB_DIR)).get_collection("law_regulations")
    off, matched = 0, {}
    while True:
        r = col.get(limit=5000, offset=off, include=["metadatas"])
        if not r["ids"]:
            break
        for m in r["metadatas"]:
            ln = m.get("law", "")
            if law in ln:
                d = matched.setdefault(ln, {"total": 0, "stub": 0})
                d["total"] += 1
                if m.get("text_status") == "目录占位":
                    d["stub"] += 1
        off += 5000
    if not matched:
        return None
    law_full = min(matched, key=lambda x: (law != x, len(x)))
    info = matched[law_full]
    return {"law_full": law_full, "chunk_count": info["total"],
            "is_stub": info["stub"] > 0 and info["stub"] == info["total"]}


def get_article(law, no):
    """
    精确按"法典名 + 条号"取条文全文，绕开语义误命中。

    Args:
        law: 法律名称（支持简称，如 '民法典'、'公司法'，做包含匹配）
        no : 条号，如 10、'第十条'、'第10条之1' 或 '第十条之一'
    Returns:
        条文全文 str；未找到返回 None。
    """
    wanted = article_key(no)
    if wanted is None:
        return None

    col = chromadb.PersistentClient(path=str(DB_DIR)).get_collection("law_regulations")

    # 1) 找到匹配的法律全名（law 元数据包含查询词）
    off, law_names = 0, set()
    while True:
        r = col.get(limit=5000, offset=off, include=["metadatas"])
        if not r["ids"]:
            break
        for m in r["metadatas"]:
            ln = m.get("law", "")
            if law in ln:
                law_names.add(ln)
        off += 5000
    if not law_names:
        return None
    # 优先完全等于/最短匹配
    law_full = min(law_names, key=lambda x: (law != x, len(x)))

    recs = col.get(where={"law": law_full}, include=["documents", "metadatas"])
    fallback = None
    for doc, meta in zip(recs.get("documents", []), recs.get("metadatas", [])):
        if not doc or not doc.strip():
            continue
        doc = doc.strip()
        label = article_key((meta or {}).get("article"))
        # 旧索引可能把“第十条之一”截为“第十条”。优先信任正文开头的完整条号。
        headers = list(ARTICLE_HEADER.finditer(doc))
        if not headers:
            if label == wanted:
                return doc
            continue
        for i, heading in enumerate(headers):
            if article_key(heading.group(1)) != wanted:
                continue
            end = headers[i + 1].start() if i + 1 < len(headers) else len(doc)
            if not doc[heading.end():end].strip():
                continue  # 目录里的空标题不能覆盖实际正文
            article = doc[heading.start():end].strip()
            if label == wanted and heading.start() == 0:
                return article
            # 旧版按章或整篇存储时，保留整条，直到下一主条或附条。
            if fallback is None:
                fallback = article
    return fallback


def main():
    parser = argparse.ArgumentParser(description="Search Chinese law database")
    parser.add_argument("query", help="Search query in Chinese")
    parser.add_argument("--top-k", type=int, default=5, help="Number of results (default: 5)")
    parser.add_argument("--full", action="store_true", help="Show full content")
    args = parser.parse_args()

    results = search(args.query, top_k=args.top_k)

    if not results or not results["documents"] or not results["documents"][0]:
        print("No results found.")
        return

    docs = results["documents"][0]
    metas = results["metadatas"][0]
    distances = results.get("distances", [[]])[0]

    for i, (doc, meta, dist) in enumerate(zip(docs, metas, distances)):
        similarity = (1 - dist) * 100 if dist else 0
        print(f"\n{'=' * 60}")
        print(f"#{i + 1}  [{meta.get('law', '未知')}]  相似度: {similarity:.1f}%")
        print(f"    条款: {meta.get('article', '-')}  |  分类: {meta.get('category', '-')}")
        print(f"{'=' * 60}")
        if args.full:
            print(doc)
        else:
            print(doc[:500])
            if len(doc) > 500:
                print(f"... (共 {len(doc)} 字)")

    print()


if __name__ == "__main__":
    main()
