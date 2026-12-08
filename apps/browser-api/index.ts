import { boolean, defineApp, object, query, router, string } from "apps";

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
  { description: "Open a persistent background tab", input: object({ url: string(), client: string().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/tabs", { action: "open", url: input.url, client: input.client ?? "default" }),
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
  { description: "Return a bounded DOM outline with element refs", input: object({ tab_id: string(), client: string().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/snapshot", { tab_id: input.tab_id, client: input.client ?? "default" }),
);
export const input = query(
  { description: "Act on a snapshot ref", input: object({ tab_id: string(), action: string(), ref: string(), value: string().optional(), client: string().optional() }), output: Out },
  async (ctx, input) => call(ctx, "/input", { tab_id: input.tab_id, action: input.action, ref: input.ref, value: input.value, client: input.client ?? "default" }),
);

export default defineApp({}, { tools: router({ status, fetchPage, tabsOpen, tabsList, tabsClose, evalJs, waitFor, snapshot, input }) });