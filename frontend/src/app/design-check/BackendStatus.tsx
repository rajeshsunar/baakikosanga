"use client";

import { useEffect, useState } from "react";
import { API_URL, apiGet } from "@/lib/api";
import type { HealthResponse } from "@/types/api";

type State =
  | { kind: "loading" }
  | { kind: "ok"; health: HealthResponse }
  | { kind: "error"; message: string };

export function BackendStatus() {
  const [state, setState] = useState<State>({ kind: "loading" });

  useEffect(() => {
    apiGet<HealthResponse>("/health")
      .then((health) => setState({ kind: "ok", health }))
      .catch((error: unknown) =>
        setState({ kind: "error", message: error instanceof Error ? error.message : String(error) }),
      );
  }, []);

  if (state.kind === "loading") {
    return <p className="text-body text-ink-muted">Checking {API_URL}/health …</p>;
  }
  if (state.kind === "error") {
    return (
      <p role="alert" className="text-body text-error-600">
        Backend unreachable at {API_URL} — {state.message}
      </p>
    );
  }
  const { health } = state;
  return (
    <dl className="tabular mt-2 grid grid-cols-2 gap-1 text-body">
      <dt className="text-ink-muted">API</dt>
      <dd className="text-sage-500">connected · v{health.version}</dd>
      <dt className="text-ink-muted">Environment</dt>
      <dd>{health.environment}</dd>
      <dt className="text-ink-muted">Database</dt>
      <dd className={health.database === "ok" ? "text-sage-500" : "text-error-600"}>{health.database}</dd>
    </dl>
  );
}
