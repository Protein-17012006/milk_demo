"""Boxes shown without the model's name, so people answer what they see (spec
docs/superpowers/specs/2026-11-28-blind-flavour-labels-design.md).

A box named as a product that has look-alikes in the catalogue (another active, unmerged product of the same brand and
category) reaches the browser as a "?" box: no name, no Right, and the look-alikes to pick from. The pick comes back as
Wrong SKU with the product the person saw, and is stored in the shape every reader of the answers already knows: Right
when the pick is the model's own name, Wrong SKU otherwise, each marked "blind": True. Nothing here touches AWS.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True)
class LookAlikes:
    """Each known label's group of look-alikes (a product alone in its group included) and the product-name order of
    every known label; the brand of each label that has one."""

    groups: dict[str, tuple[str, ...]] = field(default_factory=dict)
    rank: dict[str, int] = field(default_factory=dict)
    brands: dict[str, str] = field(default_factory=dict)

    def hidden(self, label: str | None) -> bool:
        """Whether a box of this label is shown without its name: another product shares its group."""
        return label is not None and len(self.groups.get(label, ())) >= 2

    def choices(self, *labels: str | None) -> list[str]:
        """The labels of these labels' groups, each once, in product-name order; an unknown label adds nothing."""
        found = {other for label in labels if label in self.groups for other in self.groups[label]}
        return sorted(found, key=self.rank.__getitem__)


NONE = LookAlikes()  # nothing hidden: every box keeps its name


def look_alike_groups(masters: list[dict], defaults: Mapping[str, dict]) -> LookAlikes:
    """The groups of the catalogue: SKU master rows by model_alias, then the built-in table for the labels the master
    lacks (as the API's product names are found). A product no longer sold (is_active false) or merged into another is
    left out; a row without a brand stands alone. Groups are (brand, category)."""
    rows = {item["model_alias"]: item for item in masters if item.get("model_alias")}
    for label, entry in defaults.items():
        rows.setdefault(label, entry)
    kept = {
        label: item
        for label, item in rows.items()
        if item.get("is_active") is not False and not item.get("merged_into")
    }
    members: dict[tuple, list[str]] = {}
    for label, item in kept.items():
        key = (item["brand"], item.get("category")) if item.get("brand") else (None, label)
        members.setdefault(key, []).append(label)
    order = sorted(kept, key=lambda label: (str(kept[label].get("sku_id") or ""), label))
    rank = {label: i for i, label in enumerate(order)}
    groups = {label: tuple(sorted(group, key=rank.__getitem__)) for group in members.values() for label in group}
    brands = {label: item["brand"] for label, item in kept.items() if item.get("brand")}
    return LookAlikes(groups, rank, brands)


def missed_groups(look: LookAlikes) -> list[dict]:
    """The groups a missed can may be marked with when its flavour is not visible: every group of two or more products
    once, labels in product-name order, groups in the order of their first label."""
    distinct = {group for group in look.groups.values() if len(group) >= 2}
    return [
        {"look_alikes": list(group), "name": group_name(look, group)}
        for group in sorted(distinct, key=lambda group: look.rank[group[0]])
    ]


def group_name(look: LookAlikes, labels: Sequence[str]) -> str:
    """What a "flavour not visible" mark is called: the brand of the first label that has one."""
    brand = next((look.brands[label] for label in labels if label in look.brands), None)
    return f"{brand} — flavour not visible" if brand else "Flavour not visible"


def find_group(look: LookAlikes, labels: Sequence[str]) -> list[str] | None:
    """The current group of two or more products made of exactly these labels, in the group's order, or None."""
    wanted = set(labels)
    for group in look.groups.values():
        if len(group) >= 2 and set(group) == wanted:
            return list(group)
    return None


def serve_boxes(boxes: list[dict], look: LookAlikes) -> list[dict]:
    """The boxes as the labeller may see them (new dicts; the stored boxes are left as they are). A box whose name is
    hidden loses it and gets its look-alikes to pick from; a "?" box of a comparison frame gets the look-alikes of both
    releases' names. The keys saying who drew a box stay: compare.public_boxes drops them afterwards."""
    served = []
    for box in boxes:
        if box.get("needs_flavour"):
            choices = look.choices(box.get("live_sku"), box.get("cand_sku"))
            served.append({**box, "look_alikes": choices} if choices else dict(box))
        elif look.hidden(box.get("sku_id")):
            served.append({**box, "sku_id": None, "needs_flavour": True, "look_alikes": look.choices(box["sku_id"])})
        else:
            served.append(dict(box))
    return served


def serve_verdicts(boxes: list[dict], verdicts: list[dict], look: LookAlikes) -> list[dict]:
    """The saved answers as the labeller may see them. On a box whose name is hidden only an answer given without the
    name is shown again (an older one would tell the name), a Right as the flavour the person picked."""
    hidden = {b["box_id"]: b["sku_id"] for b in boxes if not b.get("needs_flavour") and look.hidden(b.get("sku_id"))}
    shown = []
    for verdict in verdicts:
        name = hidden.get(verdict.get("box_id"))
        if name is None:
            shown.append(verdict)
        elif not verdict.get("blind"):
            continue
        elif verdict.get("verdict") == "correct":
            shown.append({"box_id": verdict["box_id"], "verdict": "wrong_sku", "true_sku_id": name, "blind": True})
        else:
            shown.append(verdict)
    return shown


def normalise_answers(boxes: list[dict], verdicts: list[dict], look: LookAlikes) -> list[dict]:
    """The answers as they are stored. A Wrong SKU naming the model's own name is Right; an answer the browser gave on
    a box shown without a name (a "?" box or a hidden name) is marked "blind": True, unless it is a Right, which only a
    browser that saw the name can send."""
    by_id = {b["box_id"]: b for b in boxes}
    stored = []
    for verdict in verdicts:
        box = by_id.get(verdict.get("box_id"), {})
        name = box.get("sku_id")
        answer = dict(verdict)
        if verdict.get("verdict") == "wrong_sku" and name is not None and verdict.get("true_sku_id") == name:
            answer = {"box_id": verdict["box_id"], "verdict": "correct"}
        if verdict.get("verdict") != "correct" and (box.get("needs_flavour") or look.hidden(name)):
            answer["blind"] = True
        stored.append(answer)
    return stored
