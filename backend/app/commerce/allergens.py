"""Canonical allergen mapping (including Hinglish and loose terms)."""

from collections.abc import Iterable

CANONICAL_ALLERGENS: tuple[str, ...] = (
    "dairy",
    "gluten",
    "soy",
    "peanut",
    "tree_nut",
    "egg",
    "shellfish",
)

# Maps lowercase words/phrases to one or more canonical allergen tags.
# Loose "nuts" maps conservatively to both peanut and tree_nut.
ALLERGEN_WORD_MAP: dict[str, tuple[str, ...]] = {
    "dairy": ("dairy",),
    "milk": ("dairy",),
    "paneer": ("dairy",),
    "cheese": ("dairy",),
    "doodh": ("dairy",),
    "butter": ("dairy",),
    "ghee": ("dairy",),
    "curd": ("dairy",),
    "dahi": ("dairy",),
    "cream": ("dairy",),
    "malai": ("dairy",),
    "gluten": ("gluten",),
    "wheat": ("gluten",),
    "maida": ("gluten",),
    "atta": ("gluten",),
    "roti": ("gluten",),
    "bread": ("gluten",),
    "soy": ("soy",),
    "soya": ("soy",),
    "soybean": ("soy",),
    "tofu": ("soy",),
    "peanut": ("peanut",),
    "peanuts": ("peanut",),
    "groundnut": ("peanut",),
    "groundnuts": ("peanut",),
    "moongfali": ("peanut",),
    "mungfali": ("peanut",),
    "tree_nut": ("tree_nut",),
    "tree nut": ("tree_nut",),
    "tree nuts": ("tree_nut",),
    "treenut": ("tree_nut",),
    "kaju": ("tree_nut",),
    "cashew": ("tree_nut",),
    "badam": ("tree_nut",),
    "almond": ("tree_nut",),
    "walnut": ("tree_nut",),
    "pistachio": ("tree_nut",),
    "pista": ("tree_nut",),
    "hazelnut": ("tree_nut",),
    "nut": ("peanut", "tree_nut"),
    "nuts": ("peanut", "tree_nut"),
    "egg": ("egg",),
    "eggs": ("egg",),
    "anda": ("egg",),
    "anday": ("egg",),
    "shellfish": ("shellfish",),
    "prawn": ("shellfish",),
    "prawns": ("shellfish",),
    "shrimp": ("shellfish",),
    "crab": ("shellfish",),
    "lobster": ("shellfish",),
    "jhinga": ("shellfish",),
}


def canonicalize_allergens(words: Iterable[str] | None) -> list[str]:
    """Convert raw/Hinglish/loose allergen terms into sorted canonical names."""
    if not words:
        return []
    result: set[str] = set()
    for raw in words:
        if not raw:
            continue
        key = raw.strip().lower().replace("-", " ")
        if key in ALLERGEN_WORD_MAP:
            result.update(ALLERGEN_WORD_MAP[key])
        elif key.replace(" ", "_") in ALLERGEN_WORD_MAP:
            result.update(ALLERGEN_WORD_MAP[key.replace(" ", "_")])
    return sorted(result)
