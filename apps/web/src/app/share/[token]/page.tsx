"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Clock, Sparkles } from "lucide-react";
import { clipApi, formatTimecode } from "@/lib/api";
import { ClipCard } from "@/components/clip-card";

export default function ShareProjectPage() {
  const { token } = useParams<{ token: string }>();

  const { data: project, isLoading, error } = useQuery({
    queryKey: ["share", token],
    queryFn: () => clipApi.getSharedProject(token),
    enabled: !!token,
  });

  if (isLoading) {
    return <div className="mx-auto max-w-6xl px-4 py-16 text-center text-muted-foreground">Loading shared preview...</div>;
  }

  if (error || !project) {
    return (
      <div className="mx-auto max-w-lg px-4 py-20 text-center space-y-3">
        <h1 className="text-xl font-bold text-white">Share link not found</h1>
        <p className="text-sm text-muted-foreground">This project may have been removed or expired.</p>
        <Link href="/" className="text-primary text-sm underline">
          Create your own clips with ClipForge
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6 space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 rounded-2xl border border-border bg-card p-6">
        <div className="space-y-1">
          <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary">
            <Sparkles className="h-3.5 w-3.5" /> Shared ClipForge Preview
          </div>
          <h1 className="text-2xl font-bold text-white">{project.title}</h1>
          <div className="flex items-center gap-4 text-xs text-muted-foreground">
            {project.channel && <span>{project.channel}</span>}
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5" /> {formatTimecode(project.duration)}
            </span>
          </div>
        </div>
        <Link
          href="/"
          className="rounded-xl bg-brand-gradient px-5 py-2.5 text-sm font-bold text-white text-center"
        >
          Make Your Own Clips
        </Link>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
        {project.clips.map((clip) => (
          <ClipCard key={clip.id} clip={clip} readOnly />
        ))}
      </div>
    </div>
  );
}
