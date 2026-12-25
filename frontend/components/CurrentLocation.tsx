import { MapPin } from "lucide-react";
export default function CurrentLocation({ location, onChange }: { location: string; onChange: () => void }) { return <div className="flex items-center gap-2 text-xs text-slate-600"><MapPin className="w-4 text-sky-600" /><span>{location}</span><button onClick={onChange} className="font-bold text-sky-700 underline">Change Location</button></div>; }
