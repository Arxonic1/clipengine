import { redirect } from "next/navigation";

// Local mode — no sign-in needed, redirect to dashboard
export default function SignInPage() {
  redirect("/dashboard");
}
