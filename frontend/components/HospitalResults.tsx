import HospitalCard from "./HospitalCard";
import { Hospital } from "@/types";
export default function HospitalResults({ hospitals, department }: { hospitals: Hospital[]; department?: string | null }) { return <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">{hospitals.map((hospital) => <HospitalCard key={hospital.id} hospital={hospital} highlightDepartment={department} />)}</div>; }
