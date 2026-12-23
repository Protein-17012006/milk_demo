"use client";

// Adding the account to an authenticator app, the first time: a picture to scan on a computer, a link and the key to
// type on a phone, which cannot scan its own screen.

import React, { useEffect, useState, useSyncExternalStore } from "react";
import QRCode from "qrcode";
import { groupSecret } from "@/lib/auth-ui";
import { FOCUS, LinkButton } from "@/components/ui/Button";

const PHONE = "(max-width: 767px)";
const watch = (changed: () => void) => {
  const query = window.matchMedia(PHONE);
  query.addEventListener("change", changed);
  return () => query.removeEventListener("change", changed);
};

export function SetupStep({ secretCode, otpauthUri }: { secretCode: string; otpauthUri: string }) {
  const phone = useSyncExternalStore(watch, () => window.matchMedia(PHONE).matches, () => false);
  const [picture, setPicture] = useState<{ of: string; url: string | null } | null>(null);
  const drawn = picture?.of === otpauthUri ? picture : null;

  // Drawn in the browser: the secret never leaves this page.
  useEffect(() => {
    let gone = false;
    const keep = (url: string | null) => {
      if (!gone) setPicture({ of: otpauthUri, url });
    };
    QRCode.toDataURL(otpauthUri, { margin: 1, width: 176 }).then(keep, () => keep(null));
    return () => {
      gone = true;
    };
  }, [otpauthUri]);

  return (
    <>
      <ol className="list-decimal space-y-1 pl-5 text-body text-[var(--text-secondary)]">
        <li>Open an authenticator app, such as Google or Microsoft Authenticator.</li>
        <li>{phone ? "Add this account with the button or the key below." : "Add an account and scan this picture."}</li>
        <li>Type the 6-digit code the app shows.</li>
      </ol>
      {phone ? (
        <LinkButton href={otpauthUri} block>
          Open in my authenticator app
        </LinkButton>
      ) : (
        <div className="mx-auto h-44 w-44 overflow-hidden rounded-xl bg-white">
          {drawn?.url && (
            // eslint-disable-next-line @next/next/no-img-element -- a data URL drawn here
            <img src={drawn.url} alt="QR code that adds this account to an authenticator app" width={176} height={176} />
          )}
        </div>
      )}
      <details open={phone || drawn?.url === null}>
        <summary className={`w-fit cursor-pointer rounded text-body text-[var(--text-secondary)] max-md:-my-[2.5px] max-md:py-[10.5px] ${FOCUS}`}>
          Can&apos;t scan it? Type this key
        </summary>
        <p className="mt-2 select-all break-all rounded-xl border border-[var(--border-subtle)] bg-[var(--surface-subtle)] px-3 py-2 font-mono text-body">
          {groupSecret(secretCode)}
        </p>
      </details>
    </>
  );
}
