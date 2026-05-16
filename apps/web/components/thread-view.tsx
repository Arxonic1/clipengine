"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Copy, Check } from "lucide-react";
import type { ThreadData, ThreadPost } from "@/lib/types";

function PostCard({ post }: { post: ThreadPost }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    await navigator.clipboard.writeText(post.body);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <Card>
      <CardHeader className="p-4 pb-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Badge variant="secondary" className="text-xs">
              Post {post.number}
            </Badge>
            {post.label && (
              <span className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
                {post.label}
              </span>
            )}
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={copy}
            className="h-7 text-xs"
          >
            {copied ? (
              <Check className="h-3 w-3" />
            ) : (
              <Copy className="h-3 w-3" />
            )}
          </Button>
        </div>
      </CardHeader>
      <CardContent className="p-4 pt-0 space-y-3">
        <p className="text-sm whitespace-pre-wrap leading-relaxed">
          {post.body}
        </p>

        {post.charCount !== null && (
          <p
            className={`text-xs ${
              post.over ? "text-destructive font-medium" : "text-muted-foreground"
            }`}
          >
            {post.charCount} chars{post.over ? " — over 280" : ""}
          </p>
        )}

        {post.clip && (
          <div className="space-y-1">
            <div className="aspect-video bg-black rounded-md overflow-hidden">
              <video
                src={post.clip.src}
                controls
                className="h-full w-full object-contain"
              />
            </div>
            <p className="text-xs text-muted-foreground">
              Clip · {post.clip.timespan}
            </p>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function ThreadView({ thread }: { thread: ThreadData }) {
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">X Thread</h2>
        <span className="text-xs text-muted-foreground">
          {thread.posts.length} posts
          {thread.generated ? ` · generated ${thread.generated}` : ""}
        </span>
      </div>
      <div className="grid gap-4 sm:grid-cols-2">
        {thread.posts.map((post, i) => (
          <PostCard key={post.number ?? i} post={post} />
        ))}
      </div>
    </div>
  );
}
