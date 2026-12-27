"""Build an offline review or check returned opinions against its exact inputs."""
import base64
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from ..common.cli import Parser
from ..common.artifacts import output_path
from ..common.io import fingerprint, read_json

SCHEMA = "vn-review/1"
STATES = ("未审", "采纳", "保留原版", "需修改")
HERE = Path(__file__).resolve().parent


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(obj, key, where):
    v = obj.get(key)
    require(isinstance(v, str) and v.strip(), f"{where}: 缺少 {key}")
    return v


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).replace("<", "\\u003c")


def prepare(path):
    plan = read_json(path)
    text(plan, "title", path)
    text(plan, "basis", path)
    root = path.parent
    sources = {}
    for label, name in plan.pop("sources", {}).items():
        require(isinstance(name, str) and name, f"无效来源: {label}")
        sources[label] = fingerprint(root / name)
    catalog = plan.pop("images", {})
    media, hashes = {}, {}

    def image(ref, actor=None):
        require(ref in catalog, f"缺少图片记录: {ref}")
        item = catalog[ref]
        if actor:
            require(item.get("actor") == actor, f"{ref} 不属于 {actor}")
        if ref in media:
            return
        src = root / text(item, "file", ref)
        raw = src.read_bytes()
        mime = next((m for sig, m in [(b"\x89PNG\r\n\x1a\n", "png"), (b"\xff\xd8\xff", "jpeg"),
                                      (b"RIFF", "webp")] if raw.startswith(sig)), None)
        require(mime and (mime != "webp" or raw[8:12] == b"WEBP"), f"图片格式不符: {ref}")
        key = sha256(raw).hexdigest()
        hashes[key] = "data:image/" + mime + ";base64," + base64.b64encode(raw).decode("ascii")
        media[ref] = dict(label=text(item, "label", ref), note=item.get("note", ""), blob=key)

    index, stats, scenes = {}, {}, set()
    for scene in plan["scenes"]:
        sid = text(scene, "id", "场次")
        require(sid not in scenes, f"场次 ID 重复: {sid}")
        scenes.add(sid)
        for k in ("title", "group", "source", "note"):
            text(scene, k, sid)
        summary = stats.setdefault(scene["group"], Counter())
        summary["场次"] += 1
        for item in scene.get("items", []):
            ident = text(item, "id", sid)
            require(ident not in index, f"建议 ID 重复: {ident}")
            for k in ("at", "kind", "why", "before", "after"):
                text(item, k, ident)
            if item["kind"] == "差分":
                text(item, "actor", ident)
                require(item.get("quote") or item.get("context"), f"{ident}: 缺少正文或上下文")
            if "pair" in item:
                pair = item["pair"]
                require(isinstance(pair, list) and len(pair) == 2 and any(pair), f"{ident}: 图片需左右成对")
                for ref in pair:
                    if ref is not None:
                        image(ref, item["actor"] if item["kind"] == "差分" else None)
            if item["kind"] == "差分" and not all(item.get("pair") or [None]):
                require(item.get("gap"), f"{ident}: 未指定完整原图，请标明缺图原因")
            index[ident] = (scene, item)
            summary[item["kind"]] += 1
    require(scenes, "没有场次")
    plan.update(schema=SCHEMA, states=STATES, stats=stats, media=media, fingerprints=sources)
    plan["revision"] = sha256(encode(plan).encode()).hexdigest()
    return plan, hashes, index


def reconcile(plan, index, feedback):
    require(feedback.get("schema") == SCHEMA and feedback.get("revision") == plan["revision"],
            "意见不属于此审阅版本，或来源文件、图片、方案已有变化，请先重新对齐。")
    results, seen = [], set()
    for entry in feedback["decisions"]:
        ident = entry["id"]
        require(ident in index and ident not in seen, f"未知或重复的意见: {ident}")
        seen.add(ident)
        scene, item = index[ident]
        state, comment = entry["state"], entry["comment"]
        require(state in STATES and isinstance(comment, str), f"{ident}: 无效状态或备注")
        require(state != "需修改" or comment.strip(), f"{ident}: 需修改但未说明原因")
        results.append(dict(scene=scene["source"], proposal=item, state=state, comment=comment))
    require(len(seen) == len(index), "缺少意见条目，请导出完整文件")
    return dict(revision=plan["revision"], title=plan["title"],
                counts=Counter(x["state"] for x in results), review=results)


def main(argv=None):
    parser = Parser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--output", type=Path, help="新的 HTML；与 --check 一起使用生成核对 JSON")
    parser.add_argument("--check", type=Path, metavar="FEEDBACK")
    args = parser.parse_args(argv)
    try:
        plan, blobs, index = prepare(args.plan)
        if args.check:
            report = reconcile(plan, index, read_json(args.check))
            content = json.dumps(report, ensure_ascii=False, indent=2)
            summary = report["counts"]
        else:
            template = (HERE / "review.html").read_text(encoding="utf8")
            content = template.replace("/*REVIEW_DATA*/", encode(dict(plan=plan, blobs=blobs)), 1)
            summary = plan["stats"]
        path = output_path(args.output, "review", ".json" if args.check else ".html")
        with path.open("x", encoding="utf8") as f:
            f.write(content)
        print(encode(dict(output=str(path), revision=plan["revision"], items=len(index), summary=summary)))
    except (OSError, KeyError, ValueError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
