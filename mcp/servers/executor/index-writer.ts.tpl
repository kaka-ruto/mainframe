// Template for the opt-in Argo CD Writer Executor app.
// Rendered by deploy-writer-app.sh from apps-writer.json; no secret values here.
// Unlike the generic deploy-apps.sh template, EVERY tool is wrapped with an
// approval requirement, including read-only ones, so no write tool can run
// without an explicit human prompt at call time.
import { defineApp, withApprovals } from "apps";
import { mcpRouter } from "apps/mcp";
import { always } from "apps/operations/approval";

export default defineApp({}, async ({ signal, cache }) => ({
  tools: withApprovals(
    await mcpRouter({ url: __ARGO_WRITER_URL__, cache, signal }),
    () => always(),
  ),
}));
