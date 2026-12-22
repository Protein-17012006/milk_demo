// Numbers with their words: "1 unit", "12 units", "+4", "−1".

/** "1 unit", "12 units", "1,204 rows"; many is needed only where the plural is not one + "s". */
export const count = (n: number, one: string, many = `${one}s`): string => `${n.toLocaleString("en-US")} ${n === 1 ? one : many}`;

/** "+4", "−1": a change, with a real minus sign. */
export const signed = (n: number): string => (n < 0 ? `−${Math.abs(n)}` : `+${n}`);
