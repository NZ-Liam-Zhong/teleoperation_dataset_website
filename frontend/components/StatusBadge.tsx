import { EpisodeStatus } from "@/lib/types";

const STYLES: Record<EpisodeStatus, string> = {
  uploading: "bg-amber-500/15 text-amber-400 border-amber-500/30",
  completed: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  failed: "bg-red-500/15 text-red-400 border-red-500/30",
};

const LABELS: Record<EpisodeStatus, string> = {
  uploading: "上传中",
  completed: "已完成",
  failed: "失败",
};

export function StatusBadge({ status }: { status: EpisodeStatus }) {
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-xs font-medium ${STYLES[status]}`}>
      {LABELS[status]}
    </span>
  );
}
