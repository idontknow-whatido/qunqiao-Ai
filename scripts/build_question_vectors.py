"""建立題庫向量索引（第二階段 FlagEmbedding）。

用法：
    set EMBEDDING_ENABLED=1
    python scripts/build_question_vectors.py
    python scripts/build_question_vectors.py --force   # 清空後重建

索引寫入 knowledge.db 的 question_vectors 表；未安裝 FlagEmbedding 時會給出安裝提示。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config  # noqa: E402
from 圖像識別 import embeddings  # noqa: E402


def main():
    force = "--force" in sys.argv
    if not embeddings.enabled():
        print("EMBEDDING_ENABLED=0，未啟用向量索引。")
        print("請先設定：set EMBEDDING_ENABLED=1")
        return 1
    if not embeddings.installed():
        print("尚未安裝 FlagEmbedding。請先執行：")
        print("  python -m pip install -r 圖像識別/requirements-embeddings.txt")
        return 1

    print("模型：%s" % config.EMBEDDING_MODEL)
    print("正在載入模型並編碼題庫（首次會下載模型，請稍候）…")
    try:
        n = embeddings.build_index(force=force)
    except Exception as exc:
        print("建立索引失敗：%s: %s" % (type(exc).__name__, exc))
        return 1
    print("完成，已寫入 %d 筆向量。" % n)
    print("索引狀態：%s" % embeddings.status())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
