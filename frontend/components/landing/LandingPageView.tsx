"use client";

import React, { useEffect, useRef, useState } from "react";
import Image from "next/image";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowRight,
  BarChart3,
  Box,
  Camera,
  Compass,
  Cpu,
  Database,
  Globe,
  Laptop,
  LayoutDashboard,
  Monitor,
  Pause,
  Play,
  ShieldCheck,
  Smartphone,
  Star,
  Tablet,
} from "lucide-react";
import { useAuth } from "@/lib/auth";
import { ScrollReveal } from "./ScrollReveal";
import {
  DATA_FLOW_STAGES,
  EDITORIAL_QUOTES,
  FEATURE_TAB_SLIDES,
  HERO_MARQUEE_LOGOS,
  HERO_PILL_WORDS,
  MONITOR_CARDS,
  PROMISE_ITEMS,
  TRUST_MARQUEE_ITEMS,
  FOOTER_LINKS,
  type DataFlowStage,
  type HeroMarqueeLogo,
  type HeroPillWord,
} from "@/lib/landing-data";

function HeroPillIcon({ kind }: { kind: HeroPillWord["icon"] }) {
  const cls = "h-[24px] w-[24px] sm:h-[30px] sm:w-[30px] text-[#161616] shrink-0";
  switch (kind) {
    case "box":
      return <Box className={cls} strokeWidth={2.1} />;
    case "camera":
      return <Camera className={cls} strokeWidth={2.1} />;
    case "chart":
      return <BarChart3 className={cls} strokeWidth={2.1} />;
    case "shield":
      return <ShieldCheck className={cls} strokeWidth={2.1} />;
  }
}

function FlowStageIcon({ kind, active }: { kind: DataFlowStage["icon"]; active: boolean }) {
  const cls = `h-4 w-4 shrink-0 ${active ? "text-[#161616]" : "text-white/55"}`;
  switch (kind) {
    case "camera":
      return <Camera className={cls} strokeWidth={1.8} />;
    case "cpu":
      return <Cpu className={cls} strokeWidth={1.8} />;
    case "database":
      return <Database className={cls} strokeWidth={1.8} />;
    case "dashboard":
      return <LayoutDashboard className={cls} strokeWidth={1.8} />;
  }
}

/** Observes once when an element scrolls into view for Aura-style scroll reveals. */
function useInViewOnce(threshold = 0.22) {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { threshold }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [threshold]);

  return [ref, visible] as const;
}

function logoBlendClass(treatment: HeroMarqueeLogo["treatment"]): string {
  switch (treatment) {
    case "transparent-dark":
      return "brightness-0 invert opacity-80 hover:opacity-100";
    case "light-bg":
      return "grayscale invert contrast-200 mix-blend-screen opacity-85 hover:opacity-100";
    case "dark-bg":
      return "grayscale contrast-150 brightness-110 mix-blend-lighten opacity-85 hover:opacity-100";
  }
}

export function LandingPageView() {
  const { isAuthenticated } = useAuth();

  // Global Reduced Motion switch (matches Aura footer switch)
  const [reducedMotion, setReducedMotion] = useState(false);

  // Sticky frosted navbar & continuous scroll-linked progress/parallax
  const [scrolled, setScrolled] = useState(false);
  const [scrollProgress, setScrollProgress] = useState(0);
  const [heroScrollRatio, setHeroScrollRatio] = useState(0);

  // Hero cycling inline white pill
  const [heroWordIdx, setHeroWordIdx] = useState(0);

  // Pause toggles for Aura's 3 marquees
  const [heroMarqueePaused, setHeroMarqueePaused] = useState(false);
  const [bannerMarqueePaused, setBannerMarqueePaused] = useState(false);
  const [trustMarqueePaused, setTrustMarqueePaused] = useState(false);

  // Section 4: Interactive feature tabs + carousel
  const [activeFeatureIdx, setActiveFeatureIdx] = useState(0);
  const tabBarRef = useRef<HTMLDivElement>(null);

  // Section 6: Multi-card carousel scroll index
  const [monitorIdx, setMonitorIdx] = useState(0);
  const monitorTrackRef = useRef<HTMLDivElement>(null);

  // Section 8b: Editorial quote carousel
  const [quoteIdx, setQuoteIdx] = useState(0);
  const [quotePaused, setQuotePaused] = useState(false);

  // Section 9: Interactive End-to-End Data Flow
  const [flowIdx, setFlowIdx] = useState(0);
  const [flowPaused, setFlowPaused] = useState(false);

  // Scroll-reveal hooks for Section 3 (line graph) & Section 8a (floating alert bubbles)
  const [chartRef, chartVisible] = useInViewOnce(0.25);
  const [alertsRef, alertsVisible] = useInViewOnce(0.25);

  useEffect(() => {
    let rafId = 0;
    const updateScroll = () => {
      rafId = 0;
      const y = window.scrollY;
      setScrolled(y > 18);
      const maxScroll =
        document.documentElement.scrollHeight - window.innerHeight;
      setScrollProgress(maxScroll > 0 ? Math.min(1, Math.max(0, y / maxScroll)) : 0);
      setHeroScrollRatio(Math.min(1, Math.max(0, y / 640)));
    };
    const onScroll = () => {
      if (!rafId) rafId = window.requestAnimationFrame(updateScroll);
    };
    updateScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, []);

  // Cycle hero inline pill smoothly
  useEffect(() => {
    if (reducedMotion) return;
    const id = window.setInterval(() => {
      setHeroWordIdx((prev) => (prev + 1) % HERO_PILL_WORDS.length);
    }, 2800);
    return () => window.clearInterval(id);
  }, [reducedMotion]);

  // Auto-advance editorial testimonial quote
  useEffect(() => {
    if (reducedMotion || quotePaused) return;
    const id = window.setInterval(() => {
      setQuoteIdx((prev) => (prev + 1) % EDITORIAL_QUOTES.length);
    }, 5500);
    return () => window.clearInterval(id);
  }, [reducedMotion, quotePaused]);

  // Auto-step through the 4-stage Camera -> AI -> Cloud -> Dashboard pipeline
  useEffect(() => {
    if (reducedMotion || flowPaused) return;
    const id = window.setInterval(() => {
      setFlowIdx((prev) => (prev + 1) % DATA_FLOW_STAGES.length);
    }, 3600);
    return () => window.clearInterval(id);
  }, [reducedMotion, flowPaused]);

  const scrollMonitorTo = (nextIdx: number) => {
    const clamped = Math.max(0, Math.min(nextIdx, MONITOR_CARDS.length - 1));
    setMonitorIdx(clamped);
    const track = monitorTrackRef.current;
    if (!track) return;
    const cardWidth = 340;
    track.scrollTo({ left: clamped * cardWidth, behavior: reducedMotion ? "auto" : "smooth" });
  };

  const heroPill = HERO_PILL_WORDS[heroWordIdx];
  const activeQuote = EDITORIAL_QUOTES[quoteIdx];
  const primaryStartHref = "/home";

  return (
    <div
      className={`min-h-screen w-full bg-[#161616] text-white selection:bg-[#3366FF] selection:text-white ${
        reducedMotion ? "aura-reduced-motion" : ""
      }`}
    >
      {/* =====================================================================
          1. AURA-STYLE STICKY FROSTED NAVBAR
          Left: Logo ONLY | Center: Nav items | Right: Sign in + Start Now ONLY
         ===================================================================== */}
      <header
        className={`fixed inset-x-0 top-0 z-50 transition-all duration-300 ${
          scrolled
            ? "h-[74px] bg-[#161616]/80 backdrop-blur-md border-b border-white/10"
            : "h-[86px] bg-[#161616]/95 border-b border-transparent"
        }`}
      >
        <div className="mx-auto flex h-full w-full max-w-[1380px] items-center justify-between gap-6 px-5 sm:px-8 lg:px-10">
          {/* Left: Logo only (no Safety / Parents / Business buttons) */}
          <Link
            href="/"
            className="flex shrink-0 items-center gap-2.5 text-white hover:opacity-90 transition-opacity"
          >
            <Image
              src="/images/logo-database.png"
              alt="Project A logo"
              width={26}
              height={26}
              className="h-[26px] w-[26px] object-contain"
              priority
            />
            <span className="text-[17px] font-semibold tracking-[0.14em] uppercase">
              PROJECT A
            </span>
          </Link>

          {/* Center: Clean Nav Items with underline hover animation */}
          <nav
            aria-label="Primary navigation"
            className="hidden items-center gap-2 text-[14px] font-normal text-white/90 md:flex"
          >
            {[
              { label: "Promise", href: "#promise" },
              { label: "Solutions", href: "#protection" },
              { label: "Capabilities", href: "#monitor" },
              { label: "How it works", href: "#how-it-works" },
              { label: "Alerts", href: "#alerts" },
            ].map((item) => (
              <a
                key={item.href}
                href={item.href}
                className="aura-nav-link hover:text-white"
              >
                {item.label}
              </a>
            ))}
          </nav>

          {/* Right: ONLY Sign in + Start Now (no Get help) */}
          <div className="flex shrink-0 items-center gap-3">
            <Link
              href={isAuthenticated ? "/home" : "/login"}
              className="aura-nav-link text-[14px] font-medium text-white/85 hover:text-white"
            >
              {isAuthenticated ? "Workspace" : "Sign in"}
            </Link>
            <Link
              href={primaryStartHref}
              className="inline-flex h-[40px] items-center justify-center rounded-full border border-white/55 px-5 text-[14px] font-medium text-white transition-all duration-200 hover:border-white hover:bg-white hover:text-[#161616] hover:scale-[1.03]"
            >
              Start Now
            </Link>
          </div>
        </div>
        {/* Subtle scroll progress bar along the bottom of the navbar */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 bottom-0 h-[1.5px] bg-transparent"
        >
          <div
            className="h-full origin-left bg-gradient-to-r from-[#3366FF] via-[#7CA8FF] to-white"
            style={{
              transform: `scaleX(${reducedMotion ? 0 : scrollProgress})`,
              opacity: scrolled && !reducedMotion ? 0.9 : 0,
              transition: "opacity 220ms ease",
            }}
          />
        </div>
      </header>

      <main className="pt-[86px]">
        {/* =====================================================================
            SECTION 1: HERO CARD + BOTTOM PRESS/TECH MARQUEE (#161616)
           ===================================================================== */}
        <section className="bg-[#161616] px-4 pt-2 pb-6 sm:px-7">
          <div
            className="relative mx-auto flex min-h-[600px] w-full max-w-[1380px] flex-col justify-between overflow-hidden rounded-[24px] border border-white/10 bg-[#1B1918] px-6 py-12 sm:min-h-[680px] sm:px-12 sm:py-14 lg:px-16"
            style={
              reducedMotion
                ? undefined
                : {
                    transform: `translate3d(0, ${heroScrollRatio * 18}px, 0) scale(${1 - heroScrollRatio * 0.035})`,
                    opacity: 1 - heroScrollRatio * 0.22,
                    willChange: "transform, opacity",
                  }
            }
          >
            {/* Atmospheric photographic-feel dark gradient backdrop */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0"
              style={{
                background:
                  "radial-gradient(circle at 72% 38%, rgba(238,115,10,0.22) 0%, rgba(51,102,255,0.16) 36%, rgba(22,22,22,0.92) 78%), linear-gradient(135deg, #25201E 0%, #15171D 52%, #111111 100%)",
              }}
            />
            {/* Subtle glowing retail-shelf depth grid */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute inset-0 opacity-[0.14]"
              style={{
                backgroundImage:
                  "linear-gradient(rgba(255,255,255,0.14) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.14) 1px, transparent 1px)",
                backgroundSize: "72px 72px",
                maskImage:
                  "radial-gradient(ellipse 75% 75% at 50% 45%, #000 20%, transparent 80%)",
              }}
            />

            {/* Center Display Headline with Aura's signature white inline icon pill */}
            <div className="relative z-10 mx-auto my-auto flex max-w-[940px] flex-col items-center py-12 text-center">
              <h1 className="text-[38px] font-semibold leading-[1.1] tracking-[-0.03em] text-white sm:text-[54px] lg:text-[62px]">
                <span className="inline">A lot rides on your </span>
                <span
                  key={heroPill.label}
                  className="aura-pill-enter mx-1.5 my-1 inline-flex items-center gap-2.5 rounded-full bg-white px-5 py-1.5 align-middle text-[#161616] shadow-[0_8px_28px_rgba(0,0,0,0.35)] sm:px-6 sm:py-2"
                >
                  <HeroPillIcon kind={heroPill.icon} />
                  <span className="text-[28px] font-semibold leading-none tracking-[-0.025em] sm:text-[42px] lg:text-[48px]">
                    {heroPill.label}
                  </span>
                </span>
                <span className="block sm:mt-2">staying in view.</span>
              </h1>
              <p className="mt-6 max-w-[620px] text-[16px] font-normal leading-[1.5] text-white/85 sm:text-[19px]">
                All-in-one shelf monitoring for live SKU counts, 5-minute OOS
                alerts &amp; Datagent KPIs.
              </p>
            </div>

            {/* Bottom Row inside Hero Card (Left copy + Right solid #3366FF pill CTA) */}
            <div className="relative z-10 flex flex-col items-center justify-between gap-5 border-t border-white/10 pt-6 sm:flex-row">
              <p className="text-center text-[15px] font-medium text-white/90 sm:text-left sm:text-[16px]">
                Smart, automated shelf analytics. Works directly with existing
                store CCTV.
              </p>
              <Link
                href={primaryStartHref}
                className="inline-flex h-[48px] shrink-0 items-center justify-center rounded-full bg-[#3366FF] px-8 text-[15px] font-medium text-white shadow-[0_6px_24px_rgba(51,102,255,0.4)] transition-all hover:bg-[#2554E6] hover:scale-[1.02]"
              >
                Start Now
              </Link>
            </div>
          </div>

          {/* Bottom Marquee Strip (exact Aura hero footer with Pause/Play button) */}
          <div className="relative mx-auto mt-6 flex max-w-[1380px] items-center gap-4 overflow-hidden py-2">
            <div
              className="relative flex-1 overflow-hidden"
              style={{
                maskImage:
                  "linear-gradient(90deg, transparent 0%, #000 8%, #000 92%, transparent 100%)",
              }}
            >
              <div
                className="aura-marquee-track items-center gap-16 pr-16"
                data-paused={heroMarqueePaused || reducedMotion}
                style={{ ["--marquee-duration" as string]: "26s" }}
              >
                {[
                  ...HERO_MARQUEE_LOGOS,
                  ...HERO_MARQUEE_LOGOS,
                  ...HERO_MARQUEE_LOGOS,
                  ...HERO_MARQUEE_LOGOS,
                ].map((logo, idx) => (
                  <div
                    key={`${logo.name}-${idx}`}
                    className="flex shrink-0 items-center justify-center"
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element -- mixed png/jpg/webp logos with CSS blend modes */}
                    <img
                      src={logo.src}
                      alt={logo.name}
                      loading="eager"
                      className={`${logo.heightClass} w-auto max-w-[160px] object-contain transition-opacity duration-200 ${logoBlendClass(logo.treatment)}`}
                    />
                  </div>
                ))}
              </div>
            </div>
            <button
              type="button"
              onClick={() => setHeroMarqueePaused((p) => !p)}
              aria-label={
                heroMarqueePaused ? "Play marquee" : "Pause marquee"
              }
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-white/20 bg-white/5 text-white/80 hover:bg-white/15 hover:text-white transition-colors cursor-pointer"
            >
              {heroMarqueePaused ? (
                <Play className="h-3.5 w-3.5" />
              ) : (
                <Pause className="h-3.5 w-3.5" />
              )}
            </button>
          </div>
        </section>

        {/* =====================================================================
            SECTION 2: GUARANTEES ("The Project A promise") — Periwinkle Wash
           ===================================================================== */}
        <section
          id="promise"
          className="text-[#161616]"
          style={{
            background:
              "radial-gradient(ellipse 95% 85% at 18% 15%, #B8CEFF 0%, #D9E5FE 45%, #EFF4FF 100%)",
          }}
        >
          <div className="mx-auto grid max-w-[1260px] grid-cols-1 items-center gap-12 px-5 py-20 sm:px-8 lg:grid-cols-12 lg:gap-16 lg:py-28">
            {/* Left Rounded Visual Card (matching Aura's tall portrait photo slot) */}
            <ScrollReveal
              variant="scale"
              disabled={reducedMotion}
              className="lg:col-span-6"
            >
              <div className="relative flex min-h-[460px] flex-col justify-between overflow-hidden rounded-[24px] bg-[#161922] p-7 text-white shadow-[0_24px_60px_rgba(22,32,68,0.18)] sm:min-h-[560px] sm:p-9">
                <div
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-0"
                  style={{
                    background:
                      "radial-gradient(circle at 80% 18%, rgba(51,102,255,0.42) 0%, transparent 52%), radial-gradient(circle at 18% 84%, rgba(238,115,10,0.32) 0%, transparent 50%)",
                  }}
                />
                <div className="relative z-10 flex items-center justify-between">
                  <span className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-[12px] font-medium backdrop-blur-md">
                    <ShieldCheck className="h-3.5 w-3.5 text-[#7CA8FF]" />
                    <span>CAM-S01-A · Faces Blurred</span>
                  </span>
                  <span className="font-mono text-[11.5px] text-white/65">
                    2560×1440 · UTC+7
                  </span>
                </div>

                {/* Live Bounding-Box Detection Mockup */}
                <div className="relative z-10 my-6 rounded-[16px] border border-white/15 bg-white/[0.06] p-5 backdrop-blur-xl">
                  <div className="flex items-center justify-between text-[12px] text-white/70">
                    <span>Shelf Region · Milk &amp; Snacks</span>
                    <span className="font-mono text-[#7CA8FF]">
                      lower_median(3)
                    </span>
                  </div>
                  <div className="mt-4 grid grid-cols-3 gap-3">
                    {[
                      { code: "VNM-01", units: "18", conf: "0.94" },
                      { code: "TH-00", units: "14", conf: "0.89" },
                      { code: "SLIDE-01", units: "6", conf: "0.84" },
                    ].map((box) => (
                      <div
                        key={box.code}
                        className="rounded-[10px] border border-[#3366FF]/70 bg-[#3366FF]/15 p-3"
                      >
                        <p className="font-mono text-[10.5px] text-[#9AB8FF]">
                          {box.code}
                        </p>
                        <p className="mt-1 text-[20px] font-semibold text-white">
                          {box.units}
                        </p>
                        <p className="text-[11px] text-white/65">
                          conf {box.conf}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="relative z-10 flex items-center justify-between border-t border-white/10 pt-4 text-[12.5px] text-white/80">
                  <span>16-column CV Output synced to DynamoDB</span>
                  <span className="font-semibold text-[#7CA8FF]">
                    15m Presigned URL
                  </span>
                </div>
              </div>
            </ScrollReveal>

            {/* Right Column: Eyebrow + H2 + 4 Hairline-Divided Promises */}
            <div className="lg:col-span-6">
              <ScrollReveal variant="up" disabled={reducedMotion}>
                <div className="flex items-center gap-2 text-[13px] font-medium text-[#374151]">
                  <span className="h-2 w-2 bg-[#161616]" />
                  <span>Our guarantees</span>
                </div>
                <h2 className="mt-3 text-[36px] font-semibold leading-[1.08] tracking-[-0.025em] text-[#161616] sm:text-[46px]">
                  The Project A promise
                </h2>
              </ScrollReveal>

              <div className="mt-8 divide-y divide-[#B8C6E5] border-t border-b border-[#B8C6E5]">
                {PROMISE_ITEMS.map((item, idx) => (
                  <ScrollReveal
                    key={item.title}
                    variant="up"
                    delayMs={idx * 90}
                    disabled={reducedMotion}
                    className="py-6"
                  >
                    <h3 className="text-[20px] font-medium tracking-[-0.015em] text-[#161616] sm:text-[22px]">
                      {item.title}
                    </h3>
                    <p className="mt-2 text-[15px] leading-[1.55] text-[#4B5563]">
                      {item.body}
                    </p>
                  </ScrollReveal>
                ))}
              </div>
            </div>
          </div>
        </section>

        {/* =====================================================================
            SECTION 3: FIERY CRIMSON/ORANGE IMPACT STATS + ANIMATED LINE GRAPH
           ===================================================================== */}
        <section
          ref={chartRef}
          className="relative overflow-hidden text-white"
          style={{
            background:
              "radial-gradient(circle at 82% 45%, #D9581A 0%, #8C250B 40%, #240703 82%, #140301 100%)",
          }}
        >
          {/* Film-grain texture overlay matching Aura */}
          <svg
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 h-full w-full opacity-[0.18] mix-blend-overlay"
          >
            <filter id="aura-grain-filter">
              <feTurbulence
                type="fractalNoise"
                baseFrequency="0.85"
                numOctaves="2"
                stitchTiles="stitch"
              />
            </filter>
            <rect width="100%" height="100%" filter="url(#aura-grain-filter)" />
          </svg>

          <div className="relative z-10 mx-auto grid max-w-[1260px] grid-cols-1 items-center gap-10 px-5 py-20 sm:px-8 lg:grid-cols-12 lg:py-24">
            {/* Left narrative + solid blue pill CTA */}
            <ScrollReveal
              variant="left"
              disabled={reducedMotion}
              className="lg:col-span-5"
            >
              <h2 className="text-[36px] font-semibold leading-[1.08] tracking-[-0.025em] text-white sm:text-[46px]">
                Odds of missing an out-of-stock? 1 in 4.
              </h2>
              <p className="mt-5 text-[15.5px] leading-[1.6] text-white/85">
                Manual shelf audits only snapshot a store once a week—leaving
                hours of empty facings invisible during peak shopping windows.
              </p>
              <p className="mt-3 text-[15.5px] leading-[1.6] text-white/85">
                Project A turns continuous camera captures into verified
                5-minute checks—shifting shelf visibility in your favor.
              </p>
              <div className="mt-7">
                <Link
                  href={primaryStartHref}
                  className="inline-flex h-[46px] items-center justify-center rounded-full bg-[#3366FF] px-7 text-[14.5px] font-medium text-white shadow-[0_6px_22px_rgba(51,102,255,0.45)] transition-all hover:bg-[#2554E6]"
                >
                  Start Now
                </Link>
              </div>
            </ScrollReveal>

            {/* Right: Periwinkle big stat + animated rising SVG curve */}
            <div className="relative lg:col-span-7">
              <ScrollReveal
                variant="right"
                delayMs={100}
                disabled={reducedMotion}
                className="mb-2 text-left sm:pl-12"
              >
                <p className="text-[48px] font-semibold leading-none tracking-[-0.03em] text-[#9AB8FF] sm:text-[64px]">
                  Every 5 min
                </p>
                <p className="mt-2 max-w-[380px] text-[14px] leading-[1.5] text-white/85">
                  automated shelf checks run during store opening hours,
                  replacing manual spot checks with continuous OSA tracking.
                </p>
              </ScrollReveal>

              <svg
                viewBox="0 0 640 240"
                className="h-[220px] w-full overflow-visible"
                role="img"
                aria-label="Rising shelf visibility curve across captures"
              >
                {/* Vertical guide lines */}
                {[120, 260, 400, 540].map((x, idx) => (
                  <g key={x}>
                    <line
                      x1={x}
                      y1="20"
                      x2={x}
                      y2="210"
                      stroke="rgba(255,255,255,0.18)"
                      strokeWidth="1"
                    />
                    <text
                      x={x}
                      y="232"
                      textAnchor="middle"
                      fill="rgba(255,255,255,0.68)"
                      fontSize="12"
                    >
                      {["08:00", "12:00", "16:00", "20:00"][idx]}
                    </text>
                  </g>
                ))}

                {/* Animated solid curve */}
                <path
                  d="M 20 212 L 120 192 L 260 156 L 400 104 L 540 42"
                  fill="none"
                  stroke="#9AB8FF"
                  strokeWidth="2.5"
                  strokeDasharray="620"
                  strokeDashoffset={
                    chartVisible || reducedMotion ? 0 : 620
                  }
                  style={{
                    transition: reducedMotion
                      ? "none"
                      : "stroke-dashoffset 1.3s cubic-bezier(0.22, 1, 0.36, 1)",
                  }}
                />

                {/* Dashed projection */}
                <line
                  x1="540"
                  y1="42"
                  x2="610"
                  y2="6"
                  stroke="rgba(255,255,255,0.55)"
                  strokeWidth="1.5"
                  strokeDasharray="5 5"
                />

                {/* Pulsing glowing node */}
                <circle
                  cx="540"
                  cy="42"
                  r="14"
                  fill="#9AB8FF"
                  className="aura-node-pulse"
                />
                <circle cx="540" cy="42" r="6" fill="#D3E0FB" />
              </svg>
            </div>
          </div>
        </section>

        {/* =====================================================================
            SECTION 4: INTERACTIVE FEATURE TABS + 2-COL GLASS CAROUSEL (#161616)
           ===================================================================== */}
        <section id="protection" className="bg-[#161616] py-20 lg:py-28">
          <div className="mx-auto max-w-[1260px] px-5 sm:px-8">
            {/* 2-Column Header */}
            <ScrollReveal
              variant="up"
              disabled={reducedMotion}
              className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12"
            >
              <h2 className="text-[36px] font-semibold leading-[1.08] tracking-[-0.025em] text-white sm:text-[48px] lg:col-span-6">
                Shelf intelligence for everything that matters
              </h2>
              <p className="text-[15.5px] leading-[1.6] text-white/75 lg:col-span-5 lg:col-start-8">
                Keep inventory accurate, catch stockouts early, and verify AI
                readings with human-in-the-loop tooling. Built serverless on AWS
                Singapore for Datagent, field reviewers, and admins.
              </p>
            </ScrollReveal>

            {/* Horizontal Scrollable Uppercase Pill-Tab Menu */}
            <ScrollReveal variant="up" delayMs={100} disabled={reducedMotion}>
              <div
                ref={tabBarRef}
                role="tablist"
                aria-label="Platform features"
                className="aura-no-scrollbar mt-12 flex items-center gap-2 overflow-x-auto pb-2"
              >
                {FEATURE_TAB_SLIDES.map((slide, idx) => {
                  const active = idx === activeFeatureIdx;
                  return (
                    <button
                      key={slide.id}
                      type="button"
                      role="tab"
                      aria-selected={active}
                      onClick={() => setActiveFeatureIdx(idx)}
                      className={`shrink-0 rounded-full px-4 py-2 text-[11.5px] font-semibold tracking-[0.06em] uppercase transition-all cursor-pointer ${
                        active
                          ? "bg-white text-[#161616] shadow-sm"
                          : "bg-transparent text-white/55 hover:bg-white/5 hover:text-white/85"
                      }`}
                    >
                      {slide.tabLabel}
                    </button>
                  );
                })}
              </div>
            </ScrollReveal>

            {/* Sliding 2-Column Dark Glass Cards */}
            <ScrollReveal
              variant="scale"
              delayMs={160}
              disabled={reducedMotion}
              className="mt-7 overflow-hidden"
            >
              <div
                className="flex transition-transform duration-500 ease-[cubic-bezier(0.22,1,0.36,1)]"
                style={{
                  transform: `translateX(-${activeFeatureIdx * 100}%)`,
                }}
              >
                {FEATURE_TAB_SLIDES.map((slide) => (
                  <div key={slide.id} className="w-full shrink-0 pr-0 sm:pr-4">
                    <div className="grid min-h-[460px] grid-cols-1 overflow-hidden rounded-[22px] border border-white/10 bg-[#212121] lg:grid-cols-12">
                      {/* Left Content Half */}
                      <div className="flex flex-col justify-between p-8 sm:p-11 lg:col-span-6">
                        <span className="inline-flex h-10 w-10 items-center justify-center rounded-[10px] border border-white/15 bg-white/[0.05] text-white/85">
                          <Box className="h-5 w-5" strokeWidth={1.7} />
                        </span>
                        <div className="mt-12">
                          <span className="text-[11.5px] font-semibold uppercase tracking-[0.12em] text-[#7CA8FF]">
                            {slide.badge}
                          </span>
                          <h3 className="mt-2 text-[28px] font-semibold leading-[1.15] tracking-[-0.02em] text-white sm:text-[34px]">
                            {slide.title}
                          </h3>
                          <p className="mt-4 text-[15px] leading-[1.65] text-white/70">
                            {slide.description}
                          </p>
                        </div>
                      </div>

                      {/* Right Atmospheric Artwork + Frosted Glass Notification Mockups */}
                      <div
                        className="relative flex min-h-[340px] flex-col items-center justify-center overflow-hidden p-7 sm:p-10 lg:col-span-6"
                        style={{
                          background: `radial-gradient(circle at 75% 22%, ${slide.accentFrom} 0%, ${slide.accentTo} 85%)`,
                        }}
                      >
                        <div
                          aria-hidden="true"
                          className="pointer-events-none absolute -right-12 -top-12 h-56 w-56 rounded-full bg-[#3366FF]/25 blur-3xl"
                        />
                        <div
                          aria-hidden="true"
                          className="pointer-events-none absolute -bottom-12 -left-12 h-56 w-56 rounded-full bg-[#EE730A]/20 blur-3xl"
                        />

                        {/* Main Frosted Glass Panel (Aura blur(48px) style) */}
                        <div className="relative z-10 w-full max-w-[360px] rounded-[18px] border border-white/20 bg-white/[0.08] p-5 backdrop-blur-2xl shadow-[0_18px_40px_rgba(0,0,0,0.35)]">
                          <div className="flex items-center justify-between text-[12px] text-white/75">
                            <span className="font-medium">
                              {slide.mockHeader}
                            </span>
                            <ArrowRight className="h-3.5 w-3.5 opacity-60" />
                          </div>
                          <div className="mt-4 flex items-baseline justify-between border-b border-white/15 pb-4">
                            <span className="text-[12px] text-white/65">
                              {slide.mockStatLabel}
                            </span>
                            <span className="text-[30px] font-semibold tracking-[-0.02em] text-white">
                              {slide.mockStatValue}
                            </span>
                          </div>

                          {/* Staggered Frosted Notification Pills */}
                          <div className="mt-4 space-y-2.5">
                            <div className="flex items-start gap-3 rounded-[12px] border border-white/15 bg-black/35 p-3 backdrop-blur-xl">
                              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] bg-white/90 text-[11px] font-bold text-[#161616]">
                                PA
                              </span>
                              <div className="min-w-0 flex-1">
                                <div className="flex items-center justify-between gap-2 text-[11px] text-white/60">
                                  <span>Project A</span>
                                  <span>{slide.mockAlert1Time}</span>
                                </div>
                                <p className="mt-0.5 text-[12.5px] font-medium leading-snug text-white">
                                  {slide.mockAlert1Title}
                                </p>
                              </div>
                            </div>

                            <div className="flex items-start gap-3 rounded-[12px] border border-white/15 bg-black/35 p-3 backdrop-blur-xl">
                              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[8px] bg-[#3366FF] text-[11px] font-bold text-white">
                                PA
                              </span>
                              <div className="min-w-0 flex-1">
                                <div className="flex items-center justify-between gap-2 text-[11px] text-white/60">
                                  <span>Project A</span>
                                  <span>{slide.mockAlert2Time}</span>
                                </div>
                                <p className="mt-0.5 text-[12.5px] font-medium leading-snug text-white">
                                  {slide.mockAlert2Title}
                                </p>
                              </div>
                            </div>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </ScrollReveal>

            {/* Bottom Carousel Controls: ← | Pagination Dots | → */}
            <div className="mt-7 flex items-center justify-between gap-4">
              <div className="flex items-center gap-2">
                {FEATURE_TAB_SLIDES.map((s, idx) => {
                  const active = idx === activeFeatureIdx;
                  return (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => setActiveFeatureIdx(idx)}
                      aria-label={`Show ${s.title}`}
                      className={`h-2 rounded-full transition-all cursor-pointer ${
                        active
                          ? "w-8 bg-white"
                          : "w-2 bg-white/25 hover:bg-white/45"
                      }`}
                    />
                  );
                })}
              </div>

              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={() =>
                    setActiveFeatureIdx(
                      (i) =>
                        (i - 1 + FEATURE_TAB_SLIDES.length) %
                        FEATURE_TAB_SLIDES.length
                    )
                  }
                  aria-label="Previous feature"
                  className="flex h-10 w-10 items-center justify-center rounded-full border border-white/20 bg-white/5 text-white hover:bg-white/15 transition-colors cursor-pointer"
                >
                  <ArrowLeft className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setActiveFeatureIdx(
                      (i) => (i + 1) % FEATURE_TAB_SLIDES.length
                    )
                  }
                  aria-label="Next feature"
                  className="flex h-10 w-10 items-center justify-center rounded-full border border-white/20 bg-white/5 text-white hover:bg-white/15 transition-colors cursor-pointer"
                >
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          </div>
        </section>

        {/* =====================================================================
            SECTION 5: FULL-WIDTH CTA MARQUEE BANNER (#161616)
           ===================================================================== */}
        <section className="border-y border-white/10 bg-[#161616] py-5">
          <div className="mx-auto flex max-w-[1380px] items-center gap-4 px-5 sm:px-8">
            <div
              className="relative flex-1 overflow-hidden"
              style={{
                maskImage:
                  "linear-gradient(90deg, transparent 0%, #000 8%, #000 92%, transparent 100%)",
              }}
            >
              <div
                className="aura-marquee-track items-center gap-10"
                data-paused={bannerMarqueePaused || reducedMotion}
                style={{ ["--marquee-duration" as string]: "26s" }}
              >
                {Array.from({ length: 8 }).map((_, i) => (
                  <Link
                    key={i}
                    href={primaryStartHref}
                    className="inline-flex shrink-0 items-center gap-4 text-[18px] font-medium text-white/85 hover:text-white transition-colors"
                  >
                    <span>Ready to get started with Project A?</span>
                    <span className="h-2 w-2 bg-[#3366FF]" />
                    <span className="font-semibold text-[#7CA8FF]">
                      Start Now
                    </span>
                  </Link>
                ))}
              </div>
            </div>
            <button
              type="button"
              onClick={() => setBannerMarqueePaused((p) => !p)}
              aria-label={
                bannerMarqueePaused ? "Play CTA banner" : "Pause CTA banner"
              }
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-white/20 bg-white/5 text-white/80 hover:bg-white/15 transition-colors cursor-pointer"
            >
              {bannerMarqueePaused ? (
                <Play className="h-3.5 w-3.5" />
              ) : (
                <Pause className="h-3.5 w-3.5" />
              )}
            </button>
          </div>
        </section>

        {/* =====================================================================
            SECTION 6: HORIZONTAL MULTI-CARD CAROUSEL ("What does Project A help monitor?")
           ===================================================================== */}
        <section id="monitor" className="bg-[#161616] py-20 lg:py-28">
          <div className="mx-auto max-w-[1260px] px-5 sm:px-8">
            <ScrollReveal
              variant="up"
              disabled={reducedMotion}
              className="flex flex-wrap items-end justify-between gap-6"
            >
              <h2 className="max-w-[560px] text-[36px] font-semibold leading-[1.08] tracking-[-0.025em] text-white sm:text-[46px]">
                What does Project A help monitor?
              </h2>
              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => scrollMonitorTo(monitorIdx - 1)}
                  disabled={monitorIdx === 0}
                  aria-label="Scroll cards left"
                  className="flex h-10 w-10 items-center justify-center rounded-full border border-white/20 bg-white/5 text-white hover:bg-white/15 disabled:opacity-30 transition-colors cursor-pointer"
                >
                  <ArrowLeft className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={() => scrollMonitorTo(monitorIdx + 1)}
                  disabled={monitorIdx >= MONITOR_CARDS.length - 1}
                  aria-label="Scroll cards right"
                  className="flex h-10 w-10 items-center justify-center rounded-full border border-white/20 bg-white/5 text-white hover:bg-white/15 disabled:opacity-30 transition-colors cursor-pointer"
                >
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </ScrollReveal>

            <div
              ref={monitorTrackRef}
              className="aura-no-scrollbar mt-10 flex gap-5 overflow-x-auto pb-4 snap-x snap-mandatory"
            >
              {MONITOR_CARDS.map((card, idx) => (
                <ScrollReveal
                  key={card.id}
                  variant="up"
                  delayMs={idx * 90}
                  disabled={reducedMotion}
                  className="w-[310px] shrink-0 snap-start sm:w-[340px]"
                >
                  <article className="flex w-full flex-col">
                  <div
                    className="relative flex h-[380px] flex-col justify-between overflow-hidden rounded-[22px] border border-white/10 p-6 transition-transform duration-300 hover:-translate-y-1"
                    style={{ background: card.gradient }}
                  >
                    <p className="whitespace-pre-line text-[22px] font-medium leading-[1.2] tracking-[-0.015em] text-white/95">
                      {card.overlayTitle}
                    </p>

                    {/* Mini Phone / App Card Mockup matching Aura */}
                    <div className="mt-6 rounded-t-[20px] rounded-b-[14px] border border-white/20 bg-white/95 p-5 text-[#161616] shadow-[0_14px_34px_rgba(0,0,0,0.35)]">
                      <span className="inline-block rounded-full bg-[#EFF4FF] px-2.5 py-0.5 text-[10.5px] font-semibold text-[#3366FF]">
                        {card.pillText}
                      </span>
                      <p className="mt-3 text-[28px] font-bold tracking-[-0.025em] text-[#161616]">
                        {card.metricBig}
                      </p>
                      <p className="mt-1 text-[12px] text-[#555859]">
                        {card.metricSub}
                      </p>
                      <div className="mt-4 h-1.5 w-full overflow-hidden rounded-full bg-[#E5E7EB]">
                        <div className="h-full w-3/4 rounded-full bg-[#3366FF]" />
                      </div>
                    </div>
                  </div>

                  <h3 className="mt-5 text-[19px] font-semibold text-white">
                    {card.title}
                  </h3>
                  <p className="mt-2 text-[14px] leading-[1.6] text-white/65">
                    {card.description}
                  </p>
                  </article>
                </ScrollReveal>
              ))}
            </div>

            {/* Pagination dots */}
            <div className="mt-4 flex items-center justify-center gap-2">
              {MONITOR_CARDS.map((c, idx) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => scrollMonitorTo(idx)}
                  aria-label={`Jump to ${c.title}`}
                  className={`h-1.5 rounded-full transition-all cursor-pointer ${
                    idx === monitorIdx
                      ? "w-7 bg-white"
                      : "w-2 bg-white/25 hover:bg-white/45"
                  }`}
                />
              ))}
            </div>
          </div>
        </section>

        {/* =====================================================================
            SECTION 7: CROSS-DEVICE SHOWCASE (Soft Periwinkle Wash)
           ===================================================================== */}
        <section
          className="text-[#161616]"
          style={{
            background:
              "radial-gradient(ellipse 90% 85% at 75% 20%, #B8CEFF 0%, #DCE6FE 45%, #EFF4FF 100%)",
          }}
        >
          <div className="mx-auto max-w-[1260px] px-5 py-20 text-center sm:px-8 lg:py-28">
            <div className="grid grid-cols-1 items-center gap-8 lg:grid-cols-12">
              <ScrollReveal
                variant="left"
                disabled={reducedMotion}
                className="text-center lg:col-span-3 lg:text-right"
              >
                <h2 className="text-[30px] font-semibold tracking-[-0.02em] text-[#161616] sm:text-[34px]">
                  Shelf visibility
                </h2>
              </ScrollReveal>

              {/* Centered Laptop + Tablet + Phone Composite */}
              <ScrollReveal
                variant="scale"
                delayMs={100}
                disabled={reducedMotion}
                className="relative mx-auto flex w-full max-w-[640px] items-end justify-center lg:col-span-6"
              >
                {/* Laptop */}
                <div className="w-[82%] rounded-t-[16px] border-[6px] border-[#1E2025] bg-white p-4 text-left shadow-[0_24px_56px_rgba(22,32,68,0.18)]">
                  <div className="flex items-center justify-between border-b border-[#E5E7EB] pb-2">
                    <span className="text-[11px] font-semibold text-[#161616]">
                      Project A · Workspace
                    </span>
                    <span className="rounded-full bg-[#ECFDF5] px-2 py-0.5 text-[10px] font-semibold text-[#047857]">
                      Live · DEMO-S01
                    </span>
                  </div>
                  <div className="mt-3 grid grid-cols-3 gap-2">
                    <div className="rounded-[8px] bg-[#F4F6FB] p-2.5">
                      <p className="text-[9.5px] text-[#6B7280]">OSA</p>
                      <p className="mt-0.5 text-[16px] font-bold text-[#161616]">
                        92.4%
                      </p>
                    </div>
                    <div className="rounded-[8px] bg-[#F4F6FB] p-2.5">
                      <p className="text-[9.5px] text-[#6B7280]">Units</p>
                      <p className="mt-0.5 text-[16px] font-bold text-[#161616]">
                        48
                      </p>
                    </div>
                    <div className="rounded-[8px] bg-[#FFF7ED] p-2.5">
                      <p className="text-[9.5px] text-[#9A3412]">Review</p>
                      <p className="mt-0.5 text-[16px] font-bold text-[#C2560A]">
                        3
                      </p>
                    </div>
                  </div>
                  <div className="mt-3 space-y-1.5">
                    <div className="flex items-center justify-between rounded-[6px] border border-[#EFF0F6] px-2.5 py-1.5 text-[10.5px]">
                      <span className="font-medium text-[#161616]">
                        Vinamilk 100% Unsweetened 180ml
                      </span>
                      <span className="font-semibold text-[#3366FF]">18</span>
                    </div>
                    <div className="flex items-center justify-between rounded-[6px] border border-[#EFF0F6] px-2.5 py-1.5 text-[10.5px]">
                      <span className="font-medium text-[#161616]">
                        TH true MILK 180ml (Combined)
                      </span>
                      <span className="font-semibold text-[#3366FF]">14</span>
                    </div>
                  </div>
                </div>

                {/* Overlapping Mobile Card on Right */}
                <div className="-ml-10 mb-0 w-[30%] min-w-[132px] rounded-[18px] border-[4px] border-[#1E2025] bg-white p-3 text-left shadow-[0_18px_40px_rgba(22,32,68,0.22)]">
                  <div className="mx-auto mb-2 h-1 w-8 rounded-full bg-[#D1D5DB]" />
                  <p className="text-[10px] font-semibold text-[#161616]">
                    Alerts
                  </p>
                  <div className="mt-2 rounded-[8px] bg-[#FEE2E2] p-2">
                    <p className="text-[9.5px] font-semibold text-[#DC2626]">
                      OOS · Slide 145g
                    </p>
                    <p className="text-[9px] text-[#7F1D1D]">0 units · 10m</p>
                  </div>
                  <div className="mt-1.5 rounded-[8px] bg-[#ECFDF5] p-2">
                    <p className="text-[9.5px] font-semibold text-[#047857]">
                      Restocked +12
                    </p>
                    <p className="text-[9px] text-[#065F46]">Verified</p>
                  </div>
                </div>
              </ScrollReveal>

              <ScrollReveal
                variant="right"
                disabled={reducedMotion}
                className="text-center lg:col-span-3 lg:text-left"
              >
                <h2 className="text-[30px] font-semibold tracking-[-0.02em] text-[#161616] sm:text-[34px]">
                  across devices
                </h2>
              </ScrollReveal>
            </div>

            <ScrollReveal variant="up" delayMs={180} disabled={reducedMotion}>
              <p className="mx-auto mt-10 max-w-[460px] text-[15px] leading-[1.55] text-[#4B5563]">
                Works seamlessly across Windows, Mac, iOS, Android, and modern
                browsers—served statically via AWS Amplify CDN.
              </p>

              {/* Monochrome Platform Icons matching Aura */}
              <div className="mt-6 flex flex-wrap items-center justify-center gap-6 text-[#374151]">
                <Monitor className="h-5 w-5" aria-label="Windows" />
                <Laptop className="h-5 w-5" aria-label="macOS" />
                <Tablet className="h-5 w-5" aria-label="iPadOS" />
                <Smartphone className="h-5 w-5" aria-label="iOS and Android" />
                <Compass className="h-5 w-5" aria-label="Safari and browsers" />
                <Globe className="h-5 w-5" aria-label="Web browsers" />
              </div>
            </ScrollReveal>
          </div>
        </section>

        {/* =====================================================================
            SECTION 8: DARK SERVICES BAND
            8a: Scroll-Revealed Floating Alert Bubbles
            8b: Iridescent Periwinkle-to-Peach Editorial Quote Carousel
            8c: Trust & Platform Highlights Marquee
           ===================================================================== */}
        <section id="alerts" className="bg-[#161616] py-20 lg:py-28">
          <div className="mx-auto max-w-[1260px] px-5 sm:px-8">
            {/* 8a: Floating Alert Bubbles Split */}
            <div
              ref={alertsRef}
              className="grid grid-cols-1 items-center gap-12 lg:grid-cols-12"
            >
              <ScrollReveal
                variant="left"
                disabled={reducedMotion}
                className="lg:col-span-5"
              >
                <h2 className="text-[36px] font-semibold leading-[1.08] tracking-[-0.025em] text-white sm:text-[46px]">
                  Proven fastest, most reliable shelf alerts
                </h2>
                <p className="mt-5 text-[15.5px] leading-[1.6] text-white/75">
                  With retail stockouts, every minute counts. Project A confirms
                  shelf changes across two consecutive 5-minute checks, archives
                  Before &amp; After photos, and lets field teams verify every
                  alert in one click.
                </p>
              </ScrollReveal>

              <div className="lg:col-span-6 lg:col-start-7">
                <div
                  className="relative flex min-h-[400px] flex-col justify-center gap-4 overflow-hidden rounded-[24px] border border-white/10 p-6 sm:p-9"
                  style={{
                    background:
                      "radial-gradient(circle at 22% 30%, #2C3548 0%, #191D26 60%, #14161B 100%)",
                  }}
                >
                  {/* Bubble 1 (Stagger 0ms) */}
                  <div
                    className={`ml-auto w-full max-w-[360px] rounded-[16px] bg-white p-4 text-[#161616] shadow-[0_14px_34px_rgba(0,0,0,0.35)] transition-all duration-700 ${
                      alertsVisible || reducedMotion
                        ? "translate-y-0 opacity-100"
                        : "translate-y-6 opacity-0"
                    }`}
                  >
                    <div className="flex items-center justify-between text-[11.5px] text-[#6B7280]">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-[#161616]">
                        <span className="flex h-5 w-5 items-center justify-center rounded bg-[#3366FF] text-[9px] font-bold text-white">
                          PA
                        </span>
                        Project A
                      </span>
                      <span>now</span>
                    </div>
                    <p className="mt-1.5 text-[13.5px] font-medium leading-snug text-[#161616]">
                      OOS Alert: Vinamilk 100% Unsweetened 180ml dropped to 0
                      units at DEMO-S01
                    </p>
                  </div>

                  {/* Bubble 2 (Stagger 220ms) */}
                  <div
                    style={{
                      transitionDelay: reducedMotion ? "0ms" : "220ms",
                    }}
                    className={`ml-auto w-full max-w-[340px] rounded-[16px] bg-[#F3F4F6] px-4 py-3 text-[#161616] shadow-[0_10px_28px_rgba(0,0,0,0.3)] transition-all duration-700 ${
                      alertsVisible || reducedMotion
                        ? "translate-y-0 opacity-100"
                        : "translate-y-6 opacity-0"
                    }`}
                  >
                    <p className="text-[11px] font-medium text-[#6B7280]">
                      Field Team · Verified Right
                    </p>
                    <p className="mt-1 text-[13px] leading-snug text-[#161616]">
                      Confirmed on Before/After photos — restocking shelf now.
                    </p>
                  </div>

                  {/* Bubble 3 — Blue iMessage-style pill (Stagger 440ms) */}
                  <div
                    style={{
                      transitionDelay: reducedMotion ? "0ms" : "440ms",
                    }}
                    className={`ml-auto w-fit max-w-[300px] rounded-[18px] rounded-br-[4px] bg-[#3366FF] px-4 py-3 text-[13.5px] font-medium text-white shadow-[0_12px_28px_rgba(51,102,255,0.4)] transition-all duration-700 ${
                      alertsVisible || reducedMotion
                        ? "translate-y-0 opacity-100"
                        : "translate-y-6 opacity-0"
                    }`}
                  >
                    Restocked +14 units — back in stock in 15 min
                  </div>
                </div>
              </div>
            </div>

            {/* 8b: Iridescent Periwinkle-to-Peach Editorial Quote Carousel */}
            <ScrollReveal
              variant="scale"
              disabled={reducedMotion}
              className="mt-20"
            >
              <div
                className="relative min-h-[300px] overflow-hidden rounded-[24px] p-8 text-[#161616] sm:min-h-[340px] sm:p-12 lg:p-14"
                style={{
                  background:
                    "linear-gradient(155deg, #8EA6E8 0%, #D7C3C8 52%, #E8C29E 100%)",
                }}
              >
                <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12">
                  <div className="lg:col-span-4">
                    <span className="text-[22px] font-bold tracking-[-0.03em] text-[#161616] sm:text-[26px]">
                      {activeQuote.source}
                    </span>
                  </div>
                  <div className="lg:col-span-8">
                    <blockquote
                      key={activeQuote.source}
                      className="aura-pill-enter text-[22px] font-medium leading-[1.32] tracking-[-0.015em] text-[#161616] sm:text-[28px] lg:text-[31px]"
                    >
                      {activeQuote.quote}
                    </blockquote>
                  </div>
                </div>

                {/* Play/Pause Button bottom-right */}
                <button
                  type="button"
                  onClick={() => setQuotePaused((p) => !p)}
                  aria-label={
                    quotePaused ? "Resume quotes" : "Pause quotes"
                  }
                  className="absolute right-6 bottom-6 flex h-9 w-9 items-center justify-center rounded-full bg-black/25 text-white hover:bg-black/40 transition-colors cursor-pointer"
                >
                  {quotePaused ? (
                    <Play className="h-3.5 w-3.5" />
                  ) : (
                    <Pause className="h-3.5 w-3.5" />
                  )}
                </button>
              </div>

              {/* 4 Dash Pagination Indicators */}
              <div className="mt-5 flex items-center justify-center gap-2">
                {EDITORIAL_QUOTES.map((q, idx) => {
                  const active = idx === quoteIdx;
                  return (
                    <button
                      key={q.source}
                      type="button"
                      onClick={() => setQuoteIdx(idx)}
                      aria-label={`Show quote ${idx + 1}`}
                      className="relative h-1.5 w-9 overflow-hidden rounded-full bg-white/20 cursor-pointer"
                    >
                      {active && (
                        <span
                          key={`${quoteIdx}-${quotePaused ? "p" : "r"}`}
                          className={`absolute inset-0 rounded-full bg-white ${
                            !quotePaused && !reducedMotion
                              ? "aura-dot-progress"
                              : ""
                          }`}
                        />
                      )}
                    </button>
                  );
                })}
              </div>
            </ScrollReveal>

            {/* 8c: Trust & Highlights Marquee */}
            <div className="mt-14 flex items-center gap-4">
              <div
                className="relative flex-1 overflow-hidden"
                style={{
                  maskImage:
                    "linear-gradient(90deg, transparent 0%, #000 8%, #000 92%, transparent 100%)",
                }}
              >
                <div
                  className="aura-marquee-track items-center gap-12"
                  data-paused={trustMarqueePaused || reducedMotion}
                  style={{ ["--marquee-duration" as string]: "34s" }}
                >
                  {[...TRUST_MARQUEE_ITEMS, ...TRUST_MARQUEE_ITEMS].map(
                    (item, idx) => (
                      <span
                        key={`${item.text}-${idx}`}
                        className="inline-flex shrink-0 items-center gap-2.5 text-[14.5px] font-medium text-white/85"
                      >
                        {item.stars && (
                          <span className="inline-flex items-center gap-0.5 text-white">
                            {Array.from({ length: 5 }).map((_, s) => (
                              <Star
                                key={s}
                                className="h-3.5 w-3.5"
                                fill="currentColor"
                              />
                            ))}
                          </span>
                        )}
                        <span>{item.text}</span>
                      </span>
                    )
                  )}
                </div>
              </div>
              <button
                type="button"
                onClick={() => setTrustMarqueePaused((p) => !p)}
                aria-label={
                  trustMarqueePaused
                    ? "Play trust marquee"
                    : "Pause trust marquee"
                }
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-white/20 bg-white/5 text-white/80 hover:bg-white/15 transition-colors cursor-pointer"
              >
                {trustMarqueePaused ? (
                  <Play className="h-3.5 w-3.5" />
                ) : (
                  <Pause className="h-3.5 w-3.5" />
                )}
              </button>
            </div>
          </div>
        </section>

        {/* =====================================================================
            SECTION 9: END-TO-END DATA FLOW (Camera -> AI -> Cloud -> Dashboard)
           ===================================================================== */}
        <section
          id="how-it-works"
          className="text-[#161616]"
          style={{
            background:
              "radial-gradient(ellipse 90% 85% at 25% 15%, #B8CEFF 0%, #DCE6FE 48%, #EFF4FF 100%)",
          }}
        >
          <div className="mx-auto grid max-w-[1260px] grid-cols-1 items-center gap-12 px-5 py-20 sm:px-8 lg:grid-cols-12 lg:gap-16 lg:py-28">
            {/* Left: Heading + Interactive 4-Stage Pipeline Steps */}
            <div className="lg:col-span-6">
              <ScrollReveal variant="up" disabled={reducedMotion}>
                <div className="flex items-center gap-2 text-[13px] font-medium text-[#374151]">
                  <span className="h-2 w-2 bg-[#161616]" />
                  <span>End-to-end architecture</span>
                </div>
                <h2 className="mt-3 text-[36px] font-semibold leading-[1.08] tracking-[-0.025em] text-[#161616] sm:text-[46px]">
                  How data flows from camera to dashboard
                </h2>
              </ScrollReveal>

              <div className="mt-8 divide-y divide-[#B8C6E5] border-t border-b border-[#B8C6E5]">
                {DATA_FLOW_STAGES.map((stage, idx) => {
                  const active = idx === flowIdx;
                  return (
                    <ScrollReveal
                      key={stage.id}
                      variant="up"
                      delayMs={idx * 80}
                      disabled={reducedMotion}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          setFlowIdx(idx);
                          setFlowPaused(true);
                        }}
                        className={`group grid w-full grid-cols-1 gap-2 py-5 text-left transition-colors sm:grid-cols-12 sm:gap-3 cursor-pointer ${
                          active ? "opacity-100" : "opacity-65 hover:opacity-95"
                        }`}
                      >
                        <div className="flex items-center gap-2 text-[13px] font-semibold sm:col-span-3 sm:items-start sm:pt-1">
                          <span
                            className={`h-2 w-2 shrink-0 transition-colors ${
                              active ? "bg-[#3366FF]" : "bg-[#161616]/50"
                            }`}
                          />
                          <span
                            className={active ? "text-[#3366FF]" : "text-[#161616]"}
                          >
                            {stage.step}
                          </span>
                        </div>
                        <div className="sm:col-span-9">
                          <h3 className="text-[19px] font-medium tracking-[-0.015em] text-[#161616]">
                            {stage.title}
                          </h3>
                          <p className="mt-1.5 text-[14px] leading-[1.55] text-[#4B5563]">
                            {stage.description}
                          </p>
                        </div>
                      </button>
                    </ScrollReveal>
                  );
                })}
              </div>

              <div className="mt-8 flex flex-wrap items-center gap-4">
                <Link
                  href={primaryStartHref}
                  className="inline-flex h-[48px] items-center justify-center rounded-full bg-[#3366FF] px-8 text-[15px] font-medium text-white shadow-[0_6px_22px_rgba(51,102,255,0.35)] transition-all hover:bg-[#2554E6]"
                >
                  Start Now
                </Link>
                <button
                  type="button"
                  onClick={() => setFlowPaused((p) => !p)}
                  className="inline-flex h-[44px] items-center gap-2 rounded-full border border-[#9DB2DC] bg-white/60 px-4 text-[13px] font-medium text-[#161616] hover:bg-white transition-colors cursor-pointer"
                >
                  {flowPaused ? (
                    <>
                      <Play className="h-3.5 w-3.5" />
                      <span>Auto-play flow</span>
                    </>
                  ) : (
                    <>
                      <Pause className="h-3.5 w-3.5" />
                      <span>Pause flow</span>
                    </>
                  )}
                </button>
              </div>
            </div>

            {/* Right: Minimalist Monochrome Data Pipeline Card */}
            <ScrollReveal
              variant="scale"
              delayMs={120}
              disabled={reducedMotion}
              className="lg:col-span-6"
            >
              <div className="relative flex flex-col justify-between overflow-hidden rounded-[22px] border border-white/10 bg-[#161616] p-6 text-white shadow-[0_24px_60px_rgba(22,22,22,0.18)] sm:p-8">
                {/* Card Top Header */}
                <div className="flex items-center justify-between border-b border-white/10 pb-4">
                  <span className="text-[11px] font-medium tracking-[0.14em] uppercase text-white/55">
                    Data Pipeline
                  </span>
                  <span className="font-mono text-[11px] text-white/45">
                    0{flowIdx + 1} / 04 · ap-southeast-1
                  </span>
                </div>

                {/* Connected Vertical Pipeline Nodes */}
                <div className="mt-5 flex flex-col">
                  {DATA_FLOW_STAGES.map((stage, idx) => {
                    const active = idx === flowIdx;
                    const passed = idx < flowIdx;
                    const isLast = idx === DATA_FLOW_STAGES.length - 1;
                    return (
                      <React.Fragment key={stage.id}>
                        <button
                          type="button"
                          onClick={() => {
                            setFlowIdx(idx);
                            setFlowPaused(true);
                          }}
                          className={`w-full rounded-[14px] border p-4 text-left transition-all duration-300 cursor-pointer ${
                            active
                              ? "border-white/75 bg-white/[0.06]"
                              : "border-white/[0.09] bg-transparent hover:border-white/25 hover:bg-white/[0.03]"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-3">
                            <div className="flex min-w-0 items-center gap-3.5">
                              <span
                                className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-[9px] transition-colors ${
                                  active
                                    ? "bg-white text-[#161616]"
                                    : "border border-white/15 bg-transparent"
                                }`}
                              >
                                <FlowStageIcon kind={stage.icon} active={active} />
                              </span>
                              <div className="min-w-0">
                                <p
                                  className={`truncate text-[13.5px] font-medium transition-colors ${
                                    active ? "text-white" : "text-white/75"
                                  }`}
                                >
                                  {stage.nodeTitle}
                                </p>
                                <p className="truncate text-[11.5px] text-white/45">
                                  {stage.nodeSub}
                                </p>
                              </div>
                            </div>

                            <span
                              className={`shrink-0 rounded-full px-2.5 py-0.5 font-mono text-[10px] font-medium tracking-[0.04em] transition-colors ${
                                active
                                  ? "bg-white text-[#161616]"
                                  : "border border-white/15 text-white/45"
                              }`}
                            >
                              {stage.payloadTag}
                            </span>
                          </div>

                          {/* Minimal flat payload line for active stage */}
                          {active && (
                            <div className="aura-pill-enter mt-3.5 flex items-center gap-2 border-t border-white/10 pt-3 font-mono text-[11px] text-white/75">
                              <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-white" />
                              <span className="truncate">{stage.payloadPreview}</span>
                            </div>
                          )}
                        </button>

                        {/* Minimal 1px Vertical Data Connector */}
                        {!isLast && (
                          <div
                            aria-hidden="true"
                            className="relative mx-auto my-0.5 h-6 w-px overflow-hidden bg-white/15"
                          >
                            <span
                              className={`absolute inset-x-0 top-0 h-3 ${
                                active || passed
                                  ? "aura-flow-dot bg-gradient-to-b from-transparent via-white/75 to-white"
                                  : "bg-transparent"
                              }`}
                            />
                          </div>
                        )}
                      </React.Fragment>
                    );
                  })}
                </div>

                {/* Card Bottom Latency Note */}
                <div className="mt-5 flex items-center justify-between border-t border-white/10 pt-3.5 text-[11.5px] text-white/45">
                  <span>Click any stage to inspect</span>
                  <span className="font-mono text-white/65">~2–5s end-to-end</span>
                </div>
              </div>
            </ScrollReveal>
          </div>
        </section>
      </main>

      {/* =====================================================================
          SECTION 10: AURA-STYLE DARK FOOTER WITH REDUCED MOTION SWITCH
         ===================================================================== */}
      <footer className="bg-[#161616] text-white">
        <div className="mx-auto max-w-[1260px] px-5 pt-16 pb-12 sm:px-8">
          {/* Top Row: Logo + Quick Workspace Badges */}
          <div className="flex flex-wrap items-center justify-between gap-6 border-b border-white/15 pb-10">
            <Link
              href="/"
              className="flex items-center gap-2.5 text-white hover:opacity-90"
            >
              <Image
                src="/images/logo-database.png"
                alt="Project A logo"
                width={26}
                height={26}
                className="h-[26px] w-[26px] object-contain"
              />
              <span className="text-[18px] font-semibold tracking-[0.14em] uppercase">
                PROJECT A
              </span>
            </Link>

            <div className="flex flex-wrap items-center gap-3">
              <Link
                href="/home"
                className="inline-flex h-[40px] items-center gap-2 rounded-[10px] border border-white/25 px-4 text-[13px] font-medium text-white hover:border-white hover:bg-white/10 transition-colors"
              >
                <span>Open Home Workspace</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
              <Link
                href="/dashboard"
                className="inline-flex h-[40px] items-center gap-2 rounded-[10px] border border-white/25 px-4 text-[13px] font-medium text-white hover:border-white hover:bg-white/10 transition-colors"
              >
                <span>Reports Dashboard</span>
                <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>
          </div>

          {/* 2-Column Link Matrix with → arrows (exact Aura footer pattern) */}
          <div className="grid grid-cols-1 gap-x-14 py-8 sm:grid-cols-2">
            {FOOTER_LINKS.map((link) => (
              <Link
                key={link.href}
                href={link.href}
                className="group flex items-center justify-between border-b border-white/10 py-4 text-[16px] font-medium text-white/90 hover:text-white transition-colors"
              >
                <span>{link.label}</span>
                <ArrowRight className="h-4 w-4 text-white/60 transition-transform group-hover:translate-x-1 group-hover:text-white" />
              </Link>
            ))}
          </div>

          {/* Bottom Legal Row + Live "Turn on Reduced Motion" Toggle Switch */}
          <div className="mt-6 flex flex-wrap items-center justify-between gap-4 border-t border-white/15 pt-8 text-[12.5px] text-white/60">
            <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
              <span>&copy; 2026 Project A — Shelf Analytics.</span>
              <span>AWS ap-southeast-1 (Singapore)</span>
              <span>UTC+7</span>
            </div>

            <button
              type="button"
              role="switch"
              aria-checked={reducedMotion}
              onClick={() => setReducedMotion((v) => !v)}
              className="inline-flex items-center gap-3 text-[12.5px] font-medium text-white/80 hover:text-white cursor-pointer"
            >
              <span>Turn on Reduced Motion</span>
              <span
                className={`relative inline-flex h-[22px] w-[40px] items-center rounded-full border transition-colors ${
                  reducedMotion
                    ? "border-[#3366FF] bg-[#3366FF]"
                    : "border-white/40 bg-transparent"
                }`}
              >
                <span
                  className={`inline-block h-[16px] w-[16px] rounded-full bg-white transition-transform ${
                    reducedMotion ? "translate-x-[20px]" : "translate-x-[2px]"
                  }`}
                />
              </span>
            </button>
          </div>

          {/* 2-Column Technical Footnotes */}
          <div className="mt-8 grid grid-cols-1 gap-6 text-[11.5px] leading-[1.6] text-white/45 md:grid-cols-2">
            <p>
              Platform B Serverless Architecture: Amazon Cognito User Pool with
              SRP authentication and TOTP MFA, AWS WAFv2 Regional WebACL,
              Amazon API Gateway REST API, Python 3.12 Lambda functions, SQS +
              DLQ ingestion, 11 DynamoDB tables with PITR &amp; SSE, and private
              S3 + Glue + Athena warehousing.
            </p>
            <p>
              Privacy notice: All faces are blurred prior to cloud persistence.
              Stored frames live in private encrypted S3 buckets with public
              access blocked and TLS enforced, accessed solely via 15-minute
              presigned URLs after JWT authentication and role authorization.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
