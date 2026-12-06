export const MAX_IMAGES = 10;
const MAX_SIDE = 2048;
const MAX_B64 = 8_000_000;
const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

export interface PreparedImage {
  key: string;
  name: string;
  dataUrl: string;
}

export class ImageRejected extends Error {}

function isHeic(file: File) {
  return /heic|heif/i.test(file.type) || /\.(heic|heif)$/i.test(file.name);
}

async function isAnimated(file: File): Promise<boolean> {
  const head = new Uint8Array(await file.slice(0, 64 * 1024).arrayBuffer());
  const text = new TextDecoder("latin1").decode(head);
  if (file.type === "image/png") return text.includes("acTL");
  if (file.type === "image/webp") return text.includes("ANIM");
  return false;
}

function loadImage(file: File): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new ImageRejected("This image could not be read. Use a JPEG, PNG, or WebP image."));
    };
    img.src = url;
  });
}

/** Validate, downscale to 2048px on the long side, and re-encode as a JPEG data URL. */
export async function prepareImage(file: File): Promise<PreparedImage> {
  if (isHeic(file)) throw new ImageRejected("HEIC photos aren't supported. Export it as JPEG first.");
  if (!ACCEPTED.includes(file.type)) throw new ImageRejected("Use a JPEG, PNG, or WebP image.");
  if (await isAnimated(file)) throw new ImageRejected("This image is animated. Upload a still frame instead.");

  const img = await loadImage(file);
  const scale = Math.min(1, MAX_SIDE / Math.max(img.naturalWidth, img.naturalHeight));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
  canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);

  let quality = 0.85;
  let dataUrl = canvas.toDataURL("image/jpeg", quality);
  while (dataUrl.length > MAX_B64 && quality > 0.4) {
    quality -= 0.15;
    dataUrl = canvas.toDataURL("image/jpeg", quality);
  }
  if (dataUrl.length > MAX_B64) throw new ImageRejected("This image is too large. Keep each photo at or below 6 MB.");
  return { key: crypto.randomUUID(), name: file.name, dataUrl };
}
