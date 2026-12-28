"""Resolve names and aliases against a saved LetsGal Studio project."""
import json
from pathlib import Path


def load(path):
    with path.open(encoding="utf-8-sig") as stream:
        return json.load(stream)


def catalog(items, label):
    by_id, by_name = {}, {}
    for item in items:
        key, name = item["id"], item["name"]
        if not key or key in by_id:
            raise ValueError(f"{label} ID 缺失或重复：{key}")
        by_id[key] = item
        by_name.setdefault(name, []).append(item)
    return by_id, by_name


class Resources:
    def __init__(self, root, translator=None):
        self.root = Path(root).resolve()
        self.translator = translator
        if not (self.root / "project.json").is_file() or not (self.root / "chapters").is_dir():
            raise ValueError(f"请将项目库目录 resources.project_root 指向 LetsGal 工程：{self.root}")
        self.project = load(self.root / "project.json")
        if not self.project.get("id"):
            raise ValueError("project.json 缺少工程 ID")
        self.entities = {}
        for key in ("characters", "scenes"):
            path = self.root / f"{key}.json"
            items = load(path)[key] if path.exists() else []
            self.entities[key] = catalog(items, key)
        manifest = self.root / "assets/.manifest.json"
        self.files = {}
        if manifest.exists():
            for hash_id, entry in load(manifest)["entries"].items():
                name = entry["path"].replace("\\", "/")
                if name in self.files:
                    raise ValueError(f"资源清单路径重复：{name}")
                self.files[name] = hash_id
        self.paths = {v: k for k, v in self.files.items()}

    def mapped(self, key, value):
        if self.translator and self.translator.has_mapping(key, value):
            return self.translator.translate(key, value)
        return value

    def entity(self, key, value):
        group = "scenes" if key in ("Background", "Event") else "characters"
        by_id, by_name = self.entities[group]
        mapped = self.mapped(key, value)
        if key == "Name" and mapped == value and value not in by_name:
            mapped = self.mapped("Character", value)
        if mapped in by_id:
            return by_id[mapped]
        candidates = by_name.get(mapped, [])
        if len(candidates) != 1:
            raise ValueError(f"{key}={value} → {mapped}：工程中匹配到 {len(candidates)} 个对象，请核对映射")
        return candidates[0]

    def expression(self, actor, value):
        if not value:
            return ""
        lookup = getattr(self.translator, "get_variant_mapping", None)
        variant = (lookup(actor["name"], value) if lookup else None) or self.mapped("Variant", value)
        if sum(item["name"] == variant for item in actor.get("expressions", [])) != 1:
            raise ValueError(f"{actor['name']} 的表情不存在或重名：{variant}")
        return variant

    def audio(self, key, value):
        value = self.mapped(key, value)
        path = self.paths.get(value, value).replace("\\", "/").removeprefix("assets/")
        category = {"Music": "bgm", "Ambience": "se", "Sound": "se", "Voice": "voice"}[key]
        if path not in self.files or not path.startswith(category + "/"):
            raise ValueError(f"{key}={value} 未在工程 {category} 资源清单登记")
        target = (self.root / "assets" / path).resolve()
        if not target.is_relative_to(self.root / "assets" / category) or not target.is_file():
            raise ValueError(f"资源文件缺失或路径无效：{path}")
        return path, self.files[path]

    def candidates(self):
        for key, group in (("Character", "characters"), ("Name", "characters"),
                           ("Background", "scenes"), ("Event", "scenes")):
            for identity, item in self.entities[group][0].items():
                yield key, item["name"], identity, ""
        for actor in self.entities["characters"][0].values():
            for expression in actor.get("expressions", []):
                yield "Variant", expression["name"], expression["name"], actor["name"]
        for path, identity in sorted(self.files.items()):
            for key in {"bgm": ("Music",), "se": ("Ambience", "Sound"), "voice": ("Voice",)}.get(
                    path.partition("/")[0], ()):
                yield key, path, identity, path
