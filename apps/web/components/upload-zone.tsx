"use client";

import { useCallback } from "react";
import { Upload, FileVideo } from "lucide-react";
import { Progress } from "@/components/ui/progress";
import { ALLOWED_EXTENSIONS, MAX_FILE_SIZE_LABEL } from "@/lib/constants";

interface UploadZoneProps {
  onFileSelect: (file: File) => void;
  selectedFile: File | null;
  uploading: boolean;
  progress: number;
}

export function UploadZone({
  onFileSelect,
  selectedFile,
  uploading,
  progress,
}: UploadZoneProps) {
  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      const file = e.dataTransfer.files[0];
      if (file) onFileSelect(file);
    },
    [onFileSelect]
  );

  const handleDragOver = useCallback((e: React.DragEvent) => {
    e.preventDefault();
  }, []);

  const handleChange = useCallback(
    (e: React.ChangeEvent<HTMLInputElement>) => {
      const file = e.target.files?.[0];
      if (file) onFileSelect(file);
    },
    [onFileSelect]
  );

  if (uploading) {
    return (
      <div className="rounded-lg border-2 border-dashed p-8 text-center space-y-4">
        <p className="text-sm font-medium">Uploading...</p>
        <Progress value={progress} />
        <p className="text-xs text-muted-foreground">{progress}%</p>
      </div>
    );
  }

  if (selectedFile) {
    return (
      <div className="rounded-lg border-2 border-dashed border-primary/50 bg-primary/5 p-8">
        <div className="flex items-center gap-3">
          <FileVideo className="h-8 w-8 text-primary" />
          <div>
            <p className="text-sm font-medium">{selectedFile.name}</p>
            <p className="text-xs text-muted-foreground">
              {(selectedFile.size / (1024 * 1024)).toFixed(1)} MB
            </p>
          </div>
        </div>
      </div>
    );
  }

  return (
    <label
      onDrop={handleDrop}
      onDragOver={handleDragOver}
      className="flex cursor-pointer flex-col items-center justify-center rounded-lg border-2 border-dashed p-8 transition-colors hover:border-primary/50 hover:bg-muted/50"
    >
      <Upload className="h-10 w-10 text-muted-foreground mb-3" />
      <p className="text-sm font-medium">
        Drop a video here or click to browse
      </p>
      <p className="text-xs text-muted-foreground mt-1">
        {ALLOWED_EXTENSIONS.join(", ")} up to {MAX_FILE_SIZE_LABEL}
      </p>
      <input
        type="file"
        accept="video/*"
        className="hidden"
        onChange={handleChange}
      />
    </label>
  );
}
