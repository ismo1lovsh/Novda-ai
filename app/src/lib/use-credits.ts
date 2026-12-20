import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback } from 'react';

import { api, type Credits } from './api';
import { useApp } from './store';

export function useCredits() {
  const { deviceId } = useApp();
  const qc = useQueryClient();
  const q = useQuery({
    queryKey: ['credits', deviceId],
    queryFn: () => api.credits(deviceId),
    enabled: !!deviceId,
    staleTime: 15_000,
  });
  const set = useCallback((c: Credits | null | undefined) => {
    if (c) qc.setQueryData(['credits', deviceId], c);
  }, [qc, deviceId]);
  return { credits: q.data ?? null, setCredits: set, refetch: q.refetch };
}
