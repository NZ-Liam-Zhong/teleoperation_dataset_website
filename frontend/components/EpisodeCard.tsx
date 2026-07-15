import Link from "next/link";
import { EpisodeListItem } from "@/lib/types";
import { StatusBadge } from "@/components/StatusBadge";

export function EpisodeCard({ episode }: { episode: EpisodeListItem }) {
  return (
    <Link
      href={`/episodes/${episode.id}`}
      className="group flex flex-col overflow-hidden rounded-lg border border-neutral-800 bg-neutral-900 transition hover:border-neutral-600"
    >
      <div className="aspect-video w-full bg-neutral-950">
        {episode.thumbnail_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={episode.thumbnail_url} alt={episode.task_name} className="h-full w-full object-cover" />
        ) : (
          <div className="flex h-full w-full items-center justify-center text-sm text-neutral-600">无预览</div>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-1 p-3">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate font-medium text-neutral-100">{episode.task_name}</span>
          <StatusBadge status={episode.status} />
        </div>
        <div className="text-xs text-neutral-400">
          {episode.robot_name ?? episode.robot_id} {episode.operator ? `· ${episode.operator}` : ""}
        </div>
        <div className="mt-1 flex items-center justify-between text-xs text-neutral-500">
          <span>{episode.num_frames != null ? `${episode.num_frames} 帧` : "—"}</span>
          <span>{new Date(episode.created_at).toLocaleString()}</span>
        </div>
        {episode.success != null && (
          <span className={episode.success ? "text-xs text-emerald-400" : "text-xs text-red-400"}>
            {episode.success ? "成功" : "失败"}
          </span>
        )}
      </div>
    </Link>
  );
}
