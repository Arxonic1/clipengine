"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import type { ClipWithUrl } from "@/lib/types";

interface CropEditorProps {
  clip: ClipWithUrl;
  onSaved: (cropX: number) => void;
  onCancel: () => void;
}

export function CropEditor({ clip, onSaved, onCancel }: CropEditorProps) {
  const [cropX, setCropX] = useState(clip.crop_x ?? 0.5);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSave() {
    setSaving(true);
    setError(null);

    try {
      const res = await fetch(
        `/api/projects/${clip.project_id}/clips/${clip.id}/crop`,
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ crop_x: cropX }),
        }
      );

      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.error ?? `Failed to save crop (${res.status})`);
      }

      onSaved(cropX);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setSaving(false);
    }
  }

  const previewLeft = `${cropX * 100}%`;

  return (
    <div className="space-y-3 border-t pt-3">
      <Label className="text-xs">Crop Position</Label>

      {/* Visual crop preview */}
      {clip.thumbnail_url && (
        <div className="relative w-full overflow-hidden rounded bg-muted">
          <div className="relative aspect-video">
            <img
              src={clip.thumbnail_url}
              alt="Frame"
              className="h-full w-full object-cover"
            />
            {/* 9:16 crop region overlay */}
            <div className="absolute inset-0 bg-black/50" />
            <div
              className="absolute top-0 bottom-0 border-2 border-primary bg-transparent"
              style={{
                width: "33%",
                left: `${Math.max(0, Math.min(67, cropX * 100 - 16.5))}%`,
              }}
            />
          </div>
        </div>
      )}

      {/* Slider */}
      <div className="space-y-1">
        <input
          type="range"
          min={0}
          max={1}
          step={0.01}
          value={cropX}
          onChange={(e) => setCropX(parseFloat(e.target.value))}
          className="w-full accent-primary"
          disabled={saving}
        />
        <div className="flex justify-between text-xs text-muted-foreground">
          <span>Left</span>
          <span>{Math.round(cropX * 100)}%</span>
          <span>Right</span>
        </div>
      </div>

      {/* Quick position buttons */}
      <div className="flex gap-1">
        {[
          { label: "Left", value: 0.2 },
          { label: "Center-L", value: 0.35 },
          { label: "Center", value: 0.5 },
          { label: "Center-R", value: 0.65 },
          { label: "Right", value: 0.8 },
        ].map((preset) => (
          <button
            key={preset.label}
            type="button"
            onClick={() => setCropX(preset.value)}
            className={`flex-1 py-1 text-xs rounded border transition-colors ${
              Math.abs(cropX - preset.value) < 0.05
                ? "border-primary bg-primary/10 font-medium"
                : "border-border hover:border-primary/50"
            }`}
            disabled={saving}
          >
            {preset.label}
          </button>
        ))}
      </div>

      {error && <p className="text-sm text-destructive">{error}</p>}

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
          disabled={saving}
          className="flex-1"
        >
          {saving ? "Saving..." : "Save Crop"}
        </Button>
      </div>
    </div>
  );
}
