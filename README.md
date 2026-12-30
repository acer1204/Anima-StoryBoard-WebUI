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

第一次使用請看[安裝](#安裝)。

## 畫面

| 選詞 | 圖庫 |
|---|---|
| ![選詞頁](docs/images/words.jpg) | ![圖庫頁](docs/images/gallery.jpg) |
| **LoRA：我的選單** | **LoRA：所有檔案** |
| ![LoRA 頁的我的選單](docs/images/lora-menus.jpg) | ![LoRA 頁的所有檔案](docs/images/lora.jpg) |
| **參考** | **設定** |
| ![參考頁](docs/images/reference.jpg) | ![設定頁](docs/images/settings.jpg) |

畫面裡的圖都是用本程式畫的範例。

## 安裝

第一次照順序做五步。之後只要啟動 ComfyUI，再雙擊 `start.bat`。

### 1. 準備

| 項目 | 說明 |
|---|---|
| Windows、NVIDIA 顯示卡 | 建議用 RTX 系列。不是 RTX 的話，請用預設的 Screen-chanTV 模型，品質不要選「超大」 |
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) | 用新一點的版本，先確認它能正常啟動。開發時用 0.49.0 |
| [Python](https://www.python.org/downloads/) 3.11 以上 | 點大按鈕下面那行小字「Or get the standalone installer for Python 3.x」下載，安裝時勾選「Add python.exe to PATH」 |
| [Git](https://git-scm.com/downloads) | 下載節點包用 |

### 2. 安裝節點包（custom nodes）

| 節點包 | 需要嗎 | 用途 |
|---|---|---|
| [ComfyUI-DaSiWa-Nodes](https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes) | 必要 | 提示詞、LoRA、尺寸、放大、存檔 |
| [ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes) | 必要 | 模型的加速設定 |
| [ComfyUI-CivitAI-Manager-Plus](https://github.com/acer1204/ComfyUI-CivitAI-Manager-Plus) | 建議 | LoRA 的預覽圖、名稱和觸發詞。已經在用 [ComfyUI-Lora-Manager](https://github.com/willmiao/ComfyUI-Lora-Manager) 的話，不換也可以 |

節點包都放在 ComfyUI 的 `custom_nodes` 資料夾。打開命令提示字元，貼上這幾行。第一行的 `cd /d` 要保留，只把後面的路徑換成你自己的 `custom_nodes` 資料夾：

```bat
cd /d C:\ComfyUI_windows_portable\ComfyUI\custom_nodes
git clone https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes
git -C ComfyUI-DaSiWa-Nodes checkout e026e5cef850
git clone https://github.com/kijai/ComfyUI-KJNodes
git clone https://github.com/acer1204/ComfyUI-CivitAI-Manager-Plus
```

第三行會換到 0.4.35，也就是本程式測試過的版本；更新的版本沒有測試過。

接著安裝它們需要的套件。Windows 免安裝版（portable）在同一個視窗執行：

```bat
..\..\python_embeded\python.exe -m pip install nvidia-vfx --extra-index-url https://pypi.nvidia.com
..\..\python_embeded\python.exe -m pip install -r ComfyUI-DaSiWa-Nodes\requirements.txt
..\..\python_embeded\python.exe -m pip install -r ComfyUI-KJNodes\requirements.txt
```

第一行是 RTX 放大用的 NVIDIA 套件。先裝它，第二行才不會停在 `Cannot import 'wheel_stub.buildapi'` 這個錯誤。ComfyUI-CivitAI-Manager-Plus 在 Windows 不需要另外安裝套件。

其他安裝方式，把 `..\..\python_embeded\python.exe` 換成 ComfyUI 自己的 Python。

KJNodes 也可以改用 ComfyUI Manager 搜尋名稱安裝。裝完要重新啟動 ComfyUI。

### 3. 下載模型

**Anima 模型：選一個就能用，也可以都裝。** 放在 `models/diffusion_models/anima`；`models/checkpoints/anima` 也可以，兩邊都會讀。新裝的 ComfyUI 沒有 `anima` 資料夾，請自己建立；下面的 `text_encoders/anima` 和 `loras/Anima` 也一樣。

| 模型 | 檔案 | 作者建議的設定 |
|---|---|---|
| [Screen-chanTV Merge v2.0](https://civitai.red/models/2087823?modelVersionId=3338156)<br>**本程式的預設**（30 步、CFG 5） | `Screen-chanTV_merge_Anima-v2.0.safetensors`<br>4.2 GB | 步數 15–30 以上、CFG 3–7<br>`euler_ancestral`，或 `dpmpp_2m`＋`karras` |
| [DaSiWa Obsidian Archives v2](https://civitai.red/models/2627349?modelVersionId=3036240)<br>工作流作者的模型 | `DaSiWa-ANIMA-ObsidianArchives-v2_int8_row-wise_convrot_runtime.safetensors`<br>2.2 GB（頁面上選 int8） | 步數 40–50、CFG 4–6<br>`er_sde`＋`simple`，或 `euler`＋`linear_quadratic` |
| [WAI-ANIMA v1.0](https://civitai.red/models/2544636?modelVersionId=2983680) | `waiANIMA_v10Base10.safetensors`（Civitai 頁面上寫 `WAI-ANIMA1.safetensors`，是同一個檔案）<br>4.2 GB | 步數 20–30、CFG 4–5<br>`euler_ancestral`＋`normal` |

Civitai 可能會要求登入才能下載。

**三個模型共用的檔案：**

| 檔案 | 需要嗎 | 放在 | 大小 |
|---|---|---|---|
| [`qwen_3_06b_base.safetensors`](https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/text_encoders/qwen_3_06b_base.safetensors)（文字編碼器） | 必要 | `models/text_encoders/anima` | 1.2 GB |
| [`qwen_image_vae.safetensors`](https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/vae/qwen_image_vae.safetensors)（VAE） | 必要 | `models/vae` | 254 MB |
| [`2x-AnimeSharpV4_RCAN.safetensors`](https://huggingface.co/Kim2091/2x-AnimeSharpV4/blob/main/2x-AnimeSharpV4_RCAN.safetensors)（放大） | 建議。沒有就用 RTX 放大 | `models/upscale_models` | 31 MB |
| [`BAS5.safetensors`](https://civitai.red/models/2724509?modelVersionId=3480899)（動畫風 LoRA，Better Anime Screencap v5） | 選用。搭配 Screen-chanTV 的預設值 | `models/loras/Anima` | 139 MB |

全部放好的樣子：

```
ComfyUI
├─ custom_nodes
│  ├─ ComfyUI-DaSiWa-Nodes
│  ├─ ComfyUI-KJNodes
│  └─ ComfyUI-CivitAI-Manager-Plus
└─ models
   ├─ diffusion_models\anima   上面三個模型，至少一個（放 checkpoints\anima 也可以）
   ├─ text_encoders\anima      qwen_3_06b_base.safetensors
   ├─ vae                      qwen_image_vae.safetensors
   ├─ upscale_models           2x-AnimeSharpV4_RCAN.safetensors
   └─ loras\Anima              BAS5.safetensors 和其他 Anima 的 LoRA
```

- 子資料夾可以不同，程式會用檔名找，所以檔名請不要改。
- 剛下載的模型或 LoRA 沒有出現時，在選模型的視窗或「LoRA」頁按「重新整理」。
- 模型和 LoRA 只列出 Anima 的：先看 LoRA 管理外掛的「基礎模型」；沒有這項資料時，看資料夾或檔名有沒有「anima」。所以請放進名稱有 anima 的資料夾。
- 自己下載的 LoRA 沒有預覽圖和觸發詞時，按 ComfyUI 上方的「LoRA 管理」，再按「重新整理」，它會到 CivitAI 補齊。之後在本程式的「LoRA」頁也按一次「重新整理」。ComfyUI 在另一台電腦時，剛放進去的檔案可能要等半分鐘再按。
- 給「LoRA 管理」設了密碼的話，在執行本程式的電腦上，用 127.0.0.1 或 localhost 打開「設定」頁，在「LoRA 管理」那一格登入。沒登入就讀不到預覽圖和觸發詞，名稱和資料夾都沒有「anima」的檔案也不會列出。密碼不會存下來，只留下 90 天的登入。登入以後，打得開本程式的人都看得到這些預覽圖和觸發詞。
- 沒有 Screen-chanTV 時，預設改用工作流作者的設定：DaSiWa 模型、40 步、CFG 3.5、RTX 放大，不加 LoRA。只裝 WAI-ANIMA 的話，第一次要在「生成」頁最上面選一次模型。
- 表格裡的建議設定要自己填：到「設定」調好步數、CFG 和取樣器，按「記住這個模型的步數、CFG 和檔案」，之後選到這個模型就會自動套用。
- 換到沒有記住設定的模型時，步數和 CFG 通常不變。有兩種情況會改成工作流作者的 40 步、CFG 3.5：選的是 DaSiWa，或是從記住過設定的模型換過來。

### 4. 啟動

1. 啟動 ComfyUI。不用在裡面打開工作流，本程式會自己送出。
2. [下載本程式](https://github.com/acer1204/Anima-StoryBoard-WebUI/archive/refs/heads/main.zip)並解壓縮，雙擊 `start.bat`，瀏覽器會打開 `http://127.0.0.1:9991`。

第一次會先建立自己的 Python 環境（`.venv`），不會動到 ComfyUI 的。關掉黑色視窗就會停止。

第一次打開時照瀏覽器的語言顯示中文或英文，右上角可以切換，每個瀏覽器各自記住。

### 5. 設定 ComfyUI 的位址

**填的是網址，不是資料夾路徑。** 模型、LoRA 和存圖都由 ComfyUI 處理，本程式不需要知道它裝在哪裡。

![設定頁的 ComfyUI 連線](docs/images/connection.jpg)

1. 打開「設定」頁，最上面就是「ComfyUI 連線」。
2. 填上 ComfyUI 的網址，也就是平常用瀏覽器打開它的那一個：

   | ComfyUI | 通常是 |
   |---|---|
   | 免安裝版、手動安裝 | `http://127.0.0.1:8188` |
   | 桌面版（Comfy Desktop） | `http://127.0.0.1:8188`（舊的桌面版是 `http://127.0.0.1:8000`） |
   | 在另一台電腦 | `http://那台的 IP:8188`，那台啟動時要加 `--listen` |

   連不上或改過連接埠的話，看 ComfyUI 黑色視窗裡「To see the GUI go to:」後面的網址；桌面版要看它頁面上顯示的連接埠。
3. 按「測試」，看結果：

   | 看到 | 怎麼做 |
   |---|---|
   | 需要的節點包都有 | 可以了，按「保存」 |
   | 缺少節點包 | 照前面的「2. 安裝節點包」裝好，再重新啟動 ComfyUI |
   | 連不上 | 確認 ComfyUI 已經啟動，網址和連接埠沒有打錯 |

只需要做一次。位址存在本程式資料夾的 `config.json`，也可以自己寫，寫完重新啟動：

```json
{ "comfy_url": "http://127.0.0.1:8188" }
```

位址只能在執行本程式的那台電腦上改（用 `127.0.0.1` 或 `localhost` 打開），免得別人把它連到別的地方。

## 給其他裝置使用

**本程式沒有密碼。** 預設只有這台電腦能用。開放給其他裝置後，連得到的人都能看圖、生成和刪除，請只在信任的網路使用。

要開放的話，在 `config.json` 加上 `host` 和 `allowed_hosts`，再重新啟動：

```json
{
  "comfy_url": "http://127.0.0.1:8188",
  "host": "0.0.0.0",
  "allowed_hosts": ["192.168.1.20"]
}
```

`allowed_hosts` 填其他裝置在瀏覽器輸入的位址，也就是**這台電腦**的 IP 或網域，不用加 `http://` 和連接埠，方括號要保留。`comfy_url` 保留你原本的。

經過反向代理時只需要 `allowed_hosts`。反向代理要像 Caddy 那樣帶上 `X-Forwarded-For`；nginx 需要自己加。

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

`data/`：`sets.json` 是我的選單，`menu.json` 是 LoRA 的分類和設定，`presets.json` 是常用設定，`models.json` 是各模型記住的設定，`history.db` 是圖庫，`unsaved/` 是還沒存的圖，`references/` 是參考頁的圖，`login.json` 是「LoRA 管理」的登入（不是密碼，但可以用來登入，不要給別人）。這個資料夾不會進 git。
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
