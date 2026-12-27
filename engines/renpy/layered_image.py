"""Resolve a pose-specific Ren'Py image, expression preset and partial overrides."""

PARTS = ("Body", "Eyes", "Eyebrow", "Mouth", "Hair", "Eyewear", "State")


def layered_dropdowns(mappings, presets):
    """Build dependent Excel lists from the same keys used at export time."""
    result = {}
    for key, tag in mappings["LayeredImage"].items():
        character, pose = key.rsplit("·", 1)
        prefix = f"LI_{character}_{pose}_"
        result.setdefault(f"LI_{character}_Posture", []).append(pose)
        if presets.get(tag):
            result[prefix + "Emotion"] = list(presets[tag])
        for spec, slot in mappings.get("LayeredSlot", {}).items():
            owner, attr = spec.split(" ", 1)
            field = slot.split(":", 1)[0]
            if owner == tag and field in PARTS:
                values = result.setdefault(prefix + field, [])
                values.append(attr)
                if field in ("Eyewear", "State"):
                    values.append("-" + attr)
    return result


def compose_layered_image(row, translator):
    """Keys in LayeredImage are `Character·Posture`; LayeredSlot maps `tag attr` to a group.

    A preset is a space-delimited list of existing attributes, keyed by image tag
    in variant_data. A missing part means no change, never a reset to defaults.
    """
    name = row["Character"]
    pose = row.get("Posture")
    key = f"{name}·{pose}" if pose else name
    tag = (translator.get_mapping("LayeredImage", key) if pose
           else translator.get_mapping("Character", name))
    if not tag:
        raise ValueError(f"未定义的立绘或身位: {key}")
    if any(row.get(k) for k in ("Variant", "Atr1", "Atr2", "Atr3")):
        raise ValueError(f"{key}: 层叠立绘请用 Emotion 或部件列，不能混入旧差分列")
    if row.get("SpriteCommand") == "hide":
        return tag

    def group_of(attr):
        group = translator.get_mapping("LayeredSlot", f"{tag} {attr.lstrip('-')}")
        if not group:
            raise ValueError(f"{key}: 未定义属性 {attr}")
        return group

    slots = {}
    preset = row.get("Emotion")
    if preset:
        attrs = translator.get_variant_mapping(tag, preset)
        if not attrs:
            raise ValueError(f"{key}: 未定义预设 {preset}")
        for attr in attrs.split():
            group = group_of(attr)
            if group in slots:
                raise ValueError(f"{key} / {preset}: 重复部件 {group}")
            slots[group] = attr

    for field in PARTS:
        values = str(row.get(field) or "").split()
        if field != "State" and len(values) > 1:
            raise ValueError(f"{key}: {field} 只能选择一个部件")
        seen = set()
        for attr in values:
            group = group_of(attr)
            # Independent state overlays (e.g. sweat + shadow) each have their own key.
            if group.split(":", 1)[0] != field or group in seen:
                raise ValueError(f"{key}: {field} 不接受 {attr}")
            slots[group] = attr
            seen.add(group)
    return " ".join([tag, *slots.values()])
