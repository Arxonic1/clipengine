import { redirect } from "next/navigation";

// Local mode — redirect to dashboard
export default function HomePage() {
  redirect("/dashboard");
}
