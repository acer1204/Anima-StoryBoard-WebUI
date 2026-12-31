"""python -m unittest discover -s tests"""
import ast
import asyncio
import copy
import importlib.util
import json
import random
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from darkarts import builder, catalog, graph, picker, reader, settings, sorter  # noqa: E402
from darkarts.tags import Tags, written  # noqa: E402

ROOT = Path(__file__).parent.parent

GOLDEN = json.loads((graph.HERE / "golden.json").read_text(encoding="utf-8"))
NODE = Path(__file__).parents[3] / "ComfyUI/custom_nodes/ComfyUI-DaSiWa-Nodes/nodes/nodes_wildcard_preset_prompt_builder.py"


def plain(prompt):
    """Without the parts that differ on purpose: titles, the seed's history and the unused builder numbers."""
    out = {}
    for key, node in prompt.items():
        inputs = {k: v for k, v in node["inputs"].items() if k not in ("seed_control_state", "seed_value", "seed", "selection_state", "reroll")}
        for name in ("stack_data",):
            if name in inputs:
                inputs[name] = json.loads(inputs[name])
        out[key] = (node["class_type"], inputs)
    return out


def base(**changes):
    s = copy.deepcopy(graph.DEFAULTS)
    s.update(prompt="POS", negative="NEG", pass3=False, autosave=True)
    s.update(changes)
    return s


class SameAsComfyUI(unittest.TestCase):
    maxDiff = 3000

    def test_all_switches(self):
        for mask, want in GOLDEN["combos"].items():
            m = int(mask)
            s = base(**{k: bool(m >> i & 1) for i, k in enumerate(("pass1", "pass2", "pass3", "upmodel", "rtx", "attention"))})
            for node in ("144", "145"):
                want[node]["inputs"]["value"] = {"144": "POS", "145": "NEG"}[node]
            self.assertEqual(plain(graph.build(s, 5, "example.png")), plain(want), f"switches {m:06b}")

    def test_values(self):
        want = GOLDEN["values"]
        row = next(r for r in json.loads(want["873"]["inputs"]["stack_data"]) if r["lora"] != "None")
        s = base(i2i=True, from_image=True, swap=True, rtx_denoise=True, cfg=4.5, steps=33, refine=0.35, refine_scale=1.5,
                 i2i_strength=0.55, rtx_scale=1.5, scheduler="beta", sampler="euler",
                 loras=[{"lora": row["lora"], "on": True, "weight": row["str"], "passes": [False, True, False]}])
        got = graph.build(s, 5, "example.png")
        stack = lambda p: sorted(json.dumps(r, sort_keys=True) for r in json.loads(p["873"]["inputs"]["stack_data"]))
        self.assertEqual(stack(got), stack(want))   # the slot number makes no difference
        got["873"]["inputs"]["stack_data"] = want["873"]["inputs"]["stack_data"]
        want["144"]["inputs"]["value"], want["145"]["inputs"]["value"] = "POS", "NEG"
        self.assertEqual(plain(got), plain(want))

    def test_workflow_in_picture(self):
        s = base(steps=33, pass3=True, model="krea2\\x.safetensors", image="darkarts/a.png")
        w = graph.workflow(s, graph.build(s, 2**63 + 7, "darkarts/a.png"))
        nodes = {n["id"]: n for n in w["nodes"]}
        self.assertEqual(nodes[290]["widgets_values_named"]["value_1"], 33)
        self.assertEqual(nodes[290]["widgets_values"][3], 33)
        self.assertEqual(nodes[290]["widgets_values"][12], True)
        self.assertEqual(nodes[290]["widgets_values"][19], "krea2\\x.safetensors")
        self.assertEqual(nodes[144]["widgets_values"], ["POS"])
        self.assertEqual(nodes[884]["widgets_values"][0], 2**63 + 7)
        self.assertEqual(json.loads(nodes[884]["widgets_values"][1])["last_seed"], str(2**63 + 7))

    def test_checkpoints_folder(self):
        """Only the node that loads the model is another one, for the run as well as in the workflow inside the picture."""
        inner = lambda w: {n["id"]: n for g in w["definitions"]["subgraphs"] for n in g["nodes"]}
        for attention in (True, False):
            s = base(model="Anima\\x.safetensors", attention=attention)
            want, got = graph.build(s, 5, "a.png"), graph.build(s, 5, "a.png", True)
            old, new = graph.workflow(s, want), graph.workflow(s, got)
            node = got.pop("290:488")
            self.assertEqual((node["class_type"], node["inputs"]), ("CheckpointLoaderSimple", {"ckpt_name": "Anima\\x.safetensors"}))
            self.assertEqual(want.pop("290:488")["class_type"], "UNETLoader")
            self.assertEqual(got, want)
            a, b = inner(old), inner(new)
            self.assertEqual([i for i in a if a[i] != b[i]], [488])
            self.assertEqual((b[488]["type"], b[488]["widgets_values"], [i["name"] for i in b[488]["inputs"]]), ("CheckpointLoaderSimple", ["Anima\\x.safetensors"], ["ckpt_name"]))
            self.assertEqual((b[488]["inputs"][0]["link"], b[488]["outputs"][0]), (a[488]["inputs"][0]["link"], a[488]["outputs"][0]))
            self.assertEqual((new["nodes"], new["links"]), (old["nodes"], old["links"]))
            self.assertEqual(graph.workflow(s, graph.build(s, 5, "a.png")), old)       # nothing of it stays for the next picture


@unittest.skipUnless(NODE.exists(), "node pack not here")
class SameAsPromptBuilder(unittest.TestCase):
    def test_random_choices(self):
        spec = importlib.util.spec_from_file_location("node", NODE)
        node = importlib.util.module_from_spec(spec)
        sys.path = [p for p in sys.path if "custom_nodes" not in p]
        spec.loader.exec_module(node)
        library = node._load_library()
        keys = [f"{c}/{s['subject']}/{k}" for c, subs in library.items() for s in subs for k in ("wildcards", "presets")]
        rng = random.Random(4)
        for _ in range(300):
            state = {k: {"enabled": rng.random() < 0.8, "weight": rng.choice([1, 1, 0.8, 1.25, 2])} for k in rng.sample(keys, rng.randint(0, 40))}
            b = settings.builder({"style": rng.choice(["Booru", "Natural Language"]), "seed": rng.getrandbits(32), "reroll": rng.randint(0, 99),
                                  "budget": rng.choice([5, 40, 200, 10000]), "state": state})
            want = node.build_prompts(library, b["style"], b["seed"], b["reroll"], b["budget"], b["state"])
            got = builder.compose(library, b)
            self.assertEqual((got["positive"], got["negative"], got["positive_tokens"], got["negative_tokens"]), want)


class ReadBack(unittest.TestCase):
    def test_every_setting_comes_back(self):
        s = settings.clean({"prompt": "a", "negative": "b", "steps": 33, "cfg": 4.5, "pass3": True, "rtx": False, "upmodel": True, "swap": True,
                            "i2i": True, "i2i_strength": 0.55, "image": "darkarts/x.png", "seed": "123456789012345", "keep_steps": True,
                            "loras": [{"lora": "A\\b.safetensors", "weight": 0.7, "passes": [True, False, True]}],
                            "builder": {"state": {"Scene/Weather/wildcards": {"enabled": True, "weight": 1.1}}, "seed": 7, "reroll": 2, "fresh": False}}, Checks.OPTIONS)
        for checkpoint in (False, True):
            back = reader.loose(reader.from_prompt(graph.build(s, int(s["seed"]), s["image"], checkpoint)))
            for key in s:
                if key not in ("loras", "image_size", "seed_mode", "keep_steps", "autosave"):
                    self.assertEqual(back[key], s[key], key)
        self.assertEqual([(r["lora"], r["weight"], r["passes"]) for r in back["loras"]], [("A\\b.safetensors", 0.7, [True, False, True])])
        self.assertEqual(reader.loose(s) | {"seed_mode": 0}, s | {"seed_mode": 0})

    def test_all_combinations_are_recognised(self):
        for mask, want in GOLDEN["combos"].items():
            got = reader.from_prompt(want)
            self.assertEqual([got[k] for k in ("pass1", "pass2", "pass3", "upmodel", "rtx", "attention")], [bool(int(mask) >> i & 1) for i in range(6)])

    def test_strange_files(self):
        self.assertIsNone(reader.from_prompt({"3": {"class_type": "KSampler", "inputs": {}}}))
        s = reader.loose({"steps": "x", "cfg": 99, "loras": [5, {"lora": "a", "weight": "?"}], "builder": [], "seed": "-4", "model": {"a": 1}, "pass1": "yes"})
        self.assertEqual((s["steps"], s["cfg"], s["loras"], s["seed"], s["model"]), (40, 3.5, [], "0", graph.DEFAULTS["model"]))
        p = reader.from_parameters("a cat, (b:1.2)\nNegative prompt: ugly\nSteps: 28, Sampler: Euler a, CFG scale: 7, Seed: 42, Size: 512x512")
        self.assertEqual((p["prompt"], p["negative"], p["steps"], p["cfg"], p["seed"]), ("a cat, (b:1.2)", "ugly", "28", "7", "42"))


class Pins(unittest.TestCase):
    LIBRARY = {"Style": [{"subject": "S", "booru_wildcards": ["{a|b|c}", "tail {x|y}"], "nl_wildcards": ["{one a|one b|one c}", "with {xx|yy}"], "booru_presets": ["p"], "nl_presets": ["p"]}],
               "Negative Prompts": [{"subject": "N", "booru_wildcards": ["{m|n}"], "nl_wildcards": ["{m|n}"]}]}
    KEY = "Style/S/wildcards"

    def words(self, pins, **more):
        b = settings.builder({"state": {self.KEY: {"enabled": True, "weight": 1.2, "pins": pins}, "Style/S/presets": {"enabled": True}}, "budget": 1, "fresh": False, **more})
        return builder.compose(self.LIBRARY, b), b

    def test_fixed_word(self):
        for seed in range(20):
            out, b = self.words({"0": "b"}, seed=seed)
            free = builder.compose(self.LIBRARY, {**b, "state": {}})["picks"][self.KEY].split(", ")[1]
            self.assertEqual((out["positive_pinned"], out["positive"], out["pinned_keys"]), (f"(b, {free}:1.2)", "p", [self.KEY]))

    def test_style_change_and_unknown(self):
        self.assertEqual(self.words({"0": "c", "1": "x"}, style="Natural Language")[0]["positive_pinned"], "(one c, with xx:1.2)")
        out, _ = self.words({"0": "gone", "9": "a"})
        self.assertEqual((out["positive_pinned"], out["pinned_keys"]), ("", []))

    def test_cleaning(self):
        clean = settings.builder({"state": {self.KEY: {"pins": {"0": "a", "x": "b", "1": 5}}, "Style/S/presets": {"enabled": True, "pins": {"0": "a"}}}})["state"]
        self.assertEqual(clean, {self.KEY: {"enabled": False, "weight": 1.0, "pins": {"0": "a"}}, "Style/S/presets": {"enabled": True, "weight": 1.0}})


class OnlyAnima(unittest.TestCase):
    def test_lists(self):
        class Comfy:
            async def get(self, path, seconds=30):
                if path.startswith("/object_info/"):
                    names = {"UNETLoader": ("unet_name", ["krea2\\k.safetensors", "anima\\a.safetensors", "x\\animated.safetensors", "misc\\b.safetensors"]),
                             "CheckpointLoaderSimple": ("ckpt_name", ["anima\\a.safetensors", "Anima\\style\\fly.safetensors", "animagine-xl.safetensors", "misc\\b.safetensors", "misc\\d.safetensors", "sam3.safetensors"]),
                             "LoraLoader": ("lora_name", ["Anima\\l.safetensors", "MiniMax H3\\NSFW_ANIME.safetensors", "misc\\c.safetensors", "Anima\\wrong.safetensors", "link\\c.safetensors"]),
                             "CLIPLoader": ("clip_name", ["anima\\qwen_3_06b_base.safetensors", "qwen_3_8b.safetensors", "umt5.safetensors"]),
                             "VAELoader": ("vae_name", ["flux2-vae.safetensors", "qwen_image_vae.safetensors"])}
                    node = path.rsplit("/", 1)[-1]
                    key, files = names.get(node, ("none", []))
                    return {node: {"input": {"required": {key: [files]}}}}
                if path == "/api/lmp/config":
                    return {"access": "full", "has_password": False}
                self.asked = getattr(self, "asked", 0) + 1
                if self.asked < 4:      # it has just started and still reads the folders
                    return {"items": [], "page": 1, "pages": 1, "scanning": True}
                def card(folder, name, base, **more):
                    return {"id": name, "folder": folder, "file_name": name + ".safetensors", "name": name, "title": name, "base_model": base, "root_index": 0,
                            "trigger_words": [], "nsfw_level": 0, "preview": None} | more
                rows = {"checkpoints": [[card("misc", "d", "Anima", title="Dee", preview={"url": "models/d/preview?v=3", "type": "image"}), card("misc", "b", "Illustrious"), card("Anima/style", "fly", "Anima", title="Fly")]],
                        "diffusion_models": [[card("misc", "b", "Anima", preview={"url": "models/b/preview?v=2", "full_url": "models/b/preview?full=1&v=2", "type": "video"})]],
                        "loras": [[card("misc", "c", "Anima", title="Sea", trigger_words=[" waves, ", ""], nsfw_level=4, preview={"url": "models/c/preview?v=1", "full_url": "models/c/preview?full=1&v=1", "type": "image"}),
                                   card("misc", "c", "Krea 2", root_index=1)], [card("Anima", "wrong", "Krea 2")]]}[re.search(r"category=(\w+)", path)[1]]
                page = int(re.search(r"&page=(\d+)", path)[1])
                return {"items": rows[page - 1], "page": page, "pages": len(rows), "scanning": False}
        c = catalog.Catalog(Comfy())
        asyncio.run(c.load())
        self.assertEqual(c.manager, "ok")
        self.assertEqual(c.loras, [
            {"name": "Anima\\l.safetensors", "label": "l", "title": "l", "folder": "Anima", "base": "", "words": [], "preview": False, "adult": False},
            {"name": "misc\\c.safetensors", "label": "c", "title": "Sea", "folder": "misc", "base": "Anima", "words": ["waves"], "preview": True, "adult": True},
            {"name": "link\\c.safetensors", "label": "c", "title": "Sea", "folder": "link", "base": "Anima", "words": ["waves"], "preview": True, "adult": True}])
        self.assertEqual(c.previews, {"lmisc\\c.safetensors": "/api/lmp/models/c/preview?v=1", "llink\\c.safetensors": "/api/lmp/models/c/preview?v=1", "mmisc\\b.safetensors": "/api/lmp/models/b/preview?full=1&v=2",
                                      "mmisc\\d.safetensors": "/api/lmp/models/d/preview?v=3"})
        # both model folders; what is in both under the same name is listed once and loaded from diffusion_models
        self.assertEqual(c.options["model"], ["anima\\a.safetensors", "misc\\b.safetensors", "Anima\\style\\fly.safetensors", "misc\\d.safetensors"])
        self.assertEqual([m["name"] for m in c.models], c.options["model"])
        self.assertEqual([m["title"] for m in c.models], ["a", "b", "Fly", "Dee"])
        self.assertEqual([name in c.checkpoints for name in c.options["model"]], [False, False, True, True])
        self.assertNotIn("checkpoint", c.options)
        self.assertEqual(c.options["lora"], ["Anima\\l.safetensors", "misc\\c.safetensors", "link\\c.safetensors"])
        self.assertEqual((c.options["clip"], c.options["vae"]), (["anima\\qwen_3_06b_base.safetensors"], ["qwen_image_vae.safetensors"]))

    def test_without_manager(self):
        """The lists come from ComfyUI itself; LoRA Manager Plus only adds pictures and words."""
        from darkarts.comfy import ComfyError
        asked = []

        class Comfy:
            def __init__(self, answer, config):
                self.answer, self.config = answer, config

            async def get(self, path, seconds=30):
                if path.startswith("/object_info/"):
                    return {"LoraLoader": {"input": {"required": {"lora_name": [["Anima\\l.safetensors"]]}}}} if path.endswith("/LoraLoader") else {}
                if path.startswith("/api/lm/"):
                    raise ComfyError("", 404)
                if isinstance(self.answer, Exception):
                    raise self.answer
                if path == "/api/lmp/config":
                    return self.config
                return self.answer

            async def post(self, path, body, headers=None):
                asked.append((path, body, headers))
                raise ComfyError("", 404)
        busy = {"items": [], "pages": 1, "scanning": True}
        full = {"access": "full", "has_password": False}
        for answer, config, manager in ((ComfyError("", 404), None, "none"), ({}, {"access": "login"}, "login"), (ComfyError("", 401), full, "none"), ({}, {}, "none"), ([], [], "none"), (None, None, "none"),
                                        ({}, full, "none"), (busy, full, "busy")):
            c = catalog.Catalog(Comfy(answer, config))
            asyncio.run(c.rescan())
            asyncio.run(c.load(wait=.3))
            self.assertEqual((c.manager, [x["name"] for x in c.loras], c.previews), (manager, ["Anima\\l.safetensors"], {}), answer)
        self.assertEqual(asked[:3], [("/api/lmp/scan", {"category": k}, {"X-LMP": "1"}) for k in ("loras", "diffusion_models", "checkpoints")])

    def test_older_manager(self):
        """ComfyUI-Lora-Manager answers when LoRA Manager Plus is missing or locked."""
        from darkarts.comfy import ComfyError
        scans = []

        class Comfy:
            def __init__(self, plus, states=("complete",)):
                self.plus, self.states = plus, list(states)

            async def get(self, path, seconds=30):
                if path.startswith("/object_info/"):
                    return {"LoraLoader": {"input": {"required": {"lora_name": [["Anima\\l.safetensors", "misc\\c.safetensors", "Anima\\v1.safetensors"]]}}}} if path.endswith("/LoraLoader") else {}
                if path == "/api/lmp/config" and self.plus:
                    return {"access": self.plus}
                if path.startswith("/api/lmp/"):
                    raise ComfyError("", 401 if self.plus else 404)
                if path.startswith("/api/lm/init-status"):
                    return {"status": self.states.pop(0) if len(self.states) > 1 else self.states[0]}
                if self.states[0] != "complete" and "/list" in path:       # as the real one does while it reads the files
                    return {"items": [], "total_pages": 0}
                if path.endswith("/scan"):
                    scans.append(path)
                    return {}
                if path.startswith("/api/lm/checkpoints/list"):
                    return {"items": [], "total_pages": 0}
                page = int(re.search(r"/api/lm/loras/list\?page=(\d+)", path)[1])
                return {"total_pages": 2, "items": [
                    [{"file_path": "E:/models/loras/misc/c.safetensors", "folder": "misc", "file_name": "c", "model_name": "Sea", "base_model": "Anima", "preview_nsfw_level": 4,
                      "preview_url": "/api/lm/previews?path=c.png", "civitai": {"trainedWords": [" waves, ", ""]}}],
                    [{"file_path": "E:/models/loras/Anima/l.safetensors", "folder": "Anima", "file_name": "l", "model_name": "", "base_model": "Unknown", "preview_url": "", "civitai": None},
                     {"file_path": "E:/models/loras/Anima/v1.safetensors", "folder": "Anima", "file_name": "v1", "base_model": "Krea 2", "preview_url": "http://elsewhere/x.png"}]][page - 1]}

            async def post(self, path, body, headers=None):
                scans.append(path)
                raise ComfyError("", 403)
        for plus in ("", "login"):
            c = catalog.Catalog(Comfy(plus))
            asyncio.run(c.rescan())
            asyncio.run(c.load())
            self.assertEqual((c.manager, c.locked), ("old", bool(plus)))
            self.assertEqual(c.loras, [
                {"name": "Anima\\l.safetensors", "label": "l", "title": "l", "folder": "Anima", "base": "", "words": [], "preview": False, "adult": False},
                {"name": "misc\\c.safetensors", "label": "c", "title": "Sea", "folder": "misc", "base": "Anima", "words": ["waves"], "preview": True, "adult": True}])
            self.assertEqual(c.previews, {"lmisc\\c.safetensors": "/api/lm/previews?path=c.png"})
        self.assertEqual(scans, ["/api/lm/loras/scan", "/api/lm/checkpoints/scan"] * 2)
        # it still reads its files: waited for, or said so
        c = catalog.Catalog(Comfy("", ["initializing"] * 4 + ["complete"]))
        asyncio.run(c.load(wait=5))
        self.assertEqual((c.manager, len(c.loras)), ("old", 2))
        for state in ("initializing", "awaiting_first_scan"):
            c = catalog.Catalog(Comfy("", [state]))
            asyncio.run(c.load(wait=.3))
            self.assertEqual((c.manager, [x["name"] for x in c.loras]), ("busy", ["Anima\\l.safetensors", "Anima\\v1.safetensors"]))
            # its first scan writes files beside the models: never started from here
            scans.clear()
            asyncio.run(c.rescan())
            self.assertEqual(scans, [])
        # LoRA Manager Plus is in use but refuses to scan: the other one is left alone
        asyncio.run(catalog.Catalog(Comfy("read")).rescan())
        self.assertEqual(scans, ["/api/lmp/scan"] * 3)

    def test_busy_comfyui(self):
        """No answer is not the same as no manager: what is known stays, and it is asked again."""
        from darkarts.comfy import ComfyError
        card = {"folder": "misc", "file_name": "c.safetensors", "name": "c", "title": "Sea", "base_model": "Anima", "root_index": 0, "trigger_words": ["waves"],
                "nsfw_level": 0, "preview": {"url": "models/c/preview?v=1", "type": "image"}}

        class Comfy:
            fail = None        # (part of the path, status)
            access = "full"
            older = None       # state of ComfyUI-Lora-Manager
            asked = 0

            async def get(self, path, seconds=30):
                self.asked += path.startswith("/object_info/")
                if self.fail and self.fail[0] in path:
                    raise ComfyError("", self.fail[1])
                if path.endswith("/library"):
                    return {"categories": {"light": ["blue light"]}}
                if self.older and path.startswith("/api/lm/"):
                    return {"status": self.older} if "init-status" in path else {"items": [], "total_pages": 0}
                if path.startswith("/object_info/"):
                    return {"LoraLoader": {"input": {"required": {"lora_name": [["misc\\c.safetensors"]]}}}} if path.endswith("/LoraLoader") else {}
                if path == "/api/lmp/config":
                    return {"access": self.access, "has_password": True}
                if path.startswith("/api/lmp/models"):
                    return {"items": [card] if "category=loras" in path else [], "pages": 1, "scanning": False}
                raise ComfyError("", 404)
        comfy = Comfy()
        c = catalog.Catalog(comfy)

        def look():
            asyncio.run(c.load(force=True, wait=.3))
            return state()

        def state():
            return c.manager, sorted(c.due), c.protected, len(c.previews), [x["words"] for x in c.loras]
        fine = ("ok", [], True, 1, [["waves"]])
        self.assertEqual(look(), fine)
        for part in ("/api/lmp/", "/api/lmp/config", "/api/lmp/models"):
            for status in (0, 500, 503):
                comfy.fail = (part, status)
                self.assertEqual(look(), ("busy", ["manager"], True, 1, [["waves"]]), comfy.fail)
        # only what is missing is read again, and the pages hear of it only if something is new
        comfy.asked = 0
        before = c.shown()
        asyncio.run(c.catch_up())
        self.assertEqual((c.shown(), state()[1]), (before, ["manager"]))
        comfy.fail = None
        asyncio.run(c.catch_up())
        self.assertEqual((state(), comfy.asked), (fine, 0))
        self.assertNotEqual(c.shown(), before)
        comfy.fail = ("/object_info/", 0)       # not even the lists
        with self.assertRaises(ComfyError):
            look()
        self.assertEqual((sorted(c.due), len(c.loras)), (sorted(catalog.PARTS), 1))
        # the word lists only: they stay, and are asked for again
        comfy.fail = ("/library", 0)
        self.assertEqual((look(), c.library), (("ok", ["library"], *fine[2:]), {"light": ["blue light"]}))
        comfy.fail = None
        asyncio.run(c.catch_up())
        self.assertEqual(c.due, set())
        # locked, and the older manager is not ready for ever: nothing of what the locked one said is shown
        for older in ("awaiting_first_scan", "initializing"):
            self.assertEqual(look(), fine)
            comfy.access, comfy.older = "login", older
            self.assertEqual((look(), c.locked), (("busy", ["manager"], True, 0, []), True))
            comfy.access, comfy.older = "full", None
        # signed out while nothing answers: the same
        for part in ("/api/lmp/", "/"):
            comfy.fail = None
            self.assertEqual(look(), fine)
            comfy.fail = (part, 0)
            asyncio.run(c.ask_manager(forget=True))
            self.assertEqual(state(), ("busy", ["manager"], True, 0, []))
        comfy.fail = ("/api/lmp/", 404)         # it has been removed
        self.assertEqual(look(), ("none", [], False, 0, []))
        # busy from the start: nothing is known yet
        comfy.fail = ("/api/lmp/", 0)
        c = catalog.Catalog(comfy)
        self.assertEqual(look(), ("busy", ["manager"], False, 0, []))
        # asked for the manager before anything was read: everything is read
        comfy.fail = None
        c = catalog.Catalog(comfy)
        asyncio.run(c.ask_manager())
        self.assertEqual(state(), fine)
        # ComfyUI had no lists yet and the older manager waits for its first scan: the lists come anyway
        comfy.fail, comfy.older = ("/object_info/", 503), "awaiting_first_scan"
        c = catalog.Catalog(comfy)
        with self.assertRaises(ComfyError):
            look()
        comfy.fail = ("/api/lmp/", 404)
        asyncio.run(c.catch_up())
        self.assertEqual((sorted(c.due), len(c.options), c.manager), (["manager"], len(catalog.LISTS) - 1, "busy"))       # the two model folders are one list
        # LoRA Manager Plus is in trouble, the older one works: that one is used until Plus is there
        comfy.fail, comfy.older = ("/api/lmp/", 500), "complete"
        c = catalog.Catalog(comfy)
        self.assertEqual(look(), ("old", ["manager"], False, 0, []))
        comfy.fail = None
        asyncio.run(c.catch_up())
        self.assertEqual(state(), fine)


class Checks(unittest.TestCase):
    OPTIONS = {k: [graph.DEFAULTS[k]] for k in settings.NAMES} | {"lora": ["A\\b.safetensors"]}

    def test_defaults_pass(self):
        self.assertEqual(settings.clean({}, self.OPTIONS)["steps"], 40)

    def test_start(self):
        here = {"model": ["anima\\DaSiWa.safetensors", "x\\Screen-chanTV_merge_Anima-v2.0.safetensors"], "lora": ["b/BAS5.safetensors"]}
        author, start = settings.defaults(here)
        self.assertEqual((author["steps"], author["loras"], author["prompt"]), (40, [], ""))
        self.assertEqual((start["model"], start["steps"], start["cfg"], start["loras"][0]["lora"], start["loras"][0]["weight"], start["seed_mode"]),
                         (here["model"][1], 30, 5.0, "b/BAS5.safetensors", 0.6, "random"))
        self.assertEqual(settings.defaults({**here, "lora": ["other"]})[1]["loras"], [])
        self.assertEqual((start["upmodel"], start["rtx"], author["upmodel"], author["rtx"]), (True, False, False, True))
        start = settings.defaults({**here, "upmodel_name": ["other.pth"]})[1]      # without that file RTX does it
        self.assertEqual((start["upmodel"], start["rtx"]), (False, True))
        for some in ([], ["other.pth"]):       # nothing or something else installed: still ready to use
            offered = {**self.OPTIONS, "model": here["model"], "upmodel_name": some, "lora": []}
            s = settings.clean(settings.defaults(offered)[1], offered)
            self.assertEqual((s["upmodel"], s["rtx"], s["loras"], s["steps"]), (False, True, [], 30))
            with self.assertRaises(settings.Bad):
                settings.clean({**s, "upmodel": True}, offered)
        author, start = settings.defaults({**here, "model": here["model"][:1]})
        self.assertEqual(author, start)
        self.assertEqual(settings.defaults({})[1], {**graph.DEFAULTS, **graph.START})
        offered = {k: [graph.DEFAULTS[k]] for k in settings.NAMES} | {"model": [graph.START["model"]], "lora": [graph.START["loras"][0]["lora"]]}
        self.assertEqual(settings.clean(settings.defaults(offered)[1], offered)["loras"][0]["weight"], 0.6)
        self.assertEqual(graph.DEFAULTS["loras"], [])

    def test_moved_files(self):
        options = {**self.OPTIONS, "lora": ["Anima\\new\\x.safetensors"], "model": ["other\\" + graph.DEFAULTS["model"].split("\\")[-1]]}
        s = settings.clean({"loras": [{"lora": "Anima\\old\\X.safetensors"}]}, options)
        self.assertEqual((s["loras"][0]["lora"], s["model"]), (options["lora"][0], options["model"][0]))

    def test_refusals(self):
        for raw in ({"steps": 0}, {"cfg": "x"}, {"cfg": float("nan")}, {"model": "no"}, {"i2i": True}, {"pass1": False}, {"seed": "-1"},
                    {"prefix": "../x"}, {"prefix": "C:/x"}, {"loras": [{"lora": "gone"}]}, {"loras": [{"lora": "A\\b.safetensors", "weight": 9}]}):
            with self.assertRaises(settings.Bad, msg=str(raw)):
                settings.clean(raw, self.OPTIONS)

    def test_lora_passes(self):
        rows = [settings.lora_row({"lora": "a", "weight": 0.7, "passes": [True, False, True]}),
                settings.lora_row({"lora": "b", "weight": 1, "each": [1, 0.5, 0.2]}), settings.lora_row({"lora": "c", "on": False})]
        used = [[(r["lora"], r["str"]) for r in stack if r["lora"] != "None"] for stack in graph.lora_stacks(rows)]
        self.assertEqual(used, [[("a", 0.7), ("b", 1)], [("b", 0.5)], [("a", 0.7), ("b", 0.2)]])

    def test_menu_changes(self):
        m = {"groups": [], "items": []}
        m = settings.change_menu(m, {"do": "save", "item": {"lora": "a", "name": "A", "group": "G", "trigger": "x"}}, "1")
        m = settings.change_menu(m, {"do": "save", "item": {"lora": "b", "name": "B"}}, "2")   # from another page
        self.assertEqual(([i["name"] for i in m["items"]], m["groups"]), (["A", "B"], ["G"]))
        m = settings.change_menu(m, {"do": "rename group", "old": "G", "name": "H"}, "3")
        m = settings.change_menu(m, {"do": "save", "item": {**m["items"][0], "weight": 0.72}}, "4")
        self.assertEqual((m["groups"], m["items"][0]["group"], m["items"][0]["weight"], len(m["items"])), (["H"], "H", 0.72, 2))
        m = settings.change_menu(m, {"do": "remove group", "old": "H"}, "5")
        m = settings.change_menu(m, {"do": "remove", "id": "2"}, "6")
        self.assertEqual((m["groups"], [(i["name"], i["group"]) for i in m["items"]]), ([], [("A", "")]))

    def test_tags(self):
        with tempfile.TemporaryDirectory() as folder:
            more = Path(folder) / "tags.csv"
            more.write_text('long_hair,0,5000,"longhair"\nlong_sleeves,0,4000,\nblue_eyes,0,3000,\neyes_visible_through_hair,0,50,\nsome_artist,1,40,\nlink_(zelda),4,30,\n>_<,0,20,\nloli,0,900,\nbad_id,5,9000,\n', encoding="utf-8")
            none = Path(folder) / "none.csv"
            t = Tags(ROOT / "darkarts" / "tags_zh.csv", more, none)
            empty = Tags(ROOT / "darkarts" / "tags_zh.csv", none, none)
        texts = lambda q, tags=t: [r["text"] for r in tags.find(q)["rows"]]
        self.assertEqual((texts("long")[0], texts("longhair")[0]), ("very long hair", "long hair"))
        self.assertIn("blue eyes", texts("lue ey"))
        self.assertEqual((texts("@some"), texts("link_(z"), texts("link \\(z")), (["@some artist"], [r"link \(zelda\)"], [r"link \(zelda\)"]))
        self.assertEqual((texts(">_<"), "loli" in texts("loli"), texts("bad_id")), ([">_<"], False, []))
        self.assertEqual((texts("藍色的眼睛")[0], texts("微笑", empty)[0], texts("smil", empty)[0]), ("blue eyes", "smile", "smile"))
        self.assertEqual(texts("在雪地看著星空的狐狸")[:2], ["snow, starry sky, fox", "snow"])
        self.assertEqual(texts("白色長髮")[0], "white hair, long hair")
        self.assertEqual((t.find("1girl 藍眼")["used"], t.find("in the xq")["rows"]), (2, []))
        found = t.find("a girl with long ha")
        self.assertEqual((found["whole"], found["used"], found["rows"][0]["text"]), (False, 7, "long hair"))

    def test_two_sites(self):
        with tempfile.TemporaryDirectory() as folder:
            one, two = Path(folder) / "danbooru.csv", Path(folder) / "gelbooru.csv"
            one.write_text('shirow_x,1,900,\ntanlines,0,3000,\nsame,0,500,\nsweaty_arms,0,300,\nposing,0,900,\nnewsboy_cap,0,2000,cabbie_hat\nbig_a,0,1000,big_b\n', encoding="utf-8")
            two.write_text('shirou_x,1,1000,shirow_x\ntanline,0,4000,tanlines\nsame,0,600,\nsweat,0,90000,sweaty_arms\nbad_tag,0,1000,posing\ncabbie_hat,0,1900,\nnewsboy_cap,0,20,\nbig_a,0,900,\nbig_b,0,900,\n'
                           'only_here,0,99999,also_here\nrare_here,0,3,\ndead_here,6,9999,\nloli_here,0,9999,\n', encoding="utf-8")
            t = Tags(ROOT / "darkarts" / "tags_zh.csv", one, two)
        self.assertEqual(t.renamed, {"shirow_x": "shirou_x", "tanlines": "tanline", "newsboy_cap": "cabbie_hat"})       # not where Gelbooru only has something wider
        texts = lambda q: [r["text"] for r in t.find(q)["rows"]]
        self.assertEqual((texts("shirow x"), texts("newsboy"), texts("曬痕")[0]), (["@shirou x"], ["cabbie hat"], "tanline"))
        self.assertEqual((texts("only h"), t.find("only h")["rows"][0]["only"], texts("ly_here"), "only" in t.find("same")["rows"][0]), (["only here"], True, ["only here"], False))

    def test_picker(self):
        own = ROOT / "darkarts" / "tags_zh.csv"
        shelves = picker.shelves(ROOT / "darkarts" / "picker.csv", own, {"tanlines": "tanline"})
        items = [(s["name"], g["name"], i) for s in shelves for g in s["groups"] for i in g["items"]]
        words = [i["text"] for _, _, i in items] + [look[1] for _, _, i in items for look in i.get("looks", [])]
        self.assertEqual(len(words), len(set(words)))       # every word lies in one place only
        place = {i["text"]: (s, g) for s, g, i in items}
        self.assertEqual((place["shirt"][0], place["jeans"], place["sneakers"][1]), ("上衣", ("下身", "褲子"), "鞋子"))
        shirt = next(i for _, _, i in items if i["text"] == "shirt")
        self.assertIn(["白", "white shirt", "white"], shirt["looks"])
        self.assertNotIn("white shirt", place)
        self.assertIn("tanline", place)
        self.assertEqual([s["name"] for s in shelves if s.get("adult")], ["成人"])
        self.assertTrue(shelves[-1]["adult"])
        self.assertEqual((place["bra"], place["large breasts"][0], place["nude"][0]), (("整套服裝", "內衣褲"), "身體", "成人"))
        self.assertFalse([w for w in words if re.search(r"\b(loli|shota|child|baby|rape|forced|animal penis|bestiality)\b", w) and w != "baby animal"])

    def test_harmless_sentences(self):
        """A short Chinese name of an adult tag must not be found inside an ordinary sentence."""
        t, shelves = picker.load(ROOT / "darkarts", ROOT / "tagdata")
        adult = {i["text"] for g in shelves[-1]["groups"] for i in g["items"]}
        for q in ("女生用手做愛心", "從水中出現的女孩", "露出微笑的女孩", "城市上空的夜景", "雙手交叉站在路口", "拿著百合花", "雙腿交叉坐著", "十指交扣", "跨坐在機車上", "拿著綑綁的木柴", "掀起窗簾", "聖光照在教堂", "裙下短褲", "bl",
                  "女孩在午後入睡", "側躺後入睡的女孩", "帽子戴在正常位置", "女生開心做愛心", "站著做愛心的女孩", "女孩叫做愛麗絲", "在門口交談的兩個女生", "陽光從窗內射進來", "火山口爆發", "牛乳交給女孩", "三人行走在街上", "兩女一男在餐廳吃飯",
                  "坐在對面座位的女孩", "陽光射在臉上", "戴著小胸針的女孩", "側胸口袋", "女孩胸貼著牆", "旁邊有碼頭的海邊", "瀏海剛好遮住眼睛", "手指插入口袋", "女孩正在脫鞋", "吃蟹肉棒", "吹簫的古裝美女", "空調教室裡的學生", "浪潮吹拂的海邊", "冬天只穿外套的女孩"):
            found = {x for r in t.find(q)["rows"][:4] for x in r["text"].split(", ")}
            self.assertFalse(found & adult, q)
        first = lambda q: t.find(q)["rows"][0]["text"]
        self.assertEqual([first(q) for q in ("formal_clothes", "lifting own clothes", "holding clothes", "off-shoulder", "kunoichi", "女忍者", "pistol", "ninja", "忍者", "drinking", "handgun")],
                         ["formal", "lifted by self", "holding clothes", "off shoulder", "kunoichi", "kunoichi", "pistol", "ninja", "ninja", "drinking", "handgun"])
        words = [i["text"] for s in shelves for g in s["groups"] for i in g["items"]] + [look[1] for s in shelves for g in s["groups"] for i in g["items"] for look in i.get("looks", [])]
        self.assertEqual(len(words), len(set(words)))
        loose = {i["text"] for s in shelves for g in s["groups"] for i in g["items"] if i.get("loose")}
        self.assertFalse(set(words) - loose - {written(r[0], r[1]) for r in t.rows})
        self.assertEqual(t.find("戴著小胸針的女孩")["rows"][0]["text"], "brooch, 1girl")
        self.assertEqual([t.find(q)["rows"][0]["text"] for q in ("騎乘位", "三人行", "做愛", "裸體的女人")], ["cowgirl position", "threesome", "sex", "nude, 1girl"])

    def test_words_of_other_programs(self):
        """Civitai's JPGs hold UTF-16 with either byte first; its own generator writes JSON; ComfyUI pictures hold only the workflow."""
        import io
        from PIL import Image
        text = "1girl, 夜空\nNegative prompt: blurry\nSteps: 20, CFG scale: 5, Seed: 7"
        for kind in ("utf-16-be", "utf-16-le"):
            exif = Image.Exif()
            exif.get_ifd(0x8769)[0x9286] = b"UNICODE\0" + text.encode(kind)
            file = io.BytesIO()
            Image.new("RGB", (8, 8)).save(file, "JPEG", exif=exif)
            got = reader.read(file.getvalue())
            self.assertEqual((got["positive"], got["negative"], got["settings"]["steps"]), ("1girl, 夜空", "blurry", 20), kind)
        self.assertEqual(reader.unicode_text("微笑".encode("utf-8")), "微笑")
        inside = json.dumps({"prompt": "smile, night", "negativePrompt": "text", "steps": 30, "cfgScale": 6, "seed": 5})
        self.assertEqual(reader.from_parameters(json.dumps({"1": {"class_type": "x"}, "extraMetadata": inside}))["prompt"], "smile, night")
        nodes = {"1": {"inputs": {"positive": ["2", 0], "negative": ["3", 0], "model": ["9", 0]}}, "2": {"inputs": {"text": ["4", 0], "clip": ["9", 0]}}, "3": {"inputs": {"text": "bad hands"}},
                 "4": {"inputs": {"string_a": "a red car", "string_b": ["4", 0]}}, "9": {"inputs": {"text": "model.safetensors"}}}
        self.assertEqual((reader.from_nodes(nodes, "positive"), reader.from_nodes(nodes, "negative")), ("a red car", "bad hands"))
        for odd in ({}, {"1": None}, {"1": {"inputs": {"positive": [], "negative": []}}}, {"1": {"inputs": {"positive": ["1", 0], "negative": ["1", 0]}}}):
            self.assertEqual(reader.from_nodes(odd, "positive"), "")

    def test_all_words(self):
        here = ROOT / "darkarts"
        t, shelves = picker.load(here, ROOT / "tagdata")
        items = [(s["name"], g["name"], i) for s in shelves for g in s["groups"] for i in g["items"]]
        words = [i["text"] for _, _, i in items] + [look[1] for _, _, i in items for look in i.get("looks", [])]
        self.assertGreater(len(words), 33000)
        self.assertEqual(len(words), len(set(words)))
        self.assertTrue(all(i["zh"] and s and g for s, g, i in items))
        self.assertEqual([s["name"] for s in shelves][-2:], ["特定作品", "成人"])
        place = {i["text"]: (s, i) for s, _, i in items}
        self.assertEqual(place["cinematic lighting"], ("光線與特效", {"text": "cinematic lighting", "zh": "電影感光線", "also": "", "loose": True}))
        self.assertEqual((place["mooncake"][0], place["bowler hat"][0], place["kunoichi"][0]), ("道具", "帽子與配件", "人物"))
        hidden = (here / "hidden.txt").read_text(encoding="utf-8").split()
        self.assertFalse({n.replace("_", " ") for n in hidden} & {i["text"] for s, _, i in items if s != "成人"})
        known = {(s, g) for s, g, _ in items}
        self.assertFalse(set(picker.phrases(here / "phrases.txt")) - known)
        sort = sorter.Sorter(shelves, t, hidden)
        self.assertFalse([n for n in hidden if sort.one(n)["shelf"]])
        self.assertFalse([i["text"] for s, _, i in items if s != "成人" and not sort.one(i["text"])["shelf"]])

    def test_sorter(self):
        t, shelves = picker.load(ROOT / "darkarts", ROOT / "tagdata")
        s = sorter.Sorter(shelves, t)
        want = {"long hair": "頭髮", "Red_Eyes": "眼睛", "smile.": "表情", "white shirt": "上衣", "black fur-trimmed vest": "上衣", "from below": "鏡頭", "blue sky": "場景", "golden rim light": "光線與特效",
                "masterpiece": "畫質", "score_9": "畫質", "year 2025": "畫質", "hatsune miku": "角色與作品", "@somebody": "畫師", "maomao \\(kusuriya no hitorigoto\\)": "角色與作品",
                "She walks through a park with her dog": "其他", "clockwork thoughts": "其他", "nude": "", "loli": "", "a nude statue": ""}
        self.assertEqual({w: r["shelf"] for w, r in zip(want, s.sort(want))}, want)
        self.assertEqual(s.one("Red_Eyes")["text"], "red eyes")
        self.assertEqual(s.one(""), {"text": "", "zh": "", "shelf": "其他"})

    def test_english(self):
        """Every Chinese sentence and category of the server has its English in en.js."""
        english = json.loads((ROOT / "static/js/en.js").read_text(encoding="utf-8").removeprefix("export default ").rstrip().rstrip(";"))
        han = re.compile("[\u4e00-\u9fff]")
        found = set()
        for name in ("app", "comfy", "catalog", "graph", "settings"):
            tree = ast.parse((ROOT / f"darkarts/{name}.py").read_text(encoding="utf-8"))
            skip = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}       # what the functions say about themselves
            for node in ast.walk(tree):
                if isinstance(node, ast.JoinedStr):
                    skip |= {id(part) for part in node.values}
                    text = "".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values)
                elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
                    text = node.value
                else:
                    continue
                if han.search(text):
                    found.add(text)
        self.assertEqual(found, set(english["server"]))
        t, shelves = picker.load(ROOT / "darkarts", ROOT / "tagdata")
        names = {s["name"] for s in shelves} | {g["name"] for s in shelves for g in s["groups"]} | {n for n in sorter.Sorter(shelves, t).order if n}
        self.assertEqual(names, set(english["names"]))

    def test_sets(self):
        row = {"lora": "A\\b.safetensors", "name": "B", "weight": 0.8, "trigger": "b", "passes": [True, True, False]}
        sets = settings.change_sets([], {"do": "save", "item": {"name": " team ", "prompt": "sunset ", "loras": [row]}}, "1")
        self.assertEqual(sets, [{"id": "1", "name": "team", "prompt": "sunset", "loras": [row]}])
        sets = settings.change_sets(sets, {"do": "save", "item": {**sets[0], "name": "crew"}}, "2")
        sets = settings.change_sets(sets, {"do": "save", "item": {"name": "words", "prompt": "x"}}, "3")
        self.assertEqual([(s["id"], s["name"]) for s in sets], [("1", "crew"), ("3", "words")])
        self.assertEqual([s["id"] for s in settings.change_sets(sets, {"do": "remove", "id": "1"}, "4")], ["3"])
        for bad in ({"name": "", "prompt": "x"}, {"name": "empty"}, {"name": "n", "loras": [{**row, "weight": 9}]}):
            with self.assertRaises(settings.Bad):
                settings.change_sets(sets, {"do": "save", "item": bad}, "5")

    def test_references(self):
        import tempfile
        from darkarts.store import Store
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder))
            row = {"name": "a.png", "own": 0, "prompt": "", "file": "x.png", "width": 3, "height": 2}
            store.add_ref({**row, "id": "a", "created": 1})
            store.add_ref({**row, "id": "b", "created": 2, "own": 1, "prompt": "night_sky, 50% off", "name": "b.png"})
            self.assertTrue(store.describe_ref("a", "red dress"))
            self.assertFalse(store.describe_ref("b", "gone"))           # the words of the file stay
            self.assertFalse(store.describe_ref("c", "nobody"))
            ids = lambda q="", before=99: [r["id"] for r in store.refs(before, 40, q)]
            self.assertEqual((ids(), ids(before=2), ids("RED"), ids("h_s"), ids("50%"), ids("%"), ids("a.png")), (["b", "a"], ["a"], ["a"], [], ["b"], ["b"], ["a"]))
            store.touch_ref("a", 3)
            self.assertEqual(ids(), ["a", "b"])
            for name in ("x.png", "a_small.webp"):
                (Path(folder) / "references" / name).write_bytes(b"x")
            store.remove_ref("a")
            store.remove_ref("a")
            self.assertEqual((ids(), list((Path(folder) / "references").iterdir())), (["b"], []))
            store.db.close()

    def test_clear_row(self):
        import asyncio
        import tempfile
        from unittest import mock
        from darkarts.app import App
        from darkarts.store import Store
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder))
            job = {"status": "done", "settings": {}, "positive": "", "negative": ""}
            for n, (name, kept, more) in enumerate((("a", 0, {}), ("b", 1, {}), ("c", 1, {"origin": "all"}), ("d", 0, {}), ("e", 0, {"status": "running"}))):
                store.add({**job, "id": name, "created": n, "kept": kept, **more})
                for place in ("thumbs", "unsaved"):
                    (Path(folder) / place / f"{name}_0.webp").write_bytes(b"x")
            self.assertEqual([r["id"] for r in store.recent(9)], ["d", "b", "a"])
            self.assertEqual(store.clearable(), (["a", "d"], ["b"]))
            app = App.__new__(App)
            app.store, app.keeping, app.tell = store, asyncio.Lock(), mock.AsyncMock()
            ask = lambda *ids: asyncio.run(app.clear(mock.Mock(json=mock.AsyncMock(return_value={"ids": list(ids)}))))
            ask("a", "b", "c", "e")          # d was finished after the question
            self.assertEqual([r["id"] for r in store.recent(9)], ["d"])
            self.assertEqual([r["id"] for r in store.history(99, 9, "", True)], ["c", "b"])         # the gallery is as before
            self.assertEqual(sorted(p.name[0] for p in (Path(folder) / "unsaved").iterdir()), ["b", "c", "d", "e"])
            self.assertEqual(app.tell.call_args.kwargs, {"removed": ["a"], "hidden": ["b"]})
            with mock.patch.object(store, "remove", side_effect=PermissionError), mock.patch("asyncio.sleep", mock.AsyncMock()):
                self.assertIn(b'"left": 1', ask("d").body)
            self.assertTrue(store.get("d"))
            store.db.close()

    def test_small_pictures(self):
        import io
        import tempfile
        from PIL import Image, ImageOps
        from darkarts.app import App
        with tempfile.TemporaryDirectory() as folder:
            for size, small in (((1600, 900), (910, 512)), ((900, 1600), (288, 512)), ((9000, 500), (1536, 85)), ((100, 50), (100, 50))):
                data = io.BytesIO()
                Image.new("RGB", size).save(data, "PNG")
                self.assertEqual(App.small(data.getvalue(), Path(folder) / "a.webp"), size)
                with Image.open(Path(folder) / "a.webp") as im:
                    self.assertEqual(im.size, small)
            data = io.BytesIO()
            exif = Image.Exif()
            exif[274] = 6           # a photo that is stored lying on its side
            Image.new("RGB", (80, 40)).save(data, "JPEG", exif=exif)
            self.assertEqual(App.small(data.getvalue(), Path(folder) / "a.webp"), (40, 80))
            exif[305] = "abcdefgh"
            data = io.BytesIO()
            Image.new("RGB", (80, 40)).save(data, "JPEG", exif=exif)
            broken = data.getvalue().replace(b"\x01\x31\x00\x02", b"\x01\x1a\x00\x02").replace(b"\x31\x01\x02\x00", b"\x1a\x01\x02\x00")     # text where a number belongs
            self.assertNotEqual(broken, data.getvalue())
            with Image.open(io.BytesIO(broken)) as im, self.assertRaises(Exception):
                ImageOps.exif_transpose(im)
            self.assertIn(App.small(broken, Path(folder) / "a.webp"), ((80, 40), (40, 80)))
            self.assertEqual(len(list(Path(folder).iterdir())), 1)

    def test_card_is_full(self):
        import asyncio
        from unittest import mock
        from darkarts.app import App
        class Comfy:
            def __init__(self, free, running=()):
                self.free, self.running, self.asked = free, list(running), []
            async def get(self, path):
                return {"queue_running": self.running, "queue_pending": []} if path == "/queue" else {"devices": [{"vram_total": 24, "vram_free": self.free}]}
            async def post(self, path, body):
                self.asked.append(path)
        for comfy, stuck, asked in ((Comfy(1), True, ["/free"]), (Comfy(20), False, ["/free"]), (Comfy(1, ["job"]), False, [])):
            app = App.__new__(App)
            app.comfy = comfy
            with mock.patch("asyncio.sleep", mock.AsyncMock()):
                self.assertEqual((asyncio.run(app.stuck()), comfy.asked), (stuck, asked))

    def test_address(self):
        from darkarts.comfy import address
        for text, want in (("127.0.0.1:8188", "http://127.0.0.1:8188"), (" http://127.0.0.1:8188/ ", "http://127.0.0.1:8188"),
                           ("http://127.0.0.1:8188/#abc", "http://127.0.0.1:8188"), ("http://0.0.0.0:8188", "http://127.0.0.1:8188"),
                           ("127.0.0.1：8188", "http://127.0.0.1:8188"), ("https://Box.local/comfy/", "https://box.local/comfy"), ("[::1]:8188", "http://[::1]:8188")):
            self.assertEqual(address(text), want)
        for text in ("", None, "ftp://a", "http://", "a:b", "a:99999", "http://me:secret@a", "a b", "file:///c:/x", "http://a\\b", "這裡:8188"):
            with self.assertRaises(ValueError, msg=text):
                address(text)

    def test_routes(self):
        """Every request goes to ComfyUI's /api, only the websocket does not; the login only to LoRA Manager Plus."""
        import aiohttp
        from aiohttp import web
        from darkarts.comfy import Comfy, ComfyError
        seen, events = [], []

        async def handle(request):
            seen.append((request.method, request.path_qs, request.headers.get("Cookie")))
            if request.path.endswith("/ws"):
                ws = web.WebSocketResponse()
                await ws.prepare(request)
                await ws.send_json({"type": "status", "data": {"a": 1}})
                await ws.close()
                return ws
            if request.path.endswith("/prompt"):
                return web.json_response({"error": {"message": "no outputs"}}, status=400)
            return web.json_response({"system": {}, "name": "a.png"})

        async def run():
            app = web.Application()
            app.router.add_route("*", "/{path:.*}", handle)
            runner = web.AppRunner(app, shutdown_timeout=1)
            await runner.setup()
            site = web.TCPSite(runner, "127.0.0.1", 0)
            await site.start()
            url = f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
            told = asyncio.Event()

            async def on_event(kind, data):
                events.append((kind, data))
                if kind == "status":
                    told.set()
            for base_url, before, socket in ((url, "", "/ws"), (url + "/comfy", "/comfy", "/comfy/ws"), (url + "/api", "", "/api/ws")):       # the second one is behind a proxy
                seen.clear()
                comfy = Comfy(base_url, on_event)
                comfy.logins = {base_url: "lmp_session_1=t1"}
                await comfy.start()
                await comfy.probe(base_url)
                await comfy.get("/queue")
                await comfy.get("/object_info/LoraLoader", 10, base_url)
                await comfy.get("/dasiwa/wildcard-preset-prompt-builder/library")
                await comfy.get("/api/lm/init-status?page=loras")
                await comfy.get("/api/lmp/config")
                await comfy.get("/api/lmp/config", 10, base_url)       # an address that is only being tried
                await comfy.post("/interrupt", {"prompt_id": "x"})
                await comfy.post("/api/lmp/scan", {"category": "loras"}, {"X-LMP": "1"})
                with self.assertRaisesRegex(ComfyError, "no outputs"):       # ComfyUI's own reason is still shown
                    await comfy.post("/prompt", {})
                await comfy.upload(b"x", "a.png", "image/png")
                await comfy.fetch("/view", {"filename": "a.png", "type": "input"})
                await comfy.fetch("/api/lmp/models/c/preview?v=1")
                told.clear()
                task = asyncio.create_task(comfy.listen())
                await asyncio.wait_for(told.wait(), 5)
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                await comfy.close()
                login = "lmp_session_1=t1"
                self.assertEqual(seen[:-1], [(method, before + path, cookie) for method, path, cookie in (
                    ("GET", "/api/system_stats", None), ("GET", "/api/queue", None), ("GET", "/api/object_info/LoraLoader", None),
                    ("GET", "/api/dasiwa/wildcard-preset-prompt-builder/library", None), ("GET", "/api/lm/init-status?page=loras", None),
                    ("GET", "/api/lmp/config", login), ("GET", "/api/lmp/config", None), ("POST", "/api/interrupt", None), ("POST", "/api/lmp/scan", login),
                    ("POST", "/api/prompt", None), ("POST", "/api/upload/image", None), ("GET", "/api/view?filename=a.png&type=input", None),
                    ("GET", "/api/lmp/models/c/preview?v=1", login))])
                self.assertEqual(seen[-1], ("GET", f"{socket}?clientId={comfy.client_id}", None))
            await runner.cleanup()
        asyncio.run(run())
        self.assertIn(("status", {"a": 1}), events)

    def test_manager_login(self):
        """LoRA Manager Plus with a password: its cookie is kept, the password is not, and no other address gets either."""
        import aiohttp
        from aiohttp import web
        from darkarts.app import App
        seen = []

        def pretended(password):
            tokens, locked = set(), [True]

            async def handle(request):
                path = request.path
                seen.append((request.host, path, request.headers.get("Cookie")))
                if path == "/api/system_stats":
                    return web.json_response({"system": {}})
                if path == "/ws":
                    ws = web.WebSocketResponse()
                    await ws.prepare(request)
                    async for _ in ws:
                        pass
                    return ws
                if path == "/api/object_info/LoraLoader":
                    return web.json_response({"LoraLoader": {"input": {"required": {"lora_name": [["misc\\c.safetensors", "misc\\krea.safetensors"]]}}}})
                if not path.startswith("/api/lmp/"):
                    return web.json_response({}, status=200 if path.startswith("/api/object_info/") else 404)
                if path == "/api/lmp/access/login":
                    if (await request.json())["password"] != password or request.headers.get("X-LMP") != "1":
                        return web.json_response({"ok": False, "error": "wrong_password", "params": {}}, status=403)
                    answer = web.json_response({"ok": True})
                    tokens.add("t1")
                    answer.set_cookie("lmp_session_1", "t1", path="/", httponly=True, samesite="Strict")
                    return answer
                inside = not locked[0] or request.cookies.get("lmp_session_1") in tokens
                if path == "/api/lmp/config":
                    return web.json_response({"ok": True, "access": "full", "has_password": locked[0]} if inside else {"ok": True, "access": "login"})
                if not inside:
                    return web.json_response({"ok": False, "error": "login_needed"}, status=401)
                if path == "/api/lmp/access/logout":
                    tokens.clear()
                    return web.json_response({"ok": True})
                if path == "/api/lmp/scan":
                    return web.json_response({"ok": True})
                if path.endswith("/preview"):
                    return web.Response(body=b"picture", content_type="image/webp")
                items = [{"folder": "misc", "file_name": "c.safetensors", "name": "c", "title": "Sea", "base_model": "Anima", "root_index": 0, "trigger_words": ["waves"],
                          "nsfw_level": 0, "preview": {"url": "models/c/preview?v=1", "type": "image"}},
                         {"folder": "misc", "file_name": "krea.safetensors", "name": "krea", "title": "Other", "base_model": "Krea 2", "root_index": 0, "trigger_words": [],
                          "nsfw_level": 0, "preview": {"url": "models/krea/preview?v=1", "type": "image"}}] if request.query["category"] == "loras" else []
                return web.json_response({"items": items, "pages": 1, "scanning": False})
            app = web.Application()
            app.router.add_route("*", "/{path:.*}", handle)
            return app, tokens, locked

        async def run(folder):
            runners = []

            async def serve(app):
                runners.append(web.AppRunner(app, shutdown_timeout=1))
                await runners[-1].setup()
                site = web.TCPSite(runners[-1], "127.0.0.1", 0)
                await site.start()
                return f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
            (one, tokens, locked), (two, _, _) = pretended("secret word"), pretended("another")
            first, second = await serve(one), await serve(two)
            file = folder / "config.json"
            file.write_text("{}", encoding="utf-8")
            (folder / "data").mkdir()
            (folder / "data" / "login.json").write_text("null", encoding="utf-8")       # spoiled by hand
            config = {"comfy_url": first, "allowed_hosts": ["my.example"]}
            page = await serve(App(config, folder / "data", file).web())
            async with aiohttp.ClientSession() as web_page:
                async def ask(path, body=None, **headers):
                    async with web_page.request("GET" if body is None else "POST", page + path, json=body, headers=headers) as r:
                        return r.status, await r.json() if r.content_type == "application/json" else await r.read()

                async def state(**headers):
                    d = (await ask("/api/init", **headers))[1]
                    return d["manager"], d["signed"], [x["name"] for x in d["loras"]]
                picture = "/api/preview?kind=l&name=misc%5Cc.safetensors"
                self.assertEqual(await state(), ("login", False, []))
                outside = {"X-Forwarded-For": "203.0.113.9"}
                for body, headers, text in (({"password": "guess"}, {}, "密碼不對"), ({"password": "secret word"}, outside, "只能在執行"),
                                            ({"password": "secret word"}, {"Host": "my.example"}, "只能在執行"), ({"password": 5}, {}, "格式不對"), ({}, {}, "格式不對")):
                    status, answer = await ask("/api/manager", body, **headers)
                    self.assertGreaterEqual(status, 400)
                    self.assertIn(text, answer["error"])
                self.assertEqual((await state())[0], "login")
                self.assertEqual(await ask("/api/manager", {"password": "secret word"}), (200, {"manager": "ok", "locked": False, "signed": True}))
                self.assertEqual(await state(), ("ok", True, ["misc\\c.safetensors"]))
                self.assertEqual((await state(**outside))[1], False)
                self.assertEqual(await ask(picture), (200, b"picture"))
                self.assertEqual((await ask("/api/preview?kind=l&name=misc%5Ckrea.safetensors"))[0], 404)       # not in the list
                self.assertEqual(json.loads((folder / "data" / "login.json").read_text(encoding="utf-8")), {first: "lmp_session_1=t1"})
                for kept in folder.rglob("*"):
                    self.assertFalse(kept.is_file() and b"secret word" in kept.read_bytes(), kept)
                # a start later it is still signed in
                again = App(config, folder / "data", file)
                self.assertEqual(again.comfy.logins, {first: "lmp_session_1=t1"})
                again.store.db.close()
                # nothing of it goes to another address, and it is there again on the way back
                self.assertTrue((await ask("/api/connection", {"url": second, "anyway": True}))[1]["saved"])
                self.assertEqual((await state())[:2], ("login", False))
                self.assertTrue((await ask("/api/connection", {"url": first, "anyway": True}))[1]["saved"])
                self.assertEqual((await state())[:2], ("ok", True))
                self.assertFalse([s for s in seen if s[2] and (s[0] == second.removeprefix("http://") or not s[1].startswith("/api/lmp/"))])
                self.assertEqual({s[1] for s in seen if not s[1].startswith("/api/")}, {"/ws"})       # the short paths are deprecated
                # the login has ended
                async with web_page.ws_connect(page + "/ws") as ws:
                    while (await ws.receive_json(timeout=5))["type"] != "hello":
                        pass
                    tokens.clear()
                    self.assertEqual((await ask(picture))[0], 502)
                    while (await ws.receive_json(timeout=5))["type"] != "reload":       # open pages show it at once
                        pass
                self.assertEqual((await state())[:2], ("login", False))
                self.assertEqual((await ask("/api/manager", {"password": "secret word"}))[1]["manager"], "ok")
                # the password was taken away: nobody is signed in to anything
                locked[0] = False
                await ask("/api/refresh", {})
                self.assertEqual((await state())[:2], ("ok", False))
                locked[0] = True
                await ask("/api/refresh", {})
                self.assertEqual((await state())[:2], ("ok", True))
                self.assertEqual((await ask("/api/manager", {"password": ""}))[1], {"manager": "login", "locked": True, "signed": False})
                self.assertEqual((await state(), tokens), (("login", False, []), set()))
                self.assertFalse((folder / "data" / "login.bak").exists())
            for runner in reversed(runners):
                await runner.cleanup()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            asyncio.run(run(Path(folder)))

    def test_catches_up(self):
        """ComfyUI has just started and its manager does not answer yet: the pages get the pictures later, without anybody asking."""
        import aiohttp
        from aiohttp import web
        from darkarts.app import App
        ready, lists = [], []

        async def handle(request):
            path = request.path
            if path.startswith("/api/object_info/") and not lists:
                return web.Response(status=503)
            if path == "/ws":
                ws = web.WebSocketResponse()
                await ws.prepare(request)
                async for _ in ws:
                    pass
                return ws
            if path == "/api/object_info/LoraLoader":
                return web.json_response({"LoraLoader": {"input": {"required": {"lora_name": [["misc\\c.safetensors"]]}}}})
            if not path.startswith("/api/lmp/"):
                return web.json_response({}, status=200 if path.startswith("/api/object_info/") else 404)
            if not ready:
                return web.Response(status=503)
            if path == "/api/lmp/config":
                return web.json_response({"access": "full", "has_password": False})
            items = [{"folder": "misc", "file_name": "c.safetensors", "name": "c", "title": "Sea", "base_model": "Anima", "root_index": 0, "trigger_words": ["waves"],
                      "nsfw_level": 0, "preview": None}] if request.query["category"] == "loras" else []
            return web.json_response({"items": items, "pages": 1, "scanning": False})

        async def run(folder):
            comfy = web.Application()
            comfy.router.add_route("*", "/{path:.*}", handle)
            runners, urls = [], []

            async def serve(app):
                runners.append(web.AppRunner(app, shutdown_timeout=1))
                await runners[-1].setup()
                site = web.TCPSite(runners[-1], "127.0.0.1", 0)
                await site.start()
                return f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
            urls.append(await serve(comfy))
            page = await serve(App({"comfy_url": urls[0]}, folder / "data", folder / "config.json").web())
            async with aiohttp.ClientSession() as web_page:
                async def state():
                    async with web_page.get(page + "/api/init") as r:
                        d = await r.json()
                        return d["manager"], [x["title"] for x in d["loras"]]
                async def news(ws):
                    while (await ws.receive_json(timeout=15))["type"] != "reload":
                        pass
                self.assertEqual(await state(), ("", []))
                async with web_page.ws_connect(page + "/ws") as ws:
                    lists.append(True)
                    self.assertEqual(await state(), ("busy", []))       # another page asks first: this one hears of it, too
                    await news(ws)
                    ready.append(True)
                    while await state() != ("ok", ["Sea"]):
                        await news(ws)
            for runner in reversed(runners):
                await runner.cleanup()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            asyncio.run(run(Path(folder)))

    def test_connection(self):
        """Two ComfyUIs that are only pretended: which of them the page talks to can be changed while it runs."""
        import aiohttp
        from aiohttp import web
        from darkarts.app import App

        def pretended(name, packs=True, comfy=True):
            async def stats(_):
                return web.json_response({"system": {"comfyui_version": name}, "devices": [{"name": "cuda:0 Card : native"}]} if comfy else {"hello": 1})
            async def info(request):
                node = request.match_info["node"]
                return web.json_response({node: {"input": {"required": {"unet_name": [[f"anima\\{name}.safetensors"]]}}}} if packs or node not in catalog.NEEDED else {})
            async def socket(request):
                ws = web.WebSocketResponse()
                await ws.prepare(request)
                async for _ in ws:
                    pass
                return ws
            app = web.Application()
            app.add_routes([web.get("/api/system_stats", stats), web.get("/api/object_info/{node}", info), web.get("/ws", socket)])
            return app

        async def run(folder):
            runners = []
            async def serve(app):
                runners.append(web.AppRunner(app, shutdown_timeout=1))
                await runners[-1].setup()
                site = web.TCPSite(runners[-1], "127.0.0.1", 0)
                await site.start()
                return f"http://127.0.0.1:{site._server.sockets[0].getsockname()[1]}"
            async def until(check):
                for _ in range(100):
                    if check():
                        return
                    await asyncio.sleep(.05)
                self.fail("did not happen")
            one, two, bare, other = [await serve(a) for a in (pretended("one"), pretended("two"), pretended("bare", packs=False), pretended("no", comfy=False))]
            file = folder / "config.json"
            file.write_text(json.dumps({"allowed_hosts": ["my.example"], "comfy_url": ""}), encoding="utf-8")
            app = App({"comfy_url": "", "allowed_hosts": ["my.example"]}, folder / "data", file)
            page = await serve(app.web())
            async with aiohttp.ClientSession() as web_page:
                async def ask(path, body, **headers):
                    async with web_page.post(page + path, json=body, headers=headers) as r:
                        return r.status, await r.json()
                async def first(**headers):
                    async with web_page.get(page + "/api/init", headers=headers) as r:
                        return await r.json()
                start = await first()
                self.assertEqual(start["connection"], {"set": False, "own": True, "url": ""})
                self.assertIn("還沒設定", start["problem"])
                self.assertEqual((await ask("/api/generate", {"settings": {}}))[0], 502)
                # a test changes nothing
                for url, ok, word in ((one, True, "ComfyUI one，Card"), (bare, True, "ComfyUI-KJNodes"), (other, False, "不是 ComfyUI"), ("http://127.0.0.1:1", False, "連不到")):
                    status, answer = await ask("/api/connection/test", {"url": url})
                    self.assertEqual((status, answer["ok"]), (200, ok))
                    self.assertIn(word, answer["text"])
                self.assertEqual(app.comfy.url, "")
                self.assertEqual((await ask("/api/connection", {"url": "a b"}))[0], 400)
                # saved: used at once and written down, everything else in the file stays
                self.assertTrue((await ask("/api/connection", {"url": one + "/"}))[1]["saved"])
                await until(lambda: app.comfy.online and app.catalog.models)
                self.assertEqual(app.catalog.options["model"], ["anima\\one.safetensors"])
                self.assertEqual(json.loads(file.read_text(encoding="utf-8")), {"allowed_hosts": ["my.example"], "comfy_url": one})
                # one that does not answer is only saved after asking
                status, answer = await ask("/api/connection", {"url": other})
                self.assertEqual((answer["saved"], app.comfy.url), (False, one))
                # not while a picture is being made
                app.store.add({"id": "x", "created": 1, "settings": base(), "status": "queued", "kept": False, "positive": "", "negative": ""})
                app.live["x"] = app.fresh(app.store.get("x") | {"settings": base()})
                self.assertEqual((await ask("/api/connection", {"url": two}))[0], 400)
                self.assertEqual(app.comfy.url, one)
                app.live.clear()
                # through a proxy, or by another name: neither change nor see it, and only the saved one can be tested
                for headers in ({"X-Forwarded-For": "1.2.3.4"}, {"X-Forwarded-Proto": "https"}, {"Host": "my.example"}, {"Origin": "https://my.example"}):
                    status, answer = await ask("/api/connection", {"url": two, "anyway": True}, **headers)
                    self.assertEqual((status, app.comfy.url), (400, one), headers)
                    self.assertIn("ComfyUI one", (await ask("/api/connection/test", {"url": two}, **headers))[1]["text"])
                    self.assertEqual((await first(**headers))["connection"], {"set": True, "own": False, "url": ""})
                self.assertTrue((await ask("/api/connection", {"url": two}))[1]["saved"])
                await until(lambda: app.comfy.online and app.catalog.models)
                self.assertEqual(app.catalog.options["model"], ["anima\\two.safetensors"])
                # not while a picture is on its way there either
                app.sending = 1
                self.assertEqual((await ask("/api/connection", {"url": one}))[0], 400)
                app.sending = 0
                # an address where every path is some web page: the page still opens, so that it can be corrected
                async def anything(_):
                    return web.Response(text="<html>", content_type="text/html")
                page_only = web.Application()
                page_only.router.add_get("/{x:.*}", anything)
                self.assertTrue((await ask("/api/connection", {"url": await serve(page_only), "anyway": True}))[1]["saved"])
                self.assertIn("不是 ComfyUI", (await first())["problem"])
                # the other one is gone while it was drawing: the picture waits until a ComfyUI says how it ended
                self.assertTrue((await ask("/api/connection", {"url": "http://127.0.0.1:1", "anyway": True}))[1]["saved"])
                self.assertEqual((app.comfy.online, app.catalog.models), (False, []))
                app.live["x"] = app.fresh(app.store.get("x") | {"settings": base()})
                self.assertTrue((await ask("/api/connection", {"url": one}))[1]["saved"])
                self.assertEqual((list(app.live), app.store.get("x")["status"]), (["x"], "queued"))
                await until(lambda: app.comfy.online)
                file.write_text("{broken", encoding="utf-8")
                self.assertEqual((await ask("/api/connection", {"url": two}))[0], 400)
                self.assertEqual((app.comfy.url, file.read_text(encoding="utf-8")), (one, "{broken"))
            for runner in reversed(runners):
                await runner.cleanup()
            app.store.db.close()

        with tempfile.TemporaryDirectory() as folder:
            asyncio.run(run(Path(folder)))

    def test_presets(self):
        p = settings.change_presets([], {"name": "a", "settings": {"x": 1}})
        p = settings.change_presets(p, {"name": "b", "settings": {}})
        p = settings.change_presets(p, {"name": "a", "settings": {"x": 2}})
        self.assertEqual([(i["name"], i["settings"].get("x")) for i in p], [("a", 2), ("b", None)])
        self.assertEqual([i["name"] for i in settings.change_presets(p, {"do": "remove", "name": "a"})], ["b"])


if __name__ == "__main__":
    unittest.main()
