# 標籤表（原版，未修改）

這裡的 CSV 都是別人整理的，原封不動放進來，沒有改過內容。**不在本專案的 MIT 授權範圍內。**

| 檔案 | 內容 | 出處 | 授權 |
|---|---|---|---|
| `gelbooru-09-09-2025.csv` | Gelbooru 的標籤、類型、圖片數、別名，2025-09-09，約 108 萬個 | Hugging Face：[HDiffusion/gelbooru-tags](https://huggingface.co/datasets/HDiffusion/gelbooru-tags)。作者說明資料取自 [deepghs/gelbooru_full](https://huggingface.co/datasets/deepghs/gelbooru_full) | 來源頁沒有標示授權 |
| `danbooru_2025-09-01_pt20-ia-dd.csv` | Danbooru 的標籤、類型、圖片數、別名，2025-09-01，約 18 萬個（20 張圖以上） | GitHub：[DraconicDragon/dbr-e621-lists-archive](https://github.com/DraconicDragon/dbr-e621-lists-archive/tree/main/tag-lists/danbooru) | [Unlicense](https://github.com/DraconicDragon/dbr-e621-lists-archive/blob/main/LICENSE) |

標籤本身由 [Gelbooru](https://gelbooru.com) 和 [Danbooru](https://danbooru.donmai.us) 的使用者建立。如果你是資料的作者，希望移除或更改標示，請開 issue。

選這兩個日期，是因為 Anima 的動漫資料收到 2025 年 9 月（[官方說明](https://huggingface.co/circlestone-labs/Anima)）。更新的表裡，有些角色已經改名，模型不一定認得。

## 確認是原版

```
SHA-256
5dc186b95b5fec523125a3982a14440cfcdf96df4c2a1aaf3d3403cdd5829e09  danbooru_2025-09-01_pt20-ia-dd.csv
5a6f0edce6f381c423f9ec46261f1082fbe758dea4b35bfbc1b6bf74a8d61c1f  gelbooru-09-09-2025.csv
```
