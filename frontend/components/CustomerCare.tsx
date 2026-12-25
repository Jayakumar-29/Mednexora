"use client";
import { useEffect, useState } from "react";
import { api } from "@/services/api";
import { Headphones, Send } from "lucide-react";

export default function CustomerCare() {
  const [topics, setTopics] = useState<{id:string;title:string;answer:string}[]>([]); const [message, setMessage] = useState(""); const [feedback, setFeedback] = useState("");
  useEffect(() => { api.getHelpTopics().then(setTopics).catch(() => undefined); }, []);
  const submit = async () => { if (!message.trim()) return; const result = await api.requestHelp("general", message); setFeedback(result.message); setMessage(""); };
  return <section className="rounded-3xl bg-slate-900 p-5 text-white sm:p-7"><div className="flex gap-3"><Headphones className="mt-0.5 w-5 h-5 text-teal-300"/><div><p className="text-xs font-bold tracking-wider text-teal-300">NEED HELP?</p><h2 className="text-xl font-extrabold">Support that stays with your care journey</h2></div></div><div className="mt-4 grid gap-2 sm:grid-cols-2">{topics.map((topic) => <details key={topic.id} className="rounded-xl bg-white/10 p-3"><summary className="cursor-pointer text-xs font-bold">{topic.title}</summary><p className="mt-2 text-xs text-slate-300">{topic.answer}</p></details>)}</div><div className="mt-4 flex gap-2"><input value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Ask customer care for help" className="min-w-0 flex-1 rounded-xl bg-white px-3 py-2.5 text-xs text-slate-900"/><button onClick={submit} className="rounded-xl bg-teal-400 px-3 py-2 text-xs font-bold text-slate-950"><Send className="w-4" /></button></div>{feedback && <p className="mt-2 text-xs text-teal-200">{feedback}</p>}<div className="mt-4 flex flex-wrap gap-2 text-xs"><a href="tel:18000000000" className="rounded-lg border border-white/20 px-3 py-2 font-bold">CUSTOMER CARE</a><a href="#help" className="rounded-lg border border-white/20 px-3 py-2 font-bold">HELP CENTER</a><span className="rounded-lg border border-white/20 px-3 py-2 font-bold">CONTACT HOSPITAL</span></div></section>;
}
