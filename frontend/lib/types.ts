export type EpisodeStatus = "uploading" | "completed" | "failed";

export interface EpisodeListItem {
  id: string;
  robot_id: string;
  robot_name: string | null;
  org_id: string;
  task_name: string;
  operator: string | null;
  status: EpisodeStatus;
  success: boolean | null;
  num_frames: number | null;
  started_at: string | null;
  ended_at: string | null;
  created_at: string;
  thumbnail_url: string | null;
}

export interface EpisodeDetail extends EpisodeListItem {
  fps: number | null;
  action_dim: number | null;
  camera_names: string[] | null;
  tags: string[] | null;
  video_url: string | null;
  data_url: string | null;
}

export interface Robot {
  id: string;
  org_id: string;
  name: string;
  created_at: string;
}

export interface FeedEvent {
  type: "episode_created" | "episode_completed";
  episode: EpisodeListItem;
}
