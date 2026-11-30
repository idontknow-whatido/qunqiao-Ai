# 手寫數字辨識（MindSpore checkpoint → NumPy 推論）

學生端「拍照解題」選單新增「辨識手寫數字」。這個資料夾集中 checkpoint
解析、前處理、推論、Flask API、評估與測試。**不需要安裝 MindSpore、
PyTorch、TensorFlow 或 ONNX**；目前環境是 Windows + Python 3.13，官方
MindSpore 沒有可用 wheel，因此直接解析 checkpoint 的 protobuf，並用
NumPy 執行同一個 CNN。

## 部署版本

| checkpoint | 測試張數 | accuracy | 正確／總數 |
|---|---:|---:|---:|
| **`base_mnist.ckpt`（部署）** | 10,000 | **0.9887** | 9,887 / 10,000 |
| `final_digit.ckpt` | 10,000 | 0.9840 | 9,840 / 10,000 |

- 測試集：MNIST 官方 `t10k` 圖片（放在 `手寫數字/data/mnist/`；**不進 Git**，請由官方來源下載）。
- 兩者都以 `pixel/255` 正規化。實測 `(x/255-0.1307)/0.3081` 會降到
  0.8572／0.7933，`(x/255-0.5)/0.5` 只有 0.2350／0.2606，因此沒有採用。
- 依較高的實測 accuracy 選擇 **`base_mnist.ckpt`**；`model_report.json`
  的 `selected` 欄位會決定服務啟動時載入哪一個 checkpoint。亦可用環境變數
  `DIGIT_MODEL_PATH` 強制指定。
- 最常混淆（base）：5→3（17 張）、9→4（10 張）、5→8（8 張）、
  5→6（6 張）、2→7（5 張）。final 最常混淆：7→9（16）、1→8（14）、
  5→3（14）、6→0（11）、2→0（10）。

完整模型報告：`models/model_report.json`。重新評估：

```bash
# 只下載官方 MNIST t10k 測試圖（不進 Git）
mkdir -p 手寫數字/data/mnist
curl -L -o 手寫數字/data/mnist/t10k-images-idx3-ubyte.gz https://storage.googleapis.com/cvdf-datasets/mnist/t10k-images-idx3-ubyte.gz
curl -L -o 手寫數字/data/mnist/t10k-labels-idx1-ubyte.gz https://storage.googleapis.com/cvdf-datasets/mnist/t10k-labels-idx1-ubyte.gz

python 手寫數字/evaluate_models.py
```

> 假設：checkpoint 沒有使用這批 t10k 測試圖訓練。專案沒有訓練程式，
> 無法從程式碼完全證明；若訓練時曾用官方 test set，上表只能當作
> 「同一批圖片的相對比較」，不能當成真正的未見資料準確率。

## 還原的網路與訓練設定

由 checkpoint 的 tensor 名稱／形狀還原：

```text
輸入 28×28 灰階（1 channel）
Conv2d(1→32, 3×3, padding=1, bias=False)
BatchNorm2d(32) → ReLU → MaxPool2d(2)
Conv2d(32→64, 3×3, padding=1, bias=False)
BatchNorm2d(64) → ReLU → MaxPool2d(2)
Flatten(64×7×7 = 3136)
Linear(3136→128) → ReLU → Linear(128→10)
輸出索引 0–9 直接對應數字 0–9
```

- BatchNorm 使用 checkpoint 的 `moving_mean`、`moving_variance`、
  `gamma`、`beta`，固定 inference 模式，`eps=1e-5`。
- 卷積層沒有 bias；checkpoint 也沒有 `features.0.bias`／`features.4.bias`。
- 啟動時會核對 14 個 tensor 的名稱、shape、dtype、資料長度與 NaN/Inf；
  不完整就不載入，API 回 503，不會產生假預測。

### 缺少、需要你提供的訓練檔案

目前專案沒有訓練 `.py`／`.ipynb`。若要做到「逐行完全還原」，請提供：

1. MindSpore 訓練 Notebook／腳本（model class、loss、optimizer、epoch）；
2. 訓練／驗證 transform（灰階、invert、normalize、resize、augmentation）；
3. class 索引順序（目前依 checkpoint 輸出假設 0–9）；
4. 訓練／驗證資料切分（確認是否曾使用 MNIST t10k）。

在拿到上述檔案前，網路結構、`pixel/255`、黑底白字與 class mapping 是
**由 checkpoint 形狀與實測結果還原**，不是從原始訓練程式直接讀出。

## 前處理

手機照片 → 模型輸入：

1. EXIF 轉正、轉灰階；透明 PNG 先鋪白底。
2. 依邊界／中心亮度判斷深色筆或淺色筆，必要時反轉成黑底白字。
3. 自動對比 + 大範圍光照平坦化（移除紙張陰影、斜拍亮度差）。
4. 以 Otsu 門檻找筆畫 bounding box；框內沒有數字或幾乎整張都是筆畫時
   回傳可理解的錯誤，不硬猜。
5. 等比例縮到最長邊 20 px，置中貼到 28×28 黑底。
6. `float32 / 255.0`，送 CNN。

前端讓學生在原圖上拖曳／縮放框選，只把框內影像送到
`POST /api/digits/predict`；後端再次做上述正規化，避免只相信前端。

## API

```http
GET /api/digits/status
```

回傳模型是否載入、checkpoint 檔名、權重核對結果、測試 metrics、
輸入規格與 class mapping。

```http
POST /api/digits/predict
Content-Type: application/json

{"image": "data:image/png;base64,..."}
```

回傳：

```json
{
  "ok": true,
  "data": {
    "prediction": 7,
    "label": "7",
    "confidence": 0.982274,
    "probabilities": [0.0001, 0.0012, "..."],
    "top3": [{"label": 7, "confidence": 0.982274}, "..."],
    "model": "base_mnist.ckpt",
    "preview": "data:image/png;base64,...",
    "preprocess": {"inverted": true, "normalization": "pixel/255", "...": "..."},
    "elapsed_ms": 73.1
  }
}
```

錯誤會回 `{"ok": false, "code": "...", "error": "..."}`；常見 code：
`empty_image`、`invalid_image`、`image_too_large`、`no_digit`、
`digit_too_large`、`model_unavailable`、`inference_failed`。

## 啟動與安裝

```bash
# 在專案根目錄
pip install -r requirements.txt
# 或只裝手寫數字依賴：
pip install -r 手寫數字/requirements.txt

python app.py
# 或
python -c "import sys; sys.path.insert(0,'.'); import app; app.app.run(host='127.0.0.1', port=8000, threaded=True)"
```

`app.py` 啟動時會呼叫 `digit_service.warm_up()` 載入 checkpoint。
服務啟動後可檢查：

```bash
curl http://127.0.0.1:8000/api/digits/status
```

## 實測

- 後端測試：`python -m unittest discover -s 手寫數字/tests -p "test_*.py" -v`
  - 7 tests：checkpoint 完整匹配、MNIST smoke accuracy、白紙 fixture、
    不均勻光線 fixture、API 與本機推論一致、空圖錯誤。
- 實際公開網站（Playwright，`https://ict.qunqiao.stream/student`）：
  - 上傳 `tests/fixtures/white_paper_7_0.jpg`（白紙黑字、中央數字 7；此 fixtures 由 MNIST 衍生，只留在本機、不進 Git）；
  - 網站顯示「辨識結果：7」，信心度 98.3%，模型 `base_mnist.ckpt`；
  - 擷取網站送出的同一張裁切圖，在本機用同一個 checkpoint 推論也是 7
    （0.983162）；
  - 另在本機測試「修改／套用」「確認」「重新框選」、拖曳縮放框選、
    320／390 px 手機版；console/page error 均為 0。
  - 也測試了 `tests/fixtures/photo_like_*.jpg`（陰影、斜拍、JPEG 壓縮）
    的白紙黑字樣本；光照平坦化修正了原本會把陰影誤判為筆畫的案例。
- 測試圖片是從 MNIST t10k 的一張手寫 7 製作成白紙黑字影像，**不是相機
  實拍照片**。真實手機照片在強陰影、傾斜、筆畫太淡／太粗、背景雜物等
  情況下仍需更多實拍驗證；目前沒有相機實拍樣本，因此不宣稱已驗證所有
  真實拍攝情境。

## 檔案

```text
手寫數字/
├── checkpoint.py        MindSpore protobuf checkpoint → NumPy
├── model.py             CNN forward、softmax、權重核對
├── preprocess.py        灰階／反轉／光照平坦化／框選／28×28
├── service.py           載入 checkpoint、狀態、推論
├── routes.py            GET /api/digits/status、POST /api/digits/predict
├── evaluate_models.py   兩個 checkpoint 的 10k 測試與報告
├── models/
│   ├── base_mnist.ckpt  ← 部署版本（原始 base_mnist(1).ckpt）
│   ├── final_digit.ckpt
│   └── model_report.json
├── data/mnist/          官方 t10k 測試圖（需下載；不進 Git）
└── tests/               unittest；fixtures 與網站截圖只留在本機，不進 Git
```

前端與整合修改：

- `templates/student.html`：選單項目、框選 modal、隱藏 file inputs。
- `static/js/digit.js`：上傳／拍照、框選拖曳、裁切預覽、辨識、確認／修改／
  重新框選。
- `static/js/i18n-digit.js`：en／zh-TW／zh 文案。
- `static/css/digit.css`：modal、框選框、預覽與手機版。
- `app.py`：註冊 blueprint、啟動時 warm up。
- `config.py`：`DIGIT_MODEL_DIR`、`DIGIT_MODEL_PATH`、`DIGIT_REPORT_PATH`。

## 安全

- 沒有把任何 API Key、Secret、Token 寫進這個資料夾或前端。
- 模型路徑只由後端設定檔／環境變數決定，不接收使用者提供的路徑。
- 上傳只接受 JPEG／PNG／WebP，最大 8 MB；不寫入磁碟，直接在記憶體推論。
