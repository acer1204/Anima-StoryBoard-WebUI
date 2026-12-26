# DarkArts 生圖

用簡單的網頁操作 ComfyUI 工作流「DaSiWa DarkArts C-TI2I-33」。只支援 Anima 模型。

模型和 LoRA 只列出 Anima 的：LoRA Manager 標示為 Anima，沒有標示時看資料夾或檔名有沒有「anima」。

## 啟動
1. 先啟動 ComfyUI（預設 `http://127.0.0.1:9997`）。
2. 雙擊 `start.bat`，瀏覽器會打開 `http://127.0.0.1:9991`。關掉黑色視窗就會停止。

程式有自己的 Python 環境（`.venv`），不會動到 ComfyUI 的。要改連接埠或 ComfyUI 位址，把 `config.example.json` 複製成 `config.json` 再改。

## 五個分頁
| 分頁 | 做什麼 |
|---|---|
| 生成 | 提示詞、LoRA、比例、品質、參考圖。每次會用到的都在這裡 |
| 選詞 | 勾選式提示詞（DaSiWa Wildcard & Preset Prompt Builder） |
| LoRA | 自己的選單：分類、觸發詞、強度。也可以瀏覽全部已安裝的檔案 |
| 圖庫 | 存下來的圖和匯入的圖，可以沿用設定、重畫、再精修；沒存的在「未保存」，留最近 100 張 |
| 設定 | 步數、CFG、取樣器、精修、放大、模型檔案、存檔格式 |

## 資料放在哪
`data/`：`menu.json` 是 LoRA 選單，`presets.json` 是常用設定，`models.json` 是各模型記住的設定，`history.db` 是圖庫，`unsaved/` 是還沒存的圖。
圖片由 ComfyUI 存在它的 `output/image/日期/`。

## 測試
```
.venv\Scripts\python -m unittest discover -s tests
```
