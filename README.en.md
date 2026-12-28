# Anima StoryBoard

[繁體中文](README.md)｜**English**

A simple web page for the ComfyUI workflow "DaSiWa DarkArts C-TI2I-33", made for drawing with Anima models. The page is available in English and Traditional Chinese. Switch at the top right at any time.

![Generate](docs/images/en/generate.jpg)

- **Prompt as tags**: one box per tag. Click x to remove it, double-click to edit it, or switch to plain text.
- **Only what you need every time** is on the Generate page: prompt, LoRAs, aspect ratio, quality and reference picture. Everything else is under Settings.
- **Word picker**: tags sorted by body part and use. Pick as many as you like; clothes and accessories can also get a colour. The adult category is collapsed at first, and the browser remembers when you open it.
- **Reference**: drop in somebody else's picture, read the prompt stored in the file, see it sorted into the same categories, and take over only the parts you want, such as scenery, pose or lighting.
- **Tag suggestions while typing**. Arrow keys to choose, Enter to add. About 36,000 tags, which can also be found by their Chinese names.
- **My sets**: save several LoRAs with their weights and prompt as one set, and load them all with one click.
- **Gallery**: you decide which pictures to keep. Loading a picture only brings back what is on the Generate page (prompt, LoRAs, model, aspect ratio, seed); your settings are never changed.
- All 64 combinations of the workflow's switches were compared with what ComfyUI itself sends.

## Screenshots

| Words | Gallery |
|---|---|
| ![Words](docs/images/en/words.jpg) | ![Gallery](docs/images/en/gallery.jpg) |
| **LoRA: My sets** | **LoRA: All files** |
| ![LoRA, my sets](docs/images/en/lora-sets.jpg) | ![LoRA, all files](docs/images/en/lora.jpg) |
| **Reference** | **Settings** |
| ![Reference](docs/images/en/reference.jpg) | ![Settings](docs/images/en/settings.jpg) |

All pictures shown are examples made with this program.

## Requirements

| Item | Notes |
|---|---|
| Windows, NVIDIA RTX card | Needed if you choose RTX upscaling |
| Python 3.11 or newer | Tick "Add python.exe to PATH" during installation |
| A recent ComfyUI | Make sure it starts properly first |
| [ComfyUI-DaSiWa-Nodes](https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes) | Required. Developed with 0.4.35 |
| [ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes) | Required |
| [ComfyUI LoRA Manager](https://github.com/willmiao/ComfyUI-Lora-Manager) | Optional. Provides preview pictures and trigger words |

### Model files

| File | Folder in ComfyUI | Source |
|---|---|---|
| An Anima model | `models/diffusion_models/anima` | Default: [Screen-chanTV Merge](https://civitai.com/models/2087823). The workflow author's own: [DaSiWa Anima](https://civitai.com/models/2627349) |
| `qwen_3_06b_base.safetensors` | `models/text_encoders/anima` | [circlestone-labs/Anima](https://huggingface.co/circlestone-labs/Anima) |
| `qwen_image_vae.safetensors` | `models/vae` | [circlestone-labs/Anima](https://huggingface.co/circlestone-labs/Anima) |
| `2x-AnimeSharpV4_RCAN.safetensors` (default upscaler; RTX is used without it) | `models/upscale_models` | [Kim2091/2x-AnimeSharpV4](https://huggingface.co/Kim2091/2x-AnimeSharpV4) |
| BAS5 (optional, the default anime style LoRA) | `models/loras/Anima` | [Better Anime Screencap](https://civitai.com/models/2724509) |

Other folders work too, as files are found by name. Only Anima files are listed: LoRA Manager's label decides; without a label, the folder or file name must contain "anima". So please put your files in a folder with "anima" in its name.

Without Screen-chanTV, the defaults switch to the workflow author's model and values. Without BAS5, no LoRA is added.

## Getting started

1. Start ComfyUI.
2. Double-click `start.bat`. The browser opens `http://127.0.0.1:9991`. The first start creates the program's own Python environment (`.venv`); ComfyUI's is not touched.
3. Open the page **Settings**. In the first box, **ComfyUI connection**, enter the address of ComfyUI (usually `http://127.0.0.1:8188`), press **Test**, then **Save**. You only need to do this once.

The page starts in the language of your browser. The link at the top right changes it; every browser remembers its own choice.

The address is stored as `comfy_url` in `config.json`, which is not part of git. If ComfyUI runs on another computer, start it there with `--listen`.

Close the black window to stop the program.

**There is no password.** By default only this computer can open the page. If you let other devices in, everybody who can reach it can see pictures, generate and delete. Only do that on a network you trust.

To let them in, add `host` (`0.0.0.0`) and `allowed_hosts` (the IP address or domain name the other devices use) to `config.json`, following `config.example.json`, and restart. Behind a reverse proxy, only `allowed_hosts` is needed.

The ComfyUI address can only be changed on the computer that runs this program (opened as `127.0.0.1` or `localhost`), not from other devices or through a reverse proxy, so that nobody else can point it somewhere else. The proxy must send `X-Forwarded-For`, as Caddy does; nginx needs it added by hand.

## The six pages

| Page | What it does |
|---|---|
| Generate | Prompt, LoRAs, aspect ratio, quality, reference picture. The row below the picture shows the latest ones; **Clear this row** clears it and deletes those not kept in the gallery |
| Words | Sorted tags. Click to add one to the prompt, click again to remove it |
| LoRA | **My sets** holds combinations of LoRAs, weights and prompt; **All files** lists everything installed, and you can sort it into categories |
| Gallery | Kept and imported pictures: load, draw again, or refine further. Pictures you did not keep are under **Not saved**, the latest 100 |
| Reference | Reads the prompt inside a picture file and lists it by category; click to add. It only reads text in the file and never guesses from the picture. Pictures stay on the server, under **Stored**. Adult words and words about minors are not listed |
| Settings | ComfyUI connection, steps, CFG, sampler, refining, upscaling, model files, file format, saved presets |

## Where your data is

Everything is in `data/`, which is not part of git: `sets.json` (my sets), `menu.json` (LoRA categories and settings), `presets.json` (saved presets), `models.json` (settings remembered per model), `history.db` (gallery), `unsaved/` (pictures not kept yet) and `references/` (pictures of the Reference page).
Pictures you keep are stored by ComfyUI in its own folder `output/image/<date>/`.

## Where the tags come from

`tagdata/` holds unmodified tag lists made by others; sources and licences are in its [notes](tagdata/README.md) (Chinese): Gelbooru (2025-09-09) and Danbooru (2025-09-01). These dates were chosen because Anima's anime data ends in September 2025.

- Where the two sites differ, Gelbooru's spelling is used, as [Anima's authors recommend](https://huggingface.co/circlestone-labs/Anima). Danbooru's spelling is also found and converted. Pairs missing from both lists are in `darkarts/pairs.csv`.
- Tags that only exist on Gelbooru come last and are marked.
- Tags with fewer than 20 pictures are not listed, nor are tags such as `loli` and `shota`.
- The Chinese names (`darkarts/tags_zh.csv`) and the picker's categories (`darkarts/picker.csv`) were made for this project. You can edit them and restart.
- `darkarts/more.csv` holds about 31,000 rarer tags, translated and sorted by AI, so it may contain mistakes. `darkarts/phrases.txt` holds ordinary descriptions, not tags; their effect is less reliable.
- `darkarts/hidden.txt` lists the words that the Reference page only counts and does not show. They are not in the picker either, but suggestions while typing still find them.

A listed tag is no guarantee that the model can draw it. Tags with more pictures are usually more reliable.

## Tests

```
.venv\Scripts\python -m unittest discover -s tests
node --test tests/words.test.mjs tests/picture.test.mjs tests/language.test.mjs
```

## Licence

This program is under the [MIT licence](LICENSE).

**The folder `workflow/` is not covered by MIT**: the workflow is by [Darksidewalker](https://github.com/darksidewalker/dasiwa-comfyui-workflows) and under [GPL-3.0](workflow/LICENSE); see its [notes](workflow/README.md) (Chinese).

**The folder `tagdata/` is not covered by MIT either**: these are tag lists made by others; see its [notes](tagdata/README.md) (Chinese).

Node packs, models and LoRAs are not part of this project. Please follow their own licences.
