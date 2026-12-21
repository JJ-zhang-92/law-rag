"""用虚构条文验证索引、精确查询和旧正文回退，不依赖生产法库。"""
import unittest
from unittest.mock import patch

import chromadb
from chromadb.config import Settings

from index import split_by_article
from search import get_article


class ArticleTest(unittest.TestCase):
    def lookup(self, number, pairs):
        with patch("chromadb.PersistentClient") as client:
            col = client.return_value.get_collection.return_value
            col.get.side_effect = [
                {"ids": ["1"], "metadatas": [{"law": "示例法"}]},
                {"ids": []},
                {"documents": [text for label, text in pairs],
                 "metadatas": [{"article": label} for label, text in pairs]},
            ]
            return get_article("示例法", number)

    def test_exact_number_independent_of_storage_order(self):
        rows = [("第十条之一", "附条正文"), ("第十条", "主条正文")]
        for pairs in (rows, rows[::-1]):
            for no in (10, "10", "十", "第10条", "第十条"):
                with self.subTest(no=no, first=pairs[0][0]):
                    self.assertEqual(self.lookup(no, pairs), "主条正文")

    def test_sub_article_is_distinct_in_both_notations(self):
        pairs = [("第10条", "主条"), ("第十条之十一", "附十一"), ("第10条之1", "附一")]
        for no in ("第十条之一", "第10条之1", "第 10 条 之 一"):
            self.assertEqual(self.lookup(no, pairs), "附一")
        self.assertEqual(self.lookup("第10条之11", pairs), "附十一")

    def test_missing_does_not_fall_back_to_related_article(self):
        self.assertIsNone(self.lookup(10, [("第十条之一", "第十条之一 附条")]))
        self.assertIsNone(self.lookup("第十条之一", [("第十条", "第十条 主条")]))

    def test_old_index_with_truncated_metadata(self):
        rows = [("第十条", "第十条之一 附条"), ("第十条", "第十条 主条")]
        self.assertEqual(self.lookup(10, rows), "第十条 主条")
        self.assertEqual(self.lookup("第十条之一", rows), "第十条之一 附条")

    def test_markdown_fallback_stops_at_sub_article(self):
        text = "前言\n**第十条** 主条\n第二段\n第十条之一 附一\n第10条之2 附二\n第十一条 后文"
        self.assertEqual(self.lookup(10, [("全文", text)]), "**第十条** 主条\n第二段")
        self.assertEqual(self.lookup("第十条之二", [("-", text)]), "第10条之2 附二")

    def test_fallback_does_not_swallow_adjacent_headers(self):
        text = "第十条　主条\n第十条之一　附条\n第十一条　其他"
        self.assertEqual(self.lookup(10, [("全文", text)]), "第十条　主条")

    def test_invalid_query_is_not_silently_shortened(self):
        for no in ("第十条之", "第十条之零", "10.5", "第十条第一款", 0, -1, None):
            with self.subTest(no=no):
                self.assertIsNone(self.lookup(no, [("第十条", "主条")]))

    def test_index_keeps_sub_article_number(self):
        text = "第十条　这是示例主条的内容。\n第十条之一　这是附加条文的全部内容。"
        chunks = split_by_article(text, "示例法", "演示")
        self.assertEqual([c["article"] for c in chunks], ["第十条", "第十条之一"])

    def test_single_short_article(self):
        chunks = split_by_article("第十条之一 短条", "示例法", "演示")
        self.assertEqual([c["article"] for c in chunks], ["第十条之一"])

    def test_empty_heading_does_not_hide_body(self):
        text = "第十条\n第十一条\n第十条 正文"
        chunks = split_by_article(text, "示例法", "演示")
        self.assertEqual([c["content"] for c in chunks], ["第十条 正文"])
        self.assertEqual(self.lookup(10, [("第十条", "第十条"), ("全文", text)]), "第十条 正文")
        self.assertIsNone(self.lookup(11, [("全文", text)]))

    def test_lookup_in_memory_chroma(self):
        # 固定向量，禁用遥测，既不下载模型也不触碰磁盘上的生产法库。
        client = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
        col = client.create_collection("law_regulations", embedding_function=None)
        self.addCleanup(client.delete_collection, "law_regulations")
        text = "第十条 主条\n第十条之一 附一\n第十条之二 附二\n第十一条 下一条"
        rows = split_by_article(text, "示例法", "演示")
        col.add(ids=[str(i) for i in range(len(rows))],
                documents=[r["content"] for r in rows],
                embeddings=[[1.0, 0.0] for _ in rows],
                metadatas=[{"article": r["article"], "law": r["law"]} for r in rows])
        with patch("chromadb.PersistentClient", return_value=client):
            self.assertEqual(get_article("示例法", 10), "第十条 主条")
            self.assertEqual(get_article("示例法", "第10条之1"), "第十条之一 附一")
            self.assertEqual(get_article("示例法", "第十条之二"), "第十条之二 附二")
            self.assertIsNone(get_article("示例法", "第十条之三"))


if __name__ == "__main__":
    unittest.main()
