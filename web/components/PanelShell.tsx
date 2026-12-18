"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/Providers";
import Particles from "@/components/Background";
import Sidebar from "@/components/Sidebar";
import Topbar from "@/components/Topbar";

export default function PanelShell({ children }: { children: React.ReactNode }) {
  const { auth, user, ready } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (ready && !auth) router.replace("/login");
  }, [ready, auth, router]);

  if (!ready || !auth) {
    return (
      <div className="boot-screen">
        <div className="brand-mark big"><span>P</span></div>
        <p>PCly</p>
      </div>
    );
  }

  return (
    <>
      <Particles />
      <div className="app-shell">
        <Sidebar />
        <div className="main">
          <Topbar />
          <main className="page">{children}</main>
        </div>
      </div>
      {!user && <div className="sr-only">loading account</div>}
    </>
  );
}
