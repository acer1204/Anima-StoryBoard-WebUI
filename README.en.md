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

New here? Start with [Installation](#installation).

## Screenshots

| Words | Gallery |
|---|---|
| ![Words](docs/images/en/words.jpg) | ![Gallery](docs/images/en/gallery.jpg) |
| **LoRA: My sets** | **LoRA: All files** |
| ![LoRA, my sets](docs/images/en/lora-sets.jpg) | ![LoRA, all files](docs/images/en/lora.jpg) |
| **Reference** | **Settings** |
| ![Reference](docs/images/en/reference.jpg) | ![Settings](docs/images/en/settings.jpg) |

All pictures shown are examples made with this program.

## Installation

Do these five steps once. After that, just start ComfyUI and double-click `start.bat`.

### 1. Before you start

| Item | Notes |
|---|---|
| Windows, NVIDIA card | An RTX card is recommended. Without one, use the default model Screen-chanTV and do not choose the quality **Huge** |
| [ComfyUI](https://github.com/Comfy-Org/ComfyUI) | A recent version. Make sure it starts properly first. Developed with 0.49.0 |
| [Python](https://www.python.org/downloads/) 3.11 or newer | Use the small link below the big button, "Or get the standalone installer for Python 3.x", and tick "Add python.exe to PATH" during installation |
| [Git](https://git-scm.com/downloads) | For downloading the node packs |

### 2. Install the custom nodes

| Node pack | Needed? | Used for |
|---|---|---|
| [ComfyUI-DaSiWa-Nodes](https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes) | Required | Prompt, LoRAs, size, upscaling, saving |
| [ComfyUI-KJNodes](https://github.com/kijai/ComfyUI-KJNodes) | Required | Speed settings of the model |
| [ComfyUI-CivitAI-Manager-Plus](https://github.com/acer1204/ComfyUI-CivitAI-Manager-Plus) | Recommended | Preview pictures, names and trigger words of LoRAs. If you already use [ComfyUI-Lora-Manager](https://github.com/willmiao/ComfyUI-Lora-Manager), you can keep it instead |

They all go into the `custom_nodes` folder of ComfyUI. Open a command prompt and paste these lines. In the first one keep `cd /d` and replace only the path with your own `custom_nodes` folder:

```bat
cd /d C:\ComfyUI_windows_portable\ComfyUI\custom_nodes
git clone https://github.com/darksidewalker/ComfyUI-DaSiWa-Nodes
git -C ComfyUI-DaSiWa-Nodes checkout e026e5cef850
git clone https://github.com/kijai/ComfyUI-KJNodes
git clone https://github.com/acer1204/ComfyUI-CivitAI-Manager-Plus
```

The third line switches to 0.4.35, the version this program was tested with. Newer versions have not been tested.

Then install the packages they need. For the portable version of ComfyUI, in the same window:

```bat
..\..\python_embeded\python.exe -m pip install nvidia-vfx --extra-index-url https://pypi.nvidia.com
..\..\python_embeded\python.exe -m pip install -r ComfyUI-DaSiWa-Nodes\requirements.txt
..\..\python_embeded\python.exe -m pip install -r ComfyUI-KJNodes\requirements.txt
```

The first line is NVIDIA's package for RTX upscaling. Installing it first keeps the second line from stopping with the error `Cannot import 'wheel_stub.buildapi'`. On Windows, ComfyUI-CivitAI-Manager-Plus needs no extra packages.

For other installations, replace `..\..\python_embeded\python.exe` with the Python that ComfyUI uses.

KJNodes can also be installed by name with ComfyUI Manager. Restart ComfyUI afterwards.

### 3. Download the models

**Anima model: one is enough, or install them all.** Folder: `models/diffusion_models/anima`; `models/checkpoints/anima` works too, as both are read. A new ComfyUI has no `anima` folder, so create it yourself; the same goes for `text_encoders/anima` and `loras/Anima` below.

| Model | File | Settings recommended by its author |
|---|---|---|
| [Screen-chanTV Merge v2.0](https://civitai.red/models/2087823?modelVersionId=3338156)<br>**The default here** (30 steps, CFG 5) | `Screen-chanTV_merge_Anima-v2.0.safetensors`<br>4.2 GB | 15–30 steps or more, CFG 3–7<br>`euler_ancestral`, or `dpmpp_2m` + `karras` |
| [DaSiWa Obsidian Archives v2](https://civitai.red/models/2627349?modelVersionId=3036240)<br>By the author of the workflow | `DaSiWa-ANIMA-ObsidianArchives-v2_int8_row-wise_convrot_runtime.safetensors`<br>2.2 GB (choose int8 on the page) | 40–50 steps, CFG 4–6<br>`er_sde` + `simple`, or `euler` + `linear_quadratic` |
| [WAI-ANIMA v1.0](https://civitai.red/models/2544636?modelVersionId=2983680) | `waiANIMA_v10Base10.safetensors` (shown as `WAI-ANIMA1.safetensors` on Civitai; it is the same file)<br>4.2 GB | 20–30 steps, CFG 4–5<br>`euler_ancestral` + `normal` |

Civitai may ask you to sign in before downloading.

**Files shared by all three:**

| File | Needed? | Folder | Size |
|---|---|---|---|
| [`qwen_3_06b_base.safetensors`](https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/text_encoders/qwen_3_06b_base.safetensors) (text encoder) | Required | `models/text_encoders/anima` | 1.2 GB |
| [`qwen_image_vae.safetensors`](https://huggingface.co/circlestone-labs/Anima/blob/main/split_files/vae/qwen_image_vae.safetensors) (VAE) | Required | `models/vae` | 254 MB |
| [`2x-AnimeSharpV4_RCAN.safetensors`](https://huggingface.co/Kim2091/2x-AnimeSharpV4/blob/main/2x-AnimeSharpV4_RCAN.safetensors) (upscaler) | Recommended. RTX upscaling is used without it | `models/upscale_models` | 31 MB |
| [`BAS5.safetensors`](https://civitai.red/models/2724509?modelVersionId=3480899) (anime style LoRA, Better Anime Screencap v5) | Optional. Goes with the defaults for Screen-chanTV | `models/loras/Anima` | 139 MB |

What it looks like when everything is in place:

```
ComfyUI
├─ custom_nodes
│  ├─ ComfyUI-DaSiWa-Nodes
│  ├─ ComfyUI-KJNodes
│  └─ ComfyUI-CivitAI-Manager-Plus
└─ models
   ├─ diffusion_models\anima   at least one of the three models above (checkpoints\anima works, too)
   ├─ text_encoders\anima      qwen_3_06b_base.safetensors
   ├─ vae                      qwen_image_vae.safetensors
   ├─ upscale_models           2x-AnimeSharpV4_RCAN.safetensors
   └─ loras\Anima              BAS5.safetensors and your other Anima LoRAs
```

- Other subfolders work too, as files are found by name. So please do not rename them.
- If a model or LoRA you have just downloaded is not listed, press **Refresh** in the window for choosing a model or on the LoRA page.
- Only Anima models and LoRAs are listed: the base model shown by the LoRA manager decides; without one, the folder or file name must contain "anima". So please put your files in a folder with "anima" in its name.
- If a LoRA you downloaded yourself has no preview picture and no trigger words, press **LoRA Manager** at the top of ComfyUI and then **Refresh**: it fetches what is missing from CivitAI. Then press **Refresh** on the LoRA page of this program, too. If ComfyUI runs on another computer, a file you have just added may need half a minute before that works.
- If you give that LoRA Manager page a password, sign in once: on the computer that runs this program, open Settings as 127.0.0.1 or localhost and use the **LoRA Manager** box. Without that, preview pictures and trigger words cannot be read, and files without "anima" in their name or folder are not listed. The password is not kept, only a login for 90 days. Once signed in, everybody who can open this program sees those preview pictures and trigger words.
- Without Screen-chanTV, the defaults are those of the workflow author: DaSiWa model, 40 steps, CFG 3.5, RTX upscaling, no LoRA. If WAI-ANIMA is your only model, choose it once at the top of the Generate page.
- The recommended settings in the table are not filled in for you. Set steps, CFG and sampler under Settings and press **Remember steps, CFG and files for this model**; from then on they are applied whenever you choose that model.
- Choosing a model without remembered settings usually leaves steps and CFG as they are. They change to the workflow author's 40 steps and CFG 3.5 in two cases: the new model is DaSiWa, or the one before it had remembered settings.

### 4. Start

1. Start ComfyUI. There is no need to open the workflow in it; this program sends it by itself.
2. [Download this program](https://github.com/acer1204/Anima-StoryBoard-WebUI/archive/refs/heads/main.zip), unpack it and double-click `start.bat`. The browser opens `http://127.0.0.1:9991`.

The first start creates the program's own Python environment (`.venv`); ComfyUI's is not touched. Close the black window to stop the program.

The page starts in the language of your browser. The link at the top right changes it; every browser remembers its own choice.

### 5. Enter the address of ComfyUI

**It is a web address, not a folder.** ComfyUI takes care of models, LoRAs and saved pictures, so this program does not need to know where it is installed.

![ComfyUI connection on the Settings page](docs/images/en/connection.jpg)

1. Open the page **Settings**. **ComfyUI connection** is at the top.
2. Enter the address you normally open ComfyUI with in your browser:

   | ComfyUI | Usually |
   |---|---|
   | Portable or manual installation | `http://127.0.0.1:8188` |
   | Desktop version (Comfy Desktop) | `http://127.0.0.1:8188` (the old Desktop app: `http://127.0.0.1:8000`) |
   | On another computer | `http://its-IP-address:8188`; start it there with `--listen` |

   If that does not connect, or you changed the port, look for the address after "To see the GUI go to:" in the black window of ComfyUI. The Desktop version shows the port on its own page.
3. Press **Test** and look at the answer:

   | Answer | What to do |
   |---|---|
   | All needed node packs are there | Ready. Press **Save** |
   | Node packs are missing | Install them as described under "2. Install the custom nodes", then restart ComfyUI |
   | Cannot connect | Check that ComfyUI is running and that address and port are right |

You only need to do this once. The address is stored in `config.json` in the folder of this program. You can also write it there yourself and restart:

```json
{ "comfy_url": "http://127.0.0.1:8188" }
```

The address can only be changed on the computer that runs this program (opened as `127.0.0.1` or `localhost`), so that nobody else can point it somewhere else.

## Using it from other devices

**There is no password.** By default only this computer can open the page. If you let other devices in, everybody who can reach it can see pictures, generate and delete. Only do that on a network you trust.

To let them in, add `host` and `allowed_hosts` to `config.json` and restart:

```json
{
  "comfy_url": "http://127.0.0.1:8188",
  "host": "0.0.0.0",
  "allowed_hosts": ["192.168.1.20"]
}
```

`allowed_hosts` is what the other devices type into their browser: the IP address or domain name of **this computer**, without `http://` and port. Keep the square brackets, and keep your own `comfy_url`.

Behind a reverse proxy, only `allowed_hosts` is needed. The proxy must send `X-Forwarded-For`, as Caddy does; nginx needs it added by hand.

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

Everything is in `data/`, which is not part of git: `sets.json` (my sets), `menu.json` (LoRA categories and settings), `presets.json` (saved presets), `models.json` (settings remembered per model), `history.db` (gallery), `unsaved/` (pictures not kept yet), `references/` (pictures of the Reference page) and `login.json` (the login to LoRA Manager: not the password, but it opens the page, so do not pass it on).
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
