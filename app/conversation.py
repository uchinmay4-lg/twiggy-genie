"""Conservative conversational actions with server-owned identity and consent."""
import re
import time

NUMBERS = dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11)))
ORDINALS = {"first": 1, "second": 2, "third": 3}
STATUS = {
    "PLACED": "Order placed", "ACCEPTED": "Accepted", "PREPARING": "Preparing your meal",
    "OUT_FOR_DELIVERY": "Out for delivery", "DELIVERED": "Delivered", "CANCELLED": "Cancelled",
}

def add_reference(message):
    """Read only explicit add requests referring to an earlier visible choice."""
    text = " ".join(message.casefold().strip().rstrip(".!?").split())
    match = re.fullmatch(
        r"(?:please )?add (?:the )?(?:(?P<qty>[1-9][0-9]?|one|two|three|four|five|six|seven|eight|nine|ten) (?:servings? |portions? )?(?:of )?(?:the )?)?"
        r"(?P<index>first|second|third|option [123]|number [123])(?: dish| option| one)?"
        r"(?: to (?:my|the) cart)?(?: and show (?:me )?(?:the )?total)?(?: please)?", text)
    if not match:
        return None
    index = match["index"]
    qty = match["qty"]
    return (ORDINALS.get(index) or int(index[-1]), None if qty is None else NUMBERS.get(qty) or int(qty))

def order_request(message):
    """An order mutation requires an explicit cancellation phrase, then a second action."""
    text = " ".join(message.casefold().strip().rstrip(".!?").split())
    if text in {"confirm cancellation", "yes cancel order", "yes cancel it"}:
        return "confirm_cancel", None
    if text in {"order history", "show my orders", "show order history", "my orders", "show my order history"}:
        return "history", None
    match = re.fullmatch(r"(?:please )?(track|cancel|where is) (?:my |the )?(?:latest |last )?order(?:\s+#?([a-f0-9]{8,24}))?(?: please)?", text)
    if match:
        return ("track" if match[1] in {"track","where is"} else "cancel"), match[2]
    return None

def selected_order(orders, target, cancel=False):
    if target:
        matches = [o for o in orders if o.get("id", "").startswith(target)]
    elif cancel:
        matches = [o for o in orders if o.get("status") in {"PLACED", "ACCEPTED"}]
    else:
        matches = orders[:1]
    if len(matches) != 1:
        return None, ("Please specify the order ID from your history." if matches else
                      "No matching order is available in your history.")
    return matches[0], None

def order_line(order):
    items = ", ".join(f"{line['quantity']} × {line['dish']['name']}" for line in order["items"])
    return f"Order #{order['id'][:8]} · {STATUS.get(order['status'], order['status'])} · ₹{order['total']} · {items}"

def cancellation_valid(pending):
    return isinstance(pending, dict) and bool(pending.get("order_id")) and pending.get("expires_at", 0) > time.time()

def choice_state(cards):
    return [{"dish_id": c["dish"]["id"], "quantity": c.get("quantity", 1)} for c in cards]

def translate_common_hinglish(message):
    """Translate a handful of exact Roman-Hindi intents. Free-form text stays with the LLM."""
    text=" ".join(message.casefold().strip().rstrip(".!?").split())
    commands={
        "cart dikhao":"show my cart",
        "mera cart dikhao":"show my cart",
        "order track karo":"track my order",
        "order history dikhao":"show my orders",
        "order cancel karo":"cancel my order",
        "cancel confirm karo":"confirm cancellation",
        "order review karo":"review order",
        "pehla option add karo":"add the first option",
        "dusra option add karo":"add the second option",
        "teesra option add karo":"add the third option",
    }
    if text in commands:
        return commands[text],True
    match=re.fullmatch(r"(?:mujhe )?₹?([1-9][0-9]{0,4})(?: rupees| rupaye)? ke (andar|under) (veg|vegetarian|jain) (khana|lunch|dinner)(?: chahiye)?",text)
    if match:
        amount,_,diet,meal=match.groups()
        return f"a {diet} {'meal' if meal=='khana' else meal} under {amount}",True
    return message,False
