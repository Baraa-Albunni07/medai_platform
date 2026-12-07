import { searchCatalog } from "@/lib/api";

// Proxy for the code search fields: the browser asks Next.js, Next.js asks the
// backend. Keeps the backend off the public surface, like every other call.

const CATALOGS = new Set([
  "conditions",
  "medications",
  "allergies",
  "labs",
  "encounter_types",
  "careplan_activities",
]);

export async function GET(request: Request, context: RouteContext<"/api/catalog/[name]">) {
  const { name } = await context.params;
  if (!CATALOGS.has(name)) return Response.json({ detail: "Unknown catalog" }, { status: 404 });
  const q = (new URL(request.url).searchParams.get("q") ?? "").slice(0, 100);
  try {
    return Response.json(await searchCatalog(name, q));
  } catch {
    return Response.json({ detail: "Catalog unavailable" }, { status: 502 });
  }
}
