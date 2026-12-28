# Anima StoryBoard

**繁體中文**｜[English](README.en.md)

用簡單的網頁操作 ComfyUI 工作流「DaSiWa DarkArts C-TI2I-33」，畫 Anima 模型的圖。介面有繁體中文和英文，右上角隨時切換。

![生成頁](docs/images/generate.jpg)

- **標籤式提示詞**：一個詞一格，附中文，按 x 移除，點兩下修改；也可以切成一般文字。
- **生成頁只放每次會用到的**：提示詞、LoRA、比例、品質、參考圖。其他參數放在「設定」。
- **選詞**：照部位和用途分類，中文點選，可以選很多個，衣服和配件可以再選顏色。「成人」分類預設收起來，展開後同一個瀏覽器會記住。
- **參考**：放一張別人的圖，讀出檔案裡附的提示詞，照同樣的分類列出來，只拿想要的部分（例如場景、姿勢、光線）。
- **打字時列出標籤**：打中文或英文都可以，方向鍵選、Enter 加入。約 36,000 個標籤附中文。
- **我的選單**：勾好幾個 LoRA，設好權重和提示詞存成一組，之後點一下全部帶入。
- **圖庫**：自己決定哪些圖要存。帶入一張圖時，只帶「生成」頁的內容（提示詞、LoRA、模型、比例、種子），「設定」頁不會被改。
- 工作流的 64 種開關組合，都和 ComfyUI 自己送出的內容比對過。

## 畫面

| 選詞 | 圖庫 |
|---|---|
| ![選詞頁](docs/images/words.jpg) | ![圖庫頁](docs/images/gallery.jpg) |
| **LoRA：我的選單** | **LoRA：所有檔案** |
| ![LoRA 頁的我的選單](docs/images/lora-menus.jpg) | ![LoRA 頁的所有檔案](docs/images/lora.jpg) |
| **參考** | **設定** |
| ![參考頁](docs/images/reference.jpg) | ![設定頁](docs/images/settings.jpg) |

畫面裡的圖都是用本程式畫的範例。

## 需要準備

| 項目 | 說明 |
|---|---|
| Windows、NVIDIA RTX 顯示卡 | 選用 RTX 放大時需要 |
| Python 3.11 以上 | 安裝時勾選「Add python.exe to PATH」 |
| 新版 ComfyUI | 先確認它能正常啟動 |
| [ComfyUI-DaSiWa-Nodes](https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes) | 必要。開發時用 0.4.35 |
| [ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes) | 必要 |
| [ComfyUI LoRA Manager](https://github.com/willmiao/ComfyUI-Lora-Manager) | 選用。有它才有預覽圖和觸發詞 |

### 模型檔案

| 檔案 | 放在 ComfyUI 的 | 來源 |
|---|---|---|
| Anima 模型 | `models/diffusion_models/anima` | 預設用 [Screen-chanTV Merge](https://civitai.com/models/2087823)；工作流作者的是 [DaSiWa Anima](https://civitai.com/models/2627349) |
| `qwen_3_06b_base.safetensors` | `models/text_encoders/anima` | [circlestone-labs/Anima](https://huggingface.co/circlestone-labs/Anima) |
| `qwen_image_vae.safetensors` | `models/vae` | [circlestone-labs/Anima](https://huggingface.co/circlestone-labs/Anima) |
| `2x-AnimeSharpV4_RCAN.safetensors`（預設的放大方式，沒有就用 RTX） | `models/upscale_models` | [Kim2091/2x-AnimeSharpV4](https://huggingface.co/Kim2091/2x-AnimeSharpV4) |
| BAS5（選用，預設的動畫風 LoRA） | `models/loras/Anima` | [Better Anime Screencap](https://civitai.com/models/2724509) |

資料夾可以不同，程式會用檔名找。清單只列出 Anima 的檔案：看 LoRA Manager 的標示；沒有標示時，看資料夾或檔名有沒有「anima」，所以請放進名稱有 anima 的資料夾。

沒有 Screen-chanTV 時，預設值會改用工作流作者的模型和參數；沒有 BAS5 時就不加 LoRA。

## 啟動

1. 啟動 ComfyUI。
2. 雙擊 `start.bat`，瀏覽器會打開 `http://127.0.0.1:9991`。第一次會先建立自己的 Python 環境（`.venv`），不會動到 ComfyUI 的。
3. 到「設定」頁最上面的「ComfyUI 連線」，填上 ComfyUI 的位址（一般是 `http://127.0.0.1:8188`），按「測試」確認，再按「保存」。只需要做一次。

位址存在 `config.json` 的 `comfy_url`，不會進 git。ComfyUI 在另一台電腦時，那台的 ComfyUI 啟動要加 `--listen`。

關掉黑色視窗就會停止。

**本程式沒有密碼。** 預設只有這台電腦能用。開放給其他裝置後，連得到的人都能看圖、生成和刪除，請只在信任的網路使用。

要開放的話，在 `config.json` 加上 `host`（`0.0.0.0`）和 `allowed_hosts`（其他裝置打開網頁時用的 IP 或網域），再重新啟動。寫法照 `config.example.json`；經過反向代理時只需要 `allowed_hosts`。

ComfyUI 的位址只能在執行本程式的那台電腦上改（用 `127.0.0.1` 或 `localhost` 打開），從其他裝置或經過反向代理都不行，免得別人把它連到別的地方。反向代理要像 Caddy 那樣帶上 `X-Forwarded-For`；nginx 需要自己加。

## 六個分頁

| 分頁 | 做什麼 |
|---|---|
| 生成 | 提示詞、LoRA、比例、品質、參考圖。圖下面那一排是最近畫的，「清空這排」會刪掉沒存到圖庫的 |
| 選詞 | 分類好的標籤，點一下就加進提示詞，再點一下拿掉 |
| LoRA | 「我的選單」是一組組的 LoRA＋權重＋提示詞；「所有檔案」是全部已安裝的檔案，可以分類 |
| 圖庫 | 存下來的圖和匯入的圖，可以帶入內容、重畫、再精修；沒存的在「未保存」，留最近 100 張 |
| 參考 | 讀出圖片檔裡附的提示詞，分類列出，點一下加入。只讀檔案裡的文字，不會看圖猜；圖片存在伺服器上，之後從「已存的圖」打開；成人和未成年相關的詞不列出 |
| 設定 | ComfyUI 連線、步數、CFG、取樣器、精修、放大、模型檔案、存檔格式、常用設定 |

## 資料放在哪

`data/`：`sets.json` 是我的選單，`menu.json` 是 LoRA 的分類和設定，`presets.json` 是常用設定，`models.json` 是各模型記住的設定，`history.db` 是圖庫，`unsaved/` 是還沒存的圖，`references/` 是參考頁的圖。這個資料夾不會進 git。
存到圖庫的圖片由 ComfyUI 放在它的 `output/image/日期/`。

## 標籤從哪裡來

`tagdata/` 是別人整理的原版標籤表，出處和授權寫在[說明](tagdata/README.md)：Gelbooru（2025-09-09）和 Danbooru（2025-09-01）。選這個時間，是因為 Anima 的動漫資料收到 2025 年 9 月。

- 兩站寫法不同時，用 Gelbooru 的寫法（[Anima 官方的建議](https://huggingface.co/circlestone-labs/Anima)）。打 Danbooru 的寫法也找得到，會自動換過去。兩站清單沒寫清楚的，補在 `darkarts/pairs.csv`。
- 只有 Gelbooru 才有的標籤排在後面，並標示「只在 Gelbooru」。
- 少於 20 張圖的標籤不列出來；`loli`、`shota` 這類標籤也不列。
- 中文名稱（`darkarts/tags_zh.csv`）和「自己選」的分類（`darkarts/picker.csv`）是本專案自己整理的，可以直接改，改完重新啟動。
- `darkarts/more.csv` 是圖比較少的約 31,000 個標籤和它們的分類，由 AI 翻譯和分類，可能有錯。`darkarts/phrases.txt` 是一般的描述，不是標籤，效果比較不固定；滑鼠停在詞上會說明。
- `darkarts/hidden.txt` 是「參考」頁只算數量、不列出的詞，這些詞也沒有放進「自己選」。打字提示仍然找得到。

列在清單裡不代表模型一定畫得出來，圖越多的標籤通常越可靠。

## 測試

```
.venv\Scripts\python -m unittest discover -s tests
node --test tests/words.test.mjs tests/picture.test.mjs tests/language.test.mjs
```

## 授權

本程式採用 [MIT](LICENSE)。

**`workflow/` 資料夾不在 MIT 範圍內**：裡面的工作流是 [Darksidewalker](https://github.com/darksidewalker/dasiwa-comfyui-workflows) 的作品，採用 [GPL-3.0](workflow/LICENSE)，詳見[說明](workflow/README.md)。

**`tagdata/` 資料夾也不在 MIT 範圍內**：是別人整理的標籤表，詳見[說明](tagdata/README.md)。

節點包、模型和 LoRA 不在本專案裡，請依各自的授權使用。
