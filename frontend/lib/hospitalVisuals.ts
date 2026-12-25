import { Hospital, AdminHospitalRecord } from "@/types";

type HospitalImageTarget = Pick<
  Hospital,
  "id" | "name" | "city" | "hospital_type" | "hospital_code" | "image_url" | "dataset_hospital_id" | "place_id"
> | Pick<
  AdminHospitalRecord,
  "id" | "name" | "city" | "hospital_type" | "hospital_code" | "image_url"
>;

function hashString(input: string): number {
  let hash = 2166136261;
  for (let i = 0; i < input.length; i += 1) {
    hash ^= input.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

function escapeXml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

export function fallbackHospitalPhoto(identifier: string | number): string {
  const text = String(identifier || "hospital");
  const lock = (hashString(text) % 2_000_000_000) + 1;
  return `https://loremflickr.com/1200/800/hospital,medical-building/all?lock=${lock}&hospital=${encodeURIComponent(text)}`;
}

export function getHospitalPhotoUrl(hospital: HospitalImageTarget): string {
  if (hospital.image_url && hospital.image_url.trim()) {
    return hospital.image_url.trim();
  }
  const datasetId = "dataset_hospital_id" in hospital ? hospital.dataset_hospital_id : undefined;
  const placeId = "place_id" in hospital ? hospital.place_id : undefined;
  return fallbackHospitalPhoto(datasetId || hospital.hospital_code || placeId || hospital.id);
}

const PALETTES: Array<[string, string, string]> = [
  ["#082f49", "#0369a1", "#2dd4bf"],
  ["#0f172a", "#0f766e", "#38bdf8"],
  ["#172554", "#1d4ed8", "#5eead4"],
  ["#134e4a", "#0284c7", "#67e8f9"],
  ["#1e1b4b", "#0e7490", "#34d399"],
  ["#0c4a6e", "#0d9488", "#93c5fd"],
];

export function getHospitalSvgFallback(hospital: HospitalImageTarget): string {
  const key = String(hospital.hospital_code || hospital.id || hospital.name || "hospital");
  const h = hashString(key);
  const [bg1, bg2, accent] = PALETTES[h % PALETTES.length];
  const code = escapeXml(String(hospital.hospital_code || `H-${hospital.id}`).slice(0, 14));
  const rawName = (hospital.name || "Medical Center").trim();
  const shortName = escapeXml(rawName.length > 34 ? `${rawName.slice(0, 31)}...` : rawName);
  const cityText = escapeXml(
    [hospital.city, hospital.hospital_type].filter(Boolean).join(" • ").slice(0, 44) || "Healthcare Facility"
  );
  const windowCols = 3 + (h % 3);

  let windowsSvg = "";
  for (let row = 0; row < 3; row += 1) {
    for (let col = 0; col < windowCols; col += 1) {
      const x = 445 + col * 36;
      const y = 138 + row * 34;
      windowsSvg += `<rect x="${x}" y="${y}" width="20" height="18" rx="3" fill="rgba(255,255,255,0.22)"/>`;
    }
  }

  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 500" width="800" height="500">
  <defs>
    <linearGradient id="g" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="${bg1}"/>
      <stop offset="60%" stop-color="${bg2}"/>
      <stop offset="100%" stop-color="${accent}" stop-opacity="0.7"/>
    </linearGradient>
  </defs>
  <rect width="800" height="500" fill="url(#g)"/>
  <circle cx="690" cy="85" r="140" fill="${accent}" fill-opacity="0.16"/>
  <rect x="420" y="95" width="290" height="310" rx="16" fill="rgba(15,23,42,0.42)" stroke="rgba(255,255,255,0.18)"/>
  <rect x="520" y="55" width="90" height="40" rx="8" fill="rgba(15,23,42,0.55)" stroke="rgba(255,255,255,0.22)"/>
  <rect x="559" y="63" width="12" height="24" rx="2" fill="${accent}"/>
  <rect x="553" y="69" width="24" height="12" rx="2" fill="${accent}"/>
  ${windowsSvg}
  <rect x="525" y="290" width="80" height="115" rx="8" fill="rgba(255,255,255,0.16)"/>
  <rect x="48" y="56" width="140" height="32" rx="16" fill="rgba(255,255,255,0.16)"/>
  <text x="118" y="77" text-anchor="middle" font-family="system-ui,Segoe UI,sans-serif" font-size="14" font-weight="700" fill="#ffffff">${code}</text>
  <text x="48" y="340" font-family="system-ui,Segoe UI,sans-serif" font-size="28" font-weight="800" fill="#ffffff">${shortName}</text>
  <text x="48" y="376" font-family="system-ui,Segoe UI,sans-serif" font-size="16" font-weight="600" fill="${accent}">${cityText}</text>
</svg>`;

  return `data:image/svg+xml;charset=UTF-8,${encodeURIComponent(svg)}`;
}

export function applyHospitalImageFallback(
  event: React.SyntheticEvent<HTMLImageElement>,
  hospital: HospitalImageTarget
): void {
  const img = event.currentTarget;
  if (img.dataset.fallbackApplied === "1") return;
  img.dataset.fallbackApplied = "1";
  img.src = getHospitalSvgFallback(hospital);
}
