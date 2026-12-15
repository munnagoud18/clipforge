"use client";

import Link from "next/link";
import { useSession } from "next-auth/react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Bell, Crown, Loader2, Save } from "lucide-react";
import { toast } from "sonner";
import { clipApi } from "@/lib/api";

export default function SettingsPage() {
  const { data: session, status } = useSession();

  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: clipApi.getMe,
    enabled: !!session,
  });

  const { data: usage } = useQuery({
    queryKey: ["usage"],
    queryFn: clipApi.getUsage,
    enabled: !!session,
  });

  const [name, setName] = useState("");
  const [webhookUrl, setWebhookUrl] = useState("");
  const [emailNotifs, setEmailNotifs] = useState(true);

  useEffect(() => {
    if (!me) return;
    setName(me.name || "");
    setWebhookUrl(me.webhook_url || "");
    setEmailNotifs(me.email_notifications);
  }, [me]);

  const saveMutation = useMutation({
    mutationFn: () =>
      clipApi.updateSettings({
        name,
        webhook_url: webhookUrl,
        email_notifications: emailNotifs,
      }),
    onSuccess: () => toast.success("Settings saved!"),
    onError: (e: Error) => toast.error(e.message),
  });

  if (status === "unauthenticated") {
    return (
      <div className="mx-auto max-w-md px-4 py-20 text-center space-y-4">
        <h1 className="text-2xl font-bold text-white">Sign in required</h1>
        <Link href="/login" className="inline-flex rounded-xl bg-brand-gradient px-6 py-2.5 text-sm font-bold text-white">
          Sign In
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl px-4 py-10 sm:px-6 space-y-8">
      <div>
        <h1 className="text-2xl sm:text-3xl font-bold text-white">Account &amp; Billing</h1>
        <p className="text-sm text-muted-foreground">
          Manage your subscription, usage limits, and completion notifications.
        </p>
      </div>

      {/* Plan Status */}
      <div className="rounded-2xl border border-border bg-card p-6 space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="inline-flex items-center gap-2 text-xs font-semibold text-emerald-400">
              <Crown className="h-4 w-4" />
              Free Forever Edition
            </div>
            <h2 className="text-xl font-bold text-white">All Features Unlocked ($0/mo)</h2>
            {usage && (
              <p className="text-xs text-muted-foreground">
                Max resolution: {usage.max_resolution} · Watermark: None ·{" "}
                {usage.monthly_videos_used} videos / {usage.monthly_minutes_used} min processed
              </p>
            )}
          </div>

          <Link
            href="/"
            className="inline-flex items-center gap-2 rounded-xl bg-brand-gradient px-5 py-2.5 text-xs font-bold text-white"
          >
            Create Clips
          </Link>
        </div>
      </div>

      {/* Profile & Notifications */}
      <div className="rounded-2xl border border-border bg-card p-6 space-y-4">
        <h2 className="text-base font-semibold text-white flex items-center gap-2">
          <Bell className="h-4 w-4 text-primary" /> Profile &amp; Completion Notifications
        </h2>

        <div className="space-y-3">
          <div>
            <label className="block text-xs text-muted-foreground mb-1">Display Name</label>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm text-white"
            />
          </div>

          <div>
            <label className="block text-xs text-muted-foreground mb-1">
              Completion Webhook URL (Signed via HMAC-SHA256)
            </label>
            <input
              type="url"
              value={webhookUrl}
              onChange={(e) => setWebhookUrl(e.target.value)}
              placeholder="https://your-app.com/webhooks/clipforge"
              className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm text-white"
            />
          </div>

          <label className="inline-flex items-center gap-2.5 text-sm text-slate-300 cursor-pointer pt-1">
            <input
              type="checkbox"
              checked={emailNotifs}
              onChange={(e) => setEmailNotifs(e.target.checked)}
              className="accent-primary"
            />
            Send email notification when clips finish rendering
          </label>
        </div>

        <button
          type="button"
          disabled={saveMutation.isPending}
          onClick={() => saveMutation.mutate()}
          className="inline-flex items-center gap-2 rounded-xl bg-brand-gradient px-5 py-2.5 text-xs font-bold text-white"
        >
          {saveMutation.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
          Save Settings
        </button>
      </div>
    </div>
  );
}
