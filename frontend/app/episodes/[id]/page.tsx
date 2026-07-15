"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { apiFetch, getSession } from "@/lib/api";
import { EpisodeDetail } from "@/lib/types";
import { StatusBadge } from "@/components/StatusBadge";
import { NavBar } from "@/components/NavBar";
import { ActionChart } from "@/components/ActionChart";

interface ActionsResponse {
  columns: string[];
  rows: Record<string, number>[];
}

export default function EpisodeDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const router = useRouter();
  const [episode, setEpisode] = useState<EpisodeDetail | null>(null);
  const [actions, setActions] = useState<ActionsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!getSession()) {
      router.push("/login");
      return;
    }
    apiFetch<EpisodeDetail>(`/episodes/${id}`)
      .then(setEpisode)
      .catch(() => setError("无法加载 episode，或你没有权限查看"));
    apiFetch<ActionsResponse>(`/episodes/${id}/actions`)
      .then(setActions)
      .catch(() => setActions({ columns: [], rows: [] }));
  }, [id, router]);

  if (error) {
    return (
      <div className="min-h-screen bg-neutral-950 text-neutral-100">
        <NavBar />
        <main className="mx-auto max-w-3xl px-6 py-10">
          <p className="text-red-400">{error}</p>
          <Link href="/dashboard" className="mt-4 inline-block text-sm text-blue-400 hover:underline">
            ← 返回列表
          </Link>
        </main>
      </div>
    );
  }

  if (!episode) {
    return (
      <div className="min-h-screen bg-neutral-950 text-neutral-100">
        <NavBar />
        <main className="mx-auto max-w-3xl px-6 py-10 text-sm text-neutral-500">加载中…</main>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-neutral-950 text-neutral-100">
      <NavBar />
      <main className="mx-auto max-w-5xl px-6 py-8">
        <Link href="/dashboard" className="text-sm text-blue-400 hover:underline">
          ← 返回列表
        </Link>

        <div className="mt-3 flex flex-wrap items-center gap-3">
          <h1 className="text-xl font-semibold">{episode.task_name}</h1>
          <StatusBadge status={episode.status} />
          {episode.success != null && (
            <span className={episode.success ? "text-sm text-emerald-400" : "text-sm text-red-400"}>
              {episode.success ? "任务成功" : "任务失败"}
            </span>
          )}
        </div>

        <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2 text-sm text-neutral-400 sm:grid-cols-4">
          <div>
            <dt className="text-neutral-600">机器人</dt>
            <dd className="text-neutral-200">{episode.robot_name ?? episode.robot_id}</dd>
          </div>
          <div>
            <dt className="text-neutral-600">操作员</dt>
            <dd className="text-neutral-200">{episode.operator ?? "—"}</dd>
          </div>
          <div>
            <dt className="text-neutral-600">帧数 / FPS</dt>
            <dd className="text-neutral-200">
              {episode.num_frames ?? "—"} / {episode.fps ?? "—"}
            </dd>
          </div>
          <div>
            <dt className="text-neutral-600">上传时间</dt>
            <dd className="text-neutral-200">{new Date(episode.created_at).toLocaleString()}</dd>
          </div>
        </dl>

        <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="overflow-hidden rounded-lg border border-neutral-800 bg-black">
            {episode.video_url ? (
              <video src={episode.video_url} controls className="h-full w-full" />
            ) : (
              <div className="flex aspect-video items-center justify-center text-sm text-neutral-600">视频不可用</div>
            )}
          </div>

          <div className="rounded-lg border border-neutral-800 bg-neutral-900 p-4">
            <h2 className="mb-2 text-sm font-medium text-neutral-300">动作轨迹</h2>
            {actions ? <ActionChart columns={actions.columns} rows={actions.rows} /> : (
              <p className="text-sm text-neutral-500">加载中…</p>
            )}
          </div>
        </div>
      </main>
    </div>
  );
}
