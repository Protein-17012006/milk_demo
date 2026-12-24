// What a drawn shelf is made of: a unit of a product, the lamp behind it, the bay its units stand in, and their number.
// Whoever draws a list sets its scale, --mm: pixels for one millimetre of the real pack. Bay and Lamp also need --bay, the
// width of one bay; --tag, --digits and --gap make a long list smaller.

import React from "react";
import Image from "next/image";
import type { UnitPicture } from "@/lib/unit-picture";
import { standing } from "@/lib/shelf-bay";
import type { StockStatus } from "@/lib/shelf-now";
import { stockColor } from "@/components/ui/StockState";

const sizeOf = (p: UnitPicture): React.CSSProperties => ({
  height: `calc(${p.tall} * var(--mm))`,
  width: `calc(${p.tall * p.ratio} * var(--mm))`,
});

/** One unit. Without a picture it is a plain steel pack; its name is always written beside it. */
export function Unit({ picture }: { picture: UnitPicture }) {
  if (!picture.src) return <span data-plain-pack className="block shrink-0 border border-[var(--field)] bg-[var(--steel)]" style={sizeOf(picture)} />;
  return (
    <Image
      src={picture.src}
      alt=""
      width={Math.round(picture.tall * picture.ratio)}
      height={picture.tall}
      loading="eager"
      className="block shrink-0 select-none"
      style={sizeOf(picture)}
      draggable={false}
    />
  );
}

/** The lamp behind the goods: brightest where they stand, gone towards the top and the right. It is out when the reading is
 * old. By day the shop is lit already, so it is hardly there. */
export function Lamp() {
  return (
    <span
      aria-hidden="true"
      className="pointer-events-none absolute inset-y-0 -left-5 -z-10 w-[calc(var(--bay)*1.9)] bg-[radial-gradient(70%_100%_at_28%_100%,var(--lamp),transparent_100%)] opacity-60 [--lamp:var(--surface-elevated)] [mask-image:linear-gradient(to_right,transparent,black_44px)] max-md:w-[min(100%,calc(var(--bay)*1.9))] dark:opacity-40 dark:[--lamp:var(--field)]"
    />
  );
}

const CORNERS = ["left-0 top-0 border-l-2 border-t-2", "right-0 top-0 border-r-2 border-t-2", "bottom-1 left-0 border-b-2 border-l-2", "bottom-1 right-0 border-b-2 border-r-2"];

/** The units of one product side by side, their feet on the line under them. An empty bay is open from end to end between
 * four corners; a bay the camera cannot see has a dashed outline, because nobody knows what stands there. */
export function Bay({ picture, units, status, old }: { picture: UnitPicture; units: number; status: StockStatus; old: boolean }) {
  if (status === "NOT_IN_VIEW") return <span aria-hidden="true" className="block border-[1.5px] border-b-0 border-dashed border-[var(--field)]" style={sizeOf(picture)} />;
  const { drawn, more } = standing(units);
  if (drawn === 0) {
    const color = old ? "border-[var(--text-secondary)]" : "border-[var(--out)]";
    return (
      <span aria-hidden="true" className="relative block w-full max-w-[var(--bay)]" style={{ height: `min(calc(${picture.tall} * var(--mm)), var(--gap, 999px))` }}>
        {CORNERS.map((c) => (
          <span key={c} className={`absolute h-[min(14px,32%)] w-5 ${c} ${color}`} />
        ))}
      </span>
    );
  }
  return (
    <span aria-hidden="true" className="flex items-end gap-[3px]">
      {Array.from({ length: drawn }, (_, i) => (
        <Unit key={i} picture={picture} />
      ))}
      {more > 0 && <span className="self-center pl-1 text-body font-medium text-[var(--text-secondary)]">+{more}</span>}
    </span>
  );
}

/** The number of units, read before anything else. As on the landing page a product that has run out has its 0 on a
 * filled tag; a low one has a tag with an outline; the others have the bare number. The digits stay in one column. */
export function Count({ units, status, old }: { units: number | null; status: StockStatus; old: boolean }) {
  const color = `var(${stockColor(status, old)})`;
  const tag: React.CSSProperties =
    status === "OOS"
      ? old
        ? { background: color, borderColor: color, color: "var(--canvas-bg)" }
        : { background: "var(--none)", borderColor: "var(--none)", color: "#fff" }
      : status === "LOW"
        ? { borderColor: color, color: old ? "var(--text-primary)" : color }
        : { borderColor: "transparent", color: "var(--text-primary)" };
  return (
    <span className="block text-center">
      <span
        data-units={units ?? ""}
        className="inline-flex h-[var(--tag,36px)] min-w-[var(--tag,36px)] items-center justify-center rounded-[4px] border-2 px-1 text-[length:var(--digits,24px)] font-semibold leading-none"
        style={tag}
      >
        {units ?? "–"}
      </span>
      {units !== null && <span className="sr-only">{units === 1 ? " unit" : " units"}</span>}
    </span>
  );
}
