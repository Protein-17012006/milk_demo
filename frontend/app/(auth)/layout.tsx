import React from "react";
import { AuthShell, SignedOutOnly } from "@/components/auth/AuthShell";

export default function AuthGroupLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <AuthShell>
      <SignedOutOnly>{children}</SignedOutOnly>
    </AuthShell>
  );
}
