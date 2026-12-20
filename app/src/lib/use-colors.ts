import { useApp } from './store';
import { palette, useResolvedScheme, type Colors } from './theme';

export function useScheme(): 'light' | 'dark' {
  const { settings } = useApp();
  return useResolvedScheme(settings.theme);
}

export function useColors(): Colors {
  return palette[useScheme()];
}
