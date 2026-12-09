import assert from "node:assert/strict";
import test from "node:test";

import { formatEntities, mask, normalizeSettings, restore, validateSettings } from "./logic.js";

const baseUrl = process.env.LICHINA_BASE ?? "http://127.0.0.1:18791";
const settings = normalizeSettings({
  baseUrl,
  token: process.env.LICHINA_TOKEN ?? "dev",
  dossier: "",
});

test("mask hides the values and reports counts", async () => {
  const result = await mask(settings, "Клиент Петров Иван Сергеевич, ИНН 7707083893");
  assert.ok(!result.masked.includes("Петров"), result.masked);
  assert.ok(!result.masked.includes("7707083893"), result.masked);
  assert.equal(result.entities.PER, 1);
  assert.equal(result.entities.INN, 1);
});

test("roundtrip restores the original text", async () => {
  const text = "ИНН 7707083893, карта 4276 1234 5678 9012";
  const masked = await mask(settings, text);
  const back = await restore(settings, masked.masked);
  assert.equal(back.text, text);
});

test("same value keeps the same surrogate", async () => {
  const first = await mask(settings, "Петров Иван Сергеевич");
  const second = await mask(settings, "Звонил Петров Иван Сергеевич");
  assert.ok(second.masked.endsWith(first.masked), `${second.masked} vs ${first.masked}`);
});

test("bad token is rejected", async () => {
  const broken = { ...settings, token: "nope" };
  await assert.rejects(() => mask(broken, "ИНН 7707083893"), /unknown token|401/i);
});

test("explicit foreign dossier is rejected", async () => {
  const wrong = { ...settings, dossier: "someone-else" };
  await assert.rejects(() => mask(wrong, "ИНН 7707083893"), /dossier/i);
});

test("settings validation", () => {
  assert.match(validateSettings({ baseUrl: "", token: "t" }), /адрес/i);
  assert.match(validateSettings({ baseUrl: "127.0.0.1:8787", token: "t" }), /http/);
  assert.match(validateSettings({ baseUrl: "http://x", token: "" }), /токен/i);
  assert.equal(validateSettings({ baseUrl: "http://x", token: "t" }), null);
});

test("entity formatting is stable", () => {
  assert.equal(formatEntities({ PER: 2, INN: 1 }), "INN×1, PER×2");
  assert.equal(formatEntities({}), "ничего не найдено");
});
