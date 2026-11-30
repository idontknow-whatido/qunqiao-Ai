"""圖像識別：拍照搜題（PaddleOCR + 題庫比對 + 可選 FlagEmbedding）。

對外入口都在 service.py，重量級依賴（paddleocr / FlagEmbedding）一律延遲載入，
所以即使未安裝模型套件，Flask 仍能正常啟動。
"""
from . import embeddings, matcher, ocr, parser, service  # noqa: F401

__all__ = ["service", "ocr", "parser", "matcher", "embeddings"]
