// The light of the door: the one the visitor came in from the landing page, for this visit, or else the theme.

import { useCallback, useEffect, useSyncExternalStore } from "react";
import { doorDark, parseDoorLight, switchTurnsTheme } from "@/lib/door";
import { useTheme } from "@/lib/theme-provider";

const CHANGE_EVENT = "door-light-change";
const marks = () => document.documentElement.dataset;
const watch = (changed: () => void) => {
  window.addEventListener(CHANGE_EVENT, changed);
  return () => window.removeEventListener(CHANGE_EVENT, changed);
};

export function useDoorLight(): { dark: boolean; turn: () => void } {
  const { isDark, toggle } = useTheme();
  // Written on <html> before the first paint, by DOOR_INIT_SCRIPT.
  const light = useSyncExternalStore(watch, () => parseDoorLight(marks().door), () => null);

  // Gone with the door: the pages behind it, and the next visit, have the visitor's own theme.
  useEffect(
    () => () =>
      void setTimeout(() => {
        if (document.querySelector(".door")) return; // still here: development mounts everything twice
        delete marks().door;
        delete marks().known;
      }),
    [],
  );

  const turn = useCallback(() => {
    if (switchTurnsTheme(light, isDark)) toggle();
    delete marks().door;
    window.dispatchEvent(new Event(CHANGE_EVENT));
  }, [light, isDark, toggle]);

  return { dark: doorDark(light, isDark), turn };
}
