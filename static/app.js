"use strict";
const $ = (s) => document.querySelector(s);
const el = (tag, text, cls) => {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  if (cls) n.className = cls;
  return n;
};
const currency = (n) => "₹" + Number(n).toLocaleString("en-IN");
let token = sessionStorage.getItem("twiggy_token"),
  isBusy = false,
  isMutating = false,
  orderId = null,
  profile = null,
  cartData = null,
  health = null,
  authMode = "signup",
  authBusy = false,
  activePreview = null,
  trackController = null,
  catalogSequence = 0;
async function api(path, method = "GET", body) {
  const r = await fetch(path, {
    method,
    headers: {
      ...(token ? { Authorization: "Bearer " + token } : {}),
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  let data;
  try {
    data = await r.json();
  } catch {
    throw Error("Server response unavailable. Try again.");
  }
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Request failed. Check your details and try again.",
    );
  return data;
}
function scroll() {
  const node = $("#messages");
  node.scrollTop = node.scrollHeight;
}
function retirePreview(reason = "Request a new review to continue.") {
  if (!activePreview) return;
  const p = activePreview;
  activePreview = null;
  clearTimeout(p.timer);
  p.box.classList.add("inactive");
  p.yes.disabled = true;
  p.no.disabled = true;
  p.note.textContent = reason;
}
function controls() {
  const locked = isBusy || isMutating;
  $("#send").disabled = locked;
  $("#send").textContent = isBusy ? "…" : "→";
  $("#preview").disabled = locked || !cartData?.items.length;
  $("#save-profile").disabled = locked;
  $("#browse").disabled = locked;
  $("#intro-browse").disabled = locked;
  document
    .querySelectorAll("[data-msg],.qty button,.dish-bottom button")
    .forEach((b) => (b.disabled = locked));
  if (activePreview) {
    activePreview.yes.disabled = locked;
    activePreview.no.disabled = locked;
  }
}
function syncProfile() {
  $("#location").textContent = "⌖ " + profile.city;
  $("#summary").textContent = [
    profile.city,
    dietName(profile.diet),
    currency(profile.budget) + " budget",
  ].join("  |  ");
  for (const k of ["city", "address", "diet", "budget"])
    $("#profile").elements[k].value = profile[k] ?? "";
  $("#profile").elements.allergens.value = profile.allergens.join(", ");
}
async function start(t) {
  token = t;
  profile = await api("/api/profile");
  sessionStorage.setItem("twiggy_token", t);
  syncProfile();
  document.querySelector("#landing").hidden = true;
  $("#gate").hidden = true;
  show("chat");
  $("#message").value = $("#genie-prompt-input").value;
  if (health?.agent_mode === "demo")
    $("#message").placeholder = "Search with ‘search dosa’ or explore the menu";
  $("#app").hidden = false;
  $("#logout").hidden = false;
  await refresh();
  try {
    const orders = await api("/api/orders");
    if (orders.length) {
      orderId = orders[0].id;
      renderOrder(orders[0]);
      track();
    }
  } catch {
    /* cart remains usable */
  }
}
function setAuthMode(mode) {
  authMode = mode;
  const login = mode === "login";
  $("#auth-title").textContent = login ? "Welcome back" : "Create your account";
  $("#auth-subtitle").textContent = login
    ? "Sign in to continue your food conversation."
    : "Your preferences, ready for your next order.";
  $("#auth-submit").textContent = login ? "Sign in" : "Create account";
  $("#signup-city").hidden = login;
  $("#repeat").disabled = login;
  $("#password").autocomplete = login ? "current-password" : "new-password";
  $("#auth-switch-text").textContent = login
    ? "New to Twiggy Genie?"
    : "Already have an account?";
  $("#login").textContent = login ? "Create account" : "Sign in";
  $("#autherror").textContent = "";
}
async function enter(kind) {
  if (authBusy) return;
  authBusy = true;
  $("#autherror").textContent = "";
  $("#auth-submit").disabled =
    $("#login").disabled =
    $("#demo").disabled =
      true;
  try {
    const f = new FormData($("#signup"));
    const body =
      kind === "demo"
        ? { city: "Bengaluru", diet: "veg", allergens: ["peanut"], budget: 500 }
        : kind === "signup"
          ? {
              email: f.get("email"),
              password: f.get("password"),
              profile: { city: f.get("city"), diet: "veg", budget: 500 },
            }
          : { email: f.get("email"), password: f.get("password") };
    const p = kind === "demo" ? "/api/eval/token" : "/api/" + kind;
    await start((await api(p, "POST", body)).token);
  } catch (e) {
    $("#autherror").textContent = e.message;
  } finally {
    authBusy = false;
    $("#auth-submit").disabled =
      $("#login").disabled =
      $("#demo").disabled =
        false;
  }
}
$("#signup").onsubmit = (e) => {
  e.preventDefault();
  if (authMode === "signup" && $("#repeat").value !== $("#password").value) {
    $("#autherror").textContent = "Passwords do not match.";
    return;
  }
  enter(authMode);
};
$("#login").onclick = () =>
  setAuthMode(authMode === "signup" ? "login" : "signup");
$("#demo").onclick = () => enter("demo");
$("#logout").onclick = () => {
  ask(
    "Sign out of Twiggy Genie?",
    "This ends your session on this device.",
    "Sign out",
    () => {
      sessionStorage.removeItem("twiggy_token");
      location.assign("/");
    },
  );
};
$("#profile").onsubmit = (e) => {
  e.preventDefault();
  if (cartData?.items.length)
    ask(
      "Save preferences?",
      "This clears your cart and any pending review.",
      "Save and clear cart",
      saveProfile,
    );
  else saveProfile();
};
async function saveProfile() {
  if (isBusy || isMutating) return;
  isMutating = true;
  controls();
  const f = new FormData($("#profile"));
  try {
    profile = await api("/api/profile", "PUT", {
      ...profile,
      city: f.get("city"),
      address: f.get("address"),
      diet: f.get("diet"),
      allergens: f
        .get("allergens")
        .split(",")
        .map((x) => x.trim())
        .filter(Boolean),
      budget: Number(f.get("budget")),
    });
    syncProfile();
    all(".turn .cards").forEach((n) => n.remove());
    retirePreview("Preferences changed. Review again.");
    $("#profilemsg").textContent = "Saved. Previous cart cleared.";
    await refresh();
  } catch (e) {
    $("#profilemsg").textContent = e.message;
  } finally {
    isMutating = false;
    controls();
  }
}
function empty(icon, title, desc) {
  const box = el("div", undefined, "empty");
  const i = el("div", icon, "empty-icon");
  i.setAttribute("aria-hidden", "true");
  box.append(i, el("strong", title), el("p", desc));
  return box;
}
async function refresh() {
  try {
    cartData = await api("/api/cart");
    renderCart(cartData);
  } catch (e) {
    $("#cartmsg").textContent = e.message;
  } finally {
    controls();
  }
}
function dietName(d) {
  return (
    {
      veg: "Vegetarian",
      jain: "Jain",
      eggetarian: "Eggetarian",
      nonveg: "No restriction",
    }[d] || d
  );
}
function renderCart(c) {
  tgExploreBudget(c);
  const box = $("#items");
  box.replaceChildren();
  const count = c.items.reduce((n, l) => n + l.quantity, 0);
  tgMotionCart(count);
  $("#item-count").textContent = count + " item" + (count === 1 ? "" : "s");
  const badge = $("#mobile-count");
  const before = Number(badge.textContent);
  badge.textContent = count;
  if (count > before && !matchMedia("(prefers-reduced-motion: reduce)").matches)
    badge.animate?.([{scale:"1"},{scale:"1.32",offset:0.4},{scale:"1"}],320);
  if (!c.items.length)
    box.append(
      empty(
        "▱",
        "Your cart is empty",
        "Ask Genie or browse the menu to add a dish.",
      ),
    );
  if (!c.items.length)
    box.querySelector(".empty").append(
      action(
        "Explore food",
        () => {
          drawer.close();
          show("discover");
        },
        "link",
      ),
    );
  for (const l of c.items) {
    const row = el("div", undefined, "line"),
      left = el("div"),
      qty = el("div", undefined, "qty");
    left.append(
      el("strong", l.dish.name),
      el("small", currency(l.dish.price) + " each"),
    );
    for (const delta of [-1, 1]) {
      const b = el("button", delta < 0 ? "−" : "+");
      b.setAttribute(
        "aria-label",
        (delta < 0 ? "Decrease " : "Increase ") + l.dish.name + " quantity",
      );
      b.onclick = () => editCart(l.dish.id, l.quantity + delta);
      if (delta === -1) qty.append(b, el("span", String(l.quantity)));
      else qty.append(b);
    }
    left.append(qty);
    row.append(
      photo(cover({}, l.dish)),
      left,
      el("span", currency(l.subtotal), "amount"),
    );
    box.append(row);
  }
  $("#fee").textContent = "Delivery fee · " + currency(c.delivery_fee);
  $("#total").textContent = currency(c.total);
  $("#budget").textContent = currency(c.budget) + " order limit";
  $("#budget-remaining").textContent =
    currency(Math.max(0, c.budget - c.total)) + " left";
  $("#eta").textContent = c.items.length
    ? "Estimated delivery · " + c.eta_minutes + " min"
    : "Estimated delivery —";
  const pct = Math.min(
    100,
    Math.round((c.total / Math.max(1, c.budget)) * 100),
  );
  $("#bar").style.width = pct + "%";
  $(".meter").setAttribute("aria-valuenow", pct);
  if (activePreview && activePreview.revision !== c.revision)
    retirePreview("Cart changed. Review again.");
  controls();
}
async function editCart(id, quantity) {
  if (isBusy || isMutating) return false;
  isMutating = true;
  controls();
  $("#cartmsg").textContent = "";
  $("#tg-cart-success")?.remove();
  try {
    cartData = await api("/api/cart", "PUT", { dish_id: id, quantity });
    retirePreview("Cart updated. Review again.");
    renderCart(cartData);
    return true;
  } catch (e) {
    $("#cartmsg").textContent = e.message;
    return false;
  } finally {
    isMutating = false;
    controls();
  }
}
const steps = [
  ["PLACED", "Order placed"],
  ["ACCEPTED", "Accepted"],
  ["PREPARING", "Preparing your meal"],
  ["OUT_FOR_DELIVERY", "Out for delivery"],
  ["DELIVERED", "Delivered"],
];
function renderOrder(o) {
  const t = $("#tracking");
  t.closest(".tracking")?.classList.toggle(
    "finished-order", ["DELIVERED", "CANCELLED"].includes(o.status),
  );
  t.replaceChildren();
  const meta = el("div", undefined, "order-meta");
  meta.append(
    el(
      "strong",
      o.status === "CANCELLED"
        ? "Cancelled"
        : steps.find((s) => s[0] === o.status)?.[1] || o.status,
    ),
    el("span", "Order #" + o.id.slice(0, 8) + " · " + currency(o.total)),
    el("div", "Simulated delivery", "muted"),
  );
  meta.append(
    el(
      "small",
      o.items.map((l) => l.quantity + " × " + l.dish.name).join(", "),
    ),
  );
  t.append(meta);
  if (!$("#journal").hidden) journal();
  if (["PLACED", "ACCEPTED"].includes(o.status)) t.append(cancelAction(o));
  const index = steps.findIndex((s) => s[0] === o.status);
  if (o.status === "CANCELLED") return;
  steps.forEach(([key, label], i) => {
    const row = el(
      "div",
      undefined,
      "status" + (i === index ? " active" : i < index ? " done" : ""),
    );
    row.append(
      el(
        "span",
        i < index || (i === 4 && i === index) ? "✓" : i === index ? "●" : "",
        "status-circle",
      ),
      el("span", label),
    );
    if (i === index) row.setAttribute("aria-current", "step");
    t.append(row);
  });
}
async function track() {
  if (!orderId) return;
  if (trackController) trackController.abort();
  const id = orderId,
    controller = new AbortController();
  trackController = controller;
  try {
    const r = await fetch("/api/orders/" + id + "/events", {
      headers: { Authorization: "Bearer " + token },
      signal: controller.signal,
    });
    if (!r.ok) throw Error("tracking");
    const reader = r.body.getReader(),
      dec = new TextDecoder();
    let buf = "",
      last = null;
    while (true) {
      const x = await reader.read();
      if (x.done) {
        if (!["DELIVERED", "CANCELLED"].includes(last)) throw Error("tracking");
        break;
      }
      buf += dec.decode(x.value, { stream: true });
      const events = buf.split("\n\n");
      buf = events.pop();
      for (const e of events) {
        if (!e.startsWith("data: ")) continue;
        const o = JSON.parse(e.slice(6));
        renderOrder(o);
        if (last && o.status !== last) {
          const label = steps.find((s) => s[0] === o.status)?.[1] || o.status;
          $("#messages").append(el("div", "✓ " + label, "order-update"));
          scroll();
        }
        last = o.status;
      }
    }
  } catch (e) {
    if (e.name !== "AbortError" && orderId === id)
      try {
        const latest = await api("/api/orders/" + id);
        if (orderId !== id) return;
        renderOrder(latest);
        if (!["DELIVERED", "CANCELLED"].includes(latest.status))
          $("#tracking").append(action("Live updates paused · Retry", track));
      } catch {
        $("#tracking").append(action("Connection lost · Retry", track));
      }
  }
}
// Render a deliberately limited Markdown subset with DOM text nodes, never raw HTML.
function inline(node, text) {
  const re = /(\*\*([^*\n]+)\*\*|\*([^*\n]+)\*|`([^`\n]+)`)/g;
  let last = 0;
  for (const m of text.matchAll(re)) {
    node.append(document.createTextNode(text.slice(last, m.index)));
    node.append(
      el(
        m[2] !== undefined ? "strong" : m[3] !== undefined ? "em" : "code",
        m[2] ?? m[3] ?? m[4],
      ),
    );
    last = m.index + m[0].length;
  }
  node.append(document.createTextNode(text.slice(last)));
}
function renderMarkdown(node, text) {
  node.replaceChildren();
  let list = null;
  const lines = text.split("\n");
  const cells = line => line.trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim());
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    const headings = cells(line);
    const separator = cells(lines[i + 1] || "");
    if (line.includes("|") && headings.length > 1 &&
        separator.length === headings.length &&
        separator.every(c => /^:?-{3,}:?$/.test(c))) {
      list = null;
      const wrap = el("div", undefined, "tg-chat-table");
      const table = el("table"), head = el("thead"), body = el("tbody");
      const row = el("tr");
      for (const value of headings) {
        const th = el("th");
        th.setAttribute("scope","col");
        inline(th, value);
        row.append(th);
      }
      head.append(row);
      table.append(head, body);
      i++;
      while (i + 1 < lines.length && lines[i + 1].includes("|")) {
        const values = cells(lines[i + 1]);
        if (values.length !== headings.length) break;
        const row = el("tr");
        for (const value of values) {
          const td = el("td");
          inline(td, value);
          row.append(td);
        }
        body.append(row);
        i++;
      }
      wrap.append(table);
      node.append(wrap);
      continue;
    }
    if (!line) {
      list = null;
      continue;
    }
    const m = line.match(/^(?:([-*])\s+|(\d+)\.\s+)(.*)$/);
    if (m) {
      const tag = m[2] ? "ol" : "ul";
      if (!list || list.tagName.toLowerCase() !== tag) {
        list = el(tag);
        if (m[2]) list.start = Number(m[2]);
        node.append(list);
      }
      const li = el("li");
      inline(li, m[3]);
      list.append(li);
    } else {
      list = null;
      const heading = line.match(/^#{1,6}\s+(.*)$/);
      const p = el(heading ? "h3" : "p");
      inline(p, heading ? heading[1] : line);
      node.append(p);
    }
  }
}
const toolNames = {
  get_profile: "Checking preferences",
  search_restaurants: "Searching restaurants",
  get_menu: "Checking menu",
  restrict_order: "Applying your preferences",
  add_to_cart: "Adding to cart",
  update_cart: "Updating cart",
  swap_cart_item: "Replacing dish",
  view_cart: "Checking cart",
  preview_order: "Preparing order review",
  place_order: "Placing order",
  track_order: "Checking delivery",
  confirm_large_order: "Checking second confirmation",
  cancel_order: "Cancelling order",
  order_history: "Reading order history",
  clear_cart: "Clearing cart",
};
function traceEvent(t, v) {
  let row = t.running.find((x) => x.name === v.name && x.state === "running");
  if (!row) {
    const div = el("div", undefined, "trace-row");
    const state = el("span");
    div.append(
      el("span", toolNames[v.name] || v.name.replaceAll("_", " ")),
      state,
    );
    t.list.append(div);
    row = { name: v.name, state: "running", div, label: state };
    t.running.push(row);
  }
  if (v.type === "tool_start") {
    row.label.textContent = "In progress";
    t.trace.open = false;
    t.summary.textContent = (toolNames[v.name] || "Working") + "…";
  } else {
    row.state = v.ok ? "done" : "blocked";
    row.label.textContent = v.ok ? "Done" : "Blocked";
    if (!v.ok) row.div.classList.add("blocked");
    t.summary.textContent =
      t.running.length +
      " agent action" +
      (t.running.length === 1 ? "" : "s") +
      " · View details";
  }
  t.trace.hidden = false;
}
function newTurn(msg) {
  $("#intro").hidden = true;
  const wrap = el("div", undefined, "turn");
  wrap.append(el("div", msg, "bubble user"));
  const name = el("div", undefined, "agent-name");
  name.append(el("span", "✳", "mini-mark"), el("span", "Genie"));
  wrap.append(name);
  const trace = el("details", undefined, "trace"),
    summary = el("summary", "Working…"),
    list = el("div", undefined, "trace-list");
  trace.hidden = true;
  trace.append(summary, list);
  wrap.append(trace);
  const assistant = el("div", undefined, "bubble assistant"),
    waiting = el("div", undefined, "waiting");
  waiting.setAttribute("role","status");
  waiting.setAttribute("aria-live","polite");
  const pulse=el("span",undefined,"tg-tool-pulse");
  pulse.setAttribute("aria-hidden","true");
  waiting.append(pulse,el("span","Working on your request…","tg-tool-label"));
  assistant.append(waiting);
  wrap.append(assistant);
  $("#messages").append(wrap);
  scroll();
  return {
    wrap,
    trace,
    summary,
    list,
    running: [],
    assistant,
    text: "",
    preview: null,
  };
}
function makePreview(v, turn) {
  retirePreview("Replaced by a newer review.");
  const box = el("div", undefined, "preview");
  box.append(
    el("h2", v.final_step ? "Final confirmation" : "Review your order"),
    el(
      "small",
      [
        profile.address,
        profile.city,
        dietName(profile.diet),
        currency(v.cart.budget) + " limit",
      ]
        .filter(Boolean)
        .join(" · "),
    ),
  );
  for (const item of v.cart.items) {
    const l = el("div", undefined, "preview-line");
    l.append(
      el("span", item.quantity + " × " + item.dish.name),
      el("strong", currency(item.subtotal)),
    );
    box.append(l);
  }
  const total = el("div", undefined, "preview-total");
  total.append(
    el("span", "Total · " + v.cart.eta_minutes + " min"),
    el("strong", currency(v.cart.total)),
  );
  box.append(total);
  if (v.second)
    box.append(
      el("p", "Orders above ₹2,000 require a second confirmation.", "muted"),
    );
  const yes = el(
      "button",
      v.final_step
        ? "Confirm and place order"
        : v.second
          ? "Confirm first step"
          : "Confirm order",
    ),
    no = el("button", "Not now", "secondary"),
    actions = el("div", undefined, "preview-actions"),
    note = el(
      "small",
      "Review is valid for a limited time. No real payment.",
      "expired",
    );
  actions.append(yes, no);
  box.append(actions, note);
  yes.onclick = () => send("yes");
  no.onclick = () => send("no");
  turn.wrap.append(box);
  activePreview = {
    box,
    yes,
    no,
    note,
    revision: v.cart.revision,
    timer: setTimeout(
      () => retirePreview("This review may have expired. Review again."),
      295000,
    ),
  };
  controls();
}

function tgMotionLabel(t,label,state="working") {
  t.tgMotionLabel = label;
  const waiting = t.assistant.querySelector(".waiting");
  if (waiting) {
    waiting.dataset.state=state;
    const text=waiting.querySelector(".tg-tool-label");
    if(text && text.textContent!==label) text.textContent=label;
  }
  const metrics = $("#metrics");
  if (metrics.textContent !== label)
    metrics.textContent = label;
}

function tgMotionEvent(t,v) {
  if (v.type === "tool_start") {
    tgMotionLabel(t,(toolNames[v.name] || "Running an agent tool")+"…");
  } else if (v.type === "tool") {
    tgMotionLabel(t,(toolNames[v.name] || "Agent action") + (v.ok ? " · complete" : " · blocked"),v.ok ? "done" : "blocked");
  } else if (v.type === "delta" && v.text) {
    tgMotionLabel(t,"Genie is responding…");
  }
}

let tgMotionLastCount = null;

function tgMotionCart(count) {
  const previous = tgMotionLastCount;
  tgMotionLastCount = count;

  if (previous === null || count <= previous ||
      matchMedia("(prefers-reduced-motion: reduce)").matches)
    return;

  $("#go-cart")?.animate?.([
    {boxShadow:"0 0 0 0 #ffbf6900"},
    {boxShadow:"0 0 0 8px #ffbf6944",offset:0.4},
    {boxShadow:"0 0 0 14px #ffbf6900"}
  ],{duration:500,easing:"ease-out"});
}

function tgMotionLoading() {
  const grid = el("div",undefined,"cards tg-motion-skeleton");
  grid.setAttribute("aria-hidden","true");

  for (let i=0;i<3;i++) {
    const card = el("div",undefined,"card");

    for (const cls of [
      "tg-skel-photo","tg-skel-title",
      "tg-skel-text","tg-skel-footer"
    ]) card.append(el("div",undefined,"tg-skel "+cls));

    grid.append(card);
  }

  results.replaceChildren(
    el("p","Finding matching dishes…","tg-loading-text"),
    grid
  );
}
function handle(v, t) {
  tgMotionEvent(t,v);
  if (v.type === "tool_start" || v.type === "tool") traceEvent(t, v);
  else if (v.type === "delta") {
    t.text += v.text;
    renderMarkdown(t.assistant, t.text);
  } else if (v.type === "recommendations") {
    const grid = el("div", undefined, "cards");
    v.cards.forEach((r,i) => {
      const card = dishCard(r, r.dish, r.quantity || 1);
      const tag = el("span", "Option " + (i+1), "tg-option");
      card.prepend(tag);
      grid.append(card);
    });
    grid.classList.add("tg-meals");
    const bar = el("div", undefined, "tg-mealbar");
    bar.append(el("small", "Illustrative photos"));
    if (v.cards.length > 1) bar.append(action("Compare meals", () => compareDishes(v.cards), "tg-compare"));
    t.wrap.append(bar, grid);
    controls();
  } else if (v.type === "preview") {
    t.preview = v;
    makePreview(v, t);
  } else if (v.type === "cancel_review") {
    retirePreview("Replaced by cancellation review.");
    const box = el("div", undefined, "preview");
    box.append(el("h2", "Cancel this order?"),
      el("p", "#" + v.order.id.slice(0, 8) + " · " + currency(v.order.total)),
      el("small", "Cancellation is available only before preparation."));
    const actions = el("div", undefined, "preview-actions");
    const yes = el("button", "Confirm cancellation"), no = el("button", "Keep order", "secondary");
    yes.onclick = () => send("confirm cancellation");
    no.onclick = () => send("keep order");
    const note = el("small", "Confirm promptly before preparation starts.", "expired");
    actions.append(yes, no);
    box.append(actions, note);
    t.wrap.append(box);
    activePreview = {box,yes,no,note,revision:cartData?.revision,
      timer:setTimeout(() => retirePreview("Cancellation review expired."),60000)};
    controls();
  } else if (v.type === "tracking") {
    retirePreview("Order status updated.");
    orderId = v.order.id;
    openDrawer(true);
    renderOrder(v.order);
    track();
  } else if (v.type === "order") {
    retirePreview("Order placed.");
    orderId = v.order.id;
    openDrawer(true);
    renderOrder(v.order);
    const receipt = el("div", "✓  Order confirmed", "tg-confirmed");
    receipt.setAttribute("role","status");
    $("#drawer .tracking")?.prepend(receipt);
    setTimeout(() => receipt.remove(), 2400);
    track();
  } else if (v.type === "error") {
    t.text += v.message;
    renderMarkdown(t.assistant, t.text);
    retirePreview("Request failed. Review again.");
  } else if (v.type === "metrics") {
    $("#metrics").textContent =
      v.tool_calls +
      " tool call" +
      (v.tool_calls === 1 ? "" : "s") +
      " · " +
      (v.latency_ms / 1000).toFixed(2) +
      " s · " +
      (v.provider_requests > 0 ? "AI · " + v.provider_requests + " model request" + (v.provider_requests === 1 ? "" : "s") :
        v.provider_requests === 0 ? "Direct tools · no model request" : (v.mode === "llm" ? "AI mode" : "Command demo"));
  }
  scroll();
}
async function send(msg) {
  if (isBusy || isMutating || !msg.trim()) return;
  if (/^compare(?: the)? meals[.!?]?$/i.test(msg.trim())) {
    const buttons = $("#messages").querySelectorAll(".tg-mealbar .tg-compare");
    if (buttons.length) {
      buttons[buttons.length - 1].click();
      return;
    }
  }
  retirePreview("A new message was sent.");
  isBusy = true;
  controls();
  $("#metrics").textContent = "Genie is working…";
  $("#cartmsg").textContent = "";
  const t = newTurn(msg.trim());
  t.wrap.classList.add("tg-motion-live");
  $("#mode")?.classList.add("tg-motion-active");
  tgMotionLabel(t,"Working on your request…");
  try {
    const r = await fetch("/api/chat", {
      method: "POST",
      headers: {
        Authorization: "Bearer " + token,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ message: msg.trim() }),
    });
    if (!r.ok) throw Error("Request failed");
    const reader = r.body.getReader(),
      dec = new TextDecoder();
    let buf = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      const lines = buf.split("\n");
      buf = lines.pop();
      for (const line of lines) if (line.trim()) handle(JSON.parse(line), t);
    }
    buf += dec.decode();
    if (buf.trim()) handle(JSON.parse(buf), t);
    if (!t.text) renderMarkdown(t.assistant, "Please try again.");
  } catch (e) {
    renderMarkdown(t.assistant, "Something went wrong. Try again.");
    $("#metrics").textContent = "Request incomplete";
    retirePreview("Request interrupted. Review again.");
  } finally {
    t.wrap.classList.remove("tg-motion-live");
    $("#mode")?.classList.remove("tg-motion-active");
    if ($("#metrics").textContent === t.tgMotionLabel) $("#metrics").textContent = "Request finished";
    isBusy = false;
    await refresh();
    scroll();
    $("#message").focus({ preventScroll: true });
  }
}
$("#composer").onsubmit = (e) => {
  e.preventDefault();
  if (isBusy || isMutating) return;
  const v = $("#message").value.trim();
  if (!v) return;
  $("#message").value = "";
  send(v);
};
$("#preview").onclick = () => {
  $("#drawer").close();
  show("chat");
  send("preview order");
};
document
  .querySelectorAll("[data-msg]")
  .forEach((b) => (b.onclick = () => send(b.dataset.msg)));
api("/health")
  .then((h) => {
    health = h;
    $("#mode").classList.add("ready");
    $("#mode-text").textContent =
      h.agent_mode === "llm" ? "AI agent online" : "Command demo";
    $("#mode").title =
      h.restaurants + " restaurants · " + h.dishes + " dishes · " + h.catalog;
  })
  .catch(() => ($("#mode-text").textContent = "Server unavailable"));
if (token)
  start(token).catch(() => {
    sessionStorage.removeItem("twiggy_token");
    token = null;
    $("#landing").hidden = false;
    $("#app").hidden = true;
    $("#logout").hidden = true;
    $("#autherror").textContent = "Session expired. Please sign in again.";
  });
const all = (s) => document.querySelectorAll(s);
const action = (label, fn, cls = "secondary") => {
  const b = el("button", label, cls);
  b.onclick = fn;
  return b;
};
const promptInput = $("#genie-prompt-input");
function gate(mode) {
  $("#landing").hidden = true;
  $("#gate").hidden = false;
  setAuthMode(mode);
  window.scrollTo(0, 0);
}
all('#landing a[href="#get-started"]').forEach(
  (a) =>
    (a.onclick = (e) => {
      e.preventDefault();
      if (a.dataset.categoryPrompt) {
        promptInput.value = a.dataset.categoryPrompt;
        promptInput.focus();
      } else gate("login");
    }),
);
all("[data-prompt-chip]").forEach(
  (b) =>
    (b.onclick = () => {
      promptInput.value = b.dataset.promptChip;
      promptInput.focus();
    }),
);
all("[data-action-trigger]").forEach(
  (b) =>
    (b.onclick = () => {
      gate("signup");
      if (b.dataset.actionTrigger === "try-demo") enter("demo");
    }),
);
$("#genie-search-form").onsubmit = (e) => {
  e.preventDefault();
  gate("signup");
};
$("#mobile-menu-toggle").onclick = (e) => {
  const p = $("#mobile-nav-panel");
  p.hidden = !p.hidden;
  e.currentTarget.setAttribute("aria-expanded", String(!p.hidden));
};
$("#mobile-nav-panel").onclick = () => {
  $("#mobile-nav-panel").hidden = true;
  $("#mobile-menu-toggle").setAttribute("aria-expanded", "false");
};
$("#show-pass").onclick = (e) => {
  let p = $("#password");
  p.type = p.type === "text" ? "password" : "text";
  e.target.textContent = p.type === "text" ? "Show password" : "Hide password";
};
function show(id) {
  all(".page").forEach((p) => (p.hidden = p.id !== id));
  all("[data-view]").forEach((b) =>
    b.classList.toggle("current", b.dataset.view === id),
  );
  $("#rail").classList.remove("opened");
  if (id === "discover") discover();
  if (id === "journal") journal();
  if (id !== "chat") $("#" + id).scrollTop = 0;
  window.scrollTo(0, 0);
}
all("[data-view]").forEach((b) => (b.onclick = () => show(b.dataset.view)));
$("#menu").onclick = () => $("#rail").classList.toggle("opened");
$("#intro-browse").onclick = () => show("discover");
$("#new").onclick = async () => {
  if (isBusy || isMutating) return;
  isMutating = true;
  controls();
  try {
    await api("/api/chat/reset", "POST");
  } catch (e) {
    show("chat");
    $("#metrics").textContent = e.message;
    return;
  } finally {
    isMutating = false;
    controls();
  }
  retirePreview();
  all(".turn,.order-update").forEach((n) => n.remove());
  $("#intro").hidden = false;
  $("#message").value = "";
  show("chat");
  $("#messages").scrollTop = 0;
  $("#metrics").textContent = "Cart and order limits retained.";
};
all(".close").forEach((b) => (b.onclick = () => b.closest("dialog").close()));
const drawer = $("#drawer"),
  detail = $("#detail"),
  content = $("#content");
function openDrawer(tracking = false) {
  drawer.classList.toggle("tracking-only", tracking);
  detail.close();
  if (!drawer.open) drawer.showModal();
  drawer.scrollTop = 0;
}
$("#go-cart").onclick = () => {
  openDrawer();
  refresh();
};
function modal(...nodes) {
  content.replaceChildren(...nodes);
  if (!detail.open) detail.showModal();
  detail.scrollTop = 0;
}
function ask(title, note, label, fn) {
  const error = el("p", "", "error"),
    ok = action(
      label,
      async () => {
        ok.disabled = true;
        try {
          await fn();
          detail.close();
        } catch (e) {
          error.textContent = e.message;
          ok.disabled = false;
        }
      },
      "primary",
    );
  modal(
    el("h2", title),
    el("p", note),
    error,
    ok,
    action("Go back", () => detail.close()),
  );
}
const categories = [
  "South Indian",
  "North Indian",
  "Chinese",
  "Street Food",
  "Biryani",
  "Desserts",
];
function photo(i) {
  // Missing or unknown photos must never display an unrelated dish.
  const unavailable = () => {
    const spot = el("div", undefined, "dish-photo-placeholder tg-blank");
    spot.append(el("span","restaurant","material-symbols-outlined"));
    spot.setAttribute("aria-label","Dish photo unavailable");
    return spot;
  };
  if (i == null) return unavailable();
  const img = el("img");
  img.src = "/static/assets/" + (typeof i === "string" ? "dish-photos/" + i + ".jpg" : "food" + i + ".png");
  img.alt = "";
  img.loading = "lazy";
  img.addEventListener("error", () => img.replaceWith(unavailable()), { once: true });
  return img;
}
categories.forEach((c, i) => {
  const b = action(
    c,
    () => {
      $("#query").value = c;
      discover();
    },
    "category",
  );
  b.prepend(photo(i + 2));
  $("#categories").append(b);
});
$("#search").onsubmit = (e) => {
  e.preventDefault();
  discover();
};
$("#query").onsearch = () => {
  if (!$("#query").value) discover();
};
all("[data-filter]").forEach(
  (b) =>
    (b.onclick = () => {
      b.classList.toggle("current");
      b.setAttribute("aria-pressed", String(b.classList.contains("current")));
      discover();
    }),
);
$("#reset").onclick = () => {
  $("#query").value = "";
  all("[data-filter]").forEach((b) => {
    b.classList.remove("current");
    b.setAttribute("aria-pressed", "false");
  });
  discover();
};
// Match catalog dish names, never infer a dish photo from cuisine or keywords.
const dishPhotos = Object.freeze({
  "aloo paratha": "aloo-paratha",
  "bhel puri": "bhel-puri",
  "butter chicken": "butter-chicken",
  "chettinad chicken": "chettinad-chicken",
  "chicken kathi roll": "chicken-kathi-roll",
  "chilli paneer": "chilli-paneer",
  "chocolate brownie": "chocolate-brownie",
  "chole bhature": "chole-bhature",
  "crab masala": "crab-masala",
  "dabeli": "dabeli",
  "dal makhani": "dal-makhani",
  "egg biryani": "egg-biryani",
  "egg fried rice": "egg-fried-rice",
  "fish fry": "fish-fry",
  "fruit custard": "fruit-custard",
  "grilled chicken bowl": "grilled-chicken-bowl",
  "gulab jamun": "gulab-jamun",
  "hyderabadi chicken biryani": "hyderabadi-chicken-biryani",
  "idli sambar": "idli-sambar",
  "jeera rice": "jeera-rice",
  "kadai paneer": "kadai-paneer",
  "kung pao chicken": "kung-pao-chicken",
  "lemon rice": "lemon-rice",
  "masala dosa": "masala-dosa",
  "medu vada": "medu-vada",
  "millet khichdi": "millet-khichdi",
  "mutton biryani": "mutton-biryani",
  "mysore masala dosa": "mysore-masala-dosa",
  "paneer biryani": "paneer-biryani",
  "paneer butter masala": "paneer-butter-masala",
  "paneer tikka salad": "paneer-tikka-salad",
  "pani puri": "pani-puri",
  "pav bhaji": "pav-bhaji",
  "peanut chikki": "peanut-chikki",
  "prawn curry": "prawn-curry",
  "quinoa salad": "quinoa-salad",
  "rasmalai": "rasmalai",
  "rava upma": "rava-upma",
  "rogan josh": "rogan-josh",
  "schezwan fried rice": "schezwan-fried-rice",
  "sprouts chaat": "sprouts-chaat",
  "vada pav": "vada-pav",
  "veg dum biryani": "veg-dum-biryani",
  "veg hakka noodles": "veg-hakka-noodles",
  "veg manchurian": "veg-manchurian",
  "veg thali (coastal)": "veg-thali-coastal"
});
const cuisinePhotos = Object.freeze({
  "south indian": 2,
  "north indian": 3,
  "chinese": 4,
  "street food": 5,
  "biryani": 6,
  "desserts": 7,
  "healthy": "quinoa-salad",
  "seafood": "fish-fry"
});
function cover(r, d) {
  if (d) {
    const name = String(d.name || "").toLowerCase()
      .replace(/\s*\((?:regular|large|special|combo)\)\s*$/gi, "")
      .replace(/\s+/g, " ").trim();
    return Object.hasOwn(dishPhotos, name) ? dishPhotos[name] : null;
  }
  const cuisine = String(r?.cuisine || "").toLowerCase().trim();
  return Object.hasOwn(cuisinePhotos, cuisine) ? cuisinePhotos[cuisine] : null;
}
function listedAllergens(d) {
  return d.allergens?.length ? "Contains " + d.allergens.join(", ").replaceAll("_", " ")
    : d.allergens ? "No allergens listed" : "Allergens unknown";
}
function compareDishes(cards) {
  const rows = cards.map(({dish,quantity=1,name}, i) => {
    const row = el("section", undefined, "tg-compare-row");
    const info = el("div");
    info.append(el("small", "Option " + (i+1) + " · " + name), el("strong", dish.name),
      el("span", quantity + " × " + currency(dish.price) + " = " + currency(dish.price*quantity)),
      el("small", Number.isFinite(dish.eta_minutes) ? "Delivery in ~" + dish.eta_minutes + " min" : dish.prep_minutes + " min prep"),
      el("small", dietName(dish.diet) + " · " + dish.spice + " · " + listedAllergens(dish)));
    row.append(photo(cover(null,dish)), info);
    return row;
  });
  modal(el("h2","Compare meals"), ...rows,
    el("small","Each total is for one option. Catalogue data cannot rule out cross-contact."),
    action("Back to dishes", () => detail.close(), "primary"));
}
function tgCartAdded(button,name,quantity) {
  clearTimeout(button.tgSuccessTimer);
  button.textContent="✓ Added";
  button.classList.add("tg-add-success");
  button.tgSuccessTimer=setTimeout(()=>{
    button.textContent=quantity>1 ? "+ Add "+quantity : "+ Add";
    button.classList.remove("tg-add-success");
  },1500);
  $("#tg-cart-success")?.remove();
  const notice=el("div", "✓ Added "+quantity+" × "+name+" to your cart.", "tg-cart-success");
  notice.id="tg-cart-success";
  notice.setAttribute("role","status");
  $("#items").before(notice);
  setTimeout(()=>notice.remove(),3500);
}
function dishCard(r, d, quantity = 1) {
  const box = el("article", undefined, "card"),
    add = action(
      quantity > 1 ? "+ Add " + quantity : "+ Add",
      async () => {
        if (isBusy || isMutating) return;
        const q =
          cartData?.items.find((l) => l.dish.id === d.id)?.quantity || 0;
        const updated=await editCart(d.id,q+quantity);
        openDrawer();
        if(updated && cartData?.items.find(l=>l.dish.id===d.id)?.quantity===q+quantity)
          tgCartAdded(add,d.name,quantity);
      },
      "primary",
    );
  const inspect = () =>
    modal(
      photo(cover(r, d)),
      el("h2", d.name),
      el("p", r.name + " · " + currency(d.price)),
      el(
        "p",
        dietName(d.diet) +
          " · " +
          d.spice +
          " · " +
          d.prep_minutes +
          " min prep",
      ),
      el(
        "p",
        "Listed allergens: " +
          (d.allergens?.join(", ") ||
            (d.allergens ? "None listed" : "Unknown")),
      ),
      el("small", "Catalogue data cannot rule out cross-contact."),
      el("strong", (quantity > 1 ? quantity + " servings · " : "Total · ") + currency(quantity*d.price)),
      action(quantity > 1 ? "Add " + quantity + " to cart" : "Add to cart", () => { detail.close(); add.click(); }, "primary"),
    );
  const head = action(d.name, inspect, "dish");
  head.prepend(photo(cover(r, d)));
  head.setAttribute("aria-label", "View details for " + d.name);
  if (Number.isFinite(d.eta_minutes)) head.append(el("span", "~" + d.eta_minutes + " min delivery", "tg-eta"));
  const foot = el("div", undefined, "dish-bottom");
  const price = el("div", undefined, "tg-price");
  price.append(el("strong", currency(d.price * quantity)));
  if (quantity > 1) price.append(el("small", quantity + " × " + currency(d.price)));
  foot.append(price, add);
  box.append(
    head,
    action(
      r.name,
      () => {
        show("discover");
        menuFor(r);
      },
      "link",
    ),
    el(
      "small",
      dietName(d.diet) + " · " + d.spice + " · " + d.prep_minutes + " min prep",
    ),
    el("small", listedAllergens(d), "tg-allergens"),
    foot,
  );
  return box;
}
const results = $("#results");
async function menuFor(r) {
  const seq = ++catalogSequence;
  results.textContent = "Loading menu…";
  results.scrollIntoView();
  try {
    const dishes = await api(
      "/api/restaurants/" + encodeURIComponent(r.id) + "/menu",
    );
    if (seq !== catalogSequence) return;
    const grid = el("div", undefined, "cards");
    results.replaceChildren(
      action("← Back to results", discover, "link"),
      el("h2", r.name),
      el("p", r.cuisine + " · ★ " + r.rating + " · " + r.city),
      grid,
    );
    dishes.forEach((d) => grid.append(dishCard(r, d)));
    if (!dishes.length) grid.append(el("p", "No eligible dishes available."));
    results.scrollIntoView();
  } catch (e) {
    if (seq === catalogSequence)
      results.replaceChildren(
        el("p", e.message),
        action("Retry", () => menuFor(r)),
      );
  }
}
let tgExploreSort = "recommended";
function tgExploreBudget(c) {
  const anchor = $("#limits");
  if (!anchor) return;
  let box = $("#tg-explore-budget");
  if (!box) {
    box = el("div", undefined, "tg-explore-budget");
    box.id = "tg-explore-budget";
    anchor.after(box);
  }
  box.hidden = !c;
  if (!c) return;
  const row = el("div", undefined, "tg-budget-label");
  row.append(
    el("strong", "Order budget"),
    el("span", currency(c.total) + " / " + currency(c.budget)),
    el("strong", currency(Math.max(0,c.budget-c.total)) + " left")
  );
  const bar = el("progress");
  bar.max = Math.max(1,c.budget);
  bar.value = Math.min(bar.max,c.total);
  bar.setAttribute("aria-label","Order budget used");
  const view = action("View cart",()=>{
    openDrawer();
    refresh();
  },"secondary");
  view.type = "button";
  const content = el("div");
  content.append(row,bar);
  box.replaceChildren(content,view);
}

function tgDishEta(r,d) {
  return Math.round(r.tgTravel + d.prep_minutes);
}

function tgSortExplore(matches,sort) {
  const sorted = [...matches];
  const compare = {
    priceLow: (a,b)=>a.d.price-b.d.price,
    priceHigh: (a,b)=>b.d.price-a.d.price,
    rating: (a,b)=>b.r.rating-a.r.rating,
    eta: (a,b)=>tgDishEta(a.r,a.d)-tgDishEta(b.r,b.d)
  }[sort];
  return compare ? sorted.sort(compare) : sorted;
}

async function discover() {
  tgExploreBudget(cartData);
  const seq = ++catalogSequence,
    params = new URLSearchParams(),
    query = $("#query").value.trim();
  if (query) params.set("query", query);
  let spicy = false;
  all("[data-filter].current").forEach((b) => {
    const [key, val] = b.dataset.filter.split("=");
    if (key === "spicy") spicy = true;
    else params.set(key, val);
  });
  $("#limits").textContent = [
    profile.city,
    dietName(profile.diet),
    currency(cartData?.budget ?? profile.budget) + " order limit",
    ...profile.allergens.map((a) => "No " + a),
  ].join(" · ");
  tgMotionLoading();
  try {
    const selected = categories.find(x => x.toLowerCase() === query.toLowerCase());
    const filters = new URLSearchParams(params);
    filters.delete("query");
    const load = p => api("/api/restaurants?" + p);
    const [hits, searched] = await Promise.all([
      load(filters), query && !selected ? load(params) : null
    ]);
    if (seq !== catalogSequence) return;

    const eligible = items => items.map(r => ({
      ...r,
      tgTravel: Math.max(0,r.eta_minutes-Math.min(...r.matching_dishes.map(d=>d.prep_minutes))),
      matching_dishes: r.matching_dishes.filter(d =>
        !spicy || d.spice_level >= 4 || d.spice === "hot")
    })).filter(r => r.matching_dishes.length);

    const available = eligible(hits);
    const groups = categories.map((name,i) => {
      const items = name === "Biryani"
        ? available.map(r => ({
            ...r, matching_dishes: r.matching_dishes.filter(
              d => /\bbiryani\b/i.test(d.name))
          })).filter(r => r.matching_dishes.length)
        : available.filter(r => r.cuisine.toLowerCase() === name.toLowerCase());

      const count = items.reduce((sum,r) => sum+r.matching_dishes.length,0);
      const button = $("#categories").children[i];
      button.querySelector(".tg-count")?.remove();
      button.append(el("small", count ? count + (count===1?" dish":" dishes") : "No matches","tg-count"));
      button.setAttribute("aria-pressed",String(selected===name));
      return {name,items,count,button};
    });

    const rows = selected ? groups.find(g => g.name===selected).items :
      searched ? eligible(searched) : available;

    if (!rows.length) {
      const panel = el("section",undefined,"tg-none");
      panel.setAttribute("role","status");
      panel.append(
        el("small","EXPLORE · "+profile.city.toUpperCase()),
        el("h2",query ? "No matches for “"+query+"”" : "No matching dishes"),
        el("p","Your preferences and current filters are still applied.")
      );

      const picks = groups.filter(g => g.count)
        .sort((a,b)=>b.count-a.count).slice(0,3);
      const bar = el("div",undefined,"tg-picks");

      for (const g of picks)
        bar.append(action(g.name+" · "+g.count+" →",()=>g.button.click()));

      if(query) bar.append(action("All matching dishes",()=>{
        $("#query").value="";
        discover();
      }));

      if(all("[data-filter].current").length)
        bar.append(action("Reset quick filters",()=>{
          all("[data-filter].current").forEach(b=>{
            b.classList.remove("current");
            b.setAttribute("aria-pressed","false");
          });
          discover();
        }));

      if(!bar.children.length)
        panel.append(el("p","Try another city in Preferences."));

      panel.append(bar);
      results.replaceChildren(panel);
      return;
    }
    const grid = el("div", undefined, "cards"),
      list = el("div", undefined, "cards");
    results.replaceChildren(
      el("h2", query ? "Results for “" + query + "”" : "Recommended for you"),
      grid,
      el("h2", "Restaurants near you"),
      list,
    );
    for (const r of rows) {
      const b = action(r.name, () => menuFor(r), "card restaurant");
      b.prepend(photo(cover(r)));
      b.append(
        el(
          "small",
          r.cuisine +
            " · ★ " +
            r.rating +
            " · From " +
            currency(r.matching_dishes[0].price),
        ),
      );
      list.append(b);
    }
    const base = rows
      .flatMap(r=>r.matching_dishes.map((d,i)=>({r,d,i})))
      .sort((a,b)=>a.i-b.i);

    let matches = [];
    let n = 0;
    const toolbar = el("div",undefined,"tg-explore-sort");
    const sortLabel = el("label","Sort by");
    sortLabel.htmlFor = "tg-explore-sort";
    const select = el("select");
    select.id = "tg-explore-sort";

    for (const [value,label] of [
      ["recommended","Recommended"],
      ["priceLow","Price: low to high"],
      ["priceHigh","Price: high to low"],
      ["rating","Restaurant rating"],
      ["eta","Fastest delivery"]
    ]) {
      const option = el("option",label);
      option.value = value;
      select.append(option);
    }

    select.value = tgExploreSort;
    toolbar.append(
      el("strong",base.length+" matching dishes"),
      sortLabel,select
    );
    grid.before(toolbar);

    function more() {
      matches.slice(n,n+6).forEach(({r,d})=>{
        const card = dishCard(r,d);
        const eta = tgDishEta(r,d);
        const details = el("small",
          "Restaurant ★ "+r.rating+" · ~"+eta+" min delivery",
          "tg-explore-meta");
        const bottom = card.querySelector(".dish-bottom");
        if (bottom) bottom.before(details);
        else card.append(details);
        grid.append(card);
      });
      n += 6;
      next.hidden = n >= matches.length;
    }

    const next = action("Show more dishes",more);
    next.type = "button";
    grid.after(next);

    function resort() {
      tgExploreSort = select.value;
      matches = tgSortExplore(base,tgExploreSort);
      n = 0;
      grid.replaceChildren();
      more();
      controls();
    }

    select.onchange = resort;
    resort();
  } catch (e) {
    if (seq === catalogSequence)
      results.replaceChildren(el("p", e.message), action("Retry", discover));
  }
}
async function journal() {
  const box = $("#history");
  box.textContent = "Loading orders…";
  try {
    const orders = await api("/api/orders");
    box.replaceChildren();
    if (!orders.length)
      box.append(
        empty("◇", "No orders yet", "Your simulated orders will appear here."),
        action("Explore food", () => show("discover"), "primary"),
      );
    for (const o of orders) {
      const title = o.items
        .map((l) => l.quantity + " × " + l.dish.name)
        .join(", ");
      const row = el("article", undefined, "record");
      const status = steps.find((s) => s[0] === o.status)?.[1] || "Cancelled";
      row.dataset.state = o.status;
      row.append(
        el(
          "small",
          new Date(o.placed_at * 1000).toLocaleString() + " · " + status,
        ),
        el("h3", title),
        el("strong", currency(o.total)),
        action("Order details", () => {
          modal(
            el("h2", "Order #" + o.id.slice(0, 8)),
            el("p", status),
            ...o.items.map((l) =>
              el(
                "p",
                l.quantity + " × " + l.dish.name + " · " + currency(l.subtotal),
              ),
            ),
            el("strong", "Total " + currency(o.total)),
            action("Track order", () => {
              orderId = o.id;
              renderOrder(o);
              track();
              openDrawer(true);
            }),
          );
        }),
      );
      row.append(
        action("Order again", () =>
          ask(
            "Review this meal again?",
            title +
              ". Genie will check current prices, availability and your preferences. Your cart must be empty.",
            "Check and add to cart",
            async () => {
              if (isBusy || isMutating)
                throw Error("Please wait for the current request.");
              cartData = await api("/api/orders/" + o.id + "/reorder", "POST");
              renderCart(cartData);
              openDrawer();
            },
          ),
        ),
      );
      box.append(row);
    }
  } catch (e) {
    box.replaceChildren(el("p", e.message), action("Retry", journal));
  }
}
function cancelAction(o) {
  return action("Cancel order", () =>
    ask(
      "Cancel this order?",
      "Order #" + o.id.slice(0, 8) + " · " + currency(o.total),
      "Confirm cancellation",
      async () => {
        const updated = await api("/api/orders/" + o.id + "/cancel", "POST");
        trackController?.abort();
        renderOrder(updated);
        journal();
      },
    ),
  );
}

// Browser-native voice input. A transcript is only a draft; sending remains manual.
(function setupVoiceInput() {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const composer = $("#composer"), field = $("#message");
  const box = el("div", undefined, "tg-voice");
  const lang = el("select");
  lang.setAttribute("aria-label","Voice input language");
  [["en-IN","EN"],["hi-IN","HI"],["kn-IN","KN"]].forEach(([value,label]) => {
    const opt=el("option",label); opt.value=value; lang.append(opt);
  });
  lang.title="English / Hindi / Kannada";
  const mic=el("button",undefined,"tg-mic");
  mic.type="button"; mic.setAttribute("aria-label","Start voice input"); mic.setAttribute("aria-pressed","false");
  const glyph=el("span","mic","icon"); mic.append(glyph);
  const bar=el("div",undefined,"tg-voice-feedback"), status=el("small","","tg-voice-status");
  status.setAttribute("role","status"); status.setAttribute("aria-live","polite");
  const cancel=el("button","Cancel recording","tg-voice-cancel"); cancel.type="button"; cancel.hidden=true;
  const wave=el("span",undefined,"tg-listening-wave");
  wave.setAttribute("aria-hidden","true");
  wave.hidden=true;
  for(let i=0;i<5;i++) wave.append(el("i"));
  bar.hidden=true; bar.append(wave,status,cancel); box.append(lang,mic);
  composer.insertBefore(box,$("#send")); composer.after(bar);
  let active=null;
  const notify=(s)=>{
    status.textContent=s; bar.hidden=!s;
    const listening=s.startsWith("Listening…");
    wave.hidden=!listening;
    mic.setAttribute("data-listening",String(listening));
  };
  function finish(a,message,discard=false) {
    if(active!==a)return;
    active=null; clearTimeout(a.timer); clearTimeout(a.stopTimer);
    if(discard)field.value=a.original;
    field.readOnly=a.readOnly; lang.disabled=false; cancel.hidden=true;
    mic.setAttribute("aria-pressed","false"); mic.setAttribute("aria-label","Start voice input");
    glyph.textContent="mic"; notify(message);
  }
  function stop(a) {
    if(active!==a || a.stopping)return;
    a.stopping=true; clearTimeout(a.timer); notify("Finishing transcript…");
    a.stopTimer=setTimeout(()=>{
      finish(a,a.hasText?"Review your transcript, then press Send.":"No speech detected. Try again.");
      try{a.r.abort();}catch{}
    },5000);
    try{a.r.stop();}catch{
      finish(a,a.hasText?"Review your transcript, then press Send.":"No speech detected. Try again.");
      try{a.r.abort();}catch{}
    }
  }
  function discard() {
    const a=active; if(!a)return;
    finish(a,"Recording cancelled. Your original draft is restored.",true);
    try{a.r.abort();}catch{}
  }
  cancel.onclick=discard;
  mic.onclick=()=>{
    if(active){stop(active);return;}
    if(isBusy||isMutating){notify("Please wait for the current request.");return;}
    if(!Recognition||!window.isSecureContext){
      notify("Voice input needs a supported browser and a secure page. Try Chrome or type your request.");return;
    }
    try{
      if(!sessionStorage.getItem("twiggy_voice_notice")){
        if(!window.confirm("Voice input uses your browser's speech service, which may process audio online. Review the transcript before sending. Continue?"))return;
        sessionStorage.setItem("twiggy_voice_notice","1");
      }
    }catch{
      if(!window.confirm("Your browser's speech service may process audio online. Continue?"))return;
    }
    let r; try{r=new Recognition();}catch{notify("Voice recognition could not start. Try typing.");return;}
    const a={r,original:field.value,readOnly:field.readOnly,hasText:false,stopping:false};
    active=a; r.lang=lang.value; r.continuous=false; r.interimResults=true;
    field.readOnly=true; lang.disabled=true; cancel.hidden=false;
    mic.setAttribute("aria-pressed","true"); mic.setAttribute("aria-label","Stop voice input");
    glyph.textContent="stop"; notify("Requesting microphone access…");
    r.onstart=()=>{if(active===a&&!a.stopping)notify("Listening… Speak now.");};
    r.onresult=(e)=>{
      if(active!==a)return;
      const parts=Array.from(e.results).map(item=>item[0].transcript).join(" ").trim();
      if(!parts)return;
      a.hasText=true;
      field.value=((a.original.trimEnd()?a.original.trimEnd()+" ":"")+parts).slice(0,field.maxLength>0?field.maxLength:2000);
      if(!a.stopping)notify("Listening… Transcript updates live.");
    };
    r.onerror=(e)=>{
      if(active!==a)return;
      const messages={
        "not-allowed":"Microphone permission denied. Allow it in browser settings and try again.",
        "service-not-allowed":"Speech service is blocked in this browser. Try Chrome or type.",
        "audio-capture":"No microphone detected. Connect a microphone and try again.",
        "network":"Speech service network error. Check your connection or type.",
        "no-speech":"No speech detected. Try speaking closer to the microphone.",
        "language-not-supported":"Selected speech language is unavailable. Try another.",
        "aborted":"Recording stopped."
      };
      finish(a,(messages[e.error]||"Speech recognition failed. Try again.")+(a.hasText?" Review the partial draft before sending.":""));
      try{r.abort();}catch{}
    };
    r.onend=()=>finish(a,a.hasText?"Review your transcript, then press Send.":"No speech detected. Try again.");
    a.timer=setTimeout(()=>stop(a),45000);
    try{r.start();}catch{finish(a,"Microphone could not start. Check permissions or try typing.");}
  };
  composer.addEventListener("submit",e=>{
    if(active){e.preventDefault();e.stopImmediatePropagation();stop(active);}
  },true);
  document.addEventListener("visibilitychange",()=>{if(document.hidden)discard();});
  window.addEventListener("pagehide",discard);
})();
