"use client";

import { useState } from "react";
import { CheckCircle2, Loader2, ShieldAlert } from "lucide-react";
import { toast } from "sonner";
import { clipApi } from "@/lib/api";

export default function DmcaPage() {
  const [reporterName, setReporterName] = useState("");
  const [reporterEmail, setReporterEmail] = useState("");
  const [targetUrl, setTargetUrl] = useState("");
  const [projectId, setProjectId] = useState("");
  const [workDescription, setWorkDescription] = useState("");
  const [confirmed, setConfirmed] = useState(false);
  const [signature, setSignature] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submittedId, setSubmittedId] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    try {
      const res = await clipApi.submitDmca({
        reporter_name: reporterName,
        reporter_email: reporterEmail,
        target_url: targetUrl,
        project_id: projectId || undefined,
        work_description: workDescription,
        good_faith_confirmed: confirmed,
        signature,
      });
      setSubmittedId(res.id);
      toast.success(res.message);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Could not submit DMCA notice.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl px-4 py-12 sm:px-6 space-y-8">
      <div className="space-y-3">
        <div className="inline-flex items-center gap-2 rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-xs font-semibold text-amber-300">
          <ShieldAlert className="h-3.5 w-3.5" /> Terms of Use &amp; DMCA Takedown Policy
        </div>
        <h1 className="text-3xl font-bold text-white">Content Rights &amp; DMCA Takedown</h1>
        <p className="text-sm text-muted-foreground leading-relaxed">
          ClipForge users must own or hold explicit permission to repurpose any video submitted to
          our pipeline. Uploaded media and rendered exports are automatically purged from object
          storage after the configured retention window.
        </p>
      </div>

      {submittedId ? (
        <div className="rounded-2xl border border-emerald-500/40 bg-emerald-500/10 p-6 space-y-2">
          <div className="flex items-center gap-2 text-emerald-300 font-semibold">
            <CheckCircle2 className="h-5 w-5" /> Takedown Request Recorded
          </div>
          <p className="text-xs text-slate-200">
            Reference ID: <span className="font-mono">{submittedId}</span>. Our compliance team will
            review and act on this notice promptly.
          </p>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="rounded-2xl border border-border bg-card p-6 space-y-4">
          <h2 className="text-lg font-semibold text-white">Submit a DMCA Takedown Notice</h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs text-muted-foreground mb-1">Full Legal Name</label>
              <input
                required
                value={reporterName}
                onChange={(e) => setReporterName(e.target.value)}
                className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs text-muted-foreground mb-1">Contact Email</label>
              <input
                type="email"
                required
                value={reporterEmail}
                onChange={(e) => setReporterEmail(e.target.value)}
                className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm text-white"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs text-muted-foreground mb-1">
                Infringing Share URL or Source URL
              </label>
              <input
                type="url"
                required
                value={targetUrl}
                onChange={(e) => setTargetUrl(e.target.value)}
                placeholder="https://clipforge.app/share/..."
                className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm text-white"
              />
            </div>
            <div>
              <label className="block text-xs text-muted-foreground mb-1">
                Project ID (Optional)
              </label>
              <input
                value={projectId}
                onChange={(e) => setProjectId(e.target.value)}
                className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm text-white"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs text-muted-foreground mb-1">
              Description of Copyrighted Work
            </label>
            <textarea
              required
              minLength={20}
              rows={4}
              value={workDescription}
              onChange={(e) => setWorkDescription(e.target.value)}
              placeholder="Identify the original copyrighted work and provide URLs or registration details."
              className="w-full rounded-xl border border-border bg-background p-3 text-sm text-white"
            />
          </div>

          <label className="flex items-start gap-2.5 text-xs text-muted-foreground cursor-pointer">
            <input
              type="checkbox"
              required
              checked={confirmed}
              onChange={(e) => setConfirmed(e.target.checked)}
              className="mt-0.5 accent-primary"
            />
            <span>
              I have a good-faith belief that use of the material in the manner complained of is not
              authorized by the copyright owner, its agent, or the law, and the information in this
              notification is accurate under penalty of perjury.
            </span>
          </label>

          <div>
            <label className="block text-xs text-muted-foreground mb-1">Electronic Signature</label>
            <input
              required
              value={signature}
              onChange={(e) => setSignature(e.target.value)}
              placeholder="/s/ Full Name"
              className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm text-white"
            />
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-xl bg-brand-gradient px-6 py-3 text-sm font-bold text-white disabled:opacity-50"
          >
            {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
            Submit Takedown Notice
          </button>
        </form>
      )}
    </div>
  );
}
