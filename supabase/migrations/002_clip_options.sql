-- Add clip_length and caption_style preferences to projects

ALTER TABLE projects
  ADD COLUMN IF NOT EXISTS clip_length TEXT NOT NULL DEFAULT 'auto'
    CHECK (clip_length IN ('short', 'medium', 'long', 'auto')),
  ADD COLUMN IF NOT EXISTS caption_style TEXT NOT NULL DEFAULT 'default'
    CHECK (caption_style IN ('default', 'bold_white', 'neon', 'minimal', 'none'));

-- Add crop_x to clips for manual crop position override
-- 0.0 = far left, 0.5 = center, 1.0 = far right. NULL = auto (AI decides)
ALTER TABLE clips
  ADD COLUMN IF NOT EXISTS crop_x REAL;
