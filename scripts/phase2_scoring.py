"""Scoring rules for inventory-extraction-v1 (frozen with the workload; standard library only).

The rules are documented in workloads/inventory-extraction-v1/README.md. Summary:

1. Allowed output normalization, and nothing else: strip surrounding whitespace;
   if the reply is wrapped in one Markdown code fence (``` or ```json), remove the fence.
   No searching for a JSON object inside other text.
2. valid_json: the remaining text parses with json.loads as a JSON object.
3. schema_valid: exactly the keys item, quantity, action; item is null or a nonempty
   string; quantity is null or a non-negative integer (not a float, string or boolean);
   action is null or one of order, cancel, return, check.
4. Fields are scored only for schema-valid records. A record that is not schema-valid
   (including malformed, truncated or failed requests) scores every field wrong, and
   stays in every denominator.
5. item matches if both are null, or if the normalized prediction equals the normalized
   gold item or one of its listed alternatives. Item normalization: case-fold, collapse
   whitespace, strip, drop one leading article (a, an, the), drop trailing . , ; :
   characters, and drop a final "s" from the last word (a plural fold applied to both sides).
6. quantity and action match by exact equality (null equals null).
7. Invented values (schema-valid records only), counted per field:
   - invented: the prediction is non-null where the answer key says null;
   - ungrounded: a non-null item that does not occur in the message (after the item
     normalization above, so a plural of a word in the message is still grounded), or a non-null quantity that does not occur in the message as digits or as a
     number word. Ungrounded values are reported separately; a value can be both.
"""

import json
import re

ACTIONS = {"order", "cancel", "return", "check"}
KEYS = {"item", "quantity", "action"}
NUMBER_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
NUMBER_WORDS.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
                     "ninety": 90, "hundred": 100})
FENCE = re.compile(r"^```[A-Za-z0-9_-]*[ \t]*\n(.*?)\n?```$", re.S)


def strip_output(raw):
    if raw is None:
        return None
    s = raw.strip()
    m = FENCE.match(s)
    return m.group(1).strip() if m else s


def parse(raw):
    s = strip_output(raw)
    if s is None:
        return False, None
    try:
        obj = json.loads(s)
    except (ValueError, RecursionError):
        return False, None
    return isinstance(obj, dict), obj if isinstance(obj, dict) else None


def schema_valid(obj):
    if not isinstance(obj, dict) or set(obj) != KEYS:
        return False
    it, q, ac = obj["item"], obj["quantity"], obj["action"]
    if not (it is None or (isinstance(it, str) and it.strip() != "")):
        return False
    if not (q is None or (isinstance(q, int) and not isinstance(q, bool) and q >= 0)):
        return False
    return ac is None or ac in ACTIONS


def _base(s):
    s = re.sub(r"\s+", " ", s.casefold()).strip()
    s = re.sub(r"^(a|an|the) ", "", s)
    return s.rstrip(".,;:").strip()


def norm_item(s):
    s = _base(s)
    return s[:-1] if s.endswith("s") and len(s) > 1 else s


def item_match(pred, gold, accept):
    if pred is None or gold is None:
        return pred is None and gold is None
    return norm_item(pred) in {norm_item(x) for x in [gold] + list(accept)}


def numbers_in(message):
    m = message.casefold()
    found = {int(x) for x in re.findall(r"\d+", m)}
    found |= {v for w, v in NUMBER_WORDS.items() if re.search(rf"\b{w}\b", m)}
    return found


def score_case(raw, gold, message):
    """Score one reply against its answer-key row. raw is the model's text (None for a failed request)."""
    vj, obj = parse(raw)
    sv = vj and schema_valid(obj)
    out = {"valid_json": vj, "schema_valid": sv, "item_ok": False, "quantity_ok": False, "action_ok": False,
           "exact": False, "invented": [], "ungrounded": [], "pred": obj if sv else None}
    if not sv:
        return out
    out["item_ok"] = item_match(obj["item"], gold["item"], gold.get("item_accept", []))
    out["quantity_ok"] = obj["quantity"] == gold["quantity"]
    out["action_ok"] = obj["action"] == gold["action"]
    out["exact"] = out["item_ok"] and out["quantity_ok"] and out["action_ok"]
    for f in ("item", "quantity", "action"):
        if obj[f] is not None and gold[f] is None:
            out["invented"].append(f)
    if obj["item"] is not None and norm_item(obj["item"]) not in re.sub(r"\s+", " ", message.casefold()):
        out["ungrounded"].append("item")
    if obj["quantity"] is not None and obj["quantity"] not in numbers_in(message):
        out["ungrounded"].append("quantity")
    return out


def self_test():
    g = {"item": "printer paper", "item_accept": ["boxes of printer paper"], "quantity": 12, "action": "order"}
    m = "Please order 12 boxes of printer paper."
    assert score_case('{"item": "Printer Paper", "quantity": 12, "action": "order"}', g, m)["exact"]
    assert score_case('```json\n{"item": "boxes of printer paper", "quantity": 12, "action": "order"}\n```', g, m)["exact"]
    r = score_case('Sure! {"item": "printer paper", "quantity": 12, "action": "order"}', g, m)
    assert not r["valid_json"] and not r["exact"]
    r = score_case('{"item": "printer paper", "quantity": "12", "action": "order"}', g, m)
    assert r["valid_json"] and not r["schema_valid"]
    r = score_case('{"item": "paper", "quantity": 12, "action": "order", "note": 1}', g, m)
    assert not r["schema_valid"]
    r = score_case('{"item": "ink", "quantity": 3, "action": "order"}', g, m)
    assert r["schema_valid"] and r["ungrounded"] == ["item", "quantity"] and not r["invented"]
    gn = {"item": None, "item_accept": [], "quantity": None, "action": None}
    r = score_case('{"item": "coffee filters", "quantity": null, "action": "order"}', gn, "Don't order any more coffee filters.")
    assert r["invented"] == ["item", "action"] and r["ungrounded"] == []
    assert score_case(None, g, m)["valid_json"] is False
    assert score_case('{"item": "printer paper", "quantity": 12, "action": "order"', g, m)["valid_json"] is False
    assert numbers_in("Order three, no, four step stools.") == {3, 4}
    return True


if __name__ == "__main__":
    print("scoring self-test passed" if self_test() else "failed")
