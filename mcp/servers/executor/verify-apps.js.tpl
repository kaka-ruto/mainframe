// Template. Rendered by verify-apps.sh from verify.json; no personal values here.
const results = [];
const test = async (name, fn) => {
  try { results.push({ app: name, ok: true, detail: JSON.stringify(await fn()).slice(0, 180) }); }
  catch (e) { results.push({ app: name, ok: false, detail: String(e && e.message || e).slice(0, 240) }); }
};
const textOf = (r) => { const b = r && Array.isArray(r.content) && r.content[0]; return b && b.text ? b.text : ""; };

await test("executor", async () => (await tools.executor.appManagement.list({})).length);
await test("cve-now", async () => {
  const r = await tools["cve-now"].execute({ name: "entities.search", arguments: { q: "CVE-2024-3094", limit: 1 } });
  return { found: !!(r && r.structuredContent && r.structuredContent.items) };
});
await test("cloudflare", async () => {
  const r = await tools.cloudflare.zones_list({ accountId: "__CF_ACCOUNT_ID__", input: { query: { per_page: 1 } } });
  return { zones: JSON.parse(textOf(r)).result.length };
});
await test("cloudflare-docs", async () => {
  const r = await tools["cloudflare-docs"].search_cloudflare_documentation({ query: "Workers KV" });
  return { chars: textOf(r).length };
});
await test("web-search", async () => {
  const r = await tools["web-search"].web_search({ query: "executor.sh agents cloud", max_results: 2 });
  return { results: r.structuredContent.results.length };
});
await test("web-fetch", async () => {
  const r = await tools["web-fetch"].fetch_url_as_markdown({ url: "https://example.com" });
  return { status: r.structuredContent.http_status, chars: r.structuredContent.content.length };
});
await test("infisical", async () => {
  const r = await tools.infisical["list-secrets"]({ projectId: "__INFISICAL_PROJECT_ID__", environmentSlug: "__INFISICAL_ENV__", secretPath: "__INFISICAL_PATH__" });
  const parsed = JSON.parse(textOf(r));
  return { count: Array.isArray(parsed.secrets) ? parsed.secrets.length : "unknown" };
});
await test("bitwarden", async () => {
  const r = await tools.bitwarden.status({});
  return { status: JSON.parse(textOf(r)).status };
});
await test("agent-reach-x", async () => {
  const r = await tools["agent-reach"].x_read({ url: "https://x.com/opencode" });
  const parsed = JSON.parse(textOf(r));
  return { ok: parsed.ok === true && (parsed.value?.text || "").length > 500, chars: (parsed.value?.text || "").length };
});
await test("agent-reach", async () => {
  const r = await tools["agent-reach"].channels({});
  const parsed = JSON.parse(textOf(r));
  return { channels: Array.isArray(parsed.channels) ? parsed.channels.length : "unknown" };
});
await test("browse", async () => {
  const r = await tools.browse.status({});
  return { connected: r.structuredContent.connected, pairing: r.structuredContent.pairingState };
});
return results;