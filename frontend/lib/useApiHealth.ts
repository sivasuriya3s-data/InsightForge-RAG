"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { fetchDeps, fetchHealth, type DepCheck } from "./api";

export type ApiState = "checking" | "online" | "offline";

export type ApiHealth = {
  state: ApiState;
  deps: DepCheck[] | null;
  failing: DepCheck[];
  refresh: () => void;
};

/** Fast liveness poll for the API plus a slower probe of every backing service. */
export function useApiHealth(): ApiHealth {
  const [state, setState] = useState<ApiState>("checking");
  const [deps, setDeps] = useState<DepCheck[] | null>(null);
  const alive = useRef(true);

  const checkLive = useCallback(async () => {
    try {
      await fetchHealth();
      if (alive.current) setState("online");
      return true;
    } catch {
      if (alive.current) {
        setState("offline");
        setDeps(null);
      }
      return false;
    }
  }, []);

  const checkDeps = useCallback(async () => {
    try {
      const report = await fetchDeps();
      if (alive.current) setDeps(report.checks);
    } catch {
      /* liveness poll owns the offline state */
    }
  }, []);

  const refresh = useCallback(() => {
    void checkLive().then((ok) => {
      if (ok) void checkDeps();
    });
  }, [checkLive, checkDeps]);

  useEffect(() => {
    alive.current = true;
    refresh();
    const live = setInterval(() => void checkLive(), 8000);
    const slow = setInterval(() => void checkDeps(), 30000);
    return () => {
      alive.current = false;
      clearInterval(live);
      clearInterval(slow);
    };
  }, [refresh, checkLive, checkDeps]);

  return { state, deps, failing: (deps ?? []).filter((d) => !d.ok), refresh };
}
