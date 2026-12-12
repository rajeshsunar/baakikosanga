import { SessionProvider } from "@/components/auth/SessionProvider";
import { Onboarding } from "./Onboarding";

export default function OnboardingPage() {
  return (
    <SessionProvider requireBusiness={false}>
      <Onboarding />
    </SessionProvider>
  );
}
