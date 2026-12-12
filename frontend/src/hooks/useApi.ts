"use client";

import { useCallback } from "react";
import { useSession } from "@/components/auth/SessionProvider";
import { apiRequest } from "@/lib/api";

type Options = Omit<Parameters<typeof apiRequest>[1], "token">;

/** Backend calls as the signed-in user. */
export function useApi() {
  const { getToken } = useSession();
  return useCallback(
    async <T,>(path: string, options: Options = {}) => apiRequest<T>(path, { ...options, token: await getToken() }),
    [getToken],
  );
}
