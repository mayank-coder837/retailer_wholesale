import JsBarcode from "jsbarcode";
import { useEffect, useRef } from "react";

/**
 * A barcode drawn as an SVG. A 13-digit code with a good check digit is drawn as EAN-13 (what shop scanners
 * expect); anything else, including scale codes and short in-house codes, as Code 128.
 */
export function BarcodeSvg({
  code,
  height = 40,
  displayValue = true,
  className,
}: {
  code: string;
  height?: number;
  displayValue?: boolean;
  className?: string;
}) {
  const ref = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const svg = ref.current;
    if (!svg) return;
    const draw = (format: "EAN13" | "CODE128") =>
      JsBarcode(svg, code, { format, height, displayValue, margin: 0, width: 2, fontSize: 14 });
    try {
      draw(/^\d{13}$/.test(code) ? "EAN13" : "CODE128");
    } catch {
      try {
        draw("CODE128");
      } catch {
        svg.replaceChildren();
      }
    }
    // Let the CSS size the drawing: the library sets fixed pixel sizes, the viewBox keeps the proportions.
    svg.removeAttribute("width");
    svg.removeAttribute("height");
  }, [code, height, displayValue]);
  return (
    <svg ref={ref} role="img" aria-label={code} className={className} preserveAspectRatio="xMidYMid meet" />
  );
}
