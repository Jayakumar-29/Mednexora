import { Activity, HeartPulse, ShieldCheck, Sparkles } from "lucide-react";

export default function HealthcareVisual({ mode = "login" }: { mode?: "login" | "register" }) {
  const title = mode === "register" ? "Care, connected to your world." : "The next step in care starts here.";
  const image = mode === "register"
    ? "https://images.unsplash.com/photo-1516549655169-df83a0774514?auto=format&fit=crop&w=1500&q=85"
    : "https://images.unsplash.com/photo-1538108149393-fbbd81895907?auto=format&fit=crop&w=1500&q=85";

  return (
    <section className="relative hidden min-h-[590px] overflow-hidden rounded-[2rem] border border-white/25 bg-slate-950 p-9 text-white shadow-2xl lg:flex lg:flex-col lg:justify-between">
      <div className="absolute inset-0 bg-cover bg-center opacity-55" style={{ backgroundImage: `url(${image})` }} />
      <div className="absolute inset-0 bg-[linear-gradient(135deg,rgba(2,6,23,.94),rgba(3,105,161,.73)_50%,rgba(13,148,136,.48))]" />
      <div className="absolute -right-20 top-16 h-72 w-72 rounded-full bg-cyan-300/20 blur-3xl" />
      <div className="relative flex items-center gap-2 text-xs font-black uppercase tracking-[.18em] text-cyan-100"><Activity className="h-4 w-4" /> MedNexora care network</div>
      <div className="relative max-w-md">
        <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-cyan-200/30 bg-cyan-100/10 px-3 py-1.5 text-xs font-bold text-cyan-100 backdrop-blur"><Sparkles className="h-3.5 w-3.5" /> Intelligent care navigation</div>
        <h1 className="text-4xl font-black leading-tight tracking-tight">{title}</h1>
        <p className="mt-4 text-sm leading-relaxed text-sky-100">Securely find live nearby hospitals, understand your care options, and keep every appointment in one calm, connected space.</p>
      </div>
      <div className="relative grid grid-cols-2 gap-3">
        <div className="rounded-2xl border border-white/15 bg-slate-950/40 p-4 backdrop-blur"><HeartPulse className="h-5 w-5 text-teal-300" /><p className="mt-3 text-sm font-bold">Live location search</p><p className="mt-1 text-xs leading-relaxed text-sky-100/80">Real hospital places around your selected area.</p></div>
        <div className="rounded-2xl border border-white/15 bg-slate-950/40 p-4 backdrop-blur"><ShieldCheck className="h-5 w-5 text-cyan-300" /><p className="mt-3 text-sm font-bold">Care with context</p><p className="mt-1 text-xs leading-relaxed text-sky-100/80">Verified partner booking and clear public-listing labels.</p></div>
      </div>
    </section>
  );
}
