// Drives the real interface in Chrome. Needs Node 22+ and Chrome, nothing else.
//   node e2e/visits.mjs [folder for screenshots]
import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import assert from "node:assert/strict";

const shots = process.argv[2];
const port = 8000 + Math.floor(Math.random() * 900);
const work = mkdtempSync(join(tmpdir(), "slotwise-"));
const env = { ...process.env, DATABASE_URL: `sqlite:///${join(work, "demo.db").replaceAll("\\", "/")}`,
  APP_ENV: "development", AI_ENABLED: "false" };
const python = process.env.PYTHON ?? "python";
const chromePath = process.env.CHROME ?? [
  "C:/Program Files/Google/Chrome/Application/chrome.exe", "/usr/bin/google-chrome",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"].find(existsSync);
const children = [];
const start = (command, args) => {
  const child = spawn(command, args, { env, stdio: ["ignore", "ignore", "pipe"] });
  children.push(child);
  return child;
};
const pause = (ms) => new Promise((done) => setTimeout(done, ms));
async function until(check, what) {
  for (let i = 0; i < 100; i += 1) {
    const value = await Promise.resolve(check()).catch(() => null);
    if (value) return value;
    await pause(100);
  }
  throw new Error(`timed out waiting for ${what}`);
}

async function connect() {
  const chrome = start(chromePath, ["--headless", "--disable-gpu", "--no-first-run",
    "--remote-debugging-port=0", `--user-data-dir=${join(work, "chrome")}`, "about:blank"]);
  let log = "";
  chrome.stderr.on("data", (part) => { log += part; });
  const url = await until(() => log.match(/ws:\/\/[^\s]+/)?.[0], "Chrome");
  const { host } = new URL(url);
  const [page] = await until(async () => {
    const list = await (await fetch(`http://${host}/json`)).json();
    return list.filter((t) => t.type === "page").length ? list.filter((t) => t.type === "page") : null;
  }, "a page");
  const socket = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((done) => socket.addEventListener("open", done));
  let id = 0;
  const pending = new Map();
  socket.addEventListener("message", ({ data }) => {
    const reply = JSON.parse(data);
    pending.get(reply.id)?.(reply);
  });
  const send = (method, params = {}) => new Promise((done, fail) => {
    pending.set(id += 1, (r) => (r.error ? fail(new Error(r.error.message)) : done(r.result)));
    socket.send(JSON.stringify({ id, method, params }));
  });
  return { send, socket };
}

try {
  await new Promise((done, fail) => start(python, ["-m", "app.demo"]).on("exit", (code) => (code ? fail(new Error("demo data")) : done())));
  start(python, ["-m", "uvicorn", "app.main:create_app", "--factory", "--port", String(port), "--log-level", "warning"]);
  const site = `http://127.0.0.1:${port}`;
  await until(async () => (await fetch(`${site}/healthz`)).ok, "the server");
  const { send, socket } = await connect();
  const run = async (expression) => {
    const { result, exceptionDetails } = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? "page error");
    return result.value;
  };
  const sees = (text) => until(() => run(`document.body.innerText.includes(${JSON.stringify(text)})`), `"${text}"`);
  const size = (width, height) => send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 2, mobile: width < 600 });
  const shoot = async (name) => {
    if (!shots) return;
    const { data } = await send("Page.captureScreenshot", { format: "png" });
    writeFileSync(join(shots, `${name}.png`), Buffer.from(data, "base64"));
  };
  const click = (text) => run(`[...document.querySelectorAll("button, a")].find((b) => b.textContent.trim() === ${JSON.stringify(text)}).click()`);
  const signIn = async (email, password) => {
    await sees("Sign in");
    await run(`document.querySelector("#email").value = ${JSON.stringify(email)}; document.querySelector("#password").value = ${JSON.stringify(password)}`);
    await click("Sign in");
  };
  const network = (offline) => send("Network.emulateNetworkConditions", { offline, latency: 0, downloadThroughput: -1, uploadThroughput: -1 });

  await send("Page.enable");
  await send("Network.enable");
  await size(390, 760);
  await send("Page.navigate", { url: site });

  // region: journey
  await signIn("host@lotus.test", "wrong");
  await sees("Email or password is incorrect.");
  await signIn("host@lotus.test", "demo-only-password");
  await sees("0 of 16 marked");

  await run(`document.querySelectorAll("fieldset").forEach((row, i) =>
    row.querySelector(i === 3 ? "[value=missed]" : i === 5 ? "[value=late]"
      : "[value=arrived]").click())`);
  await sees("16 of 16 marked");
  await shoot("check-in");

  await network(true); // the signal is gone
  await click("Save check-in");
  await sees("Saved on this phone.");
  await shoot("offline");
  assert.equal(await run(`Object.keys(localStorage).length`), 1);

  await network(false);
  await run(`dispatchEvent(new Event("online"))`);
  await sees("Check-in saved.");
  assert.equal(await run(`localStorage.getItem("slotwise.unsent")`), "{}");
  // endregion

  await click("Follow up");
  await sees("Chirag Patel");
  await size(760, 520);
  await shoot("follow-up");

  await network(true);
  await run(`location.hash = "#check-in"`);
  await sees("No connection.");
  await run(`document.getElementById("status").textContent = ""`);
  await shoot("error");
  await network(false);
  await click("Try again");
  await sees("0 of 16 marked");

  // Every field has a name that a screen reader can announce.
  const unnamed = await run(`[...document.querySelectorAll("input, select, button")].filter((e) =>
    !(e.labels?.length || e.textContent.trim())).length`);
  assert.equal(unnamed, 0);
  const wide = await (await size(360, 640), run(`document.documentElement.scrollWidth`));
  assert.ok(wide <= 360, `page is ${wide}px wide on a 360px screen`);
  console.log("check-in journey passed");
  socket.close();
} catch (error) {
  console.error(error);
  process.exitCode = 1;
} finally {
  for (const child of children) child.kill();
  await pause(500);
  rmSync(work, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
}
