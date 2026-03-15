"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Download, Play, Pause, ChevronDown, ChevronUp, Scissors, Move } from "lucide-react";
import type { ClipWithUrl } from "@/lib/types";
import { useState, useRef } from "react";
import { ClipTrimmer } from "@/components/clip-trimmer";
import { CropEditor } from "@/components/crop-editor";

function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

function scoreColor(score: number): string {
  if (score >= 0.8) return "text-green-600";
  if (score >= 0.6) return "text-yellow-600";
  return "text-orange-600";
}

export function ClipCard({ clip: initialClip }: { clip: ClipWithUrl }) {
  const [clip, setClip] = useState(initialClip);
  const [playing, setPlaying] = useState(false);
  const [expanded, setExpanded] = useState(false);
  const [trimming, setTrimming] = useState(false);
  const [cropping, setCropping] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);

  function togglePlay() {
    if (!clip.video_url) return;
    if (playing) {
      videoRef.current?.pause();
      setPlaying(false);
    } else {
      setPlaying(true);
    }
  }

  return (
    <Card className="overflow-hidden">
      {/* Video preview area */}
      <div className="relative aspect-[9/16] bg-black max-h-96">
        {playing && clip.video_url ? (
          <div className="relative h-full w-full">
            <video
              ref={videoRef}
              src={clip.video_url}
              controls
              autoPlay
              className="h-full w-full object-contain"
              onEnded={() => setPlaying(false)}
              onPause={() => setPlaying(false)}
              onPlay={() => setPlaying(true)}
            />
          </div>
        ) : (
          <button
            onClick={togglePlay}
            className="flex h-full w-full items-center justify-center group relative"
            disabled={!clip.video_url}
          >
            {clip.thumbnail_url ? (
              <img
                src={clip.thumbnail_url}
                alt={clip.title}
                className="h-full w-full object-cover"
              />
            ) : null}
            <div className="absolute inset-0 flex items-center justify-center bg-black/20 group-hover:bg-black/40 transition-colors">
              <Play className="h-14 w-14 text-white/90 drop-shadow-lg" />
            </div>
            {/* Score badge overlay */}
            <div className="absolute top-2 right-2">
              <span className={`text-xs font-bold px-2 py-1 rounded-full bg-black/60 text-white`}>
                {Math.round(clip.score * 100)}%
              </span>
            </div>
          </button>
        )}
      </div>

      <CardHeader className="p-4 pb-2">
        <div className="flex items-start justify-between gap-2">
          <CardTitle className="text-sm leading-tight">{clip.title}</CardTitle>
          <Badge variant="secondary" className="shrink-0 text-xs">
            #{clip.rank}
          </Badge>
        </div>
        <CardDescription className="text-xs">
          {formatTime(clip.start_time)} – {formatTime(clip.end_time)} ·{" "}
          {Math.round(clip.duration)}s
        </CardDescription>
      </CardHeader>

      <CardContent className="p-4 pt-0 space-y-3">
        {/* Hook text (caption overlay text) */}
        {clip.hook_text && (
          <p className="text-xs font-bold uppercase tracking-wide text-primary">
            {clip.hook_text}
          </p>
        )}

        {/* Tags */}
        {clip.tags && clip.tags.length > 0 && (
          <div className="flex flex-wrap gap-1">
            {clip.tags.map((tag) => (
              <Badge key={tag} variant="outline" className="text-xs">
                {tag}
              </Badge>
            ))}
          </div>
        )}

        {/* Trim controls */}
        {trimming ? (
          <ClipTrimmer
            clip={clip}
            onTrimmed={(updated) => {
              setClip({ ...clip, start_time: updated.start_time, end_time: updated.end_time, duration: updated.end_time - updated.start_time });
              setTrimming(false);
            }}
            onCancel={() => setTrimming(false)}
          />
        ) : cropping ? (
          <CropEditor
            clip={clip}
            onSaved={(cropX) => {
              setClip({ ...clip, crop_x: cropX });
              setCropping(false);
            }}
            onCancel={() => setCropping(false)}
          />
        ) : (
          <div className="flex gap-2">
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setTrimming(true)}
              className="flex-1 text-xs"
            >
              <Scissors className="mr-2 h-3 w-3" />
              Trim
            </Button>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => setCropping(true)}
              className="flex-1 text-xs"
            >
              <Move className="mr-2 h-3 w-3" />
              Crop
            </Button>
          </div>
        )}

        {/* Expandable details */}
        <button
          onClick={() => setExpanded(!expanded)}
          className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground transition-colors w-full"
        >
          {expanded ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
          {expanded ? "Less info" : "Why this clip?"}
        </button>

        {expanded && (
          <div className="space-y-2 text-xs text-muted-foreground border-t pt-2">
            {/* AI reasoning */}
            {clip.ai_reasoning && (
              <div>
                <span className="font-medium text-foreground">AI reasoning: </span>
                {clip.ai_reasoning}
              </div>
            )}
            {/* Transcript excerpt */}
            <div>
              <span className="font-medium text-foreground">Transcript: </span>
              <span className="line-clamp-4">{clip.transcript_text}</span>
            </div>
            {/* Score breakdown */}
            <div>
              <span className="font-medium text-foreground">Viral score: </span>
              <span className={scoreColor(clip.score)}>
                {Math.round(clip.score * 100)}%
              </span>
            </div>
          </div>
        )}

        {/* Download */}
        {clip.video_url && (
          <a
            href={clip.video_url}
            download={`${clip.title}.mp4`}
            className={buttonVariants({ variant: "outline", size: "sm", className: "w-full" })}
          >
            <Download className="mr-2 h-3 w-3" />
            Download
          </a>
        )}
      </CardContent>
    </Card>
  );
}
