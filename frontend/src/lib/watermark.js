import { loadLocal, saveLocal } from "../api.js";

/** Default text on new videos and in the menu. Same text as DEFAULT_WATERMARK in app/schemas.py. */
export const WATERMARK = "Power by NEKOFLY";

const DONE = "xiaoer.watermark.v2";
const DRAFTS = ["auto", "text", "image", "long", "movie"].map((k) => `xiaoer.draft.${k}`);

/** Settings saved before there was a default hold an empty text. Fill it one time; clearing it later is respected. */
export function addWatermarkOnce() {
  if (loadLocal(DONE, false)) return;
  const fill = (brand) => (brand && !brand.watermark_text ? { ...brand, watermark_text: WATERMARK } : brand);
  const brand = loadLocal("xiaoer.brand", null);
  if (brand) saveLocal("xiaoer.brand", fill(brand));
  for (const key of DRAFTS) {
    const d = loadLocal(key, null);
    if (d?.options?.brand) saveLocal(key, { ...d, options: { ...d.options, brand: fill(d.options.brand) } });
  }
  saveLocal(DONE, true);
}
