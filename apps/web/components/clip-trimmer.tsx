"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { ClipWithUrl } from "@/lib/types";

const MIN_DURATION = 5;
const MAX_DURATION = 120;

interface ClipTrimmerProps {
  clip: ClipWithUrl;
  onTrimmed: (updated: { start_time: number; end_time: number }) => void;
  onCancel: () => void;
}

function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  const ms = Math.round((seconds % 1) * 10);
  return `${m}:${s.toString().padStart(2, "0")}.${ms}`;
}

export function ClipTrimmer({ clip, onTrimmed, onCancel }: ClipTrimmerProps) {
  const [startTime, setStartTime] = useState(clip.start_time);
  const [endTime, setEndTime] = useState(clip.end_time);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const duration = endTime - startTime;
  const totalRange = clip.end_time - clip.start_time;

  // Validation
  const tooShort = duration < MIN_DURATION;
  const tooLong = duration > MAX_DURATION;
  const invalid = tooShort || tooLong || startTime < 0 || endTime <= startTime;

  // Range indicator percentages relative to original clip bounds
  const rangeStart = totalRange > 0
    ? Math.max(0, Math.min(100, ((startTime - clip.start_time) / totalRange) * 100))
    : 0;
  const rangeEnd = totalRange > 0
    ? Math.max(0, Math.min(100, ((endTime - clip.start_time) / totalRange) * 100))
    : 100;

  function handleStartChange(value: string) {
    const v = parseFloat(value);
    if (!isNaN(v)) {
      setStartTime(v);
      setError(null);
    }
  }

  function handleEndChange(value: string) {
    const v = parseFloat(value);
    if (!isNaN(v)) {
      setEndTime(v);
      setError(null);
    }
  }

  async function handleSave() {
    if (invalid) return;
    setSaving(true);
    setError(null);

    try {
      const res = await fetch(
        `/api/projects/${clip.project_id}/clips/${clip.id}/trim`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            start_time: startTime,
            end_time: endTime,
          }),
        },
      );

      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.error ?? `Failed to save trim (${res.status})`);
      }

      onTrimmed({ start_time: startTime, end_time: endTime });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="space-y-3 border-t pt-3">
      {/* Visual range indicator */}
      <div className="space-y-1">
        <div className="flex justify-between text-xs text-muted-foreground">
          <span>{formatTime(clip.start_time)}</span>
          <span>Original clip range</span>
          <span>{formatTime(clip.end_time)}</span>
        </div>
        <div className="relative h-3 w-full rounded-full bg-muted overflow-hidden">
          <div
            className="absolute top-0 bottom-0 rounded-full bg-primary/70 transition-all"
            style={{
              left: `${rangeStart}%`,
              width: `${Math.max(0, rangeEnd - rangeStart)}%`,
            }}
          />
        </div>
        <div className="flex justify-between text-xs font-medium">
          <span>{formatTime(startTime)}</span>
          <span>{duration.toFixed(1)}s selected</span>
          <span>{formatTime(endTime)}</span>
        </div>
      </div>

      {/* Time inputs */}
      <div className="grid grid-cols-2 gap-4">
        <div className="space-y-1.5">
          <Label htmlFor="trim-start">Start time (s)</Label>
          <Input
            id="trim-start"
            type="number"
            min={0}
            step={0.5}
            value={startTime}
            onChange={(e) => handleStartChange(e.target.value)}
            disabled={saving}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="trim-end">End time (s)</Label>
          <Input
            id="trim-end"
            type="number"
            min={0}
            step={0.5}
            value={endTime}
            onChange={(e) => handleEndChange(e.target.value)}
            disabled={saving}
          />
        </div>
      </div>

      {/* Validation feedback */}
      {tooShort && (
        <p className="text-sm text-destructive">
          Minimum clip duration is {MIN_DURATION} seconds (currently {duration.toFixed(1)}s).
        </p>
      )}
      {tooLong && (
        <p className="text-sm text-destructive">
          Maximum clip duration is {MAX_DURATION} seconds (currently {duration.toFixed(1)}s).
        </p>
      )}
      {endTime <= startTime && (
        <p className="text-sm text-destructive">
          End time must be after start time.
        </p>
      )}

      {/* Error from API */}
      {error && (
        <p className="text-sm text-destructive">{error}</p>
      )}

      {/* Action buttons */}
      <div className="flex gap-2">
        <Button
          variant="outline"
          size="sm"
          onClick={onCancel}
          disabled={saving}
          className="flex-1"
        >
          Cancel
        </Button>
        <Button
          size="sm"
          onClick={handleSave}
          disabled={invalid || saving}
          className="flex-1"
        >
          {saving ? "Saving..." : "Save Trim"}
        </Button>
      </div>
    </div>
  );
}
