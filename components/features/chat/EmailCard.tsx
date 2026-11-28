import { Mail } from "lucide-react";

interface EmailCardProps {
  to: string;
  cc?: string;
  subject: string;
  body: string;
}

export function EmailCard({ to, cc, subject, body }: EmailCardProps) {
  return (
    <div className="my-1 overflow-hidden rounded-[8px] border border-white/[0.08] bg-[#1f2a3d]">
      <div className="flex items-center gap-2 border-b border-white/[0.06] bg-[#101c2e] px-3.5 py-2">
        <Mail className="h-3.5 w-3.5 shrink-0 text-white/30" />
        <span className="font-mono text-[10.5px] font-semibold uppercase tracking-wider text-white/40">
          Email Draft
        </span>
      </div>

      <div className="divide-y divide-white/[0.06] border-b border-white/[0.06] px-3.5">
        <div className="flex items-baseline gap-3 py-2">
          <span className="w-10 shrink-0 font-mono text-[10.5px] uppercase tracking-wider text-white/30">
            To
          </span>
          <span className="text-[12.5px] text-white/80">{to}</span>
        </div>
        {cc && (
          <div className="flex items-baseline gap-3 py-2">
            <span className="w-10 shrink-0 font-mono text-[10.5px] uppercase tracking-wider text-white/30">
              Cc
            </span>
            <span className="text-[12.5px] text-white/55">{cc}</span>
          </div>
        )}
        <div className="flex items-baseline gap-3 py-2">
          <span className="w-10 shrink-0 font-mono text-[10.5px] uppercase tracking-wider text-white/30">
            Re
          </span>
          <span className="text-[12.5px] font-medium text-white/80">{subject}</span>
        </div>
      </div>

      <div className="px-3.5 py-3">
        <p className="whitespace-pre-wrap text-[12.5px] leading-relaxed text-white/70">{body}</p>
      </div>
    </div>
  );
}
