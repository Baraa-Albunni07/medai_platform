import "server-only";

import { notFound } from "next/navigation";

import { NotFoundError } from "@/lib/api";

/** Await backend requests for a record view; an unknown patient renders the 404 page. */
export async function orNotFound<T>(request: Promise<T>): Promise<T> {
  try {
    return await request;
  } catch (error) {
    if (error instanceof NotFoundError) notFound();
    throw error;
  }
}
