// The door of the site, log in and sign up: which light it stands in for one visit, and what is known before React starts.

import { AWS_CONFIG } from "./config.ts";

/** The landing page writes "night" or "day" here right before it leads to /login/ or /register/: the light one stood in. */
export const DOOR_KEY = "door";

export type DoorLight = "night" | "day";

export function parseDoorLight(raw: string | null | undefined): DoorLight | null {
  return raw === "night" || raw === "day" ? raw : null;
}

/** Whether the door is drawn dark: the light one came in wins over the theme, for this one visit. */
export function doorDark(light: DoorLight | null, themeDark: boolean): boolean {
  return light ? light === "night" : themeDark;
}

/** The switch ends the light one came in. It touches the stored theme only when that would show the same again. */
export function switchTurnsTheme(light: DoorLight | null, themeDark: boolean): boolean {
  return doorDark(light, themeDark) === themeDark;
}

/** Where the Cognito library keeps who logged in last; logging out removes it. */
const LAST_USER_KEY = `CognitoIdentityServiceProvider.${AWS_CONFIG.cognitoClientId}.LastAuthUser`;

/**
 * Runs at the top of the door, before its first paint.
 * data-door on <html>: the light one came in, read once and removed.
 * data-known: somebody is logged in here already, so no form is drawn that would vanish again.
 */
export const DOOR_INIT_SCRIPT = `(function(d){try{var s=sessionStorage.getItem("${DOOR_KEY}");sessionStorage.removeItem("${DOOR_KEY}");if(s==="night"||s==="day")d.door=s;if(localStorage.getItem("${LAST_USER_KEY}"))d.known="";}catch(e){}})(document.documentElement.dataset);`;
