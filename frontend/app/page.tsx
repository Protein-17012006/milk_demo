"use client";

// The address "/" inside the app. The front page is a page of its own (frontend/landing) that the build puts in the place of this one, so whoever comes here from a page of the app needs a full load to see it.

import { useEffect } from "react";

const FRONT_PAGE = process.env.NODE_ENV === "development" ? "/landing/index.html" : "/";

export default function FrontPage() {
  useEffect(() => window.location.replace(FRONT_PAGE), []);
  return null;
}
