import { api } from "./api.js";
import { flush, save, waiting } from "./queue.js";

const main = document.getElementById("main");
const nav = document.getElementById("nav");
const status = document.getElementById("status");
const today = () => new Date().toLocaleDateString("en-CA"); // local YYYY-MM-DD

// region: element
/** Build an element. Text becomes a text node, so data can never become HTML. */
function el(tag, attributes = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) {
    if (name.startsWith("on")) node.addEventListener(name.slice(2), value);
    else if (value === true) node.setAttribute(name, "");
    else if (value !== false && value != null) node.setAttribute(name, value);
  }
  node.append(...children.flat());
  return node;
}
// endregion

function say(text) {
  status.textContent = text;
  clearTimeout(say.timer);
  say.timer = setTimeout(() => { status.textContent = ""; }, 5000);
}

const message = (text, label, action, tone = "") =>
  el("div", { class: `message ${tone}` }, el("p", {}, text),
    label ? el("button", { onclick: action }, label) : "");

// region: show
/** Every page passes through here, so none can forget to load or to fail. */
async function show(title, load, draw) {
  const current = (show.turn = (show.turn ?? 0) + 1);
  const heading = el("h1", {}, title);
  const slow = setTimeout(
    () => main.replaceChildren(heading, el("p", {}, "Loading…")), 300);
  try {
    const data = await load();
    if (current !== show.turn) return; // the user has already moved on
    main.replaceChildren(heading, ...[draw(data)].flat());
  } catch (error) {
    if (current !== show.turn) return;
    if (error.status === 401) return signIn();
    main.replaceChildren(heading, message(error.message, "Try again",
      () => show(title, load, draw), "danger"));
  } finally {
    clearTimeout(slow);
  }
}
// endregion

function signIn() {
  nav.hidden = true;
  const problem = el("p", { role: "alert" });
  const field = (label, name, type, autocomplete) => [
    el("label", { for: name }, label),
    el("input", { id: name, name, type, autocomplete, required: true })];
  const form = el("form", {
    onsubmit: async (event) => {
      event.preventDefault();
      const { email, password } = Object.fromEntries(new FormData(form));
      const button = form.querySelector("button");
      button.disabled = true;
      try {
        await api("/sessions",
          { method: "POST", body: { email, password, org_id: 1 } });
        route();
      } catch (error) {
        problem.textContent = error.message;
      } finally {
        button.disabled = false;
      }
    },
  }, ...field("Email", "email", "email", "username"),
  ...field("Password", "password", "password", "current-password"),
  problem, el("button", {}, "Sign in"));
  main.replaceChildren(el("h1", {}, "Sign in"), form);
}

// region: check-in
const CHOICES = { arrived: "Arrived", late: "Late", missed: "Missed" };

function guestRow({ booking_id: id, name }) {
  return el("fieldset", {}, el("legend", {}, name),
    el("div", { class: "choice" }, Object.entries(CHOICES).map(([value, text]) =>
      el("label", {},
        el("input", { type: "radio", name: id, value, required: true }),
        el("span", {}, text)))));
}

function checkInForm({ slots, slotId, guests }) {
  const slot = el("select", { id: "slot", onchange: () => checkIn(slot.value) },
    slots.map((b) => el("option",
      { value: b.id, selected: b.id === slotId }, b.name)));
  const day = el("input", { id: "day", type: "date", value: today(), max: today() });
  const pick = el("div", { class: "pair" },
    el("div", {}, el("label", { for: "slot" }, "Slot"), slot),
    el("div", {}, el("label", { for: "day" }, "Date"), day));
  if (guests.length === 0) {
    return [pick, message("Nobody has booked this slot yet.")];
  }
  const count = el("span", {}, `0 of ${guests.length} marked`);
  const form = el("form", {
    onchange: () => {
      const marked = form.querySelectorAll(":checked").length;
      count.textContent = `${marked} of ${guests.length} marked`;
    },
    onsubmit: async (event) => {
      event.preventDefault();
      try {
        const sent = await save(slotId, day.value,
          Object.fromEntries(new FormData(form)));
        say(sent ? "Check-in saved."
          : "Saved on this phone. It will be sent when you are online.");
      } catch (error) {
        say(error.message);
      }
    },
  }, guests.map(guestRow),
  el("div", { class: "bar" }, count, el("button", {}, "Save check-in")));
  return [pick, form];
}

function checkIn(wanted) {
  show("Check-in", async () => {
    const slots = await api("/slots");
    const slotId = Number(wanted) || slots[0]?.id;
    const guests = slotId ? await api(`/slots/${slotId}/roster`) : [];
    return { slots, slotId, guests };
  }, (data) => (data.slots.length ? checkInForm(data)
    : message("No slots yet. The owner can create the first one.")));
}
// endregion

function followUp() {
  show("Guests to follow up", () => api("/guests/missing"), (rows) => (rows.length
    ? el("table", {},
      el("thead", {}, el("tr", {}, el("th", {}, "Guest"),
        el("th", { class: "number" }, "Came"),
        el("th", { class: "number" }, "Dates"))),
      el("tbody", {}, rows.map((r) => el("tr", {}, el("td", {}, r.name),
        el("td", { class: "number" }, `${Math.round(r.rate * 100)}%`),
        el("td", { class: "number" }, String(r.held))))))
    : message("Every regular came at least 75% of the time.")));
}

function route() {
  const page = location.hash === "#follow-up" ? "follow-up" : "check-in";
  nav.hidden = false;
  for (const link of nav.children) {
    if (link.hash === `#${page}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (page === "follow-up") followUp();
  else checkIn();
}

async function sendWaiting() {
  if (waiting() && await flush().catch(() => false)) say("Check-in saved.");
}

addEventListener("hashchange", () => { route(); main.focus(); });
addEventListener("online", sendWaiting);
route();
sendWaiting();
