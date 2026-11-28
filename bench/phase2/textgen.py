"""Deterministic, original synthetic text for the time-to-first-token prompts.

The text is plain operational notes about an imaginary depot. It has no
meaning beyond giving the model ordinary English to read; the prompts only
need a known, exact token length and no shared prefix with each other.
"""

import random

# Distinct opening words. Every fresh or cold prompt starts with a different one,
# so consecutive prompts share no content prefix beyond the chat template.
OPENERS = """Aspen Birch Cedar Dogwood Elm Fir Ginkgo Hazel Ironwood Juniper Kapok Larch Magnolia Nutmeg Oak
Pine Quince Rowan Spruce Tamarack Upas Viburnum Willow Yew Zelkova Acacia Banyan Cypress Date Ebony Fig
Guava Hemlock Ilex Jacaranda Kiwi Laurel Mango Neem Olive Pecan Redwood Sumac Teak Ulmus Walnut Alder
Baobab Catalpa Durian Eucalyptus Hickory Linden Mulberry Papaya Sassafras Tupelo Almond Beech Chestnut
Elder Hawthorn Lemon Maple Orange Peach Plum Poplar Sequoia Sycamore Lime Apricot Cherry Medlar Pear
Holly Cork Carob Myrtle Sorrel Tansy Thyme Basil Fennel Mint Sage Dill Clover Heather Ivy Moss Fern""".split()

CREWS = ["the early crew", "the night shift", "two drivers", "the loading team", "the yard staff", "a contractor",
         "the inventory clerk", "the maintenance tech", "the dock supervisor", "a temporary worker"]
VERBS = ["moved", "counted", "stacked", "inspected", "relabeled", "wrapped", "sorted", "unloaded", "weighed", "logged"]
GOODS = ["crates of ceramic tiles", "drums of cleaning fluid", "bundles of fence posts", "cartons of glass jars",
         "rolls of roofing felt", "sacks of potting soil", "boxes of door hinges", "spools of copper wire",
         "bales of cotton rags", "trays of seedlings", "cases of lamp oil", "coils of garden hose"]
PLACES = ["north dock", "cold room", "mezzanine", "east aisle", "returns cage", "staging area", "back lot",
          "packing bench", "loading bay", "upper rack"]
TIMES = ["before sunrise", "around noon", "late in the afternoon", "after the second delivery", "during the storm",
         "just before closing", "while the forklift was charging", "after the safety briefing"]
REMARKS = ["Nothing was damaged.", "One pallet was slightly crushed.", "The labels were hard to read.",
           "The count matched the manifest.", "A strap had snapped in transit.", "The floor was still wet.",
           "Someone left the side door open.", "The scanner battery ran low.", "Everything was dry.",
           "The supplier sent a revised invoice."]


def sentences(seed):
    rng = random.Random(seed)
    while True:
        n = rng.randint(2, 48)
        yield (f"{rng.choice(CREWS).capitalize()} {rng.choice(VERBS)} {n} {rng.choice(GOODS)} "
               f"from the {rng.choice(PLACES)} to the {rng.choice(PLACES)} {rng.choice(TIMES)}. {rng.choice(REMARKS)}")


def words(seed, n_words):
    out, gen = [], sentences(seed)
    while len(out) < n_words:
        out.extend(next(gen).split())
    return out[:n_words]


# Padding words that the Qwen2.5 tokenizer encodes as a single token after a space
# (checked by the fixture builder before use).
PAD_WORDS = ["the", "and", "then", "also", "more", "work", "day", "yard"]
