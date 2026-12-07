"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, LayoutDashboard } from "lucide-react";

type HomeAuthVariant = "nav" | "hero" | "cta" | "footer";

interface HomeAuthActionsProps {
  variant: HomeAuthVariant;
}

/**
 * Renders auth-aware navigation CTAs on the public homepage without causing SSR
 * hydration mismatches (reads localStorage token after mount).
 */
export function HomeAuthActions({ variant }: HomeAuthActionsProps) {
  const [isAuthenticated, setIsAuthenticated] = useState(false);

  useEffect(() => {
    setIsAuthenticated(Boolean(localStorage.getItem("token")));
  }, []);

  if (variant === "nav") {
    if (isAuthenticated) {
      return (
        <div className="flex items-center gap-3">
          <Link
            href="/dashboard"
            className="px-4 py-2 text-sm font-medium text-white bg-[#03AD8C] hover:bg-[#028f74] rounded-lg shadow-sm shadow-[#03AD8C]/30 transition-all flex items-center gap-1.5"
          >
            <LayoutDashboard className="w-4 h-4" />
            Go to Dashboard
          </Link>
        </div>
      );
    }

    return (
      <div className="flex items-center gap-3">
        <Link
          href="/login"
          className="px-4 py-2 text-sm font-medium text-slate-700 hover:text-slate-900 hover:bg-slate-100 rounded-lg transition-all"
        >
          Sign In
        </Link>
        <Link
          href="/register"
          className="px-4 py-2 text-sm font-medium text-white bg-[#03AD8C] hover:bg-[#028f74] rounded-lg shadow-sm shadow-[#03AD8C]/30 transition-all flex items-center gap-1.5"
        >
          Get Started <ArrowRight className="w-4 h-4" />
        </Link>
      </div>
    );
  }

  if (variant === "hero") {
    if (isAuthenticated) {
      return (
        <div className="mt-10 flex flex-col sm:flex-row gap-4 justify-center items-center">
          <Link
            href="/dashboard"
            className="px-8 py-3.5 bg-[#03AD8C] hover:bg-[#028f74] text-white rounded-xl text-base font-semibold shadow-lg shadow-[#03AD8C]/20 transition-all duration-200 flex items-center gap-2 w-full sm:w-auto justify-center"
          >
            <LayoutDashboard className="w-4 h-4" />
            Go to Dashboard <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      );
    }

    return (
      <div className="mt-10 flex flex-col sm:flex-row gap-4 justify-center items-center">
        <Link
          href="/register"
          className="px-8 py-3.5 bg-[#03AD8C] hover:bg-[#028f74] text-white rounded-xl text-base font-semibold shadow-lg shadow-[#03AD8C]/20 transition-all duration-200 flex items-center gap-2 w-full sm:w-auto justify-center"
        >
          Launch Free Workspace <ArrowRight className="w-4 h-4" />
        </Link>
        <Link
          href="/login"
          className="px-8 py-3.5 bg-white hover:bg-slate-50 text-slate-700 border border-slate-300 hover:border-slate-400 rounded-xl text-base font-semibold shadow-sm transition-all duration-200 w-full sm:w-auto text-center"
        >
          Sign In to Dashboard
        </Link>
      </div>
    );
  }

  if (variant === "cta") {
    if (isAuthenticated) {
      return (
        <div className="flex flex-col sm:flex-row gap-4 justify-center items-center">
          <Link
            href="/dashboard"
            className="px-8 py-4 bg-white hover:bg-slate-50 text-[#027a63] rounded-xl text-base font-semibold shadow-md transition-all duration-200 flex items-center gap-2"
          >
            <LayoutDashboard className="w-4 h-4" />
            Go to Dashboard
          </Link>
        </div>
      );
    }

    return (
      <div className="flex flex-col sm:flex-row gap-4 justify-center items-center">
        <Link
          href="/register"
          className="px-8 py-4 bg-white hover:bg-slate-50 text-[#027a63] rounded-xl text-base font-semibold shadow-md transition-all duration-200"
        >
          Get Started for Free
        </Link>
        <Link
          href="/login"
          className="px-8 py-4 bg-[#02725d] hover:bg-[#02604e] text-white border border-white/20 rounded-xl text-base font-semibold transition-all duration-200"
        >
          Sign In to Existing Account
        </Link>
      </div>
    );
  }

  // footer
  if (isAuthenticated) {
    return (
      <div className="flex items-center gap-6">
        <Link href="/dashboard" className="hover:text-slate-700 transition-colors">
          Dashboard
        </Link>
      </div>
    );
  }

  return (
    <div className="flex items-center gap-6">
      <Link href="/login" className="hover:text-slate-700 transition-colors">
        Sign In
      </Link>
      <Link href="/register" className="hover:text-slate-700 transition-colors">
        Register
      </Link>
    </div>
  );
}
