import { formatEntities, mask, normalizeSettings, restore, validateSettings } from "./logic.js";

const $ = (id) => document.getElementById(id);
const fields = ["baseUrl", "token", "dossier"];

let settings = normalizeSettings();

async function load() {
  const stored = await chrome.storage.local.get("lichina");
  settings = normalizeSettings(stored.lichina);
  for (const field of fields) $(field).value = settings[field];
}

function save() {
  settings = normalizeSettings({
    baseUrl: $("baseUrl").value,
    token: $("token").value,
    dossier: $("dossier").value,
  });
  return chrome.storage.local.set({ lichina: settings });
}

function status(text, isError = false) {
  const el = $("status");
  el.textContent = text;
  el.className = isError ? "error" : "";
}

function busy(state) {
  for (const id of ["mask", "restore", "copy", "save"]) $(id).disabled = state;
}

async function run(action) {
  const problem = validateSettings(settings);
  if (problem) return status(problem, true);

  const text = $("input").value;
  if (!text.trim()) return status("Введите текст", true);

  busy(true);
  status("…");
  try {
    const result = action === "mask" ? await mask(settings, text) : await restore(settings, text);
    $("output").value = result.masked ?? result.text ?? "";
    status(action === "mask" ? `Заменено: ${formatEntities(result.entities)}` : "Восстановлено");
  } catch (error) {
    status(String(error.message ?? error), true);
  } finally {
    busy(false);
  }
}

$("mask").addEventListener("click", () => run("mask"));
$("restore").addEventListener("click", () => run("restore"));
$("copy").addEventListener("click", async () => {
  const text = $("output").value;
  if (!text) return status("Нечего копировать", true);
  await navigator.clipboard.writeText(text);
  status("Скопировано");
});
$("save").addEventListener("click", async () => {
  await save();
  status("Сохранено");
});

load();
