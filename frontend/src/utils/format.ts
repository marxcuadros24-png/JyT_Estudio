/** Formateo de strings decimales del servidor SIN conversión a float (IEEE-754). */
export function formatMoney(value: string | null | undefined, moneda: "PEN" | "USD" = "PEN"): string {
  const symbol = moneda === "USD" ? "US$ " : "S/ ";
  if (!value) return `${symbol}0.00`;
  const trimmed = value.trim();
  const negative = trimmed.startsWith("-");
  const unsigned = negative ? trimmed.slice(1) : trimmed;
  const [rawInt = "0", rawDec = ""] = unsigned.split(".");
  const digits = rawInt.replace(/\D/g, "") || "0";
  const normalizedInt = digits.replace(/^0+(?=\d)/, "");
  const withCommas = normalizedInt.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const dec = (rawDec.replace(/\D/g, "") + "00").slice(0, 2);
  return `${negative ? "-" : ""}${symbol}${withCommas}.${dec}`;
}

export function isNonZeroDecimal(value: string | null | undefined): boolean {
  if (!value) return false;
  return /[1-9]/.test(value);
}

export function formatDateTime(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("es-PE", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
