"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, getSession } from "@/lib/api";
import { EpisodeListItem, FeedEvent, Robot } from "@/lib/types";
import { EpisodeCard } from "@/components/EpisodeCard";
import { NavBar } from "@/components/NavBar";
import { useFeedSocket } from "@/lib/useFeedSocket";

export default function DashboardPage() {
  const router = useRouter();
  const [episodes, setEpisodes] = useState<EpisodeListItem[]>([]);
  const [robots, setRobots] = useState<Robot[]>([]);
  const [robotId, setRobotId] = useState("");
  const [status, setStatus] = useState("");
  const [taskName, setTaskName] = useState("");
  const [loading, setLoading] = useState(true);
  const [live, setLive] = useState(false);

  const loadEpisodes = useCallback(async () => {
    const params = new URLSearchParams();
    if (robotId) params.set("robot_id", robotId);
    if (status) params.set("status", status);
    if (taskName) params.set("task_name", taskName);
    try {
      const data = await apiFetch<EpisodeListItem[]>(`/episodes?${params.toString()}`);
      setEpisodes(data);
    } finally {
      setLoading(false);
    }
  }, [robotId, status, taskName]);

  useEffect(() => {
    if (!getSession()) {
      router.push("/login");
      return;
    }
    apiFetch<Robot[]>("/robots").then(setRobots).catch(() => {});
  }, [router]);

  useEffect(() => {
    loadEpisodes();
  }, [loadEpisodes]);

  useFeedSocket(
    useCallback(
      (event: FeedEvent) => {
        setLive(true);
        setTimeout(() => setLive(false), 1500);
        setEpisodes((prev) => {
          const withoutDup = prev.filter((e) => e.id !== event.episode.id);
          return [event.episode, ...withoutDup];
        });
      },
      []
    )
  );

  return (
    <div className="min-h-screen bg-neutral-950 text-neutral-100">
      <NavBar />
      <main className="mx-auto max-w-7xl px-6 py-6">
        <div className="mb-4 flex items-center gap-2">
          <h1 className="text-lg font-semibold">实时 Episode 数据流</h1>
          <span className={`h-2 w-2 rounded-full ${live ? "bg-emerald-400" : "bg-neutral-700"} transition`} />
        </div>

        <div className="mb-6 flex flex-wrap gap-3">
          <select
            value={robotId}
            onChange={(e) => setRobotId(e.target.value)}
            className="rounded-md border border-neutral-700 bg-neutral-900 px-3 py-1.5 text-sm"
          >
            <option value="">全部机器人</option>
            {robots.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="rounded-md border border-neutral-700 bg-neutral-900 px-3 py-1.5 text-sm"
          >
            <option value="">全部状态</option>
            <option value="uploading">上传中</option>
            <option value="completed">已完成</option>
            <option value="failed">失败</option>
          </select>
          <input
            value={taskName}
            onChange={(e) => setTaskName(e.target.value)}
            placeholder="按任务名搜索"
            className="rounded-md border border-neutral-700 bg-neutral-900 px-3 py-1.5 text-sm placeholder:text-neutral-600"
          />
        </div>

        {loading ? (
          <p className="text-sm text-neutral-500">加载中…</p>
        ) : episodes.length === 0 ? (
          <p className="text-sm text-neutral-500">还没有可见的 episode 数据。</p>
        ) : (
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {episodes.map((ep) => (
              <EpisodeCard key={ep.id} episode={ep} />
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
