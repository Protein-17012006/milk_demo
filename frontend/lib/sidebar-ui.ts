// Which menu item is the current page.

/** Whether a menu item is the current page. */
export function isNavActive(href: string, pathname: string): boolean {
  return pathname === href || pathname.startsWith(`${href}/`);
}
