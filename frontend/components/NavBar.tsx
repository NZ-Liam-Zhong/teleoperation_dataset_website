"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useSyncExternalStore } from "react";
import { clearSession, getServerSession, getSession, subscribeToSession } from "@/lib/api";

export function NavBar() {
  // The server never sees localStorage, so the first client render must
  // also render as if there's no session (getServerSession -> null) to
  // avoid a hydration mismatch; useSyncExternalStore swaps in the real
  // value right after hydration completes.
  const session = useSyncExternalStore(subscribeToSession, getSession, getServerSession);
  const router = useRouter();

  function handleLogout() {
    clearSession();
    router.push("/login");
  }

  return (
    <header className="flex items-center justify-between border-b border-neutral-800 bg-neutral-950 px-6 py-3 text-neutral-100">
      <Link href="/dashboard" className="font-semibold">
        Teleoperation Dataset
      </Link>
      {session && (
        <div className="flex items-center gap-4 text-sm text-neutral-400">
          <span>
            {session.orgName} · {session.role}
          </span>
          <button onClick={handleLogout} className="rounded-md border border-neutral-700 px-3 py-1 hover:bg-neutral-800">
            退出登录
          </button>
        </div>
      )}
    </header>
  );
}
