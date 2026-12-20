/**
 * JShShIR (PINFL) saqlash — telefonda: expo-secure-store (iOS Keychain / Android Keystore bilan shifrlangan).
 * Hech qachon AsyncStorage'ga, logga yoki serverga (AI'ga) yozilmaydi.
 */
import * as SecureStore from 'expo-secure-store';

const KEY = 'novda.pin.v1';

export async function savePin(pin: string | null | undefined): Promise<void> {
  try {
    if (pin) await SecureStore.setItemAsync(KEY, pin, { keychainAccessible: SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY });
    else await SecureStore.deleteItemAsync(KEY);
  } catch {
    // saqlab bo'lmasa — umuman saqlamaymiz (xavfsizroq)
  }
}

export async function deletePin(): Promise<void> {
  try {
    await SecureStore.deleteItemAsync(KEY);
  } catch {
    // e'tiborsiz
  }
}

export const pinStorage = 'secure-store' as const;
