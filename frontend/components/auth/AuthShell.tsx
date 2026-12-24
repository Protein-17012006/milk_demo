"use client";

// The door of the site: the frame of log in and sign up, and the column every step of them is written in. It looks like
// the closing of the landing page it follows on; its look is in door.css.

import React, { useEffect, useId, useRef, useState } from "react";
import { Mona_Sans } from "next/font/google";
import { usePathname, useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth";
import { DOOR_INIT_SCRIPT } from "@/lib/door";
import { AFTER_SIGN_IN } from "@/lib/shell-ui";
import { Rules } from "./PasswordField";
import { useDoorLight } from "./use-door-light";
import "./door.css";

// The subsets are what is loaded ahead; Vietnamese letters are in the font, too, and come when a page has one.
const mona = Mona_Sans({ variable: "--font-mona", subsets: ["latin"], axes: ["wdth"] });

interface AuthShellProps {
  children: React.ReactNode;
}

/** The frame: the name of the site, the light switch, the column, and behind it the shelf as a still picture. */
export function AuthShell({ children }: AuthShellProps) {
  const { isAuthenticated } = useAuth();
  const { dark, turn } = useDoorLight();
  // The picture with the light on is only fetched once somebody types, and shown while the Dashboard is on its way.
  const [typing, setTyping] = useState(false);
  const themeLabel = dark ? "Switch to light mode" : "Switch to dark mode";

  return (
    <div className={`door ${mona.variable}`} data-typing={typing || undefined} data-in={(typing && isAuthenticated) || undefined} onInput={() => setTyping(true)}>
      <script dangerouslySetInnerHTML={{ __html: DOOR_INIT_SCRIPT }} />
      <header className="top">
        {/* The landing page is a page of its own, outside this app: a plain link. */}
        {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
        <a className="brand" href="/">
          <Logo />
          Project A
        </a>
        <button type="button" className="switch" aria-label={themeLabel} title={themeLabel} onClick={turn} data-theme-toggle>
          <span className="plate">
            <span className="rocker" />
          </span>
        </button>
      </header>
      <main>{children}</main>
      <div className="picture" aria-hidden="true">
        <div className="poster" />
      </div>
    </div>
  );
}

function Logo() {
  return (
    <svg viewBox="0 0 32 32" width="28" height="28" fill="currentColor" aria-hidden="true">
      <path d="M16 0c7.1 0 12.8 1.9 12.8 4.3S23.1 8.5 16 8.5 3.2 6.6 3.2 4.3 8.9 0 16 0Z" />
      <path d="M3.2 6.3v4.4c0 2.5 5.7 4.6 12.8 4.6s12.8-2.1 12.8-4.6V6.3c-1.7 2.1-6.8 3.5-12.8 3.5S4.9 8.4 3.2 6.3Z" />
      <path d="M3.2 13.2v4.6c0 2.5 5.7 4.6 12.8 4.6s12.8-2.1 12.8-4.6v-4.6c-1.7 2.2-6.8 3.7-12.8 3.7S4.9 15.4 3.2 13.2Z" />
      <path d="M3.2 20.4v6.5C3.2 29.6 8.9 32 16 32s12.8-2.4 12.8-5.1v-6.5c-1.7 2.2-6.8 3.7-12.8 3.7S4.9 22.6 3.2 20.4Z" />
    </svg>
  );
}

interface AuthCardProps {
  title: string;
  /** One sentence under the title: what to do, or what was just sent. */
  lead?: string;
  /** The first step of a page: its title is as large as the one of the landing page. */
  large?: boolean;
  /** The step took the place of another: unless a box in it took the cursor, the title does. */
  arrived?: boolean;
  children: React.ReactNode;
}

/** One step: a title, one sentence, and under it the form. */
export function AuthCard({ title, lead, large = false, arrived = false, children }: AuthCardProps) {
  const heading = useRef<HTMLHeadingElement>(null);
  const leadId = useId();
  // The button that was pressed is gone with its step; without this a screen reader hears nothing of the new one.
  useEffect(() => {
    const title = heading.current;
    if (arrived && title && !title.parentElement?.contains(document.activeElement)) title.focus();
  }, [arrived]);
  // Whoever comes through the door of the front page has pressed `Log in` already and types next. Not on a touch screen, where the keyboard would cover the page.
  useEffect(() => {
    if (arrived || !large || !document.documentElement.dataset.door || document.activeElement !== document.body || !matchMedia("(pointer: fine)").matches) return;
    heading.current?.parentElement?.querySelector("input")?.focus({ preventScroll: true });
  }, [arrived, large]);
  return (
    <section className="step" data-large={large || undefined}>
      <h1 ref={heading} tabIndex={-1} aria-describedby={lead ? leadId : undefined}>
        {title}
      </h1>
      {lead && (
        <p id={leadId} className="say">
          {lead}
        </p>
      )}
      {children}
    </section>
  );
}

/** The room right under the last box, always kept free: what went wrong, or news, moves nothing when it comes. */
export function Under({ problem, news, children }: { problem?: string | null; news?: string | null; children?: React.ReactNode }) {
  return (
    <div className="under">
      <div>
        {problem && (
          <p role="alert" className="wrong">
            {problem}
          </p>
        )}
        {news && <p role="status">{news}</p>}
      </div>
      {children}
    </div>
  );
}

/** Log in and sign up are for people who are not logged in: whoever is, or becomes so here, goes to the Dashboard.
 * Until the saved session is read, no form is drawn that would vanish again. */
export function SignedOutOnly({ children }: { children: React.ReactNode }) {
  const { isLoading, isAuthenticated } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (isAuthenticated) router.replace(`${AFTER_SIGN_IN}/`);
  }, [isAuthenticated, router]);

  if (!isLoading && !isAuthenticated) return children;
  return <Waiting drawn={!isAuthenticated} />;
}

/**
 * While the session is read. For somebody who is not logged in, the step is already there as a drawing, each thing in
 * the place it will have, so that nothing jumps when the form comes. Whoever is logged in (drawn: false, or data-known
 * on <html>) sees only a rail with the light of a reading passing along it.
 */
function Waiting({ drawn }: { drawn: boolean }) {
  const signUp = usePathname().startsWith("/register");
  return (
    <section className="step" data-large aria-busy="true" aria-label="Loading">
      {drawn && (
        <div className="drawing" aria-hidden="true">
          <p className="title">{signUp ? "Create an account" : "Log in"}</p>
          {signUp && <p className="say">An administrator approves each new account.</p>}
          <div className="form">
            {["Email", "Password"].map((label) => (
              <div key={label} className="field">
                <label>{label}</label>
                <div className="justify-end">{label === "Password" && <span className="show self-center">Show</span>}</div>
              </div>
            ))}
            {signUp && <Rules password="" />}
            <Under>{!signUp && <span className="link">Forgot your password?</span>}</Under>
            <div className="acts">
              <span className="button">{signUp ? "Sign up" : "Log in"}</span>
              <p>
                {signUp ? "Already have an account? " : "No account yet? "}
                <span className="link">{signUp ? "Log in" : "Sign up"}</span>
              </p>
            </div>
          </div>
        </div>
      )}
      {/* Without a script the drawing would stay a drawing: say so in its place. */}
      {drawn && (
        <noscript>
          <style>{".door .drawing .form { display: none; }"}</style>
          <p className="say">Logging in needs JavaScript, and it is off in this browser.</p>
        </noscript>
      )}
      <div className="passing" />
    </section>
  );
}
