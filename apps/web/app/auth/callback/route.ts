import { NextResponse } from "next/server";

// Auth callback no longer needed in local mode — redirect to dashboard
export async function GET(request: Request) {
  const { origin } = new URL(request.url);
  return NextResponse.redirect(`${origin}/dashboard`);
}
