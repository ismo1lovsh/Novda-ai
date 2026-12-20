import { useEffect, useRef, type ComponentType, type Ref } from 'react';
import { View } from 'react-native';
import { WebView } from 'react-native-webview';

// react-native-webview turlari RN 0.88 bilan to'liq mos emas (props `never` bo'lib qoladi) — kerakli qismini o'zimiz yozamiz.
type WebViewHandle = { injectJavaScript: (js: string) => void };
type WebViewLikeProps = {
  ref?: Ref<WebViewHandle>;
  source: { uri: string };
  originWhitelist?: string[];
  javaScriptEnabled?: boolean;
  domStorageEnabled?: boolean;
  setSupportMultipleWindows?: boolean;
  onMessage?: (e: { nativeEvent: { data: string } }) => void;
  style?: object;
};
const WV = WebView as unknown as ComponentType<WebViewLikeProps>;

export type MapMessage =
  | { type: 'ready' }
  | { type: 'point'; lat: number; lon: number; district_id?: string | null }
  | { type: 'ask'; lat: number; lon: number; district?: string | null }
  | { type: 'engine'; engine: 'yandex' | 'leaflet'; version?: '3.0' | '2.1'; reason?: string | null }
  | { type: 'pano'; lat: number; lon: number; name?: string | null }
  | { type: 'pano_status'; status: string; distance_m?: number }
  | { type: 'near_start' }
  | { type: 'near_found'; n: number }
  | { type: 'near_done'; ok: boolean; exact: number; approx: number };

export type MapCommand = { nonce: number; msg: Record<string, unknown> };

/** Telefon: serverdagi /map yoki /pano sahifasi WebView ichida (Yandex 3D yoki zaxira Leaflet). */
export function MapFrame({ url, onMessage, height = 360, command }: {
  url: string; onMessage?: (m: MapMessage) => void; height?: number | '100%'; command?: MapCommand | null;
}) {
  const ref = useRef<WebViewHandle>(null);
  useEffect(() => {
    if (command && ref.current) {
      ref.current.injectJavaScript(`window.novdaReceive && window.novdaReceive(${JSON.stringify(command.msg)}); true;`);
    }
  }, [command]);
  return (
    <View style={{ height, width: '100%', borderRadius: 14, overflow: 'hidden' }}>
      <WV
        ref={ref}
        source={{ uri: url }}
        originWhitelist={['*']}
        javaScriptEnabled
        domStorageEnabled
        setSupportMultipleWindows={false}
        onMessage={(e) => {
          try {
            onMessage?.(JSON.parse(e.nativeEvent.data) as MapMessage);
          } catch {
            // e'tiborsiz
          }
        }}
        style={{ flex: 1, backgroundColor: 'transparent' }}
      />
    </View>
  );
}
