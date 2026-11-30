# 第三方來源、版本與授權

本功能實際採用下列開源套件／模型；QBankSnap、Exameow 僅作流程參考，**沒有複製其程式碼**。

| 元件 | 版本 | 用途 | 授權 | 來源 |
|---|---|---|---|---|
| PaddleOCR | 3.7.0 | 題目圖片 OCR（文字行、座標、信心分數） | Apache License 2.0 | https://github.com/PaddlePaddle/PaddleOCR |
| PaddlePaddle（CPU） | 3.3.1 | PaddleOCR 推論引擎 | Apache License 2.0 | https://github.com/PaddlePaddle/Paddle |
| PaddleX 官方模型 `PP-OCRv6_medium_det` | 由 PaddleOCR 3.7.0 於首次執行下載 | 文字偵測 | 跟隨 PaddleOCR／PaddleX（Apache-2.0） | https://github.com/PaddlePaddle/PaddleX |
| PaddleX 官方模型 `PP-OCRv6_medium_rec` | 同上 | 文字辨識 | 同上 | 同上 |
| PaddleX 官方模型 `PP-LCNet_x1_0_textline_ori` | 同上 | 文字行方向分類 | 同上 | 同上 |
| FlagEmbedding | 1.4.2 | 第二階段：題目向量編碼與語意檢索（可選） | MIT（GitHub LICENSE 已核對） | https://github.com/FlagOpen/FlagEmbedding |
| BAAI/bge-small-zh-v1.5 | Hugging Face 模型 | 中文題目向量（512 維） | MIT（模型卡） | https://huggingface.co/BAAI/bge-small-zh-v1.5 |
| Transformers | 4.57.1 | FlagEmbedding 的模型載入依賴 | Apache License 2.0 | https://github.com/huggingface/transformers |
| PyTorch | 2.15.0（CPU wheel） | FlagEmbedding 的推論後端 | BSD-style（套件 metadata 列出多個 BSD/MIT 授權） | https://github.com/pytorch/pytorch |

## 僅作流程參考（未使用程式碼）

| 專案 | 參考內容 | 備註 |
|---|---|---|
| QBankSnap | 「OCR → 私有題庫匹配 → 未命中回報」的產品流程 | https://github.com/cophQ/QBankSnap |
| Exameow | 網頁端拍照、上傳、顯示搜題結果的互動 | https://github.com/heshengtao/exameow |

## PP-FormulaNet 評估

PaddleOCR 同一生態另有 PP-FormulaNet 公式辨識模型。本版**沒有啟用**，原因：

1. 目前題庫多為文字題，公式題比例較低；加入公式模型會讓首次下載與推論時間明顯增加。
2. 現有流程會把 OCR 文字放進可編輯欄位，並在偵測到數學符號時提示學生核對，已能涵蓋多數「3 看成 8」的情況。
3. 若日後要支援完整公式結構，可在 `ocr.py` 增加第二個 PaddleOCR pipeline（formula recognition），將結果與文字行合併；介面與題庫比對不需改動。

## 模型下載位置

PaddleOCR 首次使用會把模型下載到：

```
C:\Users\<使用者>\.paddlex\official_models\
```

FlagEmbedding 會把 `BAAI/bge-small-zh-v1.5` 下載到 Hugging Face 快取（`~/.cache/huggingface` 或 Windows 對應目錄）。部署到離線環境時，請預先下載並設定 `HF_HOME`／模型路徑。

## 授權合規

- 本專案沒有修改 PaddleOCR、PaddlePaddle、FlagEmbedding 的原始碼。
- 使用時請保留上述專案的著作權與授權聲明；若要把模型檔案隨產品散布，請一併附上 Apache-2.0／MIT 授權文字。
- 題庫內容（`knowledge.db`、`seed_data.py`、ChinaTextbookStudyFree 素材）之授權依原專案，與本資料夾的程式碼分開處理。
