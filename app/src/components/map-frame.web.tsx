import { useEffect, useRef } from 'react';
import { View } from 'react-native';

import type { MapCommand, MapMessage } from './map-frame';

export type { MapCommand, MapMessage } from './map-frame';

/** Web: serverdagi /map yoki /pano sahifasi iframe ichida. Xabarlar postMessage orqali. */
export function MapFrame({ url, onMessage, height = 360, command }: {
  url: string; onMessage?: (m: MapMessage) => void; height?: number | '100%'; command?: MapCommand | null;
}) {
  const ref = useRef<HTMLIFrameElement>(null);
  const cb = useRef(onMessage);
  useEffect(() => {
    cb.current = onMessage;
  }, [onMessage]);

  useEffect(() => {
    const h = (e: MessageEvent) => {
      if (ref.current && e.source !== ref.current.contentWindow) return;
      const d = e.data as { novda?: boolean; payload?: MapMessage };
      if (d && d.novda && d.payload) cb.current?.(d.payload);
    };
    window.addEventListener('message', h);
    return () => window.removeEventListener('message', h);
  }, []);

  useEffect(() => {
    if (command && ref.current?.contentWindow) {
      ref.current.contentWindow.postMessage({ novdaIn: true, payload: command.msg }, '*');
    }
  }, [command]);

  return (
    <View style={{ height, width: '100%', borderRadius: 14, overflow: 'hidden' }}>
      <iframe ref={ref} src={url} title="map" allow="fullscreen; geolocation"
        style={{ border: 0, width: '100%', height: '100%' }} />
    </View>
  );
}
