// The questions the page asks when something looks unusual, two at most, orange outline (3.2). Nothing when none.

import React from "react";
import type { ApiModelPage } from "@/lib/api-types";

export function Questions({ page }: { page: ApiModelPage }) {
  return (
    <>
      {page.questions.map((question) => (
        <section key={question.rule} data-model-question={question.rule} className="rounded-2xl border border-[var(--mark)] bg-[var(--canvas-bg)] p-5 text-body">
          Something looks unusual.
        </section>
      ))}
    </>
  );
}
