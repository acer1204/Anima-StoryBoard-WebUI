# 工作流

這個資料夾的檔案都來自 **DaSiWa DarkArts C-TI2I-33**，作者是 Darksidewalker，採用 [GPL-3.0](LICENSE)，不屬於本專案的 MIT 授權。

- 原始檔：<https://github.com/darksidewalker/dasiwa-comfyui-workflows/tree/main/C-TI2I>
- 作者的 Civitai 頁面：<https://civitai.com/models/2650426>

| 檔案 | 內容 |
|---|---|
| `DaSiWa DarkArts C-TI2I-33.json` | 工作流本身，可以直接拖進 ComfyUI |
| `template_api.json` | 開關全開時，ComfyUI 送出的內容。網頁用它組成每次的生成 |
| `golden.json` | 64 種開關組合送出的內容，測試用 |

2026-12-26 的修改：模型、文字編碼器和 VAE 的檔案位置改成本專案使用的資料夾，並用新版 ComfyUI 重新存檔；`template_api.json` 和 `golden.json` 由它產生。
