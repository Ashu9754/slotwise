import { api, Offline } from "./api.js";

const KEY = "slotwise.unsent";

// region: queue
// Checking guests in is a PUT: sending it twice has the effect of sending it once.
// That is what makes it safe to keep a copy here and try again later.
const load = () => JSON.parse(localStorage.getItem(KEY) ?? "{}");
const store = (items) => localStorage.setItem(KEY, JSON.stringify(items));

export const waiting = () => Object.keys(load()).length;

export async function save(slotId, heldOn, marks) {
  const items = load();
  items[`${slotId}/${heldOn}`] = { slotId, heldOn, marks };
  store(items);
  return flush();
}

export async function flush() {
  for (const [key, { slotId, heldOn, marks }] of Object.entries(load())) {
    try {
      await api(`/slots/${slotId}/visits`,
        { method: "PUT", body: { held_on: heldOn, marks } });
    } catch (error) {
      if (error instanceof Offline || error.status >= 500) return false;
      forget(key); // the server refused it for good: keeping it cannot help
      throw error;
    }
    forget(key);
  }
  return true;
}

function forget(key) {
  const items = load();
  delete items[key];
  store(items);
}
// endregion
