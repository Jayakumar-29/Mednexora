import Navbar from "@/components/Navbar";
import LoginForm from "@/components/LoginForm";

export default function PatientLoginPage() {
  return <div className="flex min-h-screen flex-col bg-slate-50"><Navbar showEmergencyShortcut /><main className="flex flex-1 items-center justify-center p-4 sm:p-8"><LoginForm role="patient" lockRole /></main></div>;
}
