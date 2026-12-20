/**
 * «Mening yonimda» savolini tanish: «hozir turgan joyim atrofida nechta dorixona bor», «yaqin atrofimda dorixona»,
 * «аптеки рядом со мной». Bunday savol AI'ga yuborilmaydi: qurilma joylashuvi so'raladi va baza qidiriladi.
 */
const ME = [
  // o'zbekcha (lotin)
  /turgan\s+joy(im|imiz)/i,
  /hozirgi\s+joy(im|imiz)/i,
  /joylashuv(im|imiz)/i,
  /(atrof|yon|yaqin)(im|imiz)(da|dagi|ga)?(?![a-z])/i,
  /mening\s+(yon|atrof|yaqin)/i,
  // o'zbekcha (kirill)
  /турган\s+жой(им|имиз)/i,
  /жойлашув(им|имиз)/i,
  /(атроф|ён|яқин)(им|имиз)(да|даги|га)?(?![а-яёўқғҳ])/i,
  // ruscha
  /(рядом|около|возле|недалеко|поблизости|вокруг)\s+(со\s+|от\s+)?(мной|меня)/i,
  /где\s+я(\s+сейчас)?\s+нахожусь/i,
  /мо(ё|е|его|ему|им)\s+местоположени/i,
  /near\s+me/i,
];
const PHARMACY = /(dorixona|dorixon|apteka|аптек|дорихона|raqobatchi|рақобатчи|конкурент|pharmac)/i;

export function isNearMe(text: string): boolean {
  const t = text.trim();
  if (!t || t.length > 400) return false;
  return PHARMACY.test(t) && ME.some((re) => re.test(t));
}
