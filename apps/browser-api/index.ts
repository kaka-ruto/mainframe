import { boolean, number, defineApp, object, query, router, string } from "apps";

const BASE = "http://127.0.0.1:19999";
const Out = object({ result: string() });

async function call(ctx, path, body) {
  const response = await ctx.fetch(BASE + path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  return { result: await response.text() };
}

export const status = query(
  { description: "Relay version, protocol and extension capabilities", input: object({}), output: Out },
  async ({ fetch }) => ({ result: await (await fetch(BASE + "/version")).text() }),
);
export const fetchPage = query(
  { description: "Fetch a URL as rendered HTML through the real browser", input: object({ url: string() }), output: Out },
  async (ctx, input) => call(ctx, "/fetch", { url: input.url }),
);
export const tabsOpen = query(
  { description: "Open a background tab; profile 'isolated' = incognito, read_only/keep_open set policy", input: object({ url: string(), client: string().optional(), profile: string().optional(), read_only: boolean().optional(), keep_open: boolean().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/tabs", { action: "open", url: input.url, client: input.client ?? "default", profile: input.profile, read_only: input.read_only ?? false, keep_open: input.keep_open ?? false }),
);
export const tabsList = query(
  { description: "List held tabs", input: object({ client: string().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/tabs", { action: "list", client: input.client ?? "default" }),
);
export const tabsClose = query(
  { description: "Close a held tab", input: object({ tab_id: string(), client: string().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/tabs", { action: "close", tab_id: input.tab_id, client: input.client ?? "default" }),
);
export const evalJs = query(
  { description: "Evaluate JavaScript in a held tab", input: object({ tab_id: string(), expression: string(), client: string().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/eval", { tab_id: input.tab_id, expression: input.expression, client: input.client ?? "default" }),
);
export const waitFor = query(
  { description: "Wait for a selector, text or load state in a held tab", input: object({ tab_id: string(), selector: string().optional(), text: string().optional(), client: string().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/wait_for", { tab_id: input.tab_id, selector: input.selector, text: input.text, client: input.client ?? "default" }),
);
export const snapshot = query(
  { description: "Role/name outline with refs and a generation (depth, within, find, interactive)", input: object({ tab_id: string(), client: string().optional(), within: string().optional(), find: string().optional(), depth: number().optional(), interactive: boolean().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/snapshot", { tab_id: input.tab_id, client: input.client ?? "default", within: input.within, find: input.find, depth: input.depth ?? 12, interactive: input.interactive ?? false }),
);
export const input = query(
  { description: "Act on a snapshot ref; pass generation to detect stale refs", input: object({ tab_id: string(), action: string(), ref: string(), value: string().optional(), generation: string().optional(), client: string().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/input", { tab_id: input.tab_id, action: input.action, ref: input.ref, value: input.value, generation: input.generation, client: input.client ?? "default" }),
);

export const screenshot = query(
  { description: "Capture a tab, element selector, or PDF", input: object({ tab_id: string(), format: string().optional(), selector: string().optional(), pdf: boolean().optional(), client: string().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/screenshot", { tab_id: input.tab_id, format: input.format ?? "png", selector: input.selector, pdf: input.pdf ?? false, client: input.client ?? "default" }),
);
export const console = query(
  { description: "Start, read or stop console capture on a held tab", input: object({ tab_id: string(), action: string(), client: string().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/console", { tab_id: input.tab_id, action: input.action, client: input.client ?? "default" }),
);
export const network = query(
  { description: "Start, read or stop network event capture on a held tab", input: object({ tab_id: string(), action: string(), client: string().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/network", { tab_id: input.tab_id, action: input.action, client: input.client ?? "default" }),
);
export default defineApp({}, { tools: router({ status, fetchPage, tabsOpen, tabsList, tabsClose, evalJs, waitFor, snapshot, input, screenshot, console, network }) });