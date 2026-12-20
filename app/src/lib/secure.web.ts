/**
 * Web: brauzerda shifrlangan xavfsiz ombor yo'q — shuning uchun to'liq JShShIR umuman saqlanmaydi.
 * Ekranda faqat niqoblangan ko'rinish (3***********45) ishlatiladi.
 */
export async function savePin(_pin: string | null | undefined): Promise<void> {
  // ataylab hech narsa qilinmaydi
}

export async function deletePin(): Promise<void> {
  // saqlanmagan
}

export const pinStorage = 'none' as const;
