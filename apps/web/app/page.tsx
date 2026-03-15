import Link from "next/link";

export default function HomePage() {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center gap-8 p-8">
      <div className="text-center space-y-4">
        <h1 className="text-4xl font-bold tracking-tight">ClipEngine</h1>
        <p className="text-lg text-muted-foreground max-w-md">
          Turn long-form videos into short-form clips with AI. Upload a video,
          get TikTok-ready clips in minutes.
        </p>
      </div>
      <div className="flex gap-4">
        <Link
          href="/sign-in"
          className="inline-flex h-8 items-center justify-center rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/80"
        >
          Sign In
        </Link>
        <Link
          href="/sign-up"
          className="inline-flex h-8 items-center justify-center rounded-lg border border-border bg-background px-4 text-sm font-medium transition-colors hover:bg-muted"
        >
          Sign Up
        </Link>
      </div>
    </div>
  );
}
