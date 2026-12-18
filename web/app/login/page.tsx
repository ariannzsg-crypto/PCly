"use client";

import { Suspense } from "react";
import { useSearchParams } from "next/navigation";
import AuthForm from "@/components/AuthForm";

function LoginInner() {
  const params = useSearchParams();
  const tab = params.get("tab") === "register" ? "register" : "login";
  return <AuthForm initialTab={tab} />;
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginInner />
    </Suspense>
  );
}
